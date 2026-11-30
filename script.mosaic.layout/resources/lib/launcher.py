"""One full-screen native focus graph; all layout mutations run on the script pump."""

from __future__ import annotations

from collections import deque
from pathlib import Path
from time import monotonic
from uuid import uuid4

import xbmc
import xbmcgui

from .layout import BY_KEY, DEFAULT_ORDER, Layout

XML = "MosaicHome.xml"
FIRST = 300
EDIT = 210
REDUCE = 211
FACE = 500
FRONT = 520
TRAVEL = 0.180  # wall-clock seconds, independent of event/refresh rate
# Kodi's ActionIDs: ParentDir, PreviousMenu, NavBack (keymaps choose the action).
BACK_ACTIONS = (9, 10, 92)


class Flight:
    def __init__(self, start, end, now):
        self.start, self.end, self.since = start, end, now

    def sample(self, now):
        t = min(1.0, max(0.0, (now - self.since) / TRAVEL))
        ease = t * t * (3.0 - 2.0 * t)
        return tuple(a + (b - a) * ease for a, b in zip(self.start, self.end))


class TileScene:
    """Fixed native hit targets; one movable visual group per identity and a top face."""

    def __init__(self, window, media, order):
        self.window = window
        self.media = media
        self.groups = {key: window.getControl(FACE + i) for i, key in enumerate(DEFAULT_ORDER)}
        self.overlay = window.getControl(FRONT)
        self.anchors = [tuple(window.getControl(FIRST + i).getPosition()) for i in range(len(order))]
        self.rendered: dict[str, tuple[int, int]] = {}
        self.flights: dict[str, Flight] = {}
        self.front: str | None = None
        window.clearProperty("Mosaic.Front")
        for i, key in enumerate(DEFAULT_ORDER):
            self.bind("Face{}".format(i), key)
        self.arrange(order, monotonic(), snap=True)

    def bind(self, prefix, key):
        tile = BY_KEY[key]
        prop = "Mosaic." + prefix + "."
        self.window.setProperty(prop + "Title", tile.label)
        self.window.setProperty(prop + "Section", tile.section)
        self.window.setProperty(prop + "Icon", str(self.media / ("mosaic-" + key + ".png")))

    def foreground(self, key):
        if key != self.front:
            if key is not None:
                self.bind("Front", key)
                self.overlay.setPosition(*self.rendered[key])
            self.front = key
            self.window.setProperty("Mosaic.Front", "" if key is None else str(DEFAULT_ORDER.index(key)))

    def position(self, key, point):
        xy = round(point[0]), round(point[1])
        if xy != self.rendered.get(key):
            self.groups[key].setPosition(*xy)
            if key == self.front:
                self.overlay.setPosition(*xy)
            self.rendered[key] = xy

    def arrange(self, order, now, snap=False):
        for key, end in zip(order, self.anchors):
            flight = self.flights.get(key)
            if snap:
                self.flights.pop(key, None)
                self.position(key, end)
            elif flight is None or flight.end != end:
                start = flight.sample(now) if flight else self.rendered[key]
                if start != end:
                    self.flights[key] = Flight(start, end, now)
                else:
                    self.flights.pop(key, None)
                    self.position(key, end)

    def frame(self, now):
        for key, flight in tuple(self.flights.items()):
            if now >= flight.since + TRAVEL:
                self.position(key, flight.end)
                del self.flights[key]
            else:
                self.position(key, flight.sample(now))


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
    def __init__(self, window, store, media, profile):
        self.window = window
        self.store = store
        order, self.notice = store.load()
        self.layout = Layout(order)
        self.last_slot = 0
        self.window_id = None
        self.done = False
        self.target = None
        self.media = media
        self.scene: TileScene | None = None
        self.shown: dict[str, str] = {}
        # Presence-only preference; layout.json stays exclusively owned by LayoutStore.
        self.flag = profile / "reduce-motion" if profile.is_absolute() else None
        try:
            self.reduced = self.flag is not None and self.flag.is_file()
        except OSError:
            self.reduced = False

    def draw_slot(self, slot):
        self.window.setProperty("Mosaic.Slot{}.Title".format(slot), BY_KEY[self.layout.order[slot]].label)

    def toggle_motion(self):
        assert self.scene is not None
        self.reduced = not self.reduced
        self.notice = ""
        if self.reduced:
            self.scene.arrange(self.layout.order, monotonic(), snap=True)
        try:
            if self.flag is None:
                raise OSError("profile not local")
            if self.reduced:
                self.flag.parent.mkdir(parents=True, exist_ok=True)
                self.flag.touch()
            else:
                self.flag.unlink(missing_ok=True)
        except OSError:
            self.notice = "Motion preference applies until you leave Home."
        self.draw_mode()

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
        fields = {"PickedSlot": "" if held is None else str(held), "Mode": mode,
                  "Hint": self.notice or hint, "EditLabel": "Finish editing" if self.layout.editing else "Edit Home",
                  "MotionLabel": "Reduce motion: " + ("On" if self.reduced else "Off")}
        for key, text in fields.items():
            if self.shown.get(key) != text:
                self.window.setProperty("Mosaic." + key, text)
                self.shown[key] = text

    def focus(self, slot):
        assert self.scene is not None
        if self.layout.held is not None and self.layout.held != slot:
            old = self.layout.held
            if not self.layout.move_to(slot):
                # Pointer jumps are not spatial moves. Restore the carried tile.
                self.window.setFocusId(FIRST + old)
                return
            self.draw_slot(old)
            self.draw_slot(slot)
            self.scene.arrange(self.layout.order, monotonic(), snap=self.reduced)
            self.notice = ""
            self.draw_mode()
        self.last_slot = slot
        self.scene.foreground(self.layout.order[slot])

    def handle(self, event, value):
        layout = self.layout
        if event == "init":
            self.scene = TileScene(self.window, self.media, layout.order)
            self.shown.clear()
            for slot in range(len(layout.order)):
                self.draw_slot(slot)
            self.draw_mode()
            focused = self.window.getFocusId() - FIRST
            if 0 <= focused < len(layout.order):
                self.focus(focused)
        elif self.scene is None:
            return  # native default focus may be queued before onInit
        elif event == "back":
            self.notice = ""
            if layout.held is not None:
                origin = layout.cancel()
                for slot in range(len(layout.order)):
                    self.draw_slot(slot)
                self.scene.arrange(layout.order, monotonic(), snap=self.reduced)
                self.scene.foreground(layout.order[origin])
                self.window.setFocusId(FIRST + origin)
            elif layout.editing:
                layout.toggle_edit()
            else:
                self.done = True
                return
            self.draw_mode()
        elif value in (EDIT, REDUCE):
            if layout.held is not None:
                self.window.setFocusId(FIRST + layout.held)
            elif event == "focus":
                self.scene.foreground(None)
            elif event == "click" and value == REDUCE:
                self.toggle_motion()
            elif event == "click":
                layout.toggle_edit()
                self.notice = ""
                self.draw_mode()
                # Enter on a tile with a valid Right neighbour, even if Edit
                # was reached via Up from the right edge. This is focus only.
                self.window.setFocusId(FIRST if layout.editing else FIRST + self.last_slot)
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
                    self.scene.foreground(layout.order[slot])
                elif layout.held == slot:
                    try:
                        layout.place(self.store.save)
                    except OSError:
                        self.notice = "Couldn't save this layout.   Select to retry.   Back to cancel."
                        xbmc.log("[Mosaic] Could not replace the profile layout", xbmc.LOGWARNING)
                self.draw_mode()


