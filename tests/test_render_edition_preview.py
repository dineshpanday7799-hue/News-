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


if __name__ == "__main__":
    unittest.main()
