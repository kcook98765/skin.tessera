# Personal artwork

To change a page, open **Edit Home → Canvas → Page background → Local image**. For a tile, open **Tile → Change appearance → Tile background → Local background image**. Kodi opens its picture browser with thumbnails. Select a PNG or JPEG to show it on the canvas. Select again to save or press Back to cancel.

Use **Foreground image → Image source** to combine a background with a separate foreground image. Choose **Installed skin icon** to browse an enabled Kodi skin icon pack, or use a local image. **Auto** uses the tile's normal foreground, **Hidden** clears it, and **Use page default** inherits the page's tile setting. **Media artwork → Media artwork mode → Media artwork off** disables automatic artwork; independent backgrounds and assigned foreground images can still show.

In **Foreground image**, set **Position**, **Size**, **Tint** or **Foreground opacity** independently. **Original colors** leaves the source colors intact. It and **100%** opacity are explicit choices: to follow the page's tile defaults instead, choose **Use page default**. **Reset adjustments** removes the four foreground adjustments while keeping the image source and background settings. **Canvas → Default tile appearance** sets the values shared by tiles that inherit them.

With preset size and position, the existing composition is unchanged. A custom size or anchor keeps the image above a lower caption band. The nine anchors refer to that image area, including the three bottom anchors. Size is relative to the safe image area; an anchor with **Preset size** uses the standard 75% there. The full title remains attached to the tile; short tiles may truncate long captions, while tall tiles have room for two title lines. Tessera preserves image proportions. The adjustments affect assigned images, available automatic glyphs and actual clear logos. Covers used in place of missing logos, collection strips, and the fallback for a missing assigned image retain their original presentation.

**Tile background → Background image opacity** fades the tile's resolved background image (including media art used as a backdrop) independently of the foreground and page backdrop. At 0% the tile's base shows through; the image choice is retained. Foreground 0% likewise keeps the image choice and its space. Changes use the existing canvas preview: Select to save, Back to cancel, or **Undo** after saving.

**Text and indicators → Show title** controls the title painted on the tile, separately from **Show metadata** and playback indicators. **Show** keeps the title visible even on an unfocused Poster-only tile. **Hide** keeps the tile's name on its native Select target and in the focused information strip when enabled. **Use page default** inherits the page's tile setting. With no override at either level, the original preset behavior applies: a Poster-only tile with a visible image and metadata off normally shows its title only when focused.

**Choose imported image** can reuse a saved picture in either role. Copying and pasting appearance can reuse the same picture on other tiles. Selecting a page picture sets a fixed background. **Background source** can switch back to focused, rotating, or playing artwork, with that picture available as an underlying fallback. The rotating mode needs an enabled image pack. Dynamic-mode previews use stills of available local art.

## Storage and recovery

Tessera supports local PNG and JPEG up to 12 MiB and 16 megapixels, with at most 8192 pixels per side. It stages an image in a temporary file and checks the layout revision before publishing. The saved copy lives under `artwork/` in the current Tessera Kodi profile. Matching content is shared, and new copies are bounded by a 256 MiB profile budget. A canvas file keeps only a digest filename. Back leaves both the saved canvas and its artwork library intact. A failed layout write after successful image publication can leave a reusable copy.

The selected local file can be moved after confirmation. If the profile copy becomes unavailable, the canvas falls back to the remaining sources. Restore the profile artwork folder alongside the canvas after moving to another device. The copied bytes retain image metadata. Network URLs and credentials are excluded from artwork references, and importing from a Kodi network share is outside the supported scope. Image publication requires a local profile filesystem with hard-link support.

Existing canvases load as before. Older Tessera versions do not read appearance keys they do not recognize. Keep your pre-upgrade canvas or a full Kodi profile checkpoint for rollback before adding newer appearance settings. The original Mosaic migration action remains available.

## Selector scope

Composed selector samples use the current tile's media, independent artwork, footprint, accent and text. Position uses a 3×3 diagram, size uses relative samples, and tint and foreground opacity use swatches. The full canvas shows the result after Select. Composed samples simplify title wrapping, poster stacks, foreground geometry and focus details. Playback progress appears as a percentage. [Visual selector coverage](VISUAL-SELECTORS.md)
