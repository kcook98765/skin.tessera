"""Canvas appearance vocabulary and cascade. No layout edits, Kodi calls or I/O."""

from math import isfinite
import re
from urllib.parse import unquote


# Only explicit choices are persisted. Preset recipes are defaults, not a set of
# writes to a tile: changing preset never destroys a metadata/art/colour mask.
RECIPES: dict[str, dict[str, str | bool]] = {
    'card': {},
    'poster': {'art': 'cover'},
    'fanart': {'art': 'fanart'},
    'portrait': {'art': 'cover'},
    'minimal': {'art': 'none', 'metadata': False},
    'compact': {},
    'progress': {'indicators': True},
    'clearlogo': {'art': 'clearlogo'},
    'icon': {'metadata': False},
    'informational': {'art': 'none', 'indicators': True},
}
ACCENTS = {'mint': '#9decd9', 'gold': '#ffd48e', 'rose': '#ffb7ce',
           'ice': '#9ddcff', 'pearl': '#edf1f3'}
# Storage integration: these extend the existing theme/pack/art/metadata keys.
TILE_ENUMS = {'preset': tuple(RECIPES), 'fit': ('fit', 'crop'),
              'shade': ('none', 'soft', 'deep'), 'accent': tuple(ACCENTS)}
# Page scenes are only a recommendation underneath explicit page/tile values.
# (menu title, base colour, default preset, accent, background source)
SCENES = {'cinema': ('Cinema', 'amber', 'fanart', 'gold', 'focused'),
          'minimalist': ('Minimalist', 'slate', 'minimal', 'pearl', 'static'),
          'music': ('Music', 'plum', 'poster', 'rose', 'static'),
          'science-fiction': ('Science fiction', 'teal', 'progress', 'ice', 'focused'),
          'classic': ('Classic', 'navy', 'card', 'mint', 'static')}
BACKGROUND_ENUMS = {'scene': tuple(SCENES), 'mode': ('static', 'focused'),
                    'shade': TILE_ENUMS['shade']}


def with_scene(background, scene):
    result = dict(background)
    if scene is None:
        result.pop('scene', None)
    elif scene in SCENES:
        result['scene'] = scene
    else:
        raise ValueError('Unknown page theme')
    return result


def background_style(background):
    scene = SCENES.get(background.get('scene'), SCENES['classic'])
    return {'theme': scene[1], 'mode': scene[4], 'shade': 'deep', **background}


def resolve(background, defaults, overrides, content):
    scene = SCENES.get(background.get('scene'), SCENES['classic'])
    preset = overrides.get('preset', defaults.get('preset', scene[2]))
    style = {'preset': preset, 'theme': content.get('theme', scene[1]), 'accent': scene[3],
             'art': 'auto', 'metadata': True, 'shade': 'deep', 'indicators': False,
             **RECIPES[preset], **defaults, **overrides}
    if 'theme' in overrides and 'pack' not in overrides:
        style.pop('pack', None)  # legacy tile colour masks the page texture
    return style


def artwork(mode, view, cover, glyph, pack):
    """Return backdrop, foreground, is-library-foreground. Pack wins the backdrop."""
    if mode == 'none':
        return pack, '', False
    if mode == 'fanart':
        return pack or getattr(view, 'fanart', '') or cover, glyph, False
    art = (getattr(view, 'clearlogo', '') or cover) if mode == 'clearlogo' else cover
    return pack, art or glyph, bool(art)


def indicators(view, style):
    if not (style['metadata'] and style['indicators']):
        return None, ''
    value = getattr(view, 'progress', None)
    percent = None
    if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 100 and isfinite(value):
        percent = round(value)
    status = getattr(view, 'status', '')
    badge = {'watched': 'WATCHED', 'played': 'PLAYED', 'in-progress': 'IN PROGRESS',
             'in progress': 'IN PROGRESS'}.get(status.lower(), '') if isinstance(status, str) else ''
    return percent, badge


def local_fanart(view):
    """An image:// wrapper alone is not proof of locality (it can wrap HTTPS).

    Pass the original spelling to Kodi. Do not inspect files, warm its cache or
    promote a portrait to a full-screen image when no fanart is available.
    """
    uri = getattr(view, 'fanart', '')
    if not isinstance(uri, str) or not uri or len(uri) > 4096:
        return ''
    path = unquote(uri[8:].removesuffix('/')) if uri.startswith('image://') else uri
    path = path.replace('\\', '/')
    if path.startswith('//') or not path.isprintable():
        return ''
    if (path.startswith(('/', 'special://thumbnails/', 'special://profile/', 'special://masterprofile/',
                         'resource://resource.images.')) or re.match(r'^[a-zA-Z]:/', path)):
        return uri
    return ''
