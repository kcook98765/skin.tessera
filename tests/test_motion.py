"""Replay real controller events against the shipped XML control pool and a fake clock."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

ADDON = Path(__file__).resolve().parents[1] / 'script.mosaic.layout'
MEDIA = ADDON / 'resources/skins/Default/media'
XML = MEDIA.parent / '1080i/MosaicHome.xml'
sys.path.insert(0, str(ADDON))
from resources.lib import editor, renderer as r
from resources.lib.content import Media
from resources.lib.grid import DEFAULT_STATE, GridState, Tile
from resources.lib.gridstore import GridStore
from resources.lib.layout import BY_KEY, DEFAULT_ORDER
from resources.lib.presets import FACTORY, MINIMAL
from resources.lib.storage import LayoutStore


class Control:
    def setPosition(self, x, y):
        self.xy = (x, y)

    def setWidth(self, w):
        self.w = w

    def setHeight(self, h):
        self.h = h


class Window:
    def __init__(self):
        self.controls = {int(n.get('id')): Control() for n in ET.parse(XML).findall('.//control[@id]')}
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
        clock = patch.object(editor, 'monotonic', return_value=0.0)
        self.clock = clock.start()
        self.addCleanup(clock.stop)

    def start(self, state=FACTORY, key=''):
        self.store = GridStore(self.profile, default=state)
        self.ui = editor.Launcher(self.window, self.store, MEDIA, self.services, key)
        self.ui.handle('init')
        return self.ui

    def remote(self, *actions):
        for action in actions:
            if action in ('select', 'back'):
                self.ui.handle(action)
            else:
                self.ui.handle('direction', action)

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
        self.assertEqual(self.window.props['Mosaic.Pending'], '1')
        self.clock.return_value = r.TRAVEL
        sc.frame(self.clock.return_value)
        self.assertEqual(sc.rendered['tvshows'], (r.X, r.Y))
        self.remote('back')
        sc.frame(1.0)
        self.assertEqual(sc.flights, {})
        self.assertEqual(sc.rendered, {t.key: r.rect(t)[:2] for t in DEFAULT_STATE.tiles})
        self.assertEqual(self.window.props['Mosaic.Pending'], '')
        self.assertFalse(self.store.path.exists())

    def test_v1_reopens_on_exact_rectangles_without_an_implicit_save(self):
        order = DEFAULT_ORDER[::-1]
        legacy = LayoutStore(self.profile)
        legacy.save(order)
        before = legacy.path.read_bytes()
        ui = self.start(key='continue-watching')  # absent from every v1 document
        self.assertEqual(ui.key, order[0])
        self.assertEqual(self.window.props['Mosaic.Front.Title'], BY_KEY[order[0]].label)
        for i, key in enumerate(order):
            hit = self.window.controls[r.FIRST+r.KEYS.index(key)]
            self.assertEqual((hit.xy, hit.w, hit.h), ((r.X+i%4*r.DX, r.Y+i//4*r.DY), r.W, r.H))
            self.assertEqual(ui.scene.rendered[key], hit.xy)
        self.assertEqual(legacy.path.read_bytes(), before)

    def test_mixed_drag_blocks_at_edge_without_changing_focus(self):
        ui = self.start()
        self.remote('up', 'select', 'select', 'left')
        self.assertIn('Blocked:', self.window.props['Mosaic.Hint'])
        self.assertEqual(ui.grid.preview, FACTORY)
        self.assertEqual(ui.grid.held, 'movies')
        self.assertEqual(self.window.focus, r.FIRST)
        self.remote('right', 'select')
        self.assertEqual(self.store.load()[0].tile('movies'), Tile('movies', 1, 0, 2))
        self.assertEqual(self.store.load()[0].tile('tvshows'), Tile('tvshows', 0, 0))

    def test_resize_renders_blocker_and_requires_select_or_back(self):
        ui = self.start(DEFAULT_STATE)
        self.remote('up', 'select')
        for confirm in ('back', 'select'):
            self.services.choose.side_effect = [0, 1]  # Movies, 2×1 (TV shows obstructs)
            self.remote('up', 'select')
            self.assertTrue(ui.grid.pending)
            self.assertIn('Moves TV shows', self.window.props['Mosaic.Hint'])
            ui.scene.frame(1.0)
            self.assertEqual(self.window.controls[r.FRONT].w, r.W+r.DX)
            self.assertEqual(self.window.controls[r.FACE+1].xy, (r.X, r.Y+3*r.DY))
            self.assertEqual(self.store.load()[0], DEFAULT_STATE)
            self.remote(confirm)
            if confirm == 'back':
                self.assertEqual(self.window.controls[r.FRONT].w, r.W)
                self.assertFalse(self.store.path.exists())
        self.assertEqual(self.store.load()[0].tile('movies').width, 2)
        self.assertFalse(ui.grid.pending)

    def test_empty_add_remove_undo_and_presets_are_reachable(self):
        ui = self.start(GridState(()), 'missing')
        self.assertEqual(self.window.focus, r.EDIT)
        self.remote('select')
        self.assertEqual(self.window.focus, r.ADD)
        self.services.choose.return_value = 0
        self.remote('select', 'select')  # add preview and save
        self.assertEqual(ui.key, 'movies')
        self.remote('up', 'right', 'right', 'select')  # Resize → Add → Remove
        self.assertEqual(ui.grid.preview.tiles, ())
        self.remote('select')
        self.assertEqual(self.store.load()[0].tiles, ())
        self.remote('right', 'right', 'select')  # Add → Remove → Undo
        self.assertEqual(ui.grid.committed.tiles, (Tile('movies', 0, 0),))
        self.services.choose.return_value = 2
        self.remote('right', 'right', 'select', 'select')  # Arrange → Presets → Minimal
        self.assertEqual(self.store.load()[0], MINIMAL)
        self.remote('up', *(['right']*5), 'select')  # Presets again
        self.assertEqual(self.services.choose.call_args.args[1], ['Mosaic', 'Traditional', 'Minimal'])

    def test_widgets_retain_metadata_and_only_refresh_on_transitions(self):
        card = Media('movie', 1, 'A film', 'image://poster', '2024', '', 90)
        self.services.items.side_effect = lambda k: (card,) if k == 'recently-added' else ()
        ui = self.start(key='recently-added')
        self.assertEqual(self.window.props['Mosaic.Front.Preview'], 'A film · 2024')
        self.assertEqual(self.window.props['Mosaic.Front.Icon'], 'image://poster')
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
        self.assertTrue(self.store.load()[0].reduced_motion)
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
        self.assertIn('retry', self.window.props['Mosaic.Hint'])
        candidate = ui.grid.preview
        self.remote('select')
        self.assertEqual(self.store.load()[0], candidate)
