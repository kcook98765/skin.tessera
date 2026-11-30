"""Local profile persistence for Tessera grids.

`layout.json` v2 contains only version, tiles (key, x, y, width, height), and
reduced_motion. Reading v1 never rewrites it. Before replacing a valid primary,
save keeps its exact bytes in `layout.json.bak`. Load tries that verified backup
if the primary cannot be used, then the factory default. Load never repairs or
deletes files; an explicit save can replace invalid primary bytes.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile

from .grid import DEFAULT_STATE, GridState, Tile, from_order
from .layout import BY_KEY
from .storage import MAX_BYTES

VERSION = 2
_TILE_FIELDS = {"key", "x", "y", "width", "height"}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON member")
        result[key] = value
    return result


def _decode(data: bytes) -> GridState:
    if len(data) > MAX_BYTES:
        raise ValueError("oversize document")
    doc = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object)
    if type(doc) is not dict or type(doc.get("version")) is not int:
        raise ValueError("expected a versioned layout")
    if doc["version"] == 1 and doc.keys() == {"version", "order"}:
        return from_order(doc["order"])
    if doc["version"] != VERSION or doc.keys() != {"version", "tiles", "reduced_motion"}:
        raise ValueError("unknown layout format")
    if type(doc["tiles"]) is not list:
        raise ValueError("expected a list of tiles")
    tiles = []
    for record in doc["tiles"]:
        if type(record) is not dict or record.keys() != _TILE_FIELDS:
            raise ValueError("unexpected tile fields")
        if type(record['key']) is not str or record['key'] not in BY_KEY:
            raise ValueError("unknown legacy tile")
        tiles.append(Tile(**record))
    return GridState(tuple(tiles), doc["reduced_motion"])


def _read(path: Path) -> tuple[GridState, bytes]:
    with path.open("rb") as source:
        data = source.read(MAX_BYTES + 1)
    return _decode(data), data


def _replace(path: Path, data: bytes) -> None:
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", delete=False, dir=path.parent,
                                         prefix=".layout-") as stream:
            tmp = stream.name
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass


class GridStore:
    """Read and atomically replace a grid document in a local absolute profile."""

    def __init__(self, profile: str | os.PathLike[str], default: GridState = DEFAULT_STATE):
        self.path = Path(profile) / "layout.json" if os.path.isabs(profile) else None
        self.backup_path = self.path.with_suffix(".json.bak") if self.path is not None else None
        self.default = default

    def load(self) -> tuple[GridState, str]:
        """Return the saved grid and an optional recovery notice, without writing."""
        if self.path is None or self.backup_path is None:
            return self.default, "Profile unavailable; using the default layout."
        try:
            return _read(self.path)[0], ""
        except FileNotFoundError:
            problem = ""
        except (ValueError, RecursionError):
            problem = "Saved layout unreadable; "
        except OSError:
            problem = "Profile unavailable; "
        try:
            return _read(self.backup_path)[0], "Using the previous saved layout."
        except FileNotFoundError:
            pass
        except (ValueError, RecursionError):
            problem = problem or "Saved layout unreadable; "
        except OSError:
            problem = problem or "Profile unavailable; "
        return self.default, problem + "using the default layout." if problem else ""

    def save(self, state: GridState) -> None:
        """Write a snapshot; failure leaves the primary intact, even if backed up."""
        if type(state) is not GridState or any(t.key not in BY_KEY for t in state.tiles):
            raise ValueError("expected a legacy catalog grid")
        if self.path is None or self.backup_path is None:
            raise OSError("no local profile path")
        doc = {"version": VERSION, "tiles": [
            {"key": tile.key, "x": tile.x, "y": tile.y, "width": tile.width, "height": tile.height}
            for tile in state.tiles], "reduced_motion": state.reduced_motion}
        data = (json.dumps(doc, ensure_ascii=True, separators=(",", ":")) + "\n").encode("utf-8")
        try:
            _, previous = _read(self.path)
        except (FileNotFoundError, ValueError, RecursionError):
            previous = None
        if previous == data:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if previous is not None:
            _replace(self.backup_path, previous)
        _replace(self.path, data)
