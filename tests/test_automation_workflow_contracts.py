import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AutomationWorkflowContractTests(unittest.TestCase):
    def test_quality_request_triggers_quality_artifact(self):
        workflow = (ROOT / ".github" / "workflows" / "newspaper-editorial-quality.yml").read_text(encoding="utf-8")
        self.assertIn('"quality-requests/*.json"', workflow)
        self.assertIn("scripts/quality_gate.py", workflow)
        self.assertIn("scripts/render_edition_preview.py", workflow)
        self.assertIn("newspaper-editorial-quality-${{ github.run_id }}", workflow)

    def test_approved_publication_deploys_pages_in_same_run(self):
        workflow = (ROOT / ".github" / "workflows" / "publish-approved-edition.yml").read_text(encoding="utf-8")
        self.assertIn('re.fullmatch', workflow)
        self.assertIn('publication_authorized', workflow)
        self.assertIn("pages: write", workflow)
        self.assertIn("id-token: write", workflow)
        self.assertIn("actions/deploy-pages@v4", workflow)

    def test_publication_requires_discovery_and_screening_coverage(self):
        workflow = (ROOT / ".github" / "workflows" / "publish-approved-edition.yml").read_text(encoding="utf-8")
        self.assertIn("ready_for_editorial_authorization", workflow)
        self.assertIn("screening_urls_match_extraction_urls", workflow)
        self.assertIn("collection_urls_match_extraction_urls", workflow)
        self.assertIn("link_check_urls_match_extraction_urls", workflow)
        self.assertIn("links_reachable", workflow)
        self.assertIn("discovered_candidates", workflow)
        self.assertIn("publication-readiness.json", workflow)

    def test_source_collection_does_not_run_on_code_pushes(self):
        workflow = (ROOT / ".github" / "workflows" / "newspaper-source-collection.yml").read_text(encoding="utf-8")
        self.assertNotIn("\n  push:", workflow)
        self.assertIn("schedule:", workflow)
        self.assertIn("workflow_dispatch:", workflow)

    def test_quality_gate_cannot_create_editorial_approval_or_publish(self):
        workflow = (ROOT / ".github" / "workflows" / "newspaper-editorial-quality.yml").read_text(encoding="utf-8")
        self.assertIn("publication-readiness.json", workflow)
        self.assertNotIn("publication_authorized: True", workflow)
        self.assertNotIn("gh workflow run publish-approved-edition.yml", workflow)
        self.assertNotIn("Create machine-generated publication authorization", workflow)
        self.assertIn("Enforce readiness and Wednesday special completeness", workflow)
        self.assertIn("publication_authorized", workflow)

    def test_publish_requires_human_editorial_review_status(self):
        workflow = (ROOT / ".github" / "workflows" / "publish-approved-edition.yml").read_text(encoding="utf-8")
        self.assertIn('assistant_editorial_review_passed', workflow)
        self.assertNotIn('automated_quality_gate_passed', workflow)

    def test_dashboard_distinguishes_unstarted_collection_from_collection_failure(self):
        page = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('workflow.failure_classification==="collection_not_started"', page)
        self.assertIn("Source collection did not start", page)
        self.assertIn("The workflow stopped before article collection began", page)

    def test_source_artifact_does_not_include_pdf_files(self):
        workflow = (ROOT / ".github" / "workflows" / "newspaper-source-collection.yml").read_text(encoding="utf-8")
        self.assertNotIn("collection-output/*.pdf", workflow)

    def test_source_artifact_contains_only_current_dated_packet_not_old_analyses(self):
        workflow = (ROOT / ".github" / "workflows" / "newspaper-source-collection.yml").read_text(encoding="utf-8")
        self.assertIn("chatgpt-packets/${{ steps.nepal_date.outputs.date }}.*", workflow)
        self.assertNotIn("analysis-output/**", workflow)
        self.assertNotIn("preview-output/**", workflow)
        self.assertNotIn("chatgpt-packets/**", workflow)


if __name__ == "__main__":
    unittest.main()
