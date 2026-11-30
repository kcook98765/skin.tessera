"""Kodi Omega WindowXML lifecycle. All GUI work happens on the script pump."""

from __future__ import annotations

from collections import deque
from hashlib import sha256
from pathlib import Path
from time import monotonic
from uuid import uuid4

import xbmc
import xbmcgui
import xbmcvfs

from . import (adding, canvas_content, kodi_content, living, local_sources, migration,
               migration_ui, playlist_source, resource_art, styles, visual_selector)
from .editor import Launcher
from .resource_paths import ICON_PREFIX

XML = 'TesseraHome.xml'
DIRECTIONS = {1: 'left', 2: 'right', 3: 'up', 4: 'down'}
BACK_ACTIONS = (9, 10, 92)
REQUEST = kodi_content.request
STARTUP_TOKEN = 'Tessera.Startup'
STARTUP_OVERLAY = 'Tessera.StartupOverlay'
STARTUP_IMAGE = 'special://skin/resources/splash.png'
STARTUP_SECONDS = 1.2
STARTUP_DISMISS_ACTIONS = {*DIRECTIONS, 7, *BACK_ACTIONS}


def profile():
    return Path(xbmcvfs.translatePath('special://profile/'))


def source_choice(dialog, title, rows):
    if not rows:
        dialog.ok(title, 'No supported items are available.')
        return None
    entries = [visual_selector.Row(row.title, getattr(row, 'detail', ''),
                                   visual_selector.Preview.local(getattr(row, 'artwork', ''))) for row in rows]
    index = visual_selector.select(dialog, title, entries, list_item=xbmcgui.ListItem)
    return rows[index] if index is not None else None


