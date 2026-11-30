"""Build the shipped fallback XML and original PNGs. Development only: Python 3.9+, Pillow.

From the repository root: python3 tests/build_visuals.py
"""

from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw

RES = Path(__file__).resolve().parents[1] / "script.mosaic.layout" / "resources"
SKIN = RES / "skins" / "Default"
MEDIA = SKIN / "media"
PALE = "FFF3F5F2"
MUTED = "FFBDCFD5"
MINT = "FF9DECD9"


def rounded(filename, fill, outline, line):
    s = 4
    im = Image.new("RGBA", (72 * s, 72 * s))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, im.width-1, im.height-1), radius=20*s,
                                         fill=fill, outline=outline, width=line*s)
    im.resize((72, 72), Image.Resampling.LANCZOS).save(MEDIA / filename)


def mark(im, left, top, size):
    draw = ImageDraw.Draw(im)
    unit = size // 9
    for x, y, w, h, color in [(0, 0, 4, 4, "#9decd9"), (5, 0, 4, 4, "#f3bf86"),
                              (0, 5, 4, 4, "#80bad0"), (5, 5, 4, 4, "#9decd9")]:
        draw.rounded_rectangle((left+x*unit, top+y*unit, left+(x+w)*unit-1, top+(y+h)*unit-1),
                               radius=max(2, unit), fill=color)


def icons():
    # Glyphs on a 48-unit canvas, supersampled to preserve the corners at TV scale.
    colors = ["#9decd9", "#a5c9ff", "#e7b3e2", "#f4c089"]
    keys = ("movies", "tvshows", "music", "favourites", "videos", "pictures",
            "musicvideos", "games", "addons", "weather", "files", "settings")
    s = 4
    for i, key in enumerate(keys):
        im = Image.new("RGBA", (48*s, 48*s))
        d = ImageDraw.Draw(im)
        ink = colors[i % 4]

        def pts(coords):
            return tuple(v*s for v in coords)

        def line(*coords):
            d.line(pts(coords), fill=ink, width=3*s, joint="curve")

        def box(*coords, radius=3):
            d.rounded_rectangle(pts(coords), radius=radius*s, outline=ink, width=3*s)

        def circle(*coords, fill=False):
            d.ellipse(pts(coords), outline=ink, fill=ink if fill else None, width=3*s)

        if key == "movies":
            box(4, 9, 44, 39); line(5, 20, 43, 20)
            for x in (10, 20, 30):
                line(x, 19, x+6, 10)
        elif key == "tvshows":
            box(3, 7, 45, 34); line(24, 34, 24, 40); line(14, 41, 34, 41)
        elif key == "music":
            line(15, 35, 15, 13, 37, 8, 37, 31); line(15, 20, 37, 15)
            circle(5, 31, 16, 40, fill=True); circle(27, 27, 38, 36, fill=True)
        elif key == "favourites":
            line(24, 5, 30, 17, 44, 19, 34, 29, 36, 43, 24, 36, 12, 43, 14, 29, 4, 19, 18, 17, 24, 5)
        elif key == "videos":
            box(4, 7, 44, 41); d.polygon(pts((19, 15, 19, 33, 34, 24)), fill=ink)
        elif key == "pictures":
            box(4, 7, 44, 41); line(5, 35, 17, 23, 25, 31, 31, 25, 43, 36)
            circle(29, 13, 35, 19, fill=True)
        elif key == "musicvideos":
            for x, half in [(6, 6), (15, 12), (24, 19), (33, 10), (42, 5)]:
                line(x, 24-half, x, 24+half)
        elif key == "games":
            box(3, 11, 45, 37, radius=10); line(9, 24, 21, 24); line(15, 18, 15, 30)
            circle(28, 24, 32, 28, fill=True); circle(35, 18, 39, 22, fill=True)
        elif key == "addons":
            for x, y in [(5, 6), (27, 6), (5, 28), (27, 28)]:
                box(x, y, x+15, y+15)
        elif key == "weather":
            circle(14, 14, 34, 34)
            for coords in [(24, 2, 24, 9), (24, 39, 24, 46), (2, 24, 9, 24), (39, 24, 46, 24),
                           (8, 8, 13, 13), (35, 35, 40, 40), (8, 40, 13, 35), (35, 13, 40, 8)]:
                line(*coords)
        elif key == "files":
            line(4, 39, 4, 10, 20, 10, 25, 16, 43, 16, 43, 39, 4, 39)
            line(5, 22, 43, 22)
        elif key == "settings":
            for y, x in [(10, 16), (24, 32), (38, 21)]:
                line(4, y, x-5, y); line(x+5, y, 44, y); circle(x-5, y-5, x+5, y+5)
        im.resize((64, 64), Image.Resampling.LANCZOS).save(MEDIA / ("mosaic-" + key + ".png"))


