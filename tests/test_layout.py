import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

ADDON = Path(__file__).resolve().parents[1] / "script.tessera.layout"
sys.path.insert(0, str(ADDON))
from resources.lib.layout import BY_KEY, DEFAULT_ORDER, Layout
from resources.lib.storage import LayoutStore, MAX_BYTES


class SpatialEditTests(unittest.TestCase):
    def test_multiple_swaps_cancel_to_pickup_not_last_neighbour(self):
        layout = Layout()
        layout.toggle_edit()
        layout.pickup(0)
        for slot in (1, 5, 4):
            self.assertTrue(layout.move_to(slot))
            self.assertEqual(layout.order[slot], "movies")
        self.assertEqual(layout.committed, DEFAULT_ORDER)
        self.assertEqual(layout.cancel(), 0)
        self.assertEqual(layout.order, DEFAULT_ORDER)
        self.assertIsNone(layout.held)
        self.assertTrue(layout.editing)

    def test_browsing_and_edge_or_diagonal_moves_cannot_rearrange(self):
        layout = Layout()
        layout.pickup(3)
        self.assertFalse(layout.move_to(7))
        layout.toggle_edit()
        layout.pickup(3)
        for slot in (3, 4, 6, -1, 12):
            self.assertFalse(layout.move_to(slot))
        self.assertEqual(layout.order, DEFAULT_ORDER)
        self.assertTrue(layout.move_to(7))
        self.assertEqual(layout.order[7], "favourites")


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(self.tmp.cleanup)
        self.store = LayoutStore(Path(self.tmp.name) / "current")

    def test_commit_then_cancel_survives_reopen_in_correct_profile(self):
        self.assertEqual(self.store.load(), (DEFAULT_ORDER, ""))
        layout = Layout()
        layout.toggle_edit()
        layout.pickup(0)
        layout.move_to(1)
        self.assertFalse(self.store.path.exists())
        layout.place(self.store.save)
        saved = layout.order
        layout.pickup(1)
        layout.move_to(5)
        self.assertEqual(layout.cancel(), 1)
        self.assertEqual(layout.order, saved)
        self.assertEqual(LayoutStore(self.store.path.parent).load(), (saved, ""))
        self.assertEqual(LayoutStore(Path(self.tmp.name) / "other").load(), (DEFAULT_ORDER, ""))
        self.assertEqual(json.loads(self.store.path.read_text()), {"version": 1, "order": list(saved)})

    def test_failed_replace_keeps_previous_document_and_retryable_preview(self):
        self.store.save(DEFAULT_ORDER)
        before = self.store.path.read_bytes()
        layout = Layout()
        layout.toggle_edit()
        layout.pickup(2)
        layout.move_to(6)
        with patch("resources.lib.storage.os.replace", side_effect=OSError("unavailable")):
            with self.assertRaises(OSError):
                layout.place(self.store.save)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(list(self.store.path.parent.iterdir()), [self.store.path])
        self.assertEqual(layout.committed, DEFAULT_ORDER)
        self.assertEqual(layout.held, 6)
        layout.place(self.store.save)
        self.assertEqual(self.store.load(), (layout.committed, ""))
        self.assertEqual(layout.committed[6], "music")
        self.assertIsNone(layout.held)

    def test_malformed_data_recovers_without_writing_until_placement(self):
        self.store.path.parent.mkdir()
        orders = (None, {}, DEFAULT_ORDER[:-1], DEFAULT_ORDER + ("extra",),
                  DEFAULT_ORDER[:-1] + ("movies",), DEFAULT_ORDER[:-1] + ("unknown",),
                  DEFAULT_ORDER[:-1] + (["settings"],))
        invalid = [json.dumps({"version": 1, "order": order}).encode() for order in orders]
        invalid += [json.dumps({"version": v, "order": DEFAULT_ORDER}).encode() for v in (True, 2, "1")]
        invalid += [b"[]", b"{", b"\xff", b" " * (MAX_BYTES + 1), b"[" * 1200 + b"]" * 1200]
        for data in invalid:
            with self.subTest(length=len(data), prefix=data[:32]):
                self.store.path.write_bytes(data)
                order, notice = self.store.load()
                self.assertEqual(order, DEFAULT_ORDER)
                self.assertTrue(notice)
                self.assertEqual(self.store.path.read_bytes(), data)
        layout = Layout(order)
        layout.toggle_edit()
        layout.pickup(0)
        layout.place(self.store.save)
        self.assertEqual(self.store.load(), (DEFAULT_ORDER, ""))

    def test_nonlocal_profile_is_never_used_as_relative_path(self):
        store = LayoutStore("special://untranslated/profile")
        order, notice = store.load()
        self.assertEqual(order, DEFAULT_ORDER)
        self.assertTrue(notice)
        with self.assertRaises(OSError):
            store.save(order)


class WindowContractTests(unittest.TestCase):
    def test_clean_rebuild_reproduces_shipped_launcher_and_artwork(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest('Pillow is required to rebuild development artwork')
        from tests import build_visuals

        with TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            res = Path(tmp) / 'resources'
            skin = res / 'skins' / 'Default'
            with patch.multiple(build_visuals, RES=res, SKIN=skin, MEDIA=skin/'media'):
                build_visuals.artwork()
                build_visuals.style_artwork()
                build_visuals.window_xml()
            shipped = ADDON / 'resources'
            self.assertEqual({p.relative_to(skin) for p in skin.rglob('*') if p.is_file()},
                             {p.relative_to(build_visuals.SKIN) for p in build_visuals.SKIN.rglob('*') if p.is_file()})
            for path in res.rglob('*.png'):
                with self.subTest(asset=path.name), Image.open(path) as built, Image.open(shipped/path.relative_to(res)) as original:
                    self.assertEqual((built.mode, built.size), (original.mode, original.size))
                    self.assertTrue(built.tobytes() == original.tobytes())  # PNG compression may differ
            xml = Path('skins/Default/1080i/TesseraHome.xml')
            self.assertEqual((res/xml).read_bytes(), (shipped/xml).read_bytes())

    def test_shipped_controls_leave_spatial_focus_to_the_grid_controller(self):
        skin = ADDON / "resources" / "skins" / "Default"
        window = ET.parse(skin / "1080i" / "TesseraHome.xml")
        buttons = {int(c.get("id")): c for c in window.findall(".//control[@type='button']")}
        self.assertIn(int(window.findtext('defaultcontrol')), buttons)
        ids = [n.get('id') for n in window.findall('.//control[@id]')]
        self.assertEqual(len(set(ids)), len(ids))
        for id_, node in buttons.items():
            for direction in ("onleft", "onright", "onup", "ondown"):
                self.assertEqual(int(node.findtext(direction)), id_)
        for i in range(16):  # retained slots represent placements, independent of catalog size
            self.assertIn(f'Face{i}.Title', buttons[300+i].findtext('label'))

        media = skin / "media"
        literal = {n.text for kind in ("texture", "texturefocus", "texturenofocus")
                   for n in window.iter(kind) if not n.text.startswith("$INFO[")}
        for name in literal | {"tessera-" + key + ".png" for key in BY_KEY}:
            self.assertTrue((media / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()
