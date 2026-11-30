"""Local source picker, tile description and Select handler for Kodi Omega.

Pass kodi_content.request (method, params -> JSON-RPC result, or None on error).
list_favourites(request) and list_video_addons(request) return immutable tuples
of (title, reference). Only on an explicit folder-picker gesture, call
list_video_directories(request, root_reference): listing the root runs the plug-in.
References are read-only mappings of strings; persist dict(reference) only.

describe(reference) -> SourceCard or None validates imports and renders entirely
offline with bundled artwork. activate(request, reference) is for Select only;
it verifies current Kodi data, dispatches once and returns '' on acknowledgement
or a displayable fallback. Never use it to refresh or preview a card.

Favourite identity is SHA-256 over NUL-separated UTF-8 fields: type, exact
title and typed destination (window and parameter, or POSIX file path). Media
paths are inspected lexically in the picker and must pass a no-symlink regular
file check on Select. This checks the OS path, not the backing mount or whether
the file will decode. Kodi reopens by name, so the check is not an atomic open.
Video add-on references hold an installed ID and optionally one category slug,
never a supplied URI. A category must still be a directory at the same root.

Producer limits (21.3): Favourites.GetFavourites has no limits argument. Kodi
builds the entire typed result before the callable returns. Files.GetDirectory
also enumerates the root before applying limits. Bound our reads to ROW_LIMIT,
never page or recurse; decline oversized favourite/folder sets rather than
claim an ambiguous match is unique. Add-on discovery uses the first bounded page.
"""

from __future__ import annotations

import hashlib
import os
import re
import stat
from types import MappingProxyType
from typing import Mapping, NamedTuple


ROW_LIMIT = 100
TITLE_LIMIT = 96
_PLUGIN = 'xbmc.python.pluginsource'
_ADDON_ID = re.compile(r'plugin\.video\.[a-z0-9]+(?:[._-][a-z0-9]+)*')
_WINDOWS = ('videos', 'music', 'pictures', 'games', 'weather', 'settings', 'addonbrowser',
            'tvchannels', 'tvrecordings', 'tvguide')
_NODES = {
    'videos': ('videodb://movies/titles/', 'videodb://movies/genres/', 'videodb://movies/sets/',
               'videodb://tvshows/titles/', 'videodb://musicvideos/titles/',
               'videodb://recentlyaddedmovies/', 'videodb://recentlyaddedepisodes/'),
    'music': ('musicdb://artists/', 'musicdb://albums/', 'musicdb://songs/', 'musicdb://genres/'),
}
# Plug-in routing is provider-defined. Offer only conventional browsing categories
# that were actually advertised as folders; never interpret general route strings.
_CATEGORIES = ('movies', 'tvshows', 'series', 'shows', 'videos', 'genres', 'categories', 'channels', 'catalog')
_MEDIA_EXTENSIONS = ('.mkv', '.mp4', '.avi', '.mov', '.webm', '.mp3', '.flac', '.m4a', '.ogg', '.wav')
_FAVOURITE_GONE = 'This favourite changed, was removed, or could not be verified.'
_ADDON_GONE = 'This video add-on is no longer enabled, installed, or verifiable.'
_FOLDER_GONE = 'This add-on folder changed, was removed, or could not be verified.'


class SourceCard(NamedTuple):
    title: str
    detail: str
    artwork: str
    reference: Mapping[str, str]


class Selection(NamedTuple):
    title: str
    reference: Mapping[str, str]


def _string(value, maximum):
    return isinstance(value, str) and 0 < len(value) <= maximum


def _title(value):
    # Reject rather than truncate/normalize into a different favourite's name.
    return (_string(value, TITLE_LIMIT) and value == value.strip() and
            any(c.isalnum() for c in value) and
            all(c.isalnum() or c in " -_.,'’!&:–—" for c in value) and
            not value.lower().startswith(('bearer ', 'basic ', 'authorization:', 'password:', 'token:')))


def _addon_id(value):
    return _string(value, 96) and _ADDON_ID.fullmatch(value) is not None


def describe(reference):
    """Validate a stored selection and build a static card, without looking it up."""
    if not isinstance(reference, (dict, MappingProxyType)) or not 3 <= len(reference) <= 4:
        return None
    title, kind = reference.get('title'), reference.get('kind')
    if not isinstance(title, str) or not _title(title):
        return None
    if kind == 'favourite' and reference.keys() == {'kind', 'title', 'digest'}:
        digest = reference['digest']
        if not _string(digest, 64) or not re.fullmatch(r'[a-f0-9]{64}', digest):
            return None
        detail, art = 'Kodi favourite', 'tessera-favourites.png'
    elif kind == 'video-addon' and _addon_id(reference.get('addonid')):
        if reference.keys() == {'kind', 'title', 'addonid'}:
            detail = 'Video add-on'
        elif (reference.keys() == {'kind', 'title', 'addonid', 'directory'} and
              reference['directory'] in _CATEGORIES):
            detail = 'Video add-on folder'
        else:
            return None
        art = 'tessera-addons.png'
    else:
        return None
    return SourceCard(title, detail, art, MappingProxyType(dict(reference)))


def _rows(result, key, *, complete=False):
    rows = result.get(key) if isinstance(result, dict) else None
    if not isinstance(rows, list):
        return ()
    if complete:
        if len(rows) > ROW_LIMIT:
            return ()
        limits = result.get('limits')
        if limits is not None and (not isinstance(limits, dict) or any(
                type(limits.get(k)) is not int or limits[k] != expected
                for k, expected in (('start', 0), ('end', len(rows)), ('total', len(rows))))):
            return ()
    return tuple(row for row in rows[:ROW_LIMIT] if isinstance(row, dict))


