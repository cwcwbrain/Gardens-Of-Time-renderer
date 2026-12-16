"""Collect official mode-9 missions separately from chapter checkpoints."""
from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path
import re

from .batch import code_identity, execute_job, fingerprint, reusable
from .chapters import _by_id
from .discovery import catalogue_sources
from .download import Downloader, DownloadError, atomic_json
from .names import _title, load_official_names, primary_roster
from .scene_finder import (_cached_discovery, _control_path, _destination, _finder_lock, _index, _plain,
                           _read_index, _save_index, _valid_images, _verified_manager)
from .scenes import Scene, match_scenes, read_scenes, variant_id


def blitz_roster(tree, titles):
    primary, report = primary_roster([], tree)
    if report['status'] != 'available':
        raise ValueError('Cannot distinguish Blitz replays from incomplete primary metadata')
    chapter_ids = {scene.scene_id.casefold() for scene in primary}
    scenes = _by_id(tree,'sceneVOs','sid')
    missions = _by_id(tree,'missionVOs','mid')
    stories = _by_id(tree,'storyVOs','stid')
    entries = []
    seen = set()
    story_ids = set()
    for story in stories.values():
        if story.get('name') not in ('blitz_invisible','blitz_invisible_old','blitz_invisible_new'):
            continue
        story_ids.add(story['stid'])
        membership = story.get('mission_ids')
        if membership == '':
            continue
        if not isinstance(membership,str):
            raise ValueError('Invalid Blitz membership')
        for mid in membership.split(','):
            mission = missions.get(mid,{})
            if mission.get('parent_stid') != story['stid'] or str(mission.get('default_mode')) != '9' or mid in seen:
                raise ValueError(f'Inconsistent Blitz mission membership for {mid}')
            seen.add(mid)
            sid = scenes.get(mission.get('scene_id'),{}).get('name','')
            title = _title(titles,mission.get('name'))
            order = str(mission.get('sort_order',''))
            if not (re.fullmatch('[A-Za-z0-9_-]+',sid) and title and order.isdecimal()):
                raise ValueError(f'Missing Blitz scene, order or localized title for {mid}')
            entries.append(dict(scene_id=sid,title=title,order=int(order),mission_id=mid,
                                story=story['name'],replay=sid.casefold() in chapter_ids))
    if not entries:
        raise ValueError('No official Blitz missions found')
    declared = {mid for mid,mission in missions.items() if str(mission.get('default_mode'))=='9'
                and mission.get('parent_stid') in story_ids}
    if seen != declared:
        raise ValueError('Incomplete Blitz story membership')
    return sorted(entries,key=lambda entry:(entry['order'],entry['mission_id']))


def load_blitz_names(args,out,cache,manifest,client,base):
    discovery = catalogue_sources(manifest,cache,client,args.offline,args.remote_config)
    if discovery.get('warning'):
        print('Blitz config warning:',discovery['warning'],flush=True)
    if not discovery.get('config_path'):
        discovery = _cached_discovery(manifest,[out],client,args.remote_config)
        if discovery.get('config_path'):
            print('Using verified remote config from the main output cache.',flush=True)
    if not discovery.get('config_path'):
        raise ValueError('Blitz needs a verified production config. Run online without --offline '
                         'and try a short output path such as C:/GOT. See the config warning above.')
    # Online metadata downloads must stay in the isolated Blitz cache.
    # Offline, either cache may contain only a partial earlier attempt.
    errors = []
    for source in ([cache,out] if args.offline else [cache]):
        if args.offline and not (source/'chapter_metadata').is_dir():
            continue
        names = load_official_names(source,client,discovery['config_path'],base,args.offline,blitz=True)
        if names['status'] == 'available':
            return names
        errors.extend(names['source_issues'])
    raise ValueError('; '.join(errors) or 'No verified Blitz metadata cache. Run once without --offline.')


