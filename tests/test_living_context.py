"""Omega folder items: prove the selected row, then discard all routing IDs."""

from importlib import import_module
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / 'script.tessera.layout'
sys.path.insert(0, str(ADDON))
from resources.lib import adding, canvasstore
from resources.lib.canvas import Book
from resources.lib.grid import GridState


MBID = '1823adbe-45a0-4ae9-8fdd-d62748a5383f'
ARTIST = {'artistid': 6, 'artist': 'Ali & Co.', 'label': 'Ali & Co.', 'musicbrainzartistid': [MBID]}
SHOW = {'tvshowid': 7, 'title': 'Meridian', 'year': 2021, 'uniqueid': {'tvdb': '742'}}
SPECIALS = {'seasonid': 48, 'tvshowid': 7, 'showtitle': 'Meridian', 'season': 0, 'title': 'Specials'}
EMPTY = Book.from_grid(GridState(()))


def listed(key, rows, total=None):
    return {key: rows, 'limits': {'start': 0, 'end': len(rows), 'total': len(rows) if total is None else total}}


def artist_item():
    tag = Mock(getMediaType=lambda: 'artist', getDbId=lambda: 6, getArtist=lambda: ARTIST['artist'],
               getMusicBrainzArtistID=Mock(return_value=[MBID]))
    return Mock(getMusicInfoTag=lambda: tag, getPath=Mock(return_value='musicdb://artists/6/?albumartistsonly=true'))


def season_item():
    tag = Mock(getMediaType=lambda: 'season', getDbId=lambda: 48, getTVShowTitle=lambda: SHOW['title'], getTitle=lambda: 'Specials',
               getSeason=Mock(return_value=0))
    return Mock(getVideoInfoTag=lambda: tag, getPath=Mock(return_value='videodb://tvshows/titles/7/0/?tvshowid=7'))


