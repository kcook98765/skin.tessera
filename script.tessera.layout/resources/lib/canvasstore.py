"""Versioned canvas documents with atomic, revision-checked writes."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict
import json
from pathlib import Path
import re
import sys

from .canvas import ACTIONS, MAX_PAGES, THEMES, Book, Page
from .grid import GridState, Tile
from .gridstore import GridStore, _replace, _unique_object
from .layout import BY_KEY
from . import appearance_layers, local_sources, playlist_source
from .artwork_store import ArtworkStore, valid_id
from .presets import FACTORY
from .resource_paths import icon_path, pack_path
from .styles import BACKGROUND_ENUMS, TILE_ENUMS

MAX_BYTES = 512 * 1024
VERSION = 5
MEDIA_FIELDS = {
    'movie': ('year',), 'tvshow': ('year', 'episode'), 'episode': ('show', 'season', 'episode', 'year'),
    'season': ('season', 'year', 'episode'),
    'musicvideo': ('year', 'artist'), 'album': ('artist', 'year'), 'song': ('artist', 'album', 'year'),
    'music-artist': (), 'recording': ('date',),
}
VIDEO_IDS = ('imdb', 'tmdb', 'tvdb', 'themoviedb', 'thetvdb', 'mosaic')
IDENTIFIERS = {'album': ('musicbrainzalbumid',), 'song': ('musicbrainztrackid',),
               'music-artist': ('musicbrainzartistid',), 'recording': ()}
NAMED = ('actor', 'director', 'writer', 'set', 'genre', 'studio')
DYNAMIC = ('clock', 'date', 'library-stats', 'now-playing', 'random-movie', 'random-show', 'weather', 'next-episode')
LIVING = ('random-movie', 'random-show', 'recently-added-movies', 'recently-added-episodes', 'smart-playlist-mix')
SOURCE_KINDS = ('favourite', 'favourites', 'smart-playlist', 'video-addon')
ART_MODES = ('auto', 'none', 'fanart', 'cover', 'native', 'clearlogo')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(value, limit):
    return type(value) is str and bool(value.strip()) and len(value) <= limit and value.isprintable()


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def fields(value, required, optional=()):
    return type(value) is dict and set(required) <= value.keys() <= set(required) | set(optional)


def appearance(a, background=False):
    enums = BACKGROUND_ENUMS if background else TILE_ENUMS
    optional = ('info_region',) if background else ('art', 'icon', 'show_title', 'metadata', 'indicators',
                                                  *appearance_layers.CHOICES)
    require(fields(a, (), ('theme', 'pack', 'local_art', *optional, *enums)),
            'Unexpected appearance fields.')
    require(a.get('theme', 'navy') in THEMES and a.get('art', 'auto') in ART_MODES
            and type(a.get('show_title', True)) is bool and type(a.get('metadata', True)) is bool
            and type(a.get('indicators', False)) is bool,
            'Invalid tile appearance.')
    require(all(key not in a or a[key] in values for key, values in enums.items()),
             'Unknown appearance option.')
    require(background or all(key not in a or appearance_layers.valid(key, a[key])
                              for key in appearance_layers.CHOICES), 'Invalid tile image adjustment.')
    require('pack' not in a or pack_path(a['pack']), 'Invalid image resource.')
    require('local_art' not in a or valid_id(a['local_art']), 'Invalid local artwork identifier.')
    icon = a.get('icon', 'auto')
    require(icon in ('auto', 'hidden') or valid_id(icon) or icon_path(icon), 'Invalid tile icon.')
    require(type(a.get('info_region', False)) is bool, 'Invalid focused information option.')


def reference(ref):
    require(type(ref) is dict, 'Expected a content reference.')
    kind = ref.get('kind')
    require(type(kind) is str, 'Expected a content kind.')
    if kind in MEDIA_FIELDS:
        require(fields(ref, ('kind', 'title'), ('unique', *MEDIA_FIELDS[kind]))
                and text(ref['title'], 256), 'Invalid media reference.')
        unique = ref.get('unique', {})
        require(type(unique) is dict and len(unique) <= 12 and all(
            k in IDENTIFIERS.get(kind, VIDEO_IDS) and type(v) is str and re.fullmatch(r'[A-Za-z0-9_.-]{1,96}', v)
            for k, v in unique.items()),
            'Invalid media identifier.')
        require(integer(ref.get('year', 0), 0, 9999), 'Invalid media year.')
        for field in ('season', 'episode'):
            require(field not in ref or integer(ref[field], 0, 100000), 'Invalid episode number.')
        for field in ('show', 'artist', 'album', 'date'):
            require(field not in ref or text(ref[field], 32 if field == 'date' else 256), 'Invalid media metadata.')
        if kind == 'season':
            require('season' in ref and bool(unique or ref.get('year')), 'Invalid series identity for this season.')
    elif kind in NAMED or kind == 'heading':
        key = 'text' if kind == 'heading' else 'name'
        require(fields(ref, ('kind', key)) and text(ref[key], 256), 'Invalid title or person.')
    elif kind in LIVING:
        required = ('kind', 'leaf') if kind == 'smart-playlist-mix' else ('kind',)
        optional = ('interval', 'genre', 'actor') if kind == 'random-movie' else ('interval',)
        require(fields(ref, required, optional) and integer(ref.get('interval', 60), 15, 3600),
                'Invalid living tile options.')
        require(not {'genre', 'actor'} <= ref.keys() and
                all(text(ref[k], 120) for k in ('genre', 'actor') if k in ref), 'Invalid library filter.')
        if kind == 'smart-playlist-mix':
            require(playlist_source.valid_reference({'kind': 'smart-playlist', 'leaf': ref['leaf']}),
                    'Invalid smart playlist reference.')
    elif kind in DYNAMIC or kind == 'spacer':
        require(fields(ref, ('kind',)), 'Unexpected tile content fields.')
    elif kind == 'favourites':
        require(fields(ref, ('kind',)), 'Unexpected favourites collection fields.')
    elif kind == 'smart-playlist':
        require(playlist_source.valid_reference(ref), 'Invalid smart playlist reference.')
    elif kind in ('favourite', 'video-addon'):
        require(local_sources.describe(ref) is not None, 'Invalid Kodi source reference.')
    elif kind == 'color':
        require(fields(ref, ('kind',), ('theme',)) and ref.get('theme', 'navy') in THEMES, 'Invalid color.')
    else:
        raise ValueError('Unknown content kind.')


def spec(key, value):
    require(fields(value, ('content', 'action', 'appearance')), 'Unexpected tile spec fields.')
    ref, action = value['content'], value['action']
    if key in BY_KEY:
        require(ref == {'kind': 'shortcut', 'key': key} and action in ('browse', 'none'), 'Invalid shortcut.')
    else:
        reference(ref)
        if ref['kind'] in SOURCE_KINDS:
            require(action in ('browse', 'none'), 'Unsupported local source action.')
    require(action in ACTIONS, 'Unknown tile action.')
    appearance(value['appearance'])


def decode(data):
    require(len(data) <= MAX_BYTES, 'Oversize canvas.')
    doc = json.loads(data.decode('utf-8'), object_pairs_hook=_unique_object)
    require(fields(doc, ('version', 'pages', 'active', 'reduced_motion', 'wrap')) and
            integer(doc['version'], 3, VERSION) and type(doc['wrap']) is bool, 'Unknown canvas format.')
    require(type(doc['pages']) is list and 1 <= len(doc['pages']) <= MAX_PAGES, 'Invalid page count.')
    pages = []
    ids: set[str] = set()
    instances: set[str] = set()
    for p in doc['pages']:
        require(fields(p, ('id', 'name', 'tiles', 'specs', 'background', 'defaults', 'focus')), 'Invalid page fields.')
        pid = p['id']
        require(type(pid) is str and re.fullmatch('home|page-[0-9a-f]{32}', pid) and pid not in ids
                and text(p['name'], 64), 'Invalid page identity.')
        ids.add(pid)
        require(type(p['tiles']) is list and len(p['tiles']) <= 16, 'Invalid tile count.')
        require(all(fields(t, ('key', 'x', 'y', 'width', 'height')) for t in p['tiles']), 'Invalid placement fields.')
        grid = GridState(tuple(Tile(**t) for t in p['tiles']), doc['reduced_motion'])
        keys = {t.key for t in grid.tiles}
        custom = keys - BY_KEY.keys()
        require(not instances.intersection(custom), 'Duplicate instance identity.')
        instances.update(custom)
        require(type(p['specs']) is dict and custom <= p['specs'].keys() <= keys, 'Missing or orphan tile spec.')
        for key, value in p['specs'].items():
            spec(key, value)
        appearance(p['background'], background=True)
        appearance(p['defaults'])
        require(p['focus'] is None or grid.tile(p['focus']) is not None, 'Invalid remembered tile.')
        pages.append(Page(pid, p['name'], grid, p['specs'], p['background'], p['defaults'], p['focus']))
    require(type(doc['active']) is str and doc['active'] in ids, 'Invalid current page.')
    return Book(tuple(pages), doc['active'], doc['wrap'])


def encode(book):
    require(type(book) is Book and type(book.pages) is tuple and 1 <= len(book.pages) <= MAX_PAGES and
            all(type(p) is Page and type(p.grid) is GridState for p in book.pages), 'Expected a canvas book.')
    motion = book.pages[0].grid.reduced_motion
    require(all(p.grid.reduced_motion == motion for p in book.pages), 'Inconsistent motion preference.')
    doc = {'version': VERSION, 'active': book.active, 'wrap': book.wrap, 'reduced_motion': motion, 'pages': [
        {'id': p.id, 'name': p.name, 'focus': p.focus, 'background': p.background, 'defaults': p.defaults,
         'tiles': [asdict(t) for t in p.grid.tiles], 'specs': p.specs} for p in book.pages]}
    data = (json.dumps(doc, sort_keys=True, separators=(',', ':'), ensure_ascii=False)+'\n').encode('utf-8')
    decode(data)  # validate the actual bytes before touching either file
    return data


def existing(path):
    try:
        with path.open('rb') as stream:
            return stream.read(MAX_BYTES + 1)
    except FileNotFoundError:
        return None


@contextmanager
def write_lock(path):
    # Keep the lock inode stable across processes. The OS releases it on exit.
    with path.open('a+b') as lock:
        lock.seek(0)
        if sys.platform == 'win32':
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


Revision = tuple[bytes | None, ...]


class CanvasStore:
    def __init__(self, profile, default=FACTORY):
        self.legacy = GridStore(profile, default)
        self.artwork = ArtworkStore(profile)
        self.default = default
        root = Path(profile)
        self.path = root / f'canvas-v{VERSION}.json' if root.is_absolute() else None
        self.backup_path = self.path.with_suffix('.json.bak') if self.path else None
        self.lock_path = root / 'canvas-v4.lock' if self.path else None
        self.prior_paths = tuple(root / name for name in (
            'canvas-v4.json', 'canvas-v4.json.bak', 'canvas.json', 'canvas.json.bak')) if self.path else ()
        self._paths = (self.path, self.backup_path, *self.prior_paths, self.legacy.path, self.legacy.backup_path)
        self._revision: Revision | None = None

    def load(self):
        problem = ''
        data = []
        for path in self._paths:
            try:
                data.append(existing(path) if path is not None else None)
            except OSError:
                data.append(None)
        self._revision = tuple(data) if self.path else None
        for index, document in enumerate(data[:-2]):
            if document is None:
                continue
            try:
                notice = 'Using the previous saved canvas.' if index % 2 or problem else ''
                return decode(document), notice
            except (ValueError, RecursionError):
                problem = 'Saved canvas unreadable; using the previous layout.'
        grid, notice = self.legacy.load()
        return Book.from_grid(grid), problem or notice

    def snapshot(self):
        book, _ = self.load()
        if self._revision is None:
            raise OSError('No local profile path.')
        return book, self._revision

    def save_if_unchanged(self, book, revision):
        self._save(book, revision)

    def save(self, book):
        self._save(book, self._revision)

    def save_with_artwork(self, book, pending):
        self._save(book, self._revision, pending)

    def _save(self, book, expected, pending=None):
        if self.path is None or self.backup_path is None or self.lock_path is None:
            raise OSError('No local profile path.')
        data = encode(book)
        if pending is not None:
            require(any(pending.id in (style.get('local_art'), style.get('icon'))
                        for page in book.pages
                        for style in (page.background, page.defaults, *(s['appearance'] for s in page.specs.values()))),
                    'The image is not used by this canvas.')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with write_lock(self.lock_path):
            current = tuple(existing(path) if path is not None else None for path in self._paths)
            previous, backup, *legacy = current
            if expected is not None and expected != current:
                raise OSError('The canvas changed in another window. Reopen Tessera to edit it.')
            if pending is not None:
                # Canvas publication never references an asset that has not been
                # published. A later write failure may leave a reusable asset.
                self.artwork.publish(pending)
            if previous == data:
                return
            if previous is not None:
                try:
                    decode(previous)
                except (ValueError, RecursionError):
                    pass
                else:
                    _replace(self.backup_path, previous)
                    backup = previous
            self._revision = (previous, backup, *legacy)
            _replace(self.path, data)
            self._revision = (data, backup, *legacy)