def artwork():
    MEDIA.mkdir(parents=True, exist_ok=True)
    back = Image.new("RGB", (240, 135))
    for y in range(back.height):
        for x in range(back.width):
            t = max(0, 1 - ((x/230)**2 + (y/148)**2)**0.5)
            back.putpixel((x, y), (int(15+13*t), int(23+23*t), int(34+21*t)))
    back.save(MEDIA / "mosaic-back.png")
    Image.new("RGBA", (2, 2), "#485964").save(MEDIA / "mosaic-rule.png")
    rounded("mosaic-card.png", "#22313e", "#42525f", 2)
    rounded("mosaic-focus.png", "#334e56", "#9decd9", 5)
    rounded("mosaic-carry.png", None, "#ffc486", 7)
    logo = Image.new("RGBA", (108, 108))
    mark(logo, 0, 0, 108)
    logo.save(MEDIA / "mosaic-mark.png")
    icon = Image.new("RGB", (512, 512), "#17232e")
    mark(icon, 98, 98, 315)
    icon.save(RES / "icon.png")
    icons()


def tag(parent, name, value, **attrs):
    ET.SubElement(parent, name, attrs).text = str(value)


def control(parent, kind, x, y, w=None, h=None, id_=None):
    attrs = {"type": kind}
    if id_ is not None:
        attrs["id"] = str(id_)
    node = ET.SubElement(parent, "control", attrs)
    for name, val in [("left", x), ("top", y), ("width", w), ("height", h)]:
        if val is not None:
            tag(node, name, val)
    return node


def label(parent, x, y, w, h, text, font, color, id_=None):
    node = control(parent, "label", x, y, w, h, id_)
    for name, val in [("font", font), ("label", text), ("textcolor", color), ("aligny", "center")]:
        tag(node, name, val)


def image(parent, x, y, w, h, source, border=None, id_=None):
    node = control(parent, "image", x, y, w, h, id_)
    tag(node, "texture", source, **({"border": border} if border else {}))
    tag(node, "aspectratio", "stretch")
    return node


def button(parent, id_, x, y, w, h, title, font, hit_only=False):
    node = control(parent, "button", x, y, w, h, id_)
    texture_attrs = {"colordiffuse": "00FFFFFF"} if hit_only else {"border": "22"}
    color = "00FFFFFF" if hit_only else PALE
    tag(node, "texturefocus", "mosaic-focus.png", **texture_attrs)
    tag(node, "texturenofocus", "mosaic-card.png", **texture_attrs)
    for name, val in [("label", title), ("font", font), ("textcolor", color),
                      ("focusedcolor", color), ("shadowcolor", "00000000"), ("pulseonselect", "false")]:
        tag(node, name, val)
    return node


def info(name):
    return "$INFO[Window.Property(Mosaic.{})]".format(name)


