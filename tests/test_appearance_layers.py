"""Layer adjustments through persisted masks and the real Tessera control pool."""

from itertools import product
import json
from types import SimpleNamespace
import unittest
from xml.etree import ElementTree as ET

from tests.test_motion import MEDIA, XML, Window
from resources.lib import appearance_layers as layers, renderer as r, styles
from resources.lib.canvas import Book, Page
from resources.lib.canvasstore import appearance, decode, encode
from resources.lib.grid import FOOTPRINTS, GridState, Tile


KEY = 'tile-' + '1' * 32
LOCAL = 'a' * 64 + '.png'
RESOURCE = 'resource://resource.images.skinicons.classicwhite/sample.png'
PACK = 'resource://resource.images.skinbackgrounds.titanium/sample.jpg'
REF = {'kind': 'movie', 'title': 'Meridian Observatory'}


def page(style=None, *, defaults=None, width=1, height=1):
    return Page('home', 'Home', GridState((Tile(KEY, 0, 0, width, height),)),
                specs={KEY: {'content': REF, 'action': 'info', 'appearance': style or {}}},
                defaults=defaults or {}, focus=KEY)


class LayerStorageTests(unittest.TestCase):
    def test_show_title_is_an_optional_tile_only_boolean(self):
        for value in (True, False):
            appearance({'show_title': value})
            with self.assertRaises(ValueError):
                appearance({'show_title': value}, background=True)
        for value in (0, 1, None, 'false'):
            with self.assertRaises(ValueError):
                appearance({'show_title': value})

    def test_legacy_absence_and_explicit_defaults_survive_serialization(self):
        default = page({'icon': LOCAL})
        prior = json.loads(encode(Book((default,), default.id)))
        prior['version'] = 4
        old = decode(json.dumps(prior).encode()).page
        self.assertEqual(old, default)
        self.assertFalse(layers.CHOICES.keys() & styles.resolve({}, old.defaults, old.specs[KEY]['appearance'], REF).keys())

        defaults = {'foreground_anchor': 'bottom-right', 'foreground_size': 25, 'foreground_tint': 'rose',
                    'foreground_opacity': 25, 'background_opacity': 0, 'icon': RESOURCE}
        explicit = {'foreground_anchor': 'preset', 'foreground_size': 100, 'foreground_tint': 'original',
                    'foreground_opacity': 100, 'background_opacity': 100, 'icon': 'auto'}
        sample = page(explicit, defaults=defaults)
        book = Book((sample,), sample.id)
        self.assertEqual(decode(encode(book)), book)
        for key, value in defaults.items():
            self.assertEqual(styles.resolve({}, defaults, {}, REF)[key], value)
            self.assertEqual(styles.resolve({}, defaults, explicit, REF)[key], explicit[key])

    def test_adjustments_require_canonical_types_and_are_tile_only(self):
        cases = {'foreground_size': (True, 50.0, 20, '50'), 'foreground_opacity': (False, 50.0, -1, 101),
                 'background_opacity': (False, 100.0, 200, '100'), 'foreground_anchor': ('left', '', {}),
                 'foreground_tint': ('#FFFFFF', 'Original', '/some/path.png')}
        for key, invalid in cases.items():
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    appearance({key: layers.CHOICES[key][0]}, background=True)
                for value in (*invalid, None):
                    with self.assertRaises(ValueError):
                        appearance({key: value})


