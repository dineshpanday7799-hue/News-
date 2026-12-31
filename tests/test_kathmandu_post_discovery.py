import datetime as dt
import unittest
from unittest.mock import patch

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import discover_kathmandu_post as discovery


class KathmanduPostDiscoveryTests(unittest.TestCase):
    def test_article_date_comes_from_original_article_path(self):
        self.assertEqual(
            discovery.article_date("https://kathmandupost.com/national/2026/12/31/example"),
            "2026-12-31",
        )
        self.assertIsNone(
            discovery.article_date("https://kathmandupost.com/national"),
        )

    def test_discovery_deduplicates_same_story_across_sections(self):
        today = dt.date(2026, 12, 31)
        page = """
        <html><a href="/national/2026/12/31/example-story">Example story</a>
        <a href="/national/2026/12/30/old-story">Old story</a></html>
        """
        with patch.object(discovery, "fetch_page", return_value=(page, 200)):
            report = discovery.discover(today)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["item_count"], 1)
        self.assertEqual(report["items"][0]["title"], "Example story")
        self.assertGreater(len(report["items"][0]["discovery_sources"]), 1)
        self.assertTrue(report["coverage"]["coverage_complete_for_declared_online_listing_scope"])
        self.assertFalse(report["coverage"]["print_epaper_audited"])

    def test_failed_required_listing_page_prevents_complete_status(self):
        today = dt.date(2026, 12, 31)
        page = '<a href="/national/2026/12/31/example-story">Example story</a>'
        def fetch(url):
            if url.endswith("/politics"):
                raise OSError("simulated listing failure")
            return page, 200
        with patch.object(discovery, "fetch_page", side_effect=fetch):
            report = discovery.discover(today)
        self.assertEqual(report["status"], "error")
        self.assertFalse(report["coverage"]["coverage_complete_for_declared_online_listing_scope"])
        self.assertEqual(report["coverage"]["pages_failed"], 1)


if __name__ == "__main__":
    unittest.main()
