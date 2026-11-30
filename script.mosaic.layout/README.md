# Mosaic Home companion

Mosaic Home is the native WindowXML launcher used by `skin.mosaic` on Kodi Omega. From the Mosaic skin, go to Home. From a compatible Estuary-derived skin, open Mosaic Home from Program add-ons.

Use **Edit Home** to rearrange the active profile's tiles. Select picks up a tile. Directional buttons move it one cell. Select places it and Back cancels the preview. The editing toolbar includes resizing, tile selection and presets.

Grid state lives at `special://profile/addon_data/script.mosaic.layout/layout.json`, with the previous valid document at `layout.json.bak`. Kodi library widgets use the active profile's local library. The companion runs without Kodi Lab and needs no pip dependencies.
