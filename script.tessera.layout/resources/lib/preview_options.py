"""Read-only option previews for the native chooser; no Kodi calls or file I/O."""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote

from . import appearance_layers as layers, styles
from .canvas import Page
from .canvasstore import pack_path
from .grid import GridState, SIZE, Tile
from .templates import TEMPLATES
from .visual_selector import BackdropSample, TileSample


# Flat samples of the shipped card textures, in Kodi AARRGGBB order.
THEME_COLORS = {'navy': 'FF22313E', 'plum': 'FF583353', 'teal': 'FF1D504E',
                'amber': 'FF5C4125', 'slate': 'FF3E4553'}
ACCENT_COLORS = {name: 'FF' + rgb[1:].upper() for name, rgb in styles.ACCENTS.items()}
MEDIA = Path(__file__).parent.parent / 'skins/Default/media'
SOURCE_GLYPHS = {'favourite': 'favourites', 'favourites': 'favourites',
                 'video-addon': 'addons', 'smart-playlist': 'movies'}
EMPTY_CELLS = ('',) * (SIZE * SIZE)
PRESET_DETAILS = {
    'card': 'Standard tile with a caption', 'poster': 'Large cover with a caption rail',
    'fanart': 'Fanart backdrop with a caption', 'portrait': 'Cover on the leading edge',
    'minimal': 'Title only by default, with no media artwork', 'compact': 'Small art and a compact caption',
    'progress': 'Playback progress and status when available', 'clearlogo': 'Leading logo, or cover if missing',
    'icon': 'Image-led caption without extra metadata', 'informational': 'Text and available playback status',
    'showcase': 'Large backdrop with a simple caption', 'poster-only': 'Fitted cover with a title fallback',
    'typeset': 'Text and accent bar, with media artwork off by default',
}


def choice_index(index, count):
    return index if type(index) is int and 0 <= index < count else None


def appearance_choice(old, key, value):
    """Apply exactly the same override mask for the option sample and staged edit."""
    style = dict(old)
    if value is None:
        style.pop(key, None)
    else:
        style[key] = value
        if key == 'theme':
            style.pop('pack', None)
    return style


def trusted_image(uri, exists):
    """Check the underlying local image without warming Kodi's texture cache."""
    uri = styles.local_image(uri)
    if not uri:
        return ''
    path = unquote(uri[8:].removesuffix('/')) if uri.startswith('image://') else uri
    if path.startswith('resource://') and not pack_path(path):
        return ''
    if path.startswith('special://') and ('..' in path.replace('\\', '/').split('/') or '://' in path[10:]):
        return ''
    return uri if exists(path) else ''


def source_art(view, cover, exists):
    return SimpleNamespace(cover=trusted_image(cover, exists),
                           fanart=trusted_image(getattr(view, 'fanart', ''), exists),
                           clearlogo=trusted_image(getattr(view, 'clearlogo', ''), exists),
                           progress=getattr(view, 'progress', None),
                           **{key: getattr(view, key, '') for key in ('title', 'section', 'detail', 'status')})


def artwork_preview(style, art=None):
    """Sample the renderer's library-art roles, without inventing raw art variants."""
    mode = style['art']
    cover = art.cover if art else ''
    photo, icon, _ = styles.artwork(mode, art, cover, '', '')
    if mode == 'none':
        detail = 'Media artwork is off. Independent background and foreground images can still show.'
    elif mode == 'fanart':
        detail = ('Fanart, or source art if missing' if art is None else
                  'Fanart backdrop' if art.fanart else 'No local fanart; using source art as backdrop' if cover else
                  'No local fanart or source-art fallback')
        if 'pack' in style:
            detail += '; installed image takes precedence when available'
    elif mode == 'clearlogo':
        detail = ('Clear logo, or source art if missing' if art is None else
                  'Clear logo' if art.clearlogo else 'No local logo; using source art' if cover else
                  'No local logo or source-art fallback')
    else:
        detail = {'auto': 'Automatic source art', 'cover': 'Cover from available source art',
                  'native': 'Native uses the same source image as Auto'}[mode]
        if art is not None and not cover:
            detail += '; no local image'
    image = photo or icon
    if mode != 'none' and not image:
        detail += '; artwork not sampled' if art is None else '; tile icon or color'
    return {'detail': detail, 'color': THEME_COLORS[style['theme']], **({'image': image} if image else {})}


