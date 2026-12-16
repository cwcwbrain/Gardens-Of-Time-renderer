"""Run the outstanding variants in a dedicated folder, including separate source previews."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

from gardens.download import Downloader, sha256
from gardens.legacy_clues import alternate_sources, sources
from gardens.render import RenderError, render_bundle
from gardens.scenes import read_scenes
from render_scene import load_item_manager

DATA = Path(__file__).resolve().parent/'data'


def roster():
    return json.loads((DATA/'remaining_variants.json').read_text())


def fetch(client, url, path, digest):
    def check(candidate):
        if sha256(candidate) != digest:
            raise ValueError('Source differs from reviewed version: ' + path.name)
    client.fetch(url, path, check)
    check(path)
    return path


def run_one(scene, record, root, client):
    sid = scene.scene_id
    vid = record['variant']
    cache = root/'cache'
    folder = root/sid/vid
    bundle = fetch(client, record['bundle_url'], cache/(vid+'.bundle'), record['bundle_sha256'])
    manager = load_item_manager(scene, cache, client)
    digest = hashlib.sha256(json.dumps(manager, sort_keys=True).encode()).hexdigest()
    if digest != record['manager_sha256']:
        raise ValueError('Item Manager differs from the reviewed version')
    source = {**sources(), **alternate_sources()}.get(sid)
    mode = 'reference' if record['reference'] else 'native'
    options = {}
    if source and source['variant'] == vid:
        name = source.get('alternate_source', sid)
        url = 'https://prod-cdn-assets.gardensoftime-cloud.net/catalog/Scenes/'+name+'.swf'
        swf = fetch(client, url, cache/(vid+'.swf'), source['swf_sha256'])
        options['legacy_source'] = swf.read_bytes()
        mode = 'alternate preview' if name != sid else 'legacy preview'
    report = render_bundle(bundle, manager, folder, **options)
    extra = report.get('recovered_view')
    directory = folder if report['status']=='validated_snapshot' else folder/'incomplete'
    solution = 'scene_recovered_solution.png' if extra else 'scene_solution.png'
    return dict(mode='reveal preview' if extra else mode, status=report['status'],
                pointers=extra['pointers'] if extra else report['named_pointers'],
                required=report['findable_item_manager_entries'],
                solution=str((directory/solution).relative_to(root)),
                issues=' | '.join(report['issues']))


def main():
    records = roster()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scene', choices=sorted({r['scene_id'] for r in records}))
    parser.add_argument('--output', type=Path, default=Path('output'))
    args = parser.parse_args()
    root = args.output/'misc'/'Remaining'
    root.mkdir(parents=True, exist_ok=True)
    scenes, _ = read_scenes(DATA/'recheck_133.csv')
    by_id = {s.scene_id:s for s in scenes}
    client = Downloader()
    failed = False
    path = root/((args.scene or 'all')+'.csv')
    fields = ['scene_id','variant','mode','status','pointers','required','solution','issues']
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fields)
        writer.writeheader()
        for record in records:
            sid = record['scene_id']
            if args.scene and args.scene != sid:
                continue
            try:
                result = run_one(by_id[sid], record, root, client)
            except RenderError as exc:
                result = dict(status='incomplete', issues=str(exc))
            except Exception as exc:
                result = dict(status='failed', issues=f'{type(exc).__name__}: {exc}')
            writer.writerow(dict(scene_id=sid, variant=record['variant'], **result))
            stream.flush()
            print(sid, record['variant'], result['status'], result.get('mode',''),
                  result.get('pointers',''), result['issues'], flush=True)
            failed |= result['status'] != 'validated_snapshot'
    print('Report:', path.resolve())
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
