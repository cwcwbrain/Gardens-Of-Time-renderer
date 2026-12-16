import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import gardens_renderer
from gardens.blitz import blitz_roster


class BlitzTests(unittest.TestCase):
    def setUp(self):
        self.tree = dict(
            sceneVOs=[dict(sid='1',name='Legacy'),dict(sid='2',name='Shared')],
            storyVOs=[dict(stid='a',name='chapter_1',disposition='1',display_order='1',mission_ids='10'),
                      dict(stid='b',name='blitz_invisible',mission_ids='11'),
                      dict(stid='c',name='blitz_invisible_new',mission_ids='12'),
                      dict(stid='d',name='blitz_invisible_old',mission_ids='')],
            missionVOs=[dict(mid='10',scene_id='2',name='blitz_prefix_only',sort_order='1',parent_stid='a'),
                        dict(mid='11',scene_id='2',name='shared',sort_order='9',parent_stid='b',default_mode='9'),
                        dict(mid='12',scene_id='1',name='legacy',sort_order='2',parent_stid='c',default_mode='9')])
        self.titles={'shared':{'title':'Shared title'},'legacy':{'title':'Legacy title'}}

    def test_verified_membership_order_and_replays(self):
        entries=blitz_roster(self.tree,self.titles)
        self.assertEqual([(e['title'],e['replay']) for e in entries],[('Legacy title',False),('Shared title',True)])

    def test_no_guessed_titles_or_membership(self):
        with self.assertRaises(ValueError):
            blitz_roster(self.tree,{})
        self.tree['storyVOs'][1]['mission_ids']=''
        with self.assertRaises(ValueError):
            blitz_roster(self.tree,self.titles)

    def test_plan_is_separate_and_does_not_render(self):
        data=dict(status='available',entries=blitz_roster(self.tree,self.titles),provenance={})
        with tempfile.TemporaryDirectory() as tmp, patch('gardens.blitz.catalogue_sources',return_value={'config_path':'config'}), \
                patch('gardens.blitz.load_official_names',return_value=data), \
                patch('gardens.blitz.execute_job',side_effect=AssertionError),contextlib.redirect_stdout(io.StringIO()):
            folder=Path(tmp)/'misc'/'Old Blitz'
            for extra,count in [([],1),(['--include-replays'],2)]:
                self.assertEqual(gardens_renderer.main(['--old-blitz','--plan-only','--output',tmp,*extra]),0)
                plan=json.loads((folder/'blitz_plan.json').read_text())
                self.assertEqual(len(plan['missions']),count)
            self.assertFalse((folder/'blitz_report.json').exists())
            self.assertFalse((Path(tmp)/'batch').exists())

    def test_missing_config_uses_verified_main_snapshot_without_writing_to_main(self):
        from gardens.blitz import load_blitz_names
        from types import SimpleNamespace
        args=SimpleNamespace(offline=False,remote_config=None)
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), \
                patch('gardens.blitz.catalogue_sources',return_value={'warning':'network unavailable'}), \
                patch('gardens.blitz._cached_discovery',return_value={'config_path':'main.json'}), \
                patch('gardens.blitz.load_official_names',return_value={'status':'available'}) as load:
            root=Path(tmp)
            load_blitz_names(args,root,root/'cache',{},None,[])
            load.assert_called_once_with(root/'cache',None,'main.json',[],False,blitz=True)

    def test_no_snapshot_shows_original_failure_and_recovery(self):
        from gardens.blitz import load_blitz_names
        from types import SimpleNamespace
        stream=io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(stream), \
                patch('gardens.blitz.catalogue_sources',return_value={'warning':'HTTP 503'}), \
                self.assertRaisesRegex(ValueError,'short output'):
            load_blitz_names(SimpleNamespace(offline=False,remote_config=None),Path(tmp),Path(tmp)/'cache',{},None,[])
        self.assertIn('HTTP 503',stream.getvalue())
