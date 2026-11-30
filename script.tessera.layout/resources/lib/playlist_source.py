"""Read-only movie smart playlists for the active, translated Kodi profile.

* Call ``discover(profile)`` from the foreground source picker only. It reads
  ``<profile>/playlists/video/*.xsp`` (profile is special://profile translated
  to a local Path), returns SourceCards, and never queries the library. Save
  only ``card.reference``: {"kind": "smart-playlist", "leaf": "name.xsp"}.
* ``snapshot(request, profile, ref_or_leaf)`` re-reads just that leaf. It returns
  (title, detail, cards); the count is the number shown, not a library total.
  ``load_cards(request, profile, ref_or_leaf)`` returns just the Media tuple for
  a living loader. Activate the card from the displayed tuple using its runtime
  ``reference``. No Kodi imports, cache, background discovery or playback here.
* Supported: UTF-8 movies XSP, optional name, match all (default) or any, 1–8
  flat `is` rules on year (four digits), genre or title (one literal value).
  No wildcard text, DTDs, custom entities, comments, nested rules/playlists,
  user sort/limit, M3U or VFS. Unsupported definitions are rejected as a whole.
* At most 64 directory entries for discovery, 16 KiB per file and one title-
  sorted GetMovies window per snapshot. Missing/invalid sources have no cards.
  Only simple ASCII leaves and regular single-link files are accepted. Directory
  descriptors pin each path component; systems lacking safe no-follow opens
  (including Windows/reparse points) return unavailable rather than following.
"""

from __future__ import annotations

from contextlib import contextmanager
from itertools import islice
import os
from pathlib import Path
import re
import stat
from typing import NamedTuple
import xml.etree.ElementTree as ET

from . import content
from .styles import local_image


MAX_ENTRIES = 64
MAX_BYTES = 16 * 1024
MAX_RULES = 8
_LEAF = re.compile(r'[A-Za-z0-9][A-Za-z0-9 _().-]{0,91}\.(?i:xsp)', re.ASCII)
_DECL = re.compile(r'''^<\?xml\s+version\s*=\s*(['"])1\.0\1'''
                   r'''(?:\s+encoding\s*=\s*(['"])(?i:utf-8)\2)?'''
                   r'''(?:\s+standalone\s*=\s*(['"])(?:yes|no)\3)?\s*\?>''', re.ASCII)
_CAN_READ = (os.name == 'posix' and all(hasattr(os, k) for k in ('O_NOFOLLOW', 'O_DIRECTORY', 'O_NONBLOCK'))
             and {os.open, os.stat} <= os.supports_dir_fd and os.stat in os.supports_follow_symlinks
             and os.scandir in os.supports_fd)


class SourceCard(NamedTuple):
    title: str
    detail: str
    artwork: str
    reference: dict


class Snapshot(NamedTuple):
    title: str
    detail: str
    cards: tuple[content.Media, ...]


def _leaf(ref):
    if isinstance(ref, dict):
        if ref.keys() != {'kind', 'leaf'} or ref['kind'] != 'smart-playlist':
            return None
        ref = ref['leaf']
    return ref if isinstance(ref, str) and _LEAF.fullmatch(ref) else None


def valid_reference(ref):
    return isinstance(ref, dict) and _leaf(ref) is not None


@contextmanager
def _video_dir(profile):
    if not _CAN_READ or not isinstance(profile, (Path, str)):
        raise ValueError('Safe local directory unavailable')
    path = Path(profile) / 'playlists' / 'video'
    if not path.is_absolute() or path.anchor != '/' or '..' in path.parts:
        raise ValueError('Expected a translated profile')
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY
    fd = os.open(path.anchor, flags)
    try:
        for part in path.parts[1:]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _text(node):
    value = (node.text or '').strip()
    if node.attrib or len(node) or not 1 <= len(value) <= 120 or not value.isprintable():
        raise ValueError('Expected one bounded text value')
    return value


