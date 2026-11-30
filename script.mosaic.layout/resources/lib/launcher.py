"""Kodi Omega WindowXML lifecycle. All GUI work happens on the script pump."""

from __future__ import annotations

from collections import deque
from hashlib import sha256
from pathlib import Path
from time import monotonic
from uuid import uuid4

import xbmc
import xbmcgui

from . import canvas_content, kodi_content, resource_art
from .editor import Launcher

XML = 'MosaicHome.xml'
DIRECTIONS = {1: 'left', 2: 'right', 3: 'up', 4: 'down'}
BACK_ACTIONS = (9, 10, 92)


class Services:
    empty = {k: strings[1] for k, strings in kodi_content.WIDGETS.items()}
    items = staticmethod(kodi_content.items)
    browse = staticmethod(kodi_content.browse)
    choices = staticmethod(canvas_content.choices)
    describe = staticmethod(canvas_content.describe)
    refresh_interval = staticmethod(canvas_content.refresh_interval)
    open_item = staticmethod(canvas_content.open_item)
    resources = staticmethod(resource_art.choices)
    available = staticmethod(resource_art.available)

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


class MosaicWindow(xbmcgui.WindowXML):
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
    return xbmcgui.getCurrentWindowId() == 10000 and xbmc.getSkinDir() == 'skin.mosaic'


def run_window(addon_path, store, return_key='', auto=False):
    monitor = xbmc.Monitor()
    window = MosaicWindow(XML, addon_path, 'Default', '1080i')
    window.events = deque()
    media = Path(addon_path) / 'resources' / 'skins' / 'Default' / 'media'
    ui = Launcher(window, store, media, Services(), return_key)
    home = xbmcgui.Window(10000)
    session_property = 'Mosaic.CanvasSession.' + sha256(str(store.path).encode()).hexdigest()[:24]
    ui.restore_session(home.getProperty(session_property))
    marker = uuid4().hex
    if auto and not auto_allowed():
        return None
    window.show()
    active = xbmcgui.getCurrentWindowId()
    window.setProperty('Mosaic.Launcher', marker)
    if xbmcgui.Window(active).getProperty('Mosaic.Launcher') != marker:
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
                xbmc.log('[Mosaic] Launcher did not initialise', xbmc.LOGWARNING)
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
            xbmc.log('[Mosaic] Window exit interrupted', xbmc.LOGWARNING)
            return None
    return None if monitor.abortRequested() else ui.target
