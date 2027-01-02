#!/usr/bin/env python3
"""Unit tests for newspaper feed parsing and conservative HTML extraction."""
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load_module(name, relative_path):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative_path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


EXTRACT = load_module("extract_articles", "scripts/extract_articles.py")
COLLECT = load_module("collect_sources", "scripts/collect_sources.py")


class ExtractionSummaryTests(unittest.TestCase):
    def test_all_failed_articles_block_the_extraction_stage(self):
        summary = EXTRACT.extraction_summary(
            [{"extraction_status": "failed"}, {"extraction_status": "thin_or_blocked"}],
            candidate_count=2,
            truncated=False,
        )
        self.assertEqual(summary["stage_status"], "blocked_no_usable_text")
        self.assertEqual(summary["extracted_count"], 0)

    def test_partial_extraction_is_visible_and_keeps_review_counts(self):
        summary = EXTRACT.extraction_summary(
            [{"extraction_status": "extracted"}, {"extraction_status": "failed"}],
            candidate_count=2,
            truncated=False,
        )
        self.assertEqual(summary["stage_status"], "passed_with_review_items")
        self.assertEqual(summary["extracted_count"], 1)
        self.assertEqual(summary["failed_count"], 1)


class ArticleParserTests(unittest.TestCase):
    def test_extracts_article_paragraphs_and_ignores_navigation_and_script(self):
        parser = EXTRACT.ArticleParser("https://example.org/story")
        parser.feed("""<!doctype html>
        <html><head><title>Example story</title>
        <meta property="og:title" content="Open Graph title">
        <link rel="canonical" href="/original-story">
        <script><article>BAD SCRIPT TEXT</article></script></head>
        <body><nav>Navigation text</nav><main><article>
        <h1>Headline</h1><p>First paragraph with meaningful reporting.</p>
        <p>Second paragraph with additional details.</p>
        </article></main></body></html>""")
        parser.close()
        self.assertIn("Headline", parser.blocks)
        self.assertIn("First paragraph with meaningful reporting.", parser.blocks)
        self.assertNotIn("Navigation text", " ".join(parser.blocks))
        self.assertNotIn("BAD SCRIPT TEXT", " ".join(parser.blocks))
        self.assertEqual(parser.canonical, "https://example.org/original-story")
        self.assertEqual(" ".join(parser.title_parts), "Example story")

    def test_falls_back_to_visible_body_paragraphs_when_no_article_container_exists(self):
        parser = EXTRACT.ArticleParser("https://example.org/story")
        parser.feed("""
        <html><body>
          <nav><p>Navigation must not be included.</p></nav>
          <div class="content"><h1>Fallback headline</h1>
          <p>First visible paragraph with useful reporting text.</p>
          <p>Second visible paragraph with more reporting detail.</p></div>
          <footer><p>Footer must not be included.</p></footer>
        </body></html>
        """)
        parser.close()
        text = " ".join(parser.blocks)
        self.assertIn("Fallback headline", text)
        self.assertIn("useful reporting text", text)
        self.assertNotIn("Navigation must not", text)
        self.assertNotIn("Footer must not", text)

    def test_handles_void_elements_without_losing_article_text(self):
        parser = EXTRACT.ArticleParser("https://example.org")
        parser.feed('<main><meta name="description" content="A description"><p>Readable paragraph after meta.</p></main>')
        parser.close()
        self.assertIn("Readable paragraph after meta.", parser.blocks)
        self.assertEqual(parser.meta["description"], "A description")

    def test_verifies_original_url_when_publisher_host_and_article_title_match(self):
        verified, reason = EXTRACT.verify_source_identity(
            "https://kathmandupost.com/national/story",
            "https://kathmandupost.com/national/story",
            "Sajha Yatayat rolls out across five local units",
            "Sajha Yatayat rolls out across five local units",
        )
        self.assertTrue(verified)
        self.assertEqual(reason, "publisher_host_and_article_title_match")

    def test_accepts_feed_and_page_title_difference_only_in_english_article(self):
        verified, reason = EXTRACT.verify_source_identity(
            "https://kathmandupost.com/money/story",
            "https://kathmandupost.com/money/story",
            "Direct flights to Gulf continue, but IndiGo cancellations hit Nepal travellers",
            "Direct flights to the Gulf continue, but IndiGo cancellations hit Nepal travellers",
        )
        self.assertTrue(verified)
        self.assertEqual(reason, "publisher_host_and_article_title_match")

    def test_rejects_original_url_when_final_page_leaves_publisher(self):
        verified, reason = EXTRACT.verify_source_identity(
            "https://kathmandupost.com/national/story",
            "https://example.com/article",
            "Headline",
            "Headline",
        )
        self.assertFalse(verified)
        self.assertEqual(reason, "final_url_left_source_publisher_host")

    def test_rejects_article_page_with_different_title(self):
        verified, reason = EXTRACT.verify_source_identity(
            "https://kathmandupost.com/national/story",
            "https://kathmandupost.com/national/story",
            "Headline A",
            "Completely different article",
        )
        self.assertFalse(verified)
        self.assertEqual(reason, "feed_and_page_titles_do_not_match")

    def test_flags_foreign_canonical_host_instead_of_trusting_it(self):
        status, matches = EXTRACT.canonical_identity(
            "https://kathmandupost.com/story", "https://google.com/article"
        )
        self.assertEqual(status, "foreign_or_placeholder_host_review_required")
        self.assertFalse(matches)

    def test_accepts_same_publisher_canonical_host(self):
        status, matches = EXTRACT.canonical_identity(
            "https://kathmandupost.com/story", "https://www.kathmandupost.com/story"
        )
        self.assertEqual(status, "same_publisher_host")
        self.assertTrue(matches)

    def test_reads_article_body_from_schema_org_json_ld(self):
        page = """<html><head>
        <script type="application/ld+json">
        {"@context":"https://schema.org","@type":"NewsArticle",
         "headline":"Structured headline",
         "articleBody":"The complete article body is provided in structured metadata.",
         "datePublished":"2026-12-30"}
        </script></head><body></body></html>"""
        data = EXTRACT.structured_article_data(page)
        self.assertEqual(data["headline"], "Structured headline")
        self.assertIn("complete article body", data["articleBody"])


