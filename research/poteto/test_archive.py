import contextlib
from datetime import timedelta
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import archive


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "index.json"
        index_patch = patch.object(archive, "INDEX_PATH", self.path)
        index_patch.start()
        self.addCleanup(index_patch.stop)
        self.seed = {"handle": "poteto", "last_search_end": None, "ids": ["901"]}
        archive.write_index(self.seed)
        self.stdout = io.StringIO()
        output = contextlib.redirect_stdout(self.stdout)
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def test_first_sync_searches_older_than_seed_and_consumes_all_pages(self):
        calls = []

        def get(endpoint, parameters):
            calls.append((endpoint, parameters.copy()))
            if "next_token" not in parameters:
                return {"data": [{"id": "1001"}, {"id": "901"}], "meta": {"next_token": "older"}}
            return {"data": [{"id": "101"}], "meta": {}}

        archive.sync(self.seed, get)

        self.assertEqual(calls[0][0], "/tweets/search/all")
        self.assertEqual(calls[0][1]["query"], "from:poteto")
        self.assertNotIn("start_time", calls[0][1])
        self.assertEqual(calls[1][1]["next_token"], "older")
        self.assertEqual(calls[0][1]["end_time"], calls[1][1]["end_time"])
        self.assertEqual(archive.read_index()["ids"], ["101", "901", "1001"])

    def test_refresh_has_overlap(self):
        previous = {**self.seed, "last_search_end": "2020-01-03T12:00:00Z"}
        archive.write_index(previous)

        def get(endpoint, parameters):
            cutoff = archive.utc_time(previous["last_search_end"])
            self.assertEqual(archive.utc_time(parameters["start_time"]), cutoff - timedelta(days=1))
            return {"data": [{"id": "901"}], "meta": {}}

        archive.sync(previous, get)
        self.assertEqual(archive.read_index()["ids"], ["901"])

    def test_failed_page_preserves_index_and_cutoff(self):
        def get(endpoint, parameters):
            if "next_token" in parameters:
                return {"errors": [{"title": "Search failed"}], "meta": {}}
            return {"data": [{"id": "1001"}], "meta": {"next_token": "older"}}

        original = self.path.read_bytes()
        with self.assertRaises(ValueError):
            archive.sync(self.seed, get)
        self.assertEqual(self.path.read_bytes(), original)

    def test_lookup_retrieves_long_text_and_marks_missing_posts(self):
        def get(endpoint, parameters):
            self.assertEqual(endpoint, "/tweets")
            self.assertEqual(parameters["ids"], "101,901")
            return {
                "data": [{"id": "901", "text": "Short", "note_post": {"text": "Full text"}}],
                "errors": [{"resource_id": "101"}],
            }

        archive.print_posts(["101", "901"], get)
        missing, found = map(json.loads, self.stdout.getvalue().splitlines())
        self.assertFalse(missing["available"])
        self.assertEqual(missing["id"], "101")
        self.assertTrue(found["available"])
        self.assertEqual(found["text"], "Full text")


if __name__ == "__main__":
    unittest.main()
