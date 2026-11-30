"""Explicit local image imports. Canvas documents contain only digest filenames."""

from hashlib import sha256
from itertools import islice
import os
from pathlib import Path
import re
import stat
import struct
import tempfile
from zlib import crc32


MAX_BYTES = 12 * 1024 * 1024
MAX_PIXELS = 16 * 1024 * 1024
MAX_PROFILE_BYTES = 256 * 1024 * 1024
_ID = re.compile(r'[0-9a-f]{64}\.(?:png|jpg)')
_SPECIAL = ('special://profile/', 'special://masterprofile/', 'special://home/', 'special://temp/')
_PNG = b'\x89PNG\r\n\x1a\n'


def valid_id(value):
    return isinstance(value, str) and _ID.fullmatch(value) is not None


def _plain(value):
    return (isinstance(value, str) and 0 < len(value) <= 4096 and value.isprintable()
            and not any(c in value for c in '%?#|<>*"'))


def _parts(value):
    return bool(value) and all(p and p not in ('.', '..') for p in value.split('/'))


def _native_path(value):
    if not _plain(value):
        return None
    if os.name == 'nt':
        value = value.replace('\\', '/')
        if not re.match(r'^[a-zA-Z]:/', value) or ':' in value[2:]:
            return None
        tail = value[3:]
        if any(part.endswith(('.', ' ')) or Path(part).is_reserved() for part in tail.split('/')):
            return None
    else:
        if not value.startswith('/') or '\\' in value or ':' in value:
            return None
        tail = value[1:]
    return Path(value) if _parts(tail) else None


def source_path(value, translate):
    """Translate only ordinary Kodi local special roots and recheck the result."""
    if not _plain(value):
        return None
    prefix = next((p for p in _SPECIAL if value.startswith(p)), '')
    if prefix:
        tail = value[len(prefix):]
        if not _parts(tail) or '\\' in tail or ':' in tail:
            return None
        value = translate(value)
    path = _native_path(value)
    return path if path and path.suffix.lower() in ('.png', '.jpg', '.jpeg') else None


def _dimensions(width, height):
    return 0 < width <= 8192 and 0 < height <= 8192 and width * height <= MAX_PIXELS


def _png(data):
    if len(data) < 45 or data[8:16] != b'\0\0\0\rIHDR':
        return False
    width, height, depth, color, comp, filt, interlace = struct.unpack_from('>IIBBBBB', data, 16)
    depths = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}
    if not (_dimensions(width, height) and depth in depths.get(color, ()) and comp == filt == 0
            and interlace in (0, 1)):
        return False
    pos, image = 8, False
    for _ in range(4096):
        if pos + 12 > len(data):
            return False
        size, tag = struct.unpack_from('>I4s', data, pos)
        end = pos + 8 + size
        if end + 4 > len(data) or crc32(memoryview(data)[pos+4:end]) != struct.unpack_from('>I', data, end)[0]:
            return False
        if tag == b'IEND':
            return not size and image and end + 4 == len(data)
        image |= tag == b'IDAT' and size > 0
        pos = end + 4
    return False


def _jpeg(data):
    if not data.endswith(b'\xff\xd9'):
        return False
    pos, frame = 2, False
    for _ in range(1024):
        if pos + 4 > len(data) or data[pos] != 0xff:
            return False
        while pos < len(data) and data[pos] == 0xff:
            pos += 1
        if pos + 3 > len(data):
            return False
        marker = data[pos]
        size = struct.unpack_from('>H', data, pos+1)[0]
        end = pos + 1 + size
        if size < 2 or end > len(data) - 2:
            return False
        if marker in (0xc0, 0xc1, 0xc2):
            if frame or size < 11:
                return False
            precision, height, width, components = struct.unpack_from('>BHHB', data, pos+3)
            frame = (precision in (8, 12) and components in (1, 3, 4) and size == 8 + 3*components
                     and _dimensions(width, height))
            if not frame:
                return False
        elif marker == 0xda:  # scan payload is decoded only by Kodi
            return frame and size >= 8 and end < len(data) - 2
        elif not (0xe0 <= marker <= 0xef or marker in (0xc4, 0xdb, 0xdd, 0xfe)):
            return False
        pos = end
    return False


