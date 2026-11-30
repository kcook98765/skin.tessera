"""Native contextual additions, using synthetic tags/RPC and a private test store."""

from dataclasses import replace
from importlib import import_module
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / 'script.tessera.layout'
sys.path.insert(0, str(ADDON))
from resources.lib import adding
from resources.lib.canvas import MAX_PAGES, Book, Page
from resources.lib.canvasstore import CanvasStore, decode, encode
from resources.lib.grid import GridState, Tile

SECOND = 'page-' + '2'*32
EMPTY = Book.from_grid(GridState(()))
MOVIE = {'kind': 'movie', 'title': 'Example', 'year': 2002, 'unique': {'imdb': 'tt123'}}
ACTOR = {'kind': 'actor', 'name': 'Pat Example'}


def dialog(choices, confirmations=(), name='New'):
    return Mock(select=Mock(side_effect=choices), yesno=Mock(side_effect=confirmations),
                input=Mock(return_value=name))


class AddingTests(unittest.TestCase):
    def test_first_fit_respects_footprints_focus_active_and_existing_ids(self):
        original = (Tile('movies', 0, 0, 2, 2), Tile('games', 2, 0), Tile('music', 3, 1))
        dest = Page(SECOND, 'Library', GridState(original), focus='games')
        book = replace(EMPTY, pages=(EMPTY.page, dest))
        for expected, ref in [((3, 0), MOVIE), ((2, 1), ACTOR), ((0, 2), {'kind': 'genre', 'name': 'Fantasy'})]:
            proposal = adding.preview_add(book, dest.id, ref, preset='poster')
            self.assertIs(proposal.book.page, book.page)
            page = proposal.book.pages[1]
            self.assertEqual(page.focus, 'games')
            self.assertEqual(page.grid.tile(proposal.tile_ids[0]), Tile(proposal.tile_ids[0], *expected))
            for old in book.pages[1].grid.tiles:
                self.assertEqual(page.grid.tile(old.key), old)
            self.assertEqual(page.specs[proposal.tile_ids[0]]['appearance'], {'preset': 'poster'})
            book = proposal.book
        self.assertEqual(decode(encode(book)), book)
        self.assertEqual(dest.grid.tiles, original)

    def test_full_page_and_page_limit(self):
        tiles = tuple(Tile(k, x, y, 2, 2) for k, x, y in (
            ('movies', 0, 0), ('music', 2, 0), ('games', 0, 2), ('videos', 2, 2)))
        full = Book.from_grid(GridState(tiles))
        with self.assertRaisesRegex(adding.AddError, 'no space'):
            adding.preview_add(full, 'home', MOVIE)
        proposed = adding.choose_preview(full, MOVIE, dialog([0, 0], [True], name='Overflow'), lambda _: ())
        self.assertEqual(proposed.book.page, full.page)
        self.assertEqual(proposed.book.pages[-1].name, 'Overflow')
        self.assertEqual(proposed.book.pages[-1].specs[proposed.tile_ids[0]]['appearance'], {})
        pages = tuple(replace(full.page, id=f'page-{i:032x}') for i in range(MAX_PAGES))
        with self.assertRaisesRegex(adding.AddError, 'full'):
            adding.choose_preview(Book(pages, pages[0].id), MOVIE, dialog([]), lambda _: ())

    def test_duplicate_is_page_local_and_prefers_durable_identity(self):
        book = adding.preview_add(EMPTY, 'home', MOVIE).book
        renamed = {**MOVIE, 'title': 'Corrected title', 'unique': {'imdb': 'tt123', 'tmdb': '21'}}
        with self.assertRaises(adding.Duplicate):
            adding.preview_add(book, 'home', renamed)
        self.assertIsNone(adding.choose_preview(book, renamed, dialog([0, 0], [False]), lambda _: ()))
        self.assertIsNone(adding.choose_preview(book, renamed, dialog([0, 0], [True, False]), lambda _: ()))
        approved = adding.choose_preview(book, renamed, dialog([0, 0], [True, True]), lambda _: ())
        self.assertEqual(len(approved.book.page.specs), 2)
        other = adding.preview_add(book, None, renamed, new_page='Copies')
        self.assertEqual(other.book.page, book.page)
        self.assertFalse(adding.same_content(MOVIE, {**MOVIE, 'unique': {'imdb': 'tt456'}}))

    def test_favourites_page_is_bounded_editable_and_keeps_prior_pages(self):
        rows = tuple({'kind': 'favourite', 'title': f'Cinema {i}', 'digest': f'{i:064x}'}
                     for i in range(9))
        result = adding.preview_source_page(EMPTY, 'Shortcuts', rows)
        self.assertEqual(result.book.page, EMPTY.page)
        self.assertEqual(len(result.tile_ids), adding.MEMBER_LIMIT)
        created = result.book.pages[-1]
        self.assertEqual([created.specs[key]['content'] for key in result.tile_ids],
                         list(rows[:adding.MEMBER_LIMIT]))
        self.assertTrue(all(created.specs[key]['action'] == 'browse' for key in result.tile_ids))
        self.assertEqual(decode(encode(result.book)), result.book)
        first = result.tile_ids[0]
        invalid = replace(created, specs={**created.specs, first: {**created.specs[first], 'action': 'play'}})
        with self.assertRaisesRegex(ValueError, 'Unsupported local source action'):
            encode(result.book.update(invalid))
        with self.assertRaisesRegex(adding.AddError, 'No supported'):
            adding.preview_source_page(EMPTY, 'Empty', ())

    def test_generated_pages_bound_consumption_and_roundtrip_as_editable_tiles(self):
        for root in [ACTOR, {'kind': 'set', 'name': 'Collection'}, {'kind': 'tvshow', 'title': 'Series', 'year': 2020}]:
            with self.subTest(root=root):
                def members():
                    for i in range(adding.MEMBER_LIMIT):
                        yield ({'kind': 'episode', 'title': f'Ep {i}', 'show': 'Series', 'season': 1, 'episode': i}
                               if root['kind'] == 'tvshow' else {'kind': 'movie', 'title': f'Film {i}', 'year': 1999})
                    self.fail('consumed beyond displayed subset')
                result = adding.preview_generated(EMPTY, 'Generated', root, members(), preset='portrait')
                self.assertEqual(decode(encode(result.book)), result.book)
                page = result.book.pages[-1]
                self.assertEqual(page.grid.tiles[0], Tile(result.tile_ids[0], 0, 0, 2, 2))
                self.assertEqual(len(page.specs), 1 + adding.MEMBER_LIMIT)
                self.assertEqual(set(page.specs), set(result.tile_ids))
                self.assertEqual(result.book.page, EMPTY.page)

    def test_cancel_at_each_step_writes_nothing_and_confirm_saves_exact_preview(self):
        with TemporaryDirectory(dir=ROOT) as path:
            store = CanvasStore(path, EMPTY.page.grid)
            for ui in [dialog([-1]), dialog([1], name=''), dialog([0, -1]), dialog([0, 0], [False])]:
                self.assertFalse(adding.run_add(store, ui, lambda: False, lambda: MOVIE, lambda _: ()))
                self.assertEqual(list(Path(path).iterdir()), [])
            ui = dialog([1, 2], [True], name='New shelf')
            self.assertTrue(adding.run_add(store, ui, lambda: False, lambda: MOVIE, lambda _: ()))
            book = store.load()[0]
            self.assertEqual(book.page, EMPTY.page)
            spec, = book.pages[1].specs.values()
            self.assertEqual(spec, {'content': MOVIE, 'action': 'info', 'appearance': {'preset': 'poster'}})
            self.assertEqual((book.pages[1].name, book.pages[1].grid.tiles[0].x), ('New shelf', 0))

    def test_busy_and_byte_only_concurrent_changes_abort(self):
        with TemporaryDirectory(dir=ROOT) as path:
            store = CanvasStore(path)
            store.save(EMPTY)
            before = store.path.read_bytes()
            for busy in [Mock(return_value=True), Mock(side_effect=[False, True])]:
                with self.assertRaises(adding.AddError):
                    adding.run_add(store, dialog([0, 0], [True]), busy, lambda: MOVIE, lambda _: ())
                self.assertEqual(store.path.read_bytes(), before)
            ui = dialog([0, 0])
            def concurrent_confirm(*_):
                store.path.write_bytes(before + b'  ')
                return True
            ui.yesno.side_effect = concurrent_confirm
            with self.assertRaisesRegex(adding.AddError, 'changed'):
                adding.run_add(store, ui, lambda: False, lambda: MOVIE, lambda _: ())
            self.assertEqual(store.path.read_bytes(), before + b'  ')
            self.assertFalse(store.backup_path.exists())


