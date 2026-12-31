import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import audit_kathmandu_post_epaper as epaper


class KathmanduPostEpaperAuditTests(unittest.TestCase):
    def test_no_pdf_means_manual_access_required_without_network_access(self):
        report = epaper.audit("2026-12-31", None)
        self.assertEqual(report["status"], "manual_access_required")
        self.assertEqual(report["headline_reconciliation"], "blocked")
        self.assertEqual(report["full_text"], "")

    def test_non_pdf_upload_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "not-a-pdf.pdf"
            path.write_bytes(b"<html>login</html>")
            report = epaper.audit("2026-12-31", path)
        self.assertEqual(report["status"], "invalid_pdf")
        self.assertEqual(report["headline_reconciliation"], "blocked")


if __name__ == "__main__":
    unittest.main()
