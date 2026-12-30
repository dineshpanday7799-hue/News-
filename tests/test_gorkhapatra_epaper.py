import unittest
from scripts.collect_gorkhapatra_epaper import classify_text_layer, find_latest_issue, resolve_pdf_download_url

class GorkhapatraEpaperTests(unittest.TestCase):
    def test_latest_wednesday_issue_date_and_pdf_url_are_preserved(self):
        html = '<a href="/pdf/5074?file=issue.pdf">२०८३ पुष १५ बुधवार</a><a href="/pdf/5068">२०८३ पुष ८ बुधवार</a>'
        issue = find_latest_issue(html)
        self.assertEqual(issue["issue_date_nepali"], "२०८३ पुष १५ बुधवार")
        self.assertEqual(issue["pdf_url"], "https://epaper.gorkhapatraonline.com/pdf/5074?file=issue.pdf")
    def test_does_not_fall_back_if_latest_issue_is_not_wednesday(self):
        html = '<a href="/pdf/5075">२०८३ पुष १६ बिहीबार</a><a href="/pdf/5074">२०८३ पुष १५ बुधवार</a>'
        with self.assertRaisesRegex(ValueError, "Newest listed issue"):
            find_latest_issue(html)
    def test_resolves_direct_pdf_path_from_viewer_file_parameter(self):
        viewer = "https://epaper.gorkhapatraonline.com/pdf/5074?file=%2Fuploads%2Ffile%2F2026%2F12%2Fissue.pdf"
        self.assertEqual(
            resolve_pdf_download_url(viewer),
            "https://epaper.gorkhapatraonline.com/uploads/file/2026/12/issue.pdf",
        )

    def test_rejects_legacy_font_gibberish_as_unreadable(self):
        legacy_text = ("This is Latin-encoded legacy font text " * 200) + "नेपाली"
        status, ratio, count = classify_text_layer(legacy_text)
        self.assertEqual(status, "legacy_font_encoding_unreadable_requires_manual_review")
        self.assertGreater(count, 1000)
        self.assertLess(ratio, 0.20)

    def test_accepts_searchable_devanagari_text(self):
        nepali_text = "नेपालको संविधान, संघीयता र सार्वजनिक प्रशासन। " * 100
        status, ratio, count = classify_text_layer(nepali_text)
        self.assertEqual(status, "extracted")
        self.assertGreater(ratio, 0.20)

    def test_missing_pdf_link_is_blocked(self):
        with self.assertRaisesRegex(ValueError, "No dated PDF"):
            find_latest_issue("<html>No issue link</html>")

if __name__ == "__main__":
    unittest.main()