class LivingContextTests(unittest.TestCase):
    def setUp(self):
        stubs = patch.dict(sys.modules, xbmc=SimpleNamespace(), xbmcgui=SimpleNamespace(),
                           xbmcaddon=SimpleNamespace(), xbmcvfs=SimpleNamespace())
        stubs.start()
        self.addCleanup(stubs.stop)
        self.source = import_module('resources.lib.context_source')
        self.content = self.source.content

    def test_artist_context_to_persisted_tile_and_rebuilt_library(self):
        item = artist_item()
        with patch.object(self.source, 'request', return_value={'artistdetails': ARTIST}) as details:
            source = self.source.from_listitem(item, 'musicdb://artists/', '')
        details.assert_called_once_with('AudioLibrary.GetArtistDetails', {'artistid': 6, 'properties': ['musicbrainzartistid']})
        item.getVideoInfoTag.assert_not_called()
        namesake = {**ARTIST, 'artistid': 8, 'musicbrainzartistid': []}
        with patch.object(self.content, 'request', return_value=listed('artists', [namesake, ARTIST])) as search:
            (_, ref), = self.source.choices(source)
        self.assertEqual(search.call_args.args[1]['filter'], {'field': 'artist', 'operator': 'is', 'value': 'Ali & Co.'})
        self.assertEqual(ref, {'kind': 'music-artist', 'title': 'Ali & Co.', 'unique': {'musicbrainzartistid': MBID}})
        saved = adding.preview_add(EMPTY, 'home', ref).book
        spec, = canvasstore.decode(canvasstore.encode(saved)).page.specs.values()
        rebuilt = listed('artists', [{**ARTIST, 'artistid': 52}, {**namesake, 'artistid': 6}])
        with patch.object(self.content, 'request', side_effect=[rebuilt, listed('songs', [])]) as browse, patch.object(
                self.content, 'xbmcgui', Mock()):
            self.assertEqual(self.content.open_item(spec['content'], spec['action']), 'No associated media in this library.')
        self.assertEqual(browse.call_args.args[0], 'AudioLibrary.GetSongs')
        self.assertEqual(browse.call_args.args[1]['filter'], {'artistid': 52})

    def test_artist_without_mbid_needs_one_exact_name_and_complete_result(self):
        artist = {**ARTIST, 'musicbrainzartistid': ['']}
        with patch.object(self.content, 'request', return_value=listed('artists', [artist])):
            self.assertEqual(self.content.matched_reference('music-artist', artist),
                             {'kind': 'music-artist', 'title': ARTIST['artist']})
        for response in [listed('artists', []), listed('artists', [artist, {**artist, 'artistid': 7}]),
                         listed('artists', [artist], 17), listed('artists', [{**artist, 'artistid': 7}]),
                         listed('artists', [{**artist, 'artist': 'ALI & CO.'}]),
                         listed('artists', [{**artist, 'musicbrainzartistid': [MBID, MBID]}])]:
            with self.subTest(response=response), patch.object(self.content, 'request', return_value=response):
                self.assertIsNone(self.content.matched_reference('music-artist', artist))
        for ids in ([], [''], ['cb60eea1-f118-4191-8415-c569aba9d9d0']):
            with patch.object(self.content, 'request', return_value=listed('artists', [{**ARTIST, 'musicbrainzartistid': ids}])):
                self.assertIsNone(self.content.matched_reference('music-artist', ARTIST))

    def test_reject_artist_from_foreign_window_folder_or_stale_tag(self):
        item = artist_item()
        with patch.object(self.source, 'request') as rpc:
            for folder, plugin in [('musicdb://artists/', 'plugin.example'), ('plugin://example/', ''),
                                   ('favourites://', ''), ('pvr://recordings/', ''), ('special://musicplaylists/', ''),
                                   ('musicdb://artists/6/', '')]:
                with self.assertRaises(adding.AddError):
                    self.source.from_listitem(item, folder, plugin)
            for path in ('musicdb://artists/5/', 'plugin://example/6', 'musicdb://artists/6/?artistid=5'):
                item.getPath.return_value = path
                with self.assertRaises(adding.AddError):
                    self.source.from_listitem(item, 'musicdb://artists/', '')
            rpc.assert_not_called()

            item = artist_item()
            item.getMusicInfoTag().getMusicBrainzArtistID.return_value = []
            rpc.return_value = {'artistdetails': ARTIST}
            with self.assertRaises(adding.AddError):
                self.source.from_listitem(item, 'musicdb://artists/', '')
        native = import_module('add_to_tessera')
        with patch.object(native, 'xbmc', Mock(getInfoLabel=lambda _: 'musicdb://artists/',
                                              getCondVisibility=lambda _: False)), patch.object(
                native, '_run', lambda choose: choose(None)), patch.object(self.source, 'request') as rpc:
            with self.assertRaises(adding.AddError):
                native.add_context()
            rpc.assert_not_called()

    def test_renamed_artist_mbid_requires_one_match_in_a_complete_bounded_catalog(self):
        ref = {'kind': 'music-artist', 'title': ARTIST['artist'], 'unique': {'musicbrainzartistid': MBID}}
        renamed = {**ARTIST, 'artist': 'Ali Ensemble', 'label': 'Ali Ensemble', 'artistid': 72}
        for rows, total, expected in [([renamed], 1, renamed), ([renamed], 501, None),
                                      ([renamed, {**renamed, 'artistid': 73}], 2, None)]:
            responses = [listed('artists', []), listed('artists', rows, total)]
            with self.subTest(total=total), patch.object(self.content, 'request', side_effect=responses):
                self.assertEqual(self.content._artist_row(ref, fresh=True), expected)

    def test_specials_reference_and_browse_survive_both_ids_changing(self):
        item = season_item()
        with patch.object(self.source, 'request', side_effect=[{'seasondetails': SPECIALS}, {'tvshowdetails': SHOW}]):
            kind, row = self.source.from_listitem(item, 'videodb://tvshows/titles/7/', '')
        self.assertEqual(kind, 'season')
        with patch.object(self.content, 'request', side_effect=[listed('tvshows', [SHOW]), listed('seasons', [SPECIALS])]):
            (_, ref), = self.source.choices((kind, row))
        self.assertEqual(ref, {'kind': 'season', 'title': 'Meridian', 'year': 2021, 'season': 0, 'unique': {'tvdb': '742'}})
        self.assertFalse(adding.same_content(ref, {**ref, 'season': 1}))
        episode = {'title': 'Prelude', 'season': 0, 'episode': 1, 'tvshowid': 70, 'episodeid': 13}
        replies = [listed('tvshows', [{**SHOW, 'tvshowid': 70}, {**SHOW, 'uniqueid': {'tvdb': '743'}}]),
                   listed('seasons', [{**SPECIALS, 'tvshowid': 70, 'seasonid': 480}]),
                   listed('episodes', [episode, {**episode, 'tvshowid': 7}, {**episode, 'season': 1}])]
        with patch.object(self.content, 'request', side_effect=replies) as rpc, patch.object(self.content, '_browse') as browse:
            self.content.open_item(ref, 'browse')
        self.assertEqual(rpc.call_args.args[0], 'VideoLibrary.GetEpisodes')
        self.assertEqual((rpc.call_args.args[1]['tvshowid'], rpc.call_args.args[1]['season']), (70, 0))
        browse.assert_called_once_with('Meridian · Specials', [('episode', episode)])

    def test_season_rejects_aggregate_or_cross_show_item_and_info_route(self):
        item = season_item()
        with patch.object(self.source, 'request', return_value={'seasondetails': SPECIALS}) as rpc:
            item.getVideoInfoTag().getSeason.return_value = -1
            with self.assertRaises(adding.AddError):
                self.source.from_listitem(item, 'videodb://tvshows/titles/7/', '')
            rpc.assert_not_called()
            item.getVideoInfoTag().getSeason.return_value = 0
            for path in ('videodb://tvshows/titles/70/0/', 'videodb://tvshows/titles/7/0/?tvshowid=70'):
                item.getPath.return_value = path
                with self.assertRaises(adding.AddError):
                    self.source.from_listitem(item, 'videodb://tvshows/titles/7/', '')
            labels = {'ListItem.DBType': 'season', 'ListItem.DBID': '48', 'Container.FolderPath': 'videodb://tvshows/titles/7/'}
            with self.assertRaises(adding.AddError):
                self.source.from_info(lambda key: labels.get(key, ''))

    def test_season_never_browses_if_parent_or_season_is_missing_or_ambiguous(self):
        ref = {'kind': 'season', 'title': 'Meridian', 'year': 2021, 'season': 0}
        for responses in [[listed('tvshows', [SHOW, {**SHOW, 'tvshowid': 70}])],
                          [listed('tvshows', [SHOW], 18)], [listed('tvshows', [])],
                          [listed('tvshows', [SHOW]), listed('seasons', [])],
                          [listed('tvshows', [SHOW]), listed('seasons', [SPECIALS, {**SPECIALS, 'seasonid': 49}])]]:
            with self.subTest(responses=responses), patch.object(self.content, 'request', side_effect=responses):
                self.assertIn('missing', self.content.open_item(ref, 'browse'))

    def test_context_menu_only_advertises_storable_folder_refs(self):
        items = ET.parse(ADDON / 'addon.xml').findall('.//extension[@point="kodi.context.item"]/menu/item')
        visibility = ' '.join(i.findtext('visible') for i in items)
        self.assertIn('String.IsEqual(ListItem.DBType,artist)', visibility)
        ref = {'kind': 'season', 'title': 'Meridian', 'season': 0, 'year': 2021}
        self.assertIn('String.IsEqual(ListItem.DBType,season)', visibility)
        book = adding.preview_add(EMPTY, 'home', ref).book
        self.assertEqual(canvasstore.decode(canvasstore.encode(book)), book)

    def test_large_audio_catalog_uses_the_rule_for_each_native_media_type(self):
        for kind, rule in [('album', 'album'), ('song', 'title')]:
            row = {'title': 'Small Hours', 'displayartist': 'Quartet', kind+'id': 600, 'year': 2019}
            if kind == 'song':
                row['album'] = 'Sessions'
            outside = [{**row, 'title': 'Other', kind+'id': i+1} for i in range(self.content.LIMIT)]
            with self.subTest(kind=kind), patch.object(self.content, '_rows', return_value=outside), patch.object(
                    self.content, 'request', return_value=listed(kind+'s', [row])) as rpc:
                self.content._title_rows.cache_clear()
                ref = self.content.matched_reference(kind, row)
                self.assertEqual((ref['kind'], ref['artist']), (kind, 'Quartet'))
                params = rpc.call_args.args[1]
                self.assertEqual(params['filter'], {'field': rule, 'operator': 'is', 'value': row['title']})
                self.assertIs(params['includesingles'], True)
                self.content._title_rows.cache_clear()
                rpc.return_value = listed(kind+'s', [row, {**row, kind+'id': 601}])
                self.assertIsNone(self.content.matched_reference(kind, row))
        self.content._title_rows.cache_clear()

    def test_set_context_and_information_prove_same_set_without_treating_movies_as_cast(self):
        tag = Mock(getMediaType=lambda: 'set', getTitle=lambda: 'Series of Films', getDbId=lambda: 4)
        item = Mock(getVideoInfoTag=lambda: tag, getPath=lambda: 'videodb://movies/sets/4/')
        labels = {'ListItem.DBType': 'set', 'ListItem.DBID': '4', 'ListItem.Title': tag.getTitle(),
                  'Container.FolderPath': 'videodb://movies/sets/'}
        row = {'setid': 4, 'title': tag.getTitle(), 'movies': [{'title': 'First film'}]}
        with patch.object(self.source, 'request', return_value={'setdetails': row}) as rpc:
            source = self.source.from_listitem(item, labels['Container.FolderPath'], '')
            self.assertEqual(source, self.source.from_info(lambda key: labels.get(key, '')))
            self.assertEqual(rpc.call_args.args[1]['movies'], {'limits': {'end': 1}})
        (_, ref), = self.source.choices(source)
        self.assertEqual(ref, {'kind': 'set', 'name': 'Series of Films'})
        with self.assertRaises(adding.AddError):
            self.source.selected_actor(source, 'First film')

    def test_bounded_genre_page_contains_only_reconstructible_members(self):
        movie = {'movieid': 3, 'title': 'One', 'genre': ['Drama'], 'year': 2000}
        rows = {'movie': [movie, {**movie, 'movieid': 4, 'title': 'Two', 'genre': ['Comedy']}],
                'tvshow': [{**SHOW, 'genre': ['Drama']}]}
        root = {'kind': 'genre', 'name': 'Drama'}
        with patch.object(self.content, '_rows', side_effect=rows.__getitem__):
            page = adding.preview_generated(EMPTY, 'Drama', root, self.content.page_members(root)).book.pages[-1]
        self.assertEqual([s['content'].get('title') for s in page.specs.values()], [None, 'One', 'Meridian'])
