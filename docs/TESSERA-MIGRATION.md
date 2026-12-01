# Install Tessera and import a Mosaic layout

Mosaic was an earlier name for Tessera. Version 0.5.2 used the display names **Mosaic** (`skin.mosaic`) and **Mosaic Home** (`script.mosaic.layout`).

Follow the [Tessera Skin installation guide](../README.md#install-on-kodi-21-omega). Kodi installs Tessera Skin Companion (`script.tessera.layout`) with the skin when using the repository. For manual ZIP installation, install the companion first.

## Bring across a Mosaic 0.5.2 layout

1. Switch to the Kodi profile whose Mosaic layout you want. Activate Tessera Skin and return to its Home screen.
2. Choose **Edit Home → Canvas → Import Mosaic layout** before saving a Tessera edit.
3. Check the page and tile counts. Select **Yes** to import, or **Back** to keep the current Tessera screen.
4. Browse the imported pages and test a few tiles. In Kodi's add-on manager, disable the **Mosaic** skin and **Mosaic Home** companion. The Tessera context action becomes available in supported Kodi library windows once the old companion is disabled. The imported canvas opens without it.

The importer copies the validated layout from `special://profile/addon_data/script.mosaic.layout/canvas-v5.json` into Tessera's own per-profile storage. If it can read a valid Mosaic backup when the primary is unavailable, the prompt names the backup. Layout coordinates, identifiers, content references, appearance, background and remembered focus stay intact. A repeat import refuses an existing Tessera layout, including malformed saved data. A confirmed import uses the same writer lock as ordinary Tessera edits.

Tessera keeps the original Mosaic data. To return to Mosaic, enable its companion and skin and select Mosaic in **Settings → Interface → Skin**. If you choose to uninstall the old add-ons from a device, retain their data when Kodi offers that choice. Use the retained 0.5.2 ZIPs for reinstalling them.

Layout import covers the active profile. Copy a separate profile's settings through Kodi's ordinary profile backup process before changing devices. Existing resource packs and library media remain resolved by Kodi in the destination profile. Missing resources and media use the usual Tessera fallbacks.
