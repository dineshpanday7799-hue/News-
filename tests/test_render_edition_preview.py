import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = str(ROOT / "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
SPEC = importlib.util.spec_from_file_location("render_edition_preview", ROOT / "scripts" / "render_edition_preview.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class PreviewRendererTests(unittest.TestCase):
    def test_inline_markdown_escapes_html_and_keeps_verified_links(self):
        rendered = MODULE.inline('**Bold** and [source](https://example.com/a)')
        self.assertIn("<strong>Bold</strong>", rendered)
        self.assertIn('href="https://example.com/a"', rendered)
        self.assertIn('target="_self"', rendered)
        self.assertNotIn('target="_blank"', rendered)
        self.assertNotIn("<script>", MODULE.inline("<script>"))

    def test_markdown_lists_and_headings_render(self):
        rendered = MODULE.markdown_to_html("### Heading\n\n- One\n- Two")
        self.assertIn("<h3>Heading</h3>", rendered)
        self.assertIn("<ul>", rendered)
        self.assertIn("<li>Two</li>", rendered)
        callout = MODULE.markdown_to_html("<callout blue_bg>\n\n**P3-1.4 — Test topic**\n\nWhy relevant.\n</callout>")
        self.assertIn("<blockquote", callout)
        self.assertIn("P3-1.4 — Test topic", callout)
        self.assertNotIn("&lt;callout", callout)

    def test_syllabus_connections_are_each_rendered_as_green_callouts(self):
        source = (
            "**Paper I — History, Culture and Social System — P1-1.2.4 — "
            "Prevalent religions, culture, ethnicity, languages, literature and art of Nepal.**\n"
            "Why relevant: The article explains a living cultural tradition.\n\n"
            "**Paper III — Section B — Economic Issues — P3-2.2 — "
            "Major aspects of economic development: agriculture, industry and trade.**\n"
            "Why relevant: The report concerns trade and development."
        )
        formatted = MODULE.format_syllabus_connections(source)
        self.assertEqual(formatted.count('<callout color="green_bg">'), 2)
        self.assertEqual(formatted.count("</callout>"), 2)
        self.assertIn("**Paper I — History, Culture and Social System**", formatted)
        self.assertIn("**P1-1.2.4 — Prevalent religions, culture, ethnicity, languages, literature and art of Nepal.**", formatted)
        self.assertIn("**Paper III — Section B — Economic Issues**", formatted)
        rendered = MODULE.markdown_to_html(formatted)
        self.assertEqual(rendered.count('<blockquote class="callout green_bg">'), 2)
        self.assertEqual(rendered.count("<p>Why relevant:"), 2)

    def test_two_line_paper_and_topic_format_is_normalized(self):
        source = (
            "**Paper II — Section A — State and Governance**\n"
            "**P2-1.7 — State and governance: structure and functions**\n"
            "Why relevant: The article examines public institutions."
        )
        formatted = MODULE.format_syllabus_connections(source)
        self.assertIn("**Paper II — Section A — State and Governance**", formatted)
        self.assertIn("**P2-1.7 — State and governance: structure and functions**", formatted)
        self.assertEqual(formatted.count('<callout color="green_bg">'), 1)

    def test_mixed_formatted_and_plain_connections_are_both_normalized(self):
        source = (
            '<callout color="green_bg">\n**Paper I — Existing**\n\n'
            '**P1-1.1 — Existing topic**\n\nWhy relevant: Already formatted.\n</callout>\n\n'
            "**Paper III — Section B — Economic Issues — P3-2.2 — Economic development**\n"
            "Why relevant: Plain legacy mapping."
        )
        formatted = MODULE.format_syllabus_connections(source)
        self.assertEqual(formatted.count('<callout color="green_bg">'), 2)
        self.assertEqual(formatted.count("</callout>"), 2)
        self.assertIn("**Paper III — Section B — Economic Issues**", formatted)

    def test_existing_syllabus_callouts_are_not_double_wrapped(self):
        source = '<callout color="green_bg">\n**Paper I — Test**\n\n**P1-1.1 — Topic**\n\nWhy relevant: Evidence.\n</callout>'
        self.assertEqual(MODULE.format_syllabus_connections(source), source)

    def test_gorkhapatra_renderer_removes_general_news_recommendations(self):
        source = "गोरखापत्र अनलाइन शेयर गर्नुहोस्\n\n१. प्रश्नोत्तर\nउत्तर\n\nयो पनि हेर्नुहोस्\nबाढीमा अमेरिकी नागरिकको खोजी\nताजा समाचार"
        self.assertEqual(MODULE.strip_gorkhapatra_page_furniture(source), "१. प्रश्नोत्तर\nउत्तर")

    def test_gorkhapatra_preview_shows_fact_check_and_only_exam_items(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source_path = root / "gorkhapatra-loksewa-2026-12-30.json"
            source_path.write_text(json.dumps({"issue_date_anchor_nepali": "१५ पुस २०८३", "articles": [
                {"title": "वस्तुगत प्रश्नोत्तर", "material_type": "Gorkhapatra objective",
                 "url": "https://gorkhapatraonline.com/news/1", "published_date_nepali": "१५ पुस २०८३",
                 "text": "२० प्रश्न\n\nयो पनि हेर्नुहोस्\nसामान्य समाचार"},
                {"title": "चुरे विषयगत", "material_type": "Gorkhapatra subjective",
                 "url": "https://gorkhapatraonline.com/news/2", "published_date_nepali": "१५ पुस २०८३",
                 "text": "चुरे प्रश्न\n\nताजा समाचार\nसामान्य समाचार"},
                {"title": "सामान्य समाचार", "material_type": "Unclassified — review required",
                 "url": "https://gorkhapatraonline.com/news/3", "text": "यो समाचार हटाउनुपर्छ"},
            ]}, ensure_ascii=False), encoding="utf-8")
            evidence = root / "source-evidence" / "2026-12-30"
            evidence.mkdir(parents=True)
            (evidence / "gorkhapatra-objective-verification.json").write_text(json.dumps({
                "items": [{"question_number": 1, "publisher_answer": "युनिफिल",
                           "verification_status": "verified", "editorial_note": "स्रोतबाट पुष्टि"}]
            }, ensure_ascii=False), encoding="utf-8")
            (evidence / "gorkhapatra-subjective-verification.json").write_text(json.dumps({
                "verification": {"verified_facts": [{"claim": "चुरे ३७ जिल्लामा फैलिएको छ"}],
                                 "editorial_caveats": ["उचाइका तथ्यको दायरा स्पष्ट राख्नुहोस्"]}
            }, ensure_ascii=False), encoding="utf-8")
            output = root / "special.html"
            count = MODULE.render_gorkhapatra_special(source_path, output, evidence)
            rendered = output.read_text(encoding="utf-8")
            self.assertEqual(count, 2)
            self.assertIn("चुरे ३७ जिल्लामा फैलिएको छ", rendered)
            self.assertIn("युनिफिल", rendered)
            self.assertNotIn("यो समाचार हटाउनुपर्छ", rendered)
            self.assertNotIn("यो पनि हेर्नुहोस्", rendered)

    def test_preview_preserves_nepali_source_and_historical_comparison(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "2026-12-30"
            folder.mkdir()
            document = {
                "article": {
                    "headline": "Example", "publisher": "The Kathmandu Post",
                    "publication_date": "2026-12-30",
                    "original_url": "https://kathmandupost.com/news/example",
                },
                "sections": [
                    {"number": i, "title": f"Section {i}", "content": "Content"}
                    for i in range(1, 15)
                ],
            }
            article_path = folder / "01-example.json"
            article_path.write_text(json.dumps(document), encoding="utf-8")
            (folder / "quality-gate.json").write_text(json.dumps({
                "results": [{"file": str(article_path), "status": "passed_nonpublishing_quality_checks"}]
            }), encoding="utf-8")
            source_path = Path(temp) / "gorkha.json"
            nepali = "लोक सेवा तयारी सामग्री : वस्तुगत प्रश्नोत्तर"
            source_path.write_text(json.dumps({"issue_date_anchor_nepali": "१५ पुस २०८३", "articles": [
                {"title": "लोक सेवा तयारी सामग्री", "material_type": "Gorkhapatra objective",
                 "url": "https://gorkhapatraonline.com/news/1", "published_date_nepali": "१५ पुस २०८३", "text": nepali},
                {"title": "चुरे क्षेत्र", "material_type": "Gorkhapatra subjective",
                 "url": "https://gorkhapatraonline.com/news/2", "published_date_nepali": "१५ पुस २०८३", "text": "चुरे क्षेत्रको मूल पाठ"},
            ]}, ensure_ascii=False), encoding="utf-8")
            history_path = Path(temp) / "history.json"
            history_path.write_text(json.dumps({"current_article_comparisons": [{
                "current_headline": "Example",
                "historical_articles_compared": 4,
                "closest_historical_references": [{
                    "edition": "2026-12-29", "article_title": "Prior example",
                    "source_file": "archive/2026-12-29.html",
                    "text_overlap": 0.2, "title_similarity": 0.4,
                    "heading_sequence": [{"text": "Key Developments"}],
                }],
            }]}), encoding="utf-8")
            rendered, count, excluded = MODULE.render(folder, source_path, history_path)
            special_path = Path(temp) / "special.html"
            special_count = MODULE.render_gorkhapatra_special(source_path, special_path)
            special_html = special_path.read_text(encoding="utf-8")
            self.assertIn("Historical Edition Comparison", rendered)
            self.assertIn("Prior example", rendered)
            self.assertIn(nepali, special_html)
            self.assertIn("चुरे क्षेत्रको मूल पाठ", special_html)
            self.assertIn("गोरखापत्र लोकसेवा विशेष", special_html)
            self.assertEqual(count, 1)
            self.assertEqual(special_count, 2)
            self.assertEqual(excluded, [])


if __name__ == "__main__":
    unittest.main()