def _is_link(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0) & 0x400)  # reparse point


def _read(path):
    info = path.lstat()
    if _is_link(info) or not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_BYTES:
        raise ValueError('Choose a regular local PNG or JPEG, up to 12 MiB.')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(info, opened):
            raise ValueError('Image changed while being read.')
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError('The selected image is larger than 12 MiB.')
    return data


class PendingImage:
    def __init__(self, source, translate):
        path = source_path(source, translate)
        if path is None:
            raise ValueError('Choose a local PNG or JPEG file.')
        data = _read(path)
        if path.suffix.lower() == '.png' and data.startswith(_PNG) and _png(data):
            ext = '.png'
        elif path.suffix.lower() in ('.jpg', '.jpeg') and data.startswith(b'\xff\xd8') and _jpeg(data):
            ext = '.jpg'
        else:
            raise ValueError('Use a supported PNG or JPEG of up to 16 megapixels (8192 per side).')
        self.id = sha256(data).hexdigest() + ext
        self._temp = tempfile.TemporaryDirectory(prefix='tessera-art-')
        self.path = Path(self._temp.name) / self.id
        try:
            if _native_path(str(self.path)) is None:
                raise OSError('No local temporary path.')
            self.path.write_bytes(data)
        except BaseException:
            self.close()
            raise

    def close(self):
        self._temp.cleanup()


class ArtworkStore:
    def __init__(self, profile):
        root = _native_path(os.fspath(profile))
        self.directory = root / 'artwork' if root else None

    def _directory(self):
        if self.directory is None:
            raise OSError('No local artwork directory.')
        info = self.directory.lstat()
        if _is_link(info) or not stat.S_ISDIR(info.st_mode):
            raise OSError('Artwork directory is unavailable.')
        return self.directory

    def resolve(self, image_id):
        if valid_id(image_id):
            try:
                path = self._directory() / image_id
                info = path.lstat()
                if not _is_link(info) and stat.S_ISREG(info.st_mode) and 0 < info.st_size <= MAX_BYTES:
                    return str(path)
            except OSError:
                pass
        return ''

    def choices(self):
        """Bounded lookup on explicit picker entry, never during rendering."""
        try:
            with os.scandir(self._directory()) as entries:
                recent = [(entry.stat(follow_symlinks=False).st_mtime_ns, entry.name)
                          for entry in islice(entries, 256) if valid_id(entry.name)]
        except OSError:
            return []
        return list(islice(((key, path) for _, key in sorted(recent, reverse=True)
                            if (path := self.resolve(key))), 48))

    def publish(self, pending):
        """Publish a complete file without overwriting an existing endpoint."""
        if self.directory is None or not valid_id(pending.id):
            raise OSError('No local artwork destination.')
        self.directory.mkdir(mode=0o700, exist_ok=True)
        directory = self._directory()
        target = directory / pending.id
        data = _read(pending.path)
        digest = pending.id.split('.')[0]
        if sha256(data).hexdigest() != digest:
            raise ValueError('The preview image changed.')

        def verify_existing():
            if sha256(_read(target)).hexdigest() != digest:
                raise ValueError('An existing artwork file does not match its identifier.')

        try:
            verify_existing()
        except FileNotFoundError:
            pass
        else:
            return
        remaining = MAX_PROFILE_BYTES - len(data)
        if remaining < 0:
            raise ValueError('This Kodi profile has reached its Tessera artwork storage limit.')
        with os.scandir(directory) as entries:
            for entry in entries:
                if valid_id(entry.name) and entry.is_file(follow_symlinks=False):
                    remaining -= entry.stat(follow_symlinks=False).st_size
                    if remaining < 0:
                        raise ValueError('This Kodi profile has reached its Tessera artwork storage limit.')
        # A same-directory hard link publishes only a completed file and never
        # replaces an existing name (including a symlink or a competing save).
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=directory, prefix='.import-', delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(temporary, target)
            except FileExistsError:
                verify_existing()
        finally:
            if temporary is not None:
                temporary.unlink()
