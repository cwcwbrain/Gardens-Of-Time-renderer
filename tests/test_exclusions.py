import json
import tempfile
import unittest
from pathlib import Path

from exclude_objects import cached
from gardens.download import sha256
from gardens.exclusions import Selection


class ExclusionTests(unittest.TestCase):
    def test_invalid_and_unavailable_ids_fail(self):
        for bad in ('','-1','2/','*/3','1.1'):
            with self.assertRaises(ValueError):
                Selection([bad])
        with self.assertRaisesRegex(ValueError,'inactive'):
            Selection(['99']).selected()

    def test_duplicate_exclusions_normalized(self):
        selection=Selection(['3','03','3'])
        self.assertTrue(selection.record((3,),'art',1,'sprite'))
        self.assertFalse(selection.record((3,3),'child',0,'sprite'))
        self.assertEqual([row['id'] for row in selection.selected()],['3'])

    def test_cache_digest_must_match_actual_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/'bundles'/'sample.bundle'
            path.parent.mkdir()
            path.write_bytes(b'example')
            digest=sha256(path)
            Path(str(path)+'.verified.json').write_text(json.dumps({'sha256':digest}))
            self.assertEqual(cached(root,'bundles','bundle',digest),path)
            path.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                cached(root,'bundles','bundle',digest)
