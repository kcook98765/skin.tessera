"""Preview additions against an immutable Book. Only run_add talks to the store."""

from copy import deepcopy
from dataclasses import replace
from itertools import islice
from typing import NamedTuple
from uuid import uuid4

from .canvas import Book, MAX_PAGES, Page, instance_id
from .canvasstore import MAX_BYTES, NAMED, SOURCE_KINDS, reference, text
from .grid import Grid, GridState, SIZE

PRESETS = ('card', 'poster', 'fanart', 'portrait', 'minimal', 'compact', 'progress')
MEMBER_KINDS = {'actor': ('movie', 'tvshow', 'episode'), 'set': ('movie',), 'tvshow': ('episode',),
                'genre': ('movie', 'tvshow')}
MEMBER_LIMIT = 6


class AddError(ValueError):
    """An explanation safe to display in a dialog."""


class Duplicate(AddError):
    pass


class Preview(NamedTuple):
    book: Book
    page_id: str
    tile_ids: tuple[str, ...]


def same_content(a, b):
    if a['kind'] != b['kind']:
        return False
    if a['kind'] == 'season' and a['season'] != b['season']:
        return False  # the provider IDs on season references belong to the show
    left, right = a.get('unique', {}), b.get('unique', {})
    common = left.keys() & right.keys()
    if common:
        return all(left[k] == right[k] for k in common)

    def identity(ref):
        return {k: v.casefold() if isinstance(v, str) else v for k, v in ref.items()
                if k != 'unique' and not (k == 'episode' and ref['kind'] == 'tvshow')}
    return identity(a) == identity(b)


def _new_page(book, name):
    if len(book.pages) >= MAX_PAGES:
        raise AddError('The canvas already has eight pages.')
    if not text(name, 64):
        raise AddError('Use a page name of up to 64 printable characters.')
    return Page('page-' + uuid4().hex, name, GridState((), book.page.grid.reduced_motion))


def _place(page, ref, preset, footprint=(1, 1), allow_duplicate=False):
    reference(ref)
    if preset is not None and preset not in PRESETS:
        raise AddError('Unknown tile preset.')
    key = instance_id()
    grid = Grid(page.grid)
    fit = grid.add(key, *footprint)
    if not fit:
        raise AddError(fit.reason)
    if not allow_duplicate and any(same_content(s['content'], ref) for s in page.specs.values()):
        raise Duplicate('This content is already on the page.')
    kind = ref['kind']
    action = 'browse' if kind in (*NAMED, *SOURCE_KINDS, 'tvshow', 'season', 'album', 'music-artist') else 'info'
    if kind in ('heading', 'spacer', 'color', 'clock', 'date'):
        action = 'none'
    spec = {'content': deepcopy(ref), 'action': action, 'appearance': {'preset': preset} if preset else {}}
    return replace(page, grid=grid.preview, specs={**page.specs, key: spec}), key


def preview_add(book, page_id, ref, *, new_page=None, preset=None, allow_duplicate=False):
    """Stage a single 1×1 tile by page ID (None plus new_page names a new page).

    Preview carries the final IDs; save/stage its book rather than recomputing it.
    Book.active, all existing placements and remembered focus are preserved.
    """
    if page_id is None:
        page = _new_page(book, new_page)
        book = replace(book, pages=book.pages + (page,))
    else:
        page = next((p for p in book.pages if p.id == page_id), None)
        if page is None or new_page is not None:
            raise AddError('Choose an existing destination page.')
    page, key = _place(page, ref, preset, allow_duplicate=allow_duplicate)
    return Preview(book.update(page), page.id, (key,))


def preview_generated(book, name, root, members, *, preset=None):
    """New editable 2×2 subject and up to six ordinary, distinct 1×1 member tiles."""
    allowed = MEMBER_KINDS.get(root.get('kind'))
    if not allowed:
        raise AddError('This content has no page template.')
    page, key = _place(_new_page(book, name), root, preset, (2, 2))
    keys = [key]
    for ref in islice(members, MEMBER_LIMIT):
        if ref.get('kind') not in allowed:
            raise AddError('Unexpected page member.')
        try:
            page, key = _place(page, ref, None)
        except Duplicate:
            continue
        keys.append(key)
    if len(keys) == 1:
        raise AddError('No matching local titles are available for this page.')
    return Preview(replace(book, pages=book.pages + (page,)), page.id, tuple(keys))


