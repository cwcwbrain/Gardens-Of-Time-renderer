"""Select a real pose of an animated cover directly above a verified clue."""
from PIL import ImageChops
from .nested import compose


def reveal_pose(timeline, scope, parent, target, origin):
    from .render import sprite_for, warp_sprite
    if (not 1 < timeline.frame_count <= 300 or len(timeline.objects) != 1
            or timeline.actions or timeline.masks or target.width*target.height > 65536):
        return None
    child = next(iter(timeline.objects))
    if timeline.objects[child]['type'] != 0:
        return None
    tile, element, _ = sprite_for(scope, child)
    if tile.width * tile.height > 1048576:
        return None
    local = compose((1,0,0,1,-origin[0],-origin[1]), parent)
    best, selected = 0, None
    seen = set()
    for frame in range(1, timeline.frame_count+1):
        state = timeline.state_at(frame).get(child)
        if (not state or state['mask'] is not None or state['effects'] or state['color']
                or state['alpha'] != 1):
            return None
        matrix = compose(local, state['matrix'])
        if matrix in seen:
            continue
        seen.add(matrix)
        cover = warp_sprite(tile,element,dict(state,matrix=matrix),target.size).getchannel('A')
        visible = ImageChops.multiply(target,ImageChops.invert(cover))
        pixels = sum(visible.histogram()[16:])
        if frame == 1 and pixels:
            return None
        if pixels > best:
            best, selected = pixels, frame
    if best >= max(16, sum(target.histogram()[16:]) * .25):
        return {'frame':selected,'reason':'Encoded moving cover exposes verified clue',
                'exposed_pixels_before_other_layers':best}


def choose_covers(painter, root, ordered, items, paint):
    for previous, current in zip(ordered, ordered[1:]):
        oid, state, tile, _ = current
        if (tile is not None or previous[0] not in items or previous[2] is None
                or oid in items or state['mask'] is not None or state['effects']
                or state['color'] or state['alpha'] != 1):
            continue
        tid = root.objects[oid]['element']
        timeline = painter.movie.timelines.get(tid)
        if timeline is None or len(timeline.objects) != 1:
            continue
        try:
            alpha = paint(previous).getchannel('A')
            box = alpha.getbbox()
            if box:
                chosen = reveal_pose(timeline,painter.resolve_scope(tid),state['matrix'],
                                     alpha.crop(box),box[:2])
                if chosen:
                    painter.instance_choices[(oid,)] = dict(chosen, target_id=previous[0])
        except (ValueError,KeyError):
            # Decline the optional pose change. Normal composition still validates the layer.
            continue


def moving_unnamed(timeline, state, items):
    """Find variable unnamed flat sprite placements for an explicit diagnostic only."""
    candidates = {oid for oid, s in state.items()
                  if oid not in timeline.names and oid not in items and oid not in timeline.masks
                  and s['mask'] is None and timeline.objects[oid]['type'] == 0}
    changed = candidates.difference(timeline.state_at(1))
    for frame, changes in timeline.frames.items():
        for change in changes:
            oid = change['object_id']
            if oid in candidates and change != state[oid]:
                changed.add(oid)
    return sorted(changed)


def outside_stage(bounds, size):
    import math
    if not bounds or not all(map(math.isfinite, bounds)):
        return False
    x,y,right,bottom = bounds
    return (x < right and y < bottom and
            (right <= 0 or bottom <= 0 or x >= size[0] or y >= size[1]))


def target_evidence(entries, rows, size, directory):
    """Isolate covered artwork within the original stage."""
    from .render import warp_sprite
    evidence = []
    for oid, state, tile, element in entries:
        if len(evidence) >= 8:
            break
        row = rows[oid]
        if (row['kind'] != 'hidden_object' or row.get('visible_pixels') or tile is None
                or state['mask'] is not None or row['status'] != 'rendered'):
            continue
        if outside_stage(row['encoded_bounds'], size):
            continue
        clue = warp_sprite(tile,element,state,size)
        if not clue.getbbox():
            continue
        path = directory / f'target_{oid}.png'
        clue.save(path)
        evidence.append(dict(object_id=oid, label=row['label'], file=path.name,
                             stage_box=[0,0,*size],
                             encoded_bounds=row['encoded_bounds'], isolated=True))
    return evidence


