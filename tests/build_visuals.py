"""Build the shipped fallback XML and original PNGs. Development only: Python 3.9+, Pillow.

From the repository root: python3 tests/build_visuals.py
"""

from pathlib import Path
from math import hypot, sin
import sys
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw

RES = Path(__file__).resolve().parents[1] / "script.tessera.layout" / "resources"
sys.path.insert(0, str(RES.parent))
from resources.lib.renderer import (CANVAS_MENU, EDIT, FACE, FIRST, FRONT, H, KEYS, PROXY,
                                    REDUCE, RESIZE, SLOTS, TILE_MENU, UNDO, W, X, Y, child_ids)
from resources.lib.styles import ACCENTS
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
    s = 4
    for i, key in enumerate(KEYS):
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
        elif key == 'live-tv':
            box(3, 12, 45, 39); line(14, 3, 24, 12, 34, 3)
            d.polygon(pts((20, 18, 20, 32, 31, 25)), fill=ink)
        elif key == 'recordings':
            box(3, 8, 45, 40); circle(15, 15, 33, 33, fill=True)
        elif key == 'recently-added':
            box(4, 13, 38, 41); line(10, 7, 44, 7, 44, 33)
            line(21, 19, 21, 35); line(13, 27, 29, 27)
        elif key == 'continue-watching':
            circle(4, 4, 44, 44); d.polygon(pts((19, 14, 19, 34, 34, 24)), fill=ink)
        elif key == 'playlists':
            for y in (11, 23, 35):
                circle(4, y-2, 8, y+2, fill=True); line(14, y, 43, y)
        else:
            raise ValueError('Missing glyph for ' + key)
        im.resize((64, 64), Image.Resampling.LANCZOS).save(MEDIA / ("tessera-" + key + ".png"))


def artwork():
    MEDIA.mkdir(parents=True, exist_ok=True)
    back = Image.new("RGB", (240, 135))
    for y in range(back.height):
        for x in range(back.width):
            t = max(0, 1 - ((x/230)**2 + (y/148)**2)**0.5)
            back.putpixel((x, y), (int(15+13*t), int(23+23*t), int(34+21*t)))
    back.save(MEDIA / "tessera-back.png")
    Image.new("RGBA", (2, 2), "#485964").save(MEDIA / "tessera-rule.png")
    rounded("tessera-card.png", "#22313e", "#42525f", 2)
    for theme, rgb in [('plum', (88, 51, 83)), ('teal', (29, 80, 78)),
                       ('amber', (92, 65, 37)), ('slate', (62, 69, 83))]:
        rounded('tessera-card-'+theme+'.png', rgb, tuple(c+32 for c in rgb), 2)
        gradient = Image.new('RGB', back.size)
        for y in range(back.height):
            for x in range(back.width):
                t = max(0, 1-((x/230)**2+(y/148)**2)**0.5)
                gradient.putpixel((x, y), tuple(round(c*(0.38+0.42*t)) for c in rgb))
        gradient.save(MEDIA / ('tessera-back-'+theme+'.png'))
    rounded('tessera-outline.png', None, '#9decd9', 5)
    Image.new('RGBA', (2, 2), (10, 17, 26, 166)).save(MEDIA / 'tessera-shade.png')
    rounded("tessera-focus.png", "#334e56", "#9decd9", 5)
    rounded("tessera-carry.png", None, "#ffc486", 7)
    logo = Image.new("RGBA", (108, 108))
    mark(logo, 0, 0, 108)
    logo.save(MEDIA / "tessera-mark.png")
    icon = Image.new("RGB", (512, 512), "#17232e")
    mark(icon, 98, 98, 315)
    icon_path = RES / 'icon.png'
    if icon_path.is_file():
        with Image.open(icon_path) as existing:
            icon_changed = existing.mode != icon.mode or existing.size != icon.size or existing.tobytes() != icon.tobytes()
    else:
        icon_changed = True
    if icon_changed:
        icon.save(icon_path)
    icons()


