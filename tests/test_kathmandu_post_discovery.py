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

    def test_load_more_button_data_url_is_captured(self):
        parser = discovery.LinkParser()
        parser.feed('<button data-url="/national?page=2">Load More</button>')
        parser.close()
        self.assertEqual(len(parser.links), 1)
        self.assertEqual(parser.links[0]["href"], "/national?page=2")
        self.assertEqual(parser.links[0]["text"], "Load More")

    def test_load_more_listing_index_marks_end_of_article_list(self):
        parser = discovery.LinkParser()
        parser.feed(
            '<a href="/national/2026/12/31/story">Story</a>'
            '<span class="btn load-more-btn" onclick="loadMore();">Load More</span>'
            '<a href="/national/2026/12/30/related">Related story</a>'
        )
        self.assertEqual(parser.load_more_link_index, 1)
        self.assertEqual(len(parser.links), 2)

    def test_section_heading_marks_start_after_global_news_links(self):
        parser = discovery.LinkParser()
        parser.feed(
            '<a href="/national/2026/12/31/global-story">Global story</a>'
            '<h3>As it is</h3>'
            '<a href="/as-it-is/2022/01/29/old-story">Old story</a>'
            '<span class="load-more-btn">Load More</span>'
        )
        self.assertEqual(parser.heading_markers[0]["text"], "As it is")
        self.assertEqual(parser.heading_markers[0]["link_index"], 1)

    def test_section_pagination_ignores_global_news_links_for_date_order(self):
        today = dt.date(2026, 12, 31)
        page = """
        <a href="/national/2026/12/31/global-story">Global story</a>
        <h3>As it is</h3>
        <a href="/as-it-is/2022/01/29/old-story">Old story</a>
        <a href="/as-it-is/2021/12/01/older-story">Older story</a>
        <span class="btn load-more-btn" onclick="loadMore();">Load More</span>
        """
        with patch.object(discovery, "fetch_page", return_value=(page, 200)):
            report = discovery.discover(today)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["item_count"], 1)
        self.assertEqual(report["coverage"]["pagination_unresolved_pages"], [])

    def test_pagination_resolves_only_after_descending_date_boundary(self):
        today = dt.date(2026, 12, 31)
        page = """
        <a href="/national/2026/12/31/todays-story">Today's story</a>
        <a href="/national/2026/12/30/yesterdays-story">Yesterday's story</a>
        <span class="btn load-more-btn" onclick="loadMore();">Load More</span>
        """
        with patch.object(discovery, "fetch_page", return_value=(page, 200)):
            report = discovery.discover(today)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["item_count"], 1)
        self.assertEqual(report["coverage"]["pagination_unresolved_pages"], [])
        self.assertGreater(report["coverage"]["pagination_resolved_by_date_boundary"], 0)

    def test_pagination_remains_blocked_when_old_date_boundary_is_not_proven(self):
        today = dt.date(2026, 12, 31)
        page = """
        <a href="/national/2026/12/30/yesterdays-story">Yesterday's story</a>
        <a href="/national/2026/12/31/todays-story">Today's story</a>
        <span class="btn load-more-btn" onclick="loadMore();">Load More</span>
        """
        with patch.object(discovery, "fetch_page", return_value=(page, 200)):
            report = discovery.discover(today)
        self.assertEqual(report["status"], "error")
        self.assertGreater(len(report["coverage"]["pagination_unresolved_pages"]), 0)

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
