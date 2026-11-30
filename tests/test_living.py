"""Living library reads and frame/selection lifetimes, without Kodi or sleeps."""

from dataclasses import FrozenInstanceError, replace
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'script.tessera.layout'))
from resources.lib import content, living


class LibraryTests(unittest.TestCase):
    def test_random_movie_filter_and_order_are_applied_before_final_cap(self):
        for field, value in (('genre', 'Science Fiction'), ('actor', 'Example Actor')):
            with self.subTest(field=field):
                # A server returning too many rows doesn't expand the local window.
                rows = [{'movieid': n, 'title': f'Movie {n}'} for n in range(1, 101)]
                request = Mock(return_value={'movies': rows})
                cards = living.load_cards(request, 'random-movie', order=reversed, **{field: value})
                method, params = request.call_args.args
                self.assertEqual(request.call_count, 1)
                self.assertEqual(method, 'VideoLibrary.GetMovies')
                self.assertEqual(params['limits'], {'start': 0, 'end': content.WINDOW})
                self.assertEqual(params['filter'], {'field': field, 'operator': 'is', 'value': value})
                self.assertEqual(params['sort']['method'], 'random')
                self.assertEqual([card.identity for card in cards],
                                 list(range(content.WINDOW, content.WINDOW - content.LIMIT, -1)))

    def test_filters_fail_closed_and_unsupported_sources_do_not_query(self):
        request = Mock(return_value=None)
        for source, kwargs in [('random-movie', {'genre': 'Drama', 'actor': 'A'}),
                               ('random-movie', {'actor': ' '}), ('random-movie', {'genre': 'x' * 121}),
                               ('recently-added', {'genre': 'Drama'}), ('weather', {}), ('clock', {})]:
            with self.subTest(source=source, kwargs=kwargs):
                self.assertEqual(living.load_cards(request, source, **kwargs), ())
        request.assert_not_called()
        self.assertEqual(living.load_cards(request, 'random-movie', genre='Drama'), ())
        self.assertEqual(request.call_count, 1)  # No broader retry on filter rejection.

    def test_random_show_deduplicates_and_tolerates_missing_metadata(self):
        request = Mock(return_value={'tvshows': [None, {'tvshowid': True, 'title': 'Invalid'},
            {'tvshowid': 2, 'title': '[B]Series', 'art': {'poster': []}},
            {'tvshowid': 2, 'title': 'Duplicate'}, {'tvshowid': 3, 'title': '  '}]})
        (show,) = living.load_cards(request, 'random-show')
        self.assertEqual(request.call_args.args[0], 'VideoLibrary.GetTVShows')
        self.assertEqual((show.title, show.artwork, show.reference), ('(B)Series', '', {'tvshowid': 2}))

    def test_recent_sources_rank_separately_or_merge_into_one_snapshot(self):
        movie = {'movieid': 7, 'title': 'Movie', 'year': 2024, 'dateadded': '2025-09-01'}
        episode = {'episodeid': 7, 'title': 'Pilot', 'showtitle': 'Series', 'season': 1,
                   'episode': 1, 'dateadded': '2026-02-01', 'art': {'tvshow.poster': 'image://cover'}}
        calls = []

        def request(method, params):
            calls.append(method)
            self.assertEqual(params['limits']['end'], content.WINDOW)
            self.assertEqual(params['sort'], {'method': 'dateadded', 'order': 'descending'})
            if method == 'VideoLibrary.GetMovies':
                return {'movies': [movie, movie.copy()]}
            self.assertEqual(method, 'VideoLibrary.GetEpisodes')
            return {'episodes': [episode]}

        (film,) = living.load_cards(request, 'recently-added-movies')
        self.assertEqual(calls, ['VideoLibrary.GetMovies'])
        (pilot,) = living.load_cards(request, 'recently-added-episodes')
        self.assertEqual(calls[1:], ['VideoLibrary.GetEpisodes'])
        self.assertEqual(pilot.detail, 'Series · S01 E01')
        self.assertEqual(film.artwork, '')
        cards = living.load_cards(request, 'recently-added')
        self.assertEqual(cards, (pilot, film))  # Distinct media types with the same numeric DB ID.
        episode['art']['tvshow.poster'] = 'replacement'
        cards[0].reference['episodeid'] = 99
        self.assertEqual((cards[0].artwork, cards[0].reference), ('image://cover', {'episodeid': 7}))
        with self.assertRaises(FrozenInstanceError):
            cards[0].title = 'replacement'

    def test_continue_watching_keeps_resume_and_partial_results_on_refused_filter(self):
        request = Mock(side_effect=[None, {'movies': [
            {'movieid': 4, 'title': 'Unstarted'},
            {'movieid': 5, 'title': 'Started', 'resume': {'position': 48.5}}]}, {'episodes': None}])
        (card,) = living.load_cards(request, 'continue-watching')
        self.assertEqual((card.reference, card.resume), ({'movieid': 5}, 48.5))
        self.assertEqual(request.call_count, 3)
        self.assertTrue(all(call.args[1]['limits']['end'] == content.WINDOW
                            for call in request.call_args_list))


class TileStateTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b = (content.Media('movie', n, 'Namesake', '', '', '', 0.0) for n in (1, 2))

    def test_due_focused_editing_or_modal_tile_retains_exact_select_target(self):
        load = Mock(return_value=(self.a, self.b))
        clock = Mock(return_value=0)
        first = living.initialize(load, clock=clock)
        self.assertIs(first.displayed, first.cards[0])  # Available at the very first draw.
        clock.return_value = 59
        self.assertIs(living.refresh(first, load, clock=clock), first)
        clock.return_value = 5000
        for guard in ('focused', 'editing', 'modal'):
            self.assertIs(living.refresh(first, load, clock=clock, **{guard: True}), first)
            self.assertEqual(first.displayed.reference, {'movieid': 1})
        load.assert_called_once_with()
        second = living.refresh(first, load, clock=clock)
        self.assertEqual(load.call_count, 2)  # Only one refresh after many missed periods.
        self.assertEqual(second.next_refresh, 5060)
        self.assertIs(second.displayed, self.b)
        self.assertEqual(second.displayed.reference, {'movieid': 2})
        self.assertIs(living.refresh(second, load, clock=clock), second)
        self.assertIs(first.displayed, self.a)

    def test_stable_ids_rotate_even_if_metadata_changes_and_new_head_is_preferred(self):
        state = living.initialize(lambda: (self.a, self.b), clock=lambda: 0)
        updated = replace(self.b, artwork='new poster')
        state = living.refresh(state, lambda: (self.a, updated), clock=lambda: 60)
        self.assertIs(state.displayed, updated)
        state = living.refresh(state, lambda: (self.a, updated), clock=lambda: 120)
        self.assertIs(state.displayed, self.a)
        new = replace(self.a, identity=3)
        state = living.refresh(state, lambda: (new, updated), clock=lambda: 180)
        self.assertIs(state.displayed, new)

    def test_empty_library_retries_at_deadline_and_removed_cards_stop_activating(self):
        load = Mock(side_effect=[(), (self.a,), ()])
        empty = living.initialize(load, clock=lambda: 10, interval=30)
        self.assertIsNone(empty.displayed)
        self.assertIs(living.refresh(empty, load, clock=lambda: 39), empty)
        available = living.refresh(empty, load, clock=lambda: 40, interval=30)
        self.assertIs(available.displayed, self.a)
        empty_again = living.refresh(available, load, clock=lambda: 70)
        self.assertEqual(empty_again.cards, ())
        self.assertIsNone(empty_again.displayed)
        self.assertEqual(available.cards, (self.a,))  # A previously opened collection stays intact.

    def test_snapshot_does_not_consume_past_limit_or_alias_loader_list(self):
        members = [replace(self.a, identity=n + 1) for n in range(content.LIMIT)]

        def load():
            yield from members
            self.fail('Consumed past the snapshot limit')

        state = living.initialize(load)
        self.assertEqual(state.cards, tuple(members))
        members.clear()
        self.assertEqual(state.cards[-1].reference, {'movieid': content.LIMIT})

    def test_refresh_period_is_clamped_or_defaulted(self):
        for supplied, expected in ((0, 15), (-5, 15), (86_400, 3600), (45.5, 45.5),
                                   (float('nan'), 60), (float('inf'), 60), (True, 60), ('60', 60)):
            with self.subTest(interval=supplied):
                state = living.initialize(lambda: (), clock=lambda: 100, interval=supplied)
                self.assertEqual(state.next_refresh, 100 + expected)


if __name__ == '__main__':
    unittest.main()
