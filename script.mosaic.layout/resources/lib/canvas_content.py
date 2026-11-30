"""Bounded local Kodi data for independently configured canvas tiles."""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache
from itertools import islice
from math import isfinite
from random import choice
import re
from time import monotonic
from typing import NamedTuple

import xbmc
import xbmcgui

from .adding import MEMBER_LIMIT
from .content import resume_seconds
from .canvasstore import reference as validate_reference
from .kodi_content import request

LIMIT = 500
PICK_LIMIT = 100
CACHE_SECONDS = 30
TITLE_LIMIT = 16
TITLE_KINDS = ('movie', 'tvshow', 'episode', 'musicvideo')


class View(NamedTuple):
    title: str
    section: str
    detail: str = ""
    art: str = ""
    fanart: str = ""
    clearlogo: str = ""
    progress: float | None = None
    status: str = ""


class Kind(NamedTuple):
    method: str
    collection: str
    id: str
    fields: tuple[str, ...]


VIDEO = ("title", "art", "plot", "playcount", "uniqueid", "rating")
AUDIO = ("title", "art", "displayartist", "year", "playcount")
CATALOG = {
    "movie": Kind("VideoLibrary.GetMovies", "movies", "movieid",
                  VIDEO + ("year", "resume", "genre", "set", "studio", "director", "writer", "cast")),
    "tvshow": Kind("VideoLibrary.GetTVShows", "tvshows", "tvshowid",
                   VIDEO + ("year", "episode", "watchedepisodes", "genre", "studio", "cast")),
    "episode": Kind("VideoLibrary.GetEpisodes", "episodes", "episodeid",
                     VIDEO + ("tvshowid", "showtitle", "season", "episode", "resume", "director", "writer", "cast", "lastplayed")),
    "musicvideo": Kind("VideoLibrary.GetMusicVideos", "musicvideos", "musicvideoid",
                      VIDEO + ("year", "resume", "artist")),
    "album": Kind("AudioLibrary.GetAlbums", "albums", "albumid", AUDIO + ("musicbrainzalbumid",)),
    "song": Kind("AudioLibrary.GetSongs", "songs", "songid", AUDIO + ("album", "musicbrainztrackid")),
    "music-artist": Kind("AudioLibrary.GetArtists", "artists", "artistid",
                         ("art", "description", "musicbrainzartistid")),
    "recording": Kind("PVR.GetRecordings", "recordings", "recordingid",
                      ("title", "art", "plot", "resume", "starttime", "channel")),
}
VIDEO_IDS = {"imdb", "tmdb", "tvdb", "themoviedb", "thetvdb", "mosaic"}
MUSIC_IDS = {"album": "musicbrainzalbumid", "song": "musicbrainztrackid",
             "music-artist": "musicbrainzartistid"}
PEOPLE = {"actor": "cast", "director": "director", "writer": "writer"}
COLLECTIONS = {"genre": "genre", "studio": "studio", "set": "set"}
PLAYABLE = {"movie", "episode", "song", "album", "musicvideo", "recording"}
DYNAMIC = {"clock", "date", "library-stats", "random-movie", "random-show", "now-playing",
           "weather", "next-episode"}
DECORATIVE = {"heading", "color", "spacer"}
SECTIONS = {
    "movie": "MOVIE", "tvshow": "TV SHOW", "episode": "EPISODE", "musicvideo": "MUSIC VIDEO",
    "album": "ALBUM", "song": "SONG", "music-artist": "ARTIST", "recording": "RECORDING",
}


def text(value, maximum=120):
    if isinstance(value, str):
        return " ".join(value.replace("[", "(").replace("]", ")").split())[:maximum]
    return ""


def _title(row):
    return text(row.get("title") or row.get("label"))


def _integer(value):
    return value if type(value) is int and value >= 0 else None


def _response_rows(method, key, options):
    result = request(method, options)
    if not isinstance(result, dict):
        return ()
    rows = result.get(key)
    if not isinstance(rows, list):
        return ()
    return tuple(row for row in rows[:LIMIT] if isinstance(row, dict))


