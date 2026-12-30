import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = str(ROOT / "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
SPEC = importlib.util.spec_from_file_location("audit_analysis_inputs", ROOT / "scripts" / "audit_analysis_inputs.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class AnalysisInputAuditTests(unittest.TestCase):
    def test_audit_reports_kathmandu_post_and_gorkhapatra_eligibility(self):
        # The helper is exercised through the same normalisation function used by production.
        from analyse_articles import prepare_articles, eligible_for_analysis
        url = "https://kathmandupost.com/news/example"
        kp = {"articles": [{
            "title_from_feed": "Headline", "page_title": "Headline",
            "source_url": url, "original_article_url": url,
            "source_identity_verified": True, "extraction_status": "extracted",
            "text": "word " * 250, "word_count": 200,
        }]}
        links = {"checks": [{"url": url, "status": "reachable", "http_status": 200, "final_url": url}]}
        gorkha = {"articles": [{
            "title": "शीर्षक", "page_title": "शीर्षक",
            "url": "https://gorkhapatraonline.com/news/1",
            "final_url": "https://gorkhapatraonline.com/news/1",
            "published_date_nepali": "१५ पुस २०८३",
            "article_page_header_date_nepali": "१५ पुस २०८३",
            "listing_http_status": 200, "http_status": 200,
            "extraction_status": "extracted_candidate", "text": "शब्द " * 400,
        }]}
        rows = prepare_articles(kp, links, None, gorkha)
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(eligible_for_analysis(row)[0] for row in rows))


if __name__ == "__main__":
    unittest.main()
