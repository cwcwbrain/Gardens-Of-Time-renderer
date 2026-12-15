"""Conservative empty-view filtering for layered, numbered background plates."""
import re
from PIL import Image


def scattered(alpha):
    """Look for several disconnected clusters, not a continuous structural layer."""
    grid = alpha.resize((128, 76), Image.Resampling.BOX)
    pixels = {(x,y) for y in range(grid.height) for x in range(grid.width) if grid.getpixel((x,y)) >= 128}
    if not 0.015 <= len(pixels)/(grid.width*grid.height) <= 0.16:
        return False
    count = 0
    while pixels:
        stack = [pixels.pop()]
        component = []
        while stack:
            x,y = stack.pop()
            component.append((x,y))
            for point in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                if point in pixels:
                    pixels.remove(point)
                    stack.append(point)
        xs,ys = zip(*component)
        if max(xs)-min(xs) >= 80 or max(ys)-min(ys) >= 60:
            return False
        if len(component) >= 8:
            count += 1
    return count >= 4


def loose_plates(ordered, names, items, paint):
    """Require a full first plate plus multiple sparse overlays interleaved with clues."""
    if not ordered or not items:
        return []
    first, state, tile, _ = ordered[0]
    if tile is None or state['mask'] is not None or names.get(first,'').lower() not in ('bg_00','bg_01'):
        return []
    candidates = []
    seen_item = False
    for entry in ordered[1:]:
        oid, state, tile, _ = entry
        if oid in items:
            seen_item = True
        elif (seen_item and tile is not None and state['mask'] is None and
              re.fullmatch(r'bg_\d+', names.get(oid,''), re.I)):
            candidates.append(entry)
    if len(candidates) < 2:
        return []
    base = paint(ordered[0]).getchannel('A')
    if base.histogram()[255] < base.width * base.height * .99:
        return []
    selected = [entry[0] for entry in candidates if scattered(paint(entry).getchannel('A'))]
    return selected if len(selected) >= 2 else []


def full_base(entry, names, size):
    """Recognize an unnamed native plate only with direct geometry and alpha evidence."""
    oid, state, tile, element = entry
    if (tile is None or names.get(oid) or state['depth'] != 0 or state['mask'] is not None
            or state['effects'] or state['color'] or state['alpha'] != 1 or tile.size != size
            or tuple(state['matrix']) != (1,0,0,1,0,0) or tuple(element['pivot']) != (0,0)
            or element['scale'] != 1 or element.get('scale_y',1) != 1):
        return False
    alpha = tile.getchannel('A')
    return alpha.getextrema()[0] >= 224 and alpha.histogram()[255] >= size[0]*size[1]*.99


def is_stage_plate(alpha, size):
    """A full native backdrop may have faint alpha noise from atlas compression."""
    return (alpha.size == size and alpha.getextrema()[0] >= 192
            and sum((255-v)*n for v,n in enumerate(alpha.histogram())) <= size[0]*size[1])
