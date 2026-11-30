"""Page navigation and reversible whole-book edits. No Kodi or filesystem calls."""

from __future__ import annotations

from collections import deque
from copy import deepcopy
from dataclasses import dataclass, field, replace
from uuid import uuid4

from .grid import SIZE, EditResult, Grid, GridState, Tile, focus
from .layout import BY_KEY
from .templates import TEMPLATES

MAX_PAGES = 8
THEMES = ('navy', 'plum', 'teal', 'amber', 'slate')
ACTIONS = ('info', 'play', 'resume', 'browse', 'none')


def instance_id():
    return 'tile-' + uuid4().hex


@dataclass(frozen=True)
class Page:
    id: str
    name: str
    grid: GridState
    specs: dict = field(default_factory=dict)
    background: dict = field(default_factory=dict)
    defaults: dict = field(default_factory=dict)
    focus: str | None = None

    def navigable(self, editing=False):
        if editing:
            return self.grid
        return replace(self.grid, tiles=tuple(t for t in self.grid.tiles
                       if self.specs.get(t.key, {}).get('action') != 'none'))


@dataclass(frozen=True)
class Book:
    pages: tuple[Page, ...]
    active: str
    wrap: bool = False

    @classmethod
    def from_grid(cls, grid):
        return cls((Page('home', 'Home', grid),), 'home')

    @property
    def page(self):
        return next(p for p in self.pages if p.id == self.active)

    def update(self, *pages):
        changed = {p.id: p for p in pages}
        return replace(self, pages=tuple(changed.get(p.id, p) for p in self.pages))

    def neighbour(self, direction):
        index = self.pages.index(self.page) + (1 if direction == 'right' else -1)
        if self.wrap and len(self.pages) > 1:
            index %= len(self.pages)
        return self.pages[index] if 0 <= index < len(self.pages) else None


def entry(grid, direction, row):
    """Prefer a rectangle touching the arrival edge, then closest to the source row."""
    def score(t):
        edge = t.x if direction == 'right' else SIZE - t.x - t.width
        return edge, max(t.y-row, row-(t.y+t.height-1), 0), t.y, t.x
    tile = min(grid.tiles, key=score, default=None)
    return tile.key if tile else None


