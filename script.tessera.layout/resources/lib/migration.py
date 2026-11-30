"""Explicit, create-only import of a Mosaic 0.5.2 canvas. No Kodi calls.

The caller supplies the active profile's translated local add-on directories.
Preview reads one named file. Confirm with the same use_backup choice and the
returned details as expected; on cancel, simply discard the preview. After a
successful import, reload the editor/store together to start a fresh revision.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
from secrets import token_hex
import stat

from .canvas import Book
from .canvasstore import MAX_BYTES, CanvasStore, decode, write_lock

_LEGACY = 'script.mosaic.layout'
_TARGET = 'script.tessera.layout'
_PRIMARY = 'canvas-v5.json'
_OCCUPIED = 'Tessera already has saved or unfinished profile data. Nothing was imported.'


class MigrationError(Exception):
    """A message suitable for the confirmation UI; contains no private data."""


@dataclass(frozen=True)
class MigrationDetails:
    filename: str
    page_count: int
    tile_count: int
    sha256: str


def _profile(path: Path, name: str) -> Path:
    if (not isinstance(path, Path) or not path.is_absolute() or path.name != name
            or path.as_posix().startswith('//') or '..' in path.parts):
        raise MigrationError('Use the local add-on directories for the active Kodi profile.')
    return path


_CAN_READ = (hasattr(os, 'O_NOFOLLOW') and hasattr(os, 'O_DIRECTORY') and hasattr(os, 'O_NONBLOCK')
             and {os.open, os.stat} <= os.supports_dir_fd and os.stat in os.supports_follow_symlinks)
_CAN_PUBLISH = (_CAN_READ and {os.mkdir, os.link, os.unlink} <= os.supports_dir_fd
                and os.link in os.supports_follow_symlinks and os.scandir in os.supports_fd)


@contextmanager
def _parent(path):
    # Pin each component without following links. Checking resolve() and then
    # reopening a pathname would allow a substituted ancestor to redirect I/O.
    if not _CAN_READ:
        raise MigrationError('Safe local profile access is unavailable on this platform.')
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path.anchor, flags)
    try:
        for part in path.parts[1:]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


@contextmanager
def _directory(parent, name):
    fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


def _regular(entry):
    return stat.S_ISREG(entry.st_mode) and entry.st_nlink == 1


def _read_selected(parent, use_backup):
    if type(use_backup) is not bool:
        raise MigrationError('Choose the saved Mosaic canvas or its last-good backup.')
    filename = _PRIMARY + ('.bak' if use_backup else '')
    try:
        with _directory(parent, _LEGACY) as root:
            if not _regular(os.stat(filename, dir_fd=root, follow_symlinks=False)):
                raise MigrationError('The selected Mosaic canvas must be a regular local file.')
            flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
            with os.fdopen(os.open(filename, flags, dir_fd=root), 'rb') as stream:
                entry = os.fstat(stream.fileno())
                if not _regular(entry) or entry.st_size > MAX_BYTES:
                    raise MigrationError('The selected Mosaic canvas is not a supported local file.')
                data = stream.read(MAX_BYTES + 1)
        book = decode(data)  # bounded, duplicate-key rejecting, whole-book validation
        if json.loads(data)['version'] != 5:  # CanvasStore also accepts older formats
            raise MigrationError('Only a version 5 Mosaic canvas can be imported.')
    except FileNotFoundError:
        raise MigrationError('The selected Mosaic canvas was not found.') from None
    except (ValueError, TypeError, RecursionError):
        raise MigrationError('The selected Mosaic canvas is not a valid version 5 layout.') from None
    details = MigrationDetails(filename, len(book.pages), sum(len(p.grid.tiles) for p in book.pages),
                               sha256(data).hexdigest())
    return book, details, data


def inspect_legacy(legacy_profile: Path, *, use_backup: bool = False) -> tuple[Book, MigrationDetails]:
    """Read one bounded version 5 document. Never recover, lock, or write."""
    legacy = _profile(legacy_profile, _LEGACY)
    try:
        with _parent(legacy.parent) as parent:
            book, details, _ = _read_selected(parent, use_backup)
            return book, details
    except (OSError, ValueError, NotImplementedError):
        raise MigrationError('Could not safely read the Mosaic add-on data in this Kodi profile.') from None


def _require_empty(root, *allowed):
    # The expected revision is ABSENT for *every* entry except writer metadata.
    # No decoding/fallback: even dangling links or an unknown old config count.
    with os.scandir(root) as entries:
        if any(entry.name not in allowed for entry in entries):
            raise MigrationError(_OCCUPIED)


class _LockAt:
    """Open CanvasStore's stable lock relative to the pinned target directory."""

    def __init__(self, root, name):
        self.root, self.name = root, name

    def open(self, mode):
        try:
            entry = os.stat(self.name, dir_fd=self.root, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            if not _regular(entry) or entry.st_size:
                raise MigrationError(_OCCUPIED)
        flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
        fd = os.open(self.name, flags, 0o600, dir_fd=self.root)
        entry = os.fstat(fd)
        if not _regular(entry) or entry.st_size:
            os.close(fd)
            raise MigrationError(_OCCUPIED)
        return os.fdopen(fd, mode)


def _publish(root, lock_name, data):
    _require_empty(root, lock_name)  # avoid even a new lock file on refusal
    with write_lock(_LockAt(root, lock_name)):
        _require_empty(root, lock_name)
        tmp = '.layout-' + token_hex(16)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=root)
        published = False
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            _require_empty(root, lock_name, tmp)
            # Atomic create-if-absent (even if a writer ignores the lock). A
            # crash can leave a staging file, never a partially written canvas.
            os.link(tmp, _PRIMARY, src_dir_fd=root, dst_dir_fd=root, follow_symlinks=False)
            published = True
        finally:
            try:
                os.unlink(tmp, dir_fd=root)
                if published:
                    os.fsync(root)
            except OSError:
                if published:
                    raise MigrationError('The canvas was created. Reopen Tessera to check the saved layout.') from None
                raise


def import_legacy(target_store: CanvasStore, legacy_profile: Path, *, use_backup: bool = False,
                  expected: MigrationDetails | None = None) -> Book:
    """Confirm a copy into the empty sibling profile; optionally bind preview bytes."""
    legacy = _profile(legacy_profile, _LEGACY)
    target = legacy.with_name(_TARGET)
    lock = target_store.lock_path
    if target_store.path != target / _PRIMARY or lock is None or lock.parent != target:
        raise MigrationError('The source and destination must be in the same local Kodi profile.')
    if not _CAN_PUBLISH:
        raise MigrationError('Safe create-only import is unavailable on this platform.')
    try:
        with _parent(legacy.parent) as parent:
            book, details, data = _read_selected(parent, use_backup)
            if expected is not None and expected != details:
                raise MigrationError('The selected Mosaic canvas changed. Preview it again before importing.')
            try:
                os.mkdir(_TARGET, 0o700, dir_fd=parent)
            except FileExistsError:
                pass
            with _directory(parent, _TARGET) as root:
                _publish(root, lock.name, data)
        return book
    except BlockingIOError:
        raise MigrationError('The Tessera canvas is busy. Close the editor and try again.') from None
    except (OSError, ValueError, NotImplementedError):
        raise MigrationError('Could not safely create the Tessera canvas in the local profile.') from None
