"""Exercise bounded Kodi content parsing without importing Kodi."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "script.tessera.layout"))
from resources.lib.content import collection, resume_seconds


class CollectionTests(unittest.TestCase):
    def test_recent_movies_and_episodes_share_a_sorted_bounded_collection(self):
        def fake(method, params):
            self.assertEqual(params["limits"], {"start": 0, "end": 24})
            self.assertNotIn("filter", params)
            if method.endswith("Movies"):
                return {"movies": [{"movieid": 4, "title": "Film", "dateadded": "2026-01-02"}]}
            return {"episodes": [{"episodeid": 9, "title": "[B]Part 1",
                                   "showtitle": "Series", "season": 1, "episode": 2,
                                   "dateadded": "2026-02-01", "art": {"poster": "image://local"}}]}
        episode, movie = collection(fake, "recently-added")
        self.assertEqual(episode.reference, {"episodeid": 9})
        self.assertEqual(episode.title, "(B)Part 1")
        self.assertEqual(episode.detail, "Series · S01 E02")
        self.assertEqual(episode.artwork, "image://local")
        self.assertEqual(movie.title, "Film")

    def test_resume_falls_back_if_native_filter_is_refused(self):
        requests = []
        def fake(method, params):
            requests.append((method, "filter" in params))
            if method.endswith("Episodes"):
                return {"episodes": []}
            if "filter" in params:
                return None
            return {"movies": [
                {"movieid": 11, "title": "Unwatched"},
                {"movieid": 12, "title": "In progress", "resume": {"position": 91.5}},
                {"movieid": True, "title": "Invalid", "resume": {"position": 10}},
            ]}
        (entry,) = collection(fake, "continue-watching")
        self.assertEqual(entry.reference, {"movieid": 12})
        self.assertEqual(entry.resume, 91.5)
        self.assertEqual(requests, [("VideoLibrary.GetMovies", True),
                                    ("VideoLibrary.GetMovies", False),
                                    ("VideoLibrary.GetEpisodes", True)])

    def test_invalid_results_and_resume_values_are_ignored(self):
        self.assertEqual(collection(lambda *_: {"movies": [None, 2, {}]}, "recently-added"), ())
        self.assertEqual(collection(lambda *_: None, "unknown-widget"), ())
        self.assertEqual(resume_seconds({"position": float("nan")}), 0)
        self.assertEqual(resume_seconds({"position": "4"}), 0)


if __name__ == "__main__":
    unittest.main()