def style_artwork():
    """A low-frequency motif, mostly on the right, behind large TV typography."""
    for scene, rgb in [('cinema', (106, 65, 35)), ('minimalist', (60, 69, 78)),
                       ('music', (99, 49, 88)), ('science-fiction', (31, 91, 100))]:
        back = Image.new('RGB', (480, 270))
        pixels = back.load()
        for y in range(back.height):
            for x in range(back.width):
                u, v = x/480, y/270
                radius = hypot((u-0.91)*1.78, v-0.26)
                glow = max(0, 1-radius/1.75)
                if scene == 'cinema':  # broad diagonal bands of projection light
                    detail = max(0, 1-abs(u + v*0.35 - 1)*5)**2
                elif scene == 'music':  # record grooves
                    detail = (0.5 + 0.5*sin(radius*68))**3 * glow
                elif scene == 'science-fiction':  # orbital arcs
                    detail = max(0, 1-min(abs(radius-r) for r in (0.33, 0.62, 0.83))*80)
                else:
                    detail = max(0, 1-abs(u-v*0.22-0.76)*14)
                pixels[x, y] = tuple(round(8+c*(0.16 + 0.50*glow + 0.15*detail)) for c in rgb)
        back.save(MEDIA / ('tessera-scene-'+scene+'.png'))
    for name, ink in ACCENTS.items():
        Image.new('RGB', (2, 2), ink).save(MEDIA / ('tessera-ink-'+name+'.png'))
        if name != 'mint':
            rounded('tessera-outline-'+name+'.png', None, ink, 5)
    Image.new('RGBA', (2, 2), (10, 17, 26, 100)).save(MEDIA / 'tessera-shade-soft.png')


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
    return node


def image(parent, x, y, w, h, source, border=None, id_=None, aspect='stretch'):
    node = control(parent, "image", x, y, w, h, id_)
    tag(node, "texture", source, **({"border": border} if border else {}))
    tag(node, "aspectratio", aspect)
    return node


def button(parent, id_, x, y, w, h, title, font, hit_only=False):
    node = control(parent, "button", x, y, w, h, id_)
    texture_attrs = {"colordiffuse": "00FFFFFF"} if hit_only else {"border": "22"}
    color = "00FFFFFF" if hit_only else PALE
    tag(node, "texturefocus", "tessera-focus.png", **texture_attrs)
    tag(node, "texturenofocus", "tessera-card.png", **texture_attrs)
    for name, val in [("label", title), ("font", font), ("textcolor", color),
                      ("focusedcolor", color), ("shadowcolor", "00000000"), ("pulseonselect", "false")]:
        tag(node, name, val)
    return node


def info(name):
    return "$INFO[Window.Property(Tessera.{})]".format(name)


def face(controls, group_id, x, y, index=None):
    # Transform the whole face with one setter. Offset child IDs are reserved
    # for resizing the background, heading, icon, title and rim independently.
    front = index is None
    group = control(controls, "group", x, y, W, H, group_id)
    prop = "Front." if front else "Face{}.".format(index)
    condition = ("!String.IsEmpty(Window.Property(Tessera.Front))" if front else
                 "!String.IsEmpty(Window.Property(Tessera.Face{0}.Present)) + !String.IsEqual(Window.Property(Tessera.Front),{0})".format(index))
    tag(group, "visible", condition)
    base, extra = child_ids(group_id)
    image(group, 0, 0, W, H, info(prop+'Base'), '22', base)
    # Supply a texture to only one of each fit/crop pair. All are passive;
    # changing a preset never changes the native hit controls or focus order.
    image(group, 0, 0, W, H, info(prop+'Photo'), id_=base+6, aspect='scale')
    image(group, 0, 0, W, H, info(prop+'FitPhoto'), id_=extra+1, aspect='keep')
    image(group, 0, 0, W, H, info(prop+'Shade'), id_=base+7)
    image(group, W-75, 17, 48, 48, info(prop+'Icon'), id_=base+2, aspect='keep')
    cropped = image(group, W-75, 17, 48, 48, info(prop+'CropIcon'), id_=extra, aspect='scale')
    cropped.find('aspectratio').set('aligny', 'top')
    image(group, 14, 18, 5, 22, info(prop+'Ink'), id_=extra+2)
    label(group, 28, 12, W-125, 32, info(prop + "Section"), "font20_title", MUTED, base+1)
    label(group, 28, H-78, W-56, 52, info(prop + "Title"), "font36_title", PALE, base+3)
    label(group, 28, H-55, W-56, 40, info(prop + "Preview"), "font12", MUTED, base+5)
    track = image(group, 28, H-20, W-56, 6, 'tessera-rule.png', id_=extra+3)
    tag(track, 'visible', f'!String.IsEmpty(Window.Property(Tessera.{prop}Track))')
    image(group, 28, H-20, 1, 6, info(prop+'Meter'), id_=extra+4)
    if front:
        image(group, 0, 0, W, H, info(prop+'Rim'), '22', base+8)
        rim = image(group, 0, 0, W, H, "tessera-carry.png", "22", base+4)
        tag(rim, "visible", "!String.IsEmpty(Window.Property(Tessera.Pending))")


