"""Visual option payloads and selection mapping, without starting Kodi."""

from dataclasses import replace
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from urllib.parse import quote

ADDON = Path(__file__).resolve().parents[1] / 'script.tessera.layout'
MEDIA = ADDON / 'resources/skins/Default/media'
sys.path.insert(0, str(ADDON))

from resources.lib import adding, editor, preview_options as options, styles
from resources.lib.canvas import Book, Canvas, MAX_PAGES, Page
from resources.lib.grid import FOOTPRINTS, GridState, Tile
from resources.lib.templates import TEMPLATES

KEY = 'tile-' + 'a'*32
MOVIE = {'kind': 'movie', 'title': 'Sample film', 'year': 2020}
ACTOR = {'kind': 'actor', 'name': 'Sample actor'}


class PayloadTests(unittest.TestCase):
    def test_footprints_use_row_major_cells_and_keep_wide_and_tall_distinct(self):
        color = options.ACCENT_COLORS['mint']
        for size, filled in zip(FOOTPRINTS, ((0,), (0, 1), (0, 4), (0, 1, 4, 5))):
            with self.subTest(size=size):
                cells = options.footprint_preview(*size, color)['cells']
                self.assertEqual(cells, tuple(color if i in filled else '' for i in range(16)))
        self.assertRegex(color, r'^[0-9A-F]{8}$')

    def test_page_preview_counts_spacers_and_uses_resolved_tile_colors(self):
        state = GridState((Tile('movies', 1, 0, 2, 2), Tile(KEY, 3, 3)))
        page = Page('home', 'Sample', state, specs={KEY: {'content': {'kind': 'spacer'},
                    'action': 'none', 'appearance': {'theme': 'amber'}}},
                    background={'scene': 'music', 'theme': 'teal'})
        preview = options.page_preview(page)
        self.assertEqual(preview['detail'], '11 free cells')
        self.assertEqual(preview['color'], options.THEME_COLORS['teal'])
        self.assertEqual(preview['cells'], tuple(options.THEME_COLORS['plum'] if i in (1, 2, 5, 6)
                                               else options.THEME_COLORS['amber'] if i == 15 else ''
                                               for i in range(16)))
        changed = options.scene_preview(page, 'cinema')
        self.assertEqual(changed['color'], preview['color'])  # explicit background masks the scene
        self.assertEqual(changed['cells'][1], options.THEME_COLORS['amber'])

    def test_template_previews_match_the_candidate_layouts(self):
        book = Book.from_grid(GridState(()))
        for name in (*TEMPLATES, 'clock'):
            with self.subTest(template=name):
                canvas = Canvas(book)
                canvas.add_page('Sample', sample=name == 'clock', template=None if name == 'clock' else name)
                self.assertEqual(options.template_preview(name)['cells'], options.page_preview(canvas.page)['cells'])
                self.assertIs(canvas.saved, book)

    def test_art_modes_use_existing_local_variants_and_keep_native_semantics(self):
        cover = '/local/source art.jpg'
        wrapped = 'image://' + quote(cover, safe='') + '/'
        view = SimpleNamespace(fanart='/local/fanart.jpg', clearlogo='/local/logo.png')
        exists = Mock(return_value=True)
        art = options.source_art(view, wrapped, exists)
        self.assertEqual([call.args[0] for call in exists.call_args_list], [cover, view.fanart, view.clearlogo])
        for mode, image in [('auto', wrapped), ('cover', wrapped), ('native', wrapped),
                            ('fanart', view.fanart), ('clearlogo', view.clearlogo), ('none', None)]:
            with self.subTest(mode=mode):
                style = styles.resolve({}, {}, {'art': mode}, MOVIE)
                preview = options.artwork_preview(style, art)
                self.assertEqual(preview.get('image'), image)
                if mode == 'native':
                    self.assertIn('same source image as Auto', preview['detail'])

    def test_missing_and_restricted_art_falls_back_without_probing_remote_paths(self):
        view = SimpleNamespace(fanart='image://https%3A%2F%2Fexample.invalid%2Fback.jpg/',
                               clearlogo='/missing/logo.png')
        cover = '/local/cover.jpg'
        exists = Mock(side_effect={cover, '/exists/other.png'}.__contains__)
        art = options.source_art(view, cover, exists)
        self.assertEqual([call.args[0] for call in exists.call_args_list], [cover, view.clearlogo])
        for mode, expected in [('fanart', 'source art as backdrop'), ('clearlogo', 'using source art')]:
            preview = options.artwork_preview(styles.resolve({}, {}, {'art': mode}, MOVIE), art)
            self.assertEqual(preview['image'], cover)
            self.assertIn(expected, preview['detail'])
        art = options.source_art(view, 'smb://host/cover.jpg', exists)
        preview = options.artwork_preview(styles.resolve({}, {}, {'art': 'fanart'}, MOVIE), art)
        self.assertNotIn('image', preview)
        self.assertIn('tile icon or color', preview['detail'])

    def test_approximate_preset_preview_respects_inheritance_and_art_masks(self):
        style = styles.resolve({'scene': 'music'}, {}, {}, MOVIE)
        preview = options.preset_preview(style, default=True)
        self.assertEqual(preview['color'], options.THEME_COLORS['plum'])
        self.assertIn('Inherits Poster', preview['detail'])
        self.assertIn('artwork not sampled', preview['detail'])
        self.assertNotIn('image', preview)
        style = styles.resolve({}, {'art': 'none'}, {'preset': 'showcase'}, MOVIE)
        preview = options.preset_preview(style, SimpleNamespace(cover='/local/cover.jpg', fanart='/local/back.jpg'))
        self.assertIn('No artwork', preview['detail'])
        self.assertNotIn('image', preview)


