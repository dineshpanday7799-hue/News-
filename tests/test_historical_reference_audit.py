import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = str(ROOT / "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
SPEC = importlib.util.spec_from_file_location("historical_reference_audit", ROOT / "scripts" / "historical_reference_audit.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class HistoricalReferenceAuditTests(unittest.TestCase):
    def test_parser_extracts_article_title_and_section_headings(self):
        parser = MODULE.EditionParser()
        parser.feed('<article id="a1"><h2>Old story</h2><h2>Key Developments</h2><p>Prior details.</p><a href="https://example.com/a">Original article</a></article>')
        self.assertEqual(len(parser.articles), 1)
        self.assertEqual(parser.articles[0]["title"], "Old story")
        self.assertEqual(parser.articles[0]["headings"][1]["text"], "Key Developments")
        self.assertEqual(parser.articles[0]["links"][0]["url"], "https://example.com/a")

    def test_similarity_does_not_claim_fact_verification(self):
        overlap, title_ratio = MODULE.similarity("Local transport service in Nepal", "Nepal local transport service")
        self.assertGreater(overlap, 0)
        self.assertGreater(title_ratio, 0)

    def test_duplicate_same_date_article_is_not_counted_twice(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "archive").mkdir()
            html = '<article><h2>Same story</h2><p>Same article text.</p><a href="https://example.com/story">Original article</a></article>'
            (root / "archive" / "2026-12-29.html").write_text(html, encoding="utf-8")
            (root / "loksewa-daily-edition-2026-12-29_2.html").write_text(html, encoding="utf-8")
            articles, editions = MODULE.load_historical_editions(root)
            self.assertEqual(len(articles), 1)
            self.assertEqual(len({x["edition"] for x in editions}), 1)

    def test_scans_all_archive_and_edition_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for folder in ("archive", "editions"):
                (root / folder).mkdir()
            (root / "archive" / "2026-12-29.html").write_text('<article><h2>Archive story</h2><p>Old facts.</p></article>', encoding="utf-8")
            (root / "editions" / "2026-12-30.html").write_text('<article><h2>Edition story</h2><p>New old facts.</p></article>', encoding="utf-8")
            articles, editions = MODULE.load_historical_editions(root)
            self.assertEqual(len(articles), 2)
            self.assertEqual(len(editions), 2)


if __name__ == "__main__":
    unittest.main()
