# Mosaic Home companion

Mosaic Home is the native WindowXML launcher used by `skin.mosaic` on Kodi Omega. From the Mosaic skin, go to Home. From a compatible Estuary-derived skin, open Mosaic Home from Program add-ons.

Left or Right at the edge of a page enters the adjacent page. The header shows the page name and number. A page with no selectable tile has a **Page navigation** control. Reduce motion turns off tile and page slides.

Press Up from the top row and select **Edit Home**. Select picks up a tile. Arrows move it one cell or swap it with a compatible neighbor. A blocked horizontal move tries a free rectangle on the neighboring page’s entry edge. Select saves the whole preview; Back restores the original page and placements. An occupied entry edge or a duplicate shortcut leaves the held tile in place.

Use **Tile…** to add shortcuts, widgets, movies, TV shows, episodes, actors, directors, clocks, headings and colors. Content, appearance and Select action can be changed separately. **Canvas…** offers blank and sample pages, naming, reordering, removal, page backgrounds, default tile appearance, arrangement, presets and wrapping. The canvas supports one to eight pages.

The first open uses the previous `layout.json` (v1 or v2) as **Home**, or the factory grid if there is no saved layout. An explicit save writes the whole book to `special://profile/addon_data/script.mosaic.layout/canvas.json` (version 3). Recovery tries `canvas.json.bak`, then the original layout and its backup. Opening and browsing never overwrite the legacy files. Library artwork and runtime media IDs stay in memory. The companion needs no Kodi Lab service or pip dependencies.
