# Tessera for Kodi

![Tessera — Your media, your mosaic](skin.tessera/resources/fanart.jpg)

Tessera is experimental software. This branch builds a local 0.7.2 candidate. The [0.6.2 baseline](docs/BASELINE.md) has runtime coverage on stock Kodi 21.3 Omega and static validation for Kodi 22 Piers. Physical remotes and devices remain open qualification targets.

Tessera is a television home screen you can arrange using a directional remote. Put shortcuts, local media, people, widgets and decorative tiles on your own pages. Open **Edit Home** to pick up a tile and move it on the same page or carry it to the next. Tessera uses Kodi's library, native dialogs and standard windows.

In Kodi's library, use **Add to Tessera** from a supported item's context menu. Choose a page, accept its default style or choose a preset, and confirm. In a movie's information dialog, highlight a cast member and press Down for **Add actor**. Actors, sets, genres and shows can also generate an editable page of local titles.

## Install on Kodi 21.3 Omega

1. Copy both ZIPs from `dist/tessera-0.7.2/` to a location Kodi can browse. Their SHA-256 checksums are in the same folder. To create them from source, see [Build locally](#build-locally).
2. In Kodi, open **Add-ons → Install from zip file**. Install `script.tessera.layout-0.7.2.zip` first and `skin.tessera-0.7.2.zip` second. Review Kodi's normal local ZIP confirmation if it appears.
3. Open **Settings → Interface → Skin**, select **Tessera**, and choose **Yes** to keep it.
4. Return to Home to open Tessera. The underlying Home also has **Open Tessera** and **Settings** buttons.

Tessera briefly shows its splash when Kodi starts at Home. Use **Skin settings → General → Show Tessera startup splash** to turn it off.

You can return to Estuary from **Settings → Interface → Skin**. Tessera's saved layout remains in the active Kodi profile.

### If Mosaic 0.5.2 is also installed

Tessera has its own canvas. To bring your Mosaic pages across, open **Edit Home → Canvas → Import Mosaic layout** before saving any Tessera edits. Review the import counts and confirm. [Migration and rollback](docs/TESSERA-MIGRATION.md)

To use **Add to Tessera**, select the Tessera skin, then disable **Mosaic Home** (`script.mosaic.layout`) under **My add-ons → Program add-ons**. If Kodi reports that the old skin depends on it, disable the inactive Mosaic skin first. Keep the Mosaic profile data. To switch back, re-enable the old companion and skin and select Mosaic again.

## Directional remote guide

| Task | Controls |
| --- | --- |
| Open a tile | Use the directional buttons to focus it and press Select. |
| Change pages | Press Left or Right past the last focusable tile in that direction. Each page remembers your last tile; on a first visit Tessera picks a tile near the arrival edge. |
| Enter editing | From the top row, press Up to **Edit Home**, then Select. |
| Pick up and move | Focus a tile and press Select. Move one cell at a time with the arrows. The carried tile stays highlighted. |
| Carry a tile to another page | Move it to the left or right edge and press outward. Tessera previews the transfer if the destination edge has room for the full tile. Back returns the tile to its original page and position. |
| Save or cancel | Select places the tile. Back discards the current preview. Back again leaves Edit Home. |
| Resize a tile | In editing mode, press Up from the top row and choose **Resize**. Select the tile and footprint, review the preview, then press Select to save or Back to cancel. |
| Manage pages | Choose **Canvas → Add page** to start empty, use a template, generate from media, Kodi favourites or a movie smart playlist, or duplicate an existing page. Review the preview before saving. |
| Customize a tile | In the edit toolbar choose **Tile** to add a tile or change its content, appearance or action. Preview and save with Select or cancel with Back. |
| Theme a page | Choose **Canvas → Page theme** in the edit toolbar. Select saves the preview and Back cancels it. Cinema and Science fiction can show local fanart as you change focus. |
| Reduce movement | Use **Reduce motion** to switch to immediate tile and page placement. |
| Browse a library widget | Select **Recently Added** or **Continue Watching**. Select a media row for its options. Back returns to Home. |
| Add a living tile | Choose **Tile → Add content tile** and pick recent media or a random library source. Choose the refresh interval. The tile keeps the displayed item while it has focus. |
| Show focused information | Choose **Canvas → Page appearance options** to preview an information strip above the grid. |

A blocked fit leaves the preview in its last valid position. Large tiles can swap with one neighbor if both rectangles fit. Each page has its own 4 × 4 grid. A page containing only decorative tiles can still be reached and edited.

For optional photography or artwork, open **Add-ons → Install from repository → Kodi Add-on repository → Image collections** and install a pack such as **Skin Backgrounds – Titanium**. In Tessera's tile or page appearance menu, choose **Resource image**, select an image from the installed pack and confirm the preview.

Use **Tile → Add content tile** for **Kodi favourite**, **Favourites collection**, **Smart playlist**, **Rotating smart playlist**, or **Installed video add-on**. The favourites collection opens a list of supported entries. A smart playlist opens a local movie collection. **Canvas → Add page → From smart playlist** turns a short selection into an editable page. The rotating version keeps the pictured film stable while you have it selected. The video add-on picker can open the add-on root or a supported folder chosen from that root.

Choose **Canvas → Page background → Tile spacing** for spacious, standard or compact gutters without moving tiles. From the same menu, choose a resource image and **Rotating resource images** to cycle through its installed pack, or choose **Now-playing artwork** for local Kodi artwork. Use **Tessera wordmark** to hide the logo and name on a page. [Content formats and compatibility](docs/TESSERA-DESIGN.md)

See the [0.6.2 qualification summary](docs/BASELINE.md) and [layout and compatibility guide](docs/TESSERA-DESIGN.md). Report reproducible issues through the repository issue tracker with your Kodi version and platform. Contributions go through focused branches and pull requests.

## Build locally

Use Python 3.12, the same minor version as CI. From the repository root:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -B tools/package.py --check
```

The check validates both manifests, their matching versions and dependency, and the required files. Metadata artwork is optional; each declared icon, fanart or screenshot must point to a packaged file using an add-on-relative path. The check runs the suite, verifies ZIP paths and `SHA256SUMS`, and compares the checksums of two clean temporary builds. ZIP bytes are reproducible with the same source and Python/zlib toolchain; a different zlib version can produce different compressed bytes.

To keep installable ZIPs and their `SHA256SUMS`, run `python -B tools/package.py`. This creates `dist/tessera-<version>/` and refuses to replace an existing directory. If you already have qualified ZIPs there, build elsewhere with `python -B tools/package.py --output-dir dist/rebuild`. On Linux, run `sha256sum -c SHA256SUMS` from the versioned output directory to recheck a retained build.

Pillow 10.2.0 is pinned to prebuilt wheels for the development artwork tests. The generated launcher XML and PNG assets are included in source. To regenerate them after design changes, run `python -B tests/build_visuals.py` in the same environment. Kodi itself needs no pip packages, Lab server or Toolkit to run Tessera.

For the icons, fanarts and startup image, see the [editable brand source, renderer and attribution](docs/brand/README.md).

The skin includes Omega's standard Estuary windows with their original notices. See [skin attribution](skin.tessera/NOTICE.md) and the [companion license](script.tessera.layout/LICENSE).
