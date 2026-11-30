"""Tessera rows in Kodi's native select dialog; no window or profile state."""

from dataclasses import dataclass
import re

from .appearance_layers import NEUTRAL, SIZES
from .styles import local_image

PROPERTY = 'Tessera.VisualSelector'
ARGB = re.compile(r'[0-9a-fA-F]{8}')
EMPTY_CELL = 'FF1A2939'


@dataclass(frozen=True)
class BackdropSample:
    base: str = ''
    underlay: str = ''
    photo: str = ''
    shade: str = ''


@dataclass(frozen=True)
class TileSample:
    footprint: str
    role: str
    title: str
    section: str = ''
    detail: str = ''
    base: str = ''
    photo: str = ''
    foreground: str = ''
    shade: str = ''
    accent: str = ''
    ink: str = 'tick'
    photo_fit: bool = False
    foreground_fit: bool = True
    shelf: bool = False
    photo_diffuse: str = NEUTRAL
    foreground_diffuse: str = NEUTRAL


@dataclass(frozen=True)
class Preview:
    # Construct with an image directly only for a validated package/VFS path.
    image: str = ''
    color: str = ''  # optional Kodi AARRGGBB swatch when no image is supplied
    cells: tuple[str, ...] = ()
    sample: TileSample | BackdropSample | None = None
    scale: int = 0  # relative size swatch, in one of the fixed percentage steps

    @classmethod
    def local(cls, *images):
        return cls(next((path for image in images if (path := local_image(image))), ''))


@dataclass(frozen=True)
class Row:
    title: str
    detail: str = ''
    preview: Preview = Preview()
    current: bool = False

    @property
    def caption(self):
        return ' · '.join(filter(None, (self.title, self.detail)))


def _sample_properties(sample):
    if isinstance(sample, TileSample):
        yield 'Sample', 'tile'
        yield 'Footprint', sample.footprint
        yield 'Role', sample.role
        yield 'Ink', sample.ink
        if ARGB.fullmatch(sample.accent):
            yield 'Accent', sample.accent
        for key, diffuse in (('PhotoDiffuse', sample.photo_diffuse), ('ForegroundDiffuse', sample.foreground_diffuse)):
            yield key, diffuse if ARGB.fullmatch(diffuse) else NEUTRAL
        for key, value in (('Title', sample.title), ('Section', sample.section), ('Detail', sample.detail)):
            if value:
                yield key, ' '.join(value[:256].replace('[', '(').replace(']', ')').split())
        for key, enabled in (('PhotoFit', sample.photo_fit), ('ForegroundFit', sample.foreground_fit),
                             ('Shelf', sample.shelf)):
            if enabled:
                yield key, '1'
        layers = (('Foreground', sample.foreground),)
    elif isinstance(sample, BackdropSample):
        yield 'Sample', 'backdrop'
        layers = (('Underlay', sample.underlay),)
    else:
        return
    for key, value in (*layers, ('Base', sample.base), ('Photo', sample.photo), ('Shade', sample.shade)):
        if uri := local_image(value):
            yield key, uri


def select(dialog, title, rows, *, list_item, preselect=-1):
    """Return the original row index, or None on Back or an invalid result."""
    if not rows:
        return None
    entries = []
    for row in rows:
        detail = ' · '.join(filter(None, ('Current' if row.current else '', row.detail)))
        item = list_item(row.title, detail, offscreen=True)
        item.setProperty(PROPERTY, '1')
        if row.preview.image:
            item.setArt({'thumb': row.preview.image, 'icon': row.preview.image})
        if row.preview.color and ARGB.fullmatch(row.preview.color):
            item.setProperty(PROPERTY + '.Color', row.preview.color)
        if row.preview.sample is not None:
            for key, value in _sample_properties(row.preview.sample):
                item.setProperty(f'{PROPERTY}.{key}', value)
        elif len(row.preview.cells) in (9, 16):
            item.setProperty(PROPERTY + '.Layout', '3' if len(row.preview.cells) == 9 else '1')
            for n, color in enumerate(row.preview.cells):
                item.setProperty(f'{PROPERTY}.Cell{n}', color if ARGB.fullmatch(color) else EMPTY_CELL)
        elif type(row.preview.scale) is int and row.preview.scale in SIZES:
            item.setProperty(PROPERTY + '.Scale', str(row.preview.scale))
        entries.append(item)

    options: dict[str, bool | int] = {'useDetails': True}
    if type(preselect) is int and 0 <= preselect < len(entries):
        options['preselect'] = preselect
    index = dialog.select(title, entries, **options)
    return index if type(index) is int and 0 <= index < len(entries) else None


def select_options(dialog, title, labels, previews, selected, *, list_item):
    """Choose a descriptor by position. Callers provide only trusted local images."""
    rows = [Row(label, value.get('detail', ''),
                 Preview(value.get('image', ''), value.get('color', ''), value.get('cells', ()), value.get('sample'),
                         value.get('scale', 0)),
                value.get('current', False))
            for label, value in zip(labels, previews, strict=True)]
    return select(dialog, title, rows, list_item=list_item, preselect=selected)
