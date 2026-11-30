"""Canvas transactions operate on complete pages, including specs and remembered focus."""

from dataclasses import replace
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

ADDON = Path(__file__).resolve().parents[1] / 'script.tessera.layout'
sys.path.insert(0, str(ADDON))
from resources.lib.canvas import MAX_PAGES, Book, Canvas, Page, instance_id
from resources.lib.canvasstore import MAX_BYTES, VERSION, CanvasStore, decode, encode, reference
from resources.lib.grid import GridState, Tile
from resources.lib.gridstore import GridStore
from resources.lib.layout import DEFAULT_ORDER
from resources.lib.presets import FACTORY, MINIMAL
from resources.lib.storage import LayoutStore

SECOND = 'page-' + '1'*32
MOVIE = {'content': {'kind': 'movie', 'title': 'Metropolis', 'unique': {'imdb': 'tt0017136'}, 'year': 1927},
         'action': 'resume', 'appearance': {'theme': 'plum', 'art': 'cover', 'metadata': False}}


class CanvasTests(unittest.TestCase):
    def test_custom_tile_and_page_duplication_preserve_source_and_mint_ids(self):
        key = instance_id()
        original = Page('home', 'Cinema', GridState((Tile(key, 0, 0, 2),)),
                        {key: MOVIE}, {'theme': 'plum'}, focus=key)
        c = Canvas(Book((original,), 'home'))
        result, duplicate = c.duplicate_tile(key)
        self.assertTrue(result)
        self.assertEqual(c.page.grid.tile(duplicate), Tile(duplicate, 2, 0, 2))
        self.assertEqual(c.page.specs[duplicate], MOVIE)
        c.commit(encode)
        self.assertTrue(c.duplicate_page())
        clone = c.page
        self.assertEqual(clone.name, 'Cinema copy')
        self.assertEqual(clone.background, original.background)
        self.assertTrue(set(clone.specs).isdisjoint(c.book.pages[0].specs))
        self.assertEqual(list(clone.specs.values()), [MOVIE, MOVIE])
        c.cancel()
        self.assertEqual(len(c.book.pages), 1)

    def test_single_page_does_not_wrap_to_itself(self):
        g = Canvas(replace(Book.from_grid(FACTORY), wrap=True))
        self.assertIsNone(g.navigate('live-tv', 'right'))
        self.assertEqual(g.page.name, 'Home')
        self.assertTrue(g.pickup('live-tv'))
        preview = g.book
        self.assertFalse(g.move('right'))
        self.assertIs(g.book, preview)

    def test_interior_collision_never_transfers_even_with_free_neighbour(self):
        for direction, x in [('left', 0), ('right', 3)]:
            a = Page('home', 'First', GridState((Tile('movies', 1, 1, 2, 2),
                     Tile('music', x, 1), Tile('games', x, 2))))
            c = Canvas(Book((a, Page(SECOND, 'Empty', GridState(()))), a.id, wrap=True))
            c.pickup('movies')
            before = c.book
            self.assertFalse(c.move(direction))
            self.assertIs(c.book, before)
            self.assertEqual(c.held, 'movies')

    def test_transfer_from_actual_boundary_reserves_a_free_edge_rectangle(self):
        key = instance_id()
        a = Page('home', 'First', GridState((Tile(key, 2, 1, 2, 2), Tile('music', 1, 1), Tile('games', 1, 2))),
                 {key: MOVIE}, focus=key)
        b = Page(SECOND, 'Second', GridState((Tile('movies', 0, 1),)), focus='movies')
        original = Book((a, b), a.id)
        c = Canvas(original)
        self.assertTrue(c.pickup(key))
        self.assertTrue(c.move('right'))
        self.assertEqual(c.page.grid.tile(key), Tile(key, 0, 2, 2, 2))
        self.assertEqual(c.page.specs[key], MOVIE)
        self.assertNotIn(key, c.book.pages[0].specs)
        self.assertEqual(c.saved, original)
        preview = c.book
        with self.assertRaises(OSError):
            c.commit(Mock(side_effect=OSError()))
        self.assertIs(c.book, preview)
        self.assertEqual(c.cancel(), key)
        self.assertEqual(c.book, original)
        c.pickup(key)
        c.move('right')
        writes = []
        self.assertTrue(c.commit(writes.append))
        self.assertEqual(decode(encode(writes[-1])), preview)
        self.assertTrue(c.undo(writes.append))
        self.assertEqual(writes[-1], original)

    def test_transfer_rejects_duplicate_or_full_entry_edge_without_side_effects(self):
        a = Page('home', 'First', GridState((Tile('movies', 0, 0, 2, 2),)))
        for tiles in [(Tile('movies', 0, 0),), (Tile('music', 3, 0, 1, 2), Tile('addons', 3, 2, 1, 2))]:
            b = Page(SECOND, 'Other', GridState(tiles))
            c = Canvas(Book((a, b), a.id, wrap=True))
            self.assertTrue(c.pickup('movies'))
            snapshot = c.book
            self.assertFalse(c.move('left'))
            self.assertIs(c.book, snapshot)
            self.assertEqual(c.held, 'movies')

    def test_last_page_and_page_limit_survive_cancel_and_undo(self):
        c = Canvas(Book.from_grid(MINIMAL))
        self.assertFalse(c.remove_page())
        for i in range(1, MAX_PAGES):
            self.assertTrue(c.add_page(str(i)))
            c.commit(encode)
        full = c.book
        self.assertFalse(c.add_page('Excess'))
        self.assertEqual(c.book, full)
        self.assertTrue(c.reorder(0))
        self.assertEqual(c.book.pages[0].id, full.active)
        c.commit(encode)
        self.assertTrue(c.remove_page())
        c.cancel()
        self.assertEqual(c.book.active, full.active)
        c.undo(encode)
        self.assertEqual(c.book, full)


