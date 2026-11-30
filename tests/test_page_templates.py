"""Page creation stages full editable layouts and preserves the 0.4.1 document."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'script.tessera.layout'))
from resources.lib.canvas import Book, Canvas
from resources.lib.canvasstore import CanvasStore, decode, encode, reference
from resources.lib.presets import FACTORY
from resources.lib.templates import TEMPLATES


class TemplateTests(unittest.TestCase):
    def test_template_preview_keeps_existing_content_and_cancels_exactly(self):
        initial = Book.from_grid(FACTORY)
        canvas = Canvas(initial)
        for key, template in TEMPLATES.items():
            with self.subTest(template=template.label):
                self.assertTrue(canvas.add_page(template.label, template=key))
                self.assertTrue(canvas.pending)
                self.assertEqual(canvas.book.pages[0], initial.page)
                self.assertEqual(canvas.page.grid.tiles, template.tiles)
                self.assertEqual(canvas.page.background, {'scene': template.scene})
                self.assertEqual(decode(encode(canvas.book)), canvas.book)
                canvas.cancel()
                self.assertIs(canvas.book, initial)
        self.assertFalse(canvas.add_page('Unknown', template='unknown'))

    def test_existing_v4_canvas_is_only_a_read_source(self):
        with TemporaryDirectory() as tmp:
            old_path = Path(tmp) / 'canvas-v4.json'
            initial = Book.from_grid(FACTORY)
            old_raw = json.dumps(dict(json.loads(encode(initial)), version=4)).encode()
            old_path.write_bytes(old_raw)
            store = CanvasStore(tmp)
            canvas = Canvas(store.load()[0])
            self.assertEqual(canvas.book, initial)
            self.assertFalse(store.path.exists())
            canvas.add_page('Cinema', template='cinema')
            self.assertFalse(store.path.exists())
            canvas.commit(store.save)
            self.assertEqual(old_path.read_bytes(), old_raw)
            self.assertEqual(store.load()[0], canvas.book)

    def test_living_reference_rejects_invalid_interval_or_combined_filters(self):
        reference({'kind': 'random-movie', 'actor': 'A Person', 'interval': 15})
        reference({'kind': 'recently-added-episodes', 'interval': 300})
        for ref in ({'kind': 'random-movie', 'interval': 1},
                    {'kind': 'random-movie', 'interval': True},
                    {'kind': 'random-movie', 'actor': 'A Person', 'genre': 'Drama'},
                    {'kind': 'random-show', 'genre': 'Drama'},
                    {'kind': 'recently-added-movies', 'path': 'https://example.test'}):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                reference(ref)
