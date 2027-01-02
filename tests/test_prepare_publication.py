import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("prepare_publication", ROOT / "scripts" / "prepare_publication.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class PreparePublicationTests(unittest.TestCase):
    def test_prepares_versioned_pages_and_keeps_previous_edition(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "editions").mkdir()
            (root / "specials").mkdir()
            (root / "publication").mkdir()
            (root / "editions" / "2026-12-29-complete.html").write_text("previous published edition", encoding="utf-8")
            (root / "editions" / "2026-12-30.html").write_text("legacy old edition", encoding="utf-8")
            (root / "index.html").write_text(
                '"2026-12-29":"./archive/2026-12-29.html",\n'
                '"2026-12-30":"./editions/2026-12-30.html"',
                encoding="utf-8",
            )
            main = root / "preview.html"
            main.write_text(
                '<meta name="robots" content="noindex,nofollow">'
                '<title>2026-12-30 — Loksewa Daily Preview</title>'
                '<h1>Daily Edition Preview</h1>'
                '<p>Syllabus-first newspaper analysis · Draft for editorial review</p>'
                '<div class="draft">UNPUBLISHED PREVIEW. NOT PUBLISHED</div>'
                '<article id="a1"></article>'
                '1 ARTICLES · 14-PART ANALYSIS FORMAT · NOT PUBLISHED'
                'Generated as a private GitHub Actions artifact. This preview is not deployed to GitHub Pages and is not published to Notion.',
                encoding="utf-8",
            )
            special = root / "special.html"
            special.write_text(
                '<meta name="robots" content="noindex,nofollow">'
                + '<div class="kicker">GORKHAPATRA OBJECTIVE</div>'
                + '<div class="kicker">GORKHAPATRA SUBJECTIVE</div>'
                + '<div class="kicker">FACT-CHECKING NOTES</div><table>'
                + '<pre class="source-text">१. मूल प्रश्न</pre>'
                + "<tr><td>1</td></tr></table>",
                encoding="utf-8",
            )
            record = MODULE.prepare(main, special, "2026-12-30", root)
            published = (root / "editions" / "2026-12-30-complete.html").read_text(encoding="utf-8")
            published_special = (root / "specials" / "gorkhapatra-loksewa-2026-12-30.html").read_text(encoding="utf-8")
            self.assertIn("index,follow", published)
            self.assertIn("Daily Newspaper Insights", published)
            self.assertNotIn("UNPUBLISHED PREVIEW", published)
            self.assertIn("index,follow", published_special)
            self.assertIn("./editions/2026-12-30-complete.html", (root / "index.html").read_text(encoding="utf-8"))
            self.assertEqual((root / "editions" / "2026-12-29-complete.html").read_text(encoding="utf-8"), "previous published edition")
            self.assertEqual((root / "editions" / "2026-12-30.html").read_text(encoding="utf-8"), "legacy old edition")
            self.assertTrue(record["previous_edition_preserved"])


if __name__ == "__main__":
    unittest.main()
