"""Remote controller; dialogs and retained controls are used only from the script pump."""

from dataclasses import replace
import json
from time import monotonic

from . import adding, styles
from .canvas import MAX_PAGES, THEMES, Canvas
from .canvasstore import ART_MODES, DYNAMIC, NAMED, reference, text, pack_path
from .grid import FOOTPRINTS
from .layout import BY_KEY
from .presets import PRESETS
from .renderer import (CANVAS_MENU, EDIT, FIRST, KEYS, PROXY, REDUCE, RESIZE, TILE_MENU,
                       TOOLS, UNDO, TileScene)

KINDS = (('Movie', 'movie'), ('TV show', 'tvshow'), ('Episode', 'episode'), ('Actor', 'actor'),
         ('Director', 'director'), ('Clock', 'clock'), ('Heading', 'heading'), ('Color', 'color'),
         ('Album', 'album'), ('Song', 'song'), ('Music video', 'musicvideo'), ('Recording', 'recording'),
         ('Writer', 'writer'), ('Music artist', 'music-artist'), ('Movie set', 'set'), ('Genre', 'genre'),
         ('Studio', 'studio'), ('Date', 'date'), ('Library statistics', 'library-stats'),
         ('Now playing', 'now-playing'), ('Random movie', 'random-movie'), ('Random TV show', 'random-show'),
         ('Weather', 'weather'), ('Next episode', 'next-episode'), ('Spacer', 'spacer'))


def actions(kind):
    if kind in ('movie', 'episode', 'song', 'recording', 'musicvideo'):
        return ('info', 'play', 'resume', 'none')
    if kind == 'album':
        return ('browse', 'play', 'resume', 'info', 'none')
    if kind in ('tvshow', 'music-artist'):
        return ('browse', 'info', 'none')
    if kind in NAMED or kind == 'shortcut':
        return ('browse', 'none')
    if kind in DYNAMIC:
        return ('none', 'info') if kind in ('clock', 'date') else ('info', 'none')
    return ('none',)