def run_blitz(args):
    out = _plain(args.output.resolve())
    root = _plain(out/'misc'/'Old Blitz')
    cache = _plain(root/'_cache')
    client = Downloader(args.timeout,args.retries)
    manifest = json.loads(args.catalogues.read_text(encoding='utf-8-sig'))
    base,_ = read_scenes(args.scenes)
    with _finder_lock(root):
        saved = _read_index(root)
        for path in cache.rglob('*'):
            _control_path(path)
        names = load_blitz_names(args,out,cache,manifest,client,base)
        entries = [e for e in names['entries'] if args.include_replays or not e['replay']]
        report = dict(missions=entries,provenance=names['provenance'],results=[])
        path = _control_path(root/('blitz_plan.json' if args.plan_only else 'blitz_report.json'))
        _control_path(str(path)+'.tmp')
        atomic_json(path,report)
        print(f'{len(entries)} Blitz missions selected in {root}',flush=True)
        if args.plan_only:
            for entry in entries:
                print(entry['order'],entry['title'],entry['scene_id'])
            return 0
        if not entries:
            return 0
        index,complete = _index(args,out,cache,manifest,client,args.refresh_catalogues)
        if not complete:
            raise ValueError('Blitz catalogue coverage is incomplete')
        known = {s.scene_id:s for s in base}
        roster = [known.get(e['scene_id'],Scene(e['order'],e['scene_id'],'','',[])) for e in entries]
        identity = code_identity()
        started = 0
        for entry,scene,match in zip(entries,roster,match_scenes(roster,index,complete)):
            sid = scene.scene_id
            attempted = False
            if not match['candidates'] or match['issues']:
                report['results'].append(dict(scene_id=sid,status='blocked',issues=match['issues'] or [match['status']]))
                continue
            for candidate in match['candidates']:
                vid = variant_id(candidate)
                key = fingerprint([sid,vid,entry['mission_id'],args.frame,identity,scene.item_manager_url])
                row = dict(scene_id=sid,variant_id=vid,title=entry['title'],request_fingerprint=key)
                report['results'].append(row)
                prior = next((v for v in reversed(saved['variants']) if v.get('request_fingerprint')==key
                              and v['result'].get('status')=='passed' and _valid_images(Path(v['directory']),v['result'])
                              and reusable(v['result'])),None)
                if prior:
                    row.update(status='reused',directory=prior['directory'])
                    continue
                if not attempted and args.test_limit and started>=args.test_limit:
                    row.update(status='pending')
                    continue
                if not attempted:
                    started += 1
                    attempted = True
                try:
                    if candidate['issues'] or not candidate['bundles']:
                        raise ValueError(str(candidate['issues'] or 'Missing scene bundle'))
                    verified = _verified_manager(args,out,cache,scene,entry,base,client)
                    dest = _destination(root,entry['title'],sid,vid)
                    print(f"Blitz: {entry['title']} ({sid}, {vid})",flush=True)
                    job = dict(scene=asdict(verified),candidate=candidate,destination=str(dest),output=str(cache),
                               read_cache_roots=[str(out)],frame=args.frame,offline=args.offline,
                               timeout=args.timeout,retries=args.retries)
                    job['fingerprint'] = fingerprint(job)
                    result = execute_job(job,dest/'job.json',dest/'worker_result.json',dest/'worker.log',args.test_timeout)
                    row.update(directory=str(dest),status=result['status'],issues=result.get('issues',[]))
                    saved['variants'].append(dict(row,result=result))
                    _save_index(root,saved)
                except (DownloadError,ValueError,OSError) as exc:
                    row.update(status='failed',issues=[str(exc)])
                atomic_json(path,report)
        counts = Counter(r['status'] for r in report['results'])
        report['summary'] = dict(counts)
        atomic_json(path,report)
        print('Blitz results:',dict(counts),flush=True)
        return int(bool(set(counts)-{'passed','reused'}))