class Services:
    empty = {k: strings[1] for k, strings in kodi_content.WIDGETS.items()}
    items = staticmethod(kodi_content.items)
    browse = staticmethod(kodi_content.browse)
    choices = staticmethod(canvas_content.choices)
    page_members = staticmethod(canvas_content.page_members)
    refresh_interval = staticmethod(canvas_content.refresh_interval)
    open_item = staticmethod(canvas_content.open_item)
    resources = staticmethod(resource_art.choices)
    available = staticmethod(resource_art.available)
    open_living = staticmethod(kodi_content.open_living)

    @staticmethod
    def describe(ref):
        kind = ref['kind']
        if kind == 'favourites':
            return canvas_content.View('Kodi favourites', 'COLLECTION', 'Browse saved Kodi shortcuts.')
        if kind == 'smart-playlist':
            return canvas_content.View(playlist_source.label(profile(), ref), 'SMART PLAYLIST', 'Browse matching movies.')
        if kind in ('favourite', 'video-addon'):
            card = local_sources.describe(ref)
            return canvas_content.View(card.title, card.detail.upper())
        return canvas_content.describe(ref)

    @staticmethod
    def favourite_refs():
        return tuple(dict(row.reference) for row in local_sources.list_favourites(REQUEST))

    @staticmethod
    def playlist_page(ref):
        playlist = playlist_source.snapshot(REQUEST, profile(), ref)
        references = []
        for card in playlist.cards[:adding.MEMBER_LIMIT]:
            result = REQUEST('VideoLibrary.GetMovieDetails',
                             {**card.reference, 'properties': ['title', 'year', 'uniqueid']})
            row = result.get('moviedetails') if isinstance(result, dict) else None
            if isinstance(row, dict) and row.get('title') == card.title and row.get('movieid') == card.identity:
                stable = canvas_content.matched_reference('movie', row)
                if stable:
                    references.append(stable)
        return playlist.title, references

    @staticmethod
    def pick_source(kind):
        dialog = xbmcgui.Dialog()
        if kind == 'smart-playlist':
            card = source_choice(dialog, 'Movie smart playlist', playlist_source.discover(profile()))
        elif kind == 'favourite':
            card = source_choice(dialog, 'Kodi favourite', local_sources.list_favourites(REQUEST))
        else:
            card = source_choice(dialog, 'Installed video add-on', local_sources.list_video_addons(REQUEST))
            if card is None:
                return None
            choice = dialog.select(card.title, ['Open add-on root', 'Browse for a folder'])
            if choice == 1:
                card = source_choice(dialog, 'Choose add-on folder',
                                     local_sources.list_video_directories(REQUEST, card.reference))
            elif choice != 0:
                return None
        return dict(card.reference) if card else None

    @staticmethod
    def open_source(key, ref, action):
        if action == 'none':
            return ''
        dialog = xbmcgui.Dialog()
        kind = ref['kind']
        if kind == 'favourites':
            card = source_choice(dialog, 'Kodi favourites', local_sources.list_favourites(REQUEST))
            if card is None:
                return ''
            ref = card.reference
        elif kind == 'smart-playlist':
            playlist = playlist_source.snapshot(REQUEST, profile(), ref)
            if not playlist.cards:
                dialog.ok(playlist.title, playlist.detail)
                return ''
            card = source_choice(dialog, playlist.title + ' · ' + playlist.detail, playlist.cards)
            if card is None:
                return ''
            choice = dialog.select(card.title, ['Play', 'Media details'])
            return kodi_content.open_living(key, card, ('play', 'info')[choice]) if choice in (0, 1) else ''
        home = xbmcgui.Window(10000)
        home.setProperty('Tessera.ReturnKey', key)
        message = local_sources.activate(REQUEST, ref)
        if message:
            home.clearProperty('Tessera.ReturnKey')
        return message

    @staticmethod
    def rotate_background(anchor, previous):
        if not resource_art.available(anchor):
            return ''
        pack = anchor.split('/')[2]
        choices = [uri for _, uri in resource_art.choices(pack)]
        if not choices:
            return anchor
        current = previous or anchor
        return choices[(choices.index(current) + 1) % len(choices)] if current in choices else choices[0]

    @staticmethod
    def player_art():
        if not xbmc.getCondVisibility('Player.HasMedia'):
            return ''
        for label in ('VideoPlayer.Art(fanart)', 'MusicPlayer.Art(thumb)', 'MusicPlayer.Art(artist.fanart)',
                      'VideoPlayer.Art(thumb)'):
            image = styles.local_image(xbmc.getInfoLabel(label))
            if image:
                return image
        return ''

    @staticmethod
    def import_mosaic(store):
        legacy = Path(xbmcvfs.translatePath('special://profile/addon_data/script.mosaic.layout'))
        dialog = xbmcgui.Dialog()
        try:
            return migration_ui.import_canvas(store, legacy, dialog)
        except (migration.MigrationError, OSError) as error:
            message = str(error) if isinstance(error, migration.MigrationError) else 'Could not read the local Tessera profile.'
            dialog.ok('Import Mosaic layout', message)
            return None

    @staticmethod
    def living_cards(kind, genre, actor, leaf=''):
        if kind == 'smart-playlist-mix':
            return playlist_source.load_cards(REQUEST, profile(), {'kind': 'smart-playlist', 'leaf': leaf})
        return living.load_cards(kodi_content.request, kind, genre=genre, actor=actor)

    @staticmethod
    def living_view(kind, card):
        section = {'random-movie': 'LIBRARY PICK', 'random-show': 'LIBRARY PICK', 'smart-playlist-mix': 'PLAYLIST PICK',
                   'recently-added-movies': 'RECENT MOVIE', 'recently-added-episodes': 'RECENT EPISODE'}[kind]
        if card is None:
            return canvas_content.View(section.title(), '', 'No matching media in this library.')
        artwork = card.artwork if styles.local_fanart(canvas_content.View('', '', fanart=card.artwork)) else ''
        return canvas_content.View(card.title, section, card.detail, artwork)

    @staticmethod
    def choose_add(book, ref):
        return adding.choose_preview(book, ref, xbmcgui.Dialog(), canvas_content.page_members, confirm=False,
                                     visual_choose=Services.visual_choose, artwork=canvas_content.preview_art)

    @staticmethod
    def visual_choose(title, labels, previews, selected):
        return visual_selector.select_options(xbmcgui.Dialog(), title, labels, previews, selected,
                                              list_item=xbmcgui.ListItem)

    @staticmethod
    def pick_resource(current=None, *, icons=False):
        dialog = xbmcgui.Dialog()
        packs = resource_art.packs(ICON_PREFIX) if icons else resource_art.packs()
        if not packs:
            dialog.ok('Tessera icon packs' if icons else 'Tessera image packs',
                      ('Install a skin icon pack from the Kodi Add-on repository, then return here.' if icons else
                       'Install an image collection from the Kodi Add-on repository, then return here.'))
            return None
        current_pack = current.split('/')[2] if resource_art.valid(current) else None
        packs_rows = [visual_selector.Row(label, addon, visual_selector.Preview(resource_art.pack_art(addon)))
                      for label, addon in packs]
        pack_index = visual_selector.select(dialog, 'Skin icon pack' if icons else 'Image pack', packs_rows,
                                             list_item=xbmcgui.ListItem,
                                            preselect=next((i for i, (_, addon) in enumerate(packs)
                                                            if addon == current_pack), -1))
        if pack_index is None:
            return None
        pack_name, pack_id = packs[pack_index]
        images = resource_art.choices(pack_id, ICON_PREFIX) if icons else resource_art.choices(pack_id)
        if not images:
            dialog.ok(pack_name, 'This pack has no supported image files.')
            return None
        entries = [visual_selector.Row(label.removeprefix(pack_name + ' · '),
                                       pack_name + (' · Current' if uri == current else ''),
                                       visual_selector.Preview(uri)) for label, uri in images]
        image_index = visual_selector.select(dialog, 'Preview installed icon' if icons else 'Preview installed image',
                                              entries, list_item=xbmcgui.ListItem,
                                             preselect=next((i for i, (_, uri) in enumerate(images)
                                                             if uri == current), -1))
        return images[image_index][1] if image_index is not None else None

    @staticmethod
    def browse_image(heading):
        start = 'special://profile/'
        selected = xbmcgui.Dialog().browseSingle(2, heading, 'local', defaultt=start)
        return '' if selected == start else selected

    @staticmethod
    def translate_path(path):
        return xbmcvfs.translatePath(path)

    @staticmethod
    def input(title, default):
        keyboard = xbmc.Keyboard(default, title)
        keyboard.doModal()
        return keyboard.getText() if keyboard.isConfirmed() else ''

    @staticmethod
    def choose(title, options, selected):
        dialog = xbmcgui.Dialog()
        if options and isinstance(options[0], visual_selector.Row):
            index = visual_selector.select(dialog, title, options, list_item=xbmcgui.ListItem, preselect=selected)
            return -1 if index is None else index
        return dialog.select(title, options, preselect=selected)

    @staticmethod
    def unavailable(key):
        if key == 'weather' and not xbmc.getInfoLabel('Weather.Plugin'):
            return 'No weather provider.   Choose one in Settings → Services → Weather.'
        if key == 'live-tv' and not xbmc.getCondVisibility('PVR.HasTVChannels'):
            return 'No TV channels.   Configure a PVR client in Kodi to watch live TV.'
        if key == 'recordings':
            result = kodi_content.request('PVR.GetRecordings', {'limits': {'start': 0, 'end': 1}})
            if not isinstance(result, dict) or not result.get('recordings'):
                return 'No PVR recordings are available in this profile.'
        return ''