class NativeSourceTests(unittest.TestCase):
    def setUp(self):
        stubs = patch.dict(sys.modules, xbmc=SimpleNamespace(), xbmcgui=SimpleNamespace(),
                           xbmcaddon=SimpleNamespace(), xbmcvfs=SimpleNamespace())
        stubs.start()
        self.addCleanup(stubs.stop)
        self.source = import_module('resources.lib.context_source')
        self.native = import_module('add_to_tessera')
        self.content = self.source.content

    def test_manifest_runtime_types_match_and_cast_preserves_select_and_up(self):
        root = ET.parse(ADDON/'addon.xml')
        items = root.findall('.//extension[@point="kodi.context.item"]/menu[@id="kodi.core.main"]/item')
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertTrue((ADDON/item.get('library')).is_file())
        condition = item.findtext('visible')
        self.assertEqual(set(re.findall(r'String.IsEqual\(ListItem.DBType,(\w+)\)', condition)),
                         set(self.source.VIDEO + self.source.AUDIO + ('artist', 'season')))
        self.assertIn('ListItem.DBID', condition)
        skin_xml = ROOT/'skin.tessera/xml'
        marker = ET.parse(skin_xml/'Includes.xml').find(".//include[@name='TesseraLibraryMarker']/control")
        self.assertEqual(marker.findtext('label'), 'skin.tessera')
        for name in ('MyVideoNav.xml', 'MyMusicNav.xml'):
            self.assertIn('TesseraLibraryMarker', [node.text for node in ET.parse(skin_xml/name).iter('include')])
        self.assertTrue(condition.startswith(f"String.IsEqual(Control.GetLabel({marker.get('id')}),skin.tessera) + "
                                             '!System.AddonIsEnabled(script.mosaic.layout) + '))
        info = ET.parse(skin_xml/'DialogVideoInfo.xml')
        cast = info.find('.//control[@id="50"]')
        self.assertIsNone(cast.find('onclick'))  # native search
        self.assertTrue(cast.findall('onup'))
        actor_id = cast.find('ondown').text
        buttons = [{p.get('name'): p.get('value') for p in el.findall('param')}
                   for el in info.findall('.//include[@content="InfoDialogButton"]')]
        self.assertTrue(any(b['id'] == actor_id and b.get('onclick_1') ==
                            'RunScript(script.tessera.layout,add-info,actor)' for b in buttons))
        self.assertTrue(any(b.get('onclick_1') == 'RunScript(script.tessera.layout,add-info,item)' for b in buttons))

    def test_native_add_routes_check_skin_and_legacy_companion_before_profile_access(self):
        for skin in ('skin.tessera', 'skin.mosaic', 'skin.estuary'):
            for legacy in (False, True):
                def visible(condition):
                    self.assertEqual(condition, 'System.AddonIsEnabled(script.mosaic.layout)')
                    return legacy
                api = Mock(getSkinDir=lambda: skin, getCondVisibility=visible)
                with self.subTest(skin=skin, legacy=legacy), patch.object(self.native, 'xbmc', api), patch.object(
                        self.native, 'xbmcgui', Mock()), patch.object(self.native, 'xbmcaddon', Mock()) as addons, patch.object(
                        self.native, 'xbmcvfs', Mock(translatePath=lambda _: str(ROOT))), patch.object(adding, 'run_add') as run:
                    self.native.add_context()
                    self.native.add_info('item')
                    self.native.add_info('actor')
                    if skin == 'skin.tessera' and not legacy:
                        self.assertEqual(run.call_count, 3)
                        self.assertEqual(addons.Addon.call_args.args, ('script.tessera.layout',))
                    else:
                        run.assert_not_called()
                        addons.Addon.assert_not_called()

    def test_video_tag_to_exact_native_row_and_related_values(self):
        row = {'movieid': 44, 'title': 'Example', 'year': 2002, 'uniqueid': {'imdb': 'tt123', 'private': 'x'},
               'cast': [{'name': 'Pat Example', 'role': 'Character', 'thumbnail': '/private'}],
               'director': ['A, B', 'C / D'], 'genre': ['Drama'], 'studio': ['Studio'], 'set': 'Collection',
               'file': 'plugin://private', 'art': {'poster': 'smb://private'}}
        tag = Mock(getMediaType=lambda: 'movie', getDbId=lambda: 44, getTitle=lambda: 'Example', getYear=lambda: 2002)
        item = Mock(getVideoInfoTag=lambda: tag, getPath=lambda: 'videodb://movies/titles/44')
        with patch.object(self.source, 'request', return_value={'moviedetails': row}) as rpc, patch.object(
                self.content, '_rows', return_value=(row,)):
            source = self.source.from_listitem(item, 'videodb://movies/titles/', '')
            rpc.assert_called_once()
            method, params = rpc.call_args.args
            self.assertEqual((method, params['movieid']), ('VideoLibrary.GetMovieDetails', 44))
            self.assertNotIn('file', params['properties'])
            refs = [ref for _, ref in self.source.choices(source)]
            self.assertEqual(refs[0], MOVIE)
            for value in ['A, B', 'C / D']:
                self.assertIn({'kind': 'director', 'name': value}, refs)
            for kind, name in [('genre', 'Drama'), ('studio', 'Studio'), ('set', 'Collection')]:
                self.assertIn({'kind': kind, 'name': name}, refs)
            self.assertEqual(self.source.selected_actor(source, 'Pat Example'), ACTOR)
            for wrong in ('pat example', 'Pat', 'Character', ''):
                with self.assertRaises(adding.AddError):
                    self.source.selected_actor(source, wrong)
            self.assertNotIn('private', repr(refs))
            self.assertNotIn('movieid', repr(refs))
            item.getMusicInfoTag.assert_not_called()

    def test_audio_uses_music_tag_and_never_saves_url(self):
        for kind in self.source.AUDIO:
            row = {'title': 'Music', kind+'id': 3, 'displayartist': 'Artist', 'file': '/private', 'year': 2004}
            if kind == 'song':
                row['album'] = 'Album'
            item = Mock(getPath=lambda: '/private', getMusicInfoTag=lambda: Mock(
                getMediaType=lambda: kind, getDbId=lambda: 3, getTitle=lambda: 'Music', getYear=lambda: 2004))
            with patch.object(self.source, 'request', return_value={kind+'details': row}) as rpc, patch.object(
                    self.content, '_rows', return_value=(row,)):
                source = self.source.from_listitem(item, 'musicdb://titles/', '')
                refs = [ref for _, ref in self.source.choices(source)]
                self.assertEqual(refs, [{'kind': kind, 'title': 'Music', 'artist': 'Artist', 'year': 2004,
                                         **({'album': 'Album'} if kind == 'song' else {})}])
                self.assertEqual(rpc.call_args.args[0], 'AudioLibrary.Get'+kind.title()+'Details')
                item.getVideoInfoTag.assert_not_called()

    def test_fail_closed_for_plugins_wrong_family_unsupported_type_or_spoofed_id(self):
        tag = Mock(getMediaType=Mock(return_value='movie'), getDbId=Mock(return_value=7), getTitle=lambda: 'A')
        item = Mock(getPath=Mock(return_value='/local'), getVideoInfoTag=lambda: tag, getMusicInfoTag=lambda: tag)
        with patch.object(self.source, 'request') as rpc:
            for folder, plugin in [('plugin://fixture/', ''), ('videodb://movies/', 'fixture'), ('musicdb://', '')]:
                with self.assertRaises(adding.AddError):
                    self.source.from_listitem(item, folder, plugin)
            item.getPath.return_value = 'plugin://fixture/item'
            with self.assertRaises(adding.AddError):
                self.source.from_listitem(item, 'videodb://', '')
            item.getPath.return_value = '/local'
            for media in ['season', 'Movie', 'video', 'actor']:
                tag.getMediaType.return_value = media
                with self.assertRaises(adding.AddError):
                    self.source.from_listitem(item, 'videodb://', '')
            tag.getMediaType.return_value = 'movie'
            for dbid in [0, -1, True, '7']:
                tag.getDbId.return_value = dbid
                with self.assertRaises(adding.AddError):
                    self.source.from_listitem(item, 'videodb://', '')
            rpc.assert_not_called()
            tag.getDbId.return_value = 7
            for row in [None, {}, {'movieid': 7, 'title': 'Different'}, {'movieid': 8, 'title': 'A'}]:
                rpc.return_value = {'moviedetails': row}
                with self.assertRaises(adding.AddError):
                    self.source.from_listitem(item, 'videodb://', '')
            tag.getYear.return_value = 2002
            rpc.return_value = {'moviedetails': {'movieid': 7, 'title': 'A', 'year': 2026}}
            with self.assertRaisesRegex(adding.AddError, 'year'):
                self.source.from_listitem(item, 'videodb://', '')

    def test_selected_actor_dispatch_reads_parent_and_panel_not_underlying_row(self):
        labels = {'ListItem.DBType': 'tvshow', 'ListItem.DBID': '42', 'ListItem.Title': 'Series',
                  'Container.FolderPath': 'videodb://tvshows/titles/', 'Container(50).ListItem.Label': 'Second'}
        row = {'tvshowid': 42, 'title': 'Series', 'cast': [{'name': 'First'}, {'name': 'Second'}]}
        xbmc = Mock(getInfoLabel=lambda k: labels.get(k, ''), getCondVisibility=lambda _: True)
        returned = []
        with patch.object(self.native, 'xbmc', xbmc), patch.object(self.native, '_run', lambda f: returned.append(f(None))), patch.object(
                self.source, 'request', return_value={'tvshowdetails': row}):
            self.native.add_info('actor')
            self.assertEqual(returned, [{'kind': 'actor', 'name': 'Second'}])
            labels['ListItem.DBID'] = 'invalid'
            with self.assertRaises(adding.AddError):
                self.native.add_info('actor')
            with self.assertRaises(adding.AddError):
                self.native.add_info('unrecognised')

    def test_generation_joins_exact_show_id_and_rejects_ambiguous_media(self):
        show = {'tvshowid': 4, 'title': 'A show', 'year': 2014}
        pilot = {'tvshowid': 4, 'episodeid': 1, 'showtitle': 'A show', 'season': 1, 'episode': 1, 'title': 'Pilot'}
        ep2 = {**pilot, 'episodeid': 2, 'episode': 2, 'title': 'Second'}
        rows = {'tvshow': [show], 'episode': [pilot, {**pilot, 'tvshowid': 40, 'episodeid': 5}, ep2]}
        with patch.object(self.content, '_rows', side_effect=rows.__getitem__):
            self.assertEqual(list(self.content.page_members({'kind': 'tvshow', 'title': 'A show', 'year': 2014})),
                             [{'kind': 'episode', 'show': 'A show', 'title': 'Second', 'season': 1, 'episode': 2}])
            self.assertIsNone(self.content.matched_reference('movie', {'title': 'A', 'movieid': 4}))
            self.assertIsNone(self.content.matched_reference('movie', {'title': '/private/a', 'year': 2014, 'movieid': 4}))

    def test_music_video_proves_video_tag_and_keeps_only_typed_credits(self):
        row = {'musicvideoid': 31, 'title': 'Duet', 'year': 0, 'artist': ['One', 'Two'],
               'art': {'poster': '/cover', 'fanart': '/back', 'clearlogo': '/logo'},
               'album': 'Unstored', 'file': '/private', 'cast': [{'name': 'Unrequested'}],
               'resume': {'position': 12, 'total': 60}}
        tag = Mock(getMediaType=lambda: 'musicvideo', getDbId=lambda: 31, getTitle=lambda: 'Duet',
                   getYear=lambda: 0, getArtist=Mock(return_value=['One', 'Two']))
        item = Mock(getPath=lambda: 'videodb://musicvideos/titles/31', getVideoInfoTag=lambda: tag)
        with patch.object(self.source, 'request', return_value={'musicvideodetails': row}) as rpc, patch.object(
                self.content, '_rows', return_value=[row]):
            source = self.source.from_listitem(item, 'videodb://musicvideos/titles/', '')
            rpc.assert_called_once_with('VideoLibrary.GetMusicVideoDetails',
                                        {'musicvideoid': 31, 'properties': ['title', 'year', 'artist', 'uniqueid']})
            options = self.source.choices(source)
            self.assertEqual([ref for _, ref in options],
                             [{'kind': 'musicvideo', 'title': 'Duet', 'year': 0, 'artist': 'One / Two'}])
            view = self.content.describe(options[0][1])
            self.assertEqual((view.art, view.fanart, view.clearlogo, view.progress, view.status),
                             ('/cover', '/back', '/logo', 20.0, 'in-progress'))
            with self.assertRaises(adding.AddError):
                self.source.selected_actor(source, 'One')
            tag.getArtist.return_value = ['Other']
            with self.assertRaisesRegex(adding.AddError, 'artists'):
                self.source.from_listitem(item, 'videodb://musicvideos/titles/', '')
            item.getMusicInfoTag.assert_not_called()

    def test_large_video_library_add_display_and_action_share_one_exact_query(self):
        content = self.content
        for kind in ('movie', 'tvshow', 'episode', 'musicvideo'):
            with self.subTest(kind=kind):
                spec = content.CATALOG[kind]
                title = "Encore (Director's Cut), Part II"
                row = {spec.id: 701, 'title': title, 'uniqueid': {'tmdb': '73'}}
                discovery = [{spec.id: i, 'title': 'Other'} for i in range(1, 501)]
                result = {spec.collection: [row], 'limits': {'start': 0, 'end': 1, 'total': 1}}
                with patch.object(content, '_rows', return_value=discovery), patch.object(content, 'monotonic', return_value=0), patch.object(
                        content, 'request', return_value=result) as rpc:
                    ref = content.matched_reference(kind, row)
                    self.assertEqual(ref, {'kind': kind, 'title': title, 'unique': {'tmdb': '73'}})
                    self.assertEqual(content.describe(ref).title, title)
                    self.assertEqual(content.refresh_interval(ref), 0)
                    rpc.assert_called_once_with(spec.method, {'filter': {'field': 'title', 'operator': 'is', 'value': title},
                                                'limits': {'start': 0, 'end': content.TITLE_LIMIT + 1},
                                                'properties': list(spec.fields)})
                    if kind == 'tvshow':
                        with patch.object(content, 'xbmcgui', Mock()):
                            self.assertEqual(content.open_item(ref, 'browse'), 'No associated media in this library.')
                        self.assertEqual(rpc.call_args.args[1]['tvshowid'], 701)
                    else:
                        self.assertEqual(content.open_item(ref, 'resume'), '')
                        rpc.assert_called_with('Player.Open', {'item': {spec.id: 701}, 'options': {'resume': True}})

    def test_exact_fallback_refuses_partial_ambiguous_or_mismatched_rows(self):
        content = self.content
        row = {'movieid': 444, 'title': 'Namesake', 'year': 2024}
        namesake = {**row, 'movieid': 711}
        # A second matching movie may be outside discovery even if the first is inside.
        discovery = [{'movieid': 1000+i, 'title': 'Other'} for i in range(499)] + [row]
        for rows, total in [([row, namesake], 2), ([row], 18), ([namesake], 1),
                            ([{**row, 'title': 'Namesake sequel'}], 1), ([row]*17, 17), ([], 0)]:
            content._title_rows.cache_clear()
            result = {'movies': rows, 'limits': {'start': 0, 'end': len(rows), 'total': total}}
            with patch.object(content, '_rows', return_value=discovery), patch.object(content, 'request', return_value=result):
                self.assertIsNone(content.matched_reference('movie', row))
                self.assertEqual(content.open_item({'kind': 'movie', 'title': 'Namesake', 'year': 2024}, 'play'),
                                 'This media is missing or could not be matched.')
