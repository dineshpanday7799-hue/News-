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
            self.assertIn("human_editorial_approval_not_recorded", report["blockers"])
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
