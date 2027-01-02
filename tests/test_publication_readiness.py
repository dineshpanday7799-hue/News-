import json
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from publication_readiness import assess


class PublicationReadinessTests(unittest.TestCase):
    def test_missing_analysis_and_preview_never_authorizes_publication(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "2026-12-30"
            folder.mkdir()
            report = assess(folder, historical_path=Path(tmp) / "missing-history.json")
            self.assertEqual(report["decision"], "not_ready")
            self.assertFalse(report["publication_authorized"])
            self.assertFalse(report["github_pages_published"])
            self.assertFalse(report["notion_published"])
            self.assertIn("quality_gate_report_missing", report["blockers"])
            self.assertNotIn("human_editorial_approval_not_recorded", report["blockers"])
            self.assertNotIn("automatic_github_pages_publication_not_implemented", report["blockers"])
            self.assertNotIn("automatic_notion_publication_not_implemented", report["blockers"])

    def test_quality_gate_failure_is_a_blocker(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "2026-12-30"
            folder.mkdir()
            (folder / "quality-gate.json").write_text(json.dumps({
                "publication_authorized": False,
                "analysis_file_count": 1,
                "passed_count": 0,
                "failed_count": 1,
                "excluded_blocked_count": 0,
                "excluded_no_direct_match_count": 0,
                "results": [{"status": "failed", "file": "missing.json"}]
            }), encoding="utf-8")
            (folder / "analysis-summary.json").write_text(json.dumps({"published": False}), encoding="utf-8")
            report = assess(folder, historical_path=Path(tmp) / "history.json")
            self.assertIn("one_or_more_analysis_records_failed_quality_checks", report["blockers"])
            self.assertIn("no_article_passed_non_publishing_quality_checks", report["blockers"])
            self.assertFalse(report["publication_authorized"])


    def test_complete_discovery_and_screening_allows_editorial_authorization(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "2026-12-31"
            folder.mkdir()
            collection_dir = root / "collection-output"
            collection_dir.mkdir()
            url = "https://kathmandupost.com/national/2026/12/31/example"
            (collection_dir / "collection-2026-12-31.json").write_text(json.dumps({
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
            }), encoding="utf-8")
            (collection_dir / "extraction-2026-12-31.json").write_text(json.dumps({
                "candidate_count_today": 1, "truncated": False, "not_attempted_due_to_limit": 0,
                "articles": [{
                    "source_url": url, "original_article_url": url,
                    "extraction_status": "extracted", "source_identity_verified": True,
                }],
            }), encoding="utf-8")
            (collection_dir / "link-check-2026-12-31.json").write_text(json.dumps({
                "candidate_count_today": 1, "checked_count": 1, "reachable_count": 1,
                "unreachable_count": 0, "not_checked_due_to_limit": 0, "truncated": False,
                "checks": [{"url": url, "status": "reachable"}],
            }), encoding="utf-8")
            (folder / "screening-register.json").write_text(json.dumps({
                "candidate_count": 1,
                "candidates": [{
                    "original_url": url, "decision": "selected_direct_analysed",
                    "reason": "A defensible syllabus connection.",
                }],
            }), encoding="utf-8")
            article_file = folder / "01-example.json"
            article_file.write_text(json.dumps({"article": {
                "original_url": url, "source_identity_verified": True, "full_text_accessed": True,
            }}), encoding="utf-8")
            (folder / "analysis-summary.json").write_text(json.dumps({
                "selected_count": 1, "analysed_count": 1, "analysis_pending_count": 0,
                "screened_count": 1, "contextual_only_count": 0, "rejected_count": 0, "blocked_count": 0,
                "published": False,
            }), encoding="utf-8")
            (folder / "quality-gate.json").write_text(json.dumps({
                "publication_authorized": False, "analysis_file_count": 1,
                "passed_count": 1, "failed_count": 0,
                "excluded_blocked_count": 0, "excluded_no_direct_match_count": 0,
                "results": [{"status": "passed_nonpublishing_quality_checks", "file": str(article_file)}],
            }), encoding="utf-8")
            preview = root / "preview.html"
            preview.write_text("<html>private preview</html>", encoding="utf-8")
            history = root / "history.json"
            history.write_text("{}", encoding="utf-8")
            report = assess(
                folder, historical_path=history, preview_path=preview,
                collection_path=collection_dir / "collection-2026-12-31.json",
                extraction_path=collection_dir / "extraction-2026-12-31.json",
                link_check_path=collection_dir / "link-check-2026-12-31.json",
            )
            self.assertEqual(report["decision"], "ready_for_editorial_authorization", msg=json.dumps(report, ensure_ascii=False))
            self.assertEqual(report["blockers"], [])
            self.assertFalse(report["publication_authorized"])
            self.assertEqual(report["coverage_metrics"]["discovered_candidates"], 1)
            self.assertFalse(report["coverage_metrics"]["print_epaper_audited"])

    def test_unreachable_original_article_url_blocks_readiness(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "2026-12-31"
            folder.mkdir()
            collection_dir = root / "collection-output"
            collection_dir.mkdir()
            url = "https://kathmandupost.com/national/2026/12/31/example"
            (collection_dir / "extraction-2026-12-31.json").write_text(json.dumps({
                "articles": [{"source_url": url, "original_article_url": url}],
            }), encoding="utf-8")
            links = collection_dir / "link-check-2026-12-31.json"
            links.write_text(json.dumps({
                "candidate_count_today": 1, "checked_count": 1, "reachable_count": 0,
                "unreachable_count": 1, "not_checked_due_to_limit": 0, "truncated": False,
                "checks": [{"url": url, "status": "unreachable"}],
            }), encoding="utf-8")
            report = assess(
                folder, historical_path=root / "history.json",
                collection_path=collection_dir / "collection-2026-12-31.json",
                extraction_path=collection_dir / "extraction-2026-12-31.json",
                link_check_path=links,
            )
            self.assertIn("one_or_more_original_article_urls_not_reachable", report["blockers"])

    def test_cli_writes_strictly_parseable_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "2026-12-30"
            result = subprocess.run(
                [sys.executable, str(Path(__file__).resolve().parents[1] / "scripts" / "publication_readiness.py"), str(folder)],
                check=True, capture_output=True, text=True,
            )
            saved = json.loads((folder / "publication-readiness.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["decision"], "not_ready")
            self.assertFalse(saved["publication_authorized"])


if __name__ == "__main__":
    unittest.main()
