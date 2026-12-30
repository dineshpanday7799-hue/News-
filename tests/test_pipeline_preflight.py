from __future__ import annotations
import importlib.util
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "pipeline_preflight.py"
SPEC = importlib.util.spec_from_file_location("pipeline_preflight", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

class PipelinePreflightTests(unittest.TestCase):
    def _run_in(self, root: Path):
        previous = Path.cwd()
        try:
            os.chdir(root)
            output = StringIO()
            with redirect_stdout(output):
                result = MODULE.main()
        finally:
            os.chdir(previous)
        report = json.loads((root / "collection-output/pipeline-preflight.json").read_text(encoding="utf-8"))
        summary = (root / "collection-output/preflight-summary.md").read_text(encoding="utf-8")
        return result, report, summary

    def test_zero_cost_mode_needs_no_paid_api_or_notion_secrets(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for relative in MODULE.REQUIRED_FILES.values():
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("test", encoding="utf-8")
            with patch.dict(os.environ, {"OPENAI_API_KEY": "", "NOTION_API_KEY": "", "NOTION_PARENT_PAGE_ID": ""}, clear=False):
                result, report, summary = self._run_in(root)
            self.assertEqual(result, 0)
            self.assertEqual(report["status"], "zero_cost_chatgpt_assisted_mode_ready")
            self.assertFalse(report["external_credentials"]["paid_openai_api_key_required"])
            self.assertFalse(report["external_credentials"]["notion_api_secret_required_in_github"])
            self.assertTrue(all(report["local_checks"].values()))
            self.assertTrue(summary.startswith("# Newspaper pipeline preflight\n"))
            self.assertIn("- Paid OpenAI API key: not required and not used.", summary)
            self.assertNotIn("\\n", summary)

    def test_missing_repository_file_fails_preflight(self):
        with tempfile.TemporaryDirectory() as temp:
            result, report, _ = self._run_in(Path(temp))
            self.assertEqual(result, 1)
            self.assertEqual(report["status"], "failed_local_preflight")
            self.assertTrue(report["local_failures"])

if __name__ == "__main__":
    unittest.main()
