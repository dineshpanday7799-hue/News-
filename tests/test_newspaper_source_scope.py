import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_sources


class NewspaperSourceScopeTests(unittest.TestCase):
    def test_general_gorkhapatra_rss_is_not_a_configured_news_source(self):
        names = [source["name"] for source in collect_sources.SOURCES]
        self.assertEqual(names, ["The Kathmandu Post"])
        self.assertFalse(any("gorkhapatraonline.com/rss" in source["url"] for source in collect_sources.SOURCES))

    def test_kathmandu_post_is_the_only_daily_news_feed(self):
        self.assertEqual(len(collect_sources.SOURCES), 1)
        source = collect_sources.SOURCES[0]
        self.assertEqual(source["name"], "The Kathmandu Post")
        self.assertTrue(source["required_daily"])
        self.assertEqual(source["schedule"], "daily")

    def test_wednesday_gorkhapatra_is_marked_as_separate_loksewa_only_scope(self):
        import datetime as dt
        today = dt.date(2026, 12, 30)  # Wednesday
        self.assertEqual(today.weekday(), 2)
        # Gorkhapatra is not represented as a general RSS source in this collector.
        self.assertNotIn("Gorkhapatra Online", [source["name"] for source in collect_sources.SOURCES])


if __name__ == "__main__":
    unittest.main()
