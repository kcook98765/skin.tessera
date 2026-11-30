# Personal artwork

To change a page, open **Edit Home → Canvas → Page background → Local image**. For a tile, open **Tile → Change appearance** and choose **Local image**. Kodi opens its picture browser with thumbnails. Select a PNG or JPEG to show it on the canvas. Select again to save or press Back to cancel.

Use **Foreground icon** in tile appearance to combine a background with a separate foreground image. Choose **Installed skin icon**, browse an enabled Kodi skin icon pack, or use a local image. **Auto** uses the tile's normal foreground, **Hidden** clears it, and **Use page default** inherits the page's tile setting. This keeps the tile's underlying content and action intact.

**Choose imported image** can reuse a saved picture in either role. Copying and pasting appearance can reuse the same picture on other tiles. Selecting a page picture sets a fixed background. **Background source** can switch back to focused, rotating, or playing artwork, with that picture available as an underlying fallback. The rotating mode needs an enabled image pack. Dynamic-mode previews use stills of available local art.

## Storage and recovery

Tessera supports local PNG and JPEG up to 12 MiB and 16 megapixels, with at most 8192 pixels per side. It stages an image in a temporary file and checks the layout revision before publishing. The saved copy lives under `artwork/` in the current Tessera Kodi profile. Matching content is shared, and new copies are bounded by a 256 MiB profile budget. A canvas file keeps only a digest filename. Back leaves both the saved canvas and its artwork library intact. A failed layout write after successful image publication can leave a reusable copy.

The selected local file can be moved after confirmation. If the profile copy becomes unavailable, the canvas falls back to the remaining sources. Restore the profile artwork folder alongside the canvas after moving to another device. The copied bytes retain image metadata. Network URLs and credentials are excluded from artwork references, and importing from a Kodi network share is outside the supported scope. Image publication requires a local profile filesystem with hard-link support.

Existing canvases load as before. Older Tessera versions do not read the new appearance keys. Keep your pre-upgrade canvas or a full Kodi profile checkpoint for rollback once you have saved a local image or an independent icon. The original Mosaic migration action remains available.

## Selector scope

Composed selector samples use the current tile's media, independent artwork, size, accent and text. The full canvas shows the exact result after Select. A sample simplifies some title wrapping, poster stacks, transparency and focus details. Playback progress in the sample appears as a percentage. Preset geometry sets foreground placement and size. Separate opacity, size and positioning sliders remain future work. [Visual selector coverage](VISUAL-SELECTORS.md)
