"""Living-room presentation: exercise the actual retained controls and style cascade."""

from dataclasses import replace
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

from tests.test_motion import ADDON, MEDIA, XML, Control, Window
from resources.lib import editor, renderer as r
from resources.lib.canvas import Book, Page, instance_id
from resources.lib.canvasstore import appearance, decode, encode
from resources.lib.grid import GridState, Tile


class Passive(Control):
    def __init__(self, x, y, w, h, *args):
        self.xy, self.w, self.h, self.args = (x, y), w, h, args
        self.visible = True

    def setVisible(self, visible):
        self.visible = visible

    def setLabel(self, value):
        self.text = value


class LivingVisuals(unittest.TestCase):
    def setUp(self):
        self.window = Window()
        self.window.addControls = Mock()
        kodi = SimpleNamespace(ControlImage=Passive, ControlLabel=Passive)
        modules = patch.dict(sys.modules, xbmcgui=kodi)
        modules.start()
        self.addCleanup(modules.stop)
        self.available = Mock(return_value=True)
        self.scene = r.TileScene(self.window, MEDIA, self.available)
        self.key = instance_id()
        self.page = Page('home', 'Films', GridState((Tile(self.key, 0, 0),)),
                         specs={self.key: {'content': {'kind': 'movie', 'title': 'Meridian Observatory'},
                                          'appearance': {}, 'action': 'info'}})
        self.view = SimpleNamespace(title='Meridian Observatory', section='MOVIE', detail='2024',
                                    art='/local/cover.jpg', fanart='/local/still.jpg')
        self.props = self.window.props

    def show(self, page=None, *, focus=True, editing=False, posters=None):
        self.scene.sync(page or self.page, self.key if focus else None,
                        {self.key: self.view}, {}, {}, 0, editing=editing, posters=posters)

    def test_natural_title_keeps_words_metadata_and_progress_inside_one_cell(self):
        self.view.progress = 41
        page = replace(self.page, defaults={'preset': 'poster', 'indicators': True})
        self.show(page)
        for group, prefix in ((r.FACE, 'Tessera.Face0.'), (r.FRONT, 'Tessera.Front.')):
            self.assertEqual(self.props[prefix+'Title'], 'Meridian[CR]Observatory')
            self.assertIn('2024', self.props[prefix+'Section'])
            self.assertEqual(self.props[prefix+'CropIcon'], self.view.art)
            base, extra = r.child_ids(group)
            title, eyebrow, cover, meter = [self.scene.geometry[i] for i in (base+3, base+1, extra, extra+3)]
            for scale in (2/3, 1):
                self.assertLessEqual(round((eyebrow[1]+eyebrow[3])*scale), round(title[1]*scale))
                self.assertLess(round((title[0]+title[2])*scale), round(cover[0]*scale))
                self.assertLess(round((title[1]+title[3])*scale), round(meter[1]*scale))
        hit = self.scene.geometry[r.FIRST]
        self.show(page, editing=True)
        base, _ = r.child_ids(r.FRONT)
        self.assertIn('EDIT', self.props['Tessera.Front.Section'])
        self.assertGreater(self.scene.geometry[base+8][0], self.scene.geometry[base+4][0])
        self.assertEqual(self.scene.geometry[r.FIRST], hit)
        self.show(page)
        self.assertEqual(self.scene.geometry[base+8], (0, 0, r.W, r.H))

    def test_info_strip_persistence_bounds_and_hide_on_edit_or_page_change(self):
        self.show()
        self.scene.info_panel('Not enabled')
        self.window.addControls.assert_not_called()
        page = replace(self.page, background={'info_region': True})
        self.assertEqual(decode(encode(Book((page,), page.id))).page, page)
        for invalid in ('yes', None, 1, 0):
            with self.assertRaises(ValueError):
                appearance({'info_region': invalid}, background=True)
        with self.assertRaises(ValueError):
            appearance({'info_region': False})  # page only
        self.show(page)
        self.scene.info_panel('Meridian Observatory', 'Tonight\n[CR]')
        bg, title, detail = self.window.addControls.call_args.args[0]
        self.assertEqual((title.text, detail.text), ('Meridian Observatory', 'Tonight (CR)'))
        fonts = ET.parse(ADDON.parent/'skin.tessera/xml/Font.xml')
        for fontset in fonts.findall('fontset'):
            names = {n.text for n in fontset.findall('font/name')}
            self.assertTrue({title.args[1], detail.args[1]} <= names)
        native = ET.parse(XML)
        edit = native.find(f".//control[@id='{r.EDIT}']")
        motion = native.find(f".//control[@id='{r.REDUCE}']")
        for scale in (2/3, 1):
            self.assertLess(round((int(edit.findtext('left'))+int(edit.findtext('width')))*scale), round(bg.xy[0]*scale))
            self.assertLess(round((bg.xy[0]+bg.w)*scale), round(int(motion.findtext('left'))*scale))
            self.assertLess(round((bg.xy[1]+bg.h)*scale), round(r.Y*scale))
            self.assertLessEqual(round((title.xy[1]+title.h)*scale), round(detail.xy[1]*scale))
        self.show(page, editing=True)
        self.scene.info_panel('While editing')
        self.assertFalse(any(c.visible for c in (bg, title, detail)))
        self.show(page)
        self.scene.info_panel('After edit')
        self.show(replace(page, id='page-'+'a'*32))
        self.assertFalse(any(c.visible for c in (bg, title, detail)))
        self.window.addControls.assert_called_once()

    def test_page_ordinal_has_one_retained_marker_and_plain_scene_uses_solid_texture(self):
        self.show(replace(self.page, background={'scene': 'plain'}))
        self.assertEqual(Path(self.props['Tessera.Background']), MEDIA/'tessera-rule.png')
        self.scene.prop('PageNumber', 'Page 1 of 3')
        track, mark = self.window.addControls.call_args.args[0]
        self.assertEqual(mark.xy, track.xy)
        self.scene.prop('PageNumber', 'Page 3 of 3')
        self.assertEqual(mark.xy[0]+mark.w, track.xy[0]+track.w)
        self.scene.prop('PageNumber', 'Page 1 of 1')
        self.assertFalse(mark.visible or track.visible)
        self.window.addControls.assert_called_once()

    def test_live_picker_and_poster_fallback_restore_the_retained_title(self):
        ui = object.__new__(editor.Launcher)
        base, _ = r.child_ids(r.FACE)
        visible_title = self.window.controls[base+3] = Passive(0, 0, 1, 1)
        for preset in ('showcase', 'typeset', 'poster-only'):
            ui.choose = lambda caption, options, *rest: options.index(
                'Style preset' if 'Style preset' in options else preset.capitalize())
            style = ui.appearance({})
            appearance(style)
            self.show(replace(self.page, defaults=style))
            if preset == 'showcase':
                self.assertEqual(self.props['Tessera.Front.Photo'], self.view.fanart)
                self.assertGreater(self.scene.geometry[base+7][1], 0)
            elif preset == 'typeset':
                self.assertEqual(self.props['Tessera.Front.Base'], '')
                self.assertTrue(self.props['Tessera.Front.Shade'])
            else:
                self.assertFalse(visible_title.visible)
                self.assertEqual(self.props['Tessera.Face0.FitPhoto'], self.view.art)
        # Missing/remote art must restore the label on the *same* idle slot.
        self.view = SimpleNamespace(**{**vars(self.view), 'art': 'image://https%3A%2F%2Fhost%2Fposter/'})
        self.show(replace(self.page, defaults={'preset': 'poster-only'}))
        self.assertTrue(visible_title.visible)
        self.assertFalse(self.props['Tessera.Face0.Photo'] or self.props['Tessera.Face0.FitPhoto'])
        self.assertEqual(self.props['Tessera.Face0.Title'].replace('[CR]', ' '), self.view.title)

    def test_secondary_covers_are_bounded_local_and_clear_on_resize_or_mask(self):
        page = replace(self.page, grid=GridState((Tile(self.key, 0, 0, 2, 1),)))
        uris = [self.view.art, '//server/poster', 'image://https%3a%2f%2fhost/',
                'image://%2f@https%3a%2f%2fhost/', '/a.jpg', '/a.jpg', '/b.jpg']
        self.show(page, posters={self.key: uris})
        for group, prefix in ((r.FRONT, 'Tessera.Front.'), (r.FACE, 'Tessera.Face0.')):
            self.assertEqual([self.props[prefix+field] for field in ('Photo', 'FitPhoto', 'Icon')],
                             ['/a.jpg', '/b.jpg', self.view.art])
            base, extra = r.child_ids(group)
            boxes = [self.scene.geometry[i] for i in (base+3, extra+1, base+6, base+2)]
            for left, right in zip(boxes, boxes[1:]):
                self.assertLess(left[0]+left[2], right[0])
        uris[:] = ['https://host/']*8 + ['/past-bound.jpg']
        self.show(page, posters={self.key: uris})
        self.assertFalse(self.props['Tessera.Front.Photo'] or self.props['Tessera.Front.FitPhoto'])
        for other in (self.page, replace(page, defaults={'art': 'none'})):
            self.show(other, posters={self.key: ['/a.jpg', '/b.jpg']})
            self.assertFalse(self.props['Tessera.Face0.Photo'] or self.props['Tessera.Face0.FitPhoto'])

    def test_explicit_pack_invalidation_rechecks_one_uri_for_all_visible_layers(self):
        uri = 'resource://resource.images.local/gallery.jpg'
        page = replace(self.page, defaults={'pack': uri}, background={'pack': uri})
        for count, enabled in enumerate((True, False, True), 1):
            self.available.return_value = enabled
            self.scene.invalidate_packs()
            self.show(page)
            self.show(page)
            for key in ('Backdrop', 'Front.Photo', 'Face0.Photo'):
                self.assertEqual(self.props['Tessera.'+key], uri if enabled else '')
            self.assertEqual(self.available.call_count, count)
        self.assertEqual(page.background['pack'], uri)