class TesseraWindow(xbmcgui.WindowXML):
    events: deque[tuple[str, str | int | None]]
    clicked = 0
    startup_input = False

    def onInit(self):
        self.events.append(('init', None))

    def onClick(self, controlId):
        # Omega dispatches native button click *before* onAction. Keep the hit
        # for pointer activation; remote Select is consumed just once below.
        self.clicked = controlId

    def onAction(self, action):
        code = action.getId()
        if code in STARTUP_DISMISS_ACTIONS:
            self.startup_input = True
        if code in DIRECTIONS:
            self.events.append(('direction', DIRECTIONS[code]))
        elif code == 7:
            self.events.append(('select', None))
        elif code in BACK_ACTIONS:
            self.events.append(('back', None))
        elif code == 100 and self.clicked:
            self.events.append(('pointer', self.clicked))
        self.clicked = 0


def auto_allowed():
    return xbmcgui.getCurrentWindowId() == 10000 and xbmc.getSkinDir() == 'skin.tessera'


def startup_blocked():
    return xbmc.getCondVisibility('Player.HasMedia | Skin.HasSetting(Tessera.DisableStartupSplash)')


def claim_startup(home):
    if home.getProperty(STARTUP_TOKEN) != 'pending':
        return False
    # Keep a session marker on native Home, across launcher closes/reloads.
    # Spend it even when disabled or playing so a later Home cannot replay it.
    home.setProperty(STARTUP_TOKEN, 'spent')
    return not startup_blocked()


