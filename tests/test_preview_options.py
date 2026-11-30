"""Visual option payloads and selection mapping, without starting Kodi."""

from dataclasses import replace
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.parse import quote

ADDON = Path(__file__).resolve().parents[1] / 'script.tessera.layout'
MEDIA = ADDON / 'resources/skins/Default/media'
sys.path.insert(0, str(ADDON))

from resources.lib import adding, appearance_layers as layers, editor, preview_options as options, styles
from resources.lib.canvas import Book, Canvas, MAX_PAGES, Page
from resources.lib.grid import FOOTPRINTS, GridState, Tile
from resources.lib.templates import TEMPLATES

KEY = 'tile-' + 'a'*32
MOVIE = {'kind': 'movie', 'title': 'Sample film', 'year': 2020}
ACTOR = {'kind': 'actor', 'name': 'Sample actor'}


class PayloadTests(unittest.TestCase):
    def test_local_underlay_and_assigned_foreground_share_the_composed_sample(self):
        local, foreground = '/local/imported.jpg', 'resource://resource.images.skinicons.example/dvd.png'
        style = styles.resolve({}, {}, {'preset': 'poster', 'icon': foreground}, MOVIE)
        tile = options.tile_preview(style, pack=local, assigned=foreground, footprint=(2, 2))['sample']
        self.assertEqual((tile.photo, tile.foreground, tile.footprint, tile.role),
                         (local, foreground, '2x2', 'trailing'))
        preview = options.background_preview({'mode': 'focused'}, local=local, fanart='/local/fanart.jpg')
        self.assertEqual((preview['sample'].underlay, preview['sample'].photo), (local, '/local/fanart.jpg'))
        self.assertEqual(options.background_preview({'mode': 'static'}, local=local)['image'], local)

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
        self.assertIn('Media artwork is off. Independent background and foreground images can still show.',
                      preview['detail'])
        self.assertNotIn('image', preview)

    def test_composed_presets_place_real_art_in_distinct_roles_on_the_current_footprint(self):
        view = SimpleNamespace(title='Current media', section='MOVIE', detail='2020 · 92 min',
                               fanart='/local/wide.jpg', clearlogo='/local/logo.png')
        art = options.source_art(view, '/local/cover.jpg', lambda _: True)
        cases = {
            'card': ('trailing', '', art.cover, True, False),
            'poster': ('poster-shelf', '', art.cover, False, False),
            'portrait': ('leading', '', art.cover, False, False),
            'compact': ('compact', '', art.cover, True, False),
            'clearlogo': ('leading', '', art.clearlogo, True, False),
            'showcase': ('open', art.fanart, '', True, True),
            'poster-only': ('open', art.cover, '', True, True),
            'typeset': ('open', '', '', True, False),
        }
        for preset, expected in cases.items():
            with self.subTest(preset=preset):
                style = styles.resolve({'scene': 'music'}, {}, {'preset': preset}, MOVIE)
                sample = options.preset_preview(style, art, footprint=(1, 2))['sample']
                self.assertEqual((sample.role, sample.photo, sample.foreground, sample.foreground_fit, sample.shelf),
                                 expected)
                self.assertEqual((sample.footprint, sample.title, sample.accent),
                                 ('1x2', view.title, options.ACCENT_COLORS['rose']))
                self.assertTrue(sample.base.endswith('tessera-card-plum.png'))
        self.assertEqual(sample.ink, 'bar')

    def test_finishing_samples_change_framing_shade_and_real_metadata_without_editing_style(self):
        pack = 'resource://resource.images.example/back.jpg'
        view = SimpleNamespace(title='Film', section='MOVIE', detail='2020', progress=0, status='in-progress')
        art = options.source_art(view, '/local/cover.jpg', lambda _: True)
        old = {'preset': 'progress', 'shade': 'soft', 'pack': pack}

        def sample(key, value):
            style = styles.resolve({}, {}, options.appearance_choice(old, key, value), MOVIE)
            return options.tile_preview(style, art, option=key, pack=pack)['sample']

        fit, crop = (sample('fit', value) for value in ('fit', 'crop'))
        self.assertEqual((fit.photo, fit.foreground), (pack, art.cover))
        self.assertTrue(fit.photo_fit and fit.foreground_fit)
        self.assertFalse(crop.photo_fit or crop.foreground_fit)
        self.assertTrue(fit.shade.endswith('tessera-shade-soft.png'))
        self.assertTrue(sample('shade', None).shade.endswith('/tessera-shade.png'))
        self.assertEqual(sample('shade', 'none').shade, '')
        self.assertEqual((fit.section, fit.detail), ('IN PROGRESS · MOVIE', '0% · 2020'))
        self.assertEqual(sample('indicators', False).detail, '2020')
        hidden = sample('metadata', False)
        self.assertEqual((hidden.title, hidden.section, hidden.detail), ('Film', '', ''))
        self.assertEqual(old, {'preset': 'progress', 'shade': 'soft', 'pack': pack})

    def test_layer_samples_show_anchors_size_swatches_and_separate_background_alpha(self):
        assigned, photo = '/local/icon.png', '/local/photo.jpg'
        style = styles.resolve({}, {}, {'art': 'none', 'foreground_opacity': 50, 'foreground_tint': 'gold',
                                        'foreground_anchor': 'bottom-right', 'foreground_size': 25,
                                        'background_opacity': 0}, MOVIE)

        def preview(key):
            return options.tile_preview(style, option=key, assigned=assigned, pack=photo)

        cells = preview('foreground_anchor')['cells']
        self.assertEqual((len(cells), cells.count('FF9DECD9'), cells[-1]), (9, 1, 'FF9DECD9'))
        self.assertEqual(preview('foreground_size')['scale'], 25)
        self.assertEqual(preview('foreground_tint')['color'], 'FFFFD48E')
        self.assertEqual(preview('foreground_opacity')['color'], '80FFD48E')
        backdrop = preview('background_opacity')['sample']
        self.assertEqual((backdrop.photo, backdrop.photo_diffuse, backdrop.shade), (photo, '00FFFFFF', ''))
        self.assertEqual((backdrop.foreground, backdrop.foreground_diffuse), (assigned, '80FFD48E'))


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

    def test_add_preset_samples_use_the_selected_media_and_actual_subject_footprint(self):
        art = options.source_art(SimpleNamespace(title='Resolved actor', detail='8 matches'),
                                 '/local/portrait.png', lambda _: True)
        artwork = Mock(return_value=art)
        chooser = Mock(side_effect=[3, None])
        members = Mock()
        self.assertIsNone(adding.choose_preview(self.book, ACTOR, self.dialog, members,
                                                visual_choose=chooser, artwork=artwork))
        caption, labels, previews, selected = chooser.call_args_list[1].args
        self.assertEqual((caption, selected), ('Subject tile appearance', 0))
        self.assertEqual(labels, ['Use page default', *[name.title() for name in adding.PRESETS]])
        preview = previews[labels.index('Portrait')]['sample']
        self.assertEqual((preview.title, preview.detail, preview.footprint, preview.foreground),
                         ('Resolved actor', '8 matches', '2x2', art.cover))
        artwork.assert_called_once_with(ACTOR)
        members.assert_not_called()


