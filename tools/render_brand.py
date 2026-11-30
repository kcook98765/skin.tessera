#!/usr/bin/env python3
"""Render Tessera's metadata and startup art from local source using Pillow."""

import argparse
from pathlib import Path
from xml.etree.ElementTree import parse

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/brand/tessera.svg"
FONT = ROOT / "skin.tessera/fonts/NotoSans-Regular.ttf"
SVG = "{http://www.w3.org/2000/svg}"
ART = {node.attrib["id"]: node for node in parse(SOURCE).iter() if "id" in node.attrib}
TAGLINE = ART["tagline"].text
NAVY = ART["navy"].attrib["fill"]
PEARL = "#ece8df"
MINT = "#8fd9bf"
BRASS = "#cba36d"
MIST = "#b4c8cc"
SCALE = 2
# The inherited font's hinting distorts some glyphs at small ppem sizes.
TYPE_SIZE = 384


class Artwork:
    def __init__(self, size, background=NAVY):
        self.size = size
        self.image = Image.new("RGB", self.px(*size), background)
        self.draw = ImageDraw.Draw(self.image)

    @staticmethod
    def px(*values):
        return tuple(round(value * SCALE) for value in values)

    def rect(self, x, y, w, h, radius, fill, outline=None, stroke=1):
        self.draw.rounded_rectangle(self.px(x, y, x + w, y + h), round(radius * SCALE),
                                    fill=fill, outline=outline, width=round(stroke * SCALE))

    def text(self, x, y, text, size, color, *, center=False, weight=0):
        font = ImageFont.truetype(FONT, TYPE_SIZE, layout_engine=ImageFont.Layout.BASIC)
        stroke = round(weight * TYPE_SIZE / size)
        left, top, right, bottom = font.getbbox(text, anchor="ls", stroke_width=stroke)
        mask = Image.new("L", (right - left, bottom - top))
        ImageDraw.Draw(mask).text((-left, -top), text, font=font, fill=255,
                                  anchor="ls", stroke_width=stroke)
        mask = mask.resize(tuple(max(1, round(n * size * SCALE / TYPE_SIZE)) for n in mask.size),
                           Image.Resampling.LANCZOS)
        px, py = self.px(x, y)
        self.image.paste(color, (px - mask.width // 2 if center else px, py), mask)

    def mark(self, x, y, scale, layout=False):
        for layer in ("mosaic", "layout-tile" if layout else "skin-tile"):
            for tile in ART[layer]:
                if tile.tag != SVG + "rect":
                    raise ValueError(f"Unsupported mosaic element: {tile.tag}")
                a = tile.attrib
                tx, ty, w, h, r = (float(a[key]) * scale for key in ("x", "y", "width", "height", "rx"))
                self.rect(x + tx, y + ty, w, h, r, a["fill"], a.get("stroke"),
                          float(a.get("stroke-width", 1)) * scale)

    def save(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        image = self.image.resize(self.size, Image.Resampling.LANCZOS)
        if path.suffix == ".jpg":
            image.save(path, quality=90, subsampling=0, optimize=True)
        else:
            image.save(path, optimize=True)


def icon(layout):
    art = Artwork((512, 512), "#132638" if layout else NAVY)
    art.rect(18, 18, 476, 476, 52, None, "#42596b" if layout else "#2c4154", 2)
    art.mark(139, 60, 1, layout)
    art.text(256, 322, "Tessera", 77, PEARL, center=True, weight=1)
    art.text(256, 410, TAGLINE, 36, PEARL, center=True, weight=0.4)
    return art


def fanart(layout):
    art = Artwork((1920, 1080), "#132638" if layout else NAVY)
    # Muted framing tiles leave the left half quiet for the type lockup.
    art.rect(1032, 92, 780, 896, 68, "#172b3d", "#2d485a", 2)
    art.rect(1072, 133, 700, 814, 49, None, "#284456", 2)
    art.rect(1105, 170, 634, 739, 38, "#192f41")
    art.rect(1127, 201, 590, 677, 33, "#1b3245", "#233e50", 2)
    art.mark(1166, 290, 2.17, layout)

    accent = BRASS if layout else MINT
    art.rect(126, 364, 42, 4, 2, accent)
    art.text(187, 354, "LAYOUT COMPANION" if layout else "KODI SKIN", 28, accent)
    art.text(118, 425, "Tessera", 162, PEARL, weight=1.5)
    art.text(129, 622, TAGLINE, 52, MIST)
    return art


def splash():
    art = Artwork((1920, 1080))
    art.rect(419, 109, 1082, 862, 72, None, "#213649", 2)
    art.rect(448, 138, 1024, 804, 53, "#132437")
    art.mark(772, 235, 1.60)
    art.text(960, 650, "Tessera", 137, PEARL, center=True, weight=1.5)
    art.text(960, 810, TAGLINE, 53, MIST, center=True)
    return art


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, default=ROOT,
                        help="write the add-on trees here (default: repository root)")
    dest = parser.parse_args().output_root
    for addon, layout in (("skin.tessera", False), ("script.tessera.layout", True)):
        assets = dest / addon / "resources"
        icon(layout).save(assets / "branding" / "icon.png")
        fanart(layout).save(assets / "fanart.jpg")
    splash().save(dest / "skin.tessera/resources/splash.png")


if __name__ == "__main__":
    main()
