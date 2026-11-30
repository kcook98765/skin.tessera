"""Source-only motion checks: clocked input, XML rectangles and native handoff guards."""

import importlib.util
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

ADDON = Path(__file__).resolve().parents[1] / "script.mosaic.layout"
MEDIA = ADDON / "resources/skins/Default/media"
XML = MEDIA.parent / "1080i/MosaicHome.xml"
sys.path.insert(0, str(ADDON))
from resources.lib.layout import DEFAULT_ORDER
from resources.lib.storage import LayoutStore

# Load the adapter against explicit test doubles (never execute Kodi or its stubs).
spec = importlib.util.spec_from_file_location("resources.lib.motion_under_test", ADDON / "resources/lib/launcher.py")
motion = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, xbmc=SimpleNamespace(), xbmcgui=SimpleNamespace(WindowXML=object)):
    spec.loader.exec_module(motion)


class Control:
    def __init__(self, node):
        self.position = (int(node.findtext("left")), int(node.findtext("top")))

    def getPosition(self):
        return self.position

    def setPosition(self, x, y):
        self.position = (x, y)


class Window:
    def __init__(self):
        self.controls = {int(n.get("id")): Control(n) for n in ET.parse(XML).findall(".//control[@id]")}
        self.props = {}
        self.focus = motion.FIRST

    def getControl(self, id_):
        return self.controls[id_]

    def getFocusId(self):
        return self.focus

    def setFocusId(self, id_):
        self.focus = id_

    def setProperty(self, key, value):
        self.props[key] = value

    def clearProperty(self, key):
        self.props.pop(key, None)


class MotionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.profile = Path(tmp.name)
        self.store = LayoutStore(self.profile)
        self.window = Window()
        self.ui = motion.Launcher(self.window, self.store, MEDIA, self.profile)
        clock = patch.object(motion, 'monotonic', return_value=0.0)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.ui.handle('init', None)

    def test_rebase_two_swaps_and_cancel_while_moving(self):
        ui = self.ui
        scene = ui.scene
        anchors = scene.anchors
        ui.handle('click', motion.EDIT)
        ui.handle('click', motion.FIRST)
        ui.handle('focus', motion.FIRST+1)
        self.assertEqual(set(scene.flights), {'movies', 'tvshows'})
        scene.frame(motion.TRAVEL / 4)
        a, b = anchors[0][0], anchors[1][0]
        self.assertTrue(a < scene.groups['movies'].position[0] < scene.groups['tvshows'].position[0] < b)
        self.assertEqual(scene.overlay.position, scene.groups['movies'].position)
        # Second direction arrives *between* frames. Retarget from t=.5, not
        # the previous painted frame, stale departure, or previous destination.
        self.clock.return_value = motion.TRAVEL / 2
        ui.handle('focus', motion.FIRST+5)
        scene.frame(self.clock.return_value)
        self.assertEqual(scene.overlay.position, (round((a+b)/2), anchors[0][1]))
        self.assertEqual(self.window.props['Mosaic.Front.Title'], 'Movies')
        self.assertEqual(self.window.props['Mosaic.Slot5.Title'], 'Movies')
        self.assertEqual(self.window.props['Mosaic.PickedSlot'], '5')
        self.clock.return_value = motion.TRAVEL
        scene.frame(self.clock.return_value)
        self.assertEqual(scene.groups['tvshows'].position, anchors[0])
        self.assertNotIn(scene.overlay.position, anchors)
        ui.handle('back', None)
        scene.frame(self.clock.return_value + motion.TRAVEL + 0.001)
        self.assertEqual(scene.flights, {})
        self.assertEqual([scene.groups[key].position for key in DEFAULT_ORDER], anchors)
        self.assertEqual(scene.overlay.position, anchors[0])
        self.assertEqual(self.window.focus, motion.FIRST)
        self.assertEqual(self.window.props['Mosaic.PickedSlot'], '')
        self.assertFalse(self.store.path.exists())

    def test_reduce_motion_reachable_and_persists_without_rewriting_order(self):
        tree = ET.parse(XML)
        edit = tree.find(".//control[@id='210']")
        reduce = tree.find(".//control[@id='211']")
        self.assertEqual(int(edit.findtext('onleft')), motion.REDUCE)
        self.assertEqual(int(reduce.findtext('onright')), motion.EDIT)
        self.ui.handle('click', motion.REDUCE)
        self.assertEqual(self.window.props['Mosaic.MotionLabel'], 'Reduce motion: On')
        ui = motion.Launcher(self.window, self.store, MEDIA, self.profile)
        ui.handle('init', None)
        ui.handle('focus', motion.FIRST+3)
        ui.handle('focus', motion.EDIT)
        ui.handle('click', motion.EDIT)
        self.assertEqual(self.window.focus, motion.FIRST)
        # A Right after Edit moves focus; only a subsequent Select picks up.
        right = int(tree.find(".//control[@id='300']").findtext('onright'))
        ui.handle('focus', right)
        self.assertIsNone(ui.layout.held)
        self.assertEqual(ui.layout.order, DEFAULT_ORDER)
        ui.handle('click', right)
        ui.handle('focus', right+1)
        self.assertEqual(ui.scene.flights, {})
        self.assertEqual(ui.scene.overlay.position, ui.scene.anchors[2])
        self.assertEqual(ui.scene.groups['music'].position, ui.scene.anchors[1])
        self.assertFalse(self.store.path.exists())
        ui.handle('click', right+1)
        ui.handle('focus', motion.REDUCE)
        ui.handle('click', motion.REDUCE)
        self.assertFalse(motion.Launcher(self.window, self.store, MEDIA, self.profile).reduced)
        self.assertEqual(self.store.load()[0], ui.layout.order)

    def test_title_and_section_are_separate_at_360p_and_hit_targets_stay_named(self):
        xml = ET.parse(XML)
        ids = [int(c.get('id')) for c in xml.findall('.//control[@id]')]
        self.assertEqual(len(set(ids)), len(ids))
        for group_id in [motion.FACE+i for i in range(len(DEFAULT_ORDER))] + [motion.FRONT]:
            group = xml.find(".//control[@id='{}']".format(group_id))
            section, title = group.findall("control[@type='label']")
            section_bottom = int(section.findtext('top')) + int(section.findtext('height'))
            self.assertGreaterEqual((int(title.findtext('top')) - section_bottom) // 3, 8)
            self.assertLessEqual(int(title.findtext('top')) + int(title.findtext('height')), int(group.findtext('height')))
        for slot, key in enumerate(DEFAULT_ORDER):
            node = xml.find(".//control[@id='{}']".format(motion.FIRST + slot))
            self.assertIn('Slot{}.Title'.format(slot), node.findtext('label'))
            self.assertEqual(node.findtext('focusedcolor')[:2], '00')
            artwork = Path(self.window.props['Mosaic.Face{}.Icon'.format(slot)])
            self.assertEqual(artwork, MEDIA / ('mosaic-' + key + '.png'))
            self.assertTrue(artwork.is_file())

    def test_early_foreground_loss_does_not_send_previous_window(self):
        window = Mock()
        other = SimpleNamespace(getProperty=lambda key: '')
        fake_gui = SimpleNamespace(getCurrentWindowId=lambda: 10025, Window=lambda id_: other)
        with patch.object(motion, 'MosaicWindow', return_value=window), patch.object(motion, 'xbmcgui', fake_gui), \
             patch.object(motion, 'xbmc', SimpleNamespace(Monitor=Mock)):
            self.assertIsNone(motion.run_window(str(ADDON), self.store, self.profile))
        window.close.assert_not_called()
