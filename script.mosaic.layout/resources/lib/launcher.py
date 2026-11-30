"""One full-screen native focus graph; all layout mutations run on the script pump."""

from collections import deque
from time import monotonic

import xbmc
import xbmcgui

from .layout import BY_KEY, Layout

XML = "MosaicHome.xml"
FIRST = 300
EDIT = 210
# Kodi's ActionIDs: ParentDir, PreviousMenu, NavBack (keymaps choose the action).
BACK_ACTIONS = (9, 10, 92)


class MosaicWindow(xbmcgui.WindowXML):
    """Never change focus, close a window or wait for I/O from a GUI callback."""

    events: deque[tuple[str, int | None]]

    def onInit(self):
        self.events.append(("init", None))

    def onFocus(self, controlId):
        self.events.append(("focus", controlId))

    def onClick(self, controlId):
        self.events.append(("click", controlId))

    def onAction(self, action):
        # Kodi already navigates the XML links and delivers button clicks.
        # Handling direction or Select again here would move/place twice.
        if action.getId() in BACK_ACTIONS:
            self.events.append(("back", None))


class Launcher:
    def __init__(self, window, store):
        self.window = window
        self.store = store
        order, self.notice = store.load()
        self.layout = Layout(order)
        self.last_slot = 0
        self.window_id = None
        self.done = False
        self.target = None

    def draw_slot(self, slot):
        tile = BY_KEY[self.layout.order[slot]]
        prop = "Mosaic.Slot{}.".format(slot)
        self.window.setProperty(prop + "Title", tile.label)
        self.window.setProperty(prop + "Section", tile.section)
        self.window.setProperty(prop + "Icon", "mosaic-{}.png".format(tile.key))

    def draw_mode(self):
        held = self.layout.held
        if held is not None:
            mode = "MOVING   /   " + BY_KEY[self.layout.order[held]].label.upper()
            hint = "Use arrows to swap with a neighbour.   Select to place.   Back to cancel."
        elif self.layout.editing:
            mode = "EDIT HOME"
            hint = "Select a tile to pick it up.   Back to finish editing."
        else:
            mode = "LAUNCHER"
            hint = "Select to open.   From the top row, press Up for Edit Home."
        self.window.setProperty("Mosaic.PickedSlot", "" if held is None else str(held))
        self.window.setProperty("Mosaic.Mode", mode)
        self.window.setProperty("Mosaic.Hint", self.notice or hint)
        self.window.setProperty("Mosaic.EditLabel", "Finish editing" if self.layout.editing else "Edit Home")

    def focus(self, slot):
        if self.layout.held is not None and self.layout.held != slot:
            old = self.layout.held
            if not self.layout.move_to(slot):
                # Pointer jumps are not spatial moves. Restore the carried tile.
                self.window.setFocusId(FIRST + old)
                return
            self.draw_slot(old)
            self.draw_slot(slot)
            self.notice = ""
            self.draw_mode()
        self.last_slot = slot

    def handle(self, event, value):
        layout = self.layout
        if event == "init":
            # The script pump can receive a queued init after a global key has
            # already left this window. Only adopt our own native window ID.
            self.window.setProperty("Mosaic.Launcher", "1")
            active = xbmcgui.getCurrentWindowId()
            if xbmcgui.Window(active).getProperty("Mosaic.Launcher") != "1":
                self.done = True
                return
            self.window_id = active
            for slot in range(len(layout.order)):
                self.draw_slot(slot)
            self.draw_mode()
        elif event == "back":
            self.notice = ""
            if layout.held is not None:
                origin = layout.cancel()
                for slot in range(len(layout.order)):
                    self.draw_slot(slot)
                self.window.setFocusId(FIRST + origin)
            elif layout.editing:
                layout.toggle_edit()
            else:
                self.done = True
                return
            self.draw_mode()
        elif value == EDIT:
            if layout.held is not None:
                self.window.setFocusId(FIRST + layout.held)
            elif event == "click":
                layout.toggle_edit()
                self.notice = ""
                self.draw_mode()
                self.window.setFocusId(FIRST + self.last_slot)
        elif FIRST <= value < FIRST + len(layout.order):
            slot = value - FIRST
            if event == "focus":
                self.focus(slot)
            elif event == "click":
                self.notice = ""
                if not layout.editing:
                    self.target = BY_KEY[layout.order[slot]].action
                    self.done = True
                    return
                elif layout.held is None:
                    layout.pickup(slot)
                elif layout.held == slot:
                    try:
                        layout.place(self.store.save)
                    except OSError:
                        self.notice = "Couldn't save this layout.   Select to retry.   Back to cancel."
                        xbmc.log("[Mosaic] Could not replace the profile layout", xbmc.LOGWARNING)
                self.draw_mode()


def run_window(addon_path, store):
    monitor = xbmc.Monitor()
    window = MosaicWindow(XML, addon_path, "Default", "1080i")
    window.events = deque()
    ui = Launcher(window, store)
    # show() makes this WindowXML the active full-screen window just as doModal()
    # would, but leaves the script free to service callbacks and perform writes
    # outside them. Monitor waits yield to Kodi and respect shutdown.
    window.show()
    try:
        deadline = monotonic() + 8
        while not ui.done and not monitor.abortRequested():
            for _ in range(len(window.events)):
                ui.handle(*window.events.popleft())
                if ui.done:
                    break
            if ui.window_id is None and monotonic() >= deadline:
                xbmc.log("[Mosaic] Launcher did not initialise", xbmc.LOGWARNING)
                break
            if ui.window_id is not None and xbmcgui.getCurrentWindowId() != ui.window_id:
                return None  # e.g. a global key already switched to a native window
            if not ui.done:
                monitor.waitForAbort(0.025)
    finally:
        if ui.window_id is None or xbmcgui.getCurrentWindowId() == ui.window_id:
            window.close()

    # close() can post a window manager message. Do not race ActivateWindow or
    # release Home's reentry guard before the XML has actually left the screen.
    deadline = monotonic() + 5
    while ui.window_id is not None and xbmcgui.getCurrentWindowId() == ui.window_id:
        if monitor.waitForAbort(0.025) or monotonic() >= deadline:
            xbmc.log("[Mosaic] Window exit interrupted", xbmc.LOGWARNING)
            return None
    return None if monitor.abortRequested() else ui.target
