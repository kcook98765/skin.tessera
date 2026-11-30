"""Smart-playlist contract using only synthetic profiles and result-only RPC fakes."""

import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'script.tessera.layout'))
from resources.lib import content, playlist_source as source


YEAR = '<rule field="year" operator="is"><value>2012</value></rule>'
GENRE = '<rule field="genre" operator="is"><value>Comédie</value></rule>'
TITLE = '<rule field="title" operator="is"><value>Rock &amp; Roll</value></rule>'


def xsp(children=YEAR):
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>\n'
            '<smartplaylist type="movies">' + children + '</smartplaylist>').encode()


class PlatformTests(unittest.TestCase):
    def test_no_path_based_fallback_if_safe_open_is_unavailable(self):
        request = Mock()
        with patch.object(source, '_CAN_READ', False), patch.object(source.os, 'open') as opened:
            self.assertEqual(source.discover(Path('/synthetic')), ())
            self.assertEqual(source.load_cards(request, Path('/synthetic'), 'films.xsp'), ())
            opened.assert_not_called()
        request.assert_not_called()


@unittest.skipUnless(source._CAN_READ, 'descriptor-relative no-follow opens required')
class PlaylistTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(temp.cleanup)
        self.profile = Path(temp.name) / 'profile'
        self.video = self.profile / 'playlists' / 'video'
        self.video.mkdir(parents=True)
        self.path = self.video / 'Films.xsp'
        self.ref = {'kind': 'smart-playlist', 'leaf': self.path.name}
        self.rpc = Mock(return_value={'movies': []})

    def snapshot(self):
        return source.snapshot(self.rpc, self.profile, self.ref)

    def test_foreground_choices_and_single_filtered_snapshot(self):
        self.path.write_bytes(b'\xef\xbb\xbf' + xsp('<name>[B] Cinéma</name><match>all</match>' + YEAR + GENRE))
        (self.video / 'Alpha.XSP').write_bytes(xsp(TITLE))
        (self.video / 'failed.xsp').write_bytes(xsp('<rule/>'))
        (self.video / 'queue.m3u').write_bytes(b'#EXTM3U')
        (self.video / 'nested').mkdir()
        (self.video / 'nested' / 'child.xsp').write_bytes(xsp())
        self.assertEqual(source.discover(self.profile), (
            source.SourceCard('(B) Cinéma', '2 movie rules', '', self.ref),
            source.SourceCard('Alpha', '1 movie rule', '', {'kind': 'smart-playlist', 'leaf': 'Alpha.XSP'}),
        ))

        self.rpc.return_value = {'movies': [
            {'movieid': 9, 'title': '[B] Film', 'year': 2012, 'art': {
                'poster': 'image://https%3A%2F%2Fexample.invalid%2Fposter/', 'thumb': '/covers/local.jpg'}},
            {'movieid': 5, 'title': '[B] Film', 'art': {'poster': 'plugin://remote/art'}},
            {'movieid': 9, 'title': 'Duplicate'}, {'movieid': True, 'title': 'Bad ID'},
            {'movieid': 1 << 32, 'title': 'Oversized ID'}, {'movieid': 1, 'file': '/not/a/title'}, None,
        ]}
        with patch.object(source.os, 'scandir', side_effect=AssertionError('snapshot rediscovered')):
            title, detail, cards = self.snapshot()
        self.rpc.assert_called_once_with('VideoLibrary.GetMovies', {
            'filter': {'and': [{'field': 'year', 'operator': 'is', 'value': '2012'},
                               {'field': 'genre', 'operator': 'is', 'value': 'Comédie'}]},
            'properties': ['title', 'year', 'art'], 'limits': {'start': 0, 'end': content.WINDOW},
            'sort': {'method': 'title', 'order': 'ascending'},
        })
        self.assertEqual((title, detail), ('(B) Cinéma', '2 movies shown'))
        self.assertEqual(cards, (content.Media('movie', 5, '(B) Film', '', '', '', 0.0),
                                 content.Media('movie', 9, '(B) Film', '/covers/local.jpg', '2012', '', 0.0)))
        self.assertEqual(cards[1].reference, {'movieid': 9})

    def test_selection_rereads_edited_leaf_and_distinguishes_empty_from_unavailable(self):
        self.path.write_bytes(xsp())
        (choice,) = source.discover(self.profile)
        self.assertEqual(choice.reference, self.ref)
        self.path.write_bytes(xsp('<name>Revised</name><match>any</match>' + TITLE + GENRE))
        self.assertEqual(self.snapshot(), ('Revised', '0 movies shown', ()))
        self.assertEqual(self.rpc.call_args.args[1]['filter'], {'or': [
            {'field': 'title', 'operator': 'is', 'value': 'Rock & Roll'},
            {'field': 'genre', 'operator': 'is', 'value': 'Comédie'}]})
        self.path.write_bytes(xsp(YEAR))
        self.rpc.return_value = None
        self.rpc.reset_mock()
        self.assertEqual(self.snapshot(), ('Films', 'Library unavailable', ()))
        self.assertEqual(self.rpc.call_count, 1)  # Never retry with a broader query.
        self.assertEqual(self.rpc.call_args.args[1]['filter'], {'field': 'year', 'operator': 'is', 'value': '2012'})
        self.rpc.return_value = {'limits': {'start': 0, 'end': 0, 'total': 0}}
        self.assertEqual(self.snapshot().detail, '0 movies shown')
        self.rpc.reset_mock()
        self.path.write_bytes(b'')
        self.assertEqual(self.snapshot(), ('Films', 'Playlist unavailable', ()))
        self.path.unlink()
        self.assertEqual(self.snapshot().cards, ())
        self.rpc.assert_not_called()

    def test_reject_entire_unsupported_or_malformed_definition_before_rpc(self):
        valid = xsp()
        cases = [valid.replace(b'movies', b'episodes'), xsp(''), xsp(YEAR * (source.MAX_RULES + 1)),
                 xsp(YEAR + '<order>random</order>'), xsp(YEAR + '<match>none</match>'),
                 xsp(YEAR + '<match>all</match><match>any</match>'), xsp(YEAR + 'junk'),
                 xsp(YEAR + YEAR.replace('year', 'playlist')), xsp(YEAR.replace('2012', '2012.0')),
                 xsp(GENRE.replace('Comédie', '%')), xsp(TITLE.replace('"is"', '"contains"')),
                 xsp(GENRE.replace('</rule>', '<value>Drama</value></rule>')),
                 xsp(TITLE.replace('Rock &amp; Roll', 'x' * 121)), xsp('<and>' + YEAR + '</and>'),
                 valid[:-1], valid.replace(b'2012', b'\xff'), valid.replace(b'2012', b'\x00'),
                 valid.replace(b'UTF-8', b'ISO-8859-1'), valid.decode().encode('utf-16-le'),
                 valid.replace(b'<smartplaylist', b'<!DOCTYPE smartplaylist SYSTEM "unused.dtd"><smartplaylist'),
                 valid.replace(b'<smartplaylist', b'<?other instruction?><smartplaylist'),
                 valid + b' ' * source.MAX_BYTES]
        for data in cases:
            with self.subTest(data=data[:140]):
                self.path.write_bytes(data)
                self.assertEqual(self.snapshot().detail, 'Playlist unavailable')
        self.rpc.assert_not_called()

    def test_only_simple_leaf_inside_pinned_local_profile(self):
        self.path.write_bytes(xsp())
        bad_refs = [None, self.path, str(self.path), '../Films.xsp', 'nested/Films.xsp', r'..\Films.xsp',
                    'smb://host/Films.xsp', 'Films.xsp:stream', 'queue.m3u', '.hidden.xsp',
                    {'leaf': 'Films.xsp'}, {**self.ref, 'path': str(self.path)}, {**self.ref, 'kind': 'movie'}]
        for ref in bad_refs:
            with self.subTest(ref=ref):
                self.assertEqual(source.load_cards(self.rpc, self.profile, ref), ())
        for profile in (Path('relative'), 'special://profile', '//server/share', self.profile / '..' / 'profile'):
            self.assertEqual(source.discover(profile), ())
            self.assertEqual(source.load_cards(self.rpc, profile, self.path.name), ())
        alias = self.profile.parent / 'alias'
        alias.symlink_to(self.profile, target_is_directory=True)
        self.assertEqual(source.load_cards(self.rpc, alias, self.ref), ())
        for directory in (self.video, self.video.parent):
            moved = directory.with_name('original')
            directory.rename(moved)
            directory.symlink_to(moved, target_is_directory=True)
            self.assertEqual(source.discover(self.profile), ())
            self.assertEqual(self.snapshot().cards, ())
            directory.unlink()
            moved.rename(directory)
        outside = self.profile.parent / 'outside.xsp'
        self.path.rename(outside)
        self.path.symlink_to(outside)
        self.assertEqual(self.snapshot().cards, ())
        self.path.unlink()
        os.link(outside, self.path)
        self.assertEqual(self.snapshot().cards, ())
        self.path.unlink()
        os.mkfifo(self.path)
        self.assertEqual(self.snapshot().cards, ())
        self.rpc.assert_not_called()

    def test_picker_and_result_window_have_independent_bounds(self):
        self.path.write_bytes(xsp())
        for n in range(source.MAX_ENTRIES):
            (self.video / str(n)).touch()
        self.assertEqual(source.discover(self.profile), ())
        self.rpc.return_value = {'movies': [{'movieid': n + 1, 'title': f'Movie {n}'}
                                            for n in range(content.WINDOW + 1)]}
        cards = source.load_cards(self.rpc, self.profile, self.path.name)
        self.assertEqual({m.identity for m in cards}, set(range(1, content.WINDOW + 1)))
        self.assertEqual(self.rpc.call_count, 1)


if __name__ == '__main__':
    unittest.main()
