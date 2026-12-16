import csv
import json
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter
from gardens.item_aliases import reviewed_item_bindings
from gardens.render import _highlight_clue, parse_items

ROOT = Path(__file__).resolve().parents[1]


class TargetedRecheckTests(unittest.TestCase):
    def test_reviewed_sprites_and_source_guards(self):
        for entry in json.loads((ROOT/'docs/validation/drape_music.json').read_text()):
            key = entry['manager_key']
            oid = entry['object_id']
            names = {oid: entry['encoded_name']}
            manager = {key: entry['label']}
            if oid == 76:
                names[75] = 'bluecurtain_1'
                manager['bluecurtain_1_280_com_chi_ini'] = {'beginner': 'Blue Drape'}
            bundle, data = entry['bundle_sha256'], entry['item_manager_sha256']
            bindings = reviewed_item_bindings(bundle, data)
            items, _, issues = parse_items(manager, names, bindings)
            self.assertFalse(issues)
            self.assertEqual(items[oid]['manager_key'], key)
            if oid == 76:
                self.assertEqual(items[75]['label'], 'Blue Drape')
            for b, m in [('changed', data), (bundle, 'changed')]:
                self.assertTrue(parse_items(manager, names, reviewed_item_bindings(b, m))[2])
            self.assertTrue(parse_items(manager, {**names, 999: names[oid]}, bindings)[2])

    def test_recheck_roster_is_exact(self):
        report = ROOT/'docs/validation/ordinary_incomplete_2026-11-07.csv'
        with report.open(encoding='utf-8-sig') as f:
            ids = {r['scene_id'] for r in csv.DictReader(f)
                   if r['new_build_retest_status'] != 'validated_snapshot'}
        with (ROOT/'data/recheck_133.csv').open(encoding='utf-8-sig') as f:
            rows = list(csv.reader(f))
        self.assertEqual(len(rows), 133)
        self.assertEqual({r[0] for r in rows}, ids | {'PuppetTheater', 'LunarLanding'})

    def test_local_contours_match_full_canvas_at_edges_and_overlaps(self):
        result = Image.new('L', (32, 27))
        expected = result.copy()
        for box in [(0, 0, 1, 1), (1, 1, 18, 16), (10, 9, 32, 27), (31, 0, 32, 2)]:
            mask = Image.new('L', result.size)
            mask.paste(255, box)
            _highlight_clue(result, mask, mask.getbbox())
            edge = ImageChops.subtract(mask.filter(ImageFilter.MaxFilter(5)), mask)
            glow = ImageChops.lighter(edge.point(lambda v: round(v*.9)),
                                      mask.point(lambda v: round(v*.25)))
            expected = ImageChops.lighter(expected, glow)
            self.assertEqual(result.tobytes(), expected.tobytes())

    def test_legacy_positions_and_hash_gate(self):
        from gardens.legacy_clues import sources, placement, load_clues
        records = sources()
        self.assertEqual(len(records), 6)
        for record in records.values():
            with self.assertRaises(ValueError):
                load_clues(b'changed', record['bundle_sha256'], record['manager_sha256'])
            for spec in record['sprites']:
                tag = bytes.fromhex(spec['tag'])
                self.assertEqual(placement(tag, spec), spec['position'])
                with self.assertRaises(ValueError):
                    placement(tag, dict(spec, position=[0, 0]))
                with self.assertRaises(ValueError):
                    placement(tag+tag, spec)

    def test_offstage_sheet_preserves_input_and_position(self):
        import tempfile
        from gardens.reveal import reveal_sheet
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            stage = Image.new('RGBA', (400, 200), 'navy')
            tile = Image.new('RGBA', (450, 200))
            tile.paste('red', (4, 30, 24, 50))
            tile.save(folder/'target_1.png')
            evidence = [dict(file='target_1.png', label='Test', object_id=1,
                             stage_box=[50,0,450,200])]
            name = reveal_sheet(stage, evidence, folder)
            self.assertEqual(name, 'scene_reveal.png')
            self.assertEqual(stage.getpixel((0, 0)), (0, 0, 128, 255))
            with Image.open(folder/name) as sheet:
                self.assertGreater(sheet.width, 450)
