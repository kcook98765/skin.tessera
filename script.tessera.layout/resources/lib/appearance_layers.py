"""Typed tile layer options and shared, Kodi-independent image geometry."""

ANCHORS = ('top-left', 'top-center', 'top-right',
           'center-left', 'center', 'center-right',
           'bottom-left', 'bottom-center', 'bottom-right')
SIZES = (25, 50, 75, 100)
OPACITIES = (0, 25, 50, 75, 100)
TINTS = {'original': 'FFFFFF', 'mint': '9DECD9', 'gold': 'FFD48E', 'rose': 'FFB7CE',
         'ice': '9DDCFF', 'pearl': 'EDF1F3'}
FOREGROUND_CHOICES = {'foreground_anchor': (*ANCHORS, 'preset'), 'foreground_size': (*SIZES, 'preset'),
                      'foreground_tint': tuple(TINTS), 'foreground_opacity': OPACITIES}
CHOICES = {**FOREGROUND_CHOICES, 'background_opacity': OPACITIES}
NEUTRAL = 'FFFFFFFF'


def valid(key, value):
    # False and 0 (and 100.0 and 100) compare equal in Python but are different JSON types.
    return any(type(value) is type(choice) and value == choice for choice in CHOICES[key])


def foreground_applies(override, assigned, image, library_art, clearlogo):
    """Only independent images, auto glyphs and true clear logos are adjustable.

    An unavailable assignment goes back to the unadjusted auto composition.
    """
    return bool(image and (assigned or (override == 'auto' and (not library_art or image == clearlogo))))


def diffuse(opacity=100, tint='original'):
    return f'{(opacity * 255 + 50) // 100:02X}' + TINTS[tint]


def foreground_diffuse(style):
    return diffuse(style.get('foreground_opacity', 100), style.get('foreground_tint', 'original'))


def caption_top(height):
    # Taller tiles can afford a second title line. The start of the band does
    # not depend on metadata, editing, title length or playback state.
    return height - (128 if height >= 240 else 88)


def anchor_for(style, width, height):
    anchor = style.get('foreground_anchor', 'preset')
    if anchor != 'preset':
        return anchor
    preset = style['preset']
    if preset in ('portrait', 'compact', 'icon', 'clearlogo'):
        return 'center-left'
    if preset == 'poster':
        return 'top-center' if 2 * height > width else 'center-right'
    return 'top-right'


def foreground_box(style, width, height):
    """Fit bounds within the image area; None keeps the original preset geometry."""
    if style.get('foreground_size', 'preset') == style.get('foreground_anchor', 'preset') == 'preset':
        return None
    percent = size_percent(style)
    x, y, w, h = 12, 8, width - 24, caption_top(height) - 16
    # Leave travel even at 100%. A wide box also admits logos without stretching.
    limit = h * 4 // 5
    iw, ih = min(w * 2 // 5, limit * 3) * percent // 100, limit * percent // 100
    row, col = divmod(ANCHORS.index(anchor_for(style, width, height)), 3)
    return x + (w - iw) * col // 2, y + (h - ih) * row // 2, iw, ih


def size_percent(style):
    size = style.get('foreground_size', 'preset')
    return 75 if size == 'preset' else size
