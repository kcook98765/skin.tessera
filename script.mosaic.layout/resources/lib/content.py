"""Bounded library widgets backed by Kodi's local JSON-RPC API."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Callable, Iterator

LIMIT = 8
WINDOW = 24
MOVIES = ("movie", "movies", "movieid")
EPISODES = ("episode", "episodes", "episodeid")


@dataclass(frozen=True)
class Media:
    kind: str
    identity: int
    title: str
    artwork: str
    detail: str
    date: str
    resume: float

    @property
    def reference(self):
        return {self.kind + "id": self.identity}


def resume_seconds(value: object) -> float:
    if not isinstance(value, dict):
        return 0.0
    seconds = value.get("position")
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
        return 0.0
    if not isfinite(seconds) or seconds <= 0:
        return 0.0
    return float(seconds)


def _label(value, limit=120):
    if not isinstance(value, str):
        return ""
    # Kodi interprets markup inside labels. Keep metadata readable as plain text.
    return " ".join(value.replace("[", "(").replace("]", ")").split())[:limit]


def _items(result, schema, order_field) -> Iterator[Media]:
    kind, collection, id_field = schema
    rows = result.get(collection)
    if not isinstance(rows, list):
        return
    for row in rows[:WINDOW]:
        if not isinstance(row, dict):
            continue
        identity = row.get(id_field)
        name = _label(row.get("title") or row.get("label"))
        if type(identity) is not int or identity < 1 or not name:
            continue
        detail = _label(row.get("showtitle")) if kind == "episode" else ""
        if kind == "episode" and all(type(row.get(key)) is int for key in ("season", "episode")):
            detail = f"{detail} · S{row['season']:02} E{row['episode']:02}" if detail else "Episode"
        elif type(row.get("year")) is int and row["year"] > 0:
            detail = str(row["year"])
        art = row.get("art")
        thumbnail = ""
        if isinstance(art, dict):
            for key in ("poster", "tvshow.poster", "thumb"):
                path = art.get(key)
                if isinstance(path, str) and path:
                    thumbnail = path
                    break
        yield Media(kind, identity, name, thumbnail, detail, _label(row.get(order_field)),
                    resume_seconds(row.get("resume")))


def collection(request: Callable[[str, dict], object], key: str) -> tuple[Media, ...]:
    """Query the current Kodi profile. Return only in-memory library references."""
    if key not in {"recently-added", "continue-watching"}:
        return ()
    recent = key == "recently-added"
    rank = "dateadded" if recent else "lastplayed"
    collected: list[Media] = []
    for schema, suffix in ((MOVIES, "Movies"), (EPISODES, "Episodes")):
        common = ["title", "art", "resume", rank]
        fields = ["showtitle", "season", "episode"] if schema == EPISODES else ["year"]
        params = {
            "properties": common + fields,
            "limits": {"start": 0, "end": WINDOW},
            "sort": {"method": rank, "order": "descending"},
        }
        if not recent:
            params["filter"] = {"field": "inprogress", "operator": "true", "value": ""}
        method = "VideoLibrary.Get" + ("RecentlyAdded" if recent else "") + suffix
        result = request(method, params)
        if not isinstance(result, dict) and not recent:
            # Some Kodi builds reject the smart-playlist filter in JSON-RPC.
            # The fallback scans only the newest bounded last-played window.
            del params["filter"]
            result = request(method, params)
        if isinstance(result, dict):
            collected.extend(
                item for item in _items(result, schema, rank) if recent or item.resume > 0
            )
    unique = {(item.kind, item.identity): item for item in collected}
    return tuple(sorted(unique.values(), key=lambda item: (item.date, item.identity),
                        reverse=True)[:LIMIT])
