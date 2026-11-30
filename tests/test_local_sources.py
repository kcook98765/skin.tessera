"""Exercise the Omega result-only adapter without importing or invoking Kodi."""

import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'script.tessera.layout'))
from resources.lib import local_sources as sources


FAVOURITES = call('Favourites.GetFavourites', {'properties': ['window', 'windowparameter', 'path']})
ADDONS = call('Addons.GetAddons', {
    'type': 'xbmc.python.pluginsource', 'content': 'video', 'installed': True, 'enabled': True,
    'properties': ['name', 'installed', 'enabled'], 'limits': {'start': 0, 'end': 100},
})
ROOT = 'plugin://plugin.video.fixture/'
DIRECTORY = call('Files.GetDirectory', {'directory': ROOT, 'media': 'files', 'limits': {'start': 0, 'end': 100}})
ADDON = {'addonid': 'plugin.video.fixture', 'type': 'xbmc.python.pluginsource',
         'name': 'Fixture Video', 'enabled': True, 'installed': True}
CATALOG = {'file': ROOT + 'catalog/', 'label': 'Fixture Catalog', 'filetype': 'directory'}
MOVIES = {'type': 'window', 'title': 'Movies', 'window': 'videos', 'windowparameter': 'videodb://movies/titles/'}


def result(key, *rows):
    return {key: list(rows), 'limits': {'start': 0, 'end': len(rows), 'total': len(rows)}}


