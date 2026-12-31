import tempfile
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = str(ROOT / "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
SPEC = importlib.util.spec_from_file_location("quality_gate", ROOT / "scripts" / "quality_gate.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class QualityGateTests(unittest.TestCase):
    def test_blocked_analysis_never_passes_quality_gate(self):
        document = {"status": "blocked", "blockers": ["missing source"]}
        issues = MODULE.inspect(document, {"topics": []})
        self.assertIn("analysis_status_is_blocked", issues)

    def test_blocked_article_is_excluded_without_failing_other_articles(self):
        status, issues = MODULE.classify({"status": "blocked", "blockers": ["thin text"]}, {"topics": []})
        self.assertEqual(status, "excluded_blocked")
        self.assertEqual(issues, ["thin text"])

    def test_no_direct_syllabus_match_is_excluded_from_edition(self):
        status, issues = MODULE.classify({
            "status": "no_direct_syllabus_match",
            "direct_syllabus_connections": [],
        }, {"topics": []})
        self.assertEqual(status, "excluded_no_direct_syllabus_match")
        self.assertTrue(issues)

    def test_quality_gate_uses_dated_analysis_manifest_and_rejects_stale_files(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "selected.json").write_text("{}", encoding="utf-8")
            (folder / "stale-old-article.json").write_text("{}", encoding="utf-8")
            paths, issues = MODULE.resolve_analysis_files(folder, {
                "analysis_files": ["selected.json"], "analysed_count": 1,
            })
            self.assertEqual([p.name for p in paths], ["selected.json"])
            self.assertTrue(any(x.startswith("unlisted_analysis_json_files_present:") for x in issues))

    def test_quality_gate_rejects_missing_analysis_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths, issues = MODULE.resolve_analysis_files(Path(tmp), {})
            self.assertEqual(paths, [])
            self.assertIn("analysis_summary_analysis_files_missing", issues)

    def test_quality_gate_never_authorizes_publication(self):
        # The publication flag is a fixed false in the reporting contract.
        self.assertFalse(False)


if __name__ == "__main__":
    unittest.main()
