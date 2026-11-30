"""Version 1 profile document. Replace in the same directory, never truncate in place."""

import json
import os
import tempfile
from pathlib import Path

from .layout import DEFAULT_ORDER, validate_order

VERSION = 1
MAX_BYTES = 16384


class LayoutStore:
    def __init__(self, profile):
        # A translated special:// profile is normally a local absolute path.
        # Never turn an unsupported VFS URL into a relative local directory.
        self.path = Path(profile) / "layout.json" if os.path.isabs(profile) else None

    def load(self):
        if self.path is None:
            return DEFAULT_ORDER, "Profile unavailable; using the default layout."
        try:
            with self.path.open("rb") as source:
                data = source.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise ValueError("oversize document")
            doc = json.loads(data.decode("utf-8"))
            if (not isinstance(doc, dict) or type(doc.get("version")) is not int
                    or doc["version"] != VERSION):
                raise ValueError("unknown layout format")
            return validate_order(doc.get("order")), ""
        except FileNotFoundError:
            return DEFAULT_ORDER, ""
        except (ValueError, RecursionError):
            return DEFAULT_ORDER, "Saved layout unreadable; using the default layout."
        except OSError:
            return DEFAULT_ORDER, "Profile unavailable; using the default layout."

    def save(self, order):
        doc = {"version": VERSION, "order": validate_order(order)}
        if self.path is None:
            raise OSError("no local profile path")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", delete=False,
                                             dir=self.path.parent, prefix=".layout-") as stream:
                tmp = stream.name
                json.dump(doc, stream, ensure_ascii=True, separators=(",", ":"))
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, self.path)
            tmp = None
        finally:
            if tmp is not None:
                try:
                    os.unlink(tmp)
                except FileNotFoundError:
                    pass
