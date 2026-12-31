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

    def test_nested_section_article_paths_are_recognised(self):
        self.assertEqual(
            discovery.article_date("https://kathmandupost.com/national/province-no-5/2026/12/31/example"),
            "2026-12-31",
        )
        self.assertTrue(discovery.ARTICLE_PATH.match(
            "/national/province-no-5/2026/12/31/example"
        ))

    def test_inline_publisher_scripts_are_captured(self):
        parser = discovery.LinkParser()
        parser.feed('<script>function loadMore() { return true; }</script>')
        self.assertEqual(len(parser.inline_scripts), 1)
        self.assertIn("function loadMore", parser.inline_scripts[0])

    def test_publisher_script_sources_are_recorded(self):
        parser = discovery.LinkParser()
        parser.feed('<script src="/assets/site.js"></script>')
        self.assertEqual(parser.script_sources, ["/assets/site.js"])

    def test_load_more_button_data_url_is_captured(self):
        parser = discovery.LinkParser()
        parser.feed('<button data-url="/national?page=2">Load More</button>')
        parser.close()
        self.assertEqual(len(parser.links), 1)
        self.assertEqual(parser.links[0]["href"], "/national?page=2")
        self.assertEqual(parser.links[0]["text"], "Load More")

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
