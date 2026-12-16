"""Read reviewed single-bitmap Flash placements as data. Never run scripts."""
import hashlib
import io
import json
from pathlib import Path
import zlib

from PIL import Image


def sources():
    return json.loads((Path(__file__).resolve().parents[1]/'data/legacy_clues.json').read_text())


def alternate_sources():
    return json.loads((Path(__file__).resolve().parents[1]/'data/alternate_clues.json').read_text())


def placement(raw, spec):
    tag = bytes.fromhex(spec['tag'])
    hidden = spec['initially_hidden']
    start = 4 if hidden else 3
    if (raw.count(tag) != 1 or tag[0] != 0x26 or (hidden and tag[1] != 32)
            or int.from_bytes(tag[start:start+2], 'little') != spec['sprite']):
        raise ValueError('Unverified placement record')
    # PlaceObject2/3, identity linear transform with signed translations in twips.
    data = tag[start+2:]
    width = (data[0] >> 1) & 31
    count = (7+2*width+7)//8
    suffix = spec['name'].encode() + (b'\0\0' if hidden else b'\0')
    if not width or data[0] & 192 or data[count:] != suffix:
        raise ValueError('Unexpected matrix or name')
    bits = int.from_bytes(data[:count], 'big') >> (8*count-7-2*width)
    sign = 1 << (width-1)
    xy = [((((bits >> shift) & (2*sign-1)) ^ sign)-sign)/20 for shift in (width, 0)]
    if xy != spec['position']:
        raise ValueError('Placement differs from reviewed coordinates')
    return xy


def load_clues(source, bundle_digest, manager_digest):
    records = [v for v in {**sources(), **alternate_sources()}.values() if v['bundle_sha256'] == bundle_digest
               and v['manager_sha256'] == manager_digest]
    if len(records) != 1 or hashlib.sha256(source).hexdigest() != records[0]['swf_sha256']:
        raise ValueError('Legacy recovery requires all three reviewed source hashes')
    record = records[0]
    raw = zlib.decompress(source[8:])
    result = []
    for spec in record['sprites']:
        xy = placement(raw, spec)
        if 'anchors' in spec:
            # Both surrounding placements must bracket the clue in Flash.
            depth = int.from_bytes(bytes.fromhex(spec['tag'])[1:3], 'little')
            lo, hi = [int.from_bytes(bytes.fromhex(a['tag'])[1:3], 'little')
                      for a in spec['anchors']]
            if not lo < depth < hi:
                raise ValueError('Unverified alternate layer order')
            for anchor in spec['anchors']:
                placement(raw, anchor)
            xy = [xy[0] - spec.get('panel_x', 0), xy[1]]
        start = spec['bitmap_offset']
        bitmap = raw[start:start+spec['bitmap_length']]
        # Each reviewed DefineSprite contains one untransformed rectangular
        # DefineShape with a single DefineBitsJPEG3 fill and its own alpha.
        if int.from_bytes(bitmap[:2], 'little') != spec['sprite']-2:
            raise ValueError('Wrong bitmap ID')
        end = 6 + int.from_bytes(bitmap[2:6], 'little')
        tile = Image.open(io.BytesIO(bitmap[6:end])).convert('RGBA')
        if list(tile.size) != spec['size']:
            raise ValueError('Wrong bitmap size')
        tile.putalpha(Image.frombytes('L', tile.size, zlib.decompress(bitmap[end:])))
        result.append((spec, xy, tile))
    return result


def insert_clues(clues, rows, drawables, state, items, bounds):
    # Negative IDs keep Flash sprite IDs separate from native Unity IDs.
    for spec, xy, tile in clues:
        oid = -spec['sprite']
        if oid not in items or oid in state:
            raise ValueError('Unresolved or duplicate legacy object')
        depths = []
        for key in ('before', 'after'):
            depth, = [row['depth'] for row in rows if row['name'] == spec[key]]
            depths.append(depth)
        depth = depths[0] + 0.5
        if 'anchors' in spec:
            if depths[0] >= depths[1]:
                raise ValueError('Reversed alternate anchors')
            for key, anchor in zip(('before', 'after'), spec['anchors']):
                row, = [r for r in rows if r['name'] == spec[key]]
                x, y = anchor['position']
                if anchor['name'] != row['name'] or list(row['matrix']) != [
                        1, 0, 0, 1, x-spec.get('panel_x', 0), y]:
                    raise ValueError('Alternate clue registration mismatch')
            # Keep the reviewed foreground plate above the rose. Other
            # intermediate native layers must be disjoint from the sprite.
            for row in rows:
                if 'depth' not in row or not depths[0] < row['depth'] < depths[1] or row.get('source') == 'legacy_swf':
                    continue
                if row['name'] == spec.get('behind'):
                    continue
                box = row.get('encoded_bounds')
                x, y = xy
                if not box or (box[0] < x+tile.width and box[2] > x
                               and box[1] < y+tile.height and box[3] > y):
                    raise ValueError('Ambiguous alternate overlap: ' + row['name'])
            # Preserve Flash order for consecutive recovered clues.
            depth = depths[0] + int.from_bytes(bytes.fromhex(spec['tag'])[1:3], 'little') / 65536
        elif depths[1] != depths[0]+1:
            raise ValueError('Legacy neighbours differ from the reviewed draw order')
        s = dict(matrix=(1,0,0,1,*xy), depth=depth, alpha=1.0, mask=None)
        element = dict(scale=1, pivot=(0,0))
        state[oid] = s
        rows.append(dict(object_id=oid, name=spec['name'], kind='hidden_object',
                         status='rendered', source='legacy_swf', legacy_record=spec,
                         encoded_bounds=bounds(tile,element,s), **s, **items[oid]))
        drawables.append((oid,s,tile,element))
