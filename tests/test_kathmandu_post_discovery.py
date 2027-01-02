import datetime as dt
import unittest
import urllib.error
from unittest.mock import patch

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import discover_kathmandu_post as discovery


class KathmanduPostDiscoveryTests(unittest.TestCase):
    def test_article_date_comes_from_original_article_path(self):
        self.assertEqual(discovery.article_date("https://kathmandupost.com/national/2026/12/31/example"), "2026-12-31")
        self.assertIsNone(discovery.article_date("https://kathmandupost.com/national"))

    def test_nested_section_article_paths_are_recognised(self):
        self.assertEqual(discovery.article_date("https://kathmandupost.com/national/province-no-5/2026/12/31/example"), "2026-12-31")
        self.assertTrue(discovery.ARTICLE_PATH.match("/national/province-no-5/2026/12/31/example"))

    def test_load_more_button_data_url_is_captured(self):
        parser = discovery.LinkParser()
        parser.feed('<button data-url="/national/2">Load More</button>')
        parser.close()
        self.assertEqual(len(parser.links), 1)
        self.assertEqual(parser.links[0]["href"], "/national/2")
        self.assertEqual(parser.links[0]["text"], "Load More")

    def test_numbered_pages_are_followed_until_load_more_disappears(self):
        today = dt.date(2026, 12, 31)
        first = '<a href="/national/2026/12/31/one">One</a><span class="load-more-btn">Load More</span>'
        second = '<a href="/national/2026/12/31/two">Two</a>'
        calls = []
        def fetch(url):
            calls.append(url)
            if url.endswith("/national"):
                return first, 200
            if url.endswith("/national/2"):
                return second, 200
            if url.endswith("/national/3") or url.rstrip("/").rsplit("/", 1)[-1].isdigit():
                raise urllib.error.HTTPError(url, 404, "not found", None, None)
            return second, 200
        with patch.object(discovery, "fetch_page", side_effect=fetch):
            report = discovery.discover(today)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["item_count"], 2)
        self.assertTrue(any(url.endswith("/national/2") for url in calls))
        self.assertEqual(report["coverage"]["pagination_unresolved_pages"], [])

    def test_plain_load_more_text_is_detected_without_a_css_class(self):
        today = dt.date(2026, 12, 31)
        first = '<a href="/national/2026/12/31/one">One</a><button>Load More</button>'
        second = '<a href="/national/2026/12/31/two">Two</a>'
        def fetch(url):
            if url.endswith("/national"):
                return first, 200
            if url.endswith("/national/2"):
                return second, 200
            if url.rstrip("/").rsplit("/", 1)[-1].isdigit():
                raise urllib.error.HTTPError(url, 404, "not found", None, None)
            return second, 200
        with patch.object(discovery, "fetch_page", side_effect=fetch):
            report = discovery.discover(today)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["item_count"], 2)
        self.assertGreater(report["coverage"]["pages_with_more_content"], 0)

    def test_mixed_date_order_does_not_stop_pagination_early(self):
        today = dt.date(2026, 12, 31)
        first = '<a href="/national/2026/12/30/old">Old</a><a href="/national/2026/12/31/new">New</a><span class="load-more-btn">Load More</span>'
        second = '<a href="/national/2026/12/31/late">Late</a>'
        def fetch(url):
            if url.endswith("/national"):
                return first, 200
            if url.endswith("/national/2"):
                return second, 200
            if url.rstrip("/").rsplit("/", 1)[-1].isdigit():
                raise urllib.error.HTTPError(url, 404, "not found", None, None)
            return second, 200
        with patch.object(discovery, "fetch_page", side_effect=fetch):
            report = discovery.discover(today)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["item_count"], 2)

    def test_unavailable_numbered_page_keeps_coverage_blocked(self):
        today = dt.date(2026, 12, 31)
        first = '<a href="/national/2026/12/31/one">One</a><span class="load-more-btn">Load More</span>'
        def fetch(url):
            if url.endswith("/national/2"):
                raise OSError("simulated page two failure")
            if url.rstrip("/").rsplit("/", 1)[-1].isdigit():
                raise urllib.error.HTTPError(url, 404, "not found", None, None)
            if url.endswith("/national"):
                return first, 200
            return first.replace('<span class="load-more-btn">Load More</span>', ''), 200
        with patch.object(discovery, "fetch_page", side_effect=fetch):
            report = discovery.discover(today)
        self.assertEqual(report["status"], "error")
        self.assertFalse(report["coverage"]["coverage_complete_for_declared_online_listing_scope"])
        self.assertEqual(report["coverage"]["pages_failed"], 1)

    def test_discovery_deduplicates_same_story_across_sections(self):
        today = dt.date(2026, 12, 31)
        page = '<a href="/national/2026/12/31/example-story">Example story</a>'
        def fetch(url):
            if url.rstrip("/").rsplit("/", 1)[-1].isdigit():
                raise urllib.error.HTTPError(url, 404, "not found", None, None)
            return page, 200
        with patch.object(discovery, "fetch_page", side_effect=fetch):
            report = discovery.discover(today)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["item_count"], 1)
        self.assertEqual(report["items"][0]["title"], "Example story")
        self.assertGreater(len(report["items"][0]["discovery_sources"]), 1)
        self.assertTrue(report["coverage"]["coverage_complete_for_declared_online_listing_scope"])
        self.assertFalse(report["coverage"]["print_epaper_audited"])


    def test_missing_load_more_control_is_not_assumed_to_mean_end_of_pagination(self):
        today = dt.date(2026, 12, 31)
        page = '<a href="/national/2026/12/31/example">Example</a>'
        def fetch(url):
            if url.endswith("/national"):
                return page, 200
            if url.endswith("/national/2"):
                return page, 200
            if url.rstrip("/").rsplit("/", 1)[-1].isdigit():
                raise urllib.error.HTTPError(url, 404, "not found", None, None)
            return page, 200
        with patch.object(discovery, "fetch_page", side_effect=fetch):
            report = discovery.discover(today)
        self.assertEqual(report["status"], "error")
        self.assertFalse(report["coverage"]["coverage_complete_for_declared_online_listing_scope"])
        self.assertTrue(any(url.endswith("/national") for url in report["coverage"]["pagination_unresolved_pages"]))

    def test_explicit_next_page_404_confirms_single_page_listing(self):
        today = dt.date(2026, 12, 31)
        page = '<a href="/national/2026/12/31/example">Example</a>'
        def fetch(url):
            if url.rstrip("/").rsplit("/", 1)[-1].isdigit():
                raise urllib.error.HTTPError(url, 404, "not found", None, None)
            return page, 200
        with patch.object(discovery, "fetch_page", side_effect=fetch):
            report = discovery.discover(today)
        self.assertEqual(report["status"], "ok")
        self.assertGreater(report["coverage"]["pagination_resolved_by_explicit_404"], 0)

    def test_failed_required_listing_page_prevents_complete_status(self):
        today = dt.date(2026, 12, 31)
        page = '<a href="/national/2026/12/31/example-story">Example story</a>'
        def fetch(url):
            if url.endswith("/politics"):
                raise OSError("simulated listing failure")
            if url.rstrip("/").rsplit("/", 1)[-1].isdigit():
                raise urllib.error.HTTPError(url, 404, "not found", None, None)
            return page, 200
        with patch.object(discovery, "fetch_page", side_effect=fetch):
            report = discovery.discover(today)
        self.assertEqual(report["status"], "error")
        self.assertFalse(report["coverage"]["coverage_complete_for_declared_online_listing_scope"])
        self.assertEqual(report["coverage"]["pages_failed"], 1)


if __name__ == "__main__":
    unittest.main()
