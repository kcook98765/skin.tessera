"""Stable Mosaic tile faces, native hit rectangles and the 180 ms position tween."""

from __future__ import annotations

from .layout import BY_KEY

KEYS = tuple(BY_KEY)
FIRST, FACE, FRONT = 300, 500, 520
EDIT, REDUCE, RESIZE, ADD, REMOVE, UNDO, ARRANGE, PRESETS_BUTTON = range(210, 218)
TOOLS = (EDIT, RESIZE, ADD, REMOVE, UNDO, ARRANGE, PRESETS_BUTTON, REDUCE)
X, Y, W, H, DX, DY = 96, 222, 417, 158, 437, 174
TRAVEL = 0.180


def rect(tile):
    return X + DX*tile.x, Y + DY*tile.y, W + DX*(tile.width-1), H + DY*(tile.height-1)


class Flight:
    def __init__(self, start, end, now):
        self.start, self.end, self.since = start, end, now

    def sample(self, now):
        t = min(1.0, max(0.0, (now - self.since) / TRAVEL))
        ease = t * t * (3.0 - 2.0 * t)
        return tuple(a + (b - a) * ease for a, b in zip(self.start, self.end))


class TileScene:
    def __init__(self, window, media):
        self.window, self.media = window, media
        self.controls = {}
        self.properties = {}
        self.geometry = {}
        self.sizes = {}
        self.rendered: dict[str, tuple[int, int]] = {}
        self.flights: dict[str, Flight] = {}
        self.front = None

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

    def face(self, id_, prefix, tile, rows, empty):
        _, _, w, h = rect(tile)
        wide_widget = tile.width > 1 and empty is not None
        first = rows[0] if rows and wide_widget else None
        art = first.artwork if first else ''
        details = ' · '.join(filter(None, (first.title, first.detail))) if first else empty
        self.prop(prefix+'.Icon', art or str(self.media / ('mosaic-' + tile.key + '.png')))
        self.prop(prefix+'.Title', BY_KEY[tile.key].label)
        self.prop(prefix+'.Section', BY_KEY[tile.key].section)
        self.prop(prefix+'.Preview', (details or '') if wide_widget else '')
        # Reflow children only on footprint/content changes. Motion frames only move groups.
        base = 1000 + (id_ - FACE)*10
        size = (w, h, wide_widget, bool(art))
        if self.sizes.get(id_) != size:
            self.control(id_).setWidth(w)
            self.control(id_).setHeight(h)
            self.sizes[id_] = size
            self.box(base, 0, 0, w, h)
            self.box(base+1, 28, 12, w-125, 32)
            if art:
                self.box(base+2, w-139, 13, 115, min(h-26, 220))
            else:
                self.box(base+2, w-75, 17, 48, 48)
            text_w = w-(183 if art else 56)
            self.box(base+3, 28, h-(107 if wide_widget else 78), text_w, 52)
            self.box(base+5, 28, h-55, text_w, 40)
            if id_ == FRONT:
                self.box(base+4, 0, 0, w, h)

    def position(self, key, point):
        xy = round(point[0]), round(point[1])
        if xy != self.rendered.get(key):
            self.control(FACE + KEYS.index(key)).setPosition(*xy)
            if key == self.front:
                self.control(FRONT).setPosition(*xy)
            self.rendered[key] = xy

    def sync(self, state, front, widgets, empty_messages, now):
        for i, key in enumerate(KEYS):
            tile = state.tile(key)
            prefix = f'Face{i}'
            if tile is None:
                self.prop(prefix+'.Present', '')
                self.rendered.pop(key, None)
                self.flights.pop(key, None)
                continue
            x, y, w, h = rect(tile)
            end = (x, y)
            self.box(FIRST+i, x, y, w, h)
            self.face(FACE+i, prefix, tile, widgets.get(key), empty_messages.get(key))
            flight = self.flights.get(key)
            if state.reduced_motion or key not in self.rendered:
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
            self.face(FRONT, 'Front', state.tile(front), widgets.get(front), empty_messages.get(front))
            if front != self.front:
                self.control(FRONT).setPosition(*self.rendered[front])
        self.front = front
        self.prop('Front', '' if front is None else str(KEYS.index(front)))

    def frame(self, now):
        for key, flight in tuple(self.flights.items()):
            if now >= flight.since + TRAVEL:
                self.position(key, flight.end)
                del self.flights[key]
            else:
                self.position(key, flight.sample(now))
