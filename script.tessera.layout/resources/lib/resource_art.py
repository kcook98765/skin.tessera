"""Browse installed image resources through Kodi's resource:// VFS."""

from __future__ import annotations

from posixpath import splitext
import re

import xbmcvfs

from .kodi_content import request

PACK = re.compile(r"resource\.images\.[a-z0-9]+(?:[._-][a-z0-9]+)*")
PART = re.compile(r"[a-zA-Z0-9_ .()~-]{1,96}")
EXTENSIONS = {".jpg", ".png"}
MAX_CHOICES = 160
MAX_PACKS = 32


def valid(uri):
    if not isinstance(uri, str) or not uri.startswith("resource://") or len(uri) > 256:
        return False
    pack, _, path = uri.removeprefix("resource://").partition("/")
    return (PACK.fullmatch(pack) is not None and bool(path)
            and all(PART.fullmatch(part) and part not in (".", "..") for part in path.split("/"))
            and splitext(path)[1].lower() in EXTENSIONS)


def available(uri):
    if not valid(uri):
        return False
    pack = uri.split('/')[2]
    state = request('Addons.GetAddonDetails', {'addonid': pack, 'properties': ['enabled']})
    addon = state.get('addon') if isinstance(state, dict) else None
    return isinstance(addon, dict) and addon.get('enabled') is True and xbmcvfs.exists(uri)


def packs():
    result = request("Addons.GetAddons", {"type": "kodi.resource.images", "enabled": True, "installed": True,
                                         "properties": ["name"],
                                         "limits": {"start": 0, "end": MAX_PACKS}})
    rows = result.get("addons", []) if isinstance(result, dict) else []
    if not isinstance(rows, list):
        return []
    output = []
    for row in rows[:MAX_PACKS]:
        addon = row.get("addonid") if isinstance(row, dict) else None
        if not isinstance(addon, str) or not PACK.fullmatch(addon):
            continue
        name = row.get("name")
        output.append((name if isinstance(name, str) and name else addon, addon))
    return sorted(output)


def choices(selected=None):
    output = []
    for label, addon in packs():
        if selected is not None and addon != selected:
            continue
        parts = [""]
        for directory in parts:
            root = f"resource://{addon}/{directory}"
            children, files = xbmcvfs.listdir(root)
            if directory.count("/") < 2:
                parts.extend(directory + d + "/" for d in children[:16]
                             if PART.fullmatch(d) and d not in (".", ".."))
            for filename in sorted(files)[:MAX_CHOICES]:
                resource = root + filename
                if valid(resource):
                    output.append((f"{label} · {directory}{filename}", resource))
                    if len(output) >= MAX_CHOICES:
                        return output
            if len(parts) > 64:
                break
    return output
