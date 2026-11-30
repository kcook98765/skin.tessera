# Tessera physical-device checklist

Run on ordinary Kodi **21.3 Omega** with the Tessera candidate under test. Record the actual device, display mode and input path for every pass.

## Prepare and install

- [ ] Start in Estuary in an [isolated local Kodi profile](https://kodi.wiki/view/Profiles) with a few playable library items and sample PNG/JPEG artwork. Back up [Kodi userdata](https://kodi.wiki/view/Userdata) with Kodi stopped before installing; add-on installation can affect other profiles.
- [ ] Put the matching candidate ZIPs in a folder Kodi can browse. On Android TV or NVIDIA Shield, use a Kodi-readable local folder and check Kodi's storage access if the files are missing. Add the folder in [File manager](https://kodi.wiki/view/File_manager) if needed. Enable **Unknown sources** if Kodi requests it for the trusted ZIPs. Use [Install from zip file](https://kodi.wiki/view/Add-on_manager) to install `script.tessera.layout` first, then `skin.tessera`. Verify both installed, then restore the previous Unknown sources setting.
- [ ] Activate Tessera in [Settings → Interface → Skin](https://kodi.wiki/view/Settings/Interface/Skin). Confirm if the screen and controls work, or let the confirmation time out. To recover after activation, switch back to Estuary from the same settings. If settings are unreachable, stop Kodi and restore the pre-test profile checkpoint before relaunching.

## Exercise the home screen

- [ ] **Startup and input.** Start Kodi from a stopped state. Verify Home loads with visible focus. Test arrows, Select, Back and the context-menu action on the primary remote. Record the Shield remote, TV remote over [HDMI-CEC](https://kodi.wiki/view/CEC), and separate Bluetooth remote or controller as distinct input paths. Note missing or doubled actions and mark unavailable paths N/A.
- [ ] **Edit and create.** From the top row, press Up and select **Edit Home**. Under **Canvas → Add page**, preview and cancel, then create and name a page. Verify the canceled page is absent and the saved page is reachable.
- [ ] **Move and cancel.** Pick up a tile with Select and carry it through the horizontal edge to a neighboring page with a free entry slot. Press Back and verify both pages return to their original placements. Repeat and press Select. Verify that the tile appears once, at the destination, and other tiles stay put.
- [ ] **Contextual creation.** Open a local library item's context menu and use the Tessera action to add it to a page. Verify the destination tile opens the intended item.
- [ ] **Appearance and Undo.** Choose **Canvas → Page background → Local image**. Cancel the staged import and verify the previous background remains. Repeat, confirm, then use **Undo** and verify it restores the prior background. If testing Mosaic migration, use a separate fresh profile with a backed-up Mosaic layout. Run **Import Mosaic layout** before saving any Tessera edits and verify the preview counts and imported pages.
- [ ] **Foreground controls.** In Tessera 0.8.5 or later, use **Tile → Change appearance → Foreground image** to move and tint an icon on a tile with a separate background. Compare the preview with the saved result, confirm that the background remains visible in the picker, and verify the tile still opens the same item.
- [ ] **Playback and persistence.** Play a local title, stop, and return Home. Check focus and navigation. Leave a saved layout change and imported image in place, restart Kodi, and verify the pages, moved tile and artwork persist.
- [ ] **TV presentation and pressure.** At normal seating distance, check labels, focus contrast and edge clipping with the TV's current overscan settings. Navigate rapidly through artwork-heavy pages, then repeat playback and return. Watch for dropped input, animation stalls, sustained blank textures, slow redraws or Kodi exiting. Record memory readings if your usual tooling is available.

**Record** the candidate, device, OS, Kodi version, display mode and input path. Use `Check | Pass / Fail / N/A | observed result or repro steps`.

**Rollback.** Switch to Estuary, stop Kodi, and restore the pre-test profile checkpoint if needed. When restoring Tessera data, restore the canvas and its `artwork/` folder together from the same checkpoint under `special://profile/addon_data/script.tessera.layout/`. [Migration and rollback](TESSERA-MIGRATION.md)
