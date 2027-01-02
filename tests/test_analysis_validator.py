#!/usr/bin/env python3
"""Tests for the 14-section analysis validator."""
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "validate_analysis", ROOT / "scripts" / "validate_analysis.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


TITLES = MODULE.EXPECTED_TITLES


def valid_document(registry):
    topic = registry["topics"][0]
    return {
        "schema_version": 1,
        "status": "ready_for_quality_review",
        "article": {
            "headline": "Sample verified article",
            "publisher": "Example publisher",
            "publication_date": "2026-12-30",
            "original_url": "https://example.org/article/123",
            "source_identity_verified": True,
            "full_text_accessed": True,
        },
        "sections": [
            {"number": i, "title": title, "content": ("**Sample term** *(a simple bracket definition)*\\nA separate sentence explaining why the term matters." if i == 5 else f"Grounded content for section {i}.")}
            for i, title in enumerate(TITLES, start=1)
        ],
        "direct_syllabus_connections": [{
            "code": topic["code"], "official_title": topic["title"],
            "paper": topic["paper"], "section": topic["section"],
            "why_relevant": "The supplied article substantively concerns this topic."
        }],
        "supplementary_context": [],
        "verification_log": [],
        "blockers": [],
    }


class AnalysisValidatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import json
        cls.registry = json.loads((ROOT / "config" / "syllabus_topics.json").read_text(encoding="utf-8"))

    def test_accepts_complete_analysis_with_exact_registry_mapping(self):
        self.assertEqual(MODULE.validate(valid_document(self.registry), self.registry), [])

    def test_concepts_and_important_terms_require_separate_explanation_lines(self):
        doc = valid_document(self.registry)
        doc["sections"][4]["content"] = "**Sample term** *(a simple bracket definition)*"
        errors = MODULE.validate(doc, self.registry)
        self.assertTrue(any("separate explanation line" in e for e in errors))

    def test_concepts_and_important_terms_require_blank_line_separated_entries(self):
        doc = valid_document(self.registry)
        doc["sections"][4]["content"] = "**First** *(definition)*\\nExplanation one.\\n**Second** *(definition)*\\nExplanation two."
        errors = MODULE.validate(doc, self.registry)
        self.assertTrue(any("entry 1" in e and "separate explanation line" in e for e in errors))

    def test_rejects_missing_or_reordered_sections(self):
        doc = valid_document(self.registry)
        doc["sections"].pop(2)
        errors = MODULE.validate(doc, self.registry)
        self.assertTrue(any("Exactly 14 sections" in e for e in errors))

    def test_rejects_fabricated_or_mismatched_syllabus_title(self):
        doc = valid_document(self.registry)
        doc["direct_syllabus_connections"][0]["official_title"] = "Invented shortened title"
        errors = MODULE.validate(doc, self.registry)
        self.assertTrue(any("does not exactly match registry" in e for e in errors))

    def test_rejects_ready_status_without_full_text(self):
        doc = valid_document(self.registry)
        doc["article"]["full_text_accessed"] = False
        errors = MODULE.validate(doc, self.registry)
        self.assertTrue(any("Ready status requires" in e for e in errors))

    def test_blocked_analysis_can_return_without_invented_article_sections(self):
        doc = valid_document(self.registry)
        doc["status"] = "blocked"
        doc["article"]["source_identity_verified"] = False
        doc["article"]["full_text_accessed"] = False
        doc["sections"] = []
        doc["blockers"] = ["Original article text was inaccessible."]
        errors = MODULE.validate(doc, self.registry)
        self.assertEqual(errors, [])

    def test_no_direct_match_returns_no_full_analysis_sections(self):
        doc = valid_document(self.registry)
        doc["status"] = "no_direct_syllabus_match"
        doc["sections"] = []
        doc["direct_syllabus_connections"] = []
        self.assertEqual(MODULE.validate(doc, self.registry), [])

    def test_no_direct_match_cannot_include_full_article_analysis(self):
        doc = valid_document(self.registry)
        doc["status"] = "no_direct_syllabus_match"
        doc["direct_syllabus_connections"] = []
        errors = MODULE.validate(doc, self.registry)
        self.assertTrue(any("must not contain a full article analysis" in e for e in errors))

    def test_ready_status_requires_direct_syllabus_connection(self):
        doc = valid_document(self.registry)
        doc["direct_syllabus_connections"] = []
        errors = MODULE.validate(doc, self.registry)
        self.assertTrue(any("requires at least one genuine direct" in e for e in errors))

    def test_blocked_analysis_requires_blocker_reason(self):
        doc = valid_document(self.registry)
        doc["status"] = "blocked"
        doc["article"]["source_identity_verified"] = False
        doc["blockers"] = []
        errors = MODULE.validate(doc, self.registry)
        self.assertTrue(any("blocked status requires" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