def _definition(fd, leaf):
    entry = os.stat(leaf, dir_fd=fd, follow_symlinks=False)
    if not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1 or not 0 < entry.st_size <= MAX_BYTES:
        raise ValueError('Expected a bounded regular file')
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(leaf, flags, dir_fd=fd), 'rb') as stream:
        if not os.path.samestat(entry, os.fstat(stream.fileno())):
            raise ValueError('File replaced during open')
        data = stream.read(MAX_BYTES + 1)
        if len(data) != entry.st_size or os.fstat(stream.fileno()).st_mtime_ns != entry.st_mtime_ns:
            raise ValueError('File changed during read')

    xml = data.decode('utf-8-sig')
    # Check decoded text before parsing; NULs could trigger UTF-16 autodetection.
    if '\x00' in xml or '<!' in xml or '<?' in _DECL.sub('', xml, count=1):
        raise ValueError('Unsupported XML declaration or markup')
    root = ET.fromstring(xml)
    if (root.tag != 'smartplaylist' or root.attrib != {'type': 'movies'} or (root.text or '').strip()
            or len(root) > MAX_RULES + 2):
        raise ValueError('Expected a movie smart playlist')
    name = match = None
    rules: list[dict[str, str]] = []
    for node in root:
        if (node.tail or '').strip():
            raise ValueError('Unexpected text')
        if node.tag == 'name' and name is None:
            name = content._label(_text(node))
        elif node.tag == 'match' and match is None:
            match = _text(node)
            if match not in ('all', 'any'):
                raise ValueError('Unsupported match')
        elif node.tag == 'rule' and len(rules) < MAX_RULES:
            field = node.get('field')
            if (field is None or field not in ('year', 'genre', 'title')
                    or node.attrib != {'field': field, 'operator': 'is'}
                    or (node.text or '').strip() or len(node) != 1 or node[0].tag != 'value'
                    or (node[0].tail or '').strip()):
                raise ValueError('Unsupported movie rule')
            value = _text(node[0])
            if (field == 'year' and not re.fullmatch(r'[1-9][0-9]{3}', value)) or '%' in value or '_' in value:
                raise ValueError('Expected a literal value')
            rules.append({'field': field, 'operator': 'is', 'value': value})
        else:
            raise ValueError('Unexpected playlist element')
    if not rules:
        raise ValueError('No movie rules')
    query = rules[0] if len(rules) == 1 else {'or' if match == 'any' else 'and': rules}
    return name or Path(leaf).stem, len(rules), query


def discover(profile) -> tuple[SourceCard, ...]:
    """Explicit picker operation. An oversized directory has no discovery results."""
    cards = []
    try:
        with _video_dir(profile) as fd:
            with os.scandir(fd) as entries:
                names = [entry.name for entry in islice(entries, MAX_ENTRIES + 1)]
            if len(names) > MAX_ENTRIES:
                return ()
            for leaf in names:
                if not _leaf(leaf):
                    continue
                try:
                    title, count, _ = _definition(fd, leaf)
                except (OSError, ValueError, ET.ParseError):
                    continue
                detail = f'{count} movie rule' + ('s' if count != 1 else '')
                cards.append(SourceCard(title, detail, '', {'kind': 'smart-playlist', 'leaf': leaf}))
    except (OSError, ValueError):
        return ()
    return tuple(sorted(cards, key=lambda card: (card.title.casefold(), card.reference['leaf'])))


def label(profile, ref):
    """Resolve the current native name without running any library query."""
    leaf = _leaf(ref)
    fallback = Path(leaf).stem if leaf else 'Smart playlist'
    if leaf:
        try:
            with _video_dir(profile) as fd:
                title, _, _ = _definition(fd, leaf)
            return title
        except (OSError, ValueError, ET.ParseError):
            pass
    return fallback


def snapshot(request, profile, ref_or_leaf) -> Snapshot:
    """Read only the configured leaf and query its validated filter, with no fallback."""
    leaf = _leaf(ref_or_leaf)
    try:
        if not leaf:
            raise ValueError('Invalid reference')
        with _video_dir(profile) as fd:
            title, _, query = _definition(fd, leaf)
    except (OSError, ValueError, ET.ParseError):
        return Snapshot(Path(leaf).stem if leaf else 'Smart playlist', 'Playlist unavailable', ())

    result = request('VideoLibrary.GetMovies', {
        'filter': query, 'properties': ['title', 'year', 'art'],
        'limits': {'start': 0, 'end': content.WINDOW}, 'sort': {'method': 'title', 'order': 'ascending'},
    })
    rows = result.get('movies') if isinstance(result, dict) else None
    if not isinstance(rows, list):
        # Kodi may omit an empty result array, returning just the limits.
        if isinstance(result, dict) and result.get('limits') == {'start': 0, 'end': 0, 'total': 0} and 'movies' not in result:
            rows = []
        else:
            return Snapshot(title, 'Library unavailable', ())
    cards: dict[int, content.Media] = {}
    for row in rows[:content.WINDOW]:
        if not isinstance(row, dict):
            continue
        dbid, name = row.get('movieid'), row.get('title')
        if type(dbid) is not int or not 0 < dbid <= 2147483647 or dbid in cards or not isinstance(name, str):
            continue
        name = content._label(name[:1024])
        if not name or not name.isprintable():
            continue
        year, art = row.get('year'), row.get('art')
        detail = str(year) if type(year) is int and 0 < year <= 9999 else ''
        image = ''
        if isinstance(art, dict):
            image = local_image(art.get('poster')) or local_image(art.get('thumb'))
        cards[dbid] = content.Media('movie', dbid, name, image, detail, '', 0.0)
    ordered = tuple(sorted(cards.values(), key=lambda card: (card.title.casefold(), card.identity)))
    count = len(ordered)
    return Snapshot(title, f'{count} movie' + ('s' if count != 1 else '') + ' shown', ordered)


def load_cards(request, profile, ref_or_leaf) -> tuple[content.Media, ...]:
    return snapshot(request, profile, ref_or_leaf).cards
