# Mosaic layout format

> **Historical design note.** This documents Tessera's early layout format under its internal working name, Mosaic. See the [current Tessera design guide](TESSERA-DESIGN.md).

Mosaic reads `special://profile/addon_data/script.mosaic.layout/layout.json`. Kodi translates that location for the active profile. On an ordinary local installation the file can be copied between profiles with Kodi stopped. Copy the backup separately if you want to retain the preceding version too.

Version 2 stores a 4×4 layout. The top-left cell is (0, 0). Width and height are measured in cells. The allowed sizes are 1×1, 2×1, 1×2 and 2×2.

```json
{
  "version": 2,
  "tiles": [
    {"key": "movies", "x": 0, "y": 0, "width": 2, "height": 1},
    {"key": "recently-added", "x": 0, "y": 1, "width": 2, "height": 2},
    {"key": "settings", "x": 3, "y": 0, "width": 1, "height": 1}
  ],
  "reduced_motion": false
}
```

The only content identifiers in the file are keys from the installed catalog. Built-in Kodi destinations, media IDs and artwork are resolved at runtime. The file has no paths, executable strings, repository addresses, credentials or library titles.

The loader rejects duplicate JSON members, unknown keys, unsupported versions, overlapping rectangles and positions outside the grid. It limits the document to 16 KiB. An older version 1 `order` array maps to the same row-major positions as 1×1 tiles without writing on startup. The new document is written only after a confirmed edit.

An in-progress move or resize exists in memory. Back restores its last committed snapshot. An explicit placement writes a same-directory temporary file, flushes its contents and atomically replaces the primary. Before replacement, the previous valid bytes are retained in `layout.json.bak`. An unreadable primary loads the previous verified layout when available, then the factory default. The original bytes remain available until a deliberate save. Closing or stopping Kodi during an unconfirmed edit leaves the saved layout unchanged.

Undo is bounded to the current launcher session. It writes the selected prior snapshot using the same storage path. Explicit presets and auto-arrangement use the same preview and commit rules. Compatible movement preserves surrounding tiles. Some resizes can move a single blocking tile and show the result before confirmation.