def _texture(media, name, theme='navy'):
    suffix = '' if theme == 'navy' else f'-{theme}'
    return str(media / f'tessera-{name}{suffix}.png')


def _shade(media, strength):
    return '' if strength == 'none' else _texture(media, 'shade-soft' if strength == 'soft' else 'shade')


def shade_detail(strength, has_photo):
    if not has_photo:
        return 'No local backdrop to shade'
    return 'No shade' if strength == 'none' else f'{strength.title()} shade'


def layer_preview(option, style, dimensions, adjustable, sample, has_photo):
    unavailable = '' if adjustable else ' · Applies when an adjustable foreground is available'
    color = THEME_COLORS[style['theme']]
    if option == 'foreground_tint':
        tint = style.get(option, 'original')
        detail = 'Preserves the image’s original colors' if tint == 'original' else f'{tint.title()} color tint'
        return {'color': layers.diffuse(tint=tint), 'detail': detail + unavailable}
    if option == 'foreground_opacity':
        value = style.get(option, 100)
        return {'color': layers.foreground_diffuse(style), 'detail': f'{value}% foreground opacity' + unavailable}
    if option == 'background_opacity':
        value = style.get(option, 100)
        return {'sample': sample, 'color': color, 'detail': f'{value}% background image opacity' +
                ('' if has_photo else ' · No local backdrop sampled')}
    if layers.foreground_box(style, *dimensions) is None:
        return {'sample': sample, 'color': color, 'detail': 'Use the preset’s foreground bounds' + unavailable}
    if option == 'foreground_size':
        size = layers.size_percent(style)
        return {'scale': size, 'color': layers.NEUTRAL,
                'detail': f'{size}% of the safe image size' + unavailable}
    anchor = layers.anchor_for(style, *dimensions)
    return {'cells': tuple('FF9DECD9' if choice == anchor else 'FF314252' for choice in layers.ANCHORS),
            'detail': 'Position within the image area above the caption' + unavailable}


