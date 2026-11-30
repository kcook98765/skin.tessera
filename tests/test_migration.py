"""Synthetic sibling profiles only. No Kodi, media, or user configuration."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'script.tessera.layout'))
from resources.lib import migration
from resources.lib.canvasstore import MAX_BYTES, CanvasStore, encode, write_lock


def mosaic_canvas():
    # A v5 document independent of Tessera's encoder. Deliberately noncanonical
    # JSON, for verification of the original bytes as well as the decoded book.
    film = 'tile-' + '1' * 32
    random = 'tile-' + '2' * 32
    second = 'page-' + 'a' * 32
    pack = 'resource://resource.images.studio/Textures/Blue.png'
    pages = [
        {'id': 'home', 'name': 'Cinéma', 'focus': film,
         'tiles': [{'key': 'movies', 'x': 0, 'y': 0, 'width': 1, 'height': 2},
                   {'key': film, 'x': 2, 'y': 1, 'width': 2, 'height': 2}],
         'specs': {'movies': {'content': {'kind': 'shortcut', 'key': 'movies'}, 'action': 'none',
                              'appearance': {'preset': 'minimal'}},
                   film: {'content': {'kind': 'movie', 'title': 'Synthetic feature', 'year': 1927,
                                      'unique': {'imdb': 'tt0000001', 'mosaic': 'fixture-1'}},
                          'action': 'resume', 'appearance': {'theme': 'plum', 'fit': 'crop', 'art': 'cover',
                                                            'metadata': False, 'indicators': True}}},
         'background': {'scene': 'cinema', 'mode': 'focused', 'info_region': True, 'pack': pack},
         'defaults': {'preset': 'typeset', 'accent': 'gold', 'shade': 'soft'}},
        {'id': second, 'name': 'Queue', 'focus': random,
         'tiles': [{'key': random, 'x': 1, 'y': 3, 'width': 2, 'height': 1}],
         'specs': {random: {'content': {'kind': 'random-movie', 'actor': 'Fixture Artist', 'interval': 45},
                            'action': 'info', 'appearance': {'pack': pack}}},
         'defaults': {}, 'background': {'theme': 'teal'}},
    ]
    return json.dumps({'version': 5, 'active': second, 'wrap': True, 'reduced_motion': True,
                       'pages': pages}, indent=2, ensure_ascii=False).encode('utf-8')


class PlatformTests(unittest.TestCase):
    def test_unavailable_safe_file_operations_fail_before_opening_or_creating_files(self):
        with TemporaryDirectory(dir=Path(__file__).parent) as temp:
            parent = Path(temp)
            legacy = parent / 'script.mosaic.layout'
            store = CanvasStore(parent / 'script.tessera.layout')
            with patch.object(migration, '_CAN_READ', False), self.assertRaisesRegex(migration.MigrationError, 'unavailable'):
                migration.inspect_legacy(legacy)
            with patch.object(migration, '_CAN_PUBLISH', False), self.assertRaisesRegex(migration.MigrationError, 'unavailable'):
                migration.import_legacy(store, legacy)
            self.assertEqual(list(parent.iterdir()), [])


@unittest.skipUnless(migration._CAN_PUBLISH, 'descriptor-relative local filesystem operations required')
class MigrationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.parent = Path(temp.name) / 'addon_data'
        self.legacy = self.parent / 'script.mosaic.layout'
        self.target = self.parent / 'script.tessera.layout'
        self.legacy.mkdir(parents=True)
        self.src = self.legacy / 'canvas-v5.json'
        self.bak = self.legacy / 'canvas-v5.json.bak'
        self.raw = mosaic_canvas()
        self.src.write_bytes(self.raw)
        self.store = CanvasStore(self.target)

    def inspect(self, **kwargs):
        return migration.inspect_legacy(self.legacy, **kwargs)

    def migrate(self, **kwargs):
        return migration.import_legacy(self.store, self.legacy, **kwargs)

    def test_preview_and_cancel_are_read_only_even_with_other_legacy_files(self):
        (self.legacy / 'settings.xml').write_bytes(b'private config')
        self.bak.write_bytes(b'older canvas')
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.legacy.iterdir()}
        book, details = self.inspect()  # UI cancels here
        self.assertEqual((details.filename, details.page_count, details.tile_count), ('canvas-v5.json', 2, 3))
        self.assertEqual(book.page.name, 'Queue')
        self.assertFalse(self.target.exists())
        self.assertEqual(before, {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.legacy.iterdir()})

    def test_round_trip_preserves_every_property_original_bytes_and_sources(self):
        self.bak.write_bytes(b'other revision')
        (self.legacy / 'settings.xml').write_bytes(b'never copy this')
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.legacy.iterdir()}
        inspected, details = self.inspect()
        migrated = self.migrate(expected=details)
        self.assertEqual(migrated, inspected)
        self.assertEqual(CanvasStore(self.target).load(), (migrated, ''))
        self.assertEqual(json.loads(encode(migrated)), json.loads(self.raw))
        self.assertEqual(self.store.path.read_bytes(), self.raw)
        with self.assertRaises(migration.MigrationError):
            self.migrate()
        self.assertEqual(self.store.path.read_bytes(), self.raw)
        self.assertCountEqual(self.target.iterdir(), [self.store.path, self.store.lock_path])
        self.assertEqual(before, {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.legacy.iterdir()})

    def test_backup_requires_explicit_selection_and_its_own_validation(self):
        self.bak.write_bytes(self.raw)
        self.src.write_bytes(b'bad')
        with self.assertRaises(migration.MigrationError):
            self.inspect()
        self.src.unlink()
        with self.assertRaises(migration.MigrationError):
            self.migrate()
        book, details = self.inspect(use_backup=True)
        self.assertEqual(details.filename, 'canvas-v5.json.bak')
        self.bak.write_bytes(self.raw.replace(b'"version": 5', b'"version": 4'))
        with self.assertRaises(migration.MigrationError):
            self.migrate(use_backup=True)
        self.assertFalse(self.target.exists())
        self.bak.write_bytes(self.raw)
        self.assertEqual(self.migrate(use_backup=True, expected=details), book)
        self.assertFalse(self.src.exists())
        self.assertEqual(self.bak.read_bytes(), self.raw)

    def test_confirm_can_bind_exact_source_bytes_and_selection(self):
        _, details = self.inspect()
        self.src.write_bytes(self.raw + b'\n')  # same book, different revision
        with self.assertRaisesRegex(migration.MigrationError, 'changed'):
            self.migrate(expected=details)
        self.bak.write_bytes(self.raw)
        with self.assertRaisesRegex(migration.MigrationError, 'changed'):
            self.migrate(use_backup=True, expected=details)
        self.assertFalse(self.target.exists())

    def test_invalid_version_fields_geometry_and_oversize_never_create_a_target(self):
        for data in (b'{', b'[]', b'\xff', b'[' * 5000 + b']' * 5000, self.raw + b' ' * MAX_BYTES,
                     self.raw.replace(b'"version": 5', b'"version": 4'),
                     self.raw.replace(b'"version": 5', b'"version": 5, "version": 5'),
                     self.raw.replace(b'"x": 2', b'"x": -1'), self.raw.replace(b'"year": 1927', b'"file": "smb://private"')):
            self.src.write_bytes(data)
            with self.subTest(size=len(data)), self.assertRaises(migration.MigrationError) as raised:
                self.migrate()
            self.assertNotIn(str(self.legacy), str(raised.exception))
            self.assertNotIn('smb://', str(raised.exception))
            self.assertFalse(self.target.exists())
            self.assertEqual(self.src.read_bytes(), data)

    def test_refuse_any_preexisting_target_entry_without_creating_even_a_lock(self):
        self.target.mkdir()
        for name in ('canvas-v5.json', 'canvas-v5.json.bak', 'canvas-v4.json', 'canvas.json.bak',
                     'layout.json', 'layout.json.bak', 'settings.xml', '.layout-interrupted', 'unknown.cfg',
                     self.store.lock_path.name):
            p = self.target / name
            p.write_bytes(b'broken or unfinished')
            with self.subTest(name=name), self.assertRaises(migration.MigrationError):
                self.migrate()
            self.assertEqual(list(self.target.iterdir()), [p])
            self.assertEqual(p.read_bytes(), b'broken or unfinished')
            p.unlink()

    def test_only_exact_local_sibling_roots(self):
        other = CanvasStore(self.parent.parent / self.target.name)
        with self.assertRaises(migration.MigrationError):
            migration.import_legacy(other, self.legacy)
        for path in (Path('smb://host/share') / self.legacy.name, Path('//host/share') / self.legacy.name,
                     Path(self.legacy.name), self.parent / 'x' / '..' / self.legacy.name, self.target):
            with self.subTest(path=path), self.assertRaises(migration.MigrationError):
                migration.inspect_legacy(path)
        alias = self.parent.parent / 'alias'
        alias.symlink_to(self.parent, target_is_directory=True)
        with self.assertRaises(migration.MigrationError):
            migration.inspect_legacy(alias / self.legacy.name)
        self.assertFalse(self.target.exists())

    def test_links_and_special_files_cannot_redirect_reads_writes_or_locks(self):
        elsewhere = self.parent.parent / 'outside'
        elsewhere.mkdir()
        outside = elsewhere / self.src.name
        outside.write_bytes(self.raw)
        self.src.unlink()
        self.src.symlink_to(outside)
        with self.assertRaises(migration.MigrationError):
            self.migrate()
        self.src.unlink()
        os.mkfifo(self.src)
        with self.assertRaises(migration.MigrationError):
            self.inspect()
        self.src.unlink()
        self.legacy.rmdir()
        self.legacy.symlink_to(elsewhere, target_is_directory=True)
        with self.assertRaises(migration.MigrationError):
            self.inspect()
        self.legacy.unlink()
        self.legacy.mkdir()
        self.src.write_bytes(self.raw)
        self.target.symlink_to(elsewhere, target_is_directory=True)
        with self.assertRaises(migration.MigrationError):
            self.migrate()
        self.target.unlink()
        self.target.mkdir()
        for path in (self.store.path, self.store.lock_path):
            path.symlink_to(elsewhere / 'missing')
            with self.assertRaises(migration.MigrationError):
                self.migrate()
            self.assertTrue(path.is_symlink())
            path.unlink()
        self.assertEqual(list(elsewhere.iterdir()), [outside])
        self.assertEqual(outside.read_bytes(), self.raw)

    def test_interrupted_publication_leaves_no_partial_canvas_and_can_retry(self):
        with patch.object(migration.os, 'link', side_effect=OSError('private path')), self.assertRaises(
                migration.MigrationError) as raised:
            self.migrate()
        self.assertNotIn('private path', str(raised.exception))
        self.assertEqual(list(self.target.iterdir()), [self.store.lock_path])
        self.assertEqual(self.src.read_bytes(), self.raw)
        self.migrate()
        self.assertEqual(self.store.path.read_bytes(), self.raw)

    def test_shared_lock_excludes_import_and_editor_in_both_directions(self):
        editor = CanvasStore(self.target)
        old, revision = editor.snapshot()
        self.target.mkdir()
        with write_lock(editor.lock_path), self.assertRaisesRegex(migration.MigrationError, 'busy'):
            self.migrate()
        link = os.link

        def during_import(*args, **kwargs):
            with self.assertRaises(BlockingIOError):
                editor.save_if_unchanged(old, revision)
            link(*args, **kwargs)

        with patch.object(migration.os, 'link', side_effect=during_import):
            self.migrate()
        with self.assertRaisesRegex(OSError, 'changed'):
            editor.save_if_unchanged(old, revision)
        self.assertEqual(self.store.path.read_bytes(), self.raw)

    def test_target_revision_rechecked_after_acquiring_lock(self):
        editor = CanvasStore(self.target)
        old, rev = editor.snapshot()

        @contextmanager
        def editor_wins(lock):
            editor.save_if_unchanged(old, rev)
            with write_lock(lock):
                yield

        with patch.object(migration, 'write_lock', editor_wins), self.assertRaises(migration.MigrationError):
            self.migrate()
        self.assertEqual(self.store.path.read_bytes(), encode(old))
        self.assertFalse(self.store.backup_path.exists())

    def test_no_replace_if_primary_appears_at_publication(self):
        link = os.link

        def race(*args, **kwargs):
            self.store.path.write_bytes(b'concurrent data')
            link(*args, **kwargs)

        with patch.object(migration.os, 'link', side_effect=race), self.assertRaises(migration.MigrationError):
            self.migrate()
        self.assertEqual(self.store.path.read_bytes(), b'concurrent data')
        self.assertCountEqual(self.target.iterdir(), [self.store.path, self.store.lock_path])
