# Tessera brand source

The mark is a mosaic of six unequal rounded tiles in dark blue, mint, brass and a light neutral. [tessera.svg](tessera.svg) is the editable master and the source of the tile geometry and tagline. Its text stays editable; install the bundled Noto Sans font locally if your SVG editor substitutes another font. The SVG also includes the companion variant, with four resize handles on the lower-left tile.

The 512 px icon uses a large mark and a single high-contrast tagline for 128 px display. The 16:9 fanart keeps the type and mark away from the TV edges; the startup image uses a centered layout. The repository README reuses the skin fanart.

## Regenerate

From the repository root with Python 3.12:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -B tools/render_brand.py --output-root dist/brand-preview
```

The renderer uses only the checked-in SVG and font. Edit the `mosaic` and `skin-tile` rectangle groups in the SVG to change the skin mark. Edit image placement and framing in [render_brand.py](../../tools/render_brand.py). The command above writes previews under `dist/brand-preview`; omit `--output-root` to update the shipped files. The checked-in render was made with Python 3.12.3, Pillow 10.2.0, FreeType 2.13.2 and Pillow's JPEG API version 8.0; rasterization and compression can vary with the underlying libraries.

| Output | Size | Format |
| --- | --- | --- |
| `resources/branding/icon.png` | 512 × 512 | Opaque RGB PNG |
| `resources/fanart.jpg` | 1920 × 1080 | JPEG; also the README header |
| `resources/splash.png` | 1920 × 1080 | RGB PNG |

The skin uses `resources/branding/icon.png` so Kodi does not reuse the cached texture from the old `resources/icon.png` after an upgrade.

## Attribution

Original brand artwork and rendered images © Tessera contributors, licensed [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). No external imagery is used. The [Pillow renderer](../../tools/render_brand.py) is GPL-2.0-only, like the project code.

Typography: [Noto Sans Regular](../../fonts/NotoSans-Regular.ttf), copyright 2015 Google Inc., licensed under the [SIL Open Font License 1.1](https://openfontlicense.org/open-font-license-official-text/) as declared in the font.