class DestinationTests(unittest.TestCase):
    def setUp(self):
        tiles = tuple(Tile(key, x, y, 2, 2) for key, x, y in (
            ('movies', 0, 0), ('music', 2, 0), ('games', 0, 2), ('videos', 2, 2)))
        self.full = Page('home', 'Full page', GridState(tiles))
        self.shelf = Page('page-' + '1'*32, 'Shelf', GridState((Tile('music', 0, 0, 2, 1),)))
        self.active = Page('page-' + '2'*32, 'Active', GridState(()), defaults={'preset': 'portrait'})
        self.book = Book((self.full, self.shelf, self.active), self.active.id)
        self.dialog = Mock(input=Mock(return_value='New page'), yesno=Mock(return_value=True))

    def test_destination_preselect_and_choice_use_filtered_indices_without_overwriting(self):
        callback = Mock(side_effect=[0, 2])
        preview = adding.choose_preview(self.book, MOVIE, self.dialog, lambda _: (), visual_choose=callback)
        caption, labels, previews, selected = callback.call_args_list[0].args
        self.assertIn('free space', caption)
        self.assertEqual(labels, ['2. Shelf · 14 free cells', '3. Active · Current page · 16 free cells',
                                  'Create a new page…'])
        self.assertEqual(len(labels), len(previews))
        self.assertEqual(selected, 1)
        self.assertIn('Full: page 1', previews[0]['detail'])
        self.assertEqual([i for i, color in enumerate(previews[0]['cells']) if color], [0, 1])
        self.assertEqual(preview.page_id, self.shelf.id)
        self.assertIs(preview.book.page, self.active)
        page = preview.book.pages[1]
        self.assertEqual(page.grid.tile('music'), self.shelf.grid.tile('music'))
        self.assertEqual(page.grid.tile(preview.tile_ids[0]).x, 2)
        self.assertEqual(page.specs[preview.tile_ids[0]]['appearance'], {'preset': 'poster'})
        self.dialog.select.assert_not_called()
        self.dialog.yesno.assert_called_once()

    def test_full_active_page_does_not_shift_new_and_generated_rows(self):
        book = replace(self.book, active=self.full.id)
        members = Mock(return_value=(MOVIE,))
        for dest, generated in [(2, False), (3, True)]:
            with self.subTest(dest=dest):
                callback = Mock(side_effect=[dest, 0])
                result = adding.choose_preview(book, ACTOR, self.dialog, members, confirm=False, visual_choose=callback)
                _, labels, previews, selected = callback.call_args_list[0].args
                self.assertEqual(selected, -1)
                self.assertEqual(len(labels), len(previews))
                self.assertIn('Full: page 1 (current)', previews[dest]['detail'])
                self.assertEqual(len(result.tile_ids), 2 if generated else 1)
                self.assertEqual(result.page_id, result.book.pages[-1].id)
                self.assertEqual(result.book.pages[:-1], book.pages)
        members.assert_called_once_with(ACTOR)
        self.dialog.yesno.assert_not_called()

    def test_cancel_and_all_full_use_no_save_or_extra_selection(self):
        members = Mock()
        for results in ((None,), (-1,), (1, None), (1, -1), (99,)):
            with self.subTest(results=results):
                store = Mock(snapshot=Mock(return_value=(self.book, (None, None))))
                callback = Mock(side_effect=results)
                self.assertFalse(adding.run_add(store, self.dialog, lambda: False, lambda: ACTOR, members,
                                                visual_choose=callback))
                store.save_if_unchanged.assert_not_called()
        full = tuple(replace(self.full, id=f'page-{i:032x}') for i in range(MAX_PAGES))
        callback = Mock()
        with self.assertRaisesRegex(adding.AddError, 'All eight pages are full'):
            adding.choose_preview(Book(full, full[0].id), MOVIE, self.dialog, members, visual_choose=callback)
        callback.assert_not_called()
        self.dialog.input.assert_not_called()
        self.dialog.yesno.assert_not_called()
        members.assert_not_called()


