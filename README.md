# Mosaic for Kodi

Mosaic is a television home screen you can rearrange using a directional remote. Browse your tiles, open **Edit Home**, pick up a tile, and move it directly on the same screen. Mosaic uses Kodi's library, native dialogs and standard windows.

## Install on Kodi 21.3 Omega

1. Copy the two ZIPs from `dist/` to a location Kodi can browse. The files and their SHA-256 checksums are listed in `dist/SHA256SUMS`.
2. In Kodi, open **Add-ons → Install from zip file**. Install `script.mosaic.layout` first and `skin.mosaic` second. Review Kodi's normal local ZIP confirmation if it appears.
3. Open **Settings → Interface → Skin**, select **Mosaic**, and choose **Yes** to keep it.
4. Return to Home to open Mosaic. The underlying Home also has **Open Mosaic** and **Settings** buttons.

You can return to Estuary from **Settings → Interface → Skin**. Mosaic's saved layout remains in the active Kodi profile.

## Directional remote guide

| Task | Controls |
| --- | --- |
| Open a tile | Use the directional buttons to focus it and press Select. |
| Enter editing | From the top row, press Up to **Edit Home**, then Select. |
| Pick up and move | Focus a tile and press Select. Move one cell at a time with the arrows. The carried tile stays highlighted. |
| Save or cancel | Select places the tile. Back discards the current preview. Back again leaves Edit Home. |
| Resize a tile | In editing mode, press Up from the top row and choose **Resize**. Select the tile and footprint, review the preview, then press Select to save or Back to cancel. |
| Change the layout | In the edit toolbar, choose Add, Remove, Undo, automatic arrangement, or a preset. Review changes before saving. |
| Reduce movement | Use **Reduce motion** to switch to immediate placement. |
| Browse a library widget | Select **Recently Added** or **Continue Watching**. Select a media row for its options. Back returns to Home. |

A blocked fit leaves the previously valid preview in place. A large tile can swap with a single neighbor when both rectangles fit. For layouts with little free space, try moving a tile to an empty cell or preview a different preset.

See [layout storage and recovery](docs/LAYOUT.md), [native qualification](docs/QUALIFICATION.md) and [architecture](docs/ARCHITECTURE.md).

## Build locally

Use Python 3.11 or newer for the ZIP builder. Run from this repository:

```sh
python3 -B -m unittest discover -s tests
python3 tools/package.py
(cd dist && sha256sum -c SHA256SUMS)
```

The generated launcher XML and PNG assets are included in source. To regenerate them after design changes, run `python3 -B tests/build_visuals.py` with Pillow installed. Kodi itself needs no pip packages, Lab server or Toolkit to run Mosaic.

The skin includes Omega's standard Estuary windows with their original notices. See [skin attribution](skin.mosaic/NOTICE.md) and the [companion license](script.mosaic.layout/LICENSE).