class Launcher:
    def __init__(self, window, store, media, services, return_key=''):
        self.window, self.store, self.media, self.services = window, store, media, services
        book, self.notice = store.load()
        self.grid = Canvas(book)
        initial = book.page.navigable()
        self.key = return_key if initial.tile(return_key) else book.page.focus
        self.bar = None
        self.editing = self.done = False
        self.proposal = ''
        self.target = self.scene = self.native_focus = None
        self.widgets, self.views, self.view_refs = {}, {}, {}
        self.owns_window = lambda: True
        self.focus_check = 0.0
        self.deadlines = {}
        self.next_poll = float('inf')
        self.slide = 1
        self.copied_appearance: dict | None = None

    def session(self):
        # Never expose an uncommitted transfer through the Home return path.
        book = self.grid.saved
        return json.dumps([book.active, {p.id: p.focus for p in book.pages}])

    def restore_session(self, raw):
        if not raw or len(raw) > 4096:
            return
        try:
            active, keys = json.loads(raw)
        except (TypeError, ValueError, RecursionError):
            return
        book = self.grid.book
        if not isinstance(keys, dict) or active not in [p.id for p in book.pages]:
            return
        pages = tuple(replace(p, focus=keys[p.id]) if p.grid.tile(keys.get(p.id)) else p for p in book.pages)
        self.grid.saved = self.grid.book = replace(book, pages=pages, active=active)
        self.key = self.grid.page.focus

    def refresh(self, force=False, now=None):
        page = self.grid.page
        now = monotonic() if now is None else now
        changed = False
        dynamic = {}
        for tile in page.grid.tiles:
            key = tile.key
            if key in self.services.empty and (force or key not in self.widgets):
                self.widgets[key] = self.services.items(key)
            elif key not in BY_KEY:
                ref = page.specs[key]['content']
                if (self.view_refs.get(key) != ref or now >= self.deadlines.get(key, float('inf'))
                        or force and key not in self.deadlines):
                    interval = self.services.refresh_interval(ref)
                    kind = ref['kind']
                    if interval:
                        if kind not in dynamic:
                            dynamic[kind] = self.services.describe(ref)
                        view = dynamic[kind]
                        self.deadlines[key] = now + interval
                    else:
                        view = self.services.describe(ref)
                        self.deadlines.pop(key, None)
                    changed |= view != self.views.get(key)
                    self.views[key] = view
                    self.view_refs[key] = ref
        # Bound the cache even over a long add/remove session.
        for key in tuple(self.views):
            if key not in page.specs:
                del self.views[key], self.view_refs[key]
                self.deadlines.pop(key, None)
        self.next_poll = min(self.deadlines.values(), default=float('inf'))
        return changed

    def tick(self, now):
        if now >= self.next_poll and self.refresh(now=now):
            self.draw()
        if self.scene is not None:
            self.scene.settle_backdrop(now)

    def label(self, key):
        return BY_KEY[key].label if key in BY_KEY else self.views[key].title or self.view_refs[key]['kind'].title()

    def draw(self):
        scene, grid = self.scene, self.grid
        if scene is None:
            return
        page = grid.page
        self.refresh()
        nav = page.navigable(self.editing)
        if not nav.tile(self.key):
            self.key = page.focus if nav.tile(page.focus) else next((t.key for t in nav.tiles), None)
        grid.remember(self.key)
        front = self.key if self.bar is None else None
        scene.sync(page, front, self.views, self.widgets, self.services.empty, monotonic(), self.slide, self.editing)
        if grid.held:
            mode, hint = 'MOVE  /  ' + self.label(grid.held), 'Arrows move.   Select to place.   Back to cancel.'
        elif self.proposal:
            mode, hint = 'PREVIEW', self.proposal + '   Select to save.   Back to cancel.'
        elif self.editing:
            mode, hint = 'EDIT HOME', 'Select a tile to move.   Up for tools.   Back to finish.'
        else:
            mode, hint = 'LAUNCHER', 'Select to open.   Left or Right at the edge changes page.   Up for Edit Home.'
        if self.key is None and not grid.pending:
            hint = 'Left or Right changes page.   Up for tools.   Select to add tiles.'
        props = {'Mode': mode, 'Hint': self.notice or hint, 'Editing': '1' if self.editing else '',
                 'Pending': '1' if grid.pending else '', 'EditLabel': 'Exit edit' if self.editing else 'Edit Home',
                 'MotionLabel': 'Reduce motion: ' + ('On' if page.grid.reduced_motion else 'Off'),
                 'PageName': page.name, 'PageNumber': f'Page {grid.book.pages.index(grid.page)+1} of {len(grid.book.pages)}',
                 'Proxy': '1' if self.key is None else ''}
        for name, value in props.items():
            scene.prop(name, value)
        dest = self.bar or (PROXY if self.key is None else FIRST + scene.slots[self.key])
        if dest != self.native_focus:
            self.window.setFocusId(dest)
            self.native_focus = dest
            self.focus_check = monotonic() + 0.075

    def settle_focus(self, now):
        if self.focus_check and now >= self.focus_check:
            self.focus_check = 0.0
            if self.window.getFocusId() != self.native_focus:
                self.window.setFocusId(self.native_focus)

    def direction(self, direction):
        grid = self.grid
        if direction in ('left', 'right'):
            self.slide = 1 if direction == 'right' else -1
        if grid.held:
            result = grid.move(direction)
            if not result:
                self.notice = 'Blocked: ' + result.reason + '   Back to cancel.'
        elif grid.pending:
            return
        elif self.bar is not None:
            tools = TOOLS if self.editing else (EDIT, REDUCE)
            if direction == 'down':
                self.bar = None
            elif direction in ('left', 'right'):
                n = tools.index(self.bar) + self.slide
                self.bar = tools[max(0, min(len(tools)-1, n))]
        else:
            old = grid.page.id
            dest = grid.navigate(self.key, direction, self.editing)
            if dest or old != grid.page.id:
                self.key = dest
            elif direction == 'up':
                self.bar = (RESIZE if self.key else TILE_MENU) if self.editing else EDIT

    def toggle_edit(self):
        self.editing = not self.editing
        self.bar = None if self.key or not self.editing else TILE_MENU
        if not self.editing:
            self.refresh(force=True)

    def commit(self):
        try:
            self.grid.commit(self.store.save)
        except (OSError, ValueError):
            self.notice = 'Could not save.   Select to retry.   Back to cancel.'
            return
        self.proposal, self.bar = '', None

    def stage(self, result, title, key=None):
        if not result:
            self.notice = result.reason
            return
        self.key, self.bar, self.proposal = key or self.grid.page.focus, None, title

    def choose(self, caption, options, selected=0):
        if not options:
            self.notice = 'No choices available in this profile.'
            return None
        i = self.services.choose(caption, list(options), selected)
        return i if 0 <= i < len(options) else None

    def choose_key(self, caption, keys):
        idx = self.choose(caption, [self.label(k) for k in keys], keys.index(self.key) if self.key in keys else 0)
        return keys[idx] if idx is not None else None

    def appearance(self, old, background=False, caption='Tile appearance'):
        options = (['Background source', 'Theme', 'Resource image', 'Backdrop shade', 'Clear overrides'] if background else
                   ['Style preset', 'Accent', 'Theme', 'Artwork mode', 'Resource image', 'Show metadata',
                    'Finishing touches', 'Clear overrides'])
        i = self.choose('Page background' if background else caption, options)
        if i is None:
            return None
        style = dict(old)
        setting = options[i]
        if setting == 'Clear overrides':
            return {'scene': old['scene']} if background and 'scene' in old else {}
        if setting == 'Resource image':
            if 'pack' in style:
                item = self.choose(setting, ['Choose installed image', 'Use default'])
                if item is None:
                    return None
                if item == 1:
                    del style['pack']
                    return style
            uri = self.services.pick_resource()
            if not pack_path(uri):
                return None
            style['pack'] = uri
            return style
        if setting == 'Finishing touches':
            options = ['Artwork framing', 'Backdrop shade', 'Progress and watched']
            detail = self.choose(setting, options)
            if detail is None:
                return None
            setting = options[detail]
        key, values = {
            'Style preset': ('preset', styles.TILE_ENUMS['preset']), 'Theme': ('theme', THEMES),
            'Artwork mode': ('art', ART_MODES), 'Accent': ('accent', styles.TILE_ENUMS['accent']),
            'Background source': ('mode', styles.BACKGROUND_ENUMS['mode']),
            'Artwork framing': ('fit', styles.TILE_ENUMS['fit']), 'Backdrop shade': ('shade', styles.TILE_ENUMS['shade']),
            'Show metadata': ('metadata', (True, False)), 'Progress and watched': ('indicators', (True, False)),
        }[setting]
        if key in ('metadata', 'indicators'):
            labels = ['Show', 'Hide']
        elif key == 'mode':
            labels = ['Static background', 'Focused tile fanart']
        else:
            labels = [str(v) if key == 'art' else str(v).capitalize() for v in values]
        item = self.choose(setting, labels + ['Use default'], values.index(old[key]) if key in old else len(values))
        if item is None:
            return None
        if item == len(values):
            style.pop(key, None)
        else:
            style[key] = values[item]
            if key == 'theme':
                style.pop('pack', None)
        return style

    def pick_content(self):
        idx = self.choose('Content type', [name for name, _ in KINDS])
        if idx is None:
            return None
        label, kind = KINDS[idx]
        style = {}
        if kind == 'heading':
            value = self.services.input('Heading text', '')
            if not value:
                return None
            ref = {'kind': kind, 'text': value}
        elif kind in DYNAMIC or kind == 'spacer':
            ref = {'kind': kind}
        elif kind == 'color':
            selected = self.choose('Tile color', THEMES)
            if selected is None:
                return None
            ref, style = {'kind': kind}, {'theme': THEMES[selected]}
        else:
            rows = self.services.choices(kind)
            item = self.choose(label, [name for name, _ in rows])
            if item is None:
                return None
            ref = rows[item][1]
        try:
            reference(ref)
        except ValueError:
            self.notice = 'This item has an unsupported content reference.'
            return None
        return ref, style

    def tile_menu(self):
        grid, page = self.grid, self.grid.page
        keys = [t.key for t in page.grid.tiles]
        item = self.choose('Tile', ['Add shortcut or widget', 'Add content tile', 'Change content',
                                    'Change action', 'Change appearance', 'Remove tile',
                                    'Duplicate custom tile', 'Copy appearance', 'Paste appearance'])
        if item is None:
            return
        if item == 0:
            key = self.choose_key('Add shortcut or widget', [k for k in KEYS if k not in keys])
            if key:
                self.stage(grid.grid_edit('add', key), 'Add '+self.label(key)+'?', key)
            return
        if item == 1:
            choice = self.pick_content()
            if choice is not None:
                self.add_content(*choice)
            return
        if item == 2:
            key = self.choose_key('Change content', [k for k in keys if k not in BY_KEY])
            if key is None:
                return
            choice = self.pick_content()
            if choice is None:
                return
            ref, style = choice
            old = page.specs.get(key, {})
            allowed = actions(ref['kind'])
            action = old.get('action') if old.get('action') in allowed else allowed[0]
            spec = {'content': ref, 'action': action, 'appearance': {**old.get('appearance', {}), **style}}
            specs = {**page.specs, key: spec}
            self.stage(grid.update_page(specs=specs), 'Use this content?', key)
            return
        if item == 8 and self.copied_appearance is None:
            self.notice = 'Copy a tile appearance first.'
            return
        key = self.choose_key('Choose tile', [k for k in keys if k not in BY_KEY] if item == 6 else keys)
        if key is None:
            return
        title = self.label(key)
        if item == 5:
            self.stage(grid.grid_edit('remove', key), 'Remove '+title+'?')
            return
        if item == 6:
            result, new_key = grid.duplicate_tile(key)
            self.stage(result, 'Duplicate '+title+'?', new_key)
            return
        spec = dict(page.specs.get(key, {'content': {'kind': 'shortcut', 'key': key}, 'action': 'browse', 'appearance': {}}))
        if item == 7:
            self.copied_appearance = dict(spec['appearance'])
            self.notice = 'Tile appearance copied.'
            return
        if item == 8:
            spec['appearance'] = dict(self.copied_appearance or {})
            self.stage(grid.update_page(specs={**page.specs, key: spec}), 'Apply copied appearance?', key)
            return
        if item == 3:
            options = actions(spec['content']['kind'])
            action = self.choose('Select action for '+title, options, options.index(spec['action']) if spec['action'] in options else 0)
            if action is None:
                return
            spec['action'] = options[action]
            caption = f'Use {options[action]} for {title}?'
        else:
            style = self.appearance(spec['appearance'])
            if style is None:
                return
            spec['appearance'] = style
            caption = 'Use this appearance for '+title+'?'
        self.stage(grid.update_page(specs={**page.specs, key: spec}), caption, key)

    def add_content(self, ref, style):
        try:
            preview = self.services.choose_add(self.grid.book, ref)
        except adding.AddError as error:
            self.notice = str(error)
            return
        if preview is None:
            return
        key = preview.tile_ids[0]
        book = replace(preview.book, active=preview.page_id)
        page = book.page
        spec = page.specs[key]
        if style:
            spec = {**spec, 'appearance': {**spec['appearance'], **style}}
            book = book.update(replace(page, specs={**page.specs, key: spec}))
        noun = 'this page' if len(preview.tile_ids) > 1 else 'this tile'
        self.stage(self.grid.stage(book), f'Add {noun}?', key)

    def canvas_menu(self):
        grid, page = self.grid, self.grid.page
        item = self.choose('Canvas', ['Add page', 'Rename page', 'Reorder page', 'Remove page', 'Page background',
                                     'Default tile appearance', 'Arrange tiles', 'Page preset',
                                     'Wrap pages: '+('On' if grid.book.wrap else 'Off'), 'Page theme', 'Duplicate page'])
        if item in (0, 1):
            if item == 0 and len(grid.book.pages) >= MAX_PAGES:
                self.notice = 'The canvas already has eight pages.'
                return
            name = self.services.input('Page name', page.name if item else f'Page {len(grid.book.pages)+1}').strip()
            if not name:
                return
            if not text(name, 64):
                self.notice = 'Use a page name of up to 64 printable characters.'
                return
            if item == 1:
                self.stage(grid.update_page(name=name), 'Rename this page?')
            else:
                template = self.choose('New page layout', ['Blank', 'Clock, music and pictures'])
                if template is not None:
                    self.stage(grid.add_page(name, sample=bool(template)), 'Add this page?')
        elif item == 2:
            idx = self.choose('New page position', [f'{n}. {p.name}' for n, p in enumerate(grid.book.pages, 1)],
                              grid.book.pages.index(page))
            if idx is not None:
                self.stage(grid.reorder(idx), 'Save this page order?')
        elif item == 3:
            self.stage(grid.remove_page(), f'Remove {page.name} and its tiles?')
        elif item in (4, 5):
            key = 'background' if item == 4 else 'defaults'
            style = self.appearance(getattr(page, key), background=item == 4, caption='Default tile appearance')
            if style is not None:
                self.stage(grid.update_page(**{key: style}), 'Apply this page background?' if item == 4 else 'Apply these tile defaults?')
        elif item == 6:
            self.stage(grid.grid_edit('arrange'), 'Compact this page?')
        elif item == 7:
            idx = self.choose('Choose a page layout', [p[0] for p in PRESETS])
            if idx is not None:
                name, preset = PRESETS[idx]
                self.stage(grid.grid_edit('apply_preset', preset), 'Apply the '+name+' layout?')
        elif item == 8:
            self.stage(grid.stage(replace(grid.book, wrap=not grid.book.wrap)), 'Change page wrapping?')
        elif item == 9:
            scenes = tuple(styles.SCENES)
            names = [styles.SCENES[s][0] for s in scenes] + ['Reset theme']
            current = page.background.get('scene')
            idx = self.choose('Page theme', names, scenes.index(current) if current in scenes else len(scenes))
            if idx is not None:
                bg = styles.with_scene(page.background, scenes[idx] if idx < len(scenes) else None)
                self.stage(grid.update_page(background=bg), names[idx]+'?')
        elif item == 10:
            self.stage(grid.duplicate_page(), 'Duplicate this page?')

    def tool(self, id_):
        grid = self.grid
        if id_ == EDIT:
            self.toggle_edit()
        elif id_ == REDUCE:
            self.stage(grid.set_motion(not grid.preview.reduced_motion), 'Change motion preference?')
            self.commit()
        elif id_ == TILE_MENU:
            self.tile_menu()
        elif id_ == CANVAS_MENU:
            self.canvas_menu()
        elif id_ == UNDO:
            try:
                if grid.undo(self.store.save):
                    self.key, self.notice = grid.page.focus, 'Last change undone.'
                else:
                    self.notice = 'Nothing to undo in this session.'
            except (ValueError, OSError):
                self.notice = 'Could not save undo.   Select to retry.'
        elif id_ == RESIZE:
            state = grid.preview
            key = self.choose_key('Resize tile', [t.key for t in state.tiles])
            if key:
                tile = state.tile(key)
                sizes = [f'{w} × {h}' for w, h in FOOTPRINTS]
                idx = self.choose('Size for '+self.label(key), sizes, FOOTPRINTS.index((tile.width, tile.height)))
                if idx is not None:
                    result = grid.grid_edit('resize', key, *FOOTPRINTS[idx], relocate=True)
                    caption = f'{self.label(key)}: {sizes[idx]}.'
                    for other in grid.preview.tiles:
                        if other.key != key and other != state.tile(other.key):
                            caption += '   Moves ' + self.label(other.key) + '.'
                    self.stage(result, caption, key)

    def select(self):
        if self.grid.pending:
            self.commit()
        elif self.bar is not None:
            self.tool(self.bar)
        elif self.key is None:
            if self.editing:
                self.tile_menu()
            else:
                self.toggle_edit()
        elif self.editing:
            self.grid.pickup(self.key)
        elif self.key not in BY_KEY:
            spec = self.grid.page.specs[self.key]
            self.notice = self.services.open_item(spec['content'], spec['action']) or ''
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
            self.scene = TileScene(self.window, self.media, self.services.available)
            self.native_focus = None
            self.refresh(force=True)
        elif self.scene is None:
            return
        else:
            self.notice = ''
            if event == 'direction':
                self.direction(value)
            elif event == 'pointer':
                if self.grid.pending and value != self.native_focus:
                    return
                if value in (TOOLS if self.editing else (EDIT, REDUCE)):
                    self.bar = value
                elif value == PROXY and self.key is None:
                    self.bar = None
                else:
                    key = next((k for k, i in self.scene.slots.items() if FIRST+i == value), None)
                    if not self.grid.page.navigable(self.editing).tile(key):
                        return
                    self.bar, self.key = None, key
                self.native_focus = None
                self.select()
            elif event == 'select':
                self.select()
            elif event == 'back':
                if self.grid.pending:
                    self.slide *= -1
                    self.key, self.proposal, self.bar = self.grid.cancel(), '', None
                elif self.editing:
                    self.toggle_edit()
                else:
                    self.done = True
        if not self.owns_window():
            self.target, self.done = None, True
        elif not self.done:
            self.draw()