class FeedParsingTests(unittest.TestCase):
    def test_parses_rss_and_namespaced_content_encoded_summary(self):
        xml = b"""<?xml version="1.0"?>
        <rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
          <channel><item>
            <title>Sample Kathmandu Post report</title>
            <link>https://example.org/news/sample</link>
            <pubDate>Wed, 30 Dec 2026 08:00:00 +0545</pubDate>
            <content:encoded><![CDATA[<p>Full feed content</p>]]></content:encoded>
          </item></channel>
        </rss>"""
        items = COLLECT.parse_feed(xml)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "Sample Kathmandu Post report")
        self.assertEqual(items[0]["url"], "https://example.org/news/sample")
        self.assertEqual(items[0]["published_nepal_date"], "2026-12-30")
        self.assertIn("Full feed content", items[0]["summary"])

    def test_parses_atom_alternate_link(self):
        xml = b"""<?xml version="1.0"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <title>Sample Gorkhapatra report</title>
            <link rel="alternate" type="text/html" href="https://example.org/nepali/report"/>
            <published>2026-12-30T09:30:00+05:45</published>
            <summary>Sample summary</summary>
          </entry>
        </feed>"""
        items = COLLECT.parse_feed(xml)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["url"], "https://example.org/nepali/report")
        self.assertEqual(items[0]["published_nepal_date"], "2026-12-30")

    def test_uses_kathmandu_post_url_date_when_feed_timestamp_is_missing(self):
        xml = b"""<rss><channel><item>
          <title>URL dated report</title>
          <link>https://kathmandupost.com/national/2026/12/30/sample-report</link>
        </item></channel></rss>"""
        items = COLLECT.parse_feed(xml)
        self.assertEqual(items[0]["published_nepal_date"], "2026-12-30")
        self.assertEqual(items[0]["published_nepal_date_source"], "article_url_date_path")

    def test_invalid_publication_date_is_preserved_as_unknown(self):
        xml = b"""<rss><channel><item>
          <title>Undated report</title><link>https://example.org/undated</link>
          <pubDate>not a date</pubDate>
        </item></channel></rss>"""
        items = COLLECT.parse_feed(xml)
        self.assertEqual(items[0]["published_nepal_date"], None)


if __name__ == "__main__":
    unittest.main()
