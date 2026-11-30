"""Prove a Kodi selection against this profile's library before offering content.

Omega: kodi.context.item supplies sys.listitem. DialogVideoInfo's current item
is the video, while container 50 holds cast (or movies for a set). Its native
Select action is person search. DB IDs and paths never enter a tile spec.
"""

from . import canvas_content as content
from .adding import AddError
from .kodi_content import request


VIDEO = ('movie', 'tvshow', 'episode', 'set', 'musicvideo')
AUDIO = ('album', 'song')
DETAILS = {
    'movie': ('VideoLibrary.GetMovieDetails', ('title', 'year', 'uniqueid', 'cast', 'director', 'writer', 'genre', 'studio', 'set')),
    'tvshow': ('VideoLibrary.GetTVShowDetails', ('title', 'year', 'uniqueid', 'cast', 'genre', 'studio')),
    'episode': ('VideoLibrary.GetEpisodeDetails', ('title', 'showtitle', 'season', 'episode', 'uniqueid', 'cast', 'director', 'writer')),
    'musicvideo': ('VideoLibrary.GetMusicVideoDetails', ('title', 'year', 'artist', 'uniqueid')),
    'set': ('VideoLibrary.GetMovieSetDetails', ('title',)),
    'album': ('AudioLibrary.GetAlbumDetails', ('title', 'year', 'displayartist', 'musicbrainzalbumid')),
    'song': ('AudioLibrary.GetSongDetails', ('title', 'year', 'displayartist', 'album', 'musicbrainztrackid')),
}
RELATIONS = {'actor': 'cast', 'director': 'director', 'writer': 'writer', 'genre': 'genre', 'studio': 'studio', 'set': 'set'}
INVALID = 'Choose a supported item in the native video or music library.'


def _proof(kind, dbid, title):
    if kind not in DETAILS or type(dbid) is not int or not 0 < dbid <= 2147483647 or not content.metadata_label(title):
        raise AddError(INVALID)
    method, fields = DETAILS[kind]
    id_key = kind + 'id'
    params = {id_key: dbid, 'properties': list(fields)}
    if kind == 'set':
        params['movies'] = {'limits': {'end': 1}}
    response = request(method, params)
    row = response.get(kind+'details') if isinstance(response, dict) else None
    if (not isinstance(row, dict) or type(row.get(id_key)) is not int or row[id_key] != dbid
            or row.get('title') != title):
        raise AddError('Kodi could not verify this selection against the current library.')
    return kind, row


def from_listitem(item, folder, plugin):
    """Use only the matching family's native tag on the supplied context copy."""
    if item is None or plugin or item.getPath().lower().startswith('plugin://'):
        raise AddError(INVALID)
    allowed: tuple[str, ...]
    if folder.lower().startswith('videodb://'):
        tag, allowed = item.getVideoInfoTag(), VIDEO
    elif folder.lower().startswith('musicdb://'):
        tag, allowed = item.getMusicInfoTag(), AUDIO
    else:
        raise AddError(INVALID)
    kind = tag.getMediaType()
    if kind not in allowed:
        raise AddError(INVALID)
    title = tag.getTitle()
    if kind == 'album' and not title:
        title = tag.getAlbum()
    source = _proof(kind, tag.getDbId(), title)
    row = source[1]
    if kind in ('movie', 'tvshow', 'musicvideo', 'album', 'song'):
        year = tag.getYear()
        if year > 0 and year != row.get('year'):
            raise AddError('The selected year no longer matches the library item.')
        if kind == 'musicvideo':
            artists = tag.getArtist()
            if artists and artists != row.get('artist'):
                raise AddError('The selected artists no longer match the library item.')
    elif kind == 'episode':
        if (tag.getTVShowTitle(), tag.getSeason(), tag.getEpisode()) != (
                row.get('showtitle'), row.get('season'), row.get('episode')):
            raise AddError('The selected episode no longer matches the library item.')
    return source


def from_info(label):
    """Read before opening another modal dialog; never parse builtin arguments."""
    kind, raw_id = label('ListItem.DBType'), label('ListItem.DBID')
    if (kind not in VIDEO or not raw_id.isascii() or not raw_id.isdecimal() or len(raw_id) > 10
            or label('Container.PluginName') or not label('Container.FolderPath').lower().startswith('videodb://')
            or label('ListItem.FileNameAndPath').lower().startswith('plugin://')):
        raise AddError(INVALID)
    return _proof(kind, int(raw_id), label('ListItem.Title'))


def _names(row, kind):
    raw = row.get(RELATIONS[kind])
    values = [raw] if kind == 'set' else raw
    if isinstance(values, list):
        for entry in values:
            if kind == 'actor' and not isinstance(entry, dict):
                continue
            name = entry.get('name') if kind == 'actor' else entry
            # The named provider uses text() as its key. Don't offer an alias or
            # silently truncate a name into a different library identity.
            if content.metadata_label(name) and name == content.text(name):
                yield name


def selected_actor(source, selected):
    kind, row = source
    if kind not in ('movie', 'tvshow', 'episode') or selected not in _names(row, 'actor'):
        raise AddError('The selected person is not in the library cast for this title.')
    return {'kind': 'actor', 'name': selected}


def choices(source):
    """Return (display label, reference) options bound to this exact details row."""
    kind, row = source
    if kind == 'set':
        if not content.metadata_label(row['title']) or row['title'] != content.text(row['title']):
            raise AddError('This movie set cannot be represented on the canvas.')
        ref = {'kind': 'set', 'name': row['title']}
    else:
        ref = content.matched_reference(kind, row)
    options = [(f'This {kind} · {content.text(row["title"])}', ref)] if ref else []
    for relation, field in RELATIONS.items():
        if field not in DETAILS[kind][1]:
            continue
        seen = set()
        for value in _names(row, relation):
            if value not in seen:
                options.append((f'{relation.title()} · {value}', {'kind': relation, 'name': value}))
                seen.add(value)
                if len(seen) == 32:
                    break
    if not options:
        raise AddError('No unambiguous content is available for this item in Mosaic’s library selection.')
    return options
