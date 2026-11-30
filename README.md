# Tessera for Kodi

Your media, your mosaic

![Tessera skin artwork](resources/fanart.jpg)

Tessera turns Kodi Home into a set of pages you can arrange with a directional remote. Put movies, shows, music, favourites, shortcuts and widgets on your own tiles. Kodi's library, playback controls and settings still open in the usual windows. The companion add-on, **Tessera Home**, provides the tile editor and saves layouts in the active Kodi profile.

## Install on Kodi 21.3 Omega

1. Download **[Tessera Home companion ZIP](https://github.com/kcook98765/script.tessera.layout/archive/refs/heads/main.zip)** first, then the **[Tessera skin ZIP](https://github.com/kcook98765/skin.tessera/archive/refs/heads/main.zip)**. Use both archives as downloaded. Put them somewhere Kodi can browse.
2. In Kodi, open **Add-ons → Install from zip file**. If Kodi asks you to enable **Unknown sources**, enable it for these ZIPs and restore your previous setting afterward. Install the **companion first**, then the **skin**. Tessera 0.8.6 requires Tessera Home 0.8.6 or newer.
3. Open **Settings → Interface → Skin**, select **Tessera**, then choose **Yes** to keep it. Return to Home to open Tessera. If you see the fallback Home screen, choose **Open Tessera**.

To switch back, select **Estuary** from the same skin settings. Switching skins keeps your saved layout. To turn off Tessera's startup image, open **Skin settings → General → Show Tessera startup splash**.

## Using Tessera

- **Open a tile:** Move the focus with the arrows and press Select. Press Left or Right past the edge of a page to move between pages.
- **Move a tile:** From the top row, press Up and choose **Edit Home**. Focus a tile and press Select to pick it up. Move it with the arrows, then press Select to place it or Back to cancel. Carry a tile past the left or right edge to preview moving it to another page if there's room.
- **Build a page:** In Edit Home, open **Canvas → Add page**. Start empty or pick a template. Use **Tile** to change a tile's content or appearance, or use **Add to Tessera** from the context menu of a supported Kodi library item.
- **Personalize your tiles:** Choose **Tile → Change appearance** to preview a style or add your own [background and foreground images](docs/ARTWORK.md). Press Select to save the preview or Back to discard it.

If you used an older build named Mosaic, see [how to import its layout](docs/TESSERA-MIGRATION.md). Back up your active Kodi profile before moving to another device or rolling back.

## Screenshots

| Default Home | Cinema page |
| --- | --- |
| ![Default Home with Movies in focus and library widgets below](resources/screenshots/01-default.jpg) | ![Screening Room page with movie artwork and a smart playlist tile](resources/screenshots/02-cinema.jpg) |
| **Moving a tile** | **Dynamic tiles** |
| ![Edit Home preview with the Movies tile picked up](resources/screenshots/08-move.jpg) | ![Screenings page with a rotating playlist pick, progress and a clock](resources/screenshots/10-living.jpg) |
| **Foreground position picker** | **Tint preview** |
| ![A three-by-three position diagram with the bottom-left anchor selected](docs/screenshots/foreground-position.png) | ![A tinted icon over an independent tile background](docs/screenshots/foreground-tint.png) |

Browse the [full skin gallery](resources/screenshots), [more editor screenshots](docs/screenshots) and [gallery credits](docs/brand/GALLERY.md).

## Compatibility and help

The main branches carry Tessera development builds. The [Tessera Home companion repository](https://github.com/kcook98765/script.tessera.layout) documents its responsibilities and compatibility.

- The 0.8.5 baseline was qualified in Kodi 21.3 Omega. Version 0.8.6 reorganizes how the add-ons are packaged and keeps the same skin behavior and visuals.
- Kodi 22 Piers had static checks only; running Tessera in Piers has not been verified.
- Physical devices and remotes, including Android TV, NVIDIA Shield, LibreELEC and HDMI-CEC, have not been tested. Use a local Kodi profile for layout storage.

Report reproducible problems on the [Tessera issues page](https://github.com/kcook98765/skin.tessera/issues). Include your Kodi version, platform, installed Tessera versions, and the steps to reproduce the problem.

## Credits and licenses

Tessera uses Kodi windows and artwork adapted from Estuary by phil65 and Team Kodi. See [LICENSE](LICENSE) for the skin code and [NOTICE](NOTICE.md) for artwork, fonts and attribution.