class CanvasStoreTests(unittest.TestCase):
    def test_v3_import_does_not_replace_previous_version_files(self):
        original = Book.from_grid(MINIMAL)
        legacy = json.dumps(dict(json.loads(encode(original)), version=3)).encode()
        old = self.profile / 'canvas.json'
        old.write_bytes(legacy)
        self.assertEqual(self.store.load(), (original, ''))
        self.assertFalse(self.store.path.exists())
        model = Canvas(original)
        model.add_page('New')
        model.commit(self.store.save)
        self.assertEqual(old.read_bytes(), legacy)
        self.assertEqual(json.loads(self.store.path.read_bytes())['version'], VERSION)

    def test_open_store_refuses_to_overwrite_a_later_saved_revision(self):
        original = Book.from_grid(MINIMAL)
        self.store.save(original)
        stale = CanvasStore(self.profile)
        self.assertEqual(stale.load()[0], original)
        changed = replace(original, pages=(replace(original.page, name='Later'),))
        self.store.save(changed)
        with self.assertRaisesRegex(OSError, 'changed in another window'):
            stale.save(original)
        self.assertEqual(CanvasStore(self.profile).load()[0], changed)

    def test_context_snapshot_binds_the_exact_migration_source(self):
        initial = Book.from_grid(MINIMAL)
        legacy = self.profile / 'canvas.json'
        legacy.write_bytes(json.dumps(dict(json.loads(encode(initial)), version=3)).encode())
        book, revision = self.store.snapshot()
        legacy.write_bytes(legacy.read_bytes() + b'\n')
        with self.assertRaisesRegex(OSError, 'changed in another window'):
            self.store.save_if_unchanged(book, revision)
        self.assertFalse(self.store.path.exists())

    def test_visual_options_round_trip_and_remain_allowlisted(self):
        original = Book.from_grid(MINIMAL)
        themed = replace(original.page, background={'scene': 'cinema', 'mode': 'focused', 'shade': 'soft'},
                         defaults={'preset': 'progress', 'accent': 'ice', 'indicators': True, 'fit': 'crop'})
        book = replace(original, pages=(themed,))
        self.assertEqual(decode(encode(book)), book)
        for category, options in [('background', {'mode': 'https://local.invalid/'}),
                                  ('defaults', {'preset': 'unknown'}),
                                  ('defaults', {'indicators': 1})]:
            invalid = replace(themed, **{category: options})
            with self.subTest(category=category), self.assertRaises(ValueError):
                encode(replace(book, pages=(invalid,)))

    def test_typed_media_identities_round_trip_without_widening_legacy_fields(self):
        examples = [
            {'kind': 'song', 'title': 'Single', 'album': 'Record', 'artist': 'Trio', 'year': 2020,
             'unique': {'musicbrainztrackid': 'track-1'}},
            {'kind': 'album', 'title': 'Record', 'unique': {'musicbrainzalbumid': 'album-1'}},
            {'kind': 'music-artist', 'title': 'Trio', 'unique': {'musicbrainzartistid': 'artist-1'}},
            {'kind': 'musicvideo', 'title': 'Live', 'year': 2021, 'artist': 'Trio'},
            {'kind': 'recording', 'title': 'Concert', 'date': '2024-11-12 13:12:11'},
        ]
        for ref in examples:
            key = instance_id()
            p = Page('home', 'Media', GridState((Tile(key, 0, 0),)), {key: dict(MOVIE, content=ref)})
            self.assertEqual(decode(encode(Book((p,), p.id))).page.specs[key]['content'], ref)
        bad = [dict(examples[0], album=3), dict(examples[1], unique={'musicbrainztrackid': 'wrong-type'}),
               dict(examples[4], date='x'*33), dict(examples[2], title=''),
               {'kind': 'tvshow', 'title': 'Series', 'season': 3}, {'kind': 'movie', 'title': 'Film', 'artist': 'A'},
               {'kind': 'movie', 'title': 'Film', 'unique': {'extension': 'abc'}},
               {'kind': 'genre', 'name': ['Drama']}, {'kind': 'date', 'text': 'command'},
               {'kind': 'spacer', 'path': 'anything'}]
        for ref in bad + [{'kind': v} for v in (None, 0, [], {})]:
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                reference(ref)

    def setUp(self):
        temp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.profile = Path(temp.name)
        self.store = CanvasStore(self.profile)

    def test_lazy_migration_never_overwrites_v1_v2_or_legacy_backup(self):
        v1, v2 = LayoutStore(self.profile), GridStore(self.profile)
        for legacy in (lambda: v1.save(DEFAULT_ORDER[::-1]), lambda: v2.save(replace(MINIMAL, reduced_motion=True))):
            legacy()
            before = {p: p.read_bytes() for p in self.profile.iterdir()}
            grid = v2.load()[0]
            book, notice = self.store.load()
            self.assertEqual((book, notice), (Book.from_grid(grid), ''))
            self.assertFalse(self.store.path.exists())
            self.store.save(book)
            self.assertEqual(self.store.load(), (book, ''))
            self.assertEqual({p: p.read_bytes() for p in before}, before)
            self.store.path.unlink()

    def test_recovery_keeps_last_valid_whole_book_and_retries_failed_save(self):
        self.store.save(Book.from_grid(MINIMAL))
        a = self.store.path.read_bytes()
        c = Canvas(self.store.load()[0])
        c.add_page('Theatre', sample=True)
        c.commit(self.store.save)
        b = self.store.path.read_bytes()
        self.assertNotEqual(a, b)
        self.assertEqual(self.store.backup_path.read_bytes(), a)
        self.store.path.write_bytes(b'broken')
        book, notice = self.store.load()
        self.assertTrue(notice)
        self.assertEqual(book, Book.from_grid(MINIMAL))
        self.assertEqual(self.store.path.read_bytes(), b'broken')
        self.store.save(c.book)
        self.assertEqual(self.store.backup_path.read_bytes(), a)
        c.remove_page()
        replace_file = os.replace

        def fail_primary(src, dest):
            if dest == self.store.path:
                raise OSError('simulated failure')
            replace_file(src, dest)

        with patch('resources.lib.gridstore.os.replace', side_effect=fail_primary), self.assertRaises(OSError):
            c.commit(self.store.save)
        self.assertEqual(self.store.path.read_bytes(), b)
        self.assertTrue(c.pending)
        self.assertCountEqual(self.profile.iterdir(), [self.store.path, self.store.backup_path, self.store.lock_path])
        c.commit(self.store.save)
        self.assertEqual(self.store.load()[0], c.book)

    def test_whole_document_validation_rejects_unsafe_or_inconsistent_pages(self):
        key = instance_id()
        page = Page('home', 'Cinema', GridState((Tile(key, 0, 0),)), {key: MOVIE}, focus=key)
        book = Book((page,), page.id)
        self.store.save(book)
        original = self.store.path.read_bytes()
        doc = json.loads(original)
        p = doc['pages'][0]
        def with_page(**changes):
            return {**doc, 'pages': [{**p, **changes}]}
        wrong = [dict(doc, pages=[]), dict(doc, pages=[p, p]), dict(doc, pages=[p, dict(p, id=SECOND)]),
                 dict(doc, active=SECOND), dict(doc, wrap=1), dict(doc, version=3.0),
                 with_page(focus='movies'), with_page(specs={}), with_page(id='../bad'),
                 with_page(background={'theme': 'red'}), with_page(defaults={'metadata': 1}),
                 with_page(tiles=[*p['tiles'], dict(p['tiles'][0], key='movies')])]
        for ref in ({'kind': 'unknown'}, {'kind': 'movie', 'title': 'Film', 'file': 'file:///tmp/movie'},
                    {'kind': 'clock', 'art': 'image://secret'}, {'kind': 'movie', 'title': 'Film', 'year': True},
                    {'kind': 'movie', 'title': 'Film', 'unique': {'id': '../path'}}):
            wrong.append(with_page(specs={key: dict(MOVIE, content=ref)}))
        for pack in ('https://host/image.jpg', 'resource://other/file.png', 'resource://resource.images.a/../x.png',
                     'resource://resource.images.a/%2e%2e/x.png', 'resource://resource.images.a/f.txt'):
            wrong.append(with_page(background={'pack': pack}))
        wrong.append(with_page(specs={key: dict(MOVIE, action='RunScript(example)')}))
        invalid = [json.dumps(obj).encode() for obj in wrong]
        version = b'"version":' + str(VERSION).encode()
        invalid += [original.replace(version, version + b',' + version), b'x'*(MAX_BYTES+1)]
        for data in invalid:
            with self.subTest(prefix=data[:80]), self.assertRaises(ValueError):
                decode(data)
        with self.assertRaises(ValueError):
            self.store.save(book.update(replace(page, specs={})))
        self.assertEqual(self.store.path.read_bytes(), original)
        self.assertFalse(self.store.backup_path.exists())

    def test_legacy_store_rejects_generated_keys_even_if_geometry_is_valid(self):
        grid = GridState((Tile(instance_id(), 0, 0),))
        store = GridStore(self.profile, FACTORY)
        with self.assertRaises(ValueError):
            store.save(grid)
        record = vars(grid.tiles[0])
        store.path.write_text(json.dumps({'version': 2, 'tiles': [record], 'reduced_motion': False}))
        self.assertEqual(store.load()[0], FACTORY)
        self.assertTrue(store.load()[1])
