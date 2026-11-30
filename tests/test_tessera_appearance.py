"""Page appearance against 0.6.0 coordinates and the shipped native control IDs."""

from dataclasses import replace
from itertools import product
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from tests.test_motion import MEDIA, Window
from tests.test_living_visuals import Passive
from resources.lib import renderer as r, styles
from resources.lib.canvas import Book, Canvas, Page
from resources.lib.canvasstore import appearance, decode, encode
from resources.lib.grid import FOOTPRINTS, GridState, Tile


class TesseraAppearance(unittest.TestCase):
    def setUp(self):
        self.window = Window()
        self.available = Mock(return_value=True)
        self.scene = r.TileScene(self.window, MEDIA, self.available)
        self.page = Page('home', 'Home', GridState((Tile('movies', 0, 0), Tile('music', 1, 0, 2),
                                                  Tile('games', 3, 2, 1, 2))), focus='music')

    def draw(self, page, *, now=0, **kwargs):
        self.scene.sync(page, page.focus, {}, {}, {}, now, **kwargs)

    def assert_controls_aligned(self, page):
        for tile in page.grid.tiles:
            slot = self.scene.slots[tile.key]
            x, y, w, h = r.rect(tile, page.background.get('density'))
            groups = [r.FACE+slot] + ([r.FRONT] if page.focus == tile.key else [])
            for id_ in [r.FIRST+slot, *groups]:
                c = self.window.controls[id_]
                self.assertEqual((c.xy, c.w, c.h), ((x, y), w, h))
            for group in groups:
                base, extra = r.child_ids(group)
                for child in (base, base+6, base+7, extra+1):
                    self.assertEqual(self.scene.geometry[child], (0, 0, w, h))
                if group == r.FRONT:
                    for child in (base+4, base+8):
                        self.assertEqual(self.scene.geometry[child], (0, 0, w, h))

    def test_default_and_explicit_standard_are_exact_060_at_every_anchor(self):
        for w, h in FOOTPRINTS:
            for x, y in product(range(5-w), range(5-h)):
                tile = Tile('movies', x, y, w, h)
                expected = (96+437*x, 222+174*y, 417+437*(w-1), 158+174*(h-1))
                self.assertEqual(r.rect(tile), expected)
                self.assertEqual(r.rect(tile, 'standard'), expected)
        self.draw(self.page)
        self.assert_controls_aligned(self.page)
        self.window.setProperty = Mock()
        with patch.object(self.scene, 'control', side_effect=AssertionError('unnecessary reflow')):
            self.draw(replace(self.page, background={'density': 'standard'}))
        self.window.setProperty.assert_not_called()

    def test_density_is_page_only_canonical_in_storage_and_forgiving_at_draw(self):
        self.assertEqual(styles.BACKGROUND_ENUMS['density'], ('spacious', 'standard', 'compact'))
        for name in styles.BACKGROUND_ENUMS['density']:
            page = replace(self.page, background={'density': name})
            self.assertEqual(decode(encode(Book((page,), page.id))).page, page)
            with self.assertRaises(ValueError):
                appearance(page.background)
            self.draw(replace(page, background={'density': ' ' + name.upper() + ' '}))
            self.assert_controls_aligned(page)
        for bad in ('crowded', None, False, {}):
            with self.assertRaises(ValueError):
                appearance({'density': bad}, background=True)
            self.draw(replace(self.page, background={'density': bad}))
            self.assert_controls_aligned(self.page)

    def test_gutters_and_outer_bounds_for_all_footprints(self):
        for density, (gx, gy) in [('spacious', (36, 24)), ('standard', (20, 16)), ('compact', (8, 8))]:
            def box(x, y, w=1, h=1):
                return r.rect(Tile('movies', x, y, w, h), density)

            self.assertEqual(box(0, 0)[:2], (96, 222))
            for cols, rows in FOOTPRINTS:
                for col, row in product(range(5-cols), range(5-rows)):
                    x, y, w, h = box(col, row, cols, rows)
                    self.assertEqual((x, y), box(col, row)[:2])
                    if col+cols == 4:
                        self.assertEqual(x+w, 1824)
                    else:
                        self.assertEqual(box(col+cols, row)[0] - (x+w), gx)
                    if row+rows == 4:
                        self.assertEqual(y+h, 902)
                    else:
                        self.assertEqual(box(col, row+rows)[1] - (y+h), gy)

    def test_live_preview_and_cancel_snap_in_place_and_reuse_the_focused_slot(self):
        book = Book((self.page,), self.page.id)
        canvas = Canvas(book)
        self.draw(canvas.page)
        slots = self.scene.slots.copy()
        hit_id = r.FIRST+slots[canvas.page.focus]
        self.window.setFocusId(hit_id)
        for density in ('compact', 'spacious'):
            canvas.update_page(background={'density': density})
            self.draw(canvas.page)
            self.assert_controls_aligned(canvas.page)
            self.assertEqual(self.scene.flights, {})
            self.assertIs(canvas.page.grid, self.page.grid)
            self.assertEqual(canvas.cancel(), 'music')
            self.draw(canvas.page)
            self.assert_controls_aligned(self.page)
            self.assertEqual(self.scene.flights, {})
            self.assertEqual((self.scene.slots, self.window.focus, self.scene.front), (slots, hit_id, 'music'))
            self.assertEqual(encode(canvas.book), encode(book))

    def test_different_density_on_arrival_preserves_slide_and_reduced_motion(self):
        self.draw(self.page)
        page = replace(self.page, id='second', background={'density': 'spacious'})
        self.draw(page, slide=-1)
        tile = page.grid.tile(page.focus)
        x, y, w, h = r.rect(tile, 'spacious')
        hit = self.window.controls[r.FIRST+self.scene.slots[tile.key]]
        # Kodi owns focus on the logical destination while the passive groups slide.
        self.assertEqual((hit.xy, hit.w, hit.h), ((x, y), w, h))
        for t, offset in ((0, -1920), (r.PAGE_TRAVEL/2, -960), (r.PAGE_TRAVEL, 0)):
            self.scene.frame(t)
            for id_ in (r.FRONT, r.FACE+self.scene.slots[tile.key]):
                face = self.window.controls[id_]
                self.assertEqual((face.xy, face.w, face.h), ((x+offset, y), w, h))
        self.assert_controls_aligned(page)
        reduced = replace(self.page, grid=replace(self.page.grid, reduced_motion=True))
        self.draw(reduced, now=1)
        self.assert_controls_aligned(reduced)
        self.assertEqual(self.scene.flights, {})

    def test_long_small_title_tall_poster_shelf_and_wide_companions_at_each_density(self):
        key = 'tile-'+'a'*32
        view = SimpleNamespace(title='Meridian Observatory', section='MOVIE', detail='2026', art='/cover.jpg',
                               progress=40)
        for density, (cols, rows) in product(styles.BACKGROUND_ENUMS['density'], FOOTPRINTS):
            tile = Tile(key, 0, 0, cols, rows)
            page = replace(self.page, grid=GridState((tile,)), background={'density': density},
                           defaults={'preset': 'poster', 'indicators': True})
            self.scene.sync(page, key, {key: view}, {}, {}, 0, posters={key: ['/one.jpg', '/two.jpg']})
            for group, prefix in ((r.FACE, 'Tessera.Face0.'), (r.FRONT, 'Tessera.Front.')):
                base, extra = r.child_ids(group)
                title, section, cover, track = [self.scene.geometry[id_] for id_ in (base+3, base+1, extra, extra+3)]
                if cols == rows == 1:
                    self.assertIn('[CR]', self.window.props[prefix+'Title'])
                    self.assertIn('2026', self.window.props[prefix+'Section'])
                    self.assertLessEqual(section[1]+section[3], title[1])
                    self.assertLessEqual(title[1]+title[3], track[1])
                    self.assertLess(title[0]+title[2], cover[0])
                elif cols == 1:
                    self.assertLess(cover[1]+cover[3], section[1])
                else:
                    self.assertEqual(self.window.props[prefix+'FitPhoto'], '/two.jpg')
                    leftmost = self.scene.geometry[extra+1]
                    self.assertLess(title[0]+title[2], leftmost[0])

    def test_info_strip_can_continue_long_name_only_when_detail_row_is_free(self):
        page = replace(self.page, background={'info_region': True, 'density': 'compact'})
        self.draw(page)
        self.window.addControls = Mock()
        name = ' '.join(['Meridian Observatory']*5)
        with patch.dict('sys.modules', xbmcgui=SimpleNamespace(ControlImage=Passive, ControlLabel=Passive)):
            self.scene.info_panel(name)
            bg, title, detail = self.window.addControls.call_args.args[0]
            self.assertTrue(detail.text)
            self.assertEqual(' '.join([title.text, detail.text]), name)
            self.assertLess(bg.xy[1]+bg.h, self.window.controls[r.FIRST].xy[1])
            self.scene.info_panel(name, 'FILM · 2026')
            self.assertEqual((title.text, detail.text), (name, 'FILM · 2026'))
        self.window.addControls.assert_called_once()

    def test_supplied_background_art_is_local_transient_and_keeps_fallback(self):
        pack = 'resource://resource.images.skinbackgrounds.titanium/settings.jpg'
        member = 'resource://resource.images.skinbackgrounds.titanium/global.jpg'
        page = replace(self.page, background={'pack': pack})
        props = self.window.props
        for art, expected in ((member, member), ('/media/still.jpg', '/media/still.jpg'),
                              ('image://https%3a%2f%2fhost%2fart.jpg/', ''), ('//host/share/art.jpg', '')):
            self.draw(page, background_art=art)
            self.assertEqual((props['Tessera.FocusArt'], props['Tessera.Backdrop']), (expected, pack))
        still = replace(page, grid=replace(page.grid, reduced_motion=True))
        self.draw(still, background_art=member)
        self.assertEqual((props['Tessera.FocusStill'], props['Tessera.FocusArt']), (member, ''))
        self.draw(still)
        self.assertEqual(props['Tessera.FocusStill'], '')
        self.draw(still, background_art=member)
        self.draw(replace(page, background={**page.background, 'mode': 'focused'}), background_art=member)
        self.scene.settle_backdrop(1)
        self.assertEqual((props['Tessera.FocusStill'], props['Tessera.FocusArt']), ('', ''))
        self.assertEqual(props['Tessera.Backdrop'], pack)
        self.available.assert_called_once_with(pack)
