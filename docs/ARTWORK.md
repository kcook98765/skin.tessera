# Personal artwork

To change a page, open **Edit Home → Canvas → Page background → Local image**. For a tile, open **Tile → Change appearance → Tile background → Local background image**. Kodi opens its picture browser with thumbnails. Select a PNG or JPEG to show it on the canvas. Select again to save or press Back to cancel.

Use **Foreground image → Image source** to combine a background with a separate foreground image. Choose **Installed skin icon** to browse an enabled Kodi skin icon pack, or use a local image. **Auto** uses the tile's normal foreground, **Hidden** clears it, and **Use page default** inherits the page's tile setting. **Media artwork → Media artwork mode → Media artwork off** disables automatic artwork and keeps assigned background and foreground settings.

In **Foreground image**, set **Position**, **Size**, **Tint** or **Foreground opacity** independently. **Original colors** keeps the source colors. The optional tints multiply those colors, so their effect varies with the source image. **Original colors** and **100%** opacity are explicit choices. Choose **Use page default** to follow the page's tile settings. **Reset adjustments** removes the four foreground adjustments and keeps the image source and background settings. **Canvas → Default tile appearance** sets the values shared by tiles that inherit them.

Preset size and position use the preset's original composition. A custom size or anchor keeps the image above a lower caption band. The nine anchors refer to that image area, including the three bottom anchors. Size is relative to the area above the caption. Choosing a position with **Preset size** uses 75% there. Short tiles may truncate long captions. Tall tiles have room for two title lines, and the focused information strip can still show the full name. Tessera preserves image proportions. The adjustments affect assigned images, available automatic glyphs and actual clear logos. Covers used in place of missing logos, collection strips, and the fallback for a missing assigned image use their original presentation.

**Tile background → Background image opacity** fades the tile's background image, including media art used as a backdrop. At 0% the tile's base shows through. Foreground 0% also keeps the image choice and its space. In the staged canvas press Select to save, Back to cancel, or **Undo** after saving.

**Text and indicators → Show title** controls the title painted on the tile separately from **Show metadata** and playback indicators. **Show** keeps the title visible on an unfocused Poster-only tile. **Hide** still provides its name in focus and in the optional information strip. **Use page default** inherits the page's tile setting. The Poster-only preset normally shows the title only while focused when an image is visible and metadata is off.

**Choose imported image** can reuse a saved picture in either role. Copying and pasting appearance can reuse the same picture on other tiles. Selecting a page picture sets a fixed background. **Background source** can switch back to focused, rotating, or playing artwork, with that picture available as an underlying fallback. The rotating mode needs an enabled image pack. Dynamic-mode previews use stills of available local art.

## Storage and recovery

Tessera supports local PNG and JPEG up to 12 MiB and 16 megapixels, with at most 8192 pixels per side. It stages an image in a temporary file and checks the layout revision before publishing. The saved copy lives under `artwork/` in the current Tessera Kodi profile. Matching content is shared, and new copies are bounded by a 256 MiB profile budget. A canvas file keeps only a digest filename. Back leaves both the saved canvas and its artwork library intact. A failed layout write after successful image publication can leave a reusable copy.

The selected local file can be moved after confirmation. If the profile copy becomes unavailable, the canvas falls back to the remaining sources. Restore the profile artwork folder alongside the canvas after moving to another device. The copied bytes retain image metadata. Network URLs and credentials are excluded from artwork references, and importing from a Kodi network share is outside the supported scope. Image publication requires a local profile filesystem with hard-link support.

Existing canvases load as before. Older Tessera versions can reject canvases that use newer appearance keys. Keep a pre-upgrade canvas and artwork directory or a full Kodi profile checkpoint for rollback. The original Mosaic migration action remains available.

## Selector scope

Composed selector samples use the current tile's media, independent artwork, footprint, accent and text. Position uses a 3×3 diagram, size uses relative samples, and tint and foreground opacity use swatches. The full canvas shows the result after Select. Composed samples simplify title wrapping, poster stacks, foreground geometry and focus details. Playback progress appears as a percentage. [Visual selector coverage](VISUAL-SELECTORS.md)
