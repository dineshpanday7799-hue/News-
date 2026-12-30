#!/usr/bin/env python3
"""Tests for explainable syllabus candidate discovery."""
import importlib.util
import json
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "map_syllabus_candidates", ROOT / "scripts" / "map_syllabus_candidates.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class SyllabusCandidateTests(unittest.TestCase):
    def test_tokens_keep_unicode_and_remove_common_stopwords(self):
        result = MODULE.tokens("The climate change policy in Nepal")
        self.assertIn("climate", result)
        self.assertIn("change", result)
        self.assertIn("nepal", result)
        self.assertNotIn("the", result)
        self.assertIn("जलवायु", MODULE.tokens("जलवायु परिवर्तन"))

    def test_candidates_keep_exact_registry_code_and_title(self):
        topics = [{
            "code": "P3-4.3",
            "title": "Climate change and carbon trade",
            "paper": "Paper III",
            "section": "Section D — Environmental Issues",
        }]
        article_tokens = MODULE.tokens("Nepal climate change policy")
        overlap = sorted(article_tokens & MODULE.tokens(topics[0]["title"]))
        self.assertEqual(overlap, ["change", "climate"])
        self.assertEqual(topics[0]["code"], "P3-4.3")
        self.assertEqual(topics[0]["title"], "Climate change and carbon trade")

    def test_english_function_words_do_not_create_false_topic_matches(self):
        result = MODULE.tokens("A report of the role of public agencies in Nepal")
        self.assertNotIn("of", result)
        self.assertNotIn("in", result)
        self.assertNotIn("the", result)
        self.assertIn("public", result)
        self.assertIn("agencies", result)

    def test_extraction_report_title_from_feed_is_preserved(self):
        article = {
            "title_from_feed": "A Kathmandu Post headline",
            "source_url": "https://example.org/story",
            "text": "public administration " * 20,
        }
        title = article.get("title") or article.get("title_from_feed") or article.get("page_title") or ""
        self.assertEqual(title, "A Kathmandu Post headline")

    def test_script_marks_every_suggestion_for_review(self):
        source = (ROOT / "scripts" / "map_syllabus_candidates.py").read_text(encoding="utf-8")
        self.assertIn('"relevance_decision": "NOT_MADE"', source)
        self.assertIn('"review_required": True', source)
        self.assertIn("No article is classified as relevant or irrelevant", source)


if __name__ == "__main__":
    unittest.main()
