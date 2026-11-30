"""Tessera rows in Kodi's native select dialog; no window or profile state."""

from dataclasses import dataclass
import re

from .styles import local_image


@dataclass(frozen=True)
class Preview:
    # Construct with an image directly only for a validated package/VFS path.
    image: str = ''
    color: str = ''  # optional Kodi AARRGGBB swatch when no image is supplied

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
        item.setProperty('Tessera.VisualSelector', '1')
        if row.preview.image:
            item.setArt({'thumb': row.preview.image, 'icon': row.preview.image})
        elif row.preview.color and re.fullmatch(r'[0-9a-fA-F]{8}', row.preview.color):
            item.setProperty('Tessera.VisualSelector.Color', row.preview.color)
        entries.append(item)

    options = {'useDetails': True}
    if type(preselect) is int and 0 <= preselect < len(entries):
        options['preselect'] = preselect
    index = dialog.select(title, entries, **options)
    return index if type(index) is int and 0 <= index < len(entries) else None
