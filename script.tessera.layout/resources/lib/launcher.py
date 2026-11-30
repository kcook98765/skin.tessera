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

from . import adding, canvas_content, kodi_content, living, migration, migration_ui, resource_art, styles
from .editor import Launcher

XML = 'TesseraHome.xml'
DIRECTIONS = {1: 'left', 2: 'right', 3: 'up', 4: 'down'}
BACK_ACTIONS = (9, 10, 92)


class Services:
    empty = {k: strings[1] for k, strings in kodi_content.WIDGETS.items()}
    items = staticmethod(kodi_content.items)
    browse = staticmethod(kodi_content.browse)
    choices = staticmethod(canvas_content.choices)
    page_members = staticmethod(canvas_content.page_members)
    describe = staticmethod(canvas_content.describe)
    refresh_interval = staticmethod(canvas_content.refresh_interval)
    open_item = staticmethod(canvas_content.open_item)
    resources = staticmethod(resource_art.choices)
    available = staticmethod(resource_art.available)
    open_living = staticmethod(kodi_content.open_living)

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
    def living_cards(kind, genre, actor):
        return living.load_cards(kodi_content.request, kind, genre=genre, actor=actor)

    @staticmethod
    def living_view(kind, card):
        section = {'random-movie': 'LIBRARY PICK', 'random-show': 'LIBRARY PICK',
                   'recently-added-movies': 'RECENT MOVIE', 'recently-added-episodes': 'RECENT EPISODE'}[kind]
        if card is None:
            return canvas_content.View(section.title(), '', 'No matching media in this library.')
        artwork = card.artwork if styles.local_fanart(canvas_content.View('', '', fanart=card.artwork)) else ''
        return canvas_content.View(card.title, section, card.detail, artwork)

    @staticmethod
    def choose_add(book, ref):
        return adding.choose_preview(book, ref, xbmcgui.Dialog(), canvas_content.page_members, confirm=False)

    @staticmethod
    def pick_resource():
        dialog = xbmcgui.Dialog()
        packs = resource_art.packs()
        if not packs:
            dialog.ok('Tessera image packs',
                      'Install an image collection from the Kodi Add-on repository, then return here.')
            return None
        pack_index = dialog.select('Image pack', [label for label, _ in packs]) if len(packs) > 1 else 0
        if not 0 <= pack_index < len(packs):
            return None
        pack_name, pack_id = packs[pack_index]
        images = resource_art.choices(pack_id)
        choices: list[str | xbmcgui.ListItem] = []
        for label, uri in images:
            entry = xbmcgui.ListItem(label.removeprefix(pack_name + ' · '), pack_name, offscreen=True)
            entry.setArt({'thumb': uri, 'icon': uri})
            choices.append(entry)
        if not choices:
            dialog.ok(pack_name, 'This pack has no supported image files.')
            return None
        image_index = dialog.select('Preview installed image', choices, useDetails=True)
        return images[image_index][1] if 0 <= image_index < len(images) else None

    @staticmethod
    def input(title, default):
        keyboard = xbmc.Keyboard(default, title)
        keyboard.doModal()
        return keyboard.getText() if keyboard.isConfirmed() else ''

    @staticmethod
    def choose(title, options, selected):
        return xbmcgui.Dialog().select(title, options, preselect=selected)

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

    def onInit(self):
        self.events.append(('init', None))

    def onClick(self, controlId):
        # Omega dispatches native button click *before* onAction. Keep the hit
        # for pointer activation; remote Select is consumed just once below.
        self.clicked = controlId

    def onAction(self, action):
        code = action.getId()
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


def run_window(addon_path, store, return_key='', auto=False):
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
    try:
        deadline = monotonic() + 8
        while not ui.done and not monitor.abortRequested():
            if xbmcgui.getCurrentWindowId() != active:
                return None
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
        home.setProperty(session_property, ui.session())
        if xbmcgui.getCurrentWindowId() == active:
            window.close()
        else:
            ui.target = None

    deadline = monotonic() + 5
    while xbmcgui.getCurrentWindowId() == active:
        if monitor.waitForAbort(0.025) or monotonic() >= deadline:
            xbmc.log('[Tessera] Window exit interrupted', xbmc.LOGWARNING)
            return None
    return None if monitor.abortRequested() else ui.target