class EditorSelectionTests(unittest.TestCase):
    def test_title_choices_preview_inherited_visibility_without_changing_metadata(self):
        old = {'show_title': True, 'metadata': True, 'indicators': True}
        page = Page('home', 'Home', GridState((Tile(KEY, 0, 0),)), focus=KEY, defaults={'show_title': False},
                    specs={KEY: {'content': MOVIE, 'action': 'info', 'appearance': old}})
        store = Mock(load=Mock(return_value=(Book((page,), page.id), '')))
        launcher = editor.Launcher(Mock(), store, MEDIA, SimpleNamespace())
        launcher.views[KEY] = SimpleNamespace(title='Sample film', section='MOVIE', detail='2020', progress=50)
        previews = list(launcher.appearance_previews('show_title', (True, False, None), old, False, KEY))
        self.assertEqual([preview['current'] for preview in previews], [True, False, False])
        self.assertEqual([(p['sample'].title, p['sample'].section, p['sample'].detail) for p in previews],
                         [('Sample film', 'MOVIE', '50% · 2020'), ('', 'MOVIE', '50% · 2020'),
                          ('', 'MOVIE', '50% · 2020')])
        self.assertIs(launcher.grid.book.page, page)
        store.save.assert_not_called()

    def test_original_tint_and_inherit_are_distinct_selector_choices(self):
        old = {'foreground_tint': 'original', 'foreground_opacity': 100}
        page = Page('home', 'Home', GridState((Tile('movies', 0, 0),)), focus='movies',
                    defaults={'foreground_tint': 'rose'})
        book = Book((page,), page.id)
        store = Mock(load=Mock(return_value=(book, '')))

        def choose(title, labels, previews, selected):
            self.assertEqual(title, 'Tint')
            self.assertEqual(labels[selected], 'Original colors')
            self.assertTrue(previews[selected]['current'])
            self.assertEqual(previews[selected]['color'], 'FFFFFFFF')
            self.assertEqual(labels[-1], 'Use page default')
            self.assertEqual(previews[-1]['color'], layers.diffuse(tint='rose'))
            return len(labels) - 1

        launcher = editor.Launcher(Mock(), store, MEDIA, SimpleNamespace(visual_choose=choose))
        self.assertEqual(launcher.layer_setting('Tint', old, 'movies'), {'foreground_opacity': 100})
        self.assertEqual(old, {'foreground_tint': 'original', 'foreground_opacity': 100})
        self.assertIs(launcher.grid.book, book)
        store.save.assert_not_called()

    def test_finishing_choice_removes_only_the_selected_mask_and_stages_for_canvas_confirmation(self):
        old = {'fit': 'crop', 'accent': 'ice'}
        page = Page('home', 'Home', GridState((Tile(KEY, 0, 0, 2),)), focus=KEY, defaults={'fit': 'fit'},
                    specs={KEY: {'content': MOVIE, 'appearance': old, 'action': 'info'}})
        book = Book((page,), page.id)
        store = Mock(load=Mock(return_value=(book, '')))
        service = SimpleNamespace(choose=Mock(side_effect=lambda title, labels, _: labels.index(
            {'Tile': 'Change appearance', 'Tile appearance': 'Media artwork', 'Media artwork': 'Artwork framing'}[title])))
        launcher = editor.Launcher(Mock(), store, MEDIA, service)
        launcher.views[KEY] = SimpleNamespace(title='Sample film', art='/local/cover.jpg', detail='2020')

        def choose(title, labels, previews, selected):
            self.assertIs(launcher.grid.book, book)
            self.assertFalse(launcher.grid.pending)
            if title == 'Choose tile':
                return 0
            self.assertEqual((title, labels, selected), ('Artwork framing', ['Fit', 'Crop', 'Use default'], 1))
            self.assertEqual([p['current'] for p in previews], [False, True, False])
            self.assertEqual([p['sample'].foreground_fit for p in previews], [True, False, True])
            self.assertEqual({p['sample'].footprint for p in previews}, {'2x1'})
            return 2

        service.visual_choose = choose
        with patch.object(editor, '_image_exists', return_value=True):
            launcher.tile_menu()
        self.assertTrue(launcher.grid.pending)
        self.assertEqual(launcher.grid.page.specs[KEY]['appearance'], {'accent': 'ice'})
        self.assertIs(launcher.grid.saved, book)
        store.save.assert_not_called()

    def test_background_choices_use_stills_and_keep_original_mode_indices_and_editor_snapshot(self):
        pack = 'resource://resource.images.example/first.jpg'
        rotation = 'resource://resource.images.example/second.jpg'
        page = Page('home', 'Home', GridState((Tile(KEY, 0, 0),)), focus=KEY,
                    background={'scene': 'cinema', 'mode': 'rotating', 'pack': pack})
        book = Book((page,), page.id)
        store = Mock(load=Mock(return_value=(book, '')))
        service = SimpleNamespace(choose=Mock(return_value=0), available=Mock(return_value=True),
                                  player_art=Mock(return_value='/local/playing.jpg'), rotate_background=Mock())
        launcher = editor.Launcher(Mock(), store, MEDIA, service)
        launcher.views[KEY] = SimpleNamespace(fanart='/local/focused.jpg')
        launcher.background_key = (page.id, 'rotating', pack, 60)
        launcher.background_uri = rotation

        def choose(title, labels, previews, selected):
            self.assertEqual(title, 'Background source')
            self.assertEqual(labels, ['Static background', 'Focused tile fanart', 'Rotating resource images',
                                      'Now-playing artwork', 'Use default'])
            self.assertEqual(selected, 2)
            self.assertEqual([i for i, p in enumerate(previews) if p['current']], [2])
            self.assertEqual([p['sample'].photo for p in previews],
                             ['', '/local/focused.jpg', rotation, '/local/playing.jpg', '/local/focused.jpg'])
            self.assertEqual({p['sample'].underlay for p in previews}, {pack})
            self.assertIs(launcher.grid.book, book)
            return 4

        service.visual_choose = choose
        with patch.object(editor, '_image_exists', return_value=True):
            self.assertEqual(launcher.appearance(page.background, background=True), {'scene': 'cinema', 'pack': pack})
        service.player_art.assert_called_once_with()
        service.rotate_background.assert_not_called()
        self.assertCountEqual([call.args[0] for call in service.available.call_args_list], [pack, rotation])
        self.assertEqual(launcher.background_uri, rotation)
        self.assertIs(launcher.grid.book, book)
        store.save.assert_not_called()

    def test_unavailable_background_sources_explain_theme_fallback_without_remote_probes(self):
        page = Page('home', 'Home', GridState((Tile(KEY, 0, 0),)), focus=KEY, background={'scene': 'cinema'})
        service = SimpleNamespace(player_art=Mock(return_value='https://example.invalid/playing.jpg'))
        launcher = editor.Launcher(Mock(), Mock(load=Mock(return_value=(Book((page,), page.id), ''))), MEDIA, service)
        launcher.views[KEY] = SimpleNamespace(fanart='image://https%3A%2F%2Fexample.invalid%2Fback.jpg/')
        with patch.object(editor, '_image_exists') as exists:
            previews = list(launcher.appearance_previews('mode', (*styles.BACKGROUND_ENUMS['mode'], None),
                                                         page.background, True, None))
        exists.assert_not_called()
        self.assertEqual([p['current'] for p in previews], [False, False, False, False, True])
        for preview in previews:
            self.assertNotIn('image', preview)
            self.assertIn('Amber theme backdrop', preview['detail'])
            self.assertEqual(preview['sample'].shade, '')
            self.assertTrue(preview['sample'].base.endswith('tessera-scene-cinema.png'))

    def test_visual_art_choice_leaves_the_existing_confirmation_in_control(self):
        page = Page('home', 'Home', GridState((Tile(KEY, 0, 0),)),
                    specs={KEY: {'content': MOVIE, 'appearance': {}, 'action': 'info'}}, focus=KEY)
        book = Book((page,), page.id)
        store = Mock(load=Mock(return_value=(book, '')))
        service = SimpleNamespace(choose=Mock(side_effect=lambda title, labels, _: labels.index(
            {'Tile': 'Change appearance', 'Tile appearance': 'Media artwork', 'Media artwork': 'Media artwork mode'}[title])))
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
            self.assertEqual(title, 'Media artwork mode')
            self.assertEqual(labels[selected], 'Use default')
            fanart = previews[labels.index('Fanart backdrop')]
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
