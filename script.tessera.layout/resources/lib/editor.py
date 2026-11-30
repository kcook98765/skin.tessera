"""Remote controller; dialogs and retained controls are used only from the script pump."""

from dataclasses import replace
from functools import lru_cache
from inspect import getattr_static
import json
from pathlib import Path
from time import monotonic
from types import SimpleNamespace

from . import adding, appearance_layers as layers, living, preview_options as options, styles
from .artwork_store import PendingImage, valid_id
from .canvas import MAX_PAGES, THEMES, Canvas
from .canvasstore import ART_MODES, DYNAMIC, LIVING, NAMED, SOURCE_KINDS, reference, text, pack_path
from .grid import FOOTPRINTS
from .layout import BY_KEY
from .presets import PRESETS
from .renderer import (CANVAS_MENU, EDIT, FIRST, GAPS, KEYS, PROXY, REDUCE, RESIZE, TILE_MENU,
                        TOOLS, UNDO, FOCUS_DELAY, TileScene, rect)
from .resource_paths import icon_path
from .templates import TEMPLATES
from .visual_selector import Row

KINDS = (('Kodi favourite', 'favourite'), ('Favourites collection', 'favourites'),
         ('Smart playlist', 'smart-playlist'), ('Installed video add-on', 'video-addon'),
         ('Rotating smart playlist', 'smart-playlist-mix'),
         ('Movie', 'movie'), ('TV show', 'tvshow'), ('Episode', 'episode'), ('Actor', 'actor'),
         ('Director', 'director'), ('Clock', 'clock'), ('Heading', 'heading'), ('Color', 'color'),
         ('Album', 'album'), ('Song', 'song'), ('Music video', 'musicvideo'), ('Recording', 'recording'),
         ('Writer', 'writer'), ('Music artist', 'music-artist'), ('Movie set', 'set'), ('Genre', 'genre'),
         ('Studio', 'studio'), ('Date', 'date'), ('Library statistics', 'library-stats'),
         ('Now playing', 'now-playing'), ('Random movie', 'random-movie'), ('Random TV show', 'random-show'),
         ('Recent movies', 'recently-added-movies'), ('Recent episodes', 'recently-added-episodes'),
         ('Weather', 'weather'), ('Next episode', 'next-episode'), ('Spacer', 'spacer'))

TILE_APPEARANCE = {
    'Tile background': ('Theme', 'Installed background image', 'Local background image',
                        'Background image opacity', 'Background shade'),
    'Media artwork': ('Media artwork mode', 'Artwork framing'),
    'Foreground image': ('Image source', 'Position', 'Size', 'Tint', 'Foreground opacity', 'Reset adjustments'),
    'Text and indicators': ('Show title', 'Accent', 'Show metadata', 'Progress and watched'),
}
LAYER_SETTINGS = {'Position': 'foreground_anchor', 'Size': 'foreground_size', 'Tint': 'foreground_tint',
                  'Foreground opacity': 'foreground_opacity', 'Background image opacity': 'background_opacity'}
ART_LABELS = {'auto': 'Auto', 'none': 'Media artwork off', 'fanart': 'Fanart backdrop', 'cover': 'Cover',
              'native': 'Native (same image as Auto)', 'clearlogo': 'Clear logo'}
ACTION_LABELS = {'browse': 'Open or browse', 'info': 'Show information', 'play': 'Play from start',
                 'resume': 'Resume if available', 'none': 'No action'}


def _image_exists(path):
    try:
        if '://' in path:
            from xbmcvfs import exists
            return exists(path)
        return Path(path).is_file()
    except (ImportError, OSError, RuntimeError, ValueError):
        return False


