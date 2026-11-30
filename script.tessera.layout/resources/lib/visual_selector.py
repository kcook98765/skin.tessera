"""Tessera rows in Kodi's native select dialog; no window or profile state."""

from dataclasses import dataclass
import re

from .styles import local_image

PROPERTY = 'Tessera.VisualSelector'
ARGB = re.compile(r'[0-9a-fA-F]{8}')
EMPTY_CELL = 'FF1A2939'


@dataclass(frozen=True)
class Preview:
    # Construct with an image directly only for a validated package/VFS path.
    image: str = ''
    color: str = ''  # optional Kodi AARRGGBB swatch when no image is supplied
    cells: tuple[str, ...] = ()

    @classmethod
    def local(cls, *images):
        return cls(next((path for image in images if (path := local_image(image))), ''))


@dataclass(frozen=True)
class Row:
    title: str
    detail: str = ''
    preview: Preview = Preview()

    @property
    def caption(self):
        return ' · '.join(filter(None, (self.title, self.detail)))


def select(dialog, title, rows, *, list_item, preselect=-1):
    """Return the original row index, or None on Back or an invalid result."""
    if not rows:
        return None
    entries = []
    for row in rows:
        item = list_item(row.title, row.detail, offscreen=True)
        item.setProperty(PROPERTY, '1')
        if row.preview.image:
            item.setArt({'thumb': row.preview.image, 'icon': row.preview.image})
        if row.preview.color and ARGB.fullmatch(row.preview.color):
            item.setProperty(PROPERTY + '.Color', row.preview.color)
        if len(row.preview.cells) == 16:
            item.setProperty(PROPERTY + '.Layout', '1')
            for n, color in enumerate(row.preview.cells):
                item.setProperty(f'{PROPERTY}.Cell{n}', color if ARGB.fullmatch(color) else EMPTY_CELL)
        entries.append(item)

    options: dict[str, bool | int] = {'useDetails': True}
    if type(preselect) is int and 0 <= preselect < len(entries):
        options['preselect'] = preselect
    index = dialog.select(title, entries, **options)
    return index if type(index) is int and 0 <= index < len(entries) else None


def select_options(dialog, title, labels, previews, selected, *, list_item):
    """Choose a descriptor by position. Callers provide only trusted local images."""
    rows = [Row(label, value.get('detail', ''),
                Preview(value.get('image', ''), value.get('color', ''), value.get('cells', ())))
            for label, value in zip(labels, previews, strict=True)]
    return select(dialog, title, rows, list_item=list_item, preselect=selected)
