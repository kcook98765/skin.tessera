# Tessera skin development

This checkout is the Kodi add-on `skin.tessera`; its `addon.xml` lives at the repository root. Keep Home, settings and library windows compatible with local Kodi profiles and use ordinary Kodi APIs. The layout companion is maintained in its own repository.

Run `python -B tools/check_skin.py` before handing off a change. Use `--source-archive HEAD` to check the export rules of a committed revision. See [development and packaging](docs/DEVELOPMENT.md). For behavior or visual changes, verify the result in an isolated Kodi profile.