class LayerRenderTests(unittest.TestCase):
    def setUp(self):
        self.window = Window()
        self.scene = r.TileScene(self.window, MEDIA, {PACK, RESOURCE}.__contains__,
                                 lambda key: '/sample-local.png' if key == LOCAL else '')
        self.view = SimpleNamespace(title=REF['title'], section='MOVIE', detail='2024', art='/cover.jpg',
                                    fanart='/wide.jpg', clearlogo='/logo.png', progress=30)

    def draw(self, style=None, *, defaults=None, width=1, height=1, posters=(), view=None):
        current = page(style, defaults=defaults, width=width, height=height)
        self.scene.sync(current, KEY, {KEY: view or self.view}, {}, {}, 0, posters={KEY: posters})

    def values(self, prefix, *keys):
        return tuple(self.window.props[f'Tessera.{prefix}.{key}'] for key in keys)

    def assert_image_colors(self, face, icon, photo):
        base, extra = r.child_ids(face)
        self.assertEqual(tuple(self.window.getControl(id_).color_diffuse for id_ in (base+2, extra, base+6, extra+1)),
                         (icon, icon, photo, photo))

    def test_all_anchors_at_largest_size_are_distinct_and_keep_captions_clear(self):
        for (width, height), source in product(FOOTPRINTS, (LOCAL, RESOURCE)):
            coords = []
            for anchor in layers.ANCHORS:
                self.draw({'icon': source, 'foreground_anchor': anchor, 'foreground_size': 100, 'indicators': True},
                          width=width, height=height)
                for face in (r.FRONT, r.FACE):
                    base, extra = r.child_ids(face)
                    x, y, iw, ih = self.scene.geometry[base+2]
                    _, caption_y, _, sh = self.scene.geometry[base+1]
                    _, title_y, _, th = self.scene.geometry[base+3]
                    _, meter_y, _, mh = self.scene.geometry[extra+3]
                    left, top, w, h = r.rect(Tile(KEY, 0, 0, width, height))
                    self.assertTrue(0 < x < x+iw < w and 0 < y < y+ih < caption_y)
                    self.assertLessEqual(caption_y+sh, title_y)
                    self.assertLess(title_y+th, meter_y)
                    self.assertLess(meter_y+mh, h)
                    self.assertEqual(self.scene.geometry[r.FIRST], (left, top, w, h))
                coords.append((x, y))
            self.assertEqual([xy[0] for xy in coords], sorted(set(x for x, _ in coords)) * 3)
            self.assertEqual(len(set(coords)), 9)
            self.assertEqual(len({y for _, y in coords}), 3)
            self.assertEqual([y for _, y in coords], sorted(y for _, y in coords))

    def test_size_diffuse_and_background_opacity_use_independent_native_controls(self):
        style = {'art': 'none', 'pack': PACK, 'icon': LOCAL, 'foreground_anchor': 'center', 'foreground_size': 100}
        base, _ = r.child_ids(r.FRONT)
        self.draw(style)
        large = self.scene.geometry[base+2]
        self.draw({**style, 'foreground_size': 50})
        small = self.scene.geometry[base+2]
        self.assertEqual(small[2:], tuple(n // 2 for n in large[2:]))
        self.assertLessEqual(abs(2 * small[0] + small[2] - 2 * large[0] - large[2]), 1)
        self.assertLessEqual(abs(2 * small[1] + small[3] - 2 * large[1] - large[3]), 1)
        defaults = {'foreground_tint': 'gold', 'foreground_opacity': 50, 'background_opacity': 25}
        controls = [self.window.getControl(id_) for face in (r.FACE, r.FRONT)
                    for b, e in (r.child_ids(face),) for id_ in (b+2, e, b+6, e+1)]
        before = [c.color_writes for c in controls]
        for fit in ('fit', 'crop'):
            self.draw({**style, 'fit': fit}, defaults=defaults)
            self.assertEqual(self.scene.geometry[base+2], large)
            for face, prefix in ((r.FACE, 'Face0'), (r.FRONT, 'Front')):
                self.assertEqual(self.values(prefix, 'Icon'), ('/sample-local.png',))
                self.assert_image_colors(face, '0x80FFD48E', '0x40FFFFFF')
                self.assertEqual(self.values(prefix, 'Photo', 'FitPhoto'), (PACK, '') if fit == 'crop' else ('', PACK))
            self.assertEqual([c.color_writes for c in controls], [n+1 for n in before])
        self.draw({**style, 'foreground_opacity': 0, 'background_opacity': 0})
        self.assert_image_colors(r.FRONT, '0x00FFFFFF', '0x00FFFFFF')
        self.assertEqual(self.values('Front', 'Shade'), ('',))
        self.assertEqual(self.scene.geometry[base+2], large)
        self.draw(style)
        self.assert_image_colors(r.FRONT, '0xFFFFFFFF', '0xFFFFFFFF')

        xml = ET.parse(XML)
        for face in (*range(r.FACE, r.FACE+r.SLOTS), r.FRONT):
            base, extra = r.child_ids(face)
            for control in (base+2, extra, base+6, extra+1):
                node = xml.find(f'.//control[@id="{control}"]')
                self.assertEqual(node.get('type'), 'image')
                self.assertEqual(node.findtext('colordiffuse'), 'FFFFFFFF')
            self.assertEqual(xml.findtext(f'.//control[@id="{base+2}"]/aspectratio'), 'keep')

    def test_logo_is_adjusted_but_cover_and_missing_assignment_restore_legacy(self):
        base, _ = r.child_ids(r.FRONT)
        style = {'preset': 'clearlogo', 'foreground_anchor': 'bottom-left', 'foreground_tint': 'mint'}
        self.draw({'preset': 'clearlogo'})
        legacy = self.scene.geometry[base+2]
        self.draw(style)
        self.assertEqual(self.values('Front', 'Icon'), ('/logo.png',))
        self.assert_image_colors(r.FRONT, '0xFF9DECD9', '0xFFFFFFFF')
        self.assertNotEqual(self.scene.geometry[base+2], legacy)
        self.draw({**style, 'icon': 'b'*64 + '.png'})
        self.assertEqual(self.values('Front', 'Icon'), ('/logo.png',))
        self.assert_image_colors(r.FRONT, '0xFFFFFFFF', '0xFFFFFFFF')
        self.assertEqual(self.scene.geometry[base+2], legacy)
        self.draw({**style, 'icon': 'auto'}, view=replace_view(self.view, clearlogo=''))
        self.assertEqual(self.values('Front', 'Icon'), ('/cover.jpg',))
        self.assert_image_colors(r.FRONT, '0xFFFFFFFF', '0xFFFFFFFF')
        self.assertEqual(self.scene.geometry[base+2], legacy)
        self.draw({**style, 'icon': 'hidden', 'pack': PACK})
        self.assertEqual(self.values('Front', 'Icon', 'Photo'), ('', PACK))

    def test_collection_strips_are_not_foregrounds_or_background_images(self):
        covers = ('/other.jpg', '/third.jpg')
        self.draw(width=2, posters=covers)
        stationary = self.scene.geometry.copy()
        self.draw({'foreground_anchor': 'center', 'foreground_size': 100, 'foreground_tint': 'rose',
                   'foreground_opacity': 25, 'background_opacity': 25}, width=2, posters=covers)
        self.assertEqual(self.scene.geometry, stationary)
        self.assertEqual(self.values('Front', 'Icon', 'Photo', 'FitPhoto'), ('/cover.jpg', *covers))
        self.assert_image_colors(r.FRONT, '0xFFFFFFFF', '0xFFFFFFFF')


def replace_view(view, **changes):
    return SimpleNamespace(**{**vars(view), **changes})
