import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from write_pipeline_status import create_status, record_deployment, write_latest_status


class PipelineStatusTests(unittest.TestCase):
    def make_inputs(self, root: Path):
        collection = root / "collection-output"
        collection.mkdir()
        (collection / "collection-2026-12-31.json").write_text(json.dumps({
            "overall_status": "passed",
            "website_discovery_coverage": {
                "pages_attempted": 49, "pages_succeeded": 49, "pages_failed": 0,
                "article_count": 2,
                "coverage_complete_for_declared_online_listing_scope": True,
            },
        }), encoding="utf-8")
        (collection / "extraction-2026-12-31.json").write_text(json.dumps({
            "candidate_count_today": 2, "extracted_count": 2, "truncated": False,
        }), encoding="utf-8")
        (collection / "link-check-2026-12-31.json").write_text(json.dumps({
            "candidate_count_today": 2, "checked_count": 2, "reachable_count": 2,
            "unreachable_count": 0, "truncated": False,
        }), encoding="utf-8")
        analysis = root / "analysis-output" / "2026-12-31"
        analysis.mkdir(parents=True)
        candidates = [
            {"original_url": "https://example.com/a", "decision": "selected_direct_analysed"},
            {"original_url": "https://example.com/b", "decision": "rejected"},
        ]
        (analysis / "screening-register.json").write_text(json.dumps({
            "edition_date": "2026-12-31", "candidate_count": 2, "candidates": candidates,
            "source_coverage": {"same_day_unique_articles_discovered": 2},
            "decision_counts": {"selected_direct_analysed": 1, "rejected": 1},
        }), encoding="utf-8")
        (analysis / "article-a.json").write_text("{}", encoding="utf-8")
        (analysis / "analysis-summary.json").write_text(json.dumps({
            "edition_date": "2026-12-31", "screened_count": 2, "selected_count": 1,
            "analysed_count": 1, "analysis_pending_count": 0,
            "analysis_files": ["article-a.json"],
        }), encoding="utf-8")

    def outcomes(self):
        return {name: "success" for name in (
            "collection", "link_check", "extraction", "syllabus_candidates",
            "input_audit", "historical_audit",
        )}

    def test_complete_collection_reports_editorial_stages_separately(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_inputs(root)
            report = create_status("2026-12-31", "123", "https://github.com/example/run/123", self.outcomes(), root)
            self.assertEqual(report["workflow"]["status"], "passed")
            self.assertEqual(report["coverage"]["listing_pages_succeeded"], 49)
            self.assertEqual(report["coverage"]["unique_same_day_articles_discovered"], 2)
            self.assertTrue(report["editorial"]["screening_complete"])
            self.assertTrue(report["editorial"]["analysis_complete"])
            self.assertFalse(report["editorial"]["quality_check_complete"])
            self.assertFalse(report["editorial"]["published"])
            self.assertEqual(report["editorial"]["status"], "awaiting_quality_review")
            self.assertFalse(report["coverage"]["print_epaper_audited"])


    def test_new_collection_with_more_candidates_invalidates_old_screening(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_inputs(root)
            collection_file = root / "collection-output" / "collection-2026-12-31.json"
            collection = json.loads(collection_file.read_text(encoding="utf-8"))
            collection["website_discovery_coverage"]["article_count"] = 3
            collection_file.write_text(json.dumps(collection), encoding="utf-8")
            report = create_status("2026-12-31", "123", "https://github.com/example/run/123", self.outcomes(), root)
            self.assertTrue(report["editorial"]["screening_complete"])
            self.assertTrue(report["editorial"]["analysis_complete"])
            self.assertFalse(report["editorial"]["latest_collection_matches_screening"])
            self.assertEqual(report["editorial"]["status"], "awaiting_quality_review")

    def test_wednesday_requires_dedicated_gorkhapatra_stage_to_succeed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outcomes = {name: "success" for name in (
                "collection", "link_check", "extraction", "syllabus_candidates",
                "input_audit", "historical_audit",
            )}
            outcomes["gorkhapatra_loksewa"] = "skipped"
            report = create_status("2026-12-30", "123", "https://github.com/example/run/123", outcomes, root)
            self.assertEqual(report["workflow"]["status"], "blocked")
            self.assertIn("gorkhapatra_loksewa", report["workflow"]["failed_or_incomplete_steps"])
            self.assertEqual(report["workflow"]["failure_classification"], "downstream_stage_failed")

    def test_skipped_collection_is_reported_as_not_started_not_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_inputs(root)
            outcomes = {name: "skipped" for name in (
                "collection", "link_check", "extraction", "syllabus_candidates",
                "input_audit", "historical_audit",
            )}
            report = create_status("2026-12-31", "123", "https://github.com/example/run/123", outcomes, root)
            self.assertEqual(report["workflow"]["status"], "blocked")
            self.assertFalse(report["workflow"]["collection_attempted"])
            self.assertEqual(report["workflow"]["failure_classification"], "collection_not_started")

    def test_older_status_cannot_replace_newer_dashboard_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "latest.json").write_text(json.dumps({"edition_date": "2027-01-02"}), encoding="utf-8")
            wrote = write_latest_status('{"edition_date":"2027-01-01"}', "2027-01-01", folder)
            self.assertFalse(wrote)
            latest = json.loads((folder / "latest.json").read_text(encoding="utf-8"))
            self.assertEqual(latest["edition_date"], "2027-01-02")

    def test_older_same_day_source_run_cannot_replace_newer_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "latest.json").write_text(json.dumps({
                "edition_date": "2027-01-02",
                "workflow": {"run_id": "200"},
            }), encoding="utf-8")
            payload = json.dumps({
                "edition_date": "2027-01-02",
                "workflow": {"run_id": "100"},
            })
            self.assertFalse(write_latest_status(payload, "2027-01-02", folder))
            latest = json.loads((folder / "latest.json").read_text(encoding="utf-8"))
            self.assertEqual(latest["workflow"]["run_id"], "200")

    def test_failed_source_stage_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_inputs(root)
            outcomes = self.outcomes()
            outcomes["link_check"] = "failure"
            report = create_status("2026-12-31", "123", "https://github.com/example/run/123", outcomes, root)
            self.assertEqual(report["workflow"]["status"], "blocked")
            self.assertIn("link_check", report["workflow"]["failed_or_incomplete_steps"])

    def test_html_file_alone_never_means_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_inputs(root)
            (root / "editions").mkdir()
            (root / "editions" / "2026-12-31-complete.html").write_text("<html/>", encoding="utf-8")
            report = create_status("2026-12-31", "123", "https://github.com/example/run/123", self.outcomes(), root)
            self.assertFalse(report["editorial"]["published"])
            self.assertFalse(report["editorial"]["publication_committed"])

    def test_publication_requires_matching_approval_record_and_edition(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_inputs(root)
            (root / "publication").mkdir()
            (root / "editions").mkdir()
            (root / "editions" / "2026-12-31-complete.html").write_text("<html/>", encoding="utf-8")
            (root / "publication" / "2026-12-31-approval.json").write_text(json.dumps({
                "edition_date": "2026-12-31", "publication_authorized": True,
                "editorial_review_status": "assistant_editorial_review_passed",
                "quality_run_id": "456", "source_run_id": "123",
            }), encoding="utf-8")
            (root / "publication" / "2026-12-31-publication-record.json").write_text(json.dumps({
                "edition_date": "2026-12-31", "main_page": "editions/2026-12-31-complete.html",
                "published_article_count": 1,
            }), encoding="utf-8")
            report = create_status("2026-12-31", "123", "https://github.com/example/run/123", self.outcomes(), root)
            self.assertTrue(report["editorial"]["quality_check_complete"])
            self.assertTrue(report["editorial"]["publication_committed"])
            self.assertFalse(report["editorial"]["published"])
            self.assertEqual(report["editorial"]["status"], "deployment_verification_pending")
            approval_path = root / "publication" / "2026-12-31-approval.json"
            approval = json.loads(approval_path.read_text(encoding="utf-8"))
            approval["editorial_review_status"] = "automated_quality_gate_passed"
            approval_path.write_text(json.dumps(approval), encoding="utf-8")
            automated = create_status("2026-12-31", "123", "https://github.com/example/run/123", self.outcomes(), root)
            self.assertFalse(automated["editorial"]["quality_check_complete"])
            self.assertFalse(automated["editorial"]["publication_authorized"])
            self.assertFalse(automated["editorial"]["publication_committed"])
            self.assertFalse(automated["editorial"]["published"])
            self.assertEqual(automated["editorial"]["status"], "awaiting_quality_review")

    def test_record_deployment_rejects_automated_quality_gate_as_editorial_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_inputs(root)
            for folder in ("publication", "editions", "status"):
                (root / folder).mkdir()
            (root / "editions" / "2026-12-31-complete.html").write_text("<html/>", encoding="utf-8")
            (root / "publication" / "2026-12-31-approval.json").write_text(json.dumps({
                "edition_date": "2026-12-31", "publication_authorized": True,
                "editorial_review_status": "automated_quality_gate_passed",
                "quality_run_id": "456", "source_run_id": "123",
            }), encoding="utf-8")
            (root / "publication" / "2026-12-31-publication-record.json").write_text(json.dumps({
                "edition_date": "2026-12-31", "main_page": "editions/2026-12-31-complete.html",
                "published_article_count": 1,
            }), encoding="utf-8")
            initial = create_status("2026-12-31", "123", "https://github.com/example/run/123", self.outcomes(), root)
            (root / "status" / "2026-12-31.json").write_text(json.dumps(initial), encoding="utf-8")
            with self.assertRaises(SystemExit):
                record_deployment("2026-12-31", "789", "https://example.github.io/edition.html", root)

    def test_deployment_receipt_marks_published_only_after_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_inputs(root)
            (root / "publication").mkdir()
            (root / "editions").mkdir()
            (root / "status").mkdir()
            (root / "editions" / "2026-12-31-complete.html").write_text("<html/>", encoding="utf-8")
            (root / "publication" / "2026-12-31-approval.json").write_text(json.dumps({
                "edition_date": "2026-12-31", "publication_authorized": True,
                "editorial_review_status": "assistant_editorial_review_passed",
                "quality_run_id": "456", "source_run_id": "123",
            }), encoding="utf-8")
            (root / "publication" / "2026-12-31-publication-record.json").write_text(json.dumps({
                "edition_date": "2026-12-31", "main_page": "editions/2026-12-31-complete.html",
                "published_article_count": 1,
            }), encoding="utf-8")
            initial = create_status("2026-12-31", "123", "https://github.com/example/run/123", self.outcomes(), root)
            initial["workflow"]["run_id"] = "123"
            (root / "status" / "2026-12-31.json").write_text(json.dumps(initial), encoding="utf-8")
            # Simulate the stale source-only status written before publication.
            stale = json.loads((root / "status" / "2026-12-31.json").read_text(encoding="utf-8"))
            stale["editorial"]["publication_committed"] = False
            stale["editorial"]["published"] = False
            (root / "status" / "2026-12-31.json").write_text(json.dumps(stale), encoding="utf-8")
            receipt = record_deployment("2026-12-31", "789", "https://example.github.io/edition.html", root)
            self.assertEqual(receipt["deployment_status"], "success")
            updated = json.loads((root / "status" / "latest.json").read_text(encoding="utf-8"))
            self.assertTrue(updated["editorial"]["published"])
            self.assertTrue(updated["editorial"]["live_deployment_verified"])
            self.assertEqual(updated["editorial"]["deployment_run_id"], "789")


if __name__ == "__main__":
    unittest.main()
