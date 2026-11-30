"""Browse installed image resources through Kodi's resource:// VFS."""

from __future__ import annotations

from itertools import islice
from posixpath import splitext

import xbmcvfs

from .kodi_content import request
from .resource_paths import PACK, pack_path, part as _part
from .styles import local_image

EXTENSIONS = {".jpg", ".png"}
MAX_CHOICES = 160
MAX_PACKS = 32
MAX_DIRECTORIES = 64
PACK_PREVIEW_DIRECTORIES = 4


def valid(uri):
    return pack_path(uri) and splitext(uri)[1].lower() in EXTENSIONS


def available(uri):
    if not valid(uri):
        return False
    pack = uri.split('/')[2]
    state = request('Addons.GetAddonDetails', {'addonid': pack, 'properties': ['enabled']})
    addon = state.get('addon') if isinstance(state, dict) else None
    return isinstance(addon, dict) and addon.get('enabled') is True and xbmcvfs.exists(uri)


def packs(prefix=''):
    result = request("Addons.GetAddons", {"type": "kodi.resource.images", "enabled": True, "installed": True,
                                         "properties": ["name"],
                                         "limits": {"start": 0, "end": MAX_PACKS}})
    rows = result.get("addons", []) if isinstance(result, dict) else []
    if not isinstance(rows, list):
        return []
    output = []
    for row in rows[:MAX_PACKS]:
        addon = row.get("addonid") if isinstance(row, dict) else None
        if not isinstance(addon, str) or not addon.startswith(prefix) or not PACK.fullmatch(addon):
            continue
        name = row.get("name")
        output.append((name if isinstance(name, str) and name else addon, addon))
    return sorted(output)


def _images(addon, directory_limit):
    if not isinstance(addon, str) or not PACK.fullmatch(addon):
        return
    pending = [""]
    for i in range(directory_limit):
        if i >= len(pending):
            break
        directory = pending[i]
        root = f"resource://{addon}/{directory}"
        try:
            children, files = xbmcvfs.listdir(root)
        except (OSError, RuntimeError):
            continue
        if directory.count("/") < 2:
            remaining = directory_limit - len(pending)
            pending.extend(islice((directory + d + "/" for d in children[:16] if _part(d)), remaining))
        for filename in sorted(files[:MAX_CHOICES]):
            if _part(filename) and valid(root + filename):
                yield directory + filename, root + filename


def _installed_art(addon, path, root):
    """Accept only local native add-on asset paths beneath the reported root."""
    if not isinstance(path, str) or not isinstance(root, str):
        return ''
    path = path.replace('\\', '/')
    root = root.replace('\\', '/').rstrip('/')
    if (not root.endswith('/' + addon) or not path.startswith(root + '/')
            or len(path) > 4096 or not path.isprintable() or any(c in path for c in '%?#|')
            or any(p in ('.', '..') for p in path.split('/'))
            or not (local_image(path) or path.startswith(('special://home/addons/',
                                                          'special://xbmc/addons/')))):
        return ''
    return path if splitext(path)[1].lower() in EXTENSIONS and xbmcvfs.exists(path) else ''


def pack_art(addon):
    """A cover for a pack from packs(); fall back to a bounded VFS sample."""
    if not isinstance(addon, str) or not PACK.fullmatch(addon):
        return ''
    import xbmcaddon

    try:
        info = xbmcaddon.Addon(addon).getAddonInfo
        root = info('path')
        for key in ('fanart', 'icon'):
            image = _installed_art(addon, info(key), root)
            if image:
                return image
    except (OSError, RuntimeError):  # pack disappeared or has no readable metadata
        pass
    sample = next(_images(addon, PACK_PREVIEW_DIRECTORIES), None)
    return sample[1] if sample else ''


def choices(selected=None, prefix=''):
    return list(islice(((f"{label} · {leaf}", uri) for label, addon in packs(prefix)
                        if selected is None or addon == selected
                        for leaf, uri in _images(addon, MAX_DIRECTORIES)), MAX_CHOICES))