def face(controls, group_id, x, y, index=None):
    # Transform the whole face with one setter. Offset child IDs are reserved
    # for resizing the background, heading, icon, title and rim independently.
    front = index is None
    group = control(controls, "group", x, y, 417, 204, group_id)
    prop = "Front." if front else "Face{}.".format(index)
    condition = ("!String.IsEmpty(Window.Property(Mosaic.Front))" if front else
                 "!String.IsEqual(Window.Property(Mosaic.Front),{})".format(index))
    tag(group, "visible", condition)
    base = 1000 + (group_id - 500) * 10
    image(group, 0, 0, 417, 204, "mosaic-focus.png" if front else "mosaic-card.png", "22", base)
    label(group, 30, 28, 265, 48, info(prop + "Section"), "font20_title", MUTED, base+1)
    image(group, 328, 27, 56, 56, info(prop + "Icon"), id_=base+2)
    label(group, 29, 116, 359, 66, info(prop + "Title"), "font36_title", PALE, base+3)
    if front:
        rim = image(group, 0, 0, 417, 204, "mosaic-carry.png", "22", base+4)
        tag(rim, "visible", "!String.IsEmpty(Window.Property(Mosaic.PickedSlot))")


def window_tree():
    window = ET.Element("window")
    window.append(ET.Comment(" Generated by tests/build_visuals.py; coordinates are 1920 x 1080. "))
    tag(window, "defaultcontrol", 300, always="true")
    controls = ET.SubElement(window, "controls")
    image(controls, 0, 0, 1920, 1080, "mosaic-back.png")
    image(controls, 96, 64, 36, 36, "mosaic-mark.png")
    label(controls, 152, 62, 400, 42, "MOSAIC", "font20_title", MINT)
    label(controls, 94, 107, 750, 100, "Home", "font60", PALE)
    edit = button(controls, 210, 1538, 102, 286, 82, info("EditLabel"), "font30_title")
    tag(edit, "align", "center")
    tag(edit, "aligny", "center")
    for direction, dest in [("left", 211), ("right", 210), ("up", 210), ("down", 303)]:
        tag(edit, "on" + direction, dest)

    reduce = button(controls, 211, 1134, 102, 384, 82, info("MotionLabel"), "font30_title")
    tag(reduce, "align", "center")
    tag(reduce, "aligny", "center")
    for direction, dest in [("left", 211), ("right", 210), ("up", 211), ("down", 302)]:
        tag(reduce, "on" + direction, dest)

    for slot in range(12):
        row, col = divmod(slot, 4)
        face(controls, 500 + slot, 96 + 437*col, 228 + 224*row, slot)
    face(controls, 520, 96, 228)  # always painted above both sides of a swap

    for slot in range(12):
        row, col = divmod(slot, 4)
        id_ = 300 + slot
        prop = "Slot{}.".format(slot)
        card = button(controls, id_, 96 + 437*col, 228 + 224*row, 417, 204,
                      info(prop + "Title"), "font36_title", hit_only=True)
        tag(card, "onleft", id_ - int(col > 0))
        tag(card, "onright", id_ + int(col < 3))
        tag(card, "ondown", id_ + (4 if row < 2 else 0))
        if row:
            tag(card, "onup", id_-4)
        else:
            empty = "String.IsEmpty(Window.Property(Mosaic.PickedSlot))"
            tag(card, "onup", 210, condition=empty)
            tag(card, "onup", id_, condition="!" + empty)

    image(controls, 96, 934, 1728, 2, "mosaic-rule.png")
    label(controls, 96, 951, 370, 70, info("Mode"), "font20_title", MINT)
    label(controls, 478, 951, 1346, 70, info("Hint"), "font12", PALE)
    return ET.ElementTree(window)


def window_xml():
    xml = SKIN / "1080i" / "MosaicHome.xml"
    xml.parent.mkdir(parents=True, exist_ok=True)
    window = window_tree()
    ET.indent(window, "    ")
    window.write(xml, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    artwork()
    window_xml()