@lru_cache(maxsize=24)
def _catalog_slice(kind, _bucket):
    schema = CATALOG[kind]
    return _response_rows(schema.method, schema.collection, {
        "properties": list(schema.fields), "limits": {"start": 0, "end": LIMIT},
    })


def _rows(kind):
    return _catalog_slice(kind, int(monotonic() // CACHE_SECONDS))


def _unique(row):
    values = row.get("uniqueid")
    items = dict(values) if isinstance(values, dict) else {}
    for key in ("musicbrainzalbumid", "musicbrainztrackid", "musicbrainzartistid"):
        value = row.get(key)
        if isinstance(value, list):
            value = value[0] if value else None
        if isinstance(value, str):
            items[key] = value
    return {key: value for key, value in list(items.items())[:12]
            if isinstance(key, str) and len(key) <= 24 and isinstance(value, str)
            and 0 < len(value) <= 96 and value.isascii()
            and all(c.isalnum() or c in "-_." for c in value)}


def _reference(kind, row):
    ref: dict = {"kind": kind, "title": _title(row)}
    for key in ("year", "season", "episode"):
        if key != "year" and kind != "episode":
            continue
        value = _integer(row.get(key))
        if value is not None:
            ref[key] = value
    if kind == 'musicvideo':
        # Omega returns an array of credited artists, not audio's displayartist.
        artists = row.get('artist')
        if isinstance(artists, list) and artists and all(metadata_label(a) for a in artists):
            credit = ' / '.join(artists)
            if credit == text(credit, 256):
                ref['artist'] = credit
    else:
        for key, value in (("show", row.get("showtitle")), ("artist", row.get("displayartist")),
                           ("album", row.get("album")), ("date", row.get("starttime"))):
            cleaned = text(value)
            if cleaned:
                ref[key] = cleaned
    allowed_ids = {MUSIC_IDS[kind]} if kind in MUSIC_IDS else VIDEO_IDS
    identifiers = {key: value for key, value in _unique(row).items() if key in allowed_ids}
    if identifiers:
        ref["unique"] = identifiers
    return ref


def _match_name(left, right):
    return isinstance(left, str) and isinstance(right, str) and left.casefold() == right.casefold()


def _matches(reference, rows):
    kind = reference["kind"]
    unique = reference.get("unique", {})
    if isinstance(unique, dict) and unique:
        matched = [row for row in rows if any(_unique(row).get(k) == v for k, v in unique.items())]
        if matched:
            return matched
        # A conflicting current provider identity is never a fallback match.
        rows = [row for row in rows if not set(_unique(row)).intersection(unique)]

    def matches(row):
        candidate = _reference(kind, row)
        if not _match_name(candidate.get("title"), reference.get("title")):
            return False
        return all(_match_name(candidate.get(key), value) if isinstance(value, str)
                   else candidate.get(key) == value
                   for key, value in reference.items()
                   if key in {"year", "season", "episode", "show", "artist", "album", "date"}
                   and (key != "episode" or kind != "tvshow"))
    return [row for row in rows if matches(row)]


def resolve(reference, rows):
    """Resolve by durable provider identity, then an unambiguous metadata match."""
    matched = _matches(reference, rows)
    return matched[0] if len(matched) == 1 else None


def _art(row):
    art = row.get("art")
    values = art if isinstance(art, dict) else {}
    image = next((values[key] for key in ("poster", "thumb", "tvshow.poster", "fanart")
                  if isinstance(values.get(key), str) and values[key]), "")
    fanart, clearlogo = (values.get(key) for key in ("fanart", "clearlogo"))
    return image, fanart if isinstance(fanart, str) else "", clearlogo if isinstance(clearlogo, str) else ""


def _view(kind, row):
    detail = []
    progress = None
    status = ""
    if kind == "episode":
        season, episode = (_integer(row.get(key)) for key in ("season", "episode"))
        detail.append(text(row.get("showtitle")))
        if season is not None and episode is not None:
            detail.append(f"S{season:02} E{episode:02}")
    elif _integer(row.get("year")):
        detail.append(str(row["year"]))
    if kind == "tvshow":
        total = _integer(row.get("episode"))
        watched = _integer(row.get("watchedepisodes"))
        if total is not None and watched is not None:
            detail.append(f"{max(0, total - watched)} unwatched")
            if total and watched:
                progress = 100.0 * min(watched, total) / total
                status = "watched" if watched >= total else "in-progress"
    rating = row.get("rating")
    if type(rating) in (int, float) and 0 < rating <= 10:
        detail.append(f"{rating:.1f}/10")
    resume = row.get("resume")
    resumed = int(resume_seconds(resume))
    if resumed:
        detail.append(f"Resume {resumed // 60}:{resumed % 60:02}")
        status = "in-progress"
        duration = resume.get("total") if isinstance(resume, dict) else None
        if isinstance(duration, (int, float)) and not isinstance(duration, bool) and duration > 0 and isfinite(duration):
            progress = 100.0 * min(resumed, duration) / duration
    elif row.get("playcount", 0):
        status = "watched" if kind not in ("song", "album") else "played"
        detail.append(status.title())
    if kind in ("song", "album"):
        detail.append(text(row.get("displayartist")))
    art, fanart, clearlogo = _art(row)
    return View(_title(row), SECTIONS[kind], " · ".join(filter(None, detail)), art, fanart, clearlogo, progress, status)


def _named(row, field):
    values = row.get(field)
    if isinstance(values, str):
        values = (values,)
    if not isinstance(values, (list, tuple)):
        return
    for value in values:
        name = text(value.get("name")) if isinstance(value, dict) else text(value)
        portrait = value.get("thumbnail", "") if isinstance(value, dict) else ""
        if name:
            yield name, portrait if isinstance(portrait, str) else ""


def _associated(kind, name):
    field = PEOPLE.get(kind) or COLLECTIONS[kind]
    for source in ("movie", "tvshow", "episode") if kind in PEOPLE else ("movie", "tvshow"):
        for row in _rows(source):
            for candidate, portrait in _named(row, field):
                if _match_name(name, candidate):
                    yield source, row, portrait
                    break


def metadata_label(value):
    """A native metadata value, never a file/URI used as a fallback label."""
    return isinstance(value, str) and bool(value.strip()) and not re.search(
        r'://|^[/\\]|^[A-Za-z]:[/\\]', value.strip())


def _discriminated(ref):
    if ref.get('unique'):
        return True
    kind = ref['kind']
    if kind == 'episode':
        return ref.get('show') and 'season' in ref and 'episode' in ref
    if kind in ('album', 'song'):
        return ref.get('artist') and (kind == 'album' or ref.get('album'))
    return ref.get('year') or (kind == 'musicvideo' and ref.get('artist'))


@lru_cache(maxsize=32)
def _title_rows(kind, title, _bucket):
    """One native 'title is' rule. An incomplete result cannot establish identity."""
    spec = CATALOG[kind]
    result = request(spec.method, {'filter': {'field': 'title', 'operator': 'is', 'value': title},
                                   'limits': {'start': 0, 'end': TITLE_LIMIT + 1}, 'properties': list(spec.fields)})
    if not isinstance(result, dict):
        return ()
    rows, limits = result.get(spec.collection), result.get('limits')
    if (not isinstance(rows, list) or len(rows) > TITLE_LIMIT or not isinstance(limits, dict)
            or limits.get('start') != 0 or limits.get('end') != len(rows) or limits.get('total') != len(rows)):
        return ()
    if not all(isinstance(r, dict) and _match_name(title, r.get('title')) and type(r.get(spec.id)) is int
               and r[spec.id] > 0 for r in rows):
        return ()
    return tuple(rows)


def _library_row(ref):
    kind = ref['kind']
    rows = _rows(kind)
    matches = _matches(ref, rows)
    if len(matches) > 1:
        return None  # a narrower query must not resurrect a known ambiguity
    first = matches[0] if matches else None
    if len(rows) < LIMIT or kind not in TITLE_KINDS or not _discriminated(ref):
        return first
    # A provider match in discovery may already have been retitled by Kodi.
    title = first.get('title') if first else ref.get('title')
    if not metadata_label(title):
        return None
    # The discovery slice might omit a namesake even when it contains one
    # metadata match. Check the entire exact-title result, without paging.
    candidates = _title_rows(kind, title, int(monotonic() // CACHE_SECONDS))
    id_key = CATALOG[kind].id
    if first and not any(r[id_key] == first.get(id_key) for r in candidates):
        return None
    return resolve(ref, candidates)


def matched_reference(kind, row):
    """Only offer native media the existing bounded provider can identify again."""
    if not metadata_label(row.get('title')):
        return None
    ref = _reference(kind, row)
    if any(not metadata_label(ref[k]) for k in ('show', 'artist', 'album') if k in ref):
        return None
    validate_reference(ref)
    if not _discriminated(ref):
        return None
    id_key = CATALOG[kind].id
    native_id = row.get(id_key)
    if type(native_id) is not int or native_id <= 0:
        return None
    match = _library_row(ref)
    return ref if match is not None and match.get(id_key) == native_id else None


def page_members(ref):
    """Yield existing editable media references, joined by set/cast or native show ID."""
    kind = ref['kind']
    if kind == 'tvshow':
        show = _library_row(ref)
        if not show or not show.get('tvshowid'):
            return
        rows = (('episode', row) for row in _rows('episode') if row.get('tvshowid') == show['tvshowid'])
    elif kind in ('actor', 'set'):
        rows = ((media, row) for media, row, _ in _associated(kind, ref['name'])
                if kind != 'set' or media == 'movie')
    else:
        return
    count = 0
    for media, row in islice(rows, TITLE_LIMIT):  # bound title probes even if every member is ambiguous
        try:
            member = matched_reference(media, row)
        except ValueError:
            continue
        if member:
            yield member
            count += 1
            if count == MEMBER_LIMIT:
                return


def choices(kind):
    """Return a serializable reference for each visible item in the picker."""
    if kind in CATALOG:
        rows = sorted((row for row in _rows(kind) if _title(row)), key=lambda row: _title(row).casefold())
        entries = []
        for row in rows[:PICK_LIMIT]:
            view = _view(kind, row)
            entries.append((" · ".join(filter(None, (view.title, view.detail))), _reference(kind, row)))
        return entries
    if kind in PEOPLE or kind in COLLECTIONS:
        field = PEOPLE.get(kind) or COLLECTIONS[kind]
        names = {name.casefold(): name for source in ("movie", "tvshow", "episode")
                 for row in _rows(source) for name, _ in _named(row, field)}
        return [(name, {"kind": kind, "name": name}) for _, name in sorted(names.items())][:PICK_LIMIT]
    return []


@lru_cache(maxsize=8)
def _random_item(kind, _bucket):
    rows = _rows(kind)
    return choice(rows) if rows else None


def _dynamic(kind):
    if kind in ("clock", "date"):
        now = datetime.now()
        return View(now.strftime("%H:%M" if kind == "clock" else "%a, %b %d"), "LOCAL TIME")
    if kind == "library-stats":
        counts = []
        for media in ("movie", "tvshow", "song"):
            spec = CATALOG[media]
            response = request(spec.method, {"limits": {"start": 0, "end": 1}})
            total = response.get("limits", {}).get("total") if isinstance(response, dict) else None
            if type(total) is int:
                counts.append(f"{total} {media if media != 'tvshow' else 'show'}{'s' if total != 1 else ''}")
        return View("Library", "LOCAL STATISTICS", " · ".join(counts))
    if kind == "weather":
        return View("Weather", "CURRENT CONDITIONS", text(xbmc.getInfoLabel("Weather.Temperature")) or
                    "No weather provider is configured.")
    if kind == "now-playing":
        return View("Now Playing", "PLAYER", text(xbmc.getInfoLabel("Player.Title")) or "Nothing is playing.")
    if kind == "next-episode":
        next_item = _next_episode(_rows("episode"))
        if next_item is not None:
            return _view("episode", next_item)._replace(section="NEXT EPISODE")
        return View("Next Episode", "LIBRARY", "No in-progress series.")
    media = "movie" if kind == "random-movie" else "tvshow"
    selected = _random_item(media, int(monotonic() // 60))
    return _view(media, selected)._replace(section="FROM YOUR LIBRARY") if selected else View("Library pick", "LIBRARY", "The library is empty.")


def _next_episode(rows):
    def position(row):
        return _integer(row.get("season")) or 0, _integer(row.get("episode")) or 0

    candidates = sorted((row for row in rows if row.get("showtitle") and row.get("playcount")),
                        key=lambda row: (text(row.get("lastplayed")), position(row)), reverse=True)
    visited = set()
    for watched in candidates:
        show = text(watched.get("showtitle"))
        if show in visited:
            continue
        visited.add(show)
        next_item = min((row for row in rows if row.get("showtitle") == show and not row.get("playcount")
                         and position(row) > position(watched)), key=position, default=None)
        if next_item is not None:
            return next_item
    return None


def describe(reference):
    kind = reference.get("kind")
    if kind in DECORATIVE:
        return View(text(reference.get("text")), "")
    if kind in DYNAMIC:
        return _dynamic(kind)
    if kind in CATALOG:
        row = _library_row(reference)
        if row is not None:
            return _view(kind, row)
        return View(text(reference.get("title")) or "Media unavailable", SECTIONS[kind],
                    "This item was removed or could not be matched.")
    if kind in PEOPLE or kind in COLLECTIONS:
        name = text(reference.get("name"))
        matches = list(_associated(kind, name))
        portrait = next((art for _, _, art in matches if art), "")
        return View(name, str(kind).upper(), f"{len(matches)} local matches", portrait)
    return View("Unavailable", "", "This tile content is unavailable.")


def refresh_interval(reference):
    """Seconds before a visible dynamic tile needs another frame of data."""
    kind = reference.get("kind")
    return 15 if kind in ("clock", "now-playing") else (60 if kind in DYNAMIC else 0)


def _show_info(view, plot=""):
    body = "\n\n".join(filter(None, (view.detail, text(plot, 2600))))
    xbmcgui.Dialog().textviewer(view.title, body or view.section or view.title)


def _browse(title, matches):
    dialog = xbmcgui.Dialog()
    if not matches:
        return "No associated media in this library."
    entries: list[str | xbmcgui.ListItem] = []
    for kind, row in matches[:PICK_LIMIT]:
        view = _view(kind, row)
        item = xbmcgui.ListItem(view.title, view.detail, offscreen=True)
        if view.art:
            item.setArt({"thumb": view.art, "icon": view.art})
        entries.append(item)
    index = dialog.select(title, entries, useDetails=True)
    if 0 <= index < len(entries):
        kind, row = matches[index]
        _show_info(_view(kind, row), row.get("plot"))
    return ""


def open_item(reference, action):
    """Invoke only the selected typed Kodi action on the current profile."""
    kind = reference.get("kind")
    if action == "none" or kind in DECORATIVE:
        return ""
    if kind in DYNAMIC:
        _show_info(describe(reference))
        return ""
    if kind in PEOPLE or kind in COLLECTIONS:
        return _browse(text(reference.get("name")),
                       [(media, row) for media, row, _ in _associated(kind, reference.get("name", ""))])
    if kind not in CATALOG:
        return "This tile content is unavailable."
    row = _library_row(reference)
    if row is None:
        return "This media is missing or could not be matched."
    schema = CATALOG[kind]
    native_id = _integer(row.get(schema.id))
    if action in ("play", "resume") and kind in PLAYABLE and native_id is not None:
        result = request("Player.Open", {"item": {schema.id: native_id}, "options": {"resume": action == "resume"}})
        return "" if result is not None else "Kodi could not start this item."
    if action == "browse" and native_id is not None:
        if kind in ("tvshow", "album", "music-artist"):
            media = "episode" if kind == "tvshow" else "song"
            query = {"properties": list(CATALOG[media].fields), "limits": {"start": 0, "end": PICK_LIMIT}}
            if kind == "tvshow":
                query["tvshowid"] = native_id
            else:
                query["filter"] = {schema.id: native_id}
            return _browse(_title(row), [(media, item) for item in _response_rows(
                CATALOG[media].method, CATALOG[media].collection, query)])
    _show_info(_view(kind, row), row.get("plot") or row.get("description"))
    return ""
