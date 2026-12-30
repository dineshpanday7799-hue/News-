#!/usr/bin/env python3
"""Unit tests for the conservative HTML extraction parser."""
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("extract_articles", ROOT / "scripts" / "extract_articles.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class ArticleParserTests(unittest.TestCase):
    def test_extracts_article_paragraphs_and_ignores_navigation_and_script(self):
        parser = MODULE.ArticleParser("https://example.org/story")
        parser.feed("""<!doctype html>
        <html><head><title>Example story</title>
        <meta property="og:title" content="Open Graph title">
        <link rel="canonical" href="/original-story">
        <script><article>BAD SCRIPT TEXT</article></script></head>
        <body><nav>Navigation text</nav><main><article>
        <h1>Headline</h1><p>First paragraph with meaningful reporting.</p>
        <p>Second paragraph with additional details.</p>
        </article></main></body></html>""")
        parser.close()
        self.assertIn("Headline", parser.blocks)
        self.assertIn("First paragraph with meaningful reporting.", parser.blocks)
        self.assertNotIn("Navigation text", " ".join(parser.blocks))
        self.assertNotIn("BAD SCRIPT TEXT", " ".join(parser.blocks))
        self.assertEqual(parser.canonical, "https://example.org/original-story")
        self.assertEqual(" ".join(parser.title_parts), "Example story")

    def test_handles_void_elements_without_losing_article_text(self):
        parser = MODULE.ArticleParser("https://example.org")
        parser.feed('<main><meta name="description" content="A description"><p>Readable paragraph after meta.</p></main>')
        parser.close()
        self.assertIn("Readable paragraph after meta.", parser.blocks)
        self.assertEqual(parser.meta["description"], "A description")


if __name__ == "__main__":
    unittest.main()
