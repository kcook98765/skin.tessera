"""The native importer previews before opening any target file for writing."""

from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'script.tessera.layout'))
from resources.lib.canvas import Book
from resources.lib.canvasstore import CanvasStore, encode
from resources.lib.migration import MigrationError
from resources.lib.migration_ui import import_canvas
from resources.lib.presets import FACTORY


class ImportConfirmationTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        parent = Path(directory.name) / 'addon_data'
        self.source = parent / 'script.mosaic.layout'
        self.source.mkdir(parents=True)
        self.target = parent / 'script.tessera.layout'
        self.store = CanvasStore(self.target)
        self.book = Book.from_grid(FACTORY)

    def test_declining_valid_preview_creates_no_destination(self):
        raw = encode(self.book)
        (self.source / 'canvas-v5.json').write_bytes(raw)
        dialog = Mock()
        dialog.yesno.return_value = False
        self.assertIsNone(import_canvas(self.store, self.source, dialog))
        dialog.yesno.assert_called_once()
        self.assertFalse(self.target.exists())
        self.assertEqual((self.source / 'canvas-v5.json').read_bytes(), raw)

    def test_existing_malformed_destination_is_preserved_without_confirmation(self):
        self.target.mkdir()
        self.store.path.write_bytes(b'invalid saved data')
        dialog = Mock()
        with self.assertRaisesRegex(MigrationError, 'already exist'):
            import_canvas(self.store, self.source, dialog)
        dialog.yesno.assert_not_called()
        self.assertEqual(self.store.path.read_bytes(), b'invalid saved data')
