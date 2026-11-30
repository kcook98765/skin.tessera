"""Stable Mosaic tile faces, native hit rectangles and the 180 ms position tween."""

from __future__ import annotations

from functools import lru_cache

from . import styles
from .layout import BY_KEY
from .grid import SIZE

KEYS = tuple(BY_KEY)
FIRST, FACE, FRONT = 300, 500, 520
SLOTS = SIZE * SIZE
EDIT, REDUCE, RESIZE, TILE_MENU, CANVAS_MENU, UNDO, PROXY = range(210, 217)
TOOLS = (EDIT, RESIZE, TILE_MENU, CANVAS_MENU, UNDO, REDUCE)
X, Y, W, H, DX, DY = 96, 222, 417, 158, 437, 174
TRAVEL = 0.180
PAGE_TRAVEL = 0.250
FOCUS_DELAY = 0.160


def child_ids(group):
    # Preserve the original ten IDs per face; the second bank is passive too.
    slot = group - FACE
    return 1000 + slot*10, 2000 + slot*10


def composition(preset, w, h, icon, library_art, section, details, progress):
    """Reflow inside the footprint. Return section, artwork, title, detail, accent and track."""
    left, right = 28, w-28
    picture = (w-75, 17, 48, 48)
    if library_art:
        picture = (w-139, 13, 115, min(h-26, 220))
        right = w-155
    ceiling, floor = 12, h-15
    if preset == 'poster' and icon:
        if h > H and w == W:  # a tall poster with a separate caption shelf
            shelf = h-134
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

    if progress:
        floor -= 14
    tw = right-left
    # Labels form a three-line type block. Keep metadata readable on 1×1
    # tiles and center small compositions on taller footprints.
    title_h, detail_h = 52, 40
    if preset in ('compact', 'progress', 'poster', 'portrait', 'informational'):
        title_h, detail_h = 48, 34
    block = title_h + (detail_h if details else 0) + (32 if section else 0)
    if preset == 'card' and not progress:
        ty = floor-title_h-(detail_h if details else 11)
        sy = ceiling
    else:
        start = (max(ceiling, floor-block) if preset == 'fanart' else
                 ceiling + max(0, (floor-ceiling-block)//2))
        sy, ty = start, start + (32 if section else 0)
    section_w = min(tw, w-90-left) if icon and picture[0] == w-75 else tw
    title_w = section_w if icon and picture[0] == w-75 and ty < picture[1]+picture[3] else tw
    # If media is explicitly enabled for a text preset, reserve its column.
    accent = (left-14, sy+6 if section else ty+8, 5, 22 if section else 34)
    if preset in ('minimal', 'icon') and not section:
        accent = (left, ty-9, 52, 5)
    return ((left, sy, section_w, 32), picture, (left, ty, title_w, title_h),
            (left, ty+title_h, tw, detail_h), accent, (left, h-20, tw, 6))


def rect(tile):
    return X + DX*tile.x, Y + DY*tile.y, W + DX*(tile.width-1), H + DY*(tile.height-1)


class Flight:
    def __init__(self, start, end, now, duration=TRAVEL):
        self.start, self.end, self.since = start, end, now
        self.duration = duration

    def sample(self, now):
        t = min(1.0, max(0.0, (now - self.since) / self.duration))
        ease = t * t * (3.0 - 2.0 * t)
        return tuple(a + (b - a) * ease for a, b in zip(self.start, self.end))


class TileScene:
    def __init__(self, window, media, available):
        self.window, self.media = window, media
        self.available = lru_cache(maxsize=64)(available)
        self.controls = {}
        self.properties = {}
        self.geometry = {}
        self.sizes = {}
        self.faces = {}
        self.rendered: dict[str, tuple[int, int]] = {}
        self.flights: dict[str, Flight] = {}
        self.front = None
        self.slots = {}
        self.page_id = None
        self.focus_art = ''
        self.art_due = float('inf')
        self.art_layer = 'FocusArt'

    def prop(self, key, text):
        if self.properties.get(key) != text:
            self.window.setProperty('Mosaic.' + key, text)
            self.properties[key] = text

    def control(self, id_):
        if id_ not in self.controls:
            self.controls[id_] = self.window.getControl(id_)
        return self.controls[id_]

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

    def face(self, id_, prefix, tile, page, view, rows, empty, editing):
        _, _, w, h = rect(tile)
        wide_widget = tile.width > 1 and empty is not None
        first = rows[0] if rows and wide_widget else None
        spec = page.specs.get(tile.key, {})
        content = spec.get('content', {})
        spacer = content.get('kind') == 'spacer'
        # Focus hops and move-only syncs don't rewrite/recompute stationary faces.
        inputs = (tile.key, w, h, spec, page.defaults, page.background.get('scene'),
                  view, first, empty, editing and spacer)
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
        glyph = str(self.media / ('mosaic-' + tile.key + '.png')) if catalog else ''
        photo, icon, library_art = styles.artwork(style['art'], view, cover, glyph, self.pack(style))
        base_texture = self.texture('card', style['theme'])
        percent, badge = styles.indicators(view, style)
        section = '  ·  '.join(filter(None, (section if metadata else '', badge)))
        preset = style['preset']
        if spacer:
            title = 'Spacer' if editing else ''
            base_texture = base_texture if editing else ''
            section = details = photo = icon = ''
            percent = None
        fit_photo = style.get('fit') == 'fit'
        crop_icon = library_art and style.get('fit', 'crop' if preset in ('portrait', 'poster') else 'fit') == 'crop'
        accent = str(self.media / ('mosaic-ink-'+style['accent']+'.png'))
        self.prop(prefix+'.Base', base_texture)
        self.prop(prefix+'.Photo', '' if fit_photo else photo)
        self.prop(prefix+'.FitPhoto', photo if fit_photo else '')
        self.prop(prefix+'.Icon', '' if crop_icon else icon)
        self.prop(prefix+'.CropIcon', icon if crop_icon else '')
        self.prop(prefix+'.Shade', self.shade(style['shade']) if photo else '')
        self.prop(prefix+'.Ink', accent if not spacer and (title or section) else '')
        self.prop(prefix+'.Meter', accent if percent else '')
        self.prop(prefix+'.Track', '1' if percent is not None else '')
        self.prop(prefix+'.Title', title)
        self.prop(prefix+'.Section', section)
        self.prop(prefix+'.Preview', details)
        if id_ == FRONT:
            self.prop('Front.Rim', self.texture('outline', 'navy' if style['accent'] == 'mint' else style['accent']))
        # Reflow children only on footprint/content changes. Motion frames only move groups.
        base, extra = child_ids(id_)
        size = (w, h, preset, bool(icon), library_art, bool(section), bool(details), percent)
        if self.sizes.get(id_) != size:
            if self.sizes.get(id_, ())[:2] != (w, h):
                self.control(id_).setWidth(w)
                self.control(id_).setHeight(h)
            self.sizes[id_] = size
            for control in (base, base+6, base+7, extra+1):
                self.box(control, 0, 0, w, h)
            boxes = composition(preset, w, h, bool(icon), library_art, bool(section), bool(details), percent is not None)
            for control, box in zip((base+1, base+2, base+3, base+5, extra+2, extra+3), boxes):
                self.box(control, *box)
            self.box(extra, *boxes[1])
            x, y, width, height = boxes[-1]
            self.box(extra+4, x, y, max(1, round(width*(percent or 0)/100)), height)
            if id_ == FRONT:
                self.box(base+4, 0, 0, w, h)
                self.box(base+8, 0, 0, w, h)

    def position(self, key, point):
        xy = round(point[0]), round(point[1])
        if xy != self.rendered.get(key):
            self.control(FACE + self.slots[key]).setPosition(*xy)
            if key == self.front:
                self.control(FRONT).setPosition(*xy)
            self.rendered[key] = xy

    def texture(self, layer, theme):
        return str(self.media / ('mosaic-'+layer+('' if theme == 'navy' else '-'+theme)+'.png'))

    def shade(self, strength):
        if strength == 'none':
            return ''
        return str(self.media / ('mosaic-shade-soft.png' if strength == 'soft' else 'mosaic-shade.png'))

    def backdrop(self, background, view, now, changed, reduced):
        style = styles.background_style(background)
        scene = style.get('scene')
        texture = (self.texture('scene', scene) if scene and scene != 'classic' and 'theme' not in background
                   else self.texture('back', style['theme']))
        self.prop('Background', texture)
        # Keep the installed resource *under* the focus layer: even a stale or
        # undecodable local metadata image can never black out the fallback.
        self.prop('Backdrop', self.pack(style))
        self.prop('BackdropShade', self.shade(style['shade']))
        focused = style['mode'] == 'focused'
        layer = 'FocusStill' if reduced else 'FocusArt'
        if changed or not focused or layer != self.art_layer:
            self.focus_art, self.art_due = '', float('inf')
            self.prop(self.art_layer, '')
            self.art_layer = layer
        if focused:
            candidate = styles.local_fanart(view)
            if candidate != self.focus_art:
                self.focus_art = candidate
                self.art_due = now + FOCUS_DELAY

    def settle_backdrop(self, now):
        if now >= self.art_due:
            self.prop(self.art_layer, self.focus_art)
            self.art_due = float('inf')

    def sync(self, page, front, views, widgets, empty_messages, now, slide=1, editing=False):
        state = page.grid
        changed = self.page_id is not None and self.page_id != page.id
        self.page_id = page.id
        if changed:
            self.available.cache_clear()
            self.faces.clear()
        self.backdrop(page.background, views.get(front), now, changed, state.reduced_motion)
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
        for tile in state.tiles:
            key = tile.key
            i = self.slots[key]
            prefix = f'Face{i}'
            x, y, w, h = rect(tile)
            end = (x, y)
            self.box(FIRST+i, x, y, w, h)
            self.face(FACE+i, prefix, tile, page, views.get(key), widgets.get(key), empty_messages.get(key), editing)
            flight = self.flights.get(key)
            if changed and not state.reduced_motion:
                start = (x + slide * 1920, y)
                self.position(key, start)
                self.flights[key] = Flight(start, end, now, PAGE_TRAVEL)
            elif state.reduced_motion or key not in self.rendered:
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
        if front is not None:
            self.face(FRONT, 'Front', state.tile(front), page, views.get(front), widgets.get(front), empty_messages.get(front), editing)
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
