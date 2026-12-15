import tempfile
import unittest
from types import SimpleNamespace
from PIL import Image, ImageDraw
from gardens.backgrounds import scattered
from gardens.download import DownloadError
from gardens.render import mode_options
from gardens.scenes import scene_kind
from render_scene import manager_for_preview


class ModeTests(unittest.TestCase):
    def test_explicit_modes(self):
        for mode in ('STD','FTD','FTO'):
            self.assertEqual(mode_options(scene_kind('Scene'+mode+'1'))['experimental_mode'],mode)
        self.assertEqual(scene_kind('ch452TourofTromsoADealInProgressLoop'),'STD')
        self.assertEqual(mode_options('ordinary'),{})

    def test_missing_manager_remains_an_error(self):
        with tempfile.TemporaryDirectory() as folder:
            args = (SimpleNamespace(item_manager_url='https://example.invalid/test'),folder,None,True)
            with self.assertRaises(DownloadError):
                manager_for_preview(*args,False)
            data,error=manager_for_preview(*args,True)
            self.assertEqual(data,{})
            self.assertIn('No verified cached',error)

    def test_structural_layer_is_preserved(self):
        layer=Image.new('L',(128,76))
        draw=ImageDraw.Draw(layer)
        for x in (10,35,70,100):
            draw.rectangle((x,20,x+8,27),fill=255)
        self.assertTrue(scattered(layer))
        draw.rectangle((0,40,127,44),fill=255)
        self.assertFalse(scattered(layer))
