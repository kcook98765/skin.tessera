# Tessera skin structure

The root `addon.xml` identifies `skin.tessera`. The skin supplies Kodi's startup and fallback Home windows, inherited Estuary library windows and dialogs, colors, fonts and textures. The required Tessera Skin Companion (`script.tessera.layout`) owns the editable tile canvas, content selection and layout storage.

| Path | Role |
| --- | --- |
| `xml/` | 1080p Kodi windows, dialogs, shared includes and font definitions. `Startup.xml` and `Home.xml` handle native startup and the transition to the skin’s companion canvas. |
| `media/`, `themes/`, `extras/` | Skin textures, theme overrides and additional images. |
| `fonts/`, `colors/`, `language/`, `playlists/` | Bundled fonts and notices, color schemes, localizations and Kodi smart playlists. |
| `resources/` | Add-on icon, fanart, screenshots and startup image. |

Keep runtime paths relative to the add-on directory. See [development and packaging](DEVELOPMENT.md) for the two ZIP layouts and [NOTICE](../NOTICE.md) for the Estuary baseline and licenses.
