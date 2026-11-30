# Tessera for Kodi

![Tessera — Your media, your mosaic](skin.tessera/resources/fanart.jpg)

Tessera is experimental software. This branch builds the paired 0.8.5 candidate for Kodi 21.3 Omega. See [Compatibility and platform limits](#compatibility-and-platform-limits) for tested configurations.

Tessera is a television home screen you can arrange using a directional remote. Put shortcuts, local media, people, widgets and decorative tiles on your own pages. Open **Edit Home** to pick up a tile and move it on the same page or carry it to the next. Tessera uses Kodi's library, native dialogs and standard windows.

In Kodi's library, use **Add to Tessera** from a supported item's context menu. Compare page layouts and free space, select a tile style, and confirm. In a movie's information dialog, highlight a cast member and press Down for **Add actor**. Actors, sets, genres and shows can also generate an editable page of local titles.

## Screenshots

| Default Home | Cinema page |
| --- | --- |
| ![Default Home with the Movies tile focused and library widgets below](skin.tessera/resources/screenshots/01-default.jpg) | ![Screening Room page with movie artwork and a smart playlist tile](skin.tessera/resources/screenshots/02-cinema.jpg) |
| **Moving a tile** | **Dynamic tiles** |
| ![Edit Home preview with the Movies tile picked up](script.tessera.layout/resources/screenshots/08-move.jpg) | ![Screenings page with a rotating playlist pick, movie progress and clock](skin.tessera/resources/screenshots/10-living.jpg) |
| **Layout templates** | **Artwork choices** |
| ![Cinema showcase template selected with a four-by-four layout preview](docs/screenshots/template-preview.png) | ![Artwork selector with a preview of the Signal Archive fanart](docs/screenshots/artwork-preview.png) |
| **Foreground position picker** | **Tint preview on the canvas** |
| ![Bottom-left foreground anchor shown in a three-by-three diagram above the caption area](docs/screenshots/foreground-position.png) | ![A large tinted icon above its caption and independent background during preview](docs/screenshots/foreground-tint.png) |

These 1280 × 720 screenshots are from native Kodi Lab sessions on Kodi 21.3 Omega with a synthetic profile. The bottom row shows 0.8.5. Browse the original [skin gallery](skin.tessera/resources/screenshots) and [companion gallery](script.tessera.layout/resources/screenshots).

## Install on Kodi 21.3 Omega

1. Copy both ZIPs from `dist/tessera-0.8.5/` to a location Kodi can browse. Their SHA-256 checksums are in the same folder. To create them from source, see [Build locally](#build-locally).
2. In Kodi, open **Add-ons → Install from zip file**. Install `script.tessera.layout-0.8.5.zip` first and `skin.tessera-0.8.5.zip` second. Review Kodi's normal local ZIP confirmation if it appears.
3. Open **Settings → Interface → Skin**, select **Tessera**, and choose **Yes** to keep it.
4. Return to Home to open Tessera. The underlying Home also has **Open Tessera** and **Settings** buttons.

Tessera briefly shows its splash when Kodi starts at Home. Use **Skin settings → General → Show Tessera startup splash** to turn it off.

You can return to Estuary from **Settings → Interface → Skin**. Tessera's saved layout remains in the active Kodi profile.

### Layout data and Mosaic migration

Mosaic was Tessera's original internal working name. The same contributor renamed the project before public release. The migration instructions use the names shown in those older builds.

Tessera saves a separate layout in each Kodi profile. Back up the active profile before moving devices or rolling back. To copy a Mosaic 0.5.2 layout, switch to that Kodi profile and open **Edit Home → Canvas → Import Mosaic layout** before saving any Tessera edits. Review the page and tile counts, then confirm with Select or cancel with Back. Import leaves the original Mosaic data in place. [Migration and rollback](docs/TESSERA-MIGRATION.md)

To use **Add to Tessera**, select the Tessera skin, then disable **Mosaic Home** (`script.mosaic.layout`) under **My add-ons → Program add-ons**. If Kodi reports that the old skin depends on it, disable the inactive Mosaic skin first. Keep the legacy add-on data in the Kodi profile. To switch back, re-enable the old companion and skin and select Mosaic again.

## Directional remote guide

| Task | Controls |
| --- | --- |
| Open a tile | Use the directional buttons to focus it and press Select. |
| Change pages | Press Left or Right past the last focusable tile in that direction. Each page remembers your last tile; on a first visit Tessera picks a tile near the arrival edge. |
| Enter editing | From the top row, press Up to **Edit Home**, then Select. |
| Pick up and move | Focus a tile and press Select. Move one cell at a time with the arrows. The carried tile stays highlighted. |
| Carry a tile to another page | Move it to the left or right edge and press outward. Tessera previews the transfer if the destination edge has room for the full tile. Back returns the tile to its original page and position. |
| Save or cancel | Select places the tile. Back discards the current preview. Back again leaves Edit Home. |
| Undo a saved edit | Choose **Undo** in the edit toolbar. |
| Resize a tile | In editing mode, press Up from the top row and choose **Resize**. Select the tile and footprint, review the preview, then press Select to save or Back to cancel. |
| Manage pages | Choose **Canvas → Add page** to start empty, use a template, generate from media, Kodi favourites or a movie smart playlist, or duplicate an existing page. Review the preview before saving. |
| Customize a tile | In the edit toolbar choose **Tile** to add a tile or change its content, appearance or action. Preview and save with Select or cancel with Back. |
| Theme a page | Choose **Canvas → Page theme** in the edit toolbar. Select saves the preview and Back cancels it. Cinema and Science fiction can show local fanart as you change focus. |
| Reduce movement | Use **Reduce motion** to switch to immediate tile and page placement. |
| Browse a library widget | Select **Recently Added** or **Continue Watching**. Select a media row for its options. Back returns to Home. |
| Show focused information | Choose **Canvas → Page appearance options** to preview an information strip above the grid. |

A blocked fit leaves the preview in its last valid position. Large tiles can swap with one neighbor if both rectangles fit. Each page has its own 4 × 4 grid. A page containing only decorative tiles can still be reached and edited.

### Templates and dynamic tiles

Choose **Edit Home → Canvas → Add page → Layout template** for Cinema showcase, Media wall, Music collection, Television dashboard, Minimalist, or Clock, music and pictures. Name the page, then press Select to keep the preview or Back to discard it. The template creates an ordinary page whose tiles you can move, resize and customize.

Choose **Edit Home → Tile → Add content tile** for a clock, now-playing tile, or a rotating selection of recent movies, recent episodes, random movies, random TV shows or movies from a smart playlist. For a rotating source, pick a refresh interval. The tile holds the displayed item while focused or while you edit, so you can act on what you see.

The same menu can add a **Kodi favourite**, a **Favourites collection** of supported entries, a **Smart playlist** that opens a local movie collection, or an **Installed video add-on** that opens its root or a supported folder. **Canvas → Add page → From smart playlist** turns a short selection into an editable page.

### Appearance and clipboard

In **Tile → Change appearance**, **Style preset** is the first option. Open **Tile background** to choose a local or installed background image and adjust its opacity. Open **Foreground image** to choose a separate local picture or Kodi skin icon and adjust its position, size, tint and opacity. Choose **Media artwork off** to turn off automatic artwork without removing independent images. [Personal artwork and rollback](docs/ARTWORK.md)

Use Up and Down to compare the previews in an appearance picker. **Select** chooses the focused option and shows the change on the canvas. Press **Select** again to save it or **Back** to return to the original canvas. You can also press **Back** while browsing a picker to leave without choosing anything. Previews use local library artwork, installed resources, or diagrams and swatches.

Use **Tile → Copy appearance** and **Tile → Paste appearance** to reuse a tile's explicit styling. In **Canvas → Page appearance options**, you can apply the copied style to all tiles on a page or use **Copy page appearance** and **Paste page appearance** to transfer a page's background and tile defaults. You can switch pages between copying and pasting. These actions preserve tile positions, content and actions. Press Select to apply the preview or Back to cancel.

For optional photography or artwork, open **Add-ons → Install from repository → Kodi Add-on repository → Image collections** and install a pack such as **Skin Backgrounds – Titanium**. In Tessera, choose **Tile background → Installed background image** or **Page background → Resource image**. Browse installed packs and images with the remote. The focused row shows its artwork beside the list. [Visual selector coverage](docs/VISUAL-SELECTORS.md)

Choose **Canvas → Page background → Tile spacing** for spacious, standard or compact gutters without moving tiles. From the same menu, choose a resource image and **Rotating resource images** to cycle through its installed pack, or choose **Now-playing artwork** for local Kodi artwork. Use **Tessera wordmark** to hide the logo and name on a page. [Content formats and compatibility](docs/TESSERA-DESIGN.md)

## Compatibility and platform limits

- The [0.6.2 baseline](docs/BASELINE.md) was exercised on stock Kodi 21.3 Omega. Kodi 22 Piers had static checks only; native compatibility is still open.
- Physical remotes (CEC, Bluetooth and IR) and devices such as Android TV, NVIDIA Shield and LibreELEC still need qualification. Windows profile storage, TV overscan and performance on lower-powered devices also remain open. [Physical-device checklist](docs/PHYSICAL-DEVICE-CHECKLIST.md)
- Use a local Kodi profile for layout persistence. Mosaic import and local smart playlist discovery require platform support for safe local file access; media-file favourites also require POSIX support. Smart playlist tiles support simple movie `.xsp` playlists. See the [layout and compatibility guide](docs/TESSERA-DESIGN.md) for supported formats.

Report reproducible issues through the repository issue tracker with your Kodi version and platform. Contributions go through focused branches and pull requests.

## Build locally

Use Python 3.12, the same minor version as CI. From the repository root:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -B tools/package.py --check
```

The check validates both manifests, their matching versions and dependency, and the required files. Each declared artwork asset must use an add-on-relative path. The suite checks the ordered galleries (at most 10 screenshots per add-on), JPEG dimensions and unchanged ZIP contents. The check also verifies ZIP paths and `SHA256SUMS`, and compares the checksums of two clean temporary builds. ZIP bytes are reproducible with the same source and Python/zlib toolchain; a different zlib version can produce different compressed bytes.

To keep installable ZIPs and their `SHA256SUMS`, run `python -B tools/package.py`. This creates `dist/tessera-<version>/` and refuses to replace an existing directory. If you already have qualified ZIPs there, build elsewhere with `python -B tools/package.py --output-dir dist/rebuild`. On Linux, run `sha256sum -c SHA256SUMS` from the versioned output directory to recheck a retained build.

Pillow 10.2.0 is pinned to prebuilt wheels for the development artwork tests. The generated launcher XML and PNG assets are included in source. To regenerate them after design changes, run `python -B tests/build_visuals.py` in the same environment. Kodi itself needs no pip packages, Lab server or Toolkit to run Tessera.

## Acknowledgements and licenses

Kodi Lab and Kodi Agent Toolkit supported native capture and validation. OpenCode assisted with implementation, and Codex independently reviewed the results. [Kodi Lab](https://github.com/kcook98765/kodi-lab), [Kodi Agent Toolkit](https://github.com/kcook98765/kodi-agent-toolkit), [OpenCode](https://opencode.ai/), [Codex](https://developers.openai.com/codex/)

See the [gallery attribution](docs/brand/GALLERY.md) and [0.7.3 development notes](docs/changes/0.7.3.md).

For the icons, fanarts and startup image, see the [editable brand source, renderer and attribution](docs/brand/README.md).

The skin includes Omega's standard Estuary windows with their original notices. See [skin attribution](skin.tessera/NOTICE.md) and the [companion license](script.tessera.layout/LICENSE).
