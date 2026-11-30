"""Kodi adapter for Mosaic library tiles. Keep artwork and media IDs in memory."""

from __future__ import annotations

import json

import xbmc
import xbmcgui

from . import content

WIDGETS = {
    "recently-added": ("Recently Added", "New movies and episodes appear here."),
    "continue-watching": ("Continue Watching", "Partly watched movies and episodes appear here."),
}


def request(method, params):
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        reply = json.loads(xbmc.executeJSONRPC(json.dumps(payload)))
    except (RuntimeError, ValueError):
        return None
    return reply.get("result") if isinstance(reply, dict) else None


def items(key):
    return content.collection(request, key)


def browse(key, media):
    """Browse the collection and optionally play a selected library item."""
    title, empty = WIDGETS[key]
    dialog = xbmcgui.Dialog()
    if not media:
        dialog.ok(title, empty)
        return
    labels: list[str | xbmcgui.ListItem] = []
    for card in media:
        secondary = card.detail
        if key == "continue-watching":
            position = f"{int(card.resume) // 60}:{int(card.resume) % 60:02d}"
            secondary = " · ".join(part for part in (secondary, f"Resume at {position}") if part)
        entry = xbmcgui.ListItem(card.title, secondary, offscreen=True)
        if card.artwork:
            entry.setArt({"icon": card.artwork, "thumb": card.artwork})
        labels.append(entry)
    index = dialog.select(title, labels, useDetails=True)
    if not 0 <= index < len(media):
        return
    card = media[index]
    playback = "Resume" if key == "continue-watching" else "Play"
    choice = dialog.select(card.title, [playback, "Media details"])
    if choice == 0:
        xbmcgui.Window(10000).setProperty("Mosaic.ReturnKey", key)
        params = {"item": card.reference, "options": {"resume": key == "continue-watching"}}
        if request("Player.Open", params) is None:
            dialog.ok(title, "Kodi could not play this item.")
    elif choice == 1:
        dialog.ok(card.title, card.detail or ("Movie" if card.kind == "movie" else "Episode"))
