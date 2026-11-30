# Tessera local sources and page appearance

Tessera keeps its canvas per Kodi profile in `special://profile/addon_data/script.tessera.layout/canvas-v5.json`. A page has a stable identity, a logical 4 × 4 grid, remembered focus, a background and default appearance. Each tile stores its identity, rectangle, content, action and explicit appearance overrides. Source lookups use the current Kodi profile. The legacy `mosaic` media-provider key remains valid for existing identifiers.

| Source | Stored content and action |
| --- | --- |
| Kodi favourite | A display title and SHA-256 identity over Kodi's typed favourite entry. Select looks up that exact entry. Supported Kodi window destinations open by typed window and category. Supported regular media files open only after an explicit Select and a safe local path check. The raw favourite target stays in Kodi. |
| Favourites collection | A source kind. Select opens a current picker of supported favourites. **Add page → From Kodi favourites** previews up to six ordinary editable tiles. |
| Smart playlist | A relative filename inside the active Kodi profile's `playlists/video` directory. Select shows up to 24 current matching movies. Selecting a movie offers Play or Media details. The displayed count describes the bounded result. A generated page uses up to six independently verified local movie references. |
| Rotating smart playlist | The same playlist filename with a refresh interval. A tile keeps its current movie while focused or being edited. Select acts on the displayed movie after checking its current library identity. |
| Installed video add-on | Its installed Kodi ID, title and an optional validated category. Opening a folder rechecks the add-on and category. Kodi can start the plug-in while discovering folders during an explicit picker action or opening a folder. Home displays stored labels and bundled icons. |

Smart playlist discovery handles simple native movie-only `.xsp` files with up to eight exact year, genre or title rules and either all-rule or any-rule matching. Kodi applies the translated filter through its Video Library JSON-RPC API. Playlist chaining, sorting directives, network locations, ordinary M3U files and music playlists need separate adapters. Migration and local playlist file discovery require platform support for descriptor-relative, no-follow file reads. The media-favourite file check also requires POSIX support. Other Tessera features continue to use Kodi's normal APIs. [Kodi smart playlists](https://kodi.wiki/view/Smart_playlists), [Omega JSON-RPC schema](https://github.com/xbmc/xbmc/blob/21.3-Omega/xbmc/interfaces/json-rpc/schema/methods.json)

Add-on directories are an explicit source choice. URL parameters, nested and arbitrary provider routes, custom commands, network paths and credentials are outside the saved reference format. Generic provider previews would call Kodi's plug-in implementation even to enumerate a folder. Background previews need a separate provider opt-in and a reliable cost bound. [Kodi Omega directory implementation](https://github.com/xbmc/xbmc/blob/21.3-Omega/xbmc/filesystem/PluginDirectory.cpp)

## Appearance

The page background accepts optional `density` (`spacious`, `standard`, `compact`), `wordmark` (boolean), `mode` and `rotation` (30, 60 or 300 seconds). A missing density uses the exact earlier standard geometry. Only the rendered tile rectangles and their matching hit targets change. Grid occupancy, focus order and tile placements keep their existing meaning.

Tile appearance and page tile defaults share the same optional keys. Explicit tile values take precedence over page defaults. Omitting a value allows inheritance and preserves the preset's original behavior when neither level specifies a value. Content, activation and grid placement are stored separately from appearance.

| Optional values since 0.8.5 | Effect |
| --- | --- |
| `foreground_anchor`, `foreground_size` | Nine anchors or `preset`. Size accepts `preset` or 25, 50, 75 and 100 percent of the safe image size. The foreground keeps its aspect ratio. |
| `foreground_tint`, `foreground_opacity` | The original image colors or a palette tint, and opacity from 0 to 100 in steps of 25. Covers and collection strips retain their original treatment. |
| `background_opacity` | Opacity of the tile's background image from 0 to 100 in steps of 25. The tile base and page backdrop remain separate. |
| `show_title` | An explicit boolean that changes the painted title. The tile name, metadata and playback indicators retain their respective settings. |

Rotating mode uses a selected image's installed Kodi resource pack and advances through its list on the active page. Now-playing mode uses local artwork reported by Kodi player labels while Home is visible, with a five-second update interval. Both pause during editing, apart from the first draw of an explicit appearance preview. A removed pack or unavailable player artwork falls back to the configured page backdrop. The existing focused-fanart mode retains its focus debounce. The image layer uses Kodi's own fade when motion is enabled. [Kodi information labels](https://kodi.wiki/view/InfoLabels), [Kodi image resources](https://kodi.tv/addons/omega/category/image-collections/)

Backing up a layout before installing a previous Tessera version preserves the existing rollback path. The release reads older version 5 layouts and adds optional values and new source kinds. Older packages have their own retained, independently verified layout snapshots.
