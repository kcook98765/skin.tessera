"""Stable Tessera tile faces, native hit rectangles and the 180 ms position tween."""

from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING, cast
from unicodedata import combining, east_asian_width

from . import appearance_layers as layers, styles
from .artwork_store import valid_id
from .layout import BY_KEY
from .grid import SIZE
from .resource_paths import icon_path

if TYPE_CHECKING:
    from xbmcgui import ControlImage

KEYS = tuple(BY_KEY)
FIRST, FACE, FRONT = 300, 500, 520
SLOTS = SIZE * SIZE
EDIT, REDUCE, RESIZE, TILE_MENU, CANVAS_MENU, UNDO, PROXY = range(210, 217)
TOOLS = (EDIT, RESIZE, TILE_MENU, CANVAS_MENU, UNDO, REDUCE)
X, Y, W, H, DX, DY = 96, 222, 417, 158, 437, 174
GRID_W, GRID_H = W + (SIZE-1)*DX, H + (SIZE-1)*DY
GAPS = {'spacious': (36, 24), 'standard': (DX-W, DY-H), 'compact': (8, 8)}
TRAVEL = 0.180
PAGE_TRAVEL = 0.250
FOCUS_DELAY = 0.160
INFO_BOX = (356, 126, 928, 73)  # between Edit and Reduce motion in browse mode


def child_ids(group):
    # Preserve the original ten IDs per face; the second bank is passive too.
    slot = group - FACE
    return 1000 + slot*10, 2000 + slot*10


