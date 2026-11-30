# Visual selectors

Tessera uses one look for choosing artwork, media and canvas styles. Move through choices with Up and Down. The preview follows the focused row. Select chooses the row. Back closes the list and leaves its original value in place.

For canvas editing, Select opens the existing full-canvas preview. Select there saves the change and Back restores the original canvas. Add to Tessera from a native Kodi library has its own final confirmation and revision check. Focus changes never save the layout.

## Dialog audit

| Entry point | Preview | Remaining text choices |
| --- | --- | --- |
| Tile background → Installed background image / Page background → Resource image | Images from installed packs, with a larger view of the focused image. The saved pack and image are preselected when available. | Install and enable packs in Kodi's repository browser. Source, clear, and empty-state actions remain commands. |
| Tile appearance, tile sizes and shortcut selection | Composed samples use the selected tile's artwork, title, footprint and appearance. Fit, shade, background image opacity, title visibility, metadata and indicator choices have visual examples. | Category navigation and reset remain commands. |
| Foreground image → Position, Size, Tint or Foreground opacity | A 3×3 position diagram, relative size samples and color or opacity swatches. Picker rows distinguish saved overrides from focus and inheritance. | The real canvas shows the chosen adjustment on the actual tile before saving. |
| Page theme, spacing, templates, presets, reorder and duplicate | A 4×4 preview shows the option's footprint, palette and position. The actual page preview retains the real tiles and art. | Naming, removal, wrap, and general canvas commands remain standard Kodi dialogs. |
| Add to Tessera | Available content and cast artwork, followed by destination diagrams, free space and style samples. Full pages are identified and excluded from the selectable destinations. | Duplicate confirmation, page naming and final save confirmation remain text. |
| Media, actors, artists, favourites, add-on folders and collection pickers | Metadata and local artwork where Kodi provides it. Unavailable artwork keeps its row and shows the empty preview. | Play, Resume, Media details, missing-content messages, and source policy choices remain commands. |
| Native Kodi and legacy import | No change to Kodi's native video versions, PVR, game and ordinary settings selectors. | Keyboards, confirmations, Undo and errors remain native. |

Color and accent options show their existing palette. Tessera does not add custom colors or fetch remote images merely to preview them. Kodi's repository workflow handles pack discovery and installation.

**Show title** previews title visibility independently of metadata and playback indicators. Inherited Poster-only behavior is illustrated using the focused tile. The staged canvas uses the real focus and caption layout.

## Architecture

Panel samples combine the local photo, foreground, title and details in the existing dialog. Background modes preview available stills. The companion passes real Kodi list items with labels, local artwork and optional swatch or layout properties to `Dialog.select(useDetails=True)`. The XML preview only appears for a marked row in the native details list. Kodi controls scrolling, selected indices, directional navigation and Back. The art control preserves the source aspect ratio. The canvas previews use the existing 4×4 state and draw lightweight cells without producing screenshots or image files. [Omega Dialog implementation](https://github.com/xbmc/xbmc/blob/21.3-Omega/xbmc/interfaces/legacy/Dialog.cpp) · [Omega selection window](https://github.com/xbmc/xbmc/blob/21.3-Omega/xbmc/dialogs/GUIDialogSelect.cpp)

Pack browsing uses the bounded installed and enabled VFS inventory. Library lists use the existing bounded source queries. Images are requested by Kodi's native controls for visible rows and the focused preview. The chooser adds no polling loop or external metadata dependency.

The repository's selector gallery contains 1280 × 720 captures of Tessera on native Kodi 21.3 Omega. The 0.8.5 captures show the position picker and the staged canvas with a tinted foreground image. The 0.8.3 captures show a composed preset and the canvas with two independent local images. The fixtures are original Tessera demo artwork. The captures follow the same attribution and CC BY-SA 4.0 terms as the other gallery images. [Gallery attribution](brand/GALLERY.md)
