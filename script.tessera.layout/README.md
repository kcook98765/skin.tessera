# Tessera Home companion

Tessera Home is the native WindowXML launcher used by `skin.tessera` on Kodi Omega. From the Tessera skin, go to Home. From a compatible Estuary-derived skin, open Tessera Home from Program add-ons. **Add to Tessera** in the library requires the Tessera skin and the legacy **Mosaic Home** companion (`script.mosaic.layout`) disabled. Mosaic was Tessera's internal working name before public release.

Left or Right at the edge of a page enters the adjacent page. The header shows the page name and number. A page with no selectable tile has a **Page navigation** control. Reduce motion turns off tile and page slides.

Press Up from the top row and select **Edit Home**. Select picks up a tile. Arrows move it one cell or swap it with a compatible neighbor. A blocked horizontal move tries a free rectangle on the neighboring page’s entry edge. Select saves the whole preview; Back restores the original page and placements. An occupied entry edge or a duplicate shortcut leaves the held tile in place.

Use **Tile…** to add shortcuts, widgets, movies, TV shows, episodes, actors, directors, clocks, headings and colors. Content, appearance and Select action can be changed separately. **Canvas…** offers blank and sample pages, naming, reordering, removal, page backgrounds, default tile appearance, arrangement, presets and wrapping. The canvas supports one to eight pages.

Tessera saves to `special://profile/addon_data/script.tessera.layout/canvas-v5.json`. It can read previous canvas and layout formats from its own add-on data directory; with no saved layout it opens the factory grid. Opening and browsing never overwrite the legacy files. To copy a layout from the legacy add-on data directory in the active Kodi profile, use **Edit Home → Canvas → Import Mosaic layout**. Library artwork and runtime media IDs stay in memory. The companion needs no Kodi Lab service or pip dependencies.