def reveal_sheet(complete, evidence, directory):
    """Show each isolated sprite in context at its original stage coordinates."""
    from PIL import Image, ImageDraw, ImageFont
    from .annotations import visible_anchor, annotate_solution, validate_callouts

    path = directory/'scene_reveal.png'
    if not evidence or any(list(e['stage_box']) != [0,0,*complete.size] for e in evidence):
        return None
    # Scaled copies would obscure the distinction between stage and margins.
    left = max(e['stage_box'][0] for e in evidence) + 32
    top = max(e['stage_box'][1] for e in evidence) + 32
    layers = []
    width, height = complete.size
    for item in evidence:
        x, y = item['stage_box'][:2]
        with Image.open(directory/item['file']) as image:
            box = image.getbbox()
            if not box:
                continue
            tile = image.crop(box)
        pos = (left-x+box[0], top-y+box[1])
        width = max(width, pos[0]+tile.width)
        height = max(height, pos[1]+tile.height)
        layers.append((item, tile, pos))
    size = max(width, left+complete.width)+32, max(height, top+complete.height)+32
    if not layers or size[0]*size[1] > 6000000:
        return None
    canvas = Image.new('RGBA', size, (43,51,63,255))
    canvas.alpha_composite(complete, (left, top))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((left-2,top-2,left+complete.width+1,top+complete.height+1),
                   outline='#ffe484', width=2)
    markers = []
    for item, tile, pos in layers:
        canvas.alpha_composite(tile, pos)
        x, y = visible_anchor(tile.getchannel('A'))
        markers.append(dict(object_id=item['object_id'], label=item['label'],
                            bbox=[*pos,pos[0]+tile.width,pos[1]+tile.height],
                            anchor_alpha=tile.getpixel((x,y))[3],
                            anchor=[x+pos[0], y+pos[1]]))
    draw.text((10,5), 'Isolated clues   |   Gold border shows the original stage',
              fill='white', font=ImageFont.load_default(size=16))
    try:
        sheet, box = annotate_solution(canvas, markers)
    except ValueError:
        return None
    if validate_callouts(markers, sheet.size, box):
        return None
    tmp = path.with_suffix('.tmp')
    sheet.save(tmp, format='PNG')
    tmp.replace(path)
    return path.name


def recovered_view(complete, evidence, directory, visible, items):
    """Build a separate all-clue study view. Keep native validation unchanged."""
    from PIL import Image, ImageDraw
    from .annotations import visible_anchor, annotate_solution, validate_callouts
    from .render import _highlight_clue

    if any(list(e['stage_box']) != [0,0,*complete.size] for e in evidence):
        return None
    ids = {entry['object_id'] for entry in evidence}
    if not ids or ids.intersection(visible) or ids.union(visible) != set(items):
        return None
    left = max(e['stage_box'][0] for e in evidence)
    top = max(e['stage_box'][1] for e in evidence)
    right, bottom = left + complete.width, top + complete.height
    layers = []
    for entry in evidence:
        with Image.open(directory/entry['file']) as image:
            x, y = entry['stage_box'][:2]
            pos = left-x, top-y
            right = max(right, pos[0]+image.width)
            bottom = max(bottom, pos[1]+image.height)
            if right*bottom > 6000000:
                return None
            layers.append((entry['object_id'], image.copy(), pos))
    canvas = Image.new('RGBA', (right,bottom))
    canvas.alpha_composite(complete, (left,top))
    for _, image, pos in layers:
        canvas.alpha_composite(image, pos)

    # The exposed layers may cover earlier clues. Recompute every marker
    # from its remaining pixels, retaining the original stage origin.
    remaining = Image.new('L', canvas.size, 255)
    highlights = Image.new('L', canvas.size)
    markers, anchors = [], []
    def mark(oid, alpha, pos):
        box = (*pos, pos[0]+alpha.width, pos[1]+alpha.height)
        exposed = ImageChops.multiply(alpha, remaining.crop(box))
        mask = Image.new('L', canvas.size)
        mask.paste(exposed.point([255 if i >= 16 else 0 for i in range(256)]), pos)
        bbox = mask.getbbox()
        if not bbox:
            raise ValueError('Clue covered in recovery view')
        anchor = visible_anchor(mask, avoid=anchors)
        anchors.append(anchor)
        markers.append(dict(object_id=oid, label=items[oid]['label'], bbox=list(bbox),
                            anchor=anchor, anchor_alpha=exposed.getpixel(
                                (anchor[0]-pos[0], anchor[1]-pos[1]))))
        _highlight_clue(highlights, mask, bbox)

    try:
        for oid, image, pos in reversed(layers):
            alpha = image.getchannel('A')
            mark(oid, alpha, pos)
            box = (*pos, pos[0]+alpha.width, pos[1]+alpha.height)
            remaining.paste(ImageChops.multiply(remaining.crop(box), ImageChops.invert(alpha)), pos)
        for oid, (alpha, origin) in visible.items():
            mark(oid, alpha, (left+origin[0], top+origin[1]))
        base = Image.new('RGBA', canvas.size, (43,51,63,255))
        base.alpha_composite(canvas)
        if canvas.size != complete.size:
            ImageDraw.Draw(base).rectangle((left,top,left+complete.width-1,top+complete.height-1),
                                           outline='#ffe484')
        glow = Image.new('RGBA', canvas.size, (255,225,0,0))
        glow.putalpha(highlights)
        solution, scene_box = annotate_solution(Image.alpha_composite(base, glow), markers)
        if validate_callouts(markers, solution.size, scene_box):
            return None
    except ValueError:
        return None
    for name, image in [('scene_recovered.png', canvas), ('scene_recovered_solution.png', solution)]:
        path = directory/name
        tmp = path.with_suffix('.tmp')
        image.save(tmp, format='PNG')
        tmp.replace(path)
    return dict(status='diagnostic', stage_box=[left, top, left+complete.width, top+complete.height],
                exposed_ids=sorted(ids), pointers=len(markers), solution_scene_box=scene_box,
                files=['scene_recovered.png','scene_recovered_solution.png'])
