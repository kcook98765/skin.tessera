"""Kodi adapter for Tessera library tiles. Keep artwork and media IDs in memory."""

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


def open_living(key, card, action):
    """Open the media shown on the tile. Never reload its rotating source here."""
    if action == "none":
        return ""
    if card is None:
        return "No matching media in this library."
    suffix = {"movie": "Movie", "episode": "Episode", "tvshow": "TVShow"}.get(card.kind)
    if suffix is None:
        return "This item cannot be opened."
    result = request("VideoLibrary.Get" + suffix + "Details",
                     {**card.reference, "properties": ["title", "plot"]})
    row = result.get(card.kind + "details") if isinstance(result, dict) else None
    label = content._label(row.get("title") or row.get("label")) if isinstance(row, dict) else ""
    if label != card.title:
        return "The displayed item has changed in the Kodi library."
    if action in ("play", "resume") and card.kind != "tvshow":
        xbmcgui.Window(10000).setProperty("Tessera.ReturnKey", key)
        params = {"item": card.reference, "options": {"resume": action == "resume"}}
        if request("Player.Open", params) is None:
            return "Kodi could not play this item."
    else:
        plot = content._label(row.get("plot"), 1800) if isinstance(row, dict) else ""
        xbmcgui.Dialog().textviewer(card.title, "\n\n".join(filter(None, (card.detail, plot))) or card.title)
    return ""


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
        xbmcgui.Window(10000).setProperty("Tessera.ReturnKey", key)
        params = {"item": card.reference, "options": {"resume": key == "continue-watching"}}
        if request("Player.Open", params) is None:
            dialog.ok(title, "Kodi could not play this item.")
    elif choice == 1:
        dialog.ok(card.title, card.detail or ("Movie" if card.kind == "movie" else "Episode"))
