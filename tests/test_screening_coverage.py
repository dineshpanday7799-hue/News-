import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate_screening_register import validate_coverage


class ScreeningCoverageTests(unittest.TestCase):
    def fixture(self):
        url = "https://kathmandupost.com/national/2026/12/31/story"
        collection = {
            "overall_status": "passed",
            "run_date_nepal": "2026-12-31",
            "sources": [{
                "name": "The Kathmandu Post — website listings",
                "status": "ok",
                "items": [{"url": url, "published_nepal_date": "2026-12-31"}],
            }],
            "website_discovery_coverage": {
                "coverage_complete_for_declared_online_listing_scope": True,
                "pages_failed": 0,
                "article_count": 1,
                "print_epaper_audited": False,
            },
        }
        extraction = {
            "candidate_count_today": 1,
            "truncated": False,
            "not_attempted_due_to_limit": 0,
            "articles": [{
                "source_url": url,
                "original_article_url": url,
                "extraction_status": "extracted",
                "source_identity_verified": True,
            }],
        }
        screening = {
            "candidate_count": 1,
            "candidates": [{
                "original_url": url,
                "decision": "selected_direct_analysed",
                "reason": "Direct and substantive syllabus relevance.",
            }],
        }
        summary = {
            "screened_count": 1, "selected_count": 1, "analysed_count": 1,
            "analysis_pending_count": 0, "contextual_only_count": 0,
            "rejected_count": 0, "blocked_count": 0,
        }
        return collection, extraction, screening, summary

    def test_complete_register_passes_without_claiming_epaper_coverage(self):
        issues, metrics = validate_coverage(*self.fixture())
        self.assertEqual(issues, [])
        self.assertTrue(metrics["online_listing_coverage_complete"])
        self.assertFalse(metrics["print_epaper_audited"])

    def test_screening_count_must_cover_every_discovered_article(self):
        collection, extraction, screening, summary = self.fixture()
        screening["candidates"] = []
        screening["candidate_count"] = 0
        issues, _ = validate_coverage(collection, extraction, screening, summary)
        self.assertIn("screening_register_does_not_cover_every_discovered_candidate", issues)
        self.assertIn("screening_register_urls_do_not_match_extraction_register", issues)

    def test_missing_article_url_or_reason_fails(self):
        collection, extraction, screening, summary = self.fixture()
        screening["candidates"][0]["original_url"] = ""
        screening["candidates"][0]["reason"] = ""
        issues, _ = validate_coverage(collection, extraction, screening, summary)
        self.assertIn("screening_candidate_missing_valid_original_url", issues)
        self.assertIn("screening_candidate_missing_editorial_reason", issues)

    def test_failed_listing_page_or_truncated_extraction_fails(self):
        collection, extraction, screening, summary = self.fixture()
        collection["website_discovery_coverage"]["pages_failed"] = 1
        collection["website_discovery_coverage"]["coverage_complete_for_declared_online_listing_scope"] = False
        extraction["truncated"] = True
        issues, _ = validate_coverage(collection, extraction, screening, summary)
        self.assertIn("website_listing_coverage_not_complete", issues)
        self.assertIn("article_extraction_truncated_or_incomplete", issues)


if __name__ == "__main__":
    unittest.main()
