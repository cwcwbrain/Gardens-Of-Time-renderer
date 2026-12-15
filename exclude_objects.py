#!/usr/bin/env python3
"""List or hide selected objects in a separate, offline scene render."""
import argparse
import hashlib
import json
import re
import tempfile
from pathlib import Path

from gardens.download import sha256
from gardens.exclusions import Selection
from gardens.render import render_bundle


def cached(root, folder, extension, digest):
    for receipt in (root / folder).glob('*.'+extension+'.verified.json'):
        try:
            if json.loads(receipt.read_text(encoding='utf8')).get('sha256') != digest:
                continue
            source = receipt.with_suffix('').with_suffix('')
            if source.is_file() and sha256(source) == digest:
                return source
        except (OSError,ValueError,AttributeError):
            continue
    raise ValueError(f'No verified {folder} file found. Supply --bundle and --item-manager.')


def inputs(args):
    if args.bundle or args.item_manager:
        if not (args.bundle and args.item_manager):
            raise ValueError('Supply both --bundle and --item-manager')
        if args.variant:
            raise ValueError('Use --variant with cached inputs only')
        return args.bundle,json.loads(args.item_manager.read_text(encoding='utf-8-sig')),args.frame
    base = args.output / 'scenes' / args.scene
    if args.variant:
        if not re.fullmatch('[a-zA-Z0-9_-]+',args.variant):
            raise ValueError('Invalid variant ID')
        base /= 'variant_'+args.variant
    elif any(base.glob('variant_*/validation_report.json')):
        raise ValueError('Select --variant from '+', '.join(sorted(
            p.parent.name[8:] for p in base.glob('variant_*/validation_report.json'))))
    report = json.loads((base/'validation_report.json').read_text(encoding='utf8'))
    bundle = cached(args.output,'bundles','bundle',report['bundle_sha256'])
    # Manager proofs hash canonical JSON, whereas cache receipts hash raw bytes.
    from gardens.scenes import read_scenes
    from gardens.download import cache_name
    scenes,_ = read_scenes(Path(__file__).parent/'data/Sheet2_chronology_fixed.csv')
    scene = next((s for s in scenes if s.scene_id == args.scene),None)
    if not scene:
        raise ValueError('Scene missing from roster. Supply --bundle and --item-manager.')
    manager_path = args.output/'item_managers'/cache_name(scene.item_manager_url,'.json')
    manager = json.loads(manager_path.read_text(encoding='utf-8-sig'))
    if hashlib.sha256(json.dumps(manager,sort_keys=True).encode()).hexdigest() != report['item_manager_sha256']:
        raise ValueError('Item Manager differs from the original snapshot')
    return bundle,manager,args.frame if args.frame is not None else report['snapshot_frame']


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scene',required=True)
    parser.add_argument('--output',type=Path,default=Path('output'),help='Existing renderer output root')
    parser.add_argument('--variant')
    parser.add_argument('--bundle',type=Path)
    parser.add_argument('--item-manager',type=Path)
    parser.add_argument('--frame',type=int)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--list',action='store_true',help='List drawable IDs at this frame')
    action.add_argument('--exclude',nargs='+',action='extend',metavar='ID',help='IDs or parent/child paths')
    args = parser.parse_args(argv)
    if not re.fullmatch('[a-zA-Z0-9_-]+',args.scene):
        parser.error('Invalid scene ID')
    try:
        selection = Selection(args.exclude or [])
        bundle,manager,frame = inputs(args)
        if args.list:
            with tempfile.TemporaryDirectory() as tmp:
                render_bundle(bundle,manager,Path(tmp)/'list',frame,selection=selection)
            print('ID\tDepth\tType\tName')
            for row in sorted(selection.inventory.values(),key=lambda r:r['depth']):
                print('{id}\t{depth}\t{kind}\t{name}'.format(**row))
            return 0
        root = args.output/'manual'/args.scene
        root.mkdir(parents=True,exist_ok=True)
        run = Path(tempfile.mkdtemp(prefix='edit-',dir=root))
        report = render_bundle(bundle,manager,run/'snapshot',frame,selection=selection)
        print('Excluded:',', '.join(r['id'] for r in report['manual_exclusions']))
        print('Validation:',report['status'])
        for issue in report['issues']:
            print('-',issue)
        for file in report['files']:
            print(Path(file).resolve())
        return 1 if report['status']=='incomplete' else 0
    except (ValueError,KeyError,OSError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    raise SystemExit(main())