def run_window(addon_path, store, return_key='', auto=False, startup_claimed=False):
    monitor = xbmc.Monitor()
    window = TesseraWindow(XML, addon_path, 'Default', '1080i')
    window.events = deque()
    media = Path(addon_path) / 'resources' / 'skins' / 'Default' / 'media'
    ui = Launcher(window, store, media, Services(), return_key)
    home = xbmcgui.Window(10000)
    session_property = 'Tessera.CanvasSession.' + sha256(str(store.path).encode()).hexdigest()[:24]
    ui.restore_session(home.getProperty(session_property))
    marker = uuid4().hex
    if auto and not auto_allowed():
        return None
    window.show()
    active = xbmcgui.getCurrentWindowId()
    window.setProperty('Tessera.Launcher', marker)
    if xbmcgui.Window(active).getProperty('Tessera.Launcher') != marker:
        return None
    ui.owns_window = lambda: xbmcgui.getCurrentWindowId() == active
    startup_until = None
    try:
        if (auto and startup_claimed and not ui.grid.page.grid.reduced_motion and not window.startup_input
                and not startup_blocked() and xbmcvfs.exists(STARTUP_IMAGE) and ui.owns_window()):
            # Xbmcgui loads the XML during show(); publish only once that window owns the foreground.
            window.setProperty(STARTUP_OVERLAY, STARTUP_IMAGE)
            startup_until = monotonic() + STARTUP_SECONDS
        deadline = monotonic() + 8
        while not ui.done and not monitor.abortRequested():
            if xbmcgui.getCurrentWindowId() != active:
                return None
            if startup_until is not None and (window.startup_input or monotonic() >= startup_until
                                               or startup_blocked()):
                window.clearProperty(STARTUP_OVERLAY)
                startup_until = None
            for _ in range(len(window.events)):
                ui.handle(*window.events.popleft())
                if ui.done:
                    break
            if ui.scene is None and monotonic() >= deadline:
                xbmc.log('[Tessera] Launcher did not initialise', xbmc.LOGWARNING)
                break
            if not ui.done:
                ui.settle_focus(monotonic())
                if ui.scene is not None:
                    ui.tick(monotonic())
                if ui.scene is not None and ui.scene.flights:
                    ui.scene.frame(monotonic())
                    monitor.waitForAbort(0.016)
                else:
                    monitor.waitForAbort(0.025)
    finally:
        if startup_until is not None:
            window.clearProperty(STARTUP_OVERLAY)
        home.setProperty(session_property, ui.session())
        if xbmcgui.getCurrentWindowId() == active:
            window.close()
        else:
            ui.target = None
        ui.discard_artwork()

    deadline = monotonic() + 5
    while xbmcgui.getCurrentWindowId() == active:
        if monitor.waitForAbort(0.025) or monotonic() >= deadline:
            xbmc.log('[Tessera] Window exit interrupted', xbmc.LOGWARNING)
            return None
    return None if monitor.abortRequested() else ui.target
