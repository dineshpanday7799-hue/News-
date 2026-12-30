import unittest

from scripts.build_chatgpt_packet import build_packet


class ChatGPTPacketTests(unittest.TestCase):
    def test_packet_preserves_text_and_does_not_claim_publication(self):
        extraction = {
            "run_date_nepal": "2026-12-30",
            "articles": [{
                "title_from_feed": "Public administration reform",
                "source_url": "https://kathmandupost.com/example",
                "original_article_url": "https://kathmandupost.com/example",
                "source_identity_verified": True,
                "source_identity_status": "publisher_host_and_article_title_match",
                "extraction_status": "extracted",
                "word_count": 120,
                "text": "Full extracted article text.",
            }],
        }
        audit = {"results": [{
            "original_url": "https://kathmandupost.com/example",
            "eligible_for_ai_draft": True,
            "decision_reason": "source evidence passed",
        }]}
        candidates = {"articles": [{
            "article_url": "https://kathmandupost.com/example",
            "candidate_topics": [{
                "paper": "Paper 2", "section": "Governance",
                "syllabus_code": "P2-1.2",
                "official_title": "Political and administrative structures of governance",
                "matched_terms": ["administrative"],
            }],
        }]}
        historical = {
            "historical_edition_count": 2,
            "historical_html_file_count": 3,
            "historical_article_count": 12,
            "current_article_comparisons": [{
                "current_url": "https://kathmandupost.com/example",
                "closest_historical_references": [{"edition": "2026-12-29", "article_title": "Earlier report"}],
            }],
        }
        markdown, packet = build_packet(extraction, audit, candidates, historical)
        self.assertIn("Full extracted article text.", markdown)
        self.assertIn("P2-1.2", markdown)
        self.assertEqual(packet["source_evidence_ready_count"], 1)
        self.assertFalse(packet["publication_authorized"])
        self.assertFalse(packet["published"])
        self.assertFalse(packet["editorial_selection_performed"])
        self.assertFalse(packet["syllabus_relevance_decided"])
        self.assertIn("NOT a syllabus or editorial selection", markdown)
        self.assertNotIn("AI-draft eligibility", markdown)

    def test_no_syllabus_match_is_not_forced(self):
        extraction = {"run_date_nepal": "2026-12-30", "articles": [{
            "title_from_feed": "Local story", "source_url": "https://kathmandupost.com/x",
            "text": "Text", "extraction_status": "extracted",
        }]}
        markdown, packet = build_packet(extraction, {}, {}, {})
        self.assertIn("Do not force a syllabus connection.", markdown)
        self.assertEqual(packet["articles"][0]["candidate_topics"], [])

    def test_gorkhapatra_epaper_is_separate_and_keeps_issue_date(self):
        extraction = {"run_date_nepal": "2026-12-30", "articles": []}
        epaper = {
            "status": "downloaded",
            "issue_date_nepali": "२०८३ पुष १५ बुधवार",
            "pdf_url": "https://epaper.gorkhapatraonline.com/pdf/5074",
            "pdf_download_url": "https://epaper.gorkhapatraonline.com/uploads/file/issue.pdf",
            "page_count": 24,
            "extraction_status": "extracted",
            "text": "Page one of the official print issue.",
            "warnings": [],
        }
        markdown, packet = build_packet(extraction, {}, {}, {}, None, epaper)
        self.assertEqual(packet["gorkhapatra_epaper"]["issue_date_nepali"], "२०८३ पुष १५ बुधवार")
        self.assertIn("Gorkhapatra Wednesday print e-paper", markdown)
        self.assertIn("Direct PDF download: https://epaper.gorkhapatraonline.com/uploads/file/issue.pdf", markdown)
        self.assertIn("Page one of the official print issue.", markdown)
        self.assertFalse(packet["published"])


if __name__ == "__main__":
    unittest.main()
