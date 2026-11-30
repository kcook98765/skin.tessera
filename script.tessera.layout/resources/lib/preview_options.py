"""Read-only option previews for the native chooser; no Kodi calls or file I/O."""

from dataclasses import replace
from types import SimpleNamespace
from urllib.parse import unquote

from . import styles
from .canvas import Page
from .canvasstore import pack_path
from .grid import GridState, SIZE, Tile
from .templates import TEMPLATES


# Flat samples of the shipped card textures, in Kodi AARRGGBB order.
THEME_COLORS = {'navy': 'FF22313E', 'plum': 'FF583353', 'teal': 'FF1D504E',
                'amber': 'FF5C4125', 'slate': 'FF3E4553'}
ACCENT_COLORS = {name: 'FF' + rgb[1:].upper() for name, rgb in styles.ACCENTS.items()}
EMPTY_CELLS = ('',) * (SIZE * SIZE)
PRESET_DETAILS = {
    'card': 'Standard tile with a caption', 'poster': 'Large cover with a caption rail',
    'fanart': 'Artwork behind the caption', 'portrait': 'Cover on the leading edge',
    'minimal': 'Text-first, without extra metadata', 'compact': 'Small art and a compact caption',
    'progress': 'Playback progress and status when available', 'clearlogo': 'Logo on the leading edge',
    'icon': 'Icon-led tile without extra metadata', 'informational': 'Text and available playback status',
    'showcase': 'Large backdrop with a simple caption', 'poster-only': 'Fitted cover, title when needed',
    'typeset': 'Typography with an accent bar',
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
                           clearlogo=trusted_image(getattr(view, 'clearlogo', ''), exists))


def artwork_preview(style, art=None):
    """Sample the renderer's library-art roles, without inventing raw art variants."""
    mode = style['art']
    cover = art.cover if art else ''
    photo, icon, _ = styles.artwork(mode, art, cover, '', '')
    if mode == 'none':
        detail = 'No library art; an installed backdrop can remain' if 'pack' in style else 'No artwork'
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


def preset_preview(style, art=None, *, default=False):
    preview = artwork_preview(style, art)
    name = style['preset']
    label = f'Inherits {name.title()} · ' if default else ''
    preview['detail'] = label + PRESET_DETAILS[name] + ' · ' + preview['detail']
    return preview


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
