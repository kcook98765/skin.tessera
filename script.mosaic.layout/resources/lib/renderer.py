"""Stable Mosaic tile faces, native hit rectangles and the 180 ms position tween."""

from __future__ import annotations

from functools import lru_cache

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
        self.rendered: dict[str, tuple[int, int]] = {}
        self.flights: dict[str, Flight] = {}
        self.front = None
        self.slots = {}
        self.page_id = None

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
        overrides = spec.get('appearance', {})
        style = {**page.defaults, **overrides}
        if 'theme' in overrides and 'pack' not in overrides:
            style.pop('pack', None)  # an explicit tile color replaces its inherited texture
        catalog = BY_KEY.get(tile.key)
        title = catalog.label if catalog else view.title
        section = catalog.section if catalog else view.section
        art = view.art if view else first.artwork if first else ''
        details = ' · '.join(filter(None, (first.title, first.detail))) if first else empty
        if view:
            details = view.detail
        metadata = style.get('metadata', True)
        details = (details or '') if metadata and (view or wide_widget) else ''
        mode = style.get('art', 'auto')
        if mode == 'none':
            art = ''
        elif mode == 'clearlogo':
            art = getattr(view, 'clearlogo', '') or art
        photo = self.pack(style) or ((getattr(view, 'fanart', '') or art) if mode == 'fanart' else '')
        if mode == 'fanart':
            art = ''
        content = spec.get('content', {})
        theme = style.get('theme', content.get('theme', 'navy'))
        base_texture = self.texture('card', theme)
        if content.get('kind') == 'spacer':
            title = 'Spacer' if editing else ''
            base_texture, photo = (base_texture if editing else ''), ''
        self.prop(prefix+'.Base', base_texture)
        self.prop(prefix+'.Photo', photo or '')
        icon = str(self.media / ('mosaic-' + tile.key + '.png')) if catalog and mode != 'none' else ''
        self.prop(prefix+'.Icon', art or icon)
        self.prop(prefix+'.Title', title)
        self.prop(prefix+'.Section', section if metadata else '')
        self.prop(prefix+'.Preview', details)
        # Reflow children only on footprint/content changes. Motion frames only move groups.
        base = 1000 + (id_ - FACE)*10
        size = (w, h, bool(details), bool(art))
        if self.sizes.get(id_) != size:
            self.control(id_).setWidth(w)
            self.control(id_).setHeight(h)
            self.sizes[id_] = size
            self.box(base, 0, 0, w, h)
            for offset in (6, 7):
                self.box(base+offset, 0, 0, w, h)
            self.box(base+1, 28, 12, w-125, 32)
            if art:
                self.box(base+2, w-139, 13, 115, min(h-26, 220))
            else:
                self.box(base+2, w-75, 17, 48, 48)
            text_w = w-(183 if art else 56)
            self.box(base+3, 28, h-(107 if details else 78), text_w, 52)
            self.box(base+5, 28, h-55, text_w, 40)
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

    def sync(self, page, front, views, widgets, empty_messages, now, slide=1, editing=False):
        state = page.grid
        changed = self.page_id is not None and self.page_id != page.id
        self.page_id = page.id
        if changed:
            self.available.cache_clear()
        self.prop('Background', self.texture('back', page.background.get('theme', 'navy')))
        self.prop('Backdrop', self.pack(page.background))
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
