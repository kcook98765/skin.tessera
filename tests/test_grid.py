import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ADDON = Path(__file__).resolve().parents[1] / "script.tessera.layout"
sys.path.insert(0, str(ADDON))
from resources.lib.grid import DEFAULT_STATE, Grid, GridState, Tile, focus
from resources.lib.presets import FACTORY, MINIMAL
from resources.lib.gridstore import GridStore, MAX_BYTES
from resources.lib.layout import DEFAULT_ORDER
from resources.lib.storage import LayoutStore


class GridTests(unittest.TestCase):
    def test_geometry_and_snapshot_types_are_strict(self):
        for args in (("movies", True, 0), ("movies", 0, 1.0), ("movies", 0, 0, True),
                     ("movies", 0, 0, 1, "2"), ("movies", 0, 0, 3), ("movies", 0, 0, 0),
                     ("movies", -1, 0), ("movies", 4, 0), ("movies", 3, 0, 2),
                     ("movies", 0, 3, 1, 2), ("ActivateWindow(Settings)", 0, 0)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                Tile(*args)
        wide = Tile("movies", 0, 0, 2, 2)
        touching = Tile("music", 2, 2, 2, 2)
        self.assertEqual(GridState((touching, wide)).tiles, (wide, touching))
        for tiles, motion in (((wide, Tile("movies", 3, 3)), False),
                              ((wide, Tile("music", 1, 1)), False),
                              ((wide,), 0), (("movies",), False)):
            with self.subTest(tiles=tiles, motion=motion), self.assertRaises(ValueError):
                GridState(tiles, motion)

    def test_focus_prefers_beam_overlap_then_alignment_and_breaks_ties_by_anchor(self):
        source = Tile("movies", 0, 1, 1, 2)
        near_diagonal = Tile("music", 1, 0)
        far_beam = Tile("games", 3, 1, 1, 2)
        state = GridState((source, near_diagonal, far_beam))
        self.assertEqual(focus(state, "movies", "right"), "games")
        self.assertEqual(focus(state, "games", "left"), "movies")
        self.assertIsNone(focus(state, "movies", "left"))
        upper = Tile("music", 2, 0, 1, 2)
        lower = Tile("tvshows", 2, 2, 1, 2)
        self.assertEqual(focus(GridState((lower, upper, source)), "movies", "right"), "music")
        wide = Tile("movies", 1, 0, 2)
        grazing = Tile("music", 0, 2, 2)
        aligned = Tile("tvshows", 2, 2, 1, 2)
        self.assertEqual(focus(GridState((wide, grazing, aligned)), "movies", "down"), "tvshows")

    def test_pickup_empty_step_and_mixed_swap_have_independent_cancel(self):
        state = GridState((Tile("movies", 0, 0, 2), Tile("music", 3, 0)))
        grid = Grid(state)
        self.assertFalse(grid.move("right"))
        self.assertTrue(grid.pickup("movies"))
        self.assertTrue(grid.move("right"))
        self.assertEqual(grid.preview.tile("movies"), Tile("movies", 1, 0, 2))
        self.assertTrue(grid.move("right"))
        self.assertEqual(grid.preview.tiles, (Tile("music", 1, 0), Tile("movies", 2, 0, 2)))
        preview = grid.preview
        for direction in ("right", "up", "diagonal"):
            result = grid.move(direction)
            self.assertFalse(result.ok)
            self.assertTrue(result.reason)
            self.assertIs(grid.preview, preview)
        self.assertIs(grid.committed, state)
        self.assertEqual(grid.cancel(), "movies")
        self.assertIs(grid.preview, state)
        self.assertFalse(grid.pending)
        self.assertIsNone(grid.held)

    def test_move_refuses_two_blockers_or_a_swap_that_hits_another_tile(self):
        layouts = ((Tile("movies", 0, 0, 1, 2), Tile("music", 1, 0), Tile("tvshows", 1, 1)),
                   (Tile("movies", 1, 1), Tile("music", 2, 1, 1, 2), Tile("tvshows", 1, 2)))
        for tiles in layouts:
            with self.subTest(tiles=tiles):
                state = GridState(tiles)
                grid = Grid(state)
                grid.pickup("movies")
                self.assertFalse(grid.move("right"))
                self.assertIs(grid.preview, state)
                self.assertEqual(grid.held, "movies")

    def test_resize_previews_single_relocation_and_cycles_against_committed(self):
        state = GridState((Tile("movies", 0, 0), Tile("tvshows", 1, 0, 1, 2), Tile("music", 2, 0)))
        grid = Grid(state)
        self.assertFalse(grid.resize("movies", 2, 1))
        self.assertTrue(grid.resize("movies", 2, 1, relocate=True))
        self.assertEqual(grid.preview.tile("movies"), Tile("movies", 0, 0, 2))
        self.assertEqual(grid.preview.tile("tvshows"), Tile("tvshows", 3, 0, 1, 2))
        preview = grid.preview
        for width, height in ((True, 1), (3, 1)):
            self.assertFalse(grid.resize("movies", width, height, relocate=True))
            self.assertIs(grid.preview, preview)
        self.assertTrue(grid.resize("movies", 1, 2, relocate=True))
        self.assertEqual(grid.preview.tile("tvshows"), state.tile("tvshows"))
        self.assertEqual(grid.preview.tile("movies"), Tile("movies", 0, 0, 1, 2))
        self.assertIs(grid.committed, state)
        grid.cancel()
        self.assertIs(grid.preview, state)

    def test_resize_refuses_boundaries_multiple_blockers_and_no_honest_fit(self):
        # Widening Movies would leave one free cell, too small for TV shows.
        full = GridState((Tile("movies", 0, 0), Tile("tvshows", 1, 0, 2), Tile("music", 3, 0),
                          Tile("videos", 0, 1, 2, 2), Tile("pictures", 2, 1, 2, 2),
                          Tile("games", 0, 3, 2), Tile("addons", 2, 3), Tile("weather", 3, 3)))
        for state, key, width, height in ((full, "music", 2, 1), (full, "movies", 2, 1),
                                          (DEFAULT_STATE, "movies", 2, 2)):
            with self.subTest(key=key, width=width, height=height):
                grid = Grid(state)
                self.assertFalse(grid.resize(key, width, height, relocate=True))
                self.assertIs(grid.preview, state)
                self.assertFalse(grid.pending)

    def test_preset_and_arrangement_preview_keep_keys_footprints_and_preferences(self):
        grid = Grid(GridState(FACTORY.tiles, True))
        self.assertTrue(grid.apply_preset(MINIMAL))
        self.assertEqual(grid.committed.tiles, FACTORY.tiles)
        grid.commit(lambda state: None)
        self.assertTrue(grid.arrange())
        measurements = lambda s: {(tile.key, tile.width, tile.height) for tile in s.tiles}
        self.assertEqual(measurements(grid.preview), measurements(grid.committed))
        self.assertTrue(grid.preview.reduced_motion)
        grid.cancel()
        self.assertEqual(grid.committed.tiles, MINIMAL.tiles)

    def test_add_remove_reset_preferences_and_undo_use_committed_snapshots(self):
        grid = Grid()
        writes = []
        self.assertTrue(grid.remove("movies"))
        self.assertTrue(grid.commit(writes.append))
        removed = grid.committed
        self.assertTrue(grid.add("movies", 2, 1))
        self.assertEqual(grid.preview.tile("movies"), Tile("movies", 0, 3, 2))
        self.assertFalse(grid.undo(writes.append))
        grid.commit(writes.append)
        added = grid.committed
        self.assertFalse(grid.set_reduced_motion(1))
        self.assertTrue(grid.set_reduced_motion(True))
        grid.commit(writes.append)
        motion = grid.committed
        grid.reset()
        grid.commit(writes.append)
        self.assertEqual(grid.committed, GridState(DEFAULT_STATE.tiles, True))
        grid.reset()  # a no-op can be saved, but must not become an undo step
        grid.commit(writes.append)

        def fail_save(_):
            raise OSError("unavailable")

        with self.assertRaises(OSError):
            grid.undo(fail_save)
        self.assertEqual(grid.committed, GridState(DEFAULT_STATE.tiles, True))
        for previous in (motion, added, removed, DEFAULT_STATE):
            self.assertTrue(grid.undo(writes.append))
            self.assertIs(grid.committed, previous)
            self.assertIs(grid.preview, previous)
            self.assertIs(writes[-1], previous)
        self.assertFalse(grid.undo(writes.append))


class GridStoreTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.profile = Path(temp.name)
        self.store = GridStore(self.profile)

    def test_migrate_existing_v1_and_preserve_exact_bytes_for_recovery(self):
        self.assertEqual(self.store.load(), (DEFAULT_STATE, ""))
        self.assertEqual(tuple(tile.key for tile in DEFAULT_STATE.tiles), DEFAULT_ORDER)
        order = DEFAULT_ORDER[::-1]
        LayoutStore(self.profile).save(order)
        v1 = self.store.path.read_bytes()
        state, notice = self.store.load()
        self.assertEqual(notice, "")
        self.assertEqual(state.tiles, tuple(Tile(key, i % 4, i // 4) for i, key in enumerate(order)))
        self.assertEqual(self.store.path.read_bytes(), v1)
        self.assertFalse(self.store.backup_path.exists())
        grid = Grid(state)
        grid.pickup(order[0])
        grid.cancel()
        self.assertEqual(self.store.path.read_bytes(), v1)
        grid.set_reduced_motion(True)
        grid.commit(self.store.save)
        self.assertEqual(self.store.backup_path.read_bytes(), v1)
        self.assertEqual(self.store.load(), (grid.committed, ""))
        self.store.path.write_bytes(b"broken")
        recovered, notice = self.store.load()
        self.assertEqual(recovered, state)
        self.assertTrue(notice)
        self.assertEqual(self.store.path.read_bytes(), b"broken")
        self.store.save(recovered)
        self.assertEqual(self.store.backup_path.read_bytes(), v1)

    def test_v2_serializes_canonically_and_keeps_last_verified_v2(self):
        tiles = (Tile("movies", 0, 0, 2, 2), Tile("tvshows", 2, 0, 2))
        state = GridState(tiles, True)
        self.store.save(state)
        first = self.store.path.read_bytes()
        self.assertEqual(json.loads(first), {"version": 2, "reduced_motion": True, "tiles": [
            {"key": "movies", "x": 0, "y": 0, "width": 2, "height": 2},
            {"key": "tvshows", "x": 2, "y": 0, "width": 2, "height": 1},
        ]})
        self.store.save(GridState(tiles[::-1], True))
        self.assertEqual(self.store.path.read_bytes(), first)
        empty = GridState(())
        self.store.save(empty)
        self.assertEqual(self.store.load(), (empty, ""))
        self.assertEqual(self.store.backup_path.read_bytes(), first)
        self.store.path.unlink()
        recovered, notice = self.store.load()
        self.assertEqual(recovered, state)
        self.assertTrue(notice)
        self.assertFalse(self.store.path.exists())

    def test_invalid_documents_are_rejected_without_rewriting(self):
        record = {"key": "movies", "x": 0, "y": 0, "width": 2, "height": 2}
        base = {"version": 2, "tiles": [record], "reduced_motion": False}
        wrong = [dict(base, version=v) for v in (True, 2.0, "2", 3)]
        wrong += [dict(base, reduced_motion=1), dict(base, tiles={}), dict(base, action="RunScript(x)")]
        for change in ({"x": True}, {"y": "0"}, {"width": 2.0}, {"height": 0}, {"x": 3},
                       {"action": "ActivateWindow(Settings)"}, {"key": "special://profile/file"}):
            wrong.append(dict(base, tiles=[dict(record, **change)]))
        wrong += [dict(base, tiles=[record, dict(record, key="music", x=1)]),
                  dict(base, tiles=[record, dict(record, x=2)]),
                  {"version": 1, "order": DEFAULT_ORDER[:-1]}]
        invalid = [json.dumps(doc).encode() for doc in wrong]
        invalid += [b"{", b"\xff", b" " * (MAX_BYTES + 1), b"[" * 1200 + b"]" * 1200,
                    b'{"version":2,"version":2,"tiles":[],"reduced_motion":false}']
        self.store.backup_path.write_bytes(b"{")
        for data in invalid:
            with self.subTest(prefix=data[:90]):
                self.store.path.write_bytes(data)
                state, notice = self.store.load()
                self.assertEqual(state, DEFAULT_STATE)
                self.assertTrue(notice)
                self.assertEqual(self.store.path.read_bytes(), data)
                self.assertEqual(self.store.backup_path.read_bytes(), b"{")
        grid = Grid(state)
        grid.reset()
        grid.commit(self.store.save)
        self.assertEqual(self.store.load(), (DEFAULT_STATE, ""))
        self.assertEqual(self.store.backup_path.read_bytes(), b"{")

    def test_failed_atomic_replace_leaves_primary_and_preview_retryable(self):
        self.store.save(DEFAULT_STATE)
        before = self.store.path.read_bytes()
        grid = Grid()
        grid.pickup("movies")
        grid.move("right")
        preview = grid.preview
        replace = os.replace

        def fail_primary(source, destination):
            if destination == self.store.path:
                raise OSError("unavailable")
            replace(source, destination)

        with patch("resources.lib.gridstore.os.replace", side_effect=fail_primary):
            with self.assertRaises(OSError):
                grid.commit(self.store.save)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.store.backup_path.read_bytes(), before)
        self.assertCountEqual(self.profile.iterdir(), (self.store.path, self.store.backup_path))
        self.assertIs(grid.preview, preview)
        self.assertEqual(grid.held, "movies")
        self.assertIs(grid.committed, DEFAULT_STATE)
        self.assertTrue(grid.commit(self.store.save))
        self.assertEqual(self.store.load(), (preview, ""))
        self.assertTrue(grid.undo(self.store.save))
        self.assertEqual(self.store.load(), (DEFAULT_STATE, ""))

    def test_nonlocal_profile_has_no_filesystem_target(self):
        store = GridStore("special://untranslated/profile")
        self.assertIsNone(store.path)
        self.assertEqual(store.load()[0], DEFAULT_STATE)
        self.assertTrue(store.load()[1])
        with self.assertRaises(OSError):
            store.save(DEFAULT_STATE)


if __name__ == "__main__":
    unittest.main()
