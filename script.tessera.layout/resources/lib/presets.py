"""Named factory layouts for Tessera's home editor."""

from .grid import DEFAULT_STATE, GridState, Tile

FACTORY = GridState((
    Tile("movies", 0, 0, 2, 1), Tile("tvshows", 2, 0), Tile("live-tv", 3, 0),
    Tile("recently-added", 0, 1, 2, 1), Tile("continue-watching", 2, 1, 2, 1),
    Tile("music", 0, 2), Tile("addons", 1, 2), Tile("favourites", 2, 2),
    Tile("settings", 3, 2), Tile("weather", 0, 3), Tile("playlists", 1, 3),
    Tile("recordings", 2, 3),
))

MINIMAL = GridState((
    Tile("movies", 0, 0, 2, 1), Tile("tvshows", 2, 0, 2, 1),
    Tile("continue-watching", 0, 1, 2, 2), Tile("addons", 2, 1),
    Tile("favourites", 3, 1), Tile("settings", 2, 2),
))

PRESETS = (("Tessera", FACTORY), ("Traditional", DEFAULT_STATE), ("Minimal", MINIMAL))