def tile_preview(style, art=None, *, option='preset', title='', footprint=(1, 1), pack='',
                 glyph='', kind='', assigned='', media=MEDIA, dimensions=(417, 158)):
    """Use the canvas artwork roles with bounded selector-specific geometry."""
    preset, theme = style['preset'], style['theme']
    cover = getattr(art, 'cover', '')
    glyph = glyph or (_texture(media, SOURCE_GLYPHS[kind]) if kind in SOURCE_GLYPHS else '')
    photo, foreground, library_art = styles.artwork(style['art'], art, cover, glyph, pack)
    shelf = preset in ('showcase', 'poster-only')
    if shelf:
        photo = photo or (foreground if library_art else '')
        foreground, library_art = ('' if photo or library_art else foreground), False
    override = style.get('icon', 'auto')
    if assigned or override == 'hidden':
        foreground, library_art = assigned, False
    percent, badge = styles.indicators(art, style)
    section = getattr(art, 'section', '') if style['metadata'] else ''
    detail = getattr(art, 'detail', '') if style['metadata'] else ''
    if kind == 'spacer':  # as on the staged canvas, show an edit placeholder
        title, photo, foreground, section, detail, percent, badge = 'Spacer', '', '', '', '', None, ''
    title = title or getattr(art, 'title', '') or 'Tile sample'
    if style.get('show_title') is False and kind != 'spacer':
        title = ''
    width, height = footprint
    clearlogo = getattr(art, 'clearlogo', '') if style['art'] == 'clearlogo' else ''
    adjustable = layers.foreground_applies(override, assigned, foreground, library_art, clearlogo)
    positioned = adjustable and layers.foreground_box(style, *dimensions) is not None
    opacity = style.get('background_opacity', 100)
    role = 'open'
    if foreground:
        if preset == 'poster' and not assigned:
            role = 'poster-shelf' if footprint == (1, 2) else 'poster'
        elif preset in ('portrait', 'clearlogo'):
            role = 'leading'
        elif preset in ('compact', 'icon'):
            role = 'compact'
        else:
            role = 'trailing'
    sample = TileSample(
        f'{width}x{height}', role, title, ' · '.join(filter(None, (badge, section))),
        ' · '.join(filter(None, (f'{percent}%' if percent is not None else '', detail))),
        base=_texture(media, 'card', theme), photo=photo, foreground=foreground,
        shade=_shade(media, style['shade']) if photo and opacity else '',
        accent='' if kind == 'spacer' else ACCENT_COLORS[style['accent']],
        ink='bar' if preset == 'typeset' else 'dash' if preset in ('minimal', 'icon') and not section else 'tick',
        photo_fit=style.get('fit') == 'fit',
        foreground_fit=(positioned or not library_art or
                        style.get('fit', 'crop' if preset in ('portrait', 'poster') else 'fit') == 'fit'),
        shelf=shelf, photo_diffuse=layers.diffuse(opacity),
        foreground_diffuse=layers.foreground_diffuse(style) if adjustable else layers.NEUTRAL,
    )
    if option in layers.CHOICES:
        return layer_preview(option, style, dimensions, adjustable, sample, bool(photo))
    if option in ('preset', 'art'):
        explanation = artwork_preview(style, art)['detail']
        if option == 'preset':
            explanation = PRESET_DETAILS[preset] + ' · ' + explanation
    elif option == 'theme':
        explanation = f'{theme.title()} tile base'
    elif option == 'accent':
        explanation = f'{style["accent"].title()} accent'
    elif option == 'fit':
        fit = sample.photo_fit if photo else sample.foreground_fit
        explanation = ('Fit keeps the full image' if fit else 'Crop fills the artwork area') if (
            photo or library_art) else 'No local artwork to frame; shortcut icons keep their shape'
        if photo and library_art and sample.photo_fit != sample.foreground_fit:
            explanation = 'Crop fills the backdrop; fit keeps the full foreground image'
    elif option == 'shade':
        explanation = shade_detail(style['shade'], bool(photo and opacity))
    elif option == 'show_title':
        if kind == 'spacer':
            explanation = 'Spacers keep their edit label'
        elif 'show_title' in style:
            explanation = 'Show the title on the tile' if style['show_title'] else 'Hide only the tile title'
        elif preset == 'poster-only' and photo and opacity and not style['metadata']:
            explanation = 'This preset shows the title when the tile is focused'
        else:
            explanation = 'Use the preset title behavior'
    elif option == 'metadata':
        explanation = ('Show available tile details' if section or detail else 'No tile details available in this sample'
                       ) if style['metadata'] else 'Hide tile details and playback indicators'
    else:  # indicators
        explanation = ('Hide playback indicators' if not style['indicators'] else
                       'Show metadata first to see playback indicators' if not style['metadata'] else
                       'Show available playback status' if badge or percent is not None else
                       'No playback status available in this sample')
    image = photo or foreground
    return {'detail': explanation, 'color': THEME_COLORS[theme], 'sample': sample,
            **({'image': image} if image else {})}


def preset_preview(style, art=None, *, default=False, **context):
    preview = tile_preview(style, art, **context)
    if default:
        preview['detail'] = f'Inherits {style["preset"].title()} · ' + preview['detail']
    return preview