def composition(preset, w, h, icon, library_art, section, details, progress, wrapped=False, strip=0):
    """Reflow inside the footprint. Return section, artwork, title, detail, accent and track."""
    left, right = 28, w-28
    picture = (w-75, 17, 48, 48)
    if library_art:
        picture = (w-139, 13, 115, min(h-26, 220))
        right = w-155
    ceiling, floor = 12, h-15
    if preset == 'poster' and icon:
        if 2*h > w:  # a tall poster with a separate caption shelf at any density
            shelf = h-138
            picture = (6, 6, w-12, shelf-12)
            ceiling, right = shelf, w-28
        else:  # a landscape footprint with a dominant cover and a text rail
            edge = w*47//100
            picture = (edge, 6, w-edge-6, h-12)
            right = edge-12
    elif preset in ('portrait', 'compact', 'icon', 'clearlogo') and icon:
        panel = {'portrait': min(w//3, h*3//4), 'compact': 62,
                 'icon': min(114, h-42), 'clearlogo': min(w*2//5, 255)}[preset]
        inset = 10 if preset == 'portrait' else 22
        height = h-2*inset if preset in ('portrait', 'clearlogo') else panel
        picture = (inset, (h-height)//2, panel, height)
        left, right = inset+panel+18, w-22
    elif preset == 'fanart':
        left = 34
    elif preset == 'informational':
        left = 40

    if strip:
        # Keep a single, quiet text column beside the primary and companion covers.
        pw, ph = poster_size(h)
        picture = (w-20-pw, (h-ph)//2, pw, ph)
        left, right = 28, picture[0]-strip*(pw+8)-20
    if wrapped and library_art:
        # A portrait-width rail rather than half a 1×1 face for a long name.
        # The saved artwork choice and its fit/crop treatment stay intact.
        leading = preset in ('portrait', 'compact', 'icon', 'clearlogo')
        pw = 62 if preset == 'compact' else 94
        ph = pw if preset in ('compact', 'icon', 'clearlogo') else h-24
        picture = (14 if leading else w-14-pw, (h-ph)//2, pw, ph)
        left, right = (28+pw, w-22) if leading else (22, picture[0]-14)
        ceiling = 10
    elif wrapped and icon:
        left, right, ceiling = 22, w-22, 10
    if progress:
        floor -= 14
    tw = right-left
    # Labels form a three-line type block. Keep metadata readable on 1×1
    # tiles and center small compositions on taller footprints.
    title_h, detail_h = 52, 40
    if preset in ('compact', 'progress', 'poster', 'portrait', 'informational'):
        title_h, detail_h = 48, 34
    if wrapped:
        title_h = 94
    section_h = 28 if wrapped else 32
    block = title_h + (detail_h if details else 0) + (section_h+2 if section else 0)
    if progress:
        # On short faces spend the top padding before overlapping the meter.
        ceiling = min(ceiling, h-20-block)
    if preset == 'card' and not progress and not wrapped:
        ty = floor-title_h-(detail_h if details else 11)
        sy = ceiling
    else:
        start = (max(ceiling, floor-block) if preset in ('fanart', 'showcase', 'poster-only') else
                 ceiling + max(0, (floor-ceiling-block)//2))
        sy, ty = start, start + (section_h+2 if section else 0)
    if wrapped and icon and not library_art:
        # Put shortcut glyphs in the eyebrow, never in the second title line.
        picture = (w-51, 9, 32, 32)
    section_w = min(tw, picture[0]-12-left) if icon and not library_art and picture[0] >= right-75 else tw
    title_w = section_w if ty < picture[1]+picture[3] and ty+title_h > picture[1] else tw
    # If media is explicitly enabled for a text preset, reserve its column.
    accent = (left-14, sy+6 if section else ty+8, 5, 22 if section else 34)
    if preset in ('minimal', 'icon') and not section:
        accent = (left, ty-9, 52, 5)
    if preset == 'typeset':
        accent = (12, 14, 5, h-28)
    return ((left, sy, section_w, section_h), picture, (left, ty, title_w, title_h),
            (left, ty+title_h, tw, detail_h), accent, (left, h-20, tw, 6))


def poster_size(h):
    height = min(h-32, 166)
    return height*2//3, height


def layered_caption(w, h, picture, two_lines):
    left, top, width = 28, layers.caption_top(h), w-56
    # Combine secondary text into one line. Short faces have a single title
    # line; tall faces can wrap without borrowing space from the image area.
    return ((left, top, width, 26), picture, (left, top+26, width, 84 if two_lines else 44),
            (left, top, width, 26), (left-14, top+30, 5, 29), (left, h-15, width, 6))


def title_width(text):
    """Approximate the shipped 36-unit bold font; Kodi does the final clipping."""
    return sum(0 if combining(c) else 37 if east_asian_width(c) in ('W', 'F') else
               11 if c in " .,:;!'ijlI|" else 31 if c in 'MWmw@' else
               24 if c.isupper() else 20 for c in text)


def title_lines(title, width):
    """At most one deliberate break. Prefer whole words; never shrink the font."""
    if title_width(title) <= width:
        return title
    words = title.split()
    if not words:
        return ''
    if title_width(words[0]) > width:
        # Unspaced scripts and very long first words still get a second line.
        used = 0
        for index, char in enumerate(title):
            used += title_width(char)
            if used > width and index:
                return title[:index] + '[CR]' + title[index:]
        return title
    if len(words) == 1:
        return words[0]
    split = 1
    while split+1 < len(words) and title_width(' '.join(words[:split+1])) <= width:
        split += 1
    return ' '.join(words[:split]) + '[CR]' + ' '.join(words[split:])


def header_controls(name, media):
    """Only the optional chrome is added to WindowXML, once, on the GUI pump."""
    import xbmcgui

    if name == 'pager':
        return [xbmcgui.ControlImage(1180, 92, 20, 6, str(media/'tessera-rule.png')),
                xbmcgui.ControlImage(1180, 92, 20, 6, str(media/'tessera-ink-mint.png'))]
    x, y, w, h = INFO_BOX
    return [xbmcgui.ControlImage(x, y, w, h, str(media/'tessera-shade.png')),
            xbmcgui.ControlLabel(x+18, y+1, w-36, 37, '', 'font25_title', 'FFF3F5F2'),
            xbmcgui.ControlLabel(x+18, y+38, w-36, 34, '', 'font12', 'FFBDCFD5')]


def rect(tile, density='standard'):
    """Map logical cells to a face (and hit target) within the fixed canvas."""
    gx, gy = GAPS[styles.normalize_density(density)]
    dx, dy = (GRID_W+gx)//SIZE, (GRID_H+gy)//SIZE
    return X + dx*tile.x, Y + dy*tile.y, dx*tile.width-gx, dy*tile.height-gy


class Flight:
    def __init__(self, start, end, now, duration=TRAVEL):
        self.start, self.end, self.since = start, end, now
        self.duration = duration

    def sample(self, now):
        t = min(1.0, max(0.0, (now - self.since) / self.duration))
        ease = t * t * (3.0 - 2.0 * t)
        return tuple(a + (b - a) * ease for a, b in zip(self.start, self.end))


class TileScene:
    def __init__(self, window, media, available, local_artwork=lambda _id: ''):
        self.window, self.media = window, media
        self.available = lru_cache(maxsize=64)(available)
        self.local_artwork = lru_cache(maxsize=64)(local_artwork)
        self.controls = {}
        self.properties = {}
        self.image_colors: dict[int, str] = {}
        self.geometry = {}
        self.sizes = {}
        self.faces = {}
        # On a second onInit the XML controls may have retained their flags.
        for id_ in getattr(window, '_tessera_hidden_titles', ()):
            self.control(child_ids(id_)[0]+3).setVisible(True)
        self.hidden_titles: set[int] = set()
        window._tessera_hidden_titles = self.hidden_titles
        self.rendered: dict[str, tuple[int, int]] = {}
        self.flights: dict[str, Flight] = {}
        self.front = None
        self.slots = {}
        self.page_id = None
        self.density = 'standard'
        self.focus_art = ''
        self.art_due = float('inf')
        self.art_layer = 'FocusArt'
        self.focused_background = None
        self.info_enabled = False
        self.info_text: tuple[str, str] | None = None

    def header_group(self, name, create):
        # WindowXML can deliver onInit again. Keep passive controls with the
        # window, not with a particular scene or a reusable tile slot.
        groups = getattr(self.window, '_tessera_header', None)
        if groups is None:
            if not create or not hasattr(self.window, 'addControls'):
                return ()
            self.window._tessera_header = groups = {}
        if name not in groups and create:
            controls = header_controls(name, self.media)
            self.window.addControls(controls)
            groups[name] = controls
        return groups.get(name, ())

    def page_indicator(self, label):
        # The controller owns the accessible "Page n of m" label. Underline
        # its current position without requiring another focusable control.
        words = label.split()
        index = count = 0
        if len(words) == 4 and words[1].isdecimal() and words[3].isdecimal():
            index, count = int(words[1]), int(words[3])
        show = 1 <= index <= count and 2 <= count <= 8
        controls = self.header_group('pager', show)
        if controls and show:
            track, marker = controls
            track.setWidth(count*24-4)
            marker.setPosition(1180+(index-1)*24, 92)
        for c in controls:
            c.setVisible(show)

    def info_panel(self, title='', detail=''):
        """After sync, supply passive page info; no arguments clears the strip.

        Enabled only when page.background['info_region'] is True, outside edit.
        Page/focus changes clear the prior text. Each argument is one literal line.
        """
        def line(value):
            if not self.info_enabled or not isinstance(value, str):
                return ''
            return ' '.join(value[:256].replace('[', '(').replace(']', ')').split())

        lines = (line(title), line(detail))
        if self.info_text == lines:
            return
        visible = any(lines)
        controls = self.header_group('info', visible)
        if controls:
            display = lines
            if lines[0] and not lines[1]:
                # Reuse the empty detail row for overflow at the existing font sizes.
                width = (INFO_BOX[2]-36)*36//25
                first, _, rest = title_lines(lines[0], width).partition('[CR]')
                display = (first, rest)
            for label, value in zip(controls[1:], display):
                label.setLabel(value)
            for control in controls:
                control.setVisible(visible)
        self.info_text = lines

    def prop(self, key, text):
        if self.properties.get(key) != text:
            self.window.setProperty('Tessera.' + key, text)
            self.properties[key] = text
            if key == 'PageNumber':
                self.page_indicator(text)

    def control(self, id_):
        if id_ not in self.controls:
            self.controls[id_] = self.window.getControl(id_)
        return self.controls[id_]

    def image_color(self, id_, color):
        if self.image_colors.get(id_) != color:
            # Color belongs to the XML image, even when a modal is active.
            cast('ControlImage', self.control(id_)).setColorDiffuse('0x' + color)
            self.image_colors[id_] = color

    def box(self, id_, x, y, w, h):
        old = self.geometry.get(id_)
        box = (x, y, w, h)
        if old != box:
            c = self.control(id_)
            if old is None or old[:2] != box[:2]:
                c.setPosition(x, y)
            if old is None or old[2] != w:
                c.setWidth(w)
            if old is None or old[3] != h:
                c.setHeight(h)
            self.geometry[id_] = box

    def pack(self, style):
        uri = style.get('pack')
        return uri if uri and self.available(uri) else ''

    def local(self, image_id):
        return self.local_artwork(image_id) if valid_id(image_id) else ''

    def background_image(self, style):
        return self.local(style.get('local_art')) or self.pack(style)

    def foreground(self, value):
        return (value if self.available(value) else '') if icon_path(value) else self.local(value)

    def invalidate_artwork(self):
        self.local_artwork.cache_clear()
        self.faces.clear()

    def invalidate_packs(self):
        """Call before the next sync on resume or a resource add-on change."""
        self.available.cache_clear()
        self.faces.clear()  # stationary faces and the shared front must resolve again

    def face(self, id_, prefix, tile, size, page, view, rows, empty, editing, posters=()):
        w, h = size
        wide_widget = tile.width > 1 and empty is not None
        first = rows[0] if rows and wide_widget else None
        spec = page.specs.get(tile.key, {})
        content = spec.get('content', {})
        spacer = content.get('kind') == 'spacer'
        # Focus hops and move-only syncs don't rewrite/recompute stationary faces.
        inputs = (tile.key, w, h, spec, page.defaults, page.background.get('scene'),
                  view, first, empty, posters, editing and (spacer or id_ == FRONT))
        if self.faces.get(id_) == inputs:
            return
        self.faces[id_] = inputs
        style = styles.resolve(page.background, page.defaults, spec.get('appearance', {}), content)
        catalog = BY_KEY.get(tile.key)
        title = catalog.label if catalog else view.title
        section = catalog.section if catalog else view.section
        cover = view.art if view else first.artwork if first else ''
        details = ' · '.join(filter(None, (first.title, first.detail))) if first else empty
        if view:
            details = view.detail
        metadata = style.get('metadata', True)
        details = (details or '') if metadata and (view or wide_widget) else ''
        source_glyph = {'favourite': 'favourites', 'favourites': 'favourites',
                        'video-addon': 'addons', 'smart-playlist': 'movies'}
        glyph_key = tile.key if catalog else source_glyph.get(content.get('kind'))
        glyph = str(self.media / f'tessera-{glyph_key}.png') if glyph_key else ''
        photo, icon, library_art = styles.artwork(style['art'], view, cover, glyph, self.background_image(style))
        base_texture = self.texture('card', style['theme'])
        percent, badge = styles.indicators(view, style)
        section = '  ·  '.join(filter(None, (section if metadata else '', badge)))
        preset = style['preset']
        caption_shelf = preset in ('poster-only', 'showcase')
        if caption_shelf:
            # These compositions may promote a cover onto the photo layer.
            # Never ask Kodi to resolve a remote texture for the promotion.
            photo = styles.local_image(photo) or (styles.local_image(icon) if library_art else '')
            if not photo and style['art'] == 'fanart':
                photo = styles.local_image(cover)
            icon, library_art = ('' if photo or library_art else icon), False
        # Resolve the assigned foreground after the preset composes its backdrop.
        # A missing custom icon falls through to the original auto composition.
        override = style.get('icon', 'auto')
        assigned = self.foreground(override)
        if override == 'hidden' or assigned:
            icon, library_art = assigned, False
        if id_ == FRONT and editing and not spacer:
            section = '  ·  '.join(filter(None, ('EDIT', section)))
        if spacer:
            title = 'Spacer' if editing else ''
            base_texture = base_texture if editing else ''
            section = details = photo = icon = ''
            percent = None
        opacity = style.get('background_opacity', 100)
        bare_poster = bool(preset == 'poster-only' and photo and opacity and id_ != FRONT and not metadata
                           and style.get('show_title') is not True)
        hide_title = not spacer and (bare_poster or style.get('show_title') is False)
        companions = ()
        if (posters and tile.width > 1 and not photo and not spacer and override != 'hidden' and not assigned
                and preset in ('card', 'progress', 'informational', 'portrait', 'poster')
                and style['art'] in ('cover', 'auto', 'native')):
            companions = styles.poster_strip(posters, icon)
            if companions and not library_art:
                icon, companions = companions[0], companions[1:]
                library_art = True
        clearlogo = getattr(view, 'clearlogo', '') if style['art'] == 'clearlogo' else ''
        adjustable = layers.foreground_applies(override, assigned, icon, library_art, clearlogo)
        picture = layers.foreground_box(style, w, h) if adjustable else None
        fit_photo = style.get('fit') == 'fit'
        crop_icon = (picture is None and library_art and
                     style.get('fit', 'crop' if preset in ('portrait', 'poster') else 'fit') == 'crop')
        accent = str(self.media / ('tessera-ink-'+style['accent']+'.png'))
        translucent = (preset == 'typeset' and not spacer and not photo and not icon and
                       'theme' not in spec.get('appearance', {}) and 'theme' not in page.defaults and
                       'theme' not in content)
        if id_ == FRONT and not spacer and not photo and style['theme'] == 'navy':
            base_texture = str(self.media/'tessera-focus.png')
        self.prop(prefix+'.Base', '' if translucent else base_texture)
        crop, fit = ('', photo) if fit_photo else (photo, '')
        if companions:
            crop, fit = (companions + ('',))[:2]
        self.prop(prefix+'.Photo', crop)
        self.prop(prefix+'.FitPhoto', fit)
        self.prop(prefix+'.Icon', '' if crop_icon else icon)
        self.prop(prefix+'.CropIcon', icon if crop_icon else '')
        base, extra = child_ids(id_)
        photo_color = layers.diffuse(opacity) if photo else layers.NEUTRAL
        icon_color = layers.foreground_diffuse(style) if adjustable else layers.NEUTRAL
        for control in (base+6, extra+1):
            self.image_color(control, photo_color)
        for control in (base+2, extra):
            self.image_color(control, icon_color)
        self.prop(prefix+'.Shade', self.shade(style['shade']) if (photo and opacity and not bare_poster or translucent) else '')
        self.prop(prefix+'.Ink', accent if not spacer and not bare_poster and (title or section) else '')
        self.prop(prefix+'.Meter', accent if percent else '')
        self.prop(prefix+'.Track', '1' if percent is not None else '')
        # Compute the title budget from the real composition, not character count.
        # For a wrapped 1×1 title, move the detail into the eyebrow for this face.
        if picture is not None:
            section = '  ·  '.join(filter(None, (section, details)))
            details = ''
            if h >= 240 and not bare_poster:
                title = title_lines(title, w-56)
            boxes = layered_caption(w, h, picture, '[CR]' in title and h >= 240)
        else:
            args = (preset, w, h, bool(icon), library_art)
            boxes = composition(*args, bool(section), bool(details), percent is not None, strip=len(companions))
            if tile.width == tile.height == 1 and not bare_poster and title_width(title) > boxes[2][2]:
                section = '  ·  '.join(filter(None, (section, details)))
                details = ''
                boxes = composition(*args, bool(section), False, percent is not None, wrapped=True)
                title = title_lines(title, boxes[2][2])
        # Keep the label text for the native hit target. Only the painted title
        # is hidden; metadata and focused information keep their normal inputs.
        self.prop(prefix+'.Title', title)
        self.prop(prefix+'.Section', section)
        self.prop(prefix+'.Preview', details)
        if id_ == FRONT:
            self.prop('Front.Rim', self.texture('outline', 'navy' if style['accent'] == 'mint' else style['accent']))
        self.reflow(id_, w, h, boxes, percent, len(companions), caption_shelf, hide_title, editing and id_ == FRONT)

    def reflow(self, id_, w, h, boxes, percent, companions, caption_shelf, hide_title, edit_rim):
        """Child work is confined to content/footprint changes. Flights only move groups."""
        base, extra = child_ids(id_)
        if hide_title != (id_ in self.hidden_titles):
            self.control(base+3).setVisible(not hide_title)
            if hide_title:
                self.hidden_titles.add(id_)
            else:
                self.hidden_titles.discard(id_)
        size = (w, h, boxes, percent, companions, caption_shelf, edit_rim)
        if self.sizes.get(id_) == size:
            return
        if self.sizes.get(id_, ())[:2] != (w, h):
            self.control(id_).setWidth(w)
            self.control(id_).setHeight(h)
        self.sizes[id_] = size
        self.box(base, 0, 0, w, h)
        for control, box in zip((base+1, base+2, base+3, base+5, extra+2, extra+3), boxes):
            self.box(control, *box)
        self.box(extra, *boxes[1])
        top = max(0, boxes[0][1]-8) if caption_shelf else 0
        self.box(base+7, 0, top, w, h-top)
        x, y, pw, ph = boxes[1]
        for i, ctrl in enumerate((base+6, extra+1), 1):
            box = (x-i*(pw+8), y, pw, ph) if i <= companions else (0, 0, w, h)
            self.box(ctrl, *box)
        x, y, width, height = boxes[-1]
        self.box(extra+4, x, y, max(1, round(width*(percent or 0)/100)), height)
        if id_ == FRONT:
            self.box(base+4, 0, 0, w, h)
            # Leave room for the independent gold carry/preview rim.
            edge = 8 if edit_rim else 0
            self.box(base+8, edge, edge, w-2*edge, h-2*edge)

    def position(self, key, point):
        xy = round(point[0]), round(point[1])
        if xy != self.rendered.get(key):
            self.control(FACE + self.slots[key]).setPosition(*xy)
            if key == self.front:
                self.control(FRONT).setPosition(*xy)
            self.rendered[key] = xy

    def texture(self, layer, theme):
        return str(self.media / ('tessera-'+layer+('' if theme == 'navy' else '-'+theme)+'.png'))

    def shade(self, strength):
        if strength == 'none':
            return ''
        return str(self.media / ('tessera-shade-soft.png' if strength == 'soft' else 'tessera-shade.png'))

    def backdrop(self, background, view, now, changed, reduced, background_art=''):
        style = styles.background_style(background)
        scene = style.get('scene')
        if 'theme' in background or scene in (None, 'classic'):
            texture = self.texture('back', style['theme'])
        elif scene == 'plain':
            texture = str(self.media/'tessera-rule.png')
        else:
            texture = self.texture('scene', scene)
        self.prop('Background', texture)
        # Keep the installed resource *under* the focus layer: even a stale or
        # undecodable local metadata image can never black out the fallback.
        local = self.local(style.get('local_art'))
        installed_pack = self.pack(style)
        self.prop('Backdrop', local or installed_pack)
        self.prop('BackdropShade', self.shade(style['shade']))
        focused = style['mode'] == 'focused'
        layer = 'FocusStill' if reduced else 'FocusArt'
        if changed or focused != self.focused_background or layer != self.art_layer:
            self.focus_art, self.art_due = '', float('inf')
            self.prop('FocusArt' if reduced else 'FocusStill', '')
            if focused:
                self.prop(layer, '')
            self.art_layer, self.focused_background = layer, focused
        if focused:
            candidate = styles.local_fanart(view)
            if candidate != self.focus_art:
                self.focus_art = candidate
                self.art_due = now + FOCUS_DELAY
        else:
            if style['mode'] == 'rotating' and not installed_pack:
                background_art = ''
            self.prop(layer, styles.local_image(background_art))

    def settle_backdrop(self, now):
        if now >= self.art_due:
            self.prop(self.art_layer, self.focus_art)
            self.art_due = float('inf')

    def sync(self, page, front, views, widgets, empty_messages, now, slide=1, editing=False, *,
             posters=None, background_art=''):
        """Optional posters maps tile keys to lists/tuples of local cover URIs.

        Wide cover-based faces use up to two companions beside their primary
        cover. A background image or an art mask takes precedence. Omitting
        the mapping on a subsequent sync restores the original composition.

        On static pages, background_art is one caller-selected local URI (e.g.
        a rotating pack member or now-playing still). Supply it on each sync;
        empty/ineligible art reveals the configured pack or theme underneath.
        The caller owns selection and cadence. Focused pages use focus art.
        """
        state = page.grid
        changed = self.page_id is not None and self.page_id != page.id
        self.page_id = page.id
        density = styles.normalize_density(page.background.get('density'))
        density_changed = self.density != density
        self.density = density
        if changed:
            self.invalidate_packs()
            self.invalidate_artwork()
        self.info_enabled = page.background.get('info_region', False) is True and not editing
        if changed or front != self.front or self.info_text is None or not self.info_enabled:
            self.info_panel()
        self.backdrop(page.background, views.get(front), now, changed, state.reduced_motion, background_art)
        if changed:
            self.slots.clear()
            self.flights.clear()
            self.rendered.clear()
            self.front = None
        for key in tuple(self.slots):
            if state.tile(key) is None:
                del self.slots[key]
                self.flights.pop(key, None)
                self.rendered.pop(key, None)
        free = iter(sorted(set(range(SLOTS)) - set(self.slots.values())))
        for tile in state.tiles:
            if tile.key not in self.slots:
                self.slots[tile.key] = next(free)
        occupied = set(self.slots.values())
        for i in range(SLOTS):
            if i not in occupied:
                self.prop(f'Face{i}.Present', '')
        front_args = None
        for tile in state.tiles:
            key = tile.key
            i = self.slots[key]
            prefix = f'Face{i}'
            x, y, w, h = rect(tile, density)
            end = (x, y)
            self.box(FIRST+i, x, y, w, h)
            candidates = posters.get(key, ()) if posters and tile.width > 1 else ()
            supplied = tuple(candidates[:8]) if isinstance(candidates, (list, tuple)) else ()
            args = (tile, (w, h), page, views.get(key), widgets.get(key), empty_messages.get(key), editing, supplied)
            self.face(FACE+i, prefix, *args)
            if key == front:
                front_args = args
            flight = self.flights.get(key)
            if changed and not state.reduced_motion:
                start = (x + slide * 1920, y)
                self.position(key, start)
                self.flights[key] = Flight(start, end, now, PAGE_TRAVEL)
            elif density_changed or state.reduced_motion or key not in self.rendered:
                self.flights.pop(key, None)
                self.position(key, end)
            elif flight is None or flight.end != end:
                start = flight.sample(now) if flight else self.rendered[key]
                if start != end:
                    self.flights[key] = Flight(start, end, now)
                else:
                    self.flights.pop(key, None)
                    self.position(key, end)
            self.prop(prefix+'.Present', '1')
        if front_args is not None:
            self.face(FRONT, 'Front', *front_args)
            if front != self.front:
                self.control(FRONT).setPosition(*self.rendered[front])
        self.front = front
        self.prop('Front', '' if front is None else str(self.slots[front]))

    def frame(self, now):
        for key, flight in tuple(self.flights.items()):
            if now >= flight.since + flight.duration:
                self.position(key, flight.end)
                del self.flights[key]
            else:
                self.position(key, flight.sample(now))
