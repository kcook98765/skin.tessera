"""Profile artwork trust boundary and content-addressed canvas transactions."""

from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from tests.test_motion import ADDON, MEDIA
from resources.lib import artwork_store as art
from resources.lib.canvasstore import CanvasStore, appearance


class ArtworkTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = CanvasStore(self.root)

    def test_browse_paths_are_lexical_local_and_translation_is_revalidated(self):
        translate = Mock(return_value=str(self.root / 'local.JPEG'))
        for invalid in ('smb://user:secret@host/share/p.png', 'nfs://host/p.png', 'ftp://host/p.png',
                        'http://host/p.png', '//host/share/p.png', r'\\host\share\p.png', 'relative.png',
                        'file:///p.png', 'image:///p.png', 'special://profile/../outside.png',
                        'special://profile/%2e%2e/out.png', 'special://profile/smb://host/out.png',
                        'special://skin/p.png', 'special://profile/a\\b.png', 'multipath://p.png'):
            with self.subTest(invalid=invalid):
                self.assertIsNone(art.source_path(invalid, translate))
        translate.assert_not_called()
        chosen = 'special://profile/Pictures/photo.jpeg'
        self.assertEqual(art.source_path(chosen, translate), self.root / 'local.JPEG')
        translate.assert_called_once_with(chosen)
        for invalid in ('//host/p.png', 'smb://host/p.png', str(self.root / 'movie.mkv')):
            translate.return_value = invalid
            self.assertIsNone(art.source_path(chosen, translate))

    def test_persisted_assets_cannot_be_paths_and_icon_packs_are_role_filtered(self):
        valid = 'a'*64 + '.png'
        icon = 'resource://resource.images.skinicons.classicwhite/icons/Movies.png'
        background = 'resource://resource.images.skinbackgrounds.titanium/library.jpg'
        appearance({'pack': background, 'local_art': valid}, background=True)
        appearance({'local_art': valid, 'icon': icon})
        appearance({'icon': valid})
        for field, values in (('local_art', ('../' + valid, '/tmp/' + valid, 'file://' + valid,
                                             'special://profile/' + valid, 'b'*64 + '.jpeg', valid.upper())),
                              ('icon', (background, icon.replace('/icons/', '/../'), 'https://a/b.png',
                                        {'path': valid}, None))):
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    appearance({field: value})
        with self.assertRaises(ValueError):
            appearance({'icon': icon}, background=True)

    def test_jpeg_is_copied_in_profile_by_digest_and_repeated_import_reuses_it(self):
        original = self.root / 'original name.jpeg'
        data = (ADDON / 'resources/fanart.jpg').read_bytes()
        original.write_bytes(data)
        pending = art.PendingImage('special://profile/original name.jpeg', lambda _: str(original))
        self.addCleanup(pending.close)
        self.assertEqual(pending.id, sha256(data).hexdigest() + '.jpg')
        original.unlink()
        self.assertEqual(pending.path.read_bytes(), data)
        self.assertFalse(self.store.artwork.directory.exists())
        book, _ = self.store.load()
        edited = book.update(replace(book.page, background={'local_art': pending.id}, defaults={'icon': pending.id}))
        self.store.save_with_artwork(edited, pending)
        asset = Path(self.store.artwork.resolve(pending.id))
        with patch.object(art.os, 'link', side_effect=AssertionError('already published')):
            self.store.save_with_artwork(edited, pending)
        self.assertEqual(self.store.artwork.choices(), [(pending.id, str(asset))])
        self.assertEqual(asset.read_bytes(), data)
        self.assertEqual(CanvasStore(self.root).load()[0], edited)
        self.assertNotIn(b'original name', self.store.path.read_bytes())
        self.assertNotIn(str(self.root).encode(), self.store.path.read_bytes())

    def test_stale_revision_does_not_publish_artwork(self):
        book, _ = self.store.load()
        other = CanvasStore(self.root)
        other.save(replace(book, wrap=True))
        pending = art.PendingImage(str(MEDIA / 'tessera-movies.png'), lambda _: None)
        self.addCleanup(pending.close)
        candidate = book.update(replace(book.page, background={'local_art': pending.id}))
        with self.assertRaises(OSError):
            self.store.save_with_artwork(candidate, pending)
        self.assertFalse(self.store.artwork.directory.exists())
        self.assertEqual(other.load()[0], replace(book, wrap=True))

    def test_profile_budget_leaves_the_saved_canvas_unchanged(self):
        book, _ = self.store.load()
        self.store.save(book)
        before = self.store.path.read_bytes()
        pending = art.PendingImage(str(MEDIA / 'tessera-movies.png'), lambda _: None)
        self.addCleanup(pending.close)
        candidate = book.update(replace(book.page, background={'local_art': pending.id}))
        with patch.object(art, 'MAX_PROFILE_BYTES', 1), self.assertRaisesRegex(ValueError, 'storage limit'):
            self.store.save_with_artwork(candidate, pending)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.store.artwork.choices(), [])

    def test_disguised_truncated_oversized_and_link_endpoints_are_rejected(self):
        source = self.root / 'source.png'
        data = (MEDIA / 'tessera-movies.png').read_bytes()
        for malformed in (b'<html>not an image</html>', data[:-8]):
            source.write_bytes(malformed)
            with self.assertRaises(ValueError):
                art.PendingImage(str(source), lambda _: None)
        source.write_bytes(data)
        with patch.object(art, 'MAX_BYTES', len(data)-1), self.assertRaises(ValueError):
            art.PendingImage(str(source), lambda _: None)
        with patch.object(art, 'MAX_PIXELS', 1), self.assertRaises(ValueError):
            art.PendingImage(str(source), lambda _: None)
        pending = art.PendingImage(str(source), lambda _: None)
        self.addCleanup(pending.close)
        directory = self.store.artwork.directory
        directory.mkdir()
        target = directory / pending.id
        try:
            target.symlink_to(source)
        except OSError:
            self.skipTest('symbolic links unavailable')
        self.assertEqual(self.store.artwork.resolve(pending.id), '')
        self.assertEqual(self.store.artwork.choices(), [])
        with self.assertRaises(ValueError):
            self.store.artwork.publish(pending)
        self.assertTrue(target.is_symlink())
        self.assertEqual(source.read_bytes(), data)
