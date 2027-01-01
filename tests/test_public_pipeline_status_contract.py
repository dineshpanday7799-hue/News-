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
        self.assertIn("for attempt in 1 2 3", workflow)
        self.assertIn("Status push raced with another main-branch commit", workflow)

    def test_publishing_workflow_records_deployment_only_after_pages_succeeds(self):
        workflow = (ROOT / ".github" / "workflows" / "publish-approved-edition.yml").read_text(encoding="utf-8")
        self.assertIn("actions: write", workflow)
        deploy = workflow.index("- name: Deploy the published edition to GitHub Pages")
        receipt = workflow.index("- name: Record successful Pages deployment in the app status")
        self.assertGreater(receipt, deploy)
        self.assertIn("--record-deployment", workflow)
        self.assertIn("Refuse stale source approvals", workflow)
        self.assertIn("newer successful same-day source run", workflow)
        self.assertIn("Confirm quality artifact belongs to the approved source run", workflow)
        self.assertIn("Deployment receipt push raced with another main-branch commit", workflow)
        self.assertIn("status/$DATE-deployment.json", workflow)
        self.assertIn("gh workflow run deploy-pages.yml --ref main", workflow)

    def test_calendar_shows_live_status_and_uses_nepal_current_date(self):
        page = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="pipeline-status"', page)
        self.assertIn("./status/latest.json", page)
        self.assertIn('timeZone:"Asia/Kathmandu"', page)
        self.assertIn("let visibleMonth=new Date(Date.UTC(Number(todayPart", page)
        self.assertIn('if(key===todayKey)cell.classList.add("current")', page)
        self.assertIn("editorial.live_deployment_verified===true", page)
        self.assertIn("Notion archive:", page)
        self.assertIn("Update pending", page)
        self.assertIn("liveToday=statusEditorial.published===true&&statusEditorial.live_deployment_verified===true", page)


if __name__ == "__main__":
    unittest.main()