def actions(kind):
    if kind in LIVING:
        return ('info', 'none') if kind == 'random-show' else ('info', 'play', 'resume', 'none')
    if kind in ('movie', 'episode', 'song', 'recording', 'musicvideo'):
        return ('info', 'play', 'resume', 'none')
    if kind == 'album':
        return ('browse', 'play', 'resume', 'info', 'none')
    if kind in ('tvshow', 'season', 'music-artist'):
        return ('browse', 'info', 'none')
    if kind in (*NAMED, *SOURCE_KINDS, 'shortcut'):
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
        self.living = {}
        self.owns_window = lambda: True
        self.focus_check = 0.0
        self.deadlines = {}
        self.next_poll = float('inf')
        self.info_due = float('inf')
        self.info_identity = None
        self.info_lines = ('', '')
        self.pack_due = float('inf')
        self.background_key = None
        self.background_due = float('inf')
        self.background_uri = ''
        self.slide = 1
        self.copied_appearance: dict | None = None
        self.copied_page_appearance: tuple[dict, dict] | None = None
        self.pending_artwork = None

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
        candidates = {}
        for tile in page.grid.tiles:
            key = tile.key
            if key in self.services.empty and (force or key not in self.widgets):
                self.widgets[key] = self.services.items(key)
            elif key not in BY_KEY:
                ref = page.specs[key]['content']
                if ref['kind'] in LIVING:
                    def load():
                        source = ref['kind'], ref.get('genre', ''), ref.get('actor', ''), ref.get('leaf', '')
                        if source not in candidates:
                            candidates[source] = self.services.living_cards(*source)
                        return candidates[source]

                    state = self.living.get(key)
                    interval = ref.get('interval', living.DEFAULT_INTERVAL)
                    focused = self.bar is None and key == (self.key if page.grid.tile(self.key) else page.focus)
                    if state is None or self.view_refs.get(key) != ref:
                        updated = living.initialize(load, clock=lambda: now, interval=interval)
                    else:
                        updated = living.refresh(state, load, clock=lambda: now, interval=interval,
                                                 focused=focused, editing=self.editing)
                    if updated is not state:
                        view = self.services.living_view(ref['kind'], updated.displayed)
                        changed |= view != self.views.get(key)
                        self.living[key], self.views[key], self.view_refs[key] = updated, view, ref
                    if focused or self.editing:
                        self.deadlines.pop(key, None)
                    else:
                        self.deadlines[key] = updated.next_refresh
                    continue
                self.living.pop(key, None)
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
                self.living.pop(key, None)
        self.next_poll = min(self.deadlines.values(), default=float('inf'))
        return changed

    def tick(self, now):
        scene = self.scene
        if scene is None:
            return
        refresh_pack = now >= self.pack_due
        if refresh_pack:
            scene.invalidate_packs()
            self.pack_due = now + 30
        refresh_content = now >= self.next_poll and self.refresh(now=now)
        if refresh_pack or refresh_content or (not self.editing and now >= self.background_due):
            self.draw()
        scene.settle_backdrop(now)
        if now >= self.info_due:
            scene.info_panel(*self.info_lines)
            self.info_due = float('inf')

    def label(self, key):
        return BY_KEY[key].label if key in BY_KEY else self.views[key].title or self.view_refs[key]['kind'].title()

    def update_background(self, page, now):
        style = styles.background_style(page.background)
        mode = style['mode']
        pack = style.get('pack', '')
        seconds = style.get('rotation', 60)
        local = self.scene.local(style.get('local_art')) if self.scene else ''
        identity = page.id, mode, pack, seconds, local
        changed = identity != self.background_key
        if changed:
            self.background_key, self.background_uri, self.background_due = identity, '', now
        if (self.editing and not changed) or now < self.background_due:
            return self.background_uri
        if mode == 'rotating':
            self.background_uri = self.services.rotate_background(pack, self.background_uri)
            self.background_due = now + seconds
        elif mode == 'now-playing':
            self.background_uri = self.services.player_art()
            self.background_due = now + 5
        else:
            self.background_due = float('inf')
        return self.background_uri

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
        now = monotonic()
        show_preview = self.proposal == 'Change focused information?'
        posters = {tile.key: tuple(card.artwork for card in self.widgets[tile.key][:3])
                   for tile in page.grid.tiles if tile.width > 1 and tile.key in self.widgets}
        if scene.page_id is not None and page.id != scene.page_id:
            scene.invalidate_artwork()
        background = self.update_background(page, now)
        scene.sync(page, front, self.views, self.widgets, self.services.empty, now, self.slide,
                   self.editing and not show_preview, posters=posters, background_art=background)
        themed = (page.background, page.defaults, *(spec['appearance'] for spec in page.specs.values()))
        if any('pack' in style or icon_path(style.get('icon')) for style in themed):
            self.pack_due = min(self.pack_due, now+30)
        else:
            self.pack_due = float('inf')
        view = self.views.get(front) if scene.info_enabled else None
        lines = ('', '')
        if view and (view.section or view.detail):
            details = [view.section, view.detail]
            progress = getattr(view, 'progress', None)
            if progress is not None:
                details.append(f'{progress:.0f}%')
            lines = (view.title, ' · '.join(filter(None, details)))
        elif scene.info_enabled and front in self.widgets:
            cards = self.widgets[front]
            if cards:
                card = cards[0]
                lines = (card.title, card.detail)
        identity = (page.id, front, lines) if lines[0] else None
        if identity != self.info_identity:
            self.info_identity, self.info_lines = identity, lines
            self.info_due = now + FOCUS_DELAY if identity else float('inf')
            if not identity:
                scene.info_panel()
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
                 'HideBrand': '' if page.background.get('wordmark', True) else '1',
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
            if self.pending_artwork is None:
                self.grid.commit(self.store.save)
            else:
                self.grid.commit(lambda book: self.store.save_with_artwork(book, self.pending_artwork))
        except (OSError, ValueError):
            self.notice = 'Could not save.   Select to retry.   Back to cancel.'
            return
        self.discard_artwork()
        self.proposal, self.bar = '', None

    def discard_artwork(self):
        pending, self.pending_artwork = self.pending_artwork, None
        if pending is not None:
            if self.scene is not None:
                self.scene.invalidate_artwork()
            try:
                pending.close()
            except OSError:
                pass  # Kodi or the OS may still hold the transient preview open.

    def resolve_artwork(self, image_id):
        if self.pending_artwork is not None and self.pending_artwork.id == image_id:
            return str(self.pending_artwork.path)
        return self.store.artwork.resolve(image_id)

    def stage(self, result, title, key=None):
        if not result:
            self.discard_artwork()
            self.notice = result.reason
            return
        self.key, self.bar, self.proposal = key or self.grid.page.focus, None, title

    def choose(self, caption, labels, selected=0):
        if not labels:
            self.notice = 'No choices available in this profile.'
            return None
        return options.choice_index(self.services.choose(caption, list(labels), selected), len(labels))

    def choose_visual(self, caption, labels, previews, selected=0):
        services = getattr(self, 'services', None)
        # The optional capability must be explicitly supplied by the service.
        choose = (getattr(services, 'visual_choose')
                  if getattr_static(services, 'visual_choose', None) is not None else None)
        if not callable(choose) or not labels:
            return self.choose(caption, labels, max(0, selected))
        return options.choice_index(choose(caption, list(labels), list(previews), selected), len(labels))

    def choose_key(self, caption, keys):
        idx = self.choose_visual(caption, [self.label(k) for k in keys],
                                 (self.tile_option(k) for k in keys), keys.index(self.key) if self.key in keys else -1)
        return keys[idx] if idx is not None else None

    def tile_art(self, key, exists):
        tile = self.grid.page.grid.tile(key)
        view = self.views.get(key)
        rows = self.widgets.get(key)
        cover = getattr(view, 'art', '')
        if key in BY_KEY:
            catalog = BY_KEY[key]
            detail = ''
            if tile and tile.width > 1:
                if rows:
                    first = rows[0]
                    cover, detail = first.artwork, ' · '.join(filter(None, (first.title, first.detail)))
                else:
                    empty = getattr_static(self.services, 'empty', {})
                    detail = empty.get(key, '')
            view = SimpleNamespace(title=catalog.label, section=catalog.section, detail=detail)
        return options.source_art(view, cover, exists)

    def tile_option(self, key):
        page = self.grid.page
        tile = page.grid.tile(key)
        style = options.tile_style(page, key)
        preview = options.footprint_preview(tile.width if tile else 1, tile.height if tile else 1,
                                            options.THEME_COLORS[style['theme']])
        art = options.artwork_preview(style, self.tile_art(key, _image_exists))
        preview['detail'] += ' · ' + style['preset'].title()
        override = style.get('icon', 'auto')
        image = ((self.scene.background_image(style) or self.scene.foreground(override)) if self.scene else '')
        if not image and override != 'hidden':
            image = art.get('image')
        if not image and override != 'hidden' and style['art'] != 'none' and key in BY_KEY:
            image = options.trusted_image(str(self.media / f'tessera-{key}.png'), _image_exists)
        if image:
            preview['image'] = image
        return preview

    def appearance_previews(self, key, values, old, background, tile_key):
        page = self.grid.page
        focus = self.key if page.grid.tile(self.key) else page.focus
        # Page defaults sample the focused tile with its own overrides intact.
        sample_key = tile_key or focus
        exists = lru_cache(maxsize=None)(_image_exists)
        available = (self.services.available if getattr_static(self.services, 'available', None) is not None
                     else exists)
        pack_image = lru_cache(maxsize=None)(lambda uri: options.trusted_image(uri, available))
        if background and key in ('mode', 'shade'):
            mode = styles.background_style(old)['mode']
            # Freeze a snapshot for all rows. Never advance rotation or run the canvas pump here.
            fanart = options.trusted_image(getattr(self.views.get(focus), 'fanart', ''), exists)
            rotation_id = (page.id, 'rotating', old.get('pack', ''), old.get('rotation', 60))
            rotation = (pack_image(self.background_uri) if self.background_key and self.background_key[:4] == rotation_id and
                        (key == 'mode' or mode == 'rotating') else '')
            player_art = getattr_static(self.services, 'player_art', None)
            player = (options.trusted_image(self.services.player_art(), exists)
                      if player_art is not None and (mode == 'now-playing' or key == 'mode') else '')
        elif not background:
            tile = page.grid.tile(sample_key)
            spec = page.specs.get(sample_key, {})
            content = spec.get('content', {})
            art = self.tile_art(sample_key, exists) if sample_key else None
            context = {'title': (getattr(art, 'title', '') or content.get('title') or content.get('name') or
                                 content.get('text') or content.get('leaf') or 'Tile sample'),
                       'footprint': (tile.width, tile.height) if tile else (1, 1),
                       'dimensions': rect(tile, page.background.get('density'))[2:] if tile else (417, 158),
                       'glyph': str(self.media / f'tessera-{sample_key}.png') if sample_key in BY_KEY else '',
                       'kind': content.get('kind', ''), 'media': self.media}
        for value in values:
            candidate = options.appearance_choice(old, key, value)
            current = old.get(key) == value
            if background:
                if key in ('mode', 'shade'):
                    local = self.resolve_artwork(candidate['local_art']) if 'local_art' in candidate else ''
                    preview = options.background_preview(candidate, pack=pack_image(candidate.get('pack', '')),
                                                         fanart=fanart, rotation=rotation, player=player,
                                                         local=local, media=self.media)
                    if key == 'shade':
                        strength = styles.background_style(candidate)['shade']
                        shade = options.shade_detail(strength, 'image' in preview)
                        preview['detail'] = shade + ' · ' + preview['detail']
                elif key == 'density':
                    density = styles.normalize_density(candidate.get(key))
                    x, y = GAPS[density]
                    detail = f'{density.title()} · {x} horizontal / {y} vertical gap · same tile positions'
                    preview = options.page_preview(replace(page, background=candidate), detail)
                else:
                    theme = styles.background_style(candidate)['theme']
                    preview = options.page_preview(replace(page, background=candidate), f'{theme.title()} page backdrop')
            else:
                defaults, overrides = ((page.defaults, candidate) if tile_key else
                                       (candidate, spec.get('appearance', {})))
                style = styles.resolve(page.background, defaults, overrides, content)
                local = self.resolve_artwork(style['local_art']) if 'local_art' in style else ''
                pack = local or pack_image(style.get('pack', ''))
                icon = style.get('icon', 'auto')
                assigned = (self.resolve_artwork(icon) if valid_id(icon) else
                            pack_image(icon) if icon_path(icon) else '')
                if key == 'preset':
                    inherits = value is None and (tile_key is not None or key not in overrides)
                    preview = options.preset_preview(style, art, default=inherits, pack=pack,
                                                     assigned=assigned, **context)
                else:
                    preview = options.tile_preview(style, art, option=key, pack=pack, assigned=assigned, **context)
                if not tile_key and key in overrides:
                    preview['detail'] = 'Focused tile override · ' + preview['detail']
            yield {**preview, 'current': current}

    def import_artwork(self, heading):
        selected = self.services.browse_image(heading)
        if not selected:
            return None
        try:
            pending = PendingImage(selected, self.services.translate_path)
        except ValueError as error:
            self.notice = str(error)
            return None
        except (OSError, RuntimeError):
            self.notice = 'Could not import the selected local image.'
            return None
        self.discard_artwork()
        self.pending_artwork = pending
        if self.scene is not None:
            self.scene.invalidate_artwork()
        return pending.id

    def local_background(self, style, heading, page_background=False):
        current = style.get('local_art')
        labels = ['Browse for local image', 'Choose imported image']
        previews = [{'detail': 'PNG or JPEG · uses a copy in this Kodi profile'},
                    {'image': self.resolve_artwork(current) if current else '', 'detail': 'Reuse a profile image'}]
        if current:
            labels.append('Remove local image')
            previews.append({'detail': 'Return to the configured background sources'})
        item = self.choose_visual(heading, labels, previews, -1)
        if item is None:
            return None
        if item == 2:
            style.pop('local_art')
            return style
        image_id = self.import_artwork(heading) if item == 0 else self.choose_imported(current)
        if image_id:
            style['local_art'] = image_id
            if page_background:
                style['mode'] = 'static'
            return style
        return None

    def choose_imported(self, current):
        images = self.store.artwork.choices()
        if not images:
            self.notice = 'No imported images are available in this profile.'
            return None
        item = self.choose_visual('Imported images', [f'Image {n}' for n in range(1, len(images)+1)],
                                  ({'image': path, 'detail': 'Current image' if key == current else 'Profile image'}
                                   for key, path in images),
                                  next((i for i, (key, _) in enumerate(images) if key == current), -1))
        return images[item][0] if item is not None else None

    def foreground_icon(self, style, tile_key):
        current = style.get('icon')
        installed = icon_path(current)
        local = valid_id(current)
        labels = ['Auto', 'Hidden', 'Installed skin icon', 'Browse for local image', 'Choose imported image']
        previews = [{'detail': 'Use the normal foreground for this tile'},
                    {'detail': 'Hide the foreground image'},
                    {'image': self.scene.foreground(current) if installed and self.scene else '',
                     'detail': 'Choose from enabled Kodi skin icon packs'},
                    {'detail': 'PNG or JPEG · uses a copy in this Kodi profile'},
                    {'image': self.resolve_artwork(current) if local else '', 'detail': 'Reuse a profile image'}]
        if tile_key:
            labels.append('Use page default')
            previews.append({'detail': 'Inherit the default tile icon setting'})
        selected = 2 if installed else 4 if local else 1 if current == 'hidden' else 5 if tile_key and not current else 0
        item = self.choose_visual('Foreground image source', labels, previews, selected)
        if item is None:
            return None
        if item == 5 or (item == 0 and not tile_key):
            style.pop('icon', None)
        elif item == 2:
            uri = self.services.pick_resource(current if installed else None, icons=True)
            if not icon_path(uri):
                return None
            style['icon'] = uri
        elif item in (3, 4):
            image_id = (self.import_artwork('Choose a local foreground image') if item == 3
                        else self.choose_imported(current))
            if not image_id:
                return None
            style['icon'] = image_id
        else:
            style['icon'] = ('auto', 'hidden')[item]
        return style

    def layer_setting(self, setting, style, tile_key):
        key = LAYER_SETTINGS[setting]
        values = layers.CHOICES[key]
        labels = [f'{v}%' if isinstance(v, int) else
                  'Original colors' if v == 'original' else
                  f'Preset {setting.lower()}' if v == 'preset' else v.replace('-', ' ').capitalize()
                  for v in values]
        labels.append('Use page default' if tile_key else 'Use built-in default')
        selected = values.index(style[key]) if key in style else len(values)
        choices = (*values, None)
        item = self.choose_visual(setting, labels, self.appearance_previews(key, choices, style, False, tile_key), selected)
        return None if item is None else options.appearance_choice(style, key, choices[item])

    def appearance(self, old, background=False, caption='Tile appearance', tile_key=None):
        settings = (['Background source', 'Theme', 'Resource image', 'Backdrop shade', 'Tile spacing',
                     'Rotation interval', 'Tessera wordmark', 'Local image', 'Clear overrides'] if background else
                    ['Style preset', *TILE_APPEARANCE, 'Clear overrides'])
        i = self.choose('Page background' if background else caption, settings)
        if i is None:
            return None
        style = dict(old)
        setting = settings[i]
        if not background and setting in TILE_APPEARANCE:
            group = TILE_APPEARANCE[setting]
            item = self.choose(setting, group)
            if item is None:
                return None
            setting = group[item]
        if setting == 'Clear overrides':
            return {'scene': old['scene']} if background and 'scene' in old else {}
        if setting == 'Reset adjustments':
            return {key: value for key, value in style.items() if key not in layers.FOREGROUND_CHOICES}
        if setting in LAYER_SETTINGS:
            return self.layer_setting(setting, style, tile_key)
        if setting in ('Local image', 'Local background image'):
            heading = 'Local page background' if background else 'Local tile background'
            return self.local_background(style, heading, page_background=background)
        if setting == 'Image source':
            return self.foreground_icon(style, tile_key)
        if setting in ('Resource image', 'Installed background image'):
            if 'pack' in style:
                item = self.choose(setting, ['Choose installed image', 'Use default'])
                if item is None:
                    return None
                if item == 1:
                    del style['pack']
                    return style
            uri = self.services.pick_resource(style['pack']) if 'pack' in style else self.services.pick_resource()
            if not pack_path(uri):
                return None
            style['pack'] = uri
            style.pop('local_art', None)
            return style
        key, values = {
            'Style preset': ('preset', styles.TILE_ENUMS['preset']), 'Theme': ('theme', THEMES),
            'Media artwork mode': ('art', ART_MODES), 'Accent': ('accent', styles.TILE_ENUMS['accent']),
            'Background source': ('mode', styles.BACKGROUND_ENUMS['mode']),
            'Tile spacing': ('density', styles.BACKGROUND_ENUMS['density']),
            'Rotation interval': ('rotation', (30, 60, 300)),
            'Tessera wordmark': ('wordmark', styles.BACKGROUND_ENUMS['wordmark']),
            'Artwork framing': ('fit', styles.TILE_ENUMS['fit']), 'Backdrop shade': ('shade', styles.TILE_ENUMS['shade']),
            'Background shade': ('shade', styles.TILE_ENUMS['shade']),
            'Show title': ('show_title', (True, False)),
            'Show metadata': ('metadata', (True, False)), 'Progress and watched': ('indicators', (True, False)),
        }[setting]
        if key in ('show_title', 'metadata', 'indicators', 'wordmark'):
            labels = ['Show', 'Hide']
        elif key == 'mode':
            labels = [{'static': 'Static background', 'focused': 'Focused tile fanart',
                       'rotating': 'Rotating resource images', 'now-playing': 'Now-playing artwork'}[v] for v in values]
        elif key == 'rotation':
            labels = ['30 seconds', '1 minute', '5 minutes']
        elif key == 'art':
            labels = [ART_LABELS[v] for v in values]
        else:
            labels = [str(v).capitalize() for v in values]
        labels.append(('Use page default' if tile_key else 'Use built-in default') if key == 'show_title' else 'Use default')
        selected = values.index(old[key]) if key in old else len(values)
        values = (*values, None)
        if key in ('preset', 'theme', 'art', 'accent', 'density', 'mode', 'fit', 'shade', 'show_title', 'metadata', 'indicators'):
            item = self.choose_visual(setting, labels,
                                      self.appearance_previews(key, values, old, background, tile_key), selected)
        else:
            item = self.choose(setting, labels, selected)
        if item is None:
            return None
        return options.appearance_choice(old, key, values[item])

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
        elif kind in LIVING:
            ref = self.pick_living(kind)
            if ref is None:
                return None
        elif kind in (*DYNAMIC, 'spacer', 'favourites'):
            ref = {'kind': kind}
        elif kind in SOURCE_KINDS:
            ref = self.services.pick_source(kind)
            if ref is None:
                return None
        elif kind == 'color':
            selected = self.choose_visual('Tile color', THEMES,
                                          ({'color': options.THEME_COLORS[theme], 'detail': 'Solid color tile'}
                                           for theme in THEMES), -1)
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

    def pick_living(self, kind):
        ref = {'kind': kind}
        if kind == 'smart-playlist-mix':
            playlist = self.services.pick_source('smart-playlist')
            if playlist is None:
                return None
            ref['leaf'] = playlist['leaf']
        elif kind == 'random-movie':
            criterion = self.choose('Movie source', ['All movies', 'A genre', 'An actor'])
            if criterion is None:
                return None
            if criterion:
                field = ('genre', 'actor')[criterion-1]
                rows = self.services.choices(field)
                idx = self.choose(field.title(), [label for label, _ in rows])
                if idx is None:
                    return None
                ref[field] = rows[idx][1]['name']
        interval = self.choose('Rotate when unfocused', ['Every minute', 'Every 15 seconds', 'Every 5 minutes'])
        if interval is None:
            return None
        ref['interval'] = (60, 15, 300)[interval]
        return ref

    def tile_menu(self):
        grid, page = self.grid, self.grid.page
        keys = [t.key for t in page.grid.tiles]
        item = self.choose('Tile', ['Add shortcut or widget', 'Add content tile', 'Change content',
                                    'Change action', 'Change appearance', 'Remove tile',
                                    'Duplicate custom tile', 'Copy appearance', 'Paste appearance',
                                    'Reset tile appearance'])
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
        if item == 9:
            spec['appearance'] = {}
            self.stage(grid.update_page(specs={**page.specs, key: spec}), 'Reset tile appearance?', key)
            return
        if item == 3:
            choices = actions(spec['content']['kind'])
            labels = [ACTION_LABELS[choice] for choice in choices]
            action = self.choose('Select action for '+title, labels,
                                 choices.index(spec['action']) if spec['action'] in choices else 0)
            if action is None:
                return
            spec['action'] = choices[action]
            caption = f'Set action for {title} to “{labels[action]}”?'
        else:
            style = self.appearance(spec['appearance'], tile_key=key)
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

    def add_page(self):
        grid, book = self.grid, self.grid.book
        if len(book.pages) >= MAX_PAGES:
            self.notice = 'The canvas already has eight pages.'
            return
        source = self.choose('New page', ['Empty page', 'Layout template', 'Generate from media',
                                         'Duplicate existing page', 'From Kodi favourites', 'From smart playlist'])
        if source is None:
            return
        template, origin, ref, refs = None, None, None, None
        default_name = f'Page {len(book.pages)+1}'
        if source == 1:
            templates = (*TEMPLATES, 'clock')
            labels = [shape.label for shape in TEMPLATES.values()] + ['Clock, music and pictures']
            idx = self.choose_visual('Layout template', labels,
                                     (options.template_preview(t) for t in templates), -1)
            if idx is None:
                return
            template = templates[idx]
            default_name = TEMPLATES[template].label if template in TEMPLATES else 'Clock, music and pictures'
        elif source == 2:
            kinds = [(label, kind) for label, kind in KINDS if kind in adding.MEMBER_KINDS]
            idx = self.choose('Generate from', [label for label, _ in kinds])
            if idx is None:
                return
            rows = self.services.choices(kinds[idx][1])
            item = self.choose(kinds[idx][0], [label for label, _ in rows])
            if item is None:
                return
            default_name, ref = rows[item]
            if isinstance(default_name, Row):
                default_name = default_name.caption
        elif source == 3:
            idx = self.choose_visual('Duplicate which page?', [p.name for p in book.pages],
                                     (options.page_preview(p, f'Page {n} · {len(p.grid.tiles)} tiles')
                                      for n, p in enumerate(book.pages, 1)), book.pages.index(grid.page))
            if idx is None:
                return
            origin = book.pages[idx]
            default_name = origin.name[:59] + ' copy'
        elif source == 4:
            refs = self.services.favourite_refs()
            if not refs:
                self.notice = 'No supported Kodi favourites are available.'
                return
            default_name = 'Kodi favourites'
        elif source == 5:
            playlist = self.services.pick_source('smart-playlist')
            if playlist is None:
                return
            default_name, refs = self.services.playlist_page(playlist)
            if not refs:
                self.notice = 'No matching library movies can be added from this playlist.'
                return
        name = self.services.input('Page name', default_name[:64]).strip()
        if not name:
            return
        if not text(name, 64):
            self.notice = 'Use a page name of up to 64 printable characters.'
            return
        if ref is not None or refs is not None:
            try:
                preview = (adding.preview_source_page(book, name, refs) if refs is not None else
                           adding.preview_generated(book, name, ref, self.services.page_members(ref)))
            except adding.AddError as error:
                self.notice = str(error)
                return
            candidate = replace(preview.book, active=preview.page_id)
            self.stage(grid.stage(candidate), f'Create a page with {len(preview.tile_ids)} tiles?', preview.tile_ids[0])
        elif origin is not None:
            self.stage(grid.duplicate_page(origin, name), 'Add this copy?')
        else:
            self.stage(grid.add_page(name, sample=template == 'clock', template=None if template == 'clock' else template),
                       'Add this page?')

    def page_details(self):
        grid, page = self.grid, self.grid.page
        visible = page.background.get('info_region', False)
        item = self.choose('Page appearance', ['Focused information: '+('On' if visible else 'Off'),
                                               'Reset page appearance', 'Apply copied appearance to all tiles',
                                               'Copy page appearance', 'Paste page appearance'])
        if item == 0:
            background = {**page.background, 'info_region': not visible}
            self.stage(grid.update_page(background=background), 'Change focused information?')
        elif item == 1:
            self.stage(grid.update_page(background={}, defaults={}), 'Reset page background and tile defaults?')
        elif item == 2:
            if self.copied_appearance is None:
                self.notice = 'Copy a tile appearance first.'
                return
            specs = dict(page.specs)
            for tile in page.grid.tiles:
                current = specs.get(tile.key, {'content': {'kind': 'shortcut', 'key': tile.key}, 'action': 'browse'})
                specs[tile.key] = dict(current, appearance=dict(self.copied_appearance))
            self.stage(grid.update_page(specs=specs), 'Replace all tile appearances on this page?')
        elif item == 3:
            self.copied_page_appearance = dict(page.background), dict(page.defaults)
            self.notice = 'Page appearance copied.'
        elif item == 4:
            if self.copied_page_appearance is None:
                self.notice = 'Copy a page appearance first.'
                return
            background, defaults = self.copied_page_appearance
            if (background, defaults) == (page.background, page.defaults):
                self.notice = 'Page appearance already matches.'
                return
            self.stage(grid.update_page(background=dict(background), defaults=dict(defaults)),
                       'Apply copied page appearance?')

    def canvas_menu(self):
        grid, page = self.grid, self.grid.page
        item = self.choose('Canvas', ['Add page', 'Rename page', 'Reorder page', 'Remove page', 'Page background',
                                     'Default tile appearance', 'Arrange tiles', 'Page preset',
                                     'Wrap pages: '+('On' if grid.book.wrap else 'Off'), 'Page theme', 'Duplicate page',
                                     'Page appearance options', 'Import Mosaic layout'])
        if item == 0:
            self.add_page()
        elif item == 1:
            name = self.services.input('Page name', page.name).strip()
            if not name:
                return
            if not text(name, 64):
                self.notice = 'Use a page name of up to 64 printable characters.'
                return
            self.stage(grid.update_page(name=name), 'Rename this page?')
        elif item == 2:
            pages = grid.book.pages
            current = pages.index(page)
            idx = self.choose_visual('New page position', [f'{n}. {p.name}' for n, p in enumerate(pages, 1)],
                                     (options.page_preview(p, 'Current position' if n == current else
                                                           'Move before this page' if n < current else
                                                           'Move after this page') for n, p in enumerate(pages)), current)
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
            current = next((i for i, (_, preset) in enumerate(PRESETS) if preset.tiles == page.grid.tiles), -1)
            idx = self.choose_visual('Choose a page layout', [name for name, _ in PRESETS],
                                     (options.page_preview(replace(page, grid=preset), f'{len(preset.tiles)} tiles')
                                      for _, preset in PRESETS), current)
            if idx is not None:
                name, preset = PRESETS[idx]
                self.stage(grid.grid_edit('apply_preset', preset), 'Apply the '+name+' layout?')
        elif item == 8:
            self.stage(grid.stage(replace(grid.book, wrap=not grid.book.wrap)), 'Change page wrapping?')
        elif item == 9:
            scenes = tuple(styles.SCENES)
            names = [styles.SCENES[s][0] for s in scenes] + ['Reset theme']
            current = page.background.get('scene')
            idx = self.choose_visual('Page theme', names, (self.scene_option(page, s) for s in (*scenes, None)),
                                     scenes.index(current) if current in scenes else len(scenes))
            if idx is not None:
                bg = styles.with_scene(page.background, scenes[idx] if idx < len(scenes) else None)
                self.stage(grid.update_page(background=bg), names[idx]+'?')
        elif item == 10:
            self.stage(grid.duplicate_page(), 'Duplicate this page?')
        elif item == 11:
            self.page_details()
        elif item == 12:
            self.import_layout()

    def scene_option(self, page, scene):
        preview = options.scene_preview(page, scene)
        if 'theme' in page.background or scene in (None, 'classic'):
            theme = styles.background_style(styles.with_scene(page.background, scene))['theme']
            filename = 'tessera-back' + ('' if theme == 'navy' else '-' + theme) + '.png'
        else:
            filename = 'tessera-rule.png' if scene == 'plain' else f'tessera-scene-{scene}.png'
        image = options.trusted_image(str(self.media / filename), _image_exists)
        if image:
            preview['image'] = image
        return preview

    def import_layout(self):
        if self.services.import_mosaic(self.store) is None:
            return
        book, self.notice = self.store.load()
        self.grid = Canvas(book)
        self.key = book.page.focus
        self.bar, self.editing = None, False
        self.notice = self.notice or 'Mosaic layout imported.'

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
                color = options.THEME_COLORS[options.tile_style(grid.page, key)['theme']]
                idx = self.choose_visual('Size for '+self.label(key), sizes,
                                         (options.footprint_preview(w, h, color) for w, h in FOOTPRINTS),
                                         FOOTPRINTS.index((tile.width, tile.height)))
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
            if self.key in self.living:
                card = self.living[self.key].displayed
                self.notice = self.services.open_living(self.key, card, spec['action']) or ''
            elif spec['content']['kind'] in SOURCE_KINDS:
                self.notice = self.services.open_source(self.key, spec['content'], spec['action']) or ''
            else:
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
            self.scene = TileScene(self.window, self.media, self.services.available, self.resolve_artwork)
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
                    self.discard_artwork()
                elif self.editing:
                    self.toggle_edit()
                else:
                    self.done = True
        if not self.owns_window():
            self.target, self.done = None, True
        elif not self.done:
            self.draw()
