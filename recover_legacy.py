"""Produce separate, explicitly incomplete previews using reviewed Flash clues."""
import argparse
from pathlib import Path

from gardens.download import Downloader, sha256
from gardens.legacy_clues import sources
from gardens.render import render_bundle
from gardens.scenes import read_scenes
from render_scene import load_item_manager


def recover(scene, record, output, client):
    cache = output/'cache'
    def fetch(url, name, digest):
        path = cache/name
        def verify(candidate):
            if sha256(candidate) != digest:
                raise ValueError(f'Unexpected source version for {name}')
        client.fetch(url, path, verify)
        verify(path)
        return path

    bundle = fetch(record['bundle_url'], record['variant']+'.bundle', record['bundle_sha256'])
    url = 'https://prod-cdn-assets.gardensoftime-cloud.net/catalog/Scenes/'+scene.scene_id+'.swf'
    source = fetch(url, record['variant']+'.swf', record['swf_sha256'])
    manager = load_item_manager(scene, cache, client)
    return render_bundle(bundle, manager, output/scene.scene_id, legacy_source=source.read_bytes())


def main():
    records = sources()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scene', choices=sorted(records))
    parser.add_argument('--output', type=Path, default=Path('output'))
    args = parser.parse_args()
    scenes, _ = read_scenes(Path(__file__).resolve().parent/'data/recheck_133.csv')
    by_id = {s.scene_id: s for s in scenes}
    output = args.output/'misc'/'Legacy'
    client = Downloader()
    failed = False
    for sid, record in records.items():
        if args.scene and args.scene != sid:
            continue
        try:
            result = recover(by_id[sid], record, output, client)
            print(sid, result['status'], result['named_pointers'], 'pointers', flush=True)
            for issue in result['issues']:
                print(' ', issue)
            failed |= bool(result['issues'])
        except Exception as exc:
            failed = True
            print(sid, 'failed', str(exc), flush=True)
    print('Recovery previews:', output.resolve())
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
