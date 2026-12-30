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
            "link_check_status": "reachable",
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

    def test_blocked_record_preserves_actual_full_text_access_status(self):
        record = MODULE.blocked_record({"title_from_feed": "Verified text", "extraction_status": "extracted", "text": "Collected source text"}, "missing API key")
        self.assertTrue(record["article"]["full_text_accessed"])

    def test_publisher_is_derived_from_source_host(self):
        self.assertEqual(MODULE.publisher_for_url("https://gorkhapatraonline.com/news/1"), "Gorkhapatra Online")
        self.assertEqual(MODULE.publisher_for_url("https://kathmandupost.com/news/1"), "The Kathmandu Post")

    def test_unreachable_article_url_is_blocked(self):
        article = self.good_article()
        article["link_check_status"] = "unreachable"
        allowed, reason = MODULE.eligible_for_analysis(article)
        self.assertFalse(allowed)
        self.assertEqual(reason, "original_article_url_not_confirmed_reachable")

    def test_candidate_topics_and_link_evidence_are_merged(self):
        url = "https://kathmandupost.com/news/story"
        extraction = {"articles": [{**self.good_article(), "source_url": url, "title_from_feed": "Headline"}]}
        links = {"checks": [{"url": url, "status": "reachable", "http_status": 200, "final_url": url}]}
        candidates = {"articles": [{"article_url": url, "candidate_topics": [{"syllabus_code": "P2-1.1"}]}]}
        prepared = MODULE.prepare_articles(extraction, links, candidates, None)[0]
        self.assertEqual(prepared["link_check_status"], "reachable")
        self.assertEqual(prepared["candidate_topics"][0]["syllabus_code"], "P2-1.1")
        self.assertEqual(prepared["source_verification"]["link_check_http_status"], 200)
        self.assertEqual(prepared["source_name"], "The Kathmandu Post")
        self.assertEqual(prepared["source_kind"], "news_article")

    def test_duplicate_url_across_gorkhapatra_feeds_is_merged_once(self):
        url = "https://gorkhapatraonline.com/news/1"
        extraction = {"articles": [{
            "title_from_feed": "News story", "page_title": "News story",
            "source_url": url, "original_article_url": url,
            "source_identity_verified": True, "extraction_status": "extracted",
            "text": "समाचार " * 300, "word_count": 300,
        }]}
        listing = {"articles": [{
            "title": "News story", "page_title": "News story",
            "url": url, "final_url": url,
            "published_date_nepali": "१५ पुस २०८३",
            "article_page_header_date_nepali": "१५ पुस २०८३",
            "listing_http_status": 200, "http_status": 200,
            "extraction_status": "extracted_candidate", "text": "समाचार " * 300,
            "material_type": "Unclassified — review required",
        }]}
        prepared = MODULE.prepare_articles(extraction, None, None, listing)
        self.assertEqual(len(prepared), 1)
        self.assertEqual(len(prepared[0]["source_labels"]), 2)

    def test_gorkhapatra_subjective_question_collection_is_not_news_analysis_input(self):
        listing = {"articles": [{
            "title": "चुरे क्षेत्र विषयगत प्रश्नोत्तर", "page_title": "चुरे क्षेत्र विषयगत प्रश्नोत्तर",
            "url": "https://gorkhapatraonline.com/news/2",
            "final_url": "https://gorkhapatraonline.com/news/2",
            "published_date_nepali": "१५ पुस २०८३",
            "article_page_header_date_nepali": "१५ पुस २०८३",
            "listing_http_status": 200, "http_status": 200,
            "extraction_status": "extracted_candidate", "text": "प्रश्न " * 300,
            "material_type": "Gorkhapatra subjective",
        }]}
        self.assertEqual(MODULE.prepare_articles({"articles": []}, None, None, listing), [])

    def test_gorkhapatra_exam_question_collections_are_not_news_analysis_inputs(self):
        listing = {"articles": [{
            "title": "प्रश्नोत्तर", "page_title": "प्रश्नोत्तर",
            "url": "https://gorkhapatraonline.com/news/1",
            "final_url": "https://gorkhapatraonline.com/news/1",
            "published_date_nepali": "१५ पुस २०८३",
            "article_page_header_date_nepali": "१५ पुस २०८३",
            "listing_http_status": 200, "http_status": 200,
            "extraction_status": "extracted_candidate", "text": "प्रश्न " * 300,
            "material_type": "Gorkhapatra objective",
        }]}
        self.assertEqual(MODULE.prepare_articles({"articles": []}, None, None, listing), [])

    def test_gorkhapatra_issue_date_and_publisher_identity_are_checked(self):
        row = {
            "title": "शीर्षक", "page_title": "शीर्षक",
            "url": "https://gorkhapatraonline.com/news/1",
            "final_url": "https://gorkhapatraonline.com/news/1",
            "published_date_nepali": "१५ पुस २०८३",
            "article_page_header_date_nepali": "१५ पुस २०८३",
            "listing_http_status": 200, "http_status": 200,
            "extraction_status": "extracted_candidate", "text": ("शब्द " * 400),
        }
        prepared = MODULE.prepare_articles({"articles": []}, None, None, {"articles": [row]})[0]
        self.assertTrue(prepared["source_identity_verified"])
        self.assertEqual(prepared["original_article_url"], row["url"])
        self.assertEqual(prepared["extraction_status"], "extracted")
        allowed, reason = MODULE.eligible_for_analysis(prepared)
        self.assertTrue(allowed, reason)
        row["article_page_header_date_nepali"] = "१४ पुस २०८३"
        rejected = MODULE.prepare_articles({"articles": []}, None, None, {"articles": [row]})[0]
        self.assertFalse(rejected["source_identity_verified"])
        self.assertEqual(rejected["original_article_url"], "")

    def test_missing_original_url_is_blocked(self):
        article = self.good_article()
        article["original_article_url"] = None
        allowed, reason = MODULE.eligible_for_analysis(article)
        self.assertFalse(allowed)
        self.assertEqual(reason, "verified_original_article_url_missing")


if __name__ == "__main__":
    unittest.main()
