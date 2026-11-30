"""Visual cascade and native-control contracts, with no Kodi or media library."""

from dataclasses import replace
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

from tests.test_motion import MEDIA, XML, Window
from resources.lib import renderer as r, styles
from resources.lib.canvas import Page, instance_id
from resources.lib.grid import FOOTPRINTS, GridState, Tile


class StyleTests(unittest.TestCase):
    def test_explicit_masks_outlive_preset_and_scene_changes(self):
        bg = {'scene': 'cinema'}
        defaults = {'pack': 'page', 'art': 'none', 'metadata': False, 'fit': 'fit'}
        overrides = {'preset': 'portrait', 'theme': 'plum'}
        resolved = styles.resolve(bg, defaults, overrides, {})
        self.assertEqual([resolved[k] for k in ('preset', 'art', 'theme', 'metadata', 'fit', 'accent')],
                         ['portrait', 'none', 'plum', False, 'fit', 'gold'])
        self.assertNotIn('pack', resolved)
        self.assertEqual(styles.resolve(bg, defaults, {**overrides, 'pack': 'tile'}, {})['pack'], 'tile')
        self.assertFalse(styles.resolve(bg, {'preset': 'minimal'}, {}, {})['metadata'])
        self.assertTrue(styles.resolve(bg, {'preset': 'minimal'}, {'preset': 'card'}, {})['metadata'])
        self.assertEqual(styles.resolve({}, {}, {}, {'theme': 'teal'})['theme'], 'teal')
        for scene in styles.SCENES:
            explicit = {'theme': 'navy', 'mode': 'static', 'pack': 'installed', 'shade': 'soft'}
            themed = styles.with_scene(explicit, scene)
            self.assertEqual(styles.background_style(themed), {**explicit, 'scene': scene})
            self.assertEqual(styles.with_scene(themed, None), explicit)

    def test_only_local_fanart_is_eligible_for_focus(self):
        for uri in ('/media/Film/Fan Art.jpg', 'image://%2fmedia%2fworld%2ffanart.jpg/',
                    'image://C%3a%5cMovies%5cFanart.jpg/', 'special://profile/Thumbnails/a/a12.jpg'):
            self.assertEqual(styles.local_fanart(SimpleNamespace(fanart=uri)), uri)
        for uri in ('', None, 'https://example.invalid/art', 'image://https%3a%2f%2fexample.invalid%2fa/',
                    '//server/art.jpg', r'\\server\art.jpg', 'smb://server/art.jpg', 'plugin://pictures'):
            self.assertEqual(styles.local_fanart(SimpleNamespace(fanart=uri, art='/local/portrait.jpg')), '')

    def test_passive_indicators_require_real_metadata(self):
        style = styles.resolve({}, {}, {'preset': 'progress'}, {})
        self.assertEqual(styles.indicators(None, style), (None, ''))
        for bad in (-1, 101, True, '50%', float('nan')):
            self.assertEqual(styles.indicators(SimpleNamespace(progress=bad), style), (None, ''))
        watched = SimpleNamespace(status='Watched', progress=100)
        self.assertEqual(styles.indicators(watched, style), (100, 'WATCHED'))
        for mask in ('metadata', 'indicators'):
            self.assertEqual(styles.indicators(watched, {**style, mask: False}), (None, ''))

    def test_art_masks_and_passive_native_layers_reflow_with_hit_rect(self):
        window, key = Window(), instance_id()
        scene = r.TileScene(window, MEDIA, lambda p: True)
        view = SimpleNamespace(title='Moon', section='FILM', detail='2014', art='/cover.jpg',
                               clearlogo='/logo.png', fanart='/sky.jpg', progress=25, status='In progress')
        page = Page('home', 'Films', GridState((Tile(key, 0, 0),)))
        base, extra = r.child_ids(r.FRONT)
        props = window.props
        def show(style, width=1, height=1):
            state = GridState((Tile(key, 1, 1, width, height),))
            scene.sync(replace(page, grid=state, defaults=style), key, {key: view}, {}, {}, 0)
            hit = window.controls[r.FIRST]
            self.assertEqual((hit.w, hit.h), (window.controls[r.FRONT].w, window.controls[r.FRONT].h))
            self.assertEqual(scene.geometry[base], (0, 0, hit.w, hit.h))
        show({'preset': 'poster'})
        self.assertEqual(props['Tessera.Front.CropIcon'], '/cover.jpg')
        self.assertEqual(props['Tessera.Front.Icon'], '')
        self.assertGreater(window.controls[extra].w, r.W//2)
        show({'preset': 'portrait', 'fit': 'fit'}, 1, 2)
        self.assertEqual(props['Tessera.Front.CropIcon'], '')
        self.assertEqual(props['Tessera.Front.Icon'], '/cover.jpg')
        self.assertGreater(window.controls[base+3].xy[0], window.controls[base+2].w)
        show({'preset': 'fanart', 'fit': 'fit', 'shade': 'soft'})
        self.assertEqual(props['Tessera.Front.FitPhoto'], '/sky.jpg')
        self.assertEqual(props['Tessera.Front.Photo'], '')
        self.assertTrue(Path(props['Tessera.Front.Shade']).is_file())
        show({'preset': 'progress', 'accent': 'gold'}, 2, 1)
        self.assertIn('IN PROGRESS', props['Tessera.Front.Section'])
        self.assertEqual(window.controls[extra+4].w, round(window.controls[extra+3].w / 4))
        self.assertTrue(Path(props['Tessera.Front.Rim']).is_file())
        show({'preset': 'minimal'})
        for field in ('CropIcon', 'Icon', 'FitPhoto', 'Photo', 'Shade', 'Section', 'Preview', 'Track', 'Meter'):
            self.assertEqual(props['Tessera.Front.'+field], '', field)
        self.assertEqual(props['Tessera.Front.Title'], 'Moon')

    def test_footprints_fit_labels_and_track_for_all_compositions(self):
        for preset, (cols, rows), details, has_progress in product(styles.RECIPES, FOOTPRINTS, (False, True), (False, True)):
            w, h = r.W+(cols-1)*r.DX, r.H+(rows-1)*r.DY
            s, pic, t, d, accent, track = r.composition(preset, w, h, True, True, True, details, has_progress)
            for x, y, width, height in [s, pic, t, accent]+([d] if details else [])+([track] if has_progress else []):
                self.assertTrue(0 <= x < x+width <= w and 0 <= y < y+height <= h, (preset, cols, rows))
            self.assertLessEqual(s[1]+s[3], t[1], preset)
            bottom = t[1]+t[3]
            if details:
                self.assertLessEqual(bottom, d[1], preset)
                bottom = d[1]+d[3]
            if has_progress:
                self.assertLessEqual(bottom, track[1], preset)

    def test_missing_art_leaves_readable_title_and_repeated_draw_does_no_native_work(self):
        window, key = Window(), instance_id()
        scene = r.TileScene(window, MEDIA, lambda p: False)
        page = Page('home', 'Films', GridState((Tile(key, 0, 0),)), defaults={'preset': 'fanart', 'pack': 'missing'})
        view = SimpleNamespace(title='Unavailable title', detail='No artwork', section='FILM', art='')
        args = (page, key, {key: view}, {}, {}, 0)
        scene.sync(*args)
        self.assertEqual(window.props['Tessera.Front.Photo'], '')
        self.assertTrue(Path(window.props['Tessera.Front.Base']).is_file())
        self.assertEqual(window.props['Tessera.Front.Title'], view.title)
        window.setProperty = Mock()
        with patch.object(scene, 'control', side_effect=AssertionError):
            scene.sync(*args)
            scene.frame(1)
        window.setProperty.assert_not_called()

    def test_shipped_visual_outputs_match_generator(self):
        try:
            from tests import build_visuals as build
        except ModuleNotFoundError as error:
            if error.name == 'PIL':
                self.skipTest('Pillow required for development artwork generation')
            raise
        with TemporaryDirectory(dir=Path(__file__).parent) as root:
            root = Path(root)
            with patch.object(build, 'MEDIA', root), patch.object(build, 'SKIN', root):
                build.style_artwork()
                build.window_xml()
            self.assertEqual((root/'1080i'/XML.name).read_bytes(), XML.read_bytes())
            for png in root.glob('*.png'):
                with build.Image.open(png) as generated, build.Image.open(MEDIA/png.name) as shipped:
                    self.assertEqual(generated.size, shipped.size)
                    self.assertEqual(generated.tobytes(), shipped.tobytes(), png.name)
        window = ET.parse(XML)
        controls = {c.findtext('texture'): c for c in window.findall(".//control[@type='image']")}
        for name, mode in [('Photo', 'scale'), ('FitPhoto', 'keep'), ('CropIcon', 'scale'), ('Icon', 'keep')]:
            self.assertEqual(controls[build.info('Front.'+name)].findtext('aspectratio'), mode)
        self.assertEqual(controls[build.info('FocusArt')].findtext('fadetime'), '150')
        self.assertEqual(controls[build.info('FocusStill')].findtext('fadetime'), '0')
