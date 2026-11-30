"""Initial layouts for new pages. All tiles stay editable after creation."""

from typing import NamedTuple

from .grid import Tile


class Template(NamedTuple):
    label: str
    scene: str
    tiles: tuple[Tile, ...]


TEMPLATES = {
    'cinema': Template('Cinema showcase', 'cinema', (
        Tile('recently-added', 0, 0, 2, 2), Tile('movies', 2, 0, 2),
        Tile('continue-watching', 2, 1, 2), Tile('tvshows', 0, 2),
        Tile('favourites', 1, 2))),
    'wall': Template('Media wall', 'classic', (
        Tile('movies', 0, 0), Tile('tvshows', 1, 0), Tile('music', 2, 0),
        Tile('musicvideos', 3, 0), Tile('recently-added', 0, 1), Tile('continue-watching', 1, 1),
        Tile('favourites', 2, 1), Tile('playlists', 3, 1))),
    'music': Template('Music collection', 'music', (
        Tile('music', 0, 0, 2, 2), Tile('musicvideos', 2, 0, 2),
        Tile('playlists', 2, 1), Tile('favourites', 3, 1), Tile('addons', 0, 2))),
    'television': Template('Television dashboard', 'science-fiction', (
        Tile('tvshows', 0, 0, 2, 2), Tile('live-tv', 2, 0, 2),
        Tile('recordings', 2, 1), Tile('continue-watching', 0, 2, 2),
        Tile('recently-added', 2, 2, 2))),
    'minimalist': Template('Minimalist', 'minimalist', (
        Tile('movies', 0, 0, 2), Tile('tvshows', 2, 0, 2),
        Tile('music', 0, 1, 2), Tile('favourites', 2, 1, 2))),
}
