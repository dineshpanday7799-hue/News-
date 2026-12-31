import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from write_pipeline_status import create_status


class PipelineStatusTests(unittest.TestCase):
    def make_inputs(self, root: Path):
        collection = root / "collection-output"
        collection.mkdir()
        (collection / "collection-2026-12-31.json").write_text(json.dumps({
            "overall_status": "passed",
            "website_discovery_coverage": {
                "pages_attempted": 49, "pages_succeeded": 49, "pages_failed": 0,
                "article_count": 12,
                "coverage_complete_for_declared_online_listing_scope": True,
            },
        }), encoding="utf-8")
        (collection / "extraction-2026-12-31.json").write_text(json.dumps({
            "candidate_count_today": 12, "extracted_count": 12, "truncated": False,
        }), encoding="utf-8")
        (collection / "link-check-2026-12-31.json").write_text(json.dumps({
            "candidate_count_today": 12, "checked_count": 12, "reachable_count": 12,
            "unreachable_count": 0, "truncated": False,
        }), encoding="utf-8")

    def test_complete_online_collection_is_reported_as_editorial_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_inputs(root)
            outcomes = {name: "success" for name in (
                "collection", "link_check", "extraction", "syllabus_candidates",
                "input_audit", "historical_audit",
            )}
            report = create_status("2026-12-31", "123", "https://github.com/example/run/123", outcomes, root)
            self.assertEqual(report["workflow"]["status"], "passed")
            self.assertEqual(report["coverage"]["listing_pages_succeeded"], 49)
            self.assertEqual(report["coverage"]["unique_same_day_articles_discovered"], 12)
            self.assertEqual(report["editorial"]["status"], "awaiting_chatgpt_editorial")
            self.assertFalse(report["coverage"]["print_epaper_audited"])

    def test_missing_or_failed_source_stage_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_inputs(root)
            outcomes = {name: "success" for name in (
                "collection", "link_check", "extraction", "syllabus_candidates",
                "input_audit", "historical_audit",
            )}
            outcomes["link_check"] = "failure"
            report = create_status("2026-12-31", "123", "https://github.com/example/run/123", outcomes, root)
            self.assertEqual(report["workflow"]["status"], "blocked")
            self.assertIn("link_check", report["workflow"]["failed_or_incomplete_steps"])

    def test_existing_dated_edition_is_not_misreported_as_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_inputs(root)
            (root / "editions").mkdir()
            (root / "editions" / "2026-12-31-complete.html").write_text("<html/>", encoding="utf-8")
            outcomes = {name: "success" for name in (
                "collection", "link_check", "extraction", "syllabus_candidates",
                "input_audit", "historical_audit",
            )}
            report = create_status("2026-12-31", "123", "https://github.com/example/run/123", outcomes, root)
            self.assertEqual(report["editorial"]["status"], "published")
            self.assertTrue(report["editorial"]["published"])


if __name__ == "__main__":
    unittest.main()
