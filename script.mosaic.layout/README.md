# Mosaic Home · Kodi 21.3 Omega

Run `RunScript(script.mosaic.layout)`. Select opens a native Kodi destination.
Press **Up** from the top row to reach **Edit Home**. Select a tile to pick it up;
the amber outline and footer identify the carried tile. Each directional step
swaps it with a neighbour. Select saves the placement and stays in edit mode.
Back during a move cancels the whole move; Back again finishes editing. Back in
browse mode returns to the invoking window.

**Skin integration.** `resources/skins/Default/1080i/MosaicHome.xml` is a full-screen
script window. The same buttons (300–311, Edit Home 210) own focus in both modes.
Callbacks enqueue native focus/click/Back events. The script pumps them outside
callbacks, then closes and observes the window exit before issuing a shortcut.
Home can guard its on-load `RunScript` with `!Window(Home).Property(MosaicActive)`.
The guard lasts through the intermediate return to Home. Subsequent Back from a
native destination follows Kodi's history; reopening Mosaic is the Home skin's choice.

**Data.** `layout.json` in the add-on's translated **current profile** contains
`version: 1` and an `order` array of unique tile keys. Only a successful placement
writes it. Missing or invalid data uses the factory order; a failed save leaves
the move available to retry or cancel. Atomic replacement requires a filesystem
profile path. Shortcut actions and artwork come from the shipped catalogue.

**Development.** `resources/lib/layout.py` owns tile identities and swaps;
`storage.py` owns the document; `launcher.py` binds fixed native slots to tiles.
`python3 -m unittest discover -s tests` exercises the layout, profile and shipped
focus graph outside Kodi. `python3 tests/build_visuals.py` regenerates the fallback
XML and original PNGs from the repo root (Pillow is a build tool only).

For native qualification, carry Movies right then down and cancel; confirm its
original position. Repeat and place, close and reopen, then activate the moved
Movies tile and check Back. A clean library may have no titles to display.