def _media_parts(path):
    if (not _string(path, 512) or not path.startswith('/') or not path.isprintable()
            or any(c in path for c in '\\:%?#@|<>*"') or not path.lower().endswith(_MEDIA_EXTENSIONS)):
        return ()
    parts = path[1:].split('/')
    if len(parts) > 16 or any(not part or part in ('.', '..') or part != part.strip() for part in parts):
        return ()
    return parts


def _regular_local_file(path):
    parts = _media_parts(path)
    if not parts or os.name != 'posix' or not {os.open, os.stat} <= os.supports_dir_fd:
        return False
    if os.stat not in os.supports_follow_symlinks or not all(hasattr(os, flag) for flag in ('O_DIRECTORY', 'O_NOFOLLOW')):
        return False
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        directory = os.open('/', flags)
        try:
            for part in parts[:-1]:
                child = os.open(part, flags, dir_fd=directory)
                os.close(directory)
                directory = child
            return stat.S_ISREG(os.stat(parts[-1], dir_fd=directory, follow_symlinks=False).st_mode)
        finally:
            os.close(directory)
    except (OSError, ValueError):
        return False


def _favourites(request):
    result = request('Favourites.GetFavourites', {'properties': ['window', 'windowparameter', 'path']})
    found = {}
    for row in _rows(result, 'favourites', complete=True):
        title, kind = row.get('title'), row.get('type')
        if not _title(title):
            continue
        target: tuple[str, str] | tuple[str]
        if kind == 'window':
            window, node = row.get('window'), row.get('windowparameter')
            if window not in _WINDOWS or (node != '' and node not in _NODES.get(window, ())):
                continue
            target = (window, node)
        elif kind == 'media' and _media_parts(row.get('path')):
            target = (row['path'],)
        else:
            continue
        digest = hashlib.sha256('\0'.join((kind, title, *target)).encode('utf-8')).hexdigest()
        found[digest] = None if digest in found else (title, target)
    return {key: value for key, value in found.items() if value is not None}


def list_favourites(request):
    return tuple(Selection(title, MappingProxyType({'kind': 'favourite', 'title': title, 'digest': digest}))
                 for digest, (title, _) in _favourites(request).items())


def _addons(request):
    # GetAddonDetails doesn't establish video content. Recheck membership in the
    # native content-filtered set even if a syntactically valid ID came from disk.
    result = request('Addons.GetAddons', {'type': _PLUGIN, 'content': 'video', 'installed': True,
                     'enabled': True, 'properties': ['name', 'installed', 'enabled'],
                     'limits': {'start': 0, 'end': ROW_LIMIT}})
    found = {}
    for row in _rows(result, 'addons'):
        addon, title = row.get('addonid'), row.get('name')
        if not _addon_id(addon):
            continue
        valid = (addon not in found and row.get('type') == _PLUGIN and row.get('enabled') is True
                 and row.get('installed') is True and _title(title))
        found[addon] = title if valid else None
    return {key: value for key, value in found.items() if value is not None}


def _addon_selection(title, addon, **fields):
    return Selection(title, MappingProxyType({'kind': 'video-addon', 'title': title, 'addonid': addon, **fields}))


def list_video_addons(request):
    return tuple(_addon_selection(title, addon) for addon, title in _addons(request).items())


def _directories(request, addon):
    root = f'plugin://{addon}/'
    # media=files avoids Kodi probing children to enrich video metadata. Request
    # no art. Omega supplies filetype, file and label for every directory entry.
    result = request('Files.GetDirectory', {'directory': root, 'media': 'files',
                                            'limits': {'start': 0, 'end': ROW_LIMIT}})
    found = {}
    for row in _rows(result, 'files', complete=True):
        uri = row.get('file')
        if not _string(uri, len(root) + 16) or not uri.startswith(root) or not uri.endswith('/'):
            continue
        slug = uri[len(root):-1]
        if slug in _CATEGORIES:
            title = row.get('label')
            valid = slug not in found and row.get('filetype') == 'directory' and _title(title)
            found[slug] = title if valid else None
    return {key: value for key, value in found.items() if value is not None}


def list_video_directories(request, root_reference):
    """Explicit picker only: list one verified root, never a child or imported URL."""
    card = describe(root_reference)
    if not card or card.reference['kind'] != 'video-addon' or 'directory' in card.reference:
        return ()
    addon = card.reference['addonid']
    if _addons(request).get(addon) != card.title:
        return ()
    return tuple(_addon_selection(title, addon, directory=slug) for slug, title in _directories(request, addon).items())


def activate(request, reference):
    """Open the exact current selection, or return a reason suitable for a dialog."""
    card = describe(reference)
    if not card:
        return 'This tile has an invalid source reference.'
    ref = card.reference
    if ref['kind'] == 'favourite':
        match = _favourites(request).get(ref['digest'])
        if not match or match[0] != card.title:
            return _FAVOURITE_GONE
        _, target = match
        if len(target) == 1:
            path = target[0]
            if not _regular_local_file(path):
                return 'The favourite file is missing or is not a supported local file.'
            return ('' if request('Player.Open', {'item': {'file': path}}) == 'OK'
                    else 'Kodi could not play this source.')
        window, node = target
    else:
        addon = ref['addonid']
        title = _addons(request).get(addon)
        if title is None or ('directory' not in ref and title != card.title):
            return _ADDON_GONE
        window, node = 'videos', f'plugin://{addon}/'
        if 'directory' in ref:
            slug = ref['directory']
            if _directories(request, addon).get(slug) != card.title:
                return _FOLDER_GONE
            node += slug + '/'
    params = {'window': window}
    if node:
        params['parameters'] = [node]
    return '' if request('GUI.ActivateWindow', params) == 'OK' else 'Kodi could not open this source.'
