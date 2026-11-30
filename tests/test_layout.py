import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

ADDON = Path(__file__).resolve().parents[1] / "script.mosaic.layout"
sys.path.insert(0, str(ADDON))
from resources.lib.layout import COLUMNS, DEFAULT_ORDER, Layout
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
    def test_shipped_focus_graph_matches_spatial_moves_and_reaches_edit(self):
        skin = ADDON / "resources" / "skins" / "Default"
        window = ET.parse(skin / "1080i" / "MosaicHome.xml")
        buttons = {int(c.get("id")): c for c in window.findall(".//control[@type='button']")}
        first = int(window.findtext("defaultcontrol"))
        edit = 210
        self.assertIn(int(buttons[edit].findtext("ondown")), range(first, first + COLUMNS))
        for slot in range(len(DEFAULT_ORDER)):
            node = buttons[first + slot]
            layout = Layout()
            layout.toggle_edit()
            layout.pickup(slot)
            direct = set()
            for direction in ("onleft", "onright", "onup", "ondown"):
                for link in node.findall(direction):
                    dest = int(link.text)
                    self.assertIn(dest, buttons)
                    if dest != edit and dest != first + slot:
                        direct.add(dest - first)
            # A wrong XML link could move native focus somewhere the model rejects.
            for dest in range(len(DEFAULT_ORDER)):
                self.assertEqual(layout.move_to(dest), dest in direct)
                if dest in direct:
                    self.assertTrue(layout.move_to(slot))
            if slot < COLUMNS:
                up = node.findall("onup")
                self.assertEqual({int(link.text) for link in up}, {edit, first + slot})
                self.assertEqual(up[1].get("condition"), "!" + up[0].get("condition"))

        media = skin / "media"
        literal = {n.text for kind in ("texture", "texturefocus", "texturenofocus")
                   for n in window.iter(kind) if not n.text.startswith("$INFO[")}
        for name in literal | {"mosaic-" + key + ".png" for key in DEFAULT_ORDER}:
            self.assertTrue((media / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()