def preview_source_page(book, name, refs):
    """Stage an editable page with a bounded selection from a local source."""
    page = _new_page(book, name)
    keys = []
    for ref in islice(refs, MEMBER_LIMIT):
        try:
            page, key = _place(page, ref, None)
        except Duplicate:
            continue
        keys.append(key)
    if not keys:
        raise AddError('No supported items are available for this page.')
    return Preview(replace(book, pages=book.pages + (page,)), page.id, tuple(keys))


def _select(dialog, title, options):
    i = dialog.select(title, options)
    return i if 0 <= i < len(options) else None


def season_label(ref):
    suffix = 'Specials' if ref['season'] == 0 else f'Season {ref["season"]}'
    return f'{ref["title"]} · {suffix}'


def choose_preview(book, ref, dialog, members, *, confirm=True):
    """Drive native choices and confirmation without saving. Back returns None."""
    title = ref.get('name') or ref.get('title') or ref.get('leaf') or ref['kind'].title()
    if ref['kind'] == 'season':
        title = season_label(ref)
    pages = [p for p in book.pages if sum(t.width*t.height for t in p.grid.tiles) < SIZE*SIZE]
    options = [f'{book.pages.index(p)+1}. {p.name}' for p in pages]
    if len(book.pages) < MAX_PAGES:
        options.append('Create a new page…')
        if ref['kind'] in MEMBER_KINDS:
            options.append('Generate a page with related titles…')
    if not options:
        raise AddError('All eight pages are full.')
    destination_title = 'Choose a page with free space' if len(pages) < len(book.pages) else 'Choose page'
    dest = _select(dialog, 'Add to Tessera · ' + destination_title, options)
    if dest is None:
        return None
    new = dest >= len(pages)
    generate = dest == len(pages) + 1
    name = dialog.input('New page name', title[:64]).strip() if new else pages[dest].name
    if not name:
        return None
    i = _select(dialog, 'Subject tile appearance' if generate else 'Tile appearance',
                ['Use page default'] + [p.title() for p in PRESETS])
    if i is None:
        return None
    preset = PRESETS[i-1] if i else None
    if generate:
        result = preview_generated(book, name, ref, members(ref), preset=preset)
        specs = result.book.pages[-1].specs
        titles = ', '.join(specs[k]['content']['title'] for k in result.tile_ids[1:])
        detail = f'Create “{name}” with {len(result.tile_ids)} editable tiles?\n{title}: {titles}'
    else:
        page_id = None if new else pages[dest].id
        try:
            result = preview_add(book, page_id, ref, new_page=name if new else None, preset=preset)
        except Duplicate:
            if not dialog.yesno('Already on this page', f'Add another copy of “{title}” to “{name}”?'):
                return None
            result = preview_add(book, page_id, ref, preset=preset, allow_duplicate=True)
        page = next(p for p in result.book.pages if p.id == result.page_id)
        tile = page.grid.tile(result.tile_ids[0])
        detail = (f'Add “{title}” to {"new page " if new else ""}“{name}”?\n'
                  f'Row {tile.y+1}, column {tile.x+1}.')
    return result if not confirm or dialog.yesno(
        'Add to Tessera', detail + '\nAppearance: ' + (preset or 'page default')) else None


def run_add(store, dialog, busy, choose_ref, members):
    """Library transaction. snapshot returns (Book, exact source revision).

    save_if_unchanged(book, revision) compares under the store's writer lock
    and raises on conflict. Never fall back to an unconditional save.
    """
    if busy():
        raise AddError('Finish editing Tessera before adding from the library.')
    book, revision = store.snapshot()
    # A bounded prefix of an oversized file is not an exact revision.
    if any(blob is not None and len(blob) > MAX_BYTES for blob in revision):
        raise AddError('An oversized layout cannot be safely updated from the library.')
    ref = choose_ref()
    if ref is None:
        return False
    preview = choose_preview(book, ref, dialog, members)
    if preview is None:
        return False
    if store.snapshot() != (book, revision) or busy():
        raise AddError('Tessera changed while the dialog was open. Open Add to Tessera again.')
    store.save_if_unchanged(preview.book, revision)
    return True