class Canvas:
    def __init__(self, book):
        self.saved = self.book = book
        self.pending = False
        self.held = None
        self.history: deque[Book] = deque(maxlen=32)

    @property
    def page(self):
        return self.book.page

    @property
    def preview(self):
        return self.page.grid

    @property
    def committed(self):
        return self.saved.page.grid

    def stage(self, book):
        self.book, self.pending = book, True
        return EditResult(True)

    def remember(self, key):
        if self.page.focus != key:
            self.book = self.book.update(replace(self.page, focus=key))
            if not self.pending:
                self.saved = self.book

    def navigate(self, key, direction, editing=False):
        if self.pending:
            return None
        grid = self.page.navigable(editing)
        dest = focus(grid, key, direction)
        if dest or direction not in ('left', 'right'):
            return dest
        page = self.book.neighbour(direction)
        if page is None:
            return None
        source = grid.tile(key)
        self.remember(key)
        self.saved = self.book = replace(self.book, active=page.id)
        grid = page.navigable(editing)
        return page.focus if grid.tile(page.focus) else entry(grid, direction, source.y if source else 0)

    def grid_edit(self, method, *args, specs=None, **kwargs):
        """Apply a single existing grid proposal, pruning specs for removed tiles."""
        g = Grid(self.preview)
        result = getattr(g, method)(*args, **kwargs)
        if not result:
            return result
        specs = self.page.specs if specs is None else specs
        return self.update_page(grid=g.preview, specs={t.key: specs[t.key] for t in g.preview.tiles
                                                       if t.key in specs})

    def update_page(self, **changes):
        p = replace(self.page, **changes)
        if p.grid.tile(p.focus) is None:
            p = replace(p, focus=None)
        return self.stage(self.book.update(p))

    def duplicate_tile(self, key):
        tile = self.preview.tile(key)
        if tile is None or key in BY_KEY:
            return EditResult(False, 'Choose a custom tile to duplicate.'), None
        new_key = instance_id()
        specs = {**self.page.specs, new_key: deepcopy(self.page.specs[key])}
        result = self.grid_edit('add', new_key, tile.width, tile.height, specs=specs)
        return result, new_key if result else None

    def duplicate_page(self, origin=None, name=None):
        if len(self.book.pages) >= MAX_PAGES:
            return EditResult(False, 'The canvas already has eight pages.')
        origin = self.page if origin is None else origin
        if origin not in self.book.pages:
            return EditResult(False, 'Choose an existing page.')
        keys = {tile.key: instance_id() if tile.key not in BY_KEY else tile.key
                for tile in origin.grid.tiles}
        grid = replace(origin.grid, tiles=tuple(replace(tile, key=keys[tile.key])
                                               for tile in origin.grid.tiles))
        clone = replace(origin, id='page-' + uuid4().hex, name=name or origin.name[:59] + ' copy',
                        grid=grid, specs={keys[key]: deepcopy(spec) for key, spec in origin.specs.items()},
                        focus=keys.get(origin.focus) if origin.focus else None,
                        background=dict(origin.background), defaults=dict(origin.defaults))
        index = self.book.pages.index(origin) + 1
        pages = self.book.pages[:index] + (clone,) + self.book.pages[index:]
        return self.stage(replace(self.book, pages=pages, active=clone.id))

    def set_motion(self, enabled):
        return self.stage(self.book.update(*(replace(p, grid=replace(p.grid, reduced_motion=enabled))
                                             for p in self.book.pages)))

    def pickup(self, key):
        if self.pending or self.preview.tile(key) is None:
            return EditResult(False, 'Choose a tile first.')
        self.remember(key)
        self.held = key
        return self.stage(self.book)

    def move(self, direction):
        g = Grid(self.preview)
        if self.held is None or not g.pickup(self.held):
            return EditResult(False, 'Choose a tile first.')
        result = g.move(direction)
        if result:
            return self.update_page(grid=g.preview)
        tile = self.preview.tile(self.held)
        at_edge = (direction == 'left' and tile.x == 0 or
                   direction == 'right' and tile.x + tile.width == SIZE)
        dest = self.book.neighbour(direction) if at_edge else None
        if dest is None:
            return result
        if dest.grid.tile(tile.key):
            return EditResult(False, 'This tile is already on the next page.')
        # Search only the entry edge. Never move or squeeze a destination tile.
        x = 0 if direction == 'right' else SIZE-tile.width
        for y in sorted(range(SIZE+1-tile.height), key=lambda n: (abs(n-tile.y), n)):
            try:
                grid = replace(dest.grid, tiles=dest.grid.tiles + (replace(tile, x=x, y=y),))
            except ValueError:
                continue
            specs = dict(self.page.specs)
            dest_specs = dict(dest.specs)
            if tile.key in specs:
                dest_specs[tile.key] = specs.pop(tile.key)
            origin = replace(self.page, grid=replace(self.preview, tiles=tuple(t for t in self.preview.tiles
                                                                               if t.key != tile.key)),
                             specs=specs, focus=None if self.page.focus == tile.key else self.page.focus)
            arriving = replace(dest, grid=grid, specs=dest_specs, focus=tile.key)
            return self.stage(replace(self.book.update(origin, arriving), active=dest.id))
        return EditResult(False, 'No space on the next page’s entry edge.')

    def add_page(self, name, sample=False, *, template=None):
        if len(self.book.pages) >= MAX_PAGES:
            return EditResult(False, 'The canvas already has eight pages.')
        motion = self.preview.reduced_motion
        if template is not None:
            shape = TEMPLATES.get(template)
            if shape is None:
                return EditResult(False, 'Choose a known page template.')
            widgets = {key: {'content': {'kind': 'shortcut', 'key': key},
                             'action': 'browse', 'appearance': {'preset': 'card'}}
                       for key in ('recently-added', 'continue-watching')
                       if any(tile.key == key and tile.width > 1 for tile in shape.tiles)}
            page = Page('page-'+uuid4().hex, name, GridState(shape.tiles, motion),
                        specs=widgets, background={'scene': shape.scene})
        elif sample:
            clock = instance_id()
            page = Page('page-'+uuid4().hex, name, GridState((Tile(clock, 0, 0, 2), Tile('music', 0, 1),
                                                               Tile('pictures', 1, 1)), motion),
                        {clock: {'content': {'kind': 'clock'}, 'appearance': {}, 'action': 'none'}},
                        background={'theme': 'teal'})
        else:
            page = Page('page-'+uuid4().hex, name, GridState((), motion))
        return self.stage(replace(self.book, pages=self.book.pages+(page,), active=page.id))

    def reorder(self, index):
        pages = list(self.book.pages)
        if not 0 <= index < len(pages):
            return EditResult(False, 'Choose a page position.')
        pages.remove(self.page)
        pages.insert(index, self.page)
        return self.stage(replace(self.book, pages=tuple(pages)))

    def remove_page(self):
        pages = tuple(p for p in self.book.pages if p.id != self.book.active)
        if not pages:
            return EditResult(False, 'Keep at least one page.')
        index = min(self.book.pages.index(self.page), len(pages)-1)
        return self.stage(replace(self.book, pages=pages, active=pages[index].id))

    def commit(self, save):
        if not self.pending:
            return False
        save(self.book)
        if self.saved != self.book:
            self.history.append(self.saved)
        self.saved = self.book
        self.cancel()
        return True

    def cancel(self):
        self.book, self.pending, self.held = self.saved, False, None
        return self.page.focus

    def undo(self, save):
        if self.pending or not self.history:
            return False
        save(self.history[-1])
        self.saved = self.book = self.history.pop()
        return True