def background_preview(background, *, pack='', fanart='', rotation='', player='', local='', media=MEDIA):
    """Compose one still from existing local inputs, in canvas layer order."""
    style = styles.background_style(background)
    mode, theme = style['mode'], style['theme']
    scene = style.get('scene')
    if 'theme' in background or scene in (None, 'classic'):
        base = _texture(media, 'back', theme)
    else:
        base = _texture(media, 'rule' if scene == 'plain' else f'scene-{scene}')
    photo = ''
    underlay = local or pack
    if mode == 'static':
        detail = ('Fixed profile image' if local else 'Installed image' if pack else
                  f'No fixed image selected or available · using {theme.title()} theme backdrop')
    elif mode == 'focused':
        photo = fanart
        detail = 'Current tile fanart · changes with tile focus' if photo else 'No local fanart on the current tile'
    elif mode == 'rotating':
        photo = (rotation or pack) if pack else ''
        detail = ('Current rotation image · still sample' if rotation and pack else 'Installed starting image · still sample'
                  if pack else 'Select an available resource image to enable rotation')
    else:
        photo = player
        detail = 'Current playback artwork · still sample' if photo else 'No local artwork for current playback'
    if not photo and mode != 'static':
        detail += ' · ' + ('using profile image' if local else 'using installed image' if pack else
                          f'using {theme.title()} theme backdrop')
    sample = BackdropSample(base, underlay, photo, _shade(media, style['shade']) if photo or underlay else '')
    image = photo or underlay
    return {'detail': detail, 'color': THEME_COLORS[theme], 'sample': sample,
            **({'image': image} if image else {})}


def tile_style(page, key=None):
    spec = page.specs.get(key, {})
    return styles.resolve(page.background, page.defaults, spec.get('appearance', {}), spec.get('content', {}))


def _cells(rectangles):
    cells = list(EMPTY_CELLS)
    for x, y, width, height, color in rectangles:
        for row in range(y, y + height):
            for col in range(x, x + width):
                cells[row * SIZE + col] = color
    return tuple(cells)


def footprint_preview(width, height, color):
    return {'color': color, 'cells': _cells(((0, 0, width, height, color),)),
            'detail': f'{width} wide × {height} high · {width * height} '
                      f'{"cell" if width * height == 1 else "cells"}'}


def free_cells(tiles):
    # GridState guarantees non-overlapping rectangles, including spacers/headings.
    return SIZE * SIZE - sum(tile.width * tile.height for tile in tiles)


def space_detail(free):
    return f'{free} free {"cell" if free == 1 else "cells"}' if free else 'Full · 0 free cells'


def page_preview(page, detail=''):
    tiles = page.grid.tiles
    colors: dict[str, int] = {}
    rectangles = []
    for tile in tiles:
        color = THEME_COLORS[tile_style(page, tile.key)['theme']]
        # Vary adjacent tiles within their palette. Every cell of a tile uses
        # the same tone, so a larger footprint reads as one group.
        count = colors.get(color, 0)
        colors[color] = count + 1
        offset = (0, 32, 56, 16, 44, 70)[count % 6]
        sample = 'FF' + ''.join(f'{min(255, int(color[i:i+2], 16)+offset):02X}' for i in (2, 4, 6))
        rectangles.append((tile.x, tile.y, tile.width, tile.height, sample))
    return {'detail': ' · '.join(filter(None, (detail, space_detail(free_cells(tiles))))),
            'color': THEME_COLORS[styles.background_style(page.background)['theme']],
            'cells': _cells(rectangles)}


def scene_preview(page, scene):
    background = styles.with_scene(page.background, scene)
    _, _, preset, accent, _ = styles.SCENES[scene or 'classic']
    return page_preview(replace(page, background=background),
                        f'Suggested {preset.title()} tiles · {accent.title()} accent')


def template_preview(name):
    tiles: tuple[Tile, ...]
    if name == 'clock':
        # The sample predates TEMPLATES. Use its geometry without allocating new IDs.
        tiles = (Tile('tile-' + '0'*32, 0, 0, 2), Tile('music', 0, 1), Tile('pictures', 1, 1))
        background = {'theme': 'teal'}
    else:
        shape = TEMPLATES[name]
        tiles, background = shape.tiles, {'scene': shape.scene}
    return page_preview(Page('', '', GridState(tiles), background=background), f'{len(tiles)} starter tiles')
