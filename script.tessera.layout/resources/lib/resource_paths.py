"""Appearance-safe resource identifiers shared by canvas storage and Kodi VFS."""

import re


PACK = re.compile(r'resource\.images\.[a-z0-9]+(?:[._-][a-z0-9]+)*')
ICON_PREFIX = 'resource.images.skinicons.'
PART = re.compile(r'[a-zA-Z0-9_ .()~-]{1,96}')


def part(value):
    return isinstance(value, str) and bool(PART.fullmatch(value)) and not value.endswith(('.', ' '))


def pack_path(uri):
    if not isinstance(uri, str) or not uri.startswith('resource://') or len(uri) > 256:
        return False
    pack, _, path = uri[11:].partition('/')
    return (PACK.fullmatch(pack) is not None and path.lower().endswith(('.jpg', '.png'))
            and all(part(p) for p in path.split('/')))


def icon_path(uri):
    return pack_path(uri) and uri.startswith('resource://' + ICON_PREFIX)
