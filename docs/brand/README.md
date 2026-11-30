# Tessera brand source

The mark is a mosaic of six unequal rounded tiles in dark blue, mint, brass and a light neutral. The layout companion uses four resize handles on the lower-left tile. [tessera.svg](tessera.svg) is the editable master for both variants and the source of the shared tile geometry and exact tagline. Its text stays editable; install the bundled Noto Sans font locally if your SVG editor substitutes another font.

The 512 px icons use a large mark and a single high-contrast tagline for 128 px display. The 16:9 fanarts keep the type and mark away from the TV edges; the startup image uses a centered layout. The repository README reuses the skin fanart.

## Regenerate

From the repository root with Python 3 and Pillow installed:

```sh
python3 -B tools/render_brand.py
python3 -B -m unittest tests.test_brand
```

The renderer uses only the checked-in SVG and font. Edit the `mosaic`, `skin-tile` or `layout-tile` rectangle groups in the SVG to change the mark. The SVG specimen and the Pillow outputs share those groups; edit image placement and framing in [render_brand.py](../../tools/render_brand.py). Use `--output-root /path/to/review` to render without overwriting the shipped files. The checked-in render was made with Python 3.12.3, Pillow 10.2.0, FreeType 2.13.2 and Pillow's JPEG API version 8.0; rasterization and compression can vary with the underlying libraries.

| Output | Size | Format |
| --- | --- | --- |
| `skin.tessera/resources/branding/icon.png` | 512 × 512 | Opaque RGB PNG |
| `script.tessera.layout/resources/branding/icon.png` | 512 × 512 | Opaque RGB PNG |
| `skin.tessera/resources/fanart.jpg` | 1920 × 1080 | JPEG; also the README header |
| `script.tessera.layout/resources/fanart.jpg` | 1920 × 1080 | JPEG |
| `skin.tessera/resources/splash.png` | 1920 × 1080 | RGB PNG |

Both add-ons use `resources/branding/icon.png` so Kodi has a new VFS path for each icon instead of reusing the cached texture from `resources/icon.png` after an upgrade. The `icon.png` basename stays the same.

## Attribution

Original brand artwork and rendered images © Tessera contributors, licensed [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). No external imagery is used. The [Pillow renderer](../../tools/render_brand.py) is GPL-2.0-only, like the project code.

Typography: the existing [Noto Sans Regular](../../skin.tessera/fonts/NotoSans-Regular.ttf), copyright 2015 Google Inc., licensed under the [SIL Open Font License 1.1](https://openfontlicense.org/open-font-license-official-text/) as declared in the font. The companion images contain rasterized text and do not ship the font file.
