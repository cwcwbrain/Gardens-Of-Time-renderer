import csv
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from gardens.legacy_clues import alternate_sources, insert_clues, load_clues, placement
from gardens.reveal import recovered_view
from recover_remaining import DATA, roster


class RecoveryTests(unittest.TestCase):
    def test_only_remaining_variants_and_one_reference(self):
        with (DATA.parent/'docs/validation/recheck_133.csv').open() as stream:
            all_rows = list(csv.DictReader(stream))
        expected = {(r['scene_id'], r['variant_id']) for r in all_rows
                    if r['status'] == 'incomplete'}
        actual = [(r['scene_id'], r['variant']) for r in roster() if not r['reference']]
        self.assertEqual(len(actual), 27)
        self.assertEqual(set(actual), expected)
        self.assertEqual([r['variant'] for r in roster() if r['reference']], ['98e9db7c3aeda027'])

    def test_placement_tags_and_source_guards(self):
        records = alternate_sources()
        self.assertEqual(sum(len(s['sprites']) for s in records.values()), 8)
        for record in records.values():
            with self.assertRaises(ValueError):
                load_clues(b'wrong', record['bundle_sha256'], record['manager_sha256'])
            for spec in record['sprites']:
                for obj in [spec, *spec['anchors']]:
                    self.assertEqual(placement(bytes.fromhex(obj['tag']),obj), obj['position'])

    def test_alternate_placement_rejects_unverified_neighbours(self):
        spec = alternate_sources()['FoodandFriends']['sprites'][0]
        rows = [dict(name=a['name'], depth=i, matrix=[1,0,0,1,*a['position']])
                for i, a in enumerate(spec['anchors'])]
        def attempt():
            insert_clues([(spec, spec['position'], Image.new('RGBA', (5,5)))],
                         rows, [], {}, {-spec['sprite']:{}}, lambda *args: [0,0,5,5])
        rows[0]['matrix'][4] += 1
        with self.assertRaisesRegex(ValueError, 'registration'):
            attempt()
        rows[0]['matrix'][4] -= 1
        rows.insert(1,dict(name='obstruction',depth=.5,encoded_bounds=[0,0,1280,758]))
        with self.assertRaisesRegex(ValueError, 'overlap'):
            attempt()

    def test_offstage_coords_and_separate_solution(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            stage = Image.new('RGBA', (500,300), 'blue')
            clue = Image.new('RGBA', (600,300))
            clue.paste('red', (10,100,40,120))
            clue.save(folder/'target_5.png')
            evidence = [dict(file='target_5.png', object_id=5, stage_box=[100,0,600,300])]
            visible = {1:(Image.new('L',(20,20),255),(180,90))}
            items = {5:dict(label='Offstage'),1:dict(label='Visible')}
            info = recovered_view(stage,evidence,folder,visible,items)
            self.assertIsNone(info)
            self.assertFalse((folder/'scene_recovered.png').exists())
            evidence[0]['stage_box'] = [0,0,500,300]
            clue.crop((0,0,500,300)).save(folder/'target_5.png')
            info = recovered_view(stage,evidence,folder,visible,items)
            self.assertEqual(info['stage_box'], [0,0,500,300])
            self.assertEqual(info['pointers'], 2)
            self.assertEqual(info['status'], 'diagnostic')
            with Image.open(folder/'scene_recovered.png') as image:
                self.assertEqual(image.getpixel((20,110)), (255,0,0,255))
                self.assertEqual(image.size,stage.size)
            self.assertFalse((folder/'scene_solution.png').exists())
            self.assertIsNone(recovered_view(stage,evidence,folder,visible,
                                            {**items,6:dict(label='Missing')}))

    def test_overlay_cannot_hide_another_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            stage = Image.new('RGBA',(200,200),'blue')
            stage.save(folder/'target_5.png')
            evidence = [dict(file='target_5.png',object_id=5,stage_box=[0,0,200,200])]
            self.assertIsNone(recovered_view(stage,evidence,folder,
                {1:(Image.new('L',(20,20),255),(90,90))},
                {5:dict(label='Cover'),1:dict(label='Behind')}))
