"""Provider identity, metadata handling and resource validation without Kodi."""
from importlib import import_module
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'script.tessera.layout'))


class CanvasContentTests(unittest.TestCase):
    def setUp(self):
        modules = patch.dict(sys.modules, xbmc=SimpleNamespace(), xbmcgui=SimpleNamespace(),
                             xbmcvfs=SimpleNamespace())
        modules.start()
        self.addCleanup(modules.stop)
        self.content = import_module('resources.lib.canvas_content')
        self.art = import_module('resources.lib.resource_art')

    def test_identity_survives_redescription_and_database_rebuild(self):
        ref = {'kind': 'movie', 'title': 'Old label', 'year': 2024, 'unique': {'mosaic': 'test-1'}}
        other = {'movieid': 5, 'title': 'Old label', 'year': 2024, 'uniqueid': {'mosaic': 'test-2'}}
        match = {'movieid': 123, 'title': 'Corrected label', 'year': 2023, 'uniqueid': {'mosaic': 'test-1'}}
        self.assertIs(self.content.resolve(ref, [other, match]), match)
        self.assertIsNone(self.content.resolve(ref, [other]))
        self.assertIsNone(self.content.resolve(ref, [match, {**match, 'movieid': 124}]))

    def test_metadata_fallback_requires_unambiguous_media(self):
        ref = {'kind': 'episode', 'title': 'Pilot', 'show': 'Example', 'season': 1, 'episode': 1}
        row = {'title': 'Pilot', 'showtitle': 'Example', 'season': 1, 'episode': 1}
        self.assertEqual(self.content.resolve(ref, [row, {**row, 'showtitle': 'Other'}]), row)
        self.assertIsNone(self.content.resolve(ref, [row, row.copy()]))
        art = self.content._view('episode', {'title': 'Pilot', 'season': None, 'art': {'fanart': []}})
        self.assertEqual(art.detail, '')
        self.assertEqual(art.fanart, '')

    def test_series_reference_does_not_depend_on_episode_count(self):
        show = {'title': 'Example', 'year': 2024, 'episode': 3,
                'uniqueid': {'unknown-private-provider': 'private-ref'}}
        ref = self.content._reference('tvshow', show)
        self.assertEqual(ref, {'kind': 'tvshow', 'title': 'Example', 'year': 2024})
        legacy_ref = {**ref, 'episode': 3}
        updated = {**show, 'episode': 5}
        self.assertIs(self.content.resolve(legacy_ref, [updated]), updated)

    def test_next_episode_is_later_than_last_viewed_episode(self):
        rows = [{'title': 'Earlier', 'showtitle': 'Example', 'season': 1, 'episode': 1},
                {'title': 'Last', 'showtitle': 'Example', 'season': 1, 'episode': 2, 'playcount': 1},
                {'title': 'Next', 'showtitle': 'Example', 'season': 1, 'episode': 3}]
        self.assertIs(self.content._next_episode(rows), rows[2])

    def test_playback_uses_current_native_id_and_requested_resume(self):
        ref = {'kind': 'movie', 'title': 'Example', 'year': 2024}
        row = {'title': 'Example', 'year': 2024, 'movieid': 700}
        with patch.object(self.content, '_rows', return_value=[row]), patch.object(
                self.content, 'request', return_value='OK') as request:
            self.assertEqual(self.content.open_item(ref, 'resume'), '')
            request.assert_called_once_with('Player.Open', {'item': {'movieid': 700}, 'options': {'resume': True}})

    def test_optional_progress_describes_native_resume_and_watched_counts(self):
        movie = self.content._view('movie', {'title': 'Studio', 'resume': {'position': 6, 'total': 12}})
        self.assertEqual((movie.progress, movie.status), (50, 'in-progress'))
        show = self.content._view('tvshow', {'title': 'Show', 'episode': 4, 'watchedepisodes': 4})
        self.assertEqual((show.progress, show.status), (100, 'watched'))
        missing = self.content._view('movie', {'title': 'No data'})
        self.assertEqual((missing.progress, missing.status), (None, ''))

    def test_resource_picker_preserves_spaces_and_rejects_traversal(self):
        addon = 'resource.images.skinbackgrounds.titanium'
        prefix = f'resource://{addon}/'
        request = Mock(return_value={'addons': [{'addonid': addon, 'name': 'Titanium'}]})
        vfs = SimpleNamespace(listdir=lambda path: ([], ['hover_my radio.jpg', 'notes.txt', '../outside.png']))
        with patch.object(self.art, 'request', request), patch.object(self.art, 'xbmcvfs', vfs):
            self.assertEqual(self.art.choices(), [('Titanium · hover_my radio.jpg', prefix + 'hover_my radio.jpg')])
        self.assertTrue(self.art.valid(prefix + 'hover_my radio.jpg'))
        self.assertFalse(self.art.valid(prefix + '../outside.png'))
        self.assertFalse(self.art.valid(prefix + 'unsupported.webp'))
