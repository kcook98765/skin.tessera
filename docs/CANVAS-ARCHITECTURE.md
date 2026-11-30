# Mosaic canvas architecture and recovery

> **Historical design note.** This documents Tessera's version 3 canvas under its internal working name, Mosaic. See the [current Tessera design guide](TESSERA-DESIGN.md).

Mosaic uses one retained Python WindowXML for watching and editing the canvas. A fixed pool of Kodi XML buttons and artwork surfaces renders each active 4 × 4 page. The directional callbacks send small events to the script loop. That loop updates focus, slots and animation while continuing to process input. Standard settings, library views and dialogs come from the Omega Estuary foundation.

## Layout storage

Each Kodi profile has a `canvas.json` in `special://profile/addon_data/script.mosaic.layout/`. Its version is 3. A document contains the ordered `pages`, active page ID, wrapping and reduced-motion preferences. Each page holds a stable ID, display name, grid rectangles, remembered tile, background and default tile appearance. Custom tiles use generated stable IDs and independent content, appearance and action fields. Classic shortcut keys retain their original native meanings. Each page can contain a copy of a classic shortcut.

All rectangle bounds, overlaps, names, appearances, content discriminators and action fields are validated together. A transfer verifies a destination rectangle and stages both pages in memory. Select saves the entire book through atomic replacement. Back or an interrupted preview leaves the last committed file intact. Undo works inside the current launcher session.

The first launch reads the existing `layout.json` if there is no valid canvas. The old file remains available to 0.2.0. The store validates existing v3 data before using it as `canvas.json.bak`. If the current file is malformed, Mosaic tries that backup and then the legacy layout or default home. Standalone focus changes remain in the Kodi session and are included on the next explicit save. To recover manually, stop Kodi, keep copies of both canvas files, then move the two files aside and start Kodi to use the legacy layout or default.

## Content and appearance

Mosaic keeps a typed reference such as a local movie, episode or person. It asks the active Kodi profile for media metadata, artwork and the current database ID. A provider identifier can survive a database rebuild. Without a provider identifier, Mosaic matches the saved title and available disambiguating metadata and requires one candidate. Removed or ambiguous media displays an unavailable state. Persistent references omit library URLs and credentials. The bounded provider scan and picker can omit entries in large libraries.

Individual appearance settings override page tile defaults, which override the built-in appearance. Artwork is resolved in the current Kodi profile. Optional installed resource pack selections store a pack ID and a relative PNG or JPG member. Kodi can resolve that member after a reinstall of the pack. See the [official Omega artwork research and fixture notes](CANVAS-RESEARCH.md).

## Runtime design decisions

The lightweight grid model is shared by navigation and edit previews. It chooses an on-page spatial neighbor first. At an edge it follows the page order and restores the remembered tile, or chooses a tile near the point of arrival. A full destination edge refuses a held tile without shifting unrelated items. Empty pages use the same directional routing and expose the edit tools.

Page transitions move the incoming tile faces into place using the retained controls. The header and background update as soon as a page is selected. A two-sided transition could use a separate outgoing pool and texture lifetime, with an explicit animation cancel path for repeated input. Reduced motion disables the movement.

Existing Recently Added and Continue Watching tiles use Kodi's local library widgets. Optional metadata helpers are documented separately. Mosaic has no runtime Toolkit or Lab dependency.