def window_tree():
    window = ET.Element("window")
    window.append(ET.Comment(" Generated by tests/build_visuals.py; coordinates are 1920 x 1080. "))
    tag(window, "defaultcontrol", EDIT, always="true")  # available even before grid initialisation
    controls = ET.SubElement(window, "controls")
    image(controls, 0, 0, 1920, 1080, info('Background'))
    image(controls, 0, 0, 1920, 1080, info('Backdrop'), aspect='scale')
    photo = image(controls, 0, 0, 1920, 1080, info('FocusArt'), aspect='scale')
    photo.find('texture').set('background', 'true')
    tag(photo, 'fadetime', 150)
    still = image(controls, 0, 0, 1920, 1080, info('FocusStill'), aspect='scale')
    still.find('texture').set('background', 'true')
    tag(still, 'fadetime', 0)
    shade = image(controls, 0, 0, 1920, 1080, info('BackdropShade'))
    tag(shade, 'visible', ' | '.join(f'!String.IsEmpty(Window.Property(Tessera.{key}))'
                                     for key in ('Backdrop', 'FocusArt', 'FocusStill')))
    brand = image(controls, 96, 51, 40, 40, "tessera-mark.png")
    wordmark = label(controls, 153, 44, 190, 54, "TESSERA", "font25_title", MINT)
    for element in (brand, wordmark):
        tag(element, 'visible', 'String.IsEmpty(Window.Property(Tessera.HideBrand))')
    label(controls, 350, 17, 815, 100, info('PageName'), 'font60', PALE)
    label(controls, 1180, 32, 240, 70, info('PageNumber'), 'font25_title', MINT)
    proxy = button(controls, PROXY, 1440, 37, 384, 62, 'Page navigation', 'font25_title')
    tag(proxy, 'visible', '!String.IsEmpty(Window.Property(Tessera.Proxy))')
    tag(proxy, 'align', 'center')
    x = X
    for id_, text, width in [(EDIT, info('EditLabel'), 242), (RESIZE, 'Resize', 210),
                             (TILE_MENU, 'Tile…', 240), (CANVAS_MENU, 'Canvas…', 256),
                             (UNDO, 'Undo', 188), (REDUCE, info('MotionLabel'), 420)]:
        tool = button(controls, id_, x, 129, width, 67, text, 'font25_title')
        tag(tool, 'align', 'center')
        tag(tool, 'aligny', 'center')
        if id_ not in (EDIT, REDUCE):
            tag(tool, 'visible', '!String.IsEmpty(Window.Property(Tessera.Editing))')
        x += width + 14

    for i in range(SLOTS):
        face(controls, FACE + i, X, Y, i)
    face(controls, FRONT, X, Y)
    for i in range(SLOTS):
        prop = f'Face{i}.'
        card = button(controls, FIRST+i, X, Y, W, H, info(prop+'Title'), 'font36_title', hit_only=True)
        tag(card, 'visible', f'!String.IsEmpty(Window.Property(Tessera.{prop}Present))')
    # Kodi handles the native action first. Park its focus so the rectangle
    # engine alone resolves an arrow, including illegal one-cell moves.
    for node in controls.findall("control[@type='button']"):
        for direction in ('left', 'right', 'up', 'down'):
            tag(node, 'on'+direction, node.get('id'))

    image(controls, 96, 934, 1728, 2, "tessera-rule.png")
    label(controls, 96, 951, 370, 70, info("Mode"), "font20_title", MINT)
    label(controls, 478, 951, 1346, 70, info("Hint"), "font12", PALE)
    splash = image(controls, 0, 0, 1920, 1080, info('StartupOverlay'), aspect='keep')
    splash.find('texture').set('background', 'true')
    tag(splash, 'visible', '!String.IsEmpty(Window.Property(Tessera.StartupOverlay)) + !Player.HasMedia')
    # Render-side backstop if initial launcher work stalls the script pump.
    tag(splash, 'animation', 'WindowOpen', effect='fade', start='100', end='0', delay='1200', time='1')
    return ET.ElementTree(window)


def window_xml():
    xml = SKIN / "1080i" / "TesseraHome.xml"
    xml.parent.mkdir(parents=True, exist_ok=True)
    window = window_tree()
    ET.indent(window, "    ")
    xml.write_bytes(ET.tostring(window.getroot(), encoding="utf-8", xml_declaration=True) + b"\n")


if __name__ == "__main__":
    artwork()
    style_artwork()
    window_xml()
