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
        self.assertNotIn("<script>", MODULE.inline("<script>"))

    def test_markdown_lists_and_headings_render(self):
        rendered = MODULE.markdown_to_html("### Heading\n\n- One\n- Two")
        self.assertIn("<h3>Heading</h3>", rendered)
        self.assertIn("<ul>", rendered)
        self.assertIn("<li>Two</li>", rendered)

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
