# Mosaic for Kodi

Mosaic is a television home screen you can arrange using a directional remote. Put shortcuts, local media, people, widgets and decorative tiles on your own pages. Open **Edit Home** to pick up a tile and move it on the same page or carry it to the next. Mosaic uses Kodi's library, native dialogs and standard windows.

In Kodi's library, use **Add to Mosaic** from a supported item's context menu. Choose a page, accept its default style or choose a preset, and confirm. In a movie's information dialog, highlight a cast member and press Down for **Add actor**. Actors, sets, genres and shows can also generate an editable page of local titles.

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
| Change pages | Press Left or Right past the last focusable tile in that direction. Each page remembers your last tile; on a first visit Mosaic picks a tile near the arrival edge. |
| Enter editing | From the top row, press Up to **Edit Home**, then Select. |
| Pick up and move | Focus a tile and press Select. Move one cell at a time with the arrows. The carried tile stays highlighted. |
| Carry a tile to another page | Move it to the left or right edge and press outward. Mosaic previews the transfer if the destination edge has room for the full tile. Back returns the tile to its original page and position. |
| Save or cancel | Select places the tile. Back discards the current preview. Back again leaves Edit Home. |
| Resize a tile | In editing mode, press Up from the top row and choose **Resize**. Select the tile and footprint, review the preview, then press Select to save or Back to cancel. |
| Manage pages | Choose **Canvas → Add page** to start empty, use a template, generate from media, or duplicate an existing page. The Canvas menu also handles naming, order, backgrounds and wrapping. Review the preview before saving. |
| Customize a tile | In the edit toolbar choose **Tile** to add a tile or change its content, appearance or action. Preview and save with Select or cancel with Back. |
| Theme a page | Choose **Canvas → Page theme** in the edit toolbar. Select saves the preview and Back cancels it. Cinema and Science fiction can show local fanart as you change focus. |
| Reduce movement | Use **Reduce motion** to switch to immediate tile and page placement. |
| Browse a library widget | Select **Recently Added** or **Continue Watching**. Select a media row for its options. Back returns to Home. |
| Add a living tile | Choose **Tile → Add content tile** and pick recent media or a random library source. Choose the refresh interval. The tile keeps the displayed item while it has focus. |
| Show focused information | Choose **Canvas → Page appearance options** to preview an information strip above the grid. |

A blocked fit leaves the preview in its last valid position. Large tiles can swap with one neighbor if both rectangles fit. Each page has its own 4 × 4 grid. A page containing only decorative tiles can still be reached and edited.

For optional photography or artwork, open **Add-ons → Install from repository → Kodi Add-on repository → Image collections** and install a pack such as **Skin Backgrounds – Titanium**. In Mosaic's tile or page appearance menu, choose **Resource image**, select an image from the installed pack and confirm the preview.

See the [0.5 living-media guide](docs/LIVING-DESIGN.md) and [qualification and Media Review](docs/LIVING-REPORT.md). The [0.4 contextual milestone](docs/CONTEXTUAL-REPORT.md) and [0.3 baseline](docs/CANVAS-REPORT.md) remain available.

## Build locally

Use Python 3.11 or newer for the ZIP builder. Run from this repository:

```sh
python3 -B -m unittest discover -s tests
python3 tools/package.py
(cd dist && sha256sum -c SHA256SUMS)
```

The generated launcher XML and PNG assets are included in source. To regenerate them after design changes, run `python3 -B tests/build_visuals.py` with Pillow installed. Kodi itself needs no pip packages, Lab server or Toolkit to run Mosaic.

The skin includes Omega's standard Estuary windows with their original notices. See [skin attribution](skin.mosaic/NOTICE.md) and the [companion license](script.mosaic.layout/LICENSE).