def run_window(addon_path, store, profile):
    monitor = xbmc.Monitor()
    window = MosaicWindow(XML, addon_path, "Default", "1080i")
    window.events = deque()
    media = Path(addon_path) / "resources" / "skins" / "Default" / "media"
    ui = Launcher(window, store, media, profile)
    marker = uuid4().hex
    # show() makes this WindowXML the active full-screen window just as doModal()
    # would, but leaves the script free to service callbacks and perform writes
    # outside them. Monitor waits yield to Kodi and respect shutdown.
    window.show()
    try:
        # Omega show() sends a synchronous activation message. Own only the
        # marked foreground XML, including on init failures and early exits.
        window.setProperty("Mosaic.Launcher", marker)
        active = xbmcgui.getCurrentWindowId()
        if xbmcgui.Window(active).getProperty("Mosaic.Launcher") != marker:
            return None
        ui.window_id = active
        deadline = monotonic() + 8
        while not ui.done and not monitor.abortRequested():
            if xbmcgui.getCurrentWindowId() != active:
                return None
            for _ in range(len(window.events)):
                ui.handle(*window.events.popleft())
                if ui.done:
                    break
            if ui.scene is None and monotonic() >= deadline:
                xbmc.log("[Mosaic] Launcher did not initialise", xbmc.LOGWARNING)
                break
            if not ui.done:
                if ui.scene is not None and ui.scene.flights:
                    ui.scene.frame(monotonic())
                    monitor.waitForAbort(0.016)
                else:
                    monitor.waitForAbort(0.025)
    finally:
        if ui.window_id is not None and xbmcgui.getCurrentWindowId() == ui.window_id:
            window.close()
        else:
            ui.target = None

    # close() can post a window manager message. Do not race ActivateWindow or
    # release Home's reentry guard before the XML has actually left the screen.
    deadline = monotonic() + 5
    while ui.window_id is not None and xbmcgui.getCurrentWindowId() == ui.window_id:
        if monitor.waitForAbort(0.025) or monotonic() >= deadline:
            xbmc.log("[Mosaic] Window exit interrupted", xbmc.LOGWARNING)
            return None
    return None if monitor.abortRequested() else ui.target
