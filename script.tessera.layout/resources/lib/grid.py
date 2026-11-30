"""Tessera's 4×4 grid and reversible edits, independent of Kodi and storage."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace
import re
from typing import Callable, NamedTuple

from .layout import BY_KEY, DEFAULT_ORDER, validate_order

SIZE = 4
FOOTPRINTS = ((1, 1), (2, 1), (1, 2), (2, 2))
_DIRECTIONS = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}
INSTANCE = re.compile(r"tile-[0-9a-f]{32}")


@dataclass(frozen=True)
class Tile:
    """A catalog or generated instance key and its top-left anchored rectangle."""

    key: str
    x: int
    y: int
    width: int = 1
    height: int = 1

    def __post_init__(self):
        if type(self.key) is not str or not (self.key in BY_KEY or INSTANCE.fullmatch(self.key)):
            raise ValueError("Unknown tile key.")
        if any(type(v) is not int for v in (self.x, self.y, self.width, self.height)):
            raise ValueError("Tile coordinates and dimensions must be integers.")
        if (self.width, self.height) not in FOOTPRINTS:
            raise ValueError("Unsupported tile footprint.")
        if not (0 <= self.x <= SIZE - self.width and 0 <= self.y <= SIZE - self.height):
            raise ValueError("Tile would leave the grid.")


def _overlap(a0, a1, b0, b1):
    return min(a1, b1) - max(a0, b0)


def _intersects(a: Tile, b: Tile) -> bool:
    return (0 < _overlap(a.x, a.x + a.width, b.x, b.x + b.width)
            and 0 < _overlap(a.y, a.y + a.height, b.y, b.y + b.height))


@dataclass(frozen=True)
class GridState:
    """A validated snapshot. Tiles iterate in canonical row-major anchor order."""

    tiles: tuple[Tile, ...]
    reduced_motion: bool = False

    def __post_init__(self):
        if type(self.reduced_motion) is not bool:
            raise ValueError("Reduced motion must be a boolean.")
        if type(self.tiles) is not tuple or any(type(tile) is not Tile for tile in self.tiles):
            raise ValueError("Expected a tuple of tiles.")
        keys = set()
        for index, tile in enumerate(self.tiles):
            if tile.key in keys:
                raise ValueError("Duplicate tile key.")
            if any(_intersects(tile, other) for other in self.tiles[:index]):
                raise ValueError("Tiles overlap.")
            keys.add(tile.key)
        object.__setattr__(self, "tiles", tuple(sorted(self.tiles, key=lambda tile: (tile.y, tile.x))))

    def tile(self, key: str) -> Tile | None:
        """Return the tile for a stable key, or None if it is absent."""
        if type(key) is str:
            return next((tile for tile in self.tiles if tile.key == key), None)
        return None


def from_order(order) -> GridState:
    """Translate a complete v1 order to the same row-major positions in rows 0–2."""
    return GridState(tuple(Tile(key, index % SIZE, index // SIZE)
                           for index, key in enumerate(validate_order(order))))


DEFAULT_STATE = from_order(DEFAULT_ORDER)


def focus(state: GridState, key: str, direction: str) -> str | None:
    """Find a tile starting at or beyond the facing edge, or return None.

    Prefer perpendicular overlap, then forward edge gap, amount of overlap,
    perpendicular gap and center alignment. Final ties use row-major anchors.
    Directions are 'left', 'right', 'up' and 'down'; there is no wrapping.
    """
    source = state.tile(key)
    step = _DIRECTIONS.get(direction) if type(direction) is str else None
    if source is None or step is None:
        return None
    dx, dy = step

    def axes(tile):
        x = (tile.x, tile.x + tile.width)
        y = (tile.y, tile.y + tile.height)
        return (x, y) if dx else (y, x)

    (start, end), (cross_start, cross_end) = axes(source)
    best_score = best_key = None
    for tile in state.tiles:
        (near, far), (lo, hi) = axes(tile)
        gap = near - end if dx + dy > 0 else start - far
        if gap < 0:
            continue
        overlap = _overlap(cross_start, cross_end, lo, hi)
        center_offset = abs(cross_start + cross_end - lo - hi)
        score = (overlap <= 0, gap, -overlap, center_offset, tile.y, tile.x)
        if best_score is None or score < best_score:
            best_score, best_key = score, tile.key
    return best_key


class EditResult(NamedTuple):
    """A valid preview, or a user-facing reason why the preview stayed unchanged."""

    ok: bool
    reason: str = ""

    def __bool__(self):
        return self.ok


def _with_tiles(state: GridState, *tiles: Tile) -> GridState:
    updated = {tile.key: tile for tile in state.tiles}
    updated.update((tile.key, tile) for tile in tiles)
    return GridState(tuple(updated.values()), state.reduced_motion)


def _first_free(tile: Tile, occupied: tuple[Tile, ...]) -> Tile | None:
    for y in range(SIZE - tile.height + 1):
        for x in range(SIZE - tile.width + 1):
            candidate = replace(tile, x=x, y=y)
            if not any(_intersects(candidate, other) for other in occupied):
                return candidate
    return None


class Grid:
    """Manage a committed state, a preview and a bounded session undo history.

    A picked tile moves one cell at a time within its preview. Other edit methods
    propose standalone candidates from committed, so cycling resize options does
    not accumulate relocations. A failed proposal leaves the last valid preview.
    """

    def __init__(self, state: GridState = DEFAULT_STATE):
        if type(state) is not GridState:
            raise ValueError("Expected a GridState.")
        self._committed = self._preview = state
        self._held: str | None = None
        self._pending = False
        self._history: deque[GridState] = deque(maxlen=32)

    @property
    def committed(self) -> GridState:
        """The last successfully applied snapshot."""
        return self._committed

    @property
    def preview(self) -> GridState:
        """The proposed snapshot; equals committed when no edit is pending."""
        return self._preview

    @property
    def pending(self) -> bool:
        """Whether there is a proposal to commit or cancel, including a no-op."""
        return self._pending

    @property
    def held(self) -> str | None:
        """The stable key of the picked tile, if any."""
        return self._held

    def _stage(self, state: GridState) -> EditResult:
        self._preview = state
        self._pending = True
        return EditResult(True)

    def pickup(self, key: str) -> EditResult:
        """Pick up an existing tile when no other edit is pending."""
        if self.pending:
            return EditResult(False, "Finish or cancel the current edit first.")
        tile = self.committed.tile(key)
        if tile is None:
            return EditResult(False, "Tile is not on the grid.")
        self._held = tile.key
        return self._stage(self.committed)

    def move(self, direction: str) -> EditResult:
        """Step the held anchor once; a sole blocker may take the old anchor.

        Both rectangles must fit at the new anchors without any further moves.
        """
        tile = self.preview.tile(self._held) if self._held is not None else None
        if tile is None:
            return EditResult(False, "Pick up a tile first.")
        step = _DIRECTIONS.get(direction) if type(direction) is str else None
        if step is None:
            return EditResult(False, "Choose a grid direction.")
        dx, dy = step
        try:
            candidate = replace(tile, x=tile.x + dx, y=tile.y + dy)
        except ValueError as error:
            return EditResult(False, str(error))
        blockers = [other for other in self.preview.tiles
                    if other.key != tile.key and _intersects(candidate, other)]
        if not blockers:
            return self._stage(_with_tiles(self.preview, candidate))
        if len(blockers) == 1:
            try:
                swapped = replace(blockers[0], x=tile.x, y=tile.y)
                return self._stage(_with_tiles(self.preview, candidate, swapped))
            except ValueError:
                return EditResult(False, "The blocking tile cannot swap into that space.")
        return EditResult(False, "More than one tile blocks the move.")

    def resize(self, key: str, width: int, height: int, *, relocate: bool = False) -> EditResult:
        """Preview an anchored footprint; optionally move one blocker row-major."""
        if self.held is not None:
            return EditResult(False, "Place or cancel the picked tile first.")
        tile = self.committed.tile(key)
        if tile is None:
            return EditResult(False, "Tile is not on the grid.")
        if type(relocate) is not bool:
            return EditResult(False, "Relocation must be a boolean.")
        try:
            candidate = replace(tile, width=width, height=height)
        except ValueError as error:
            return EditResult(False, str(error))
        others = tuple(other for other in self.committed.tiles if other.key != key)
        blockers = [other for other in others if _intersects(candidate, other)]
        if not blockers:
            return self._stage(_with_tiles(self.committed, candidate))
        if len(blockers) > 1:
            return EditResult(False, "More than one tile blocks that size.")
        if not relocate:
            return EditResult(False, "Another tile blocks that size.")
        blocker = blockers[0]
        occupied = (candidate,) + tuple(other for other in others if other.key != blocker.key)
        relocated = _first_free(blocker, occupied)
        if relocated is None:
            return EditResult(False, "There is no space to relocate the blocking tile.")
        return self._stage(_with_tiles(self.committed, candidate, relocated))

    def add(self, key: str, width: int = 1, height: int = 1) -> EditResult:
        """Preview adding an absent catalogue tile at the first free anchor."""
        if self.held is not None:
            return EditResult(False, "Place or cancel the picked tile first.")
        if self.committed.tile(key) is not None:
            return EditResult(False, "Tile is already on the grid.")
        try:
            tile = Tile(key, 0, 0, width, height)
        except ValueError as error:
            return EditResult(False, str(error))
        candidate = _first_free(tile, self.committed.tiles)
        if candidate is None:
            return EditResult(False, "There is no space for that tile.")
        return self._stage(_with_tiles(self.committed, candidate))

    def remove(self, key: str) -> EditResult:
        """Preview removing an existing tile by key."""
        if self.held is not None:
            return EditResult(False, "Place or cancel the picked tile first.")
        tile = self.committed.tile(key)
        if tile is None:
            return EditResult(False, "Tile is not on the grid.")
        return self._stage(replace(self.committed, tiles=tuple(
            other for other in self.committed.tiles if other.key != key)))

    def reset(self) -> EditResult:
        """Preview the factory tiles and positions, keeping the motion preference."""
        return self.apply_preset(DEFAULT_STATE)

    def apply_preset(self, state: GridState) -> EditResult:
        """Preview known tiles and positions, keeping the motion preference."""
        if self.held is not None:
            return EditResult(False, "Place or cancel the picked tile first.")
        return self._stage(replace(self.committed, tiles=state.tiles))

    def arrange(self) -> EditResult:
        """Preview a compact arrangement with wider and taller tiles placed first."""
        if self.held is not None:
            return EditResult(False, "Place or cancel the picked tile first.")
        tiles: tuple[Tile, ...] = ()
        for tile in sorted(self.committed.tiles, key=lambda item: -item.width * item.height):
            arranged = _first_free(tile, tiles)
            if arranged is None:
                return EditResult(False, "These tiles cannot be compacted together.")
            tiles += (arranged,)
        return self._stage(replace(self.committed, tiles=tiles))

    def set_reduced_motion(self, enabled: bool) -> EditResult:
        """Preview a reduced-motion preference change."""
        if self.held is not None:
            return EditResult(False, "Place or cancel the picked tile first.")
        if type(enabled) is not bool:
            return EditResult(False, "Reduced motion must be a boolean.")
        return self._stage(replace(self.committed, reduced_motion=enabled))

    def commit(self, save: Callable[[GridState], None]) -> bool:
        """Save a pending preview before publishing it; errors leave it retryable."""
        if not self.pending:
            return False
        save(self.preview)
        if self.preview != self.committed:
            self._history.append(self.committed)
            self._committed = self.preview
        self.cancel()
        return True

    def cancel(self) -> str | None:
        """Drop the whole preview, returning the picked key for focus restoration."""
        held = self.held
        self._preview = self.committed
        self._held = None
        self._pending = False
        return held

    def undo(self, save: Callable[[GridState], None]) -> bool:
        """Save and restore the last committed change, with no pending edit."""
        if self.pending or not self._history:
            return False
        state = self._history[-1]
        save(state)
        self._committed = self._preview = self._history.pop()
        return True
