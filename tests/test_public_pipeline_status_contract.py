import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PublicPipelineStatusContractTests(unittest.TestCase):
    def test_source_workflow_publishes_status_even_when_a_stage_fails(self):
        workflow = (ROOT / ".github" / "workflows" / "newspaper-source-collection.yml").read_text(encoding="utf-8")
        self.assertIn("contents: write", workflow)
        self.assertIn("actions: write", workflow)
        self.assertIn("Publish safe pipeline status to the app", workflow)
        self.assertIn("if: always()", workflow)
        self.assertIn("scripts/write_pipeline_status.py", workflow)
        self.assertIn("gh workflow run deploy-pages.yml --ref main", workflow)
        self.assertIn("editions/$DATE_NEPA-complete.html", workflow)
        self.assertIn("Preserve its existing publication evidence", workflow)

    def test_calendar_shows_live_status_and_uses_nepal_current_date(self):
        page = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="pipeline-status"', page)
        self.assertIn("./status/latest.json", page)
        self.assertIn('timeZone:"Asia/Kathmandu"', page)
        self.assertIn("let visibleMonth=new Date(Number(todayPart", page)
        self.assertIn('if(key===todayKey)cell.classList.add("current")', page)


if __name__ == "__main__":
    unittest.main()
