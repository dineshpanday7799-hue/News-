import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import audit_kathmandu_post_epaper as epaper


class KathmanduPostEpaperAuditTests(unittest.TestCase):
    def test_endpoint_failure_is_explicitly_blocked(self):
        with patch.object(epaper.urllib.request, "urlopen", side_effect=URLError("offline")):
            report = epaper.audit("2026-12-31")
        self.assertEqual(report["status"], "unavailable_or_unextractable")
        self.assertEqual(report["headline_reconciliation"], "blocked")
        self.assertEqual(report["full_text"], "")

    def test_wrong_content_type_is_not_mistaken_for_a_pdf(self):
        class Response:
            status = 200
            headers = {"Content-Type": "text/html"}
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit): return b"<html>login</html>"
            def geturl(self): return "https://epaper.ekantipur.com/login"
        with patch.object(epaper.urllib.request, "urlopen", return_value=Response()):
            report = epaper.audit("2026-12-31")
        self.assertEqual(report["status"], "unavailable_or_unextractable")
        self.assertIn("did not return a PDF", report["error"])


if __name__ == "__main__":
    unittest.main()
