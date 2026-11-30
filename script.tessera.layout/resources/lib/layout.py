"""Tile identities and reversible spatial edits. No Kodi or filesystem dependencies."""

from typing import NamedTuple


class Tile(NamedTuple):
    key: str
    label: str
    section: str
    action: str


# The order here is the factory layout. Only keys (never builtins) come from disk.
TILES = (
    Tile("movies", "Movies", "CINEMA", "ActivateWindow(Videos,videodb://movies/titles/,return)"),
    Tile("tvshows", "TV shows", "SERIES", "ActivateWindow(Videos,videodb://tvshows/titles/,return)"),
    Tile("music", "Music", "AUDIO", "ActivateWindow(Music)"),
    Tile("favourites", "Favourites", "COLLECTION", "ActivateWindow(FavouritesBrowser)"),
    Tile("videos", "Videos", "LIBRARY", "ActivateWindow(Videos)"),
    Tile("pictures", "Pictures", "GALLERY", "ActivateWindow(Pictures)"),
    Tile("musicvideos", "Music videos", "SESSIONS", "ActivateWindow(Videos,videodb://musicvideos/titles/,return)"),
    Tile("games", "Games", "ARCADE", "ActivateWindow(Games)"),
    Tile("addons", "Add-ons", "EXTENSIONS", "ActivateWindow(AddonBrowser)"),
    Tile("weather", "Weather", "FORECAST", "ActivateWindow(Weather)"),
    Tile("files", "File manager", "STORAGE", "ActivateWindow(FileManager)"),
    Tile("settings", "Settings", "SYSTEM", "ActivateWindow(Settings)"),
)
EXTRA_TILES = (
    Tile("live-tv", "Live TV", "PVR", "ActivateWindow(TVChannels)"),
    Tile("recordings", "Recordings", "PVR", "ActivateWindow(TVRecordings)"),
    Tile("recently-added", "Recently Added", "LIBRARY WIDGET", ""),
    Tile("continue-watching", "Continue Watching", "LIBRARY WIDGET", ""),
    Tile("playlists", "Playlists", "VIDEO", "ActivateWindow(Videos,special://videoplaylists/,return)"),
)
BY_KEY = {tile.key: tile for tile in (*TILES, *EXTRA_TILES)}
DEFAULT_ORDER = tuple(tile.key for tile in TILES)
COLUMNS = 4


def validate_order(value):
    if (not isinstance(value, (list, tuple)) or len(value) != len(TILES)
            or not all(isinstance(key, str) for key in value)
            or set(value) != set(DEFAULT_ORDER)):
        raise ValueError("expected one of each known tile")
    return tuple(value)


def neighbours(first, second):
    r1, c1 = divmod(first, COLUMNS)
    r2, c2 = divmod(second, COLUMNS)
    return abs(r1 - r2) + abs(c1 - c2) == 1


class Layout:
    def __init__(self, order=DEFAULT_ORDER):
        self.committed = self.order = validate_order(order)
        self.editing = False
        self.held = None  # slot of the tile travelling through the preview
        self.origin = None

    def toggle_edit(self):
        if self.held is None:
            self.editing = not self.editing

    def pickup(self, slot):
        if self.editing and self.held is None and 0 <= slot < len(self.order):
            self.origin = self.held = slot

    def move_to(self, slot):
        old = self.held
        if old is None or not 0 <= slot < len(self.order) or not neighbours(old, slot):
            return False
        draft = list(self.order)
        draft[old], draft[slot] = draft[slot], draft[old]
        self.order, self.held = tuple(draft), slot
        return True

    def place(self, save):
        if self.held is not None:
            save(self.order)  # failure leaves both the preview and previous commit intact
            self.committed = self.order
            self.held = self.origin = None

    def cancel(self):
        slot = self.origin
        self.order = self.committed
        self.held = self.origin = None
        return slot
