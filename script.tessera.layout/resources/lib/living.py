"""In-memory living tiles for one Kodi profile; no Kodi imports or polling loop.

Launcher contract:

* ``load_cards(request, source, *, genre='', actor='', order=None)`` returns a
  tuple of at most ``content.LIMIT`` frozen ``content.Media`` cards. Sources:
  ``random-movie`` (optional exact genre OR actor), ``random-show``,
  ``recently-added-movies``, ``recently-added-episodes``, ``continue-watching``
  and ``recently-added`` (a mixed movie/episode collection). ``request`` is
  ``kodi_content.request`` or a fake with the same result-only contract. An
  optional ``order(cards)`` can reorder random candidates for repeatable tests.
  A card's ``artwork`` is Kodi's existing artwork string or ''; it is never fetched here.
* ``initialize(load, *, clock=monotonic, interval=60)`` calls ``load()`` once,
  immediately before first display. Keep the returned ``TileState`` per tile
  and source configuration. ``state.cards`` is also the immutable browse list.
* ``refresh(state, load, *, clock=monotonic, interval=60, focused=False,
  editing=False, modal=False)`` returns the same state while held or not due.
  Otherwise it takes one fresh snapshot and schedules from now; no catch-up.
  ``state.next_refresh`` is an absolute monotonic deadline, in seconds. Ignore
  it while held. Pass a tile's interval on each call. Finite intervals are
  clamped to 15..3600s; invalid ones use 60s.
* Render ``state.displayed`` (a Media or None). On Select use that very card's
  ``reference``; for a collection use the chosen card from the tuple shown in
  the dialog. Never call a loader on Select. DB IDs are session-local.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import islice
from math import isfinite
from time import monotonic
from typing import Callable, Iterable

from . import content
from .content import Media


SOURCES = frozenset(('random-movie', 'random-show', 'recently-added-movies',
                     'recently-added-episodes', 'continue-watching', 'recently-added'))
DEFAULT_INTERVAL = 60
MIN_INTERVAL = 15
MAX_INTERVAL = 3600

_SHOWS = ('tvshow', 'tvshows', 'tvshowid')
Request = Callable[[str, dict], object]
Cards = tuple[Media, ...]
Loader = Callable[[], Iterable[Media]]


def _read(request, schema, *, random=False, rule=None) -> Cards:
    kind, key, _ = schema
    fields = ['title', 'art']
    fields += ['showtitle', 'season', 'episode'] if kind == 'episode' else ['year']
    if kind != 'tvshow':
        fields.append('resume')
    if not random:
        fields.append('dateadded')
    params = {
        'properties': fields,
        'limits': {'start': 0, 'end': content.WINDOW},
        'sort': {'method': 'random' if random else 'dateadded',
                 'order': 'ascending' if random else 'descending'},
    }
    if rule is not None:
        params['filter'] = rule
    suffix = 'TVShows' if kind == 'tvshow' else key.title()
    result = request('VideoLibrary.Get' + suffix, params)
    # Share the bounded decoder, plain-text labels, ID and art checks with widgets.
    return tuple(content._items(result, schema, 'dateadded')) if isinstance(result, dict) else ()


def _identity(card: Media) -> tuple[str, int]:
    return card.kind, card.identity


def load_cards(request: Request, source: str, *, genre: str = '', actor: str = '',
               order: Callable[[Cards], Iterable[Media]] | None = None) -> Cards:
    """Return up to eight distinct local cards, or () for an unavailable source.

    Random picks ask Kodi for a random window across the library. ``order`` may
    return a permutation of that window (e.g. ``reversed``). An invalid or
    refused movie filter never broadens to an unfiltered library request.
    """
    if not isinstance(source, str) or source not in SOURCES:
        return ()
    if any(not isinstance(name, str) or len(name) > 120 or (name and not name.strip())
           for name in (genre, actor)):
        return ()
    if (genre or actor) and (source != 'random-movie' or (genre and actor)):
        return ()
    if source == 'continue-watching':
        return content.collection(request, source)
    rows: Iterable[Media]
    if source in ('random-movie', 'random-show'):
        rule = None
        if genre or actor:
            rule = {'field': 'genre' if genre else 'actor', 'operator': 'is',
                    'value': (genre or actor).strip()}
        candidates = _read(request, content.MOVIES if source == 'random-movie' else _SHOWS,
                           random=True, rule=rule)
        rows = candidates if order is None else islice(order(candidates), content.WINDOW)
    else:
        recent: list[Media] = []
        if source in ('recently-added', 'recently-added-movies'):
            recent.extend(_read(request, content.MOVIES))
        if source in ('recently-added', 'recently-added-episodes'):
            recent.extend(_read(request, content.EPISODES))
        rows = sorted(recent, key=lambda card: (card.date, card.identity), reverse=True)

    unique: dict[tuple[str, int], Media] = {}
    for card in rows:
        unique.setdefault(_identity(card), card)
        if len(unique) == content.LIMIT:
            break
    return tuple(unique.values())


@dataclass(frozen=True)
class TileState:
    """An issued frame: its selection and browse list refer to the same data."""

    cards: Cards
    index: int
    next_refresh: float

    @property
    def displayed(self) -> Media | None:
        return self.cards[self.index] if self.cards else None


def _interval(seconds):
    if type(seconds) is int or (type(seconds) is float and isfinite(seconds)):
        return min(MAX_INTERVAL, max(MIN_INTERVAL, seconds))
    return DEFAULT_INTERVAL


def _snapshot(load: Loader) -> Cards:
    return tuple(islice(load(), content.LIMIT))


def initialize(load: Loader, *, clock: Callable[[], float] = monotonic,
               interval: float = DEFAULT_INTERVAL) -> TileState:
    """Load on first render (including first focus), before any card is visible."""
    now = clock()
    return TileState(_snapshot(load), 0, now + _interval(interval))


def refresh(state: TileState, load: Loader, *, clock: Callable[[], float] = monotonic,
            interval: float = DEFAULT_INTERVAL, focused: bool = False,
            editing: bool = False, modal: bool = False) -> TileState:
    """Advance once when due. Held tiles keep their exact frame and deadline."""
    if focused or editing or modal:
        return state
    now = clock()
    if now < state.next_refresh:
        return state
    cards = _snapshot(load)
    index = 0
    if len(cards) > 1 and state.displayed is not None:
        # Stable membership/order: cycle, even if art or resume time changed.
        # Changed source: prefer its new head, avoiding an immediate repeat.
        if tuple(map(_identity, cards)) == tuple(map(_identity, state.cards)):
            index = (state.index + 1) % len(cards)
        elif _identity(cards[0]) == _identity(state.displayed):
            index = 1
    return TileState(cards, index, now + _interval(interval))
