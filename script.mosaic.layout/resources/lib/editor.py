"""Directional controller. Called only by the script pump, including native choosers."""

from time import monotonic

from .grid import FOOTPRINTS, Grid, focus
from .layout import BY_KEY
from .presets import PRESETS
from .renderer import (ADD, ARRANGE, EDIT, FIRST, KEYS, PRESETS_BUTTON, REDUCE, REMOVE,
                       RESIZE, TOOLS, UNDO, TileScene)


class Launcher:
    def __init__(self, window, store, media, services, return_key=''):
        self.window, self.store, self.media, self.services = window, store, media, services
        state, self.notice = store.load()
        self.grid = Grid(state)
        self.key = return_key if state.tile(return_key) else next((t.key for t in state.tiles), None)
        self.bar = None if self.key else EDIT
        self.editing = self.done = False
        self.proposal = ''
        self.before = self.target = self.scene = self.native_focus = None
        self.widgets = {}
        self.owns_window = lambda: True
        self.focus_check = 0.0

    def refresh(self, force=False):
        for tile in self.grid.preview.tiles:
            if tile.key in self.services.empty and (force or tile.key not in self.widgets):
                self.widgets[tile.key] = self.services.items(tile.key)

    def draw(self):
        scene = self.scene
        if scene is None:
            return
        state = self.grid.preview
        if self.key is None or state.tile(self.key) is None:
            self.key = next((t.key for t in state.tiles), None)
        if self.key is None and self.bar is None:
            self.bar = ADD if self.editing and not self.grid.pending else EDIT
        front = self.key if self.bar is None else None
        scene.sync(state, front, self.widgets, self.services.empty, monotonic())
        held = self.grid.held
        if held is not None:
            mode, hint = 'MOVE  /  ' + BY_KEY[held].label, 'Arrows move one cell.   Select to place.   Back to cancel.'
        elif self.proposal:
            mode, hint = 'PREVIEW', self.proposal + '   Select to save.   Back to cancel.'
        elif self.editing:
            mode, hint = 'EDIT HOME', 'Select a tile to move it.   Up from the top row for tools.   Back to finish.'
        else:
            mode, hint = 'LAUNCHER', 'Select to open.   Up from the top row for Edit Home.'
        if not state.tiles and not self.grid.pending:
            hint = 'Your home is empty.   Choose Add or Presets.' if self.editing else 'Your home is empty.   Select Edit Home to add tiles.'
        for name, value in {'Mode': mode, 'Hint': self.notice or hint, 'Editing': '1' if self.editing else '',
                            'Pending': '1' if self.grid.pending else '',
                            'EditLabel': ('Save change' if self.proposal and not state.tiles else
                                          'Exit edit' if self.editing else 'Edit Home'),
                            'MotionLabel': 'Reduce motion: ' + ('On' if state.reduced_motion else 'Off')}.items():
            scene.prop(name, value)
        if self.bar is not None:
            dest = self.bar
        else:
            assert self.key is not None
            dest = FIRST + KEYS.index(self.key)
        if dest != self.native_focus:
            self.window.setFocusId(dest)
            self.native_focus = dest
            # setFocusId posts a message. A just-revealed hit target may not
            # yet have evaluated its XML visibility on that GUI frame.
            self.focus_check = monotonic() + 0.075

    def settle_focus(self, now):
        if self.focus_check and now >= self.focus_check:
            self.focus_check = 0.0
            if self.window.getFocusId() != self.native_focus:
                self.window.setFocusId(self.native_focus)

    def direction(self, direction):
        if self.grid.held:
            result = self.grid.move(direction)
            if not result:
                self.notice = 'Blocked: ' + result.reason + '   Back to cancel.'
        elif self.grid.pending:
            return  # proposal remains visible until Select or Back
        elif self.bar is not None:
            tools = TOOLS if self.editing else (EDIT, REDUCE)
            if direction == 'down' and self.key:
                self.bar = None
            elif direction in ('left', 'right'):
                n = tools.index(self.bar) + (1 if direction == 'right' else -1)
                self.bar = tools[max(0, min(len(tools)-1, n))]
        elif self.key is not None:
            dest = focus(self.grid.preview, self.key, direction)
            if dest:
                self.key = dest
            elif direction == 'up':
                self.bar = RESIZE if self.editing else EDIT

    def toggle_edit(self):
        self.editing = not self.editing
        self.bar = None if self.key else (ADD if self.editing else EDIT)
        if not self.editing:
            self.refresh(force=True)

    def commit(self):
        try:
            self.grid.commit(self.store.save)
        except OSError:
            self.notice = 'Could not save.   Select to retry.   Back to cancel.'
            return
        self.proposal = ''
        self.before = None
        self.bar = None if self.grid.preview.tiles else (ADD if self.editing else EDIT)

    def stage(self, result, title, key=None):
        if not result:
            self.notice = result.reason
            return
        self.before = self.key
        self.key, self.bar, self.proposal = key or self.key, None, title
        self.refresh()

    def choose_key(self, caption, keys):
        if not keys:
            self.notice = 'No tiles available for this action.'
            return None
        idx = self.services.choose(caption, [BY_KEY[k].label for k in keys],
                                   keys.index(self.key) if self.key in keys else 0)
        return keys[idx] if 0 <= idx < len(keys) else None

    def tool(self, id_):
        grid = self.grid
        state = grid.committed
        keys = [tile.key for tile in state.tiles]
        if id_ == EDIT:
            self.toggle_edit()
        elif id_ == REDUCE:
            self.stage(grid.set_reduced_motion(not state.reduced_motion), 'Change motion preference?')
            self.commit()
        elif id_ == UNDO:
            try:
                self.notice = 'Last change undone.' if grid.undo(self.store.save) else 'Nothing to undo in this session.'
                self.refresh()
            except OSError:
                self.notice = 'Could not save undo.   Select to retry.'
        elif id_ == ARRANGE:
            self.stage(grid.arrange(), 'Compact this arrangement?')
        elif id_ == PRESETS_BUTTON:
            idx = self.services.choose('Choose a home layout', [p[0] for p in PRESETS], 0)
            if 0 <= idx < len(PRESETS):
                name, preset = PRESETS[idx]
                self.stage(grid.apply_preset(preset), 'Apply the ' + name + ' layout?')
        elif id_ == ADD:
            key = self.choose_key('Add tile', [k for k in KEYS if k not in keys])
            if key:
                self.stage(grid.add(key), 'Add ' + BY_KEY[key].label + '?', key)
        elif id_ == REMOVE:
            key = self.choose_key('Remove tile', keys)
            if key:
                self.stage(grid.remove(key), 'Remove ' + BY_KEY[key].label + '?')
        elif id_ == RESIZE:
            key = self.choose_key('Resize tile', keys)
            if key:
                tile = state.tile(key)
                if tile is None:
                    return
                sizes = [f'{w} × {h}' for w, h in FOOTPRINTS]
                idx = self.services.choose('Size for ' + BY_KEY[key].label, sizes,
                                           FOOTPRINTS.index((tile.width, tile.height)))
                if 0 <= idx < len(sizes):
                    result = grid.resize(key, *FOOTPRINTS[idx], relocate=True)
                    title = f'{BY_KEY[key].label}: {sizes[idx]}.'
                    for other in grid.preview.tiles:
                        if other.key != key and other != state.tile(other.key):
                            title += '   Moves ' + BY_KEY[other.key].label + '.'
                    self.stage(result, title, key)

    def select(self):
        if self.grid.pending:
            self.commit()
        elif self.bar is not None:
            self.tool(self.bar)
        elif self.key is None:
            return
        elif self.editing:
            self.grid.pickup(self.key)
        elif self.key in self.services.empty:
            self.services.browse(self.key, self.widgets[self.key])
            if self.owns_window():
                self.refresh(force=True)
        else:
            self.notice = self.services.unavailable(self.key)
            if not self.notice:
                self.target, self.done = self.key, True

    def handle(self, event, value=None):
        if event == 'init':
            self.scene = TileScene(self.window, self.media)
            self.native_focus = None
            self.refresh(force=True)
        elif self.scene is None:
            return
        else:
            self.notice = ''
            if event == 'direction':
                self.direction(value)
            elif event == 'pointer':
                # A click during preview can confirm only on the selected tile.
                if self.grid.pending and value != self.native_focus:
                    return
                if value in (TOOLS if self.editing else (EDIT, REDUCE)):
                    self.bar = value
                elif FIRST <= value < FIRST+len(KEYS) and self.grid.preview.tile(KEYS[value-FIRST]):
                    self.bar, self.key = None, KEYS[value-FIRST]
                else:
                    return
                self.native_focus = None
                self.select()
            elif event == 'select':
                self.select()
            elif event == 'back':
                if self.grid.pending:
                    self.key = self.grid.cancel() or self.before or self.key
                    self.proposal, self.before, self.bar = '', None, None
                elif self.editing:
                    self.toggle_edit()
                else:
                    self.done = True
        if not self.owns_window():
            # A modal may have started playback or a global key may have
            # switched windows. Never access deinitialised native controls.
            self.target, self.done = None, True
        elif not self.done:
            self.draw()
