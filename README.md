# Tessera Skin for Kodi

Your media, your mosaic

![Tessera skin artwork](resources/fanart.jpg)

**Tessera Skin** (`skin.tessera`) is the full Kodi skin shown as **Tessera** in Kodi. It replaces Kodi Home with pages you can arrange using a directional remote. Put movies, shows, music, favourites, shortcuts and widgets on your own tiles. Kodi's library, playback controls and settings still open in their usual windows.

The required **Tessera Skin Companion** (`script.tessera.layout`) provides the tile editor and saves layouts in the active Kodi profile. Kodi currently displays the companion as **Tessera Home**. For a standalone canvas that keeps your selected skin, choose [Tessera Home (`script.tessera.home`)](https://github.com/kcook98765/script.tessera.home). Choose either product. Both run in Kodi without Kodi Lab, Kodi Agent Toolkit, OpenCode or an AI service.

**Tessera Skin and its companion 0.8.7 are available as a public ALPHA for Kodi 21 Omega.** See [compatibility and help](#compatibility-and-help) before installing on your everyday profile.

## Install on Kodi 21 Omega

1. Follow the [kcook-lab-repo installation guide](https://github.com/kcook98765/kcook-lab-repo#repository-installation).
2. In Kodi, open **Add-ons → Install from repository → kcook-lab-repo → Look and feel → Skin → Tessera** and choose **Install**. Kodi automatically installs the required Tessera Skin Companion (`script.tessera.layout`, version 0.8.7 or newer). The standalone add-on (`script.tessera.home`) is a separate product.
3. Open **Settings → Interface → Skin**, select **Tessera**, then choose **Yes** to keep it. Return to Home to open Tessera. If you see the fallback Home screen, choose **Open Tessera**.

To switch back, select **Estuary** from the same skin settings. Switching skins keeps your saved layout. For an upgrade, back up your profile with Kodi closed, switch to Estuary before updating the pair, and reselect Tessera afterward. To turn off Tessera's startup image, open **Skin settings → General → Show Tessera startup splash**.

### Manual installation from release ZIPs

1. Download the two install ZIPs from the [0.8.7 ALPHA release](https://github.com/kcook98765/kcook-lab-repo/releases/tag/tessera-omega-0.8.7-alpha). Verify them against the release checksums and put them somewhere Kodi can browse. [Companion ZIP](https://github.com/kcook98765/kcook-lab-repo/releases/download/tessera-omega-0.8.7-alpha/script.tessera.layout-0.8.7.zip) · [Skin ZIP](https://github.com/kcook98765/kcook-lab-repo/releases/download/tessera-omega-0.8.7-alpha/skin.tessera-0.8.7.zip)
2. In **Add-ons → Install from zip file**, install the **companion first**, then the **skin**, and activate Tessera as above. Kodi may ask you to enable **Unknown sources**. You can restore your previous setting after installing.

The two versioned ZIPs are the qualified installation packages. GitHub's **Code → Download ZIP** follows the moving source branch. The release also supplies complete source archives and links to fixed candidate sources.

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

- The published 0.8.7 pair passed a clean installation from the live repository on managed Linux Kodi 21.3 Omega. Qualification also covered activation, cold startup and layout persistence after restart. A separate staged upgrade from 0.8.5 preserved the layout and imported artwork. [Release qualification](https://github.com/kcook98765/kcook-lab-repo/issues/18#issuecomment-7295277635)
- Kodi 22 Piers is outside this ALPHA's scope. Earlier checks were static only; running Tessera in Piers has not been verified.
- Physical devices and remotes, including Android TV, NVIDIA Shield, LibreELEC and HDMI-CEC, have not been tested. Test with a local Kodi profile and back it up before experimenting.
- Live TV and PVR use inherited Estuary windows. Live PVR setups and workflows have not been qualified for this ALPHA.

Report reproducible skin and companion problems on the [Tessera issues page](https://github.com/kcook98765/skin.tessera/issues). Include your Kodi version, platform or device, both installed Tessera versions, and the steps to reproduce the problem.

## Credits and licenses

Tessera Skin uses Kodi windows and artwork adapted from Estuary by phil65 and Team Kodi. See [LICENSE](LICENSE) for the skin code and [NOTICE](NOTICE.md) for artwork, fonts and attribution.