class EditorSelectionTests(unittest.TestCase):
    def test_visual_art_choice_leaves_the_existing_confirmation_in_control(self):
        page = Page('home', 'Home', GridState((Tile(KEY, 0, 0),)),
                    specs={KEY: {'content': MOVIE, 'appearance': {}, 'action': 'info'}}, focus=KEY)
        book = Book((page,), page.id)
        store = Mock(load=Mock(return_value=(book, '')))
        service = SimpleNamespace(choose=Mock(side_effect=lambda title, labels, _: labels.index(
            {'Tile': 'Change appearance', 'Tile appearance': 'Artwork mode'}[title])))
        launcher = editor.Launcher(Mock(), store, MEDIA, service)
        image = str(MEDIA / 'tessera-movies.png')
        launcher.views[KEY] = SimpleNamespace(title=MOVIE['title'], art=image, fanart='/missing/fanart.jpg')

        def choose(title, labels, previews, selected):
            self.assertFalse(launcher.grid.pending)
            self.assertIs(launcher.grid.book, book)
            self.assertEqual(len(labels), len(previews))
            if title == 'Choose tile':
                self.assertEqual(selected, 0)
                self.assertEqual(previews[0]['image'], image)
                return 0
            self.assertEqual(title, 'Artwork mode')
            self.assertEqual(labels[selected], 'Use default')
            fanart = previews[labels.index('fanart')]
            self.assertEqual(fanart['image'], image)
            self.assertIn('source art as backdrop', fanart['detail'])
            return answer

        service.visual_choose = choose
        answer = None
        launcher.tile_menu()
        self.assertFalse(launcher.grid.pending)
        answer = 2  # fanart
        launcher.tile_menu()
        self.assertTrue(launcher.grid.pending)
        self.assertEqual(launcher.grid.page.specs[KEY]['appearance'], {'art': 'fanart'})
        self.assertIs(launcher.grid.saved, book)
        store.save.assert_not_called()
        launcher.commit()
        store.save.assert_called_once_with(launcher.grid.book)
