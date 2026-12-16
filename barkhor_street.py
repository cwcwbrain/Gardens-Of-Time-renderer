"""Single-view artwork from the verified Barkhor Street comparison scene."""
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from PIL import Image
from gardens.render import load_scene, sprite_for, warp_sprite

URL = ('https://prod-cdn-assets.gardensoftime-cloud.net/ho/'
       'barkhorstreetftd1_assets_all_cca55be77fa76799c19c386ac7819f9d.bundle')
SHA = '98a4af0b69121b9ff661382cfb6eb97d78ae2aea062996c6fc84acc39cc1f98f'


def export(bundle, output):
    if hashlib.sha256(bundle.read_bytes()).hexdigest() != SHA:
        raise ValueError('Unexpected bundle version. No images exported.')
    movie, timeline, _, _, _, resolve = load_scene(bundle, with_context=True)
    scope = resolve(timeline.id)
    states = timeline.state_at(1)
    # This bundle serializes the right panel first, then the left panel,
    # followed by the shared comparison overlay. Use only the left group.
    ids = sorted(range(68, 101), key=lambda oid: states[oid]['depth'])
    if (timeline.frame_count != 1 or timeline.names[ids[0]] != 'bg_00'
            or timeline.names[ids[-1]] != 'bg_01'):
        raise ValueError('Unexpected layer layout')
    size = (640, 758)
    b, g, r, a = movie.stage["bgra"]
    scene = Image.new("RGBA", size, (r, g, b, a))
    for oid in ids:
        state = states[oid]
        if state.get('mask') is not None:
            raise ValueError('Unexpected masked object')
        tile, element, _ = sprite_for(scope, oid)
        scene = Image.alpha_composite(scene, warp_sprite(tile, element, state, size))
        if oid == ids[0]:
            if tile.size != size or tile.getchannel("A").getextrema()[0] < 253:
                raise ValueError('Missing full background')
            background = scene.copy()
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as temp:
        folder = Path(temp)
        background.save(folder/'scene_empty.png')
        scene.save(folder/'scene_furnished.png')
        report = dict(status='artwork_only', source=URL, sha256=SHA,
                      layers=ids, solution_available=False, dimensions=size)
        (folder/'source.json').write_text(json.dumps(report, indent=2), encoding='utf8')
        for path in folder.iterdir():
            path.replace(output/path.name)
    print('Single-view artwork saved in', output.resolve())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('output'))
    parser.add_argument('--bundle', type=Path)
    args = parser.parse_args()
    dest = args.output/'misc'/'BarkhorStreet'
    if args.bundle:
        export(args.bundle, dest)
    else:
        with TemporaryDirectory() as tmp:
            source = Path(tmp)/'barkhor.bundle'
            with urlopen(URL, timeout=90) as response:
                source.write_bytes(response.read())
            export(source, dest)
