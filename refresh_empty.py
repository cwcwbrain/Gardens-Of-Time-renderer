"""Recheck named passed scene IDs using verified cached sources. Dry run by default."""
import argparse
import json
from pathlib import Path
from gardens.pose_refresh import refresh_poses


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--scene',action='append',required=True,help='Exact scene ID, repeatable')
    parser.add_argument('--apply',action='store_true',help='Publish validated empty-only pixel changes')
    args = parser.parse_args()
    try:
        report = refresh_poses(args.output,plan_only=not args.apply,empty_scenes=args.scene)
    except (OSError,ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report['results'],indent=2))
    return 0 if report['status']=='completed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
