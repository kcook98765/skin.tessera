"""Replay real controller events against the shipped XML control pool and a fake clock."""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

ADDON = Path(__file__).resolve().parents[1] / 'script.tessera.layout'
MEDIA = ADDON / 'resources/skins/Default/media'
XML = MEDIA.parent / '1080i/TesseraHome.xml'
sys.path.insert(0, str(ADDON))
from resources.lib import adding, editor, renderer as r
from resources.lib.canvas import Book, Page, instance_id
from resources.lib.content import Media
from resources.lib.grid import DEFAULT_STATE, GridState, Tile
from resources.lib.canvasstore import CanvasStore
from resources.lib.layout import BY_KEY, DEFAULT_ORDER
from resources.lib.presets import FACTORY, MINIMAL
from resources.lib.storage import LayoutStore


class Control:
    visible = True

    def setPosition(self, x, y):
        self.xy = (x, y)

    def setWidth(self, w):
        self.w = w

    def setHeight(self, h):
        self.h = h

    def setVisible(self, visible):
        self.visible = visible


class ImageControl(Control):
    color_diffuse = None
    color_writes = 0

    def setColorDiffuse(self, color):
        self.color_diffuse = color
        self.color_writes += 1


class Window:
    def __init__(self):
        self.controls = {int(n.get('id')): (ImageControl if n.get('type') == 'image' else Control)()
                         for n in ET.parse(XML).findall('.//control[@id]')}
        self.props = {}
        self.focus = None

    def getControl(self, id_):
        return self.controls[id_]

    def getFocusId(self):
        return self.focus

    def setFocusId(self, id_):
        assert id_ in self.controls
        self.focus = id_

    def setProperty(self, key, value):
        self.props[key] = value


class MotionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.profile = Path(tmp.name)
        self.window = Window()
        self.services = Mock()
        self.services.empty = {'recently-added': 'New movies appear here.', 'continue-watching': 'Nothing in progress.'}
        self.services.items.return_value = ()
        self.services.unavailable.return_value = ''
        self.services.refresh_interval.return_value = 0
        self.services.available.return_value = True
        dialog = SimpleNamespace(select=lambda title, choices: self.services.choose(title, choices, 0))
        self.services.choose_add.side_effect = lambda book, ref: adding.choose_preview(
            book, ref, dialog, lambda _ref: (), confirm=False)
        clock = patch.object(editor, 'monotonic', return_value=0.0)
        self.clock = clock.start()
        self.addCleanup(clock.stop)

    def start(self, state=FACTORY, key=''):
        self.store = CanvasStore(self.profile, default=state)
        self.ui = editor.Launcher(self.window, self.store, MEDIA, self.services, key)
        self.ui.handle('init')
        return self.ui

    def remote(self, *actions):
        for action in actions:
            if action in ('select', 'back'):
                self.ui.handle(action)
            else:
                self.ui.handle('direction', action)

    def toolbar(self, button, *answers):
        # Reach a real XML toolbar control entirely by directional input.
        for _ in range(5):
            if self.ui.bar is not None:
                break
            self.remote('up')
        tools = r.TOOLS if self.ui.editing else (r.EDIT, r.REDUCE)
        distance = tools.index(button) - tools.index(self.ui.bar)
        self.remote(*(['right' if distance > 0 else 'left'] * abs(distance)))
        answers = list(answers)
        self.services.choose.side_effect = lambda title, choices, selected: choices.index(answers.pop(0))
        self.remote('select')
        self.assertEqual(answers, [])

    def test_page_edge_memory_proxy_and_page_motion_on_the_shipped_pool(self):
        ids = ['page-'+str(i)*32 for i in range(1, 4)]
        k = instance_id()
        pages = (Page('home', 'Start', GridState((Tile('movies', 3, 3),))),
                 Page(ids[0], 'Library', GridState((Tile('music', 0, 0), Tile('games', 0, 3)))),
                 Page(ids[1], 'Interlude', GridState((Tile(k, 1, 1),)),
                      {k: {'content': {'kind': 'heading', 'text': 'Interlude'}, 'action': 'none', 'appearance': {}}}),
                 Page(ids[2], 'Blank', GridState(())))
        CanvasStore(self.profile).save(Book(pages, 'home'))
        self.services.describe.return_value = SimpleNamespace(title='Interlude', section='', detail='', art='')
        ui = self.start()
        self.remote('right')
        self.assertEqual((ui.key, self.window.props['Tessera.PageNumber']), ('games', 'Page 2 of 4'))
        self.assertEqual(self.window.controls[r.FRONT].xy, (r.X+1920, r.Y+3*r.DY))
        ui.scene.frame(r.PAGE_TRAVEL/2)
        self.assertEqual(self.window.controls[r.FRONT].xy[0], r.X+960)
        self.remote('up', 'right')
        self.assertEqual((self.window.focus, ui.grid.page.id), (r.PROXY, ids[1]))
        self.assertEqual(self.window.props['Tessera.Face0.Title'], 'Interlude')
        self.remote('right', 'right')
        self.assertEqual((self.window.focus, ui.grid.page.id), (r.PROXY, ids[2]))
        self.remote('left', 'left')
        self.assertEqual(ui.key, 'music')  # remembered; arrival from right need not select row 3
        self.toolbar(r.REDUCE)
        saved = self.store.load()[0]
        self.assertEqual((saved.active, saved.page.focus, saved.pages[0].focus), (ids[0], 'music', 'movies'))
        self.remote('right', 'left')
        self.assertFalse(ui.scene.flights)
        self.assertEqual(self.window.controls[r.FRONT].xy, (r.X, r.Y))

    def test_transfer_cancel_retry_commit_and_session_return(self):
        second = 'page-'+'b'*32
        pages = (Page('home', 'Start', GridState((Tile('movies', 1, 2, 2, 2), Tile('music', 3, 2)))),
                 Page(second, 'Other', GridState(())))
        CanvasStore(self.profile).save(Book(pages, 'home'))
        ui = self.start()
        original = self.store.path.read_bytes()
        self.remote('up', 'select', 'select', 'right', 'right')
        self.assertEqual(ui.grid.book.active, second)
        self.assertEqual(ui.grid.preview.tile('movies'), Tile('movies', 0, 2, 2, 2))
        self.assertEqual(ui.grid.book.pages[0].grid.tile('music'), Tile('music', 1, 2))
        self.assertEqual(self.store.path.read_bytes(), original)
        self.remote('back')
        self.assertEqual((ui.grid.preview, ui.grid.book.active, ui.key), (pages[0].grid, 'home', 'movies'))
        self.remote('select', 'right', 'right')
        with patch.object(self.store, 'save', side_effect=OSError()):
            self.remote('select')
        self.assertTrue(ui.grid.pending)
        self.remote('select')
        self.assertEqual(self.store.backup_path.read_bytes(), original)
        self.assertEqual(self.store.load()[0].active, second)
        self.remote('back', 'left')
        self.assertEqual((ui.key, ui.grid.page.id), ('music', 'home'))
        session = ui.session()
        restarted = self.start()
        self.assertEqual((restarted.key, restarted.grid.page.id), ('movies', second))
        restarted.restore_session(session)
        restarted.draw()
        self.assertEqual((restarted.key, restarted.grid.page.id), ('music', 'home'))

    def test_named_page_management_preview_and_wrap(self):
        ui = self.start()
        self.toolbar(r.EDIT)
        self.services.input.return_value = 'Screening room'
        self.toolbar(r.CANVAS_MENU, 'Add page', 'Empty page')
        new = ui.grid.page.id
        self.assertEqual(self.window.props['Tessera.PageName'], 'Screening room')
        self.assertEqual(self.window.focus, r.PROXY)
        self.assertFalse(self.store.path.exists())
        self.remote('select')
        self.services.input.return_value = 'Film club'
        self.toolbar(r.CANVAS_MENU, 'Rename page')
        self.remote('select')
        self.toolbar(r.CANVAS_MENU, 'Reorder page', '1. Home')
        self.remote('select')
        self.assertEqual(self.store.load()[0].pages[0].id, new)
        self.assertEqual(self.window.props['Tessera.PageNumber'], 'Page 1 of 2')
        self.toolbar(r.CANVAS_MENU, 'Wrap pages: Off')
        self.remote('select', 'left')
        self.assertEqual(ui.grid.page.id, 'home')
        self.toolbar(r.CANVAS_MENU, 'Remove page')
        self.assertEqual(self.window.props['Tessera.PageName'], 'Film club')
        self.remote('back')
        self.assertEqual(ui.grid.page.id, 'home')
        self.toolbar(r.CANVAS_MENU, 'Remove page')
        self.remote('select')
        self.assertEqual([p.id for p in self.store.load()[0].pages], [new])

    def test_live_page_theme_can_cancel_save_and_reset_without_replacing_layout_or_masks(self):
        key = instance_id()
        spec = {'content': {'kind': 'movie', 'title': 'Night sky', 'year': 2020}, 'action': 'info',
                'appearance': {'preset': 'portrait', 'accent': 'ice', 'art': 'none'}}
        origin = Page('home', 'Library', GridState((Tile('movies', 0, 0, 2, 1), Tile(key, 2, 0, 1, 2))),
                      {key: spec}, {'shade': 'soft'}, {'metadata': False}, key)
        CanvasStore(self.profile).save(Book((origin,), origin.id))
        self.services.describe.return_value = SimpleNamespace(title='Night sky', section='MOVIE', detail='2020', art='')
        ui = self.start()
        before = self.store.path.read_bytes()
        self.toolbar(r.EDIT)
        for title in ('Cinema', 'Minimalist', 'Music', 'Science fiction', 'Classic'):
            self.toolbar(r.CANVAS_MENU, 'Page theme', title)
            self.assertTrue(ui.grid.pending)
            self.assertEqual(self.window.props['Tessera.Mode'], 'PREVIEW')
            self.assertEqual(ui.grid.page.background, {**origin.background, 'scene': title.lower().replace(' ', '-')})
            self.assertEqual(self.window.props['Tessera.Front.Icon'], '')
            self.assertTrue(self.window.props['Tessera.Front.Rim'].endswith('outline-ice.png'))
            self.assertEqual(self.store.path.read_bytes(), before)
            self.remote('back')
            self.assertEqual(ui.grid.page, origin)
        self.toolbar(r.CANVAS_MENU, 'Page theme', 'Music')
        self.remote('select')
        saved = self.store.load()[0].page
        self.assertEqual((saved.specs, saved.grid, saved.defaults, saved.focus),
                         (origin.specs, origin.grid, origin.defaults, origin.focus))
        self.toolbar(r.CANVAS_MENU, 'Page theme', 'Reset theme')
        self.remote('select')
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_paste_page_appearance_cancels_saves_and_undoes_without_moving_tiles(self):
        key = instance_id()
        source = Page('home', 'Source', GridState((Tile('movies', 3, 2),)),
                      {'movies': {'content': {'kind': 'shortcut', 'key': 'movies'},
                                  'action': 'browse', 'appearance': {'accent': 'gold'}}},
                      {'scene': 'music', 'density': 'compact', 'info_region': True,
                       'pack': 'resource://resource.images.canvas/background.jpg'},
                      {'art': 'fanart', 'pack': 'resource://resource.images.canvas/tile.png'}, 'movies')
        dest = Page('page-'+'a'*32, 'Destination', GridState((Tile(key, 0, 0, 2), Tile('music', 3, 1, 1, 2))),
                    {key: {'content': {'kind': 'movie', 'title': 'A film'},
                           'action': 'info', 'appearance': {'art': 'none'}}},
                    {'density': 'spacious', 'wordmark': False}, {'metadata': False}, key)
        CanvasStore(self.profile).save(Book((source, dest), source.id))
        self.services.describe.return_value = SimpleNamespace(title='A film', section='', detail='', art='')
        ui = self.start()
        self.toolbar(r.EDIT)
        menu = (r.CANVAS_MENU, 'Page appearance options')
        before = self.store.path.read_bytes()
        self.toolbar(*menu, 'Copy page appearance')
        self.assertFalse(ui.grid.pending)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.remote('down', 'right')
        original = Book((source, dest), dest.id)
        self.assertEqual(ui.grid.book, original)
        pasted = original.update(replace(dest, background=source.background, defaults=source.defaults))

        self.toolbar(*menu, 'Paste page appearance')
        self.assertTrue(ui.grid.pending)
        self.assertEqual(ui.grid.book, pasted)
        self.assertEqual(ui.key, key)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.remote('back')
        self.assertFalse(ui.grid.pending)
        self.assertEqual((ui.grid.book, ui.key), (original, key))
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertFalse(ui.grid.history)

        self.toolbar(*menu, 'Paste page appearance')
        self.remote('select')
        self.assertEqual(self.store.load()[0], pasted)
        self.toolbar(r.UNDO)
        self.assertEqual(self.store.load()[0], original)

    def test_empty_and_identical_page_appearance_pastes_do_not_stage_or_write(self):
        menu = (r.CANVAS_MENU, 'Page appearance options')
        for session, copy_first, notice in (('first', False, 'Copy a page appearance first.'),
                                            ('with copy', True, 'Page appearance already matches.'),
                                            ('after copy', False, 'Copy a page appearance first.')):
            with self.subTest(session=session):
                ui = self.start()
                self.toolbar(r.EDIT)
                if copy_first:
                    self.toolbar(*menu, 'Copy page appearance')
                self.toolbar(*menu, 'Paste page appearance')
                self.assertEqual(self.window.props['Tessera.Hint'], notice)
                self.assertFalse(ui.grid.pending)
                self.assertFalse(ui.grid.history)
                self.assertFalse(self.store.path.exists())

    def test_focus_art_debounces_on_existing_tick_without_probes_or_provider_refresh(self):
        keys = [instance_id(), instance_id()]
        uri = 'resource://resource.images.canvas/fallback.jpg'
        refs = [{'content': {'kind': 'movie', 'title': t}, 'action': 'info', 'appearance': {}} for t in ('A', 'B')]
        page = Page('home', 'Films', GridState((Tile(keys[0], 0, 0), Tile(keys[1], 1, 0), Tile('music', 2, 0))),
                    dict(zip(keys, refs)), {'mode': 'focused', 'pack': uri}, focus=keys[0])
        CanvasStore(self.profile).save(Book((page,), page.id))
        self.services.describe.side_effect = lambda ref: SimpleNamespace(title=ref['title'], section='', art='',
                                                    detail='', fanart='/media/'+ref['title']+'.jpg')
        ui = self.start()
        props = self.window.props
        self.clock.return_value = 0.09
        self.remote('right')
        self.clock.return_value = 0.13
        self.remote('left')
        ui.tick(0.27)  # neither intermediate A nor B was loaded
        self.assertFalse(props.get('Tessera.FocusArt'))
        ui.tick(0.30)
        self.assertEqual(props['Tessera.FocusArt'], '/media/A.jpg')
        self.clock.return_value = 0.4
        self.remote('right', 'right')  # no fanart for the music shortcut
        ui.tick(0.54)
        self.assertEqual(props['Tessera.FocusArt'], '/media/A.jpg')
        ui.tick(0.57)
        self.assertEqual((props['Tessera.FocusArt'], props['Tessera.Backdrop']), ('', uri))
        self.services.available.assert_called_once_with(uri)
        self.assertEqual(self.services.describe.call_count, 2)

    def test_content_action_and_appearance_confirm_independently(self):
        ref = {'kind': 'movie', 'title': 'A film', 'year': 2024, 'unique': {'imdb': 'tt123'}}
        uri = 'resource://resource.images.skinbackgrounds.titanium/settings.jpg'
        self.services.choices.return_value = [('A film (2024)', ref)]
        self.services.describe.return_value = SimpleNamespace(title='A film', section='MOVIE', detail='2024',
                                                             art='image://cover', fanart='image://fanart')
        self.services.pick_resource.return_value = uri
        ui = self.start(GridState(()))
        self.remote('select')
        self.toolbar(r.TILE_MENU, 'Add content tile', 'Movie', 'A film (2024)', '1. Home', 'Use page default')
        key = ui.key
        self.assertEqual(self.window.props['Tessera.Front.Icon'], 'image://cover')
        self.remote('select')
        first = self.store.path.read_bytes()
        self.toolbar(r.TILE_MENU, 'Change appearance', 'A film', 'Media artwork', 'Media artwork mode', 'Fanart backdrop')
        self.assertEqual(self.window.props['Tessera.Front.Photo'], 'image://fanart')
        self.remote('back')
        self.assertEqual(self.window.props['Tessera.Front.Photo'], '')
        self.assertEqual(self.store.path.read_bytes(), first)
        self.toolbar(r.TILE_MENU, 'Change appearance', 'A film', 'Tile background', 'Installed background image')
        self.remote('select')
        self.assertEqual(self.window.props['Tessera.Front.Photo'], uri)
        self.toolbar(r.CANVAS_MENU, 'Page background', 'Resource image')
        self.assertEqual(self.window.props['Tessera.Backdrop'], uri)
        self.remote('back')
        self.assertEqual(self.window.props['Tessera.Backdrop'], '')
        self.toolbar(r.CANVAS_MENU, 'Default tile appearance', 'Text and indicators', 'Show metadata', 'Hide')
        self.remote('select')
        self.assertEqual(self.window.props['Tessera.Front.Preview'], '')
        self.toolbar(r.TILE_MENU, 'Change action', 'A film', 'Resume if available')
        self.remote('select', 'back', 'select')
        self.services.open_item.assert_called_once_with(ref, 'resume')
        self.assertEqual(self.store.load()[0].page.specs[key],
                         {'action': 'resume', 'content': ref, 'appearance': {'pack': uri}})
        self.assertNotIn(b'image://', self.store.path.read_bytes())

    def test_page_image_is_transient_until_select_and_missing_copy_falls_back(self):
        pack = 'resource://resource.images.skinbackgrounds.titanium/library.jpg'
        page = Page('home', 'Home', GridState((Tile('movies', 0, 0),)),
                    background={'mode': 'now-playing', 'pack': pack}, focus='movies')
        CanvasStore(self.profile).save(Book((page,), 'home'))
        self.services.player_art.return_value = '/media/still.png'
        source = self.profile / 'selected local picture.png'
        source.write_bytes((MEDIA / 'tessera-movies.png').read_bytes())
        self.services.browse_image.return_value = str(source)
        ui = self.start()
        props = self.window.props
        self.toolbar(r.EDIT)
        before = self.store.path.read_bytes()
        menu = (r.CANVAS_MENU, 'Page background', 'Local image', 'Browse for local image')
        self.toolbar(*menu)
        transient = Path(props['Tessera.Backdrop'])
        self.assertTrue(transient.is_file())
        self.assertEqual(props['Tessera.FocusArt'], '')
        self.assertEqual(ui.background_due, float('inf'))
        self.assertFalse(self.store.artwork.directory.exists())
        self.remote('back')
        self.assertFalse(transient.exists())
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual((props['Tessera.Backdrop'], props['Tessera.FocusArt']), (pack, '/media/still.png'))

        self.toolbar(*menu)
        transient = Path(props['Tessera.Backdrop'])
        source.unlink()
        self.remote('select')
        self.assertFalse(transient.exists())
        saved = self.store.load()[0].page
        self.assertEqual(saved.background['mode'], 'static')
        asset = Path(props['Tessera.Backdrop'])
        self.assertEqual(asset, self.store.artwork.directory / saved.background['local_art'])
        self.assertTrue(asset.is_file())
        self.assertNotIn(source.name.encode(), self.store.path.read_bytes())
        self.start()
        self.assertEqual(props['Tessera.Backdrop'], str(asset))
        asset.unlink()
        self.start()
        self.assertEqual((props['Tessera.Backdrop'], props['Tessera.FocusArt']), (pack, ''))
        self.assertEqual(self.store.load()[0].page, saved)

    def test_foreground_roles_preserve_background_content_and_action(self):
        key = instance_id()
        ref = {'kind': 'movie', 'title': 'A film'}
        spec = {'content': ref, 'action': 'resume', 'appearance': {}}
        page = Page('home', 'Home', GridState((Tile(key, 0, 0), Tile('movies', 1, 0))), {key: spec}, focus=key)
        CanvasStore(self.profile).save(Book((page,), 'home'))
        self.services.describe.return_value = SimpleNamespace(title='A film', section='MOVIE', detail='', art='/film.jpg')
        self.services.browse_image.return_value = str(MEDIA / 'tessera-movies.png')
        ui = self.start()
        props = self.window.props
        self.toolbar(r.EDIT)
        menu = (r.TILE_MENU, 'Change appearance', 'A film')
        self.toolbar(*menu, 'Tile background', 'Local background image', 'Browse for local image')
        self.remote('select')
        photo = props['Tessera.Front.Photo']
        self.assertTrue(Path(photo).is_file())
        photo_id = ui.grid.page.specs[key]['appearance']['local_art']
        self.assertEqual(props['Tessera.Front.Icon'], '/film.jpg')
        self.services.browse_image.return_value = str(MEDIA / 'tessera-music.png')
        foreground = (*menu, 'Foreground image', 'Image source')
        self.toolbar(*foreground, 'Browse for local image')
        preview_icon = Path(props['Tessera.Front.Icon'])
        self.assertTrue(preview_icon.is_file())
        self.assertNotEqual(preview_icon.name, photo_id)
        self.assertEqual(props['Tessera.Front.Photo'], photo)
        self.remote('back')
        self.assertFalse(preview_icon.exists())
        self.assertEqual(props['Tessera.Front.Icon'], '/film.jpg')
        self.toolbar(*foreground, 'Choose imported image', 'Image 1')
        self.assertEqual((props['Tessera.Front.Photo'], props['Tessera.Front.Icon']), (photo, photo))
        self.remote('select')
        self.assertEqual(ui.grid.page.specs[key]['appearance'], {'local_art': photo_id, 'icon': photo_id})

        self.toolbar(*foreground, 'Hidden')
        self.assertEqual((props['Tessera.Front.Photo'], props['Tessera.Front.Icon']), (photo, ''))
        self.remote('back')
        self.assertEqual(props['Tessera.Front.Icon'], photo)
        self.toolbar(*foreground, 'Auto')
        self.remote('select')
        self.assertEqual(props['Tessera.Front.Icon'], '/film.jpg')

        uri = 'resource://resource.images.skinicons.classicwhite/film.png'
        self.services.pick_resource.return_value = uri
        self.toolbar(*foreground, 'Installed skin icon')
        self.services.pick_resource.assert_called_once_with(None, icons=True)
        self.remote('select')
        self.assertEqual(props['Tessera.Front.Icon'], uri)
        self.services.available.return_value = False
        ui.tick(30)
        self.assertEqual((props['Tessera.Front.Photo'], props['Tessera.Front.Icon']), (photo, '/film.jpg'))

        self.toolbar(r.TILE_MENU, 'Copy appearance', 'A film')
        self.toolbar(r.TILE_MENU, 'Paste appearance', self.ui.label('movies'))
        self.remote('select', 'back', 'left', 'select')
        self.services.open_item.assert_called_once_with(ref, 'resume')
        specs = self.store.load()[0].page.specs
        self.assertEqual(specs[key], {**spec, 'appearance': {'local_art': photo_id, 'icon': uri}})
        self.assertEqual(specs['movies'], {'content': {'kind': 'shortcut', 'key': 'movies'}, 'action': 'browse',
                                          'appearance': specs[key]['appearance']})

    def test_layer_session_stages_cancels_persists_copies_and_undoes_only_appearance(self):
        icon = 'resource://resource.images.skinicons.classicwhite/film.png'
        pack = 'resource://resource.images.skinbackgrounds.titanium/library.jpg'
        origin, other = instance_id(), instance_id()
        specs = {
            origin: {'content': {'kind': 'movie', 'title': 'A film'}, 'action': 'resume',
                     'appearance': {'icon': icon, 'pack': pack, 'foreground_tint': 'ice', 'foreground_size': 100,
                                    'foreground_opacity': 50}},
            other: {'content': {'kind': 'movie', 'title': 'Another film'}, 'action': 'info', 'appearance': {}},
        }
        tiles = (Tile(origin, 0, 0), Tile(other, 1, 0, 2, 2))
        page = Page('home', 'Home', GridState(tiles), specs=specs, focus=origin,
                    defaults={'foreground_anchor': 'bottom-left'})
        CanvasStore(self.profile).save(Book((page,), page.id))
        self.services.describe.side_effect = lambda ref: SimpleNamespace(title=ref['title'], art='/cover.jpg',
                                                                         section='MOVIE', detail='2024')
        self.start()
        self.toolbar(r.EDIT)
        menu = (r.TILE_MENU, 'Change appearance', 'A film')
        front_base, _ = r.child_ids(r.FRONT)
        front_icon = front_base+2
        icon_control = self.window.getControl(front_icon)
        photo_control = self.window.getControl(front_base+6)
        original = self.store.path.read_bytes()
        original_icon = self.ui.scene.geometry[front_icon]

        self.toolbar(*menu, 'Foreground image', 'Position', 'Top right')
        self.assertNotEqual(self.ui.scene.geometry[front_icon], original_icon)
        self.assertEqual(icon_control.color_diffuse, '0x809DDCFF')
        self.assertEqual(self.ui.grid.page.grid.tiles, tiles)
        self.assertEqual(self.store.path.read_bytes(), original)
        self.remote('back')
        self.assertEqual(self.ui.scene.geometry[front_icon], original_icon)

        self.toolbar(*menu, 'Foreground image', 'Reset adjustments')
        self.assertEqual(self.ui.grid.page.specs[origin]['appearance'], {'icon': icon, 'pack': pack})
        self.assertEqual(icon_control.color_diffuse, '0xFFFFFFFF')
        self.remote('back')
        self.assertEqual(icon_control.color_diffuse, '0x809DDCFF')

        self.toolbar(*menu, 'Tile background', 'Background image opacity', '25%')
        self.assertEqual(photo_control.color_diffuse, '0x40FFFFFF')
        self.assertEqual(icon_control.color_diffuse, '0x809DDCFF')
        self.assertEqual(self.store.path.read_bytes(), original)
        self.remote('select')
        self.assertEqual(CanvasStore(self.profile).load()[0].page.specs[origin]['appearance']['background_opacity'], 25)
        self.assertFalse(self.store.artwork.directory.exists())
        self.services.browse_image.assert_not_called()
        self.toolbar(*menu, 'Foreground image', 'Position', 'Top right')
        self.remote('select')

        self.toolbar(r.TILE_MENU, 'Copy appearance', 'A film')
        other_base, _ = r.child_ids(r.FACE + self.ui.scene.slots[other])
        other_icon, other_photo = (self.window.getControl(other_base+offset) for offset in (2, 6))
        self.assertEqual((other_icon.color_diffuse, other_photo.color_diffuse), ('0xFFFFFFFF', '0xFFFFFFFF'))
        self.toolbar(r.TILE_MENU, 'Paste appearance', 'Another film')
        saved = self.store.path.read_bytes()
        self.assertEqual(self.ui.grid.page.specs[other]['appearance'], self.ui.grid.page.specs[origin]['appearance'])
        self.assertEqual((other_icon.color_diffuse, other_photo.color_diffuse), ('0x809DDCFF', '0x40FFFFFF'))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.remote('select')
        stored = CanvasStore(self.profile).load()[0].page
        self.assertEqual(stored.grid.tiles, tiles)
        self.assertEqual(stored.specs[other], {**specs[other], 'appearance': stored.specs[origin]['appearance']})
        self.toolbar(r.UNDO)
        self.assertEqual(CanvasStore(self.profile).load()[0].page.specs[other], specs[other])
        self.assertEqual((other_icon.color_diffuse, other_photo.color_diffuse), ('0xFFFFFFFF', '0xFFFFFFFF'))

    def test_show_title_overrides_poster_only_through_staging_save_and_cancel(self):
        key = instance_id()
        title = 'The Meridian Observatory After Midnight'
        ref = {'kind': 'movie', 'title': title}
        spec = {'content': ref, 'action': 'info', 'appearance': {'preset': 'poster-only'}}
        page = Page('home', 'Home', GridState((Tile(key, 0, 0), Tile('movies', 1, 0))),
                    {key: spec}, background={'info_region': True}, focus=key)
        CanvasStore(self.profile).save(Book((page,), page.id))
        self.services.describe.return_value = SimpleNamespace(title=title, section='MOVIE', detail='2024', art='/cover.jpg')
        ui = self.start()
        self.toolbar(r.EDIT)
        menu = (r.TILE_MENU, 'Change appearance', title, 'Text and indicators', 'Show title')
        base = r.child_ids(r.FACE)[0]
        idle = self.window.getControl(base+3)
        front = self.window.getControl(r.child_ids(r.FRONT)[0]+3)
        original = self.store.path.read_bytes()
        self.assertFalse(idle.visible)
        self.assertTrue(front.visible)

        self.toolbar(*menu, 'Show')
        self.assertTrue(ui.grid.pending and idle.visible and front.visible)
        x, y, w, h = ui.scene.geometry[base+3]
        _, shade_y, _, _ = ui.scene.geometry[base+7]
        self.assertIn('[CR]', self.window.props['Tessera.Face0.Title'])
        self.assertTrue(0 < x < x+w < r.W and 0 < shade_y <= y < y+h < r.H)
        self.assertEqual(self.store.path.read_bytes(), original)
        self.remote('select')
        saved = self.store.path.read_bytes()
        self.assertIs(CanvasStore(self.profile).load()[0].page.specs[key]['appearance']['show_title'], True)

        self.toolbar(*menu, 'Hide')
        self.assertFalse(idle.visible or front.visible)
        self.assertEqual(self.window.props['Tessera.Face0.Title'].replace('[CR]', ' '), title)
        self.remote('back')
        self.assertTrue(idle.visible and front.visible)
        self.assertEqual(self.store.path.read_bytes(), saved)

        self.toolbar(*menu, 'Hide')
        self.remote('select')
        stored = CanvasStore(self.profile).load()[0].page
        self.assertEqual(stored.specs[key], {**spec, 'appearance': {'preset': 'poster-only', 'show_title': False}})
        self.assertEqual(stored.grid, page.grid)
        self.toolbar(*menu, 'Use page default')
        self.assertEqual(ui.grid.page.specs[key], spec)
        self.assertFalse(idle.visible)
        self.assertTrue(front.visible)
        self.remote('back')
        self.assertFalse(front.visible)

        self.window.addControls = Mock()
        strip = [Mock(), Mock(), Mock()]
        with patch.object(r, 'header_controls', return_value=strip):
            self.remote('back')  # return to browse mode
            ui.tick(r.FOCUS_DELAY)
        strip[1].setLabel.assert_called_with(title)
        self.assertFalse(front.visible)
        self.assertEqual(self.window.getFocusId(), r.FIRST)

    def test_provider_interval_is_per_visible_tile_including_preview_and_cancel(self):
        def view(ref):
            label = ref['kind']+' '+str(self.clock.return_value)
            return SimpleNamespace(title=label, section='', art='', detail='')
        self.services.describe.side_effect = view
        self.services.refresh_interval.side_effect = lambda ref: {'clock': 15, 'library-stats': 60}[ref['kind']]
        ui = self.start(GridState(()))
        self.remote('select')
        self.toolbar(r.TILE_MENU, 'Add content tile', 'Library statistics', '1. Home', 'Use page default')
        self.remote('select')
        self.services.input.return_value = 'Preview'
        self.toolbar(r.CANVAS_MENU, 'Add page', 'Layout template', 'Clock, music and pictures')
        self.assertCountEqual([c.args[0]['kind'] for c in self.services.describe.call_args_list], ['library-stats', 'clock'])
        for t in [1, 14, 15, 16, 30]:
            self.clock.return_value = t
            ui.tick(t)
        self.assertEqual(self.services.describe.call_count, 4)
        self.assertEqual(self.window.props['Tessera.Face0.Title'], 'clock 30')
        self.remote('back')
        self.assertEqual(ui.grid.page.id, 'home')
        self.services.describe.reset_mock()
        for t in [45, 60, 89, 90, 91]:
            self.clock.return_value = t
            ui.tick(t)
        self.services.describe.assert_called_once_with({'kind': 'library-stats'})
        self.assertEqual(self.window.props['Tessera.Front.Title'], 'library-stats 90')

    def test_living_tile_selects_exact_displayed_card_and_refreshes_only_away(self):
        key = instance_id()
        ref = {'kind': 'recently-added-movies', 'interval': 15}
        spec = {'content': ref, 'action': 'play', 'appearance': {}}
        grid = GridState((Tile(key, 0, 0), Tile('movies', 1, 0)))
        self.store = CanvasStore(self.profile)
        self.store.save(Book((Page('home', 'Home', grid, {key: spec}, focus=key),), 'home'))
        a = Media('movie', 1, 'First pick', '', '2026', '', 0)
        b = Media('movie', 2, 'Second pick', '', '2025', '', 0)
        self.services.living_cards.return_value = (a, b)
        self.services.living_view.side_effect = lambda _kind, card: SimpleNamespace(
            title=card.title, section='', detail='', art='')
        self.services.open_living.return_value = None
        self.start(key=key)
        self.assertEqual(self.window.props['Tessera.Front.Title'], a.title)
        self.clock.return_value = 16
        self.ui.tick(16)
        self.remote('select')
        self.services.open_living.assert_called_once_with(key, a, 'play')
        self.assertEqual(self.services.living_cards.call_count, 1)
        self.remote('right')
        self.assertEqual(self.services.living_cards.call_count, 2)
        self.remote('left', 'select')
        self.assertEqual(self.window.props['Tessera.Front.Title'], b.title)
        self.services.open_living.assert_called_with(key, b, 'play')

    def test_unavailable_pack_falls_back_without_persisting_or_probing_each_draw(self):
        uri = 'resource://resource.images.canvas/missing.png'
        ref = {'kind': 'album', 'title': 'One', 'artist': 'Trio'}
        key = instance_id()
        spec = {'content': ref, 'action': 'browse', 'appearance': {'art': 'fanart', 'pack': uri}}
        page = Page('home', 'Albums', GridState((Tile(key, 0, 0),)), {key: spec}, {'theme': 'teal', 'pack': uri})
        CanvasStore(self.profile).save(Book((page,), page.id))
        self.services.describe.return_value = SimpleNamespace(title='One', section='ALBUM', detail='',
                art='image://cover', fanart='image://wide', clearlogo='image://logo')
        self.services.available.return_value = False
        ui = self.start()
        saved = self.store.path.read_bytes()
        self.assertTrue(self.window.props['Tessera.Background'].endswith('tessera-back-teal.png'))
        self.assertEqual(self.window.props['Tessera.Backdrop'], '')
        self.assertEqual(self.window.props['Tessera.Front.Photo'], 'image://wide')
        self.toolbar(r.EDIT)
        for mode, art in [('Clear logo', 'image://logo'), ('Native (same image as Auto)', 'image://cover')]:
            self.toolbar(r.TILE_MENU, 'Change appearance', 'One', 'Media artwork', 'Media artwork mode', mode)
            self.assertEqual(self.window.props['Tessera.Front.Icon'], art)
            self.assertEqual(self.window.props['Tessera.Front.Photo'], '')
            self.remote('back')
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(ui.grid.page.background['pack'], uri)
        self.services.available.assert_called_once_with(uri)

    def test_spacer_is_editable_but_has_no_visible_face_or_action_on_home(self):
        self.services.describe.return_value = SimpleNamespace(title='', section='', detail='', art='')
        self.start(GridState(()))
        self.remote('select')
        self.toolbar(r.TILE_MENU, 'Add content tile', 'Spacer', '1. Home', 'Use page default')
        self.assertEqual(self.window.props['Tessera.Front.Title'], 'Spacer')
        self.remote('select', 'back')
        self.assertEqual(self.window.focus, r.PROXY)
        self.assertEqual(self.window.props['Tessera.Face0.Base'], '')
        self.services.choices.assert_not_called()

    def test_two_swaps_rebase_and_cancel_in_flight(self):
        ui = self.start(DEFAULT_STATE)
        self.remote('up', 'select', 'select', 'right')
        sc = ui.scene
        self.assertEqual(set(sc.flights), {'movies', 'tvshows'})
        sc.frame(r.TRAVEL / 4)
        self.assertTrue(r.X < sc.rendered['movies'][0] < sc.rendered['tvshows'][0] < r.X+r.DX)
        self.clock.return_value = r.TRAVEL/2
        self.remote('down')  # new destination between frames
        sc.frame(self.clock.return_value)
        self.assertEqual(sc.rendered['movies'], (round(r.X+r.DX/2), r.Y))
        self.assertEqual(self.window.controls[r.FRONT].xy, sc.rendered['movies'])
        self.assertEqual(self.window.focus, r.FIRST)
        self.assertEqual(self.window.props['Tessera.Pending'], '1')
        self.clock.return_value = r.TRAVEL
        sc.frame(self.clock.return_value)
        self.assertEqual(sc.rendered['tvshows'], (r.X, r.Y))
        self.remote('back')
        sc.frame(1.0)
        self.assertEqual(sc.flights, {})
        self.assertEqual(sc.rendered, {t.key: r.rect(t)[:2] for t in DEFAULT_STATE.tiles})
        self.assertEqual(self.window.props['Tessera.Pending'], '')
        self.assertFalse(self.store.path.exists())

    def test_v1_reopens_on_exact_rectangles_without_an_implicit_save(self):
        order = DEFAULT_ORDER[::-1]
        legacy = LayoutStore(self.profile)
        legacy.save(order)
        before = legacy.path.read_bytes()
        ui = self.start(key='continue-watching')  # absent from every v1 document
        self.assertEqual(ui.key, order[0])
        self.assertEqual(self.window.props['Tessera.Front.Title'], BY_KEY[order[0]].label)
        for i, key in enumerate(order):
            hit = self.window.controls[r.FIRST+ui.scene.slots[key]]
            self.assertEqual((hit.xy, hit.w, hit.h), ((r.X+i%4*r.DX, r.Y+i//4*r.DY), r.W, r.H))
            self.assertEqual(ui.scene.rendered[key], hit.xy)
        self.assertEqual(legacy.path.read_bytes(), before)

    def test_mixed_drag_blocks_at_edge_without_changing_focus(self):
        ui = self.start()
        self.remote('up', 'select', 'select', 'left')
        self.assertIn('Blocked:', self.window.props['Tessera.Hint'])
        self.assertEqual(ui.grid.preview, FACTORY)
        self.assertEqual(ui.grid.held, 'movies')
        self.assertEqual(self.window.focus, r.FIRST)
        self.remote('right', 'select')
        self.assertEqual(self.store.load()[0].page.grid.tile('movies'), Tile('movies', 1, 0, 2))
        self.assertEqual(self.store.load()[0].page.grid.tile('tvshows'), Tile('tvshows', 0, 0))

    def test_resize_renders_blocker_and_requires_select_or_back(self):
        ui = self.start(DEFAULT_STATE)
        self.remote('up', 'select')
        for confirm in ('back', 'select'):
            self.services.choose.side_effect = [0, 1]  # Movies, 2×1 (TV shows obstructs)
            self.remote('up', 'select')
            self.assertTrue(ui.grid.pending)
            self.assertIn('Moves TV shows', self.window.props['Tessera.Hint'])
            ui.scene.frame(1.0)
            self.assertEqual(self.window.controls[r.FRONT].w, r.W+r.DX)
            self.assertEqual(self.window.controls[r.FACE+1].xy, (r.X, r.Y+3*r.DY))
            self.assertEqual(self.store.load()[0].page.grid, DEFAULT_STATE)
            self.remote(confirm)
            if confirm == 'back':
                self.assertEqual(self.window.controls[r.FRONT].w, r.W)
                self.assertFalse(self.store.path.exists())
        self.assertEqual(self.store.load()[0].page.grid.tile('movies').width, 2)
        self.assertFalse(ui.grid.pending)

    def test_empty_add_remove_undo_and_presets_are_reachable(self):
        ui = self.start(GridState(()), 'missing')
        self.assertEqual(self.window.focus, r.PROXY)
        self.remote('select')
        self.assertEqual(self.window.focus, r.TILE_MENU)
        self.services.choose.return_value = 0
        self.remote('select', 'select')  # add preview and save
        self.assertEqual(ui.key, 'movies')
        self.services.choose.side_effect = [5, 0]
        self.remote('up', 'right', 'select')  # Resize → Tile → Remove
        self.assertEqual(ui.grid.preview.tiles, ())
        self.remote('select')
        self.assertEqual(self.store.load()[0].page.grid.tiles, ())
        self.remote('up', 'right', 'right', 'select')  # Tile → Canvas → Undo
        self.assertEqual(ui.grid.committed.tiles, (Tile('movies', 0, 0),))
        self.services.choose.side_effect = [7, 2, 7, -1]
        self.remote('left', 'select', 'select')  # Canvas → Page preset → Minimal
        self.assertEqual(self.store.load()[0].page.grid, MINIMAL)
        self.remote('up', 'right', 'right', 'select')  # Presets again
        self.assertEqual(self.services.choose.call_args.args[1], ['Tessera', 'Traditional', 'Minimal'])

    def test_widgets_retain_metadata_and_only_refresh_on_transitions(self):
        card = Media('movie', 1, 'A film', 'image://poster', '2024', '', 90)
        self.services.items.side_effect = lambda k: (card,) if k == 'recently-added' else ()
        ui = self.start(key='recently-added')
        self.assertEqual(self.window.props['Tessera.Front.Preview'], 'A film · 2024')
        self.assertEqual(self.window.props['Tessera.Front.Icon'], 'image://poster')
        self.assertEqual(self.services.items.call_count, 2)
        self.remote('right', 'left')
        self.assertEqual(self.services.items.call_count, 2)
        self.remote('select')
        self.services.browse.assert_called_once_with('recently-added', (card,))
        self.assertEqual(self.services.items.call_count, 4)
        base = 1000+(r.FRONT-r.FACE)*10
        title, section, preview = [self.window.controls[base+i] for i in (3, 1, 5)]
        self.assertLess(section.xy[1]+section.h, title.xy[1])
        self.assertLessEqual(title.xy[1]+title.h, preview.xy[1])
        self.assertEqual(ui.scene.flights, {})

    def test_reduce_motion_persists_and_placements_snap(self):
        self.start(DEFAULT_STATE)
        self.remote('up', 'right', 'select')
        self.assertTrue(self.store.load()[0].page.grid.reduced_motion)
        ui = self.start()
        self.remote('up', 'select', 'select', 'right')
        self.assertEqual(ui.scene.flights, {})
        self.assertEqual(self.window.controls[r.FRONT].xy, (r.X+r.DX, r.Y))
        self.assertEqual(ui.grid.held, 'movies')

    def test_failed_placement_can_be_retried_without_losing_preview(self):
        ui = self.start(DEFAULT_STATE)
        self.remote('up', 'select', 'select', 'right')
        with patch.object(self.store, 'save', side_effect=OSError('read only')):
            self.remote('select')
        self.assertEqual(ui.grid.committed, DEFAULT_STATE)
        self.assertTrue(ui.grid.pending)
        self.assertIn('retry', self.window.props['Tessera.Hint'])
        candidate = ui.grid.preview
        self.remote('select')
        self.assertEqual(self.store.load()[0].page.grid, candidate)
