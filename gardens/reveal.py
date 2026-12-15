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


def target_evidence(entries, rows, size, directory):
    """Keep original clue coordinates. Show offstage artwork on transparent margins."""
    from .render import warp_sprite
    import math
    evidence = []
    for oid, state, tile, element in entries:
        if len(evidence) >= 8:
            break
        row = rows[oid]
        if (row['kind'] != 'hidden_object' or row.get('visible_pixels') or tile is None
                or state['mask'] is not None or row['status'] != 'rendered'):
            continue
        x,y,right,bottom = row['encoded_bounds']
        left,top = min(0,math.floor(x)),min(0,math.floor(y))
        w,h = max(size[0],math.ceil(right))-left,max(size[1],math.ceil(bottom))-top
        if w*h > 4194304:
            continue
        matrix = compose((1,0,0,1,-left,-top),state['matrix'])
        clue = warp_sprite(tile,element,dict(state,matrix=matrix),(w,h))
        if not clue.getbbox():
            continue
        path = directory / f'target_{oid}.png'
        clue.save(path)
        evidence.append(dict(object_id=oid, label=row['label'], file=path.name,
                             stage_box=[-left,-top,size[0]-left,size[1]-top],
                             encoded_bounds=row['encoded_bounds'], isolated=True))
    return evidence