class FavouriteTests(unittest.TestCase):
    def test_exact_window_dispatch_and_static_card(self):
        request = Mock(side_effect=[result('favourites', MOVIES), result('favourites', MOVIES), 'OK'])
        (selection,) = sources.list_favourites(request)
        digest = hashlib.sha256(b'window\0Movies\0videos\0videodb://movies/titles/').hexdigest()
        self.assertEqual(selection, ('Movies', {'kind': 'favourite', 'title': 'Movies', 'digest': digest}))
        self.assertEqual(sources.describe(selection.reference),
                         ('Movies', 'Kodi favourite', 'tessera-favourites.png', selection.reference))
        with self.assertRaises(TypeError):
            selection.reference['title'] = 'Changed'
        self.assertEqual(request.call_args_list, [FAVOURITES])
        self.assertEqual(sources.activate(request, dict(selection.reference)), '')
        self.assertEqual(request.call_args_list, [FAVOURITES, FAVOURITES,
                         call('GUI.ActivateWindow', {'window': 'videos', 'parameters': ['videodb://movies/titles/']})])

    def test_parameterless_window_and_negative_ack(self):
        row = {**MOVIES, 'window': 'settings', 'windowparameter': ''}
        request = Mock(side_effect=[result('favourites', row), result('favourites', row), None])
        (selection,) = sources.list_favourites(request)
        self.assertIn('could not open', sources.activate(request, selection.reference))
        self.assertEqual(request.call_args_list, [FAVOURITES, FAVOURITES,
                                                 call('GUI.ActivateWindow', {'window': 'settings'})])

    def test_missing_changed_ambiguous_and_oversized_never_retarget(self):
        original = result('favourites', MOVIES)
        (selection,) = sources.list_favourites(Mock(return_value=original))
        for response in (None, result('favourites'), result('favourites', {**MOVIES, 'title': 'Renamed'}),
                         result('favourites', {**MOVIES, 'windowparameter': 'videodb://movies/genres/'}),
                         result('favourites', MOVIES, MOVIES),
                         result('favourites', MOVIES, *([None] * sources.ROW_LIMIT)),
                         {**original, 'limits': {'start': 0, 'end': 1, 'total': 2}}):
            with self.subTest(response=response):
                request = Mock(return_value=response)
                self.assertIn('could not be verified', sources.activate(request, selection.reference))
                self.assertEqual(request.call_args_list, [FAVOURITES])

    def test_unsafe_typed_rows_and_imported_refs(self):
        nodes = ('RunScript(script.example)', 'videodb://movies/../titles/', 'videodb://movies/titles/?x=1',
                 'favourites://anything/', ROOT, 'smb://user:secret@host/share/', None, [])
        media = ('C:/media/a.mp4', '//host/media/a.mp4', 'file:///media/a.mp4', 'smb://host/a.mp4',
                 'script://a.mp4', 'favourites://a.mp4', '/media/../a.mp4', '/media/%2e%2e/a.mp4',
                 '/media/a.mp4?b=.mp4', '/media/a#b.mp4', '/media/b\n.mp4', '/media/air.strm',
                 '/media/list.m3u', '/media/name@host/a.mp4', '/media/directory.mp4/')
        rows = [{**MOVIES, 'windowparameter': value} for value in nodes]
        rows += [{'type': 'media', 'title': 'Media', 'path': path} for path in media]
        rows += [{**MOVIES, 'type': 'script'}, {**MOVIES, 'window': 'RunScript'},
                 {**MOVIES, 'title': 'Authorization: Bearer secret'}, {**MOVIES, 'title': '/media/a.mp4'},
                 {**MOVIES, 'title': 'A' * (sources.TITLE_LIMIT + 1)}]
        self.assertEqual(sources.list_favourites(Mock(return_value=result('favourites', *rows))), ())
        request = Mock()
        ref = {'kind': 'favourite', 'title': 'Movies', 'digest': 'a' * 64}
        for invalid in ({**ref, 'digest': 'A' * 64}, {**ref, 'path': '/media/a.mp4'},
                        {**ref, 'title': 'RunScript(x)'}, {**ref, 'title': '[B]Movies'},
                        {**ref, 'windowparameter': '../../movies'}):
            self.assertIsNone(sources.describe(invalid))
            self.assertIn('invalid', sources.activate(request, invalid))
        request.assert_not_called()

    def test_media_uses_only_fresh_exact_path_on_select(self):
        path = '/media/Local Film.MKV'
        row = {'type': 'media', 'title': 'Local Film', 'path': path}
        data = result('favourites', row)
        request = Mock(side_effect=[data, data, 'OK', result('favourites', {**row, 'path': '/other/Local Film.MKV'})])
        with patch.object(sources, '_regular_local_file', return_value=True) as local:
            (selection,) = sources.list_favourites(request)
            card = sources.describe(selection.reference)
            self.assertEqual(set(card.reference), {'kind', 'title', 'digest'})
            self.assertNotIn(path, repr(card))
            local.assert_not_called()
            self.assertEqual(sources.activate(request, selection.reference), '')
            self.assertIn('changed', sources.activate(request, selection.reference))
            local.assert_called_once_with(path)
        self.assertEqual(request.call_args_list, [FAVOURITES, FAVOURITES,
                         call('Player.Open', {'item': {'file': path}}), FAVOURITES])

    @unittest.skipUnless(sys.platform.startswith('linux'), 'exercise POSIX no-follow descriptor checks on Linux')
    def test_media_missing_symlinked_or_nonregular_is_not_dispatched(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            real = root / 'real'
            real.mkdir()
            file = real / 'song.flac'
            file.touch()
            alias = root / 'alias'
            alias.symlink_to(real, target_is_directory=True)
            link = real / 'link.flac'
            link.symlink_to(file)
            folder = real / 'folder.flac'
            folder.mkdir()
            for path in (file, alias / file.name, link, folder, root / 'missing.flac'):
                with self.subTest(path=path.name):
                    data = result('favourites', {'type': 'media', 'title': 'Song', 'path': str(path)})
                    (selection,) = sources.list_favourites(Mock(return_value=data))
                    request = Mock(side_effect=[data, 'OK'])
                    response = sources.activate(request, selection.reference)
                    if path == file:
                        self.assertEqual(response, '')
                        self.assertEqual(request.call_args_list, [FAVOURITES, call('Player.Open', {'item': {'file': str(path)}})])
                    else:
                        self.assertIn('missing or is not a supported local file', response)
                        self.assertEqual(request.call_args_list, [FAVOURITES])


class VideoAddonTests(unittest.TestCase):
    def test_exact_root_and_explicit_catalog_calls(self):
        addons = result('addons', ADDON)
        files = result('files', CATALOG, {**CATALOG, 'file': ROOT + 'movies/', 'filetype': 'file'},
                       {**CATALOG, 'file': ROOT + 'genres/?action=play'},
                       {**CATALOG, 'file': 'plugin://plugin.video.other/catalog/'})
        request = Mock(side_effect=[addons, addons, 'OK', addons, files, addons, files, 'OK'])
        (root,) = sources.list_video_addons(request)
        self.assertEqual(sources.describe(root.reference).artwork, 'tessera-addons.png')
        self.assertEqual(request.call_args_list, [ADDONS])
        self.assertEqual(sources.activate(request, root.reference), '')
        (folder,) = sources.list_video_directories(request, root.reference)
        self.assertEqual(folder.reference, {'kind': 'video-addon', 'title': 'Fixture Catalog',
                                            'addonid': ADDON['addonid'], 'directory': 'catalog'})
        self.assertEqual(sources.activate(request, folder.reference), '')
        self.assertEqual(request.call_args_list, [ADDONS, ADDONS,
                         call('GUI.ActivateWindow', {'window': 'videos', 'parameters': [ROOT]}),
                         ADDONS, DIRECTORY, ADDONS, DIRECTORY,
                         call('GUI.ActivateWindow', {'window': 'videos', 'parameters': [ROOT + 'catalog/']})])

    def test_addon_must_still_be_an_exact_enabled_installed_video_plugin(self):
        (root,) = sources.list_video_addons(Mock(return_value=result('addons', ADDON)))
        for response in (None, result('addons'), result('addons', {**ADDON, 'enabled': 1}),
                         result('addons', {**ADDON, 'installed': False}),
                         result('addons', {**ADDON, 'type': 'xbmc.python.script'}),
                         result('addons', {**ADDON, 'addonid': 'plugin.video.relocated'})):
            request = Mock(return_value=response)
            self.assertIn('no longer enabled, installed, or verifiable', sources.activate(request, root.reference))
            self.assertEqual(request.call_args_list, [ADDONS])

    def test_invalid_imports_do_not_call_kodi(self):
        request = Mock()
        ref = {'kind': 'video-addon', 'title': 'Fixture Video', 'addonid': ADDON['addonid']}
        for invalid in ({**ref, 'addonid': 'plugin.video.fixture/../other'}, {**ref, 'addonid': ROOT},
                        {**ref, 'directory': '../catalog'}, {**ref, 'directory': 'catalog?mode=play'},
                        {**ref, 'directory': 'RunScript(script.example)'}, {**ref, 'directory': ROOT + 'catalog/'},
                        {**ref, 'directory': 'catalog', 'path': ROOT + 'catalog/'}):
            self.assertIn('invalid', sources.activate(request, invalid))
            self.assertEqual(sources.list_video_directories(request, invalid), ())
        request.assert_not_called()

    def test_folder_relocation_removal_changes_and_incomplete_listing_fail_closed(self):
        ref = {'kind': 'video-addon', 'title': 'Fixture Catalog', 'addonid': ADDON['addonid'], 'directory': 'catalog'}
        for response in (result('files'), result('files', {**CATALOG, 'file': ROOT + 'other/catalog/'}),
                         result('files', {**CATALOG, 'file': 'plugin://plugin.video.relocated/catalog/'}),
                         result('files', {**CATALOG, 'label': 'Renamed'}),
                         result('files', {**CATALOG, 'filetype': 'file'}), result('files', CATALOG, CATALOG),
                         {'files': [CATALOG], 'limits': {'start': 0, 'end': 1, 'total': 101}}):
            with self.subTest(response=response):
                request = Mock(side_effect=[result('addons', ADDON), response])
                self.assertIn('folder changed', sources.activate(request, ref))
                self.assertEqual(request.call_args_list, [ADDONS, DIRECTORY])


if __name__ == '__main__':
    unittest.main()
