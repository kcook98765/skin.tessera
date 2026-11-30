# Visual refinement, living media and contextual creation

> **Historical design note.** This documents Tessera's development under its internal working name, Mosaic. See the [current Tessera design guide](TESSERA-DESIGN.md).

## Remote use

- **Edit Home → Canvas → Add page** opens four creation routes. Start empty, select a template, generate from local media, or duplicate an existing page. Templates include Cinema showcase, Media wall, Music collection, Television dashboard, Minimalist, and Clock, music and pictures. Mosaic previews the resulting page on the real canvas. Select saves it, and Back restores the previous page. A template creates a normal editable page.
- **Edit Home → Canvas → Page appearance options** toggles focused information or resets the page's appearance defaults. The information strip occupies space between the top controls. It preserves the layout and updates after a 160 ms focus debounce. It shows the resolved title and available compact metadata. The native content information action still provides longer descriptions.
- **Edit Home → Tile → Add content tile** offers Recent movies, Recent episodes, Random movie and Random TV show. Pick the refresh interval, destination and appearance. Random movie can draw from the whole local movie library, a genre or an actor. Use **Change action** to select Info, Play or Resume where supported.
- **Edit Home → Tile → Change appearance → Style preset** exposes Showcase for cinematic artwork, Poster-only for a quiet artwork wall and Typeset for text. Select saves the preview. Explicit appearance values still take precedence over inherited defaults. Copy and paste a tile appearance, reset a tile, or apply the copied appearance across the page with an explicit preview.
- Wide Recently Added and Continue Watching tiles can show several local covers. Select opens the expanded native collection selector. Arrows browse the items and Back returns to the original tile. Selecting an item exposes its playback and information choices.
- From a native Kodi library row, **Context menu → Add to Mosaic** opens the contextual chooser. Mosaic resolves shows, seasons, episodes, sets, individual music and video entries, and exact native artists through typed library references. In video information, select a cast card with the directional remote, then press Down to reach **Add actor**. A separate line shows the selected name, with room to scroll long names.

## Storage and runtime

The first confirmed edit creates `canvas-v5.json` in the companion's per-profile Kodi storage. The version 4 canvas and its backup remain available as migration sources. A shared writer lock, exact revision check and atomic replacement protect both editor and contextual writes. A rollback to package version 0.4.1 opens its prior version 4 layout.

Living cards are in-memory snapshots with short-lived native identities. Kodi refreshes a local source only when the tile is visible and due. It pauses rotation while the tile has focus or while editing or choosing from a modal. Select acts on the displayed card, and the adapter checks the native target's title before playback. One draw shares a source query across identical tiles. These cards never write a media path or a database ID into the canvas. The expanded collection uses the same list it displayed when its dialog opened.

The **Plain** page theme provides a solid background. Focused local fanart falls back to the configured image pack or theme. With an active page that references a pack, a bounded 30-second cache refresh checks the add-on's enabled state and the resource path. Other pages skip the pack check. Resource packs come from Kodi's repository and remain optional. [Kodi image collections](https://kodi.tv/addons/omega/category/image-collections/)

## Further scoped routes

Kodi's context-menu extension receives a copy of the current list item. Mosaic gates the action to supported native library windows, and verifies the selected item by identity and type before offering a tile. Seasons resolve a typed parent show and a nonnegative number, including Specials. Music artists use exact names and MusicBrainz IDs where available. A favourite can encode a builtin or path, a smart playlist is a rules file, generic add-on items can encode transient or account-bound plugin paths, and PVR uses a distinct data model. Each needs its own bounded adapter and runtime fixture. [Kodi context items](https://kodi.wiki/view/Context_Item_Add-ons), [Kodi JSON-RPC API](https://kodi.wiki/view/JSON-RPC_API)

Rotating backgrounds could reuse bounded lookups of enabled official image packs or local library artwork. That path needs a separate byte or texture budget and device performance checks. User-selected files need a stable per-profile import path. Now-playing artwork can use native player information labels when Kodi keeps the launcher visible during playback. Embedded navigation and two-sided slides remain optional experiments. [Kodi information labels](https://kodi.wiki/view/InfoLabels)
