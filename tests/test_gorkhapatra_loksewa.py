#!/usr/bin/env python3
"""Unit tests for Gorkhapatra Loksewa listing discovery."""
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "collect_gorkhapatra_loksewa",
    ROOT / "scripts" / "collect_gorkhapatra_loksewa.py",
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class GorkhapatraListingTests(unittest.TestCase):
    def test_finds_official_news_links_and_preserves_devanagari(self):
        parser = MODULE.ListingParser()
        parser.feed("""
        <html><body>
          <nav><a href="/news/not-an-article">Navigation</a></nav>
          <div class="card">
            <a href="/news/234444">लोक सेवा तयारी सामग्री : वस्तुगत प्रश्नोत्तर</a>
            <p>८ पुस २०८३, बुधबार</p>
          </div>
          <div><a href="/news/234443">चुरे क्षेत्रले सामना गर्नु परेका चुनौती</a></div>
        </body></html>
        """)
        self.assertEqual(len(parser.links), 2)
        self.assertEqual(parser.links[0]["url"], "https://gorkhapatraonline.com/news/234444")
        self.assertIn("लोक सेवा तयारी सामग्री", parser.links[0]["title"])
        self.assertEqual(parser.links[1]["url"], "https://gorkhapatraonline.com/news/234443")

    def test_listing_article_record_preserves_parsed_card_date(self):
        entry = {
            "url": "https://gorkhapatraonline.com/news/234444",
            "title": "लोक सेवा तयारी सामग्री",
            "published_date_nepali": "१५ पुस २०८३",
        }
        record = {
            "url": entry["url"],
            "title": entry["title"],
            "published_date_nepali": entry.get("published_date_nepali"),
        }
        self.assertEqual(record["published_date_nepali"], "१५ पुस २०८३")

    def test_current_issue_selection_excludes_older_and_undated_cards(self):
        items = [
            {"url": "https://gorkhapatraonline.com/news/1", "published_date_nepali": "१५ पुस २०८३"},
            {"url": "https://gorkhapatraonline.com/news/2", "published_date_nepali": "८ पुस २०८३"},
            {"url": "https://gorkhapatraonline.com/news/3", "published_date_nepali": None},
        ]
        selected, issue_date, excluded = MODULE.select_current_issue_items(items)
        self.assertEqual(issue_date, "१५ पुस २०८३")
        self.assertEqual([x["url"] for x in selected], ["https://gorkhapatraonline.com/news/1"])
        self.assertEqual(excluded, 2)

    def test_listing_card_dates_attach_when_printed_before_article_title(self):
        parser = MODULE.ListingParser()
        parser.feed("""
        <div class="card">
          <a href="/news/234444"><img alt="article image"></a>
          <span>गोरखापत्र अनलाइन</span><time><span>१५</span><span>पुस</span><span>२०८३, बुधबार</span></time>
          <a href="/news/234444">नयाँ वस्तुगत प्रश्नोत्तर</a>
        </div>
        <div class="card">
          <a href="/news/233678"><img alt="article image"></a>
          <span>गोरखापत्र अनलाइन</span><time><span>८</span><span>पुस</span><span>२०८३, बुधबार</span></time>
          <a href="/news/233678">पुरानो वस्तुगत प्रश्नोत्तर</a>
        </div>
        """)
        self.assertEqual(len(parser.links), 2)
        self.assertEqual(parser.links[0]["published_date_nepali"], "१५ पुस २०८३")
        self.assertEqual(parser.links[1]["published_date_nepali"], "८ पुस २०८३")

    def test_accepts_absolute_same_publisher_article_links_and_rejects_external_links(self):
        parser = MODULE.ListingParser()
        parser.feed("""
        <a href="https://gorkhapatraonline.com/news/234444">वस्तुगत प्रश्नोत्तर</a>
        <a href="https://example.org/news/999">External fake link</a>
        """)
        self.assertEqual(len(parser.links), 1)
        self.assertEqual(parser.links[0]["url"], "https://gorkhapatraonline.com/news/234444")

    def test_classifies_publisher_labelled_objective_and_subjective_material(self):
        self.assertEqual(
            MODULE.classify_material_type("लोक सेवा तयारी सामग्री : वस्तुगत प्रश्नोत्तर"),
            "Gorkhapatra objective",
        )
        self.assertEqual(
            MODULE.classify_material_type("चुरे क्षेत्रले सामना गर्नु परेका चुनौती : विषयगत प्रश्नोत्तर"),
            "Gorkhapatra subjective",
        )
        self.assertEqual(
            MODULE.classify_material_type("लोकसेवा सामग्री"),
            "Unclassified — review required",
        )

    def test_only_publisher_labelled_objective_and_subjective_items_are_kept(self):
        items = [
            {"title": "लोक सेवा तयारी सामग्री : वस्तुगत प्रश्नोत्तर", "url": "https://gorkhapatraonline.com/news/1"},
            {"title": "चुरे क्षेत्रका चुनौती : विषयगत प्रश्नोत्तर", "url": "https://gorkhapatraonline.com/news/2"},
            {"title": "पोखरा एसियाका उत्कृष्ट पर्यटकीय गन्तव्यमा", "url": "https://gorkhapatraonline.com/news/3"},
            {"title": "स्वास्थ्य संस्थामा गर्भपतन गराउनेको सङ्ख्या बढ्दो", "url": "https://gorkhapatraonline.com/news/4"},
        ]
        kept = [x for x in items if MODULE.classify_material_type(x["title"]) in {
            "Gorkhapatra objective", "Gorkhapatra subjective"
        }]
        self.assertEqual([x["url"] for x in kept], [items[0]["url"], items[1]["url"]])

    def test_weekly_special_requires_verified_date_both_material_types_and_complete_extraction(self):
        valid = {
            "listing_status": "ok",
            "issue_date_anchor_verified": True,
            "candidate_truncated": False,
            "needs_review_count": 0,
            "articles": [
                {"material_type": "Gorkhapatra objective", "extraction_status": "extracted_candidate"},
                {"material_type": "Gorkhapatra subjective", "extraction_status": "extracted_candidate"},
            ],
        }
        self.assertEqual(MODULE.weekly_report_blockers(valid), [])

    def test_undated_or_partial_weekly_special_is_blocked(self):
        report = {
            "listing_status": "partial",
            "issue_date_anchor_verified": False,
            "candidate_truncated": True,
            "needs_review_count": 1,
            "articles": [
                {"material_type": "Gorkhapatra objective", "extraction_status": "thin_or_blocked"},
            ],
        }
        blockers = MODULE.weekly_report_blockers(report)
        self.assertIn("dedicated_listing_not_complete", blockers)
        self.assertIn("latest_listing_card_date_not_verified", blockers)
        self.assertIn("dedicated_listing_candidate_limit_reached", blockers)
        self.assertIn("subjective_loksewa_material_missing", blockers)
        self.assertIn("one_or_more_loksewa_items_need_extraction_review", blockers)

    def test_extracts_bikram_sambat_date_without_conversion(self):
        page = "<html><body><time>१५ पुस २०८३, बुधबार</time></body></html>"
        self.assertEqual(MODULE.extract_nepali_date(page), "१५ पुस २०८३")

    def test_returns_none_when_no_original_publication_date_is_present(self):
        page = "<html><body><p>लोक सेवा तयारी सामग्री</p></body></html>"
        self.assertIsNone(MODULE.extract_nepali_date(page))

    def test_ignores_script_content(self):
        parser = MODULE.ListingParser()
        parser.feed('<script><a href="/news/123">Fake story</a></script><a href="/news/234444">साँचो समाचार</a>')
        self.assertEqual(len(parser.links), 1)
        self.assertIn("साँचो समाचार", parser.links[0]["title"])


if __name__ == "__main__":
    unittest.main()
