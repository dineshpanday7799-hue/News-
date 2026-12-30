import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys_path = str(ROOT / "scripts")
import sys
if sys_path not in sys.path:
    sys.path.insert(0, sys_path)
SPEC = importlib.util.spec_from_file_location("analyse_articles", ROOT / "scripts" / "analyse_articles.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class AnalysisEligibilityTests(unittest.TestCase):
    def good_article(self):
        return {
            "source_identity_verified": True,
            "extraction_status": "extracted",
            "text": "A" * 1200,
            "word_count": 200,
            "original_article_url": "https://kathmandupost.com/news/story",
        }

    def test_verified_extracted_article_is_eligible_for_draft(self):
        allowed, reason = MODULE.eligible_for_analysis(self.good_article())
        self.assertTrue(allowed)
        self.assertEqual(reason, "eligible_for_ai_draft_not_publication")

    def test_unverified_original_identity_is_blocked(self):
        article = self.good_article()
        article["source_identity_verified"] = False
        allowed, reason = MODULE.eligible_for_analysis(article)
        self.assertFalse(allowed)
        self.assertEqual(reason, "original_article_identity_not_verified")

    def test_thin_text_is_blocked(self):
        article = self.good_article()
        article["text"] = "Short"
        article["word_count"] = 1
        allowed, reason = MODULE.eligible_for_analysis(article)
        self.assertFalse(allowed)
        self.assertEqual(reason, "extracted_text_below_minimum_review_threshold")

    def test_blocked_record_never_invents_an_original_url(self):
        record = MODULE.blocked_record({"title_from_feed": "Unverified", "source_url": None}, "missing source")
        self.assertEqual(record["article"]["original_url"], "")

    def test_publisher_is_derived_from_source_host(self):
        self.assertEqual(MODULE.publisher_for_url("https://gorkhapatraonline.com/news/1"), "Gorkhapatra Online")
        self.assertEqual(MODULE.publisher_for_url("https://kathmandupost.com/news/1"), "The Kathmandu Post")

    def test_missing_original_url_is_blocked(self):
        article = self.good_article()
        article["original_article_url"] = None
        allowed, reason = MODULE.eligible_for_analysis(article)
        self.assertFalse(allowed)
        self.assertEqual(reason, "verified_original_article_url_missing")


if __name__ == "__main__":
    unittest.main()
