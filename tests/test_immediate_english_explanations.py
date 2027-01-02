import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from add_immediate_english_explanations import annotate


class ImmediateEnglishExplanationTests(unittest.TestCase):
    def test_explanation_is_inserted_immediately_and_only_once(self):
        source = "The government began a fiscal review and discussed fiscal policy."
        updated, applied, missing = annotate(source, [["fiscal review", "a check of government income and spending"]])
        self.assertEqual(
            updated,
            "The government began a fiscal review (*a check of government income and spending*) and discussed fiscal policy.",
        )
        self.assertEqual(applied, ["fiscal review"])
        self.assertEqual(missing, [])
        second, applied_again, missing_again = annotate(updated, [["fiscal review", "a check of government income and spending"]])
        self.assertEqual(second, updated)
        self.assertEqual(applied_again, ["fiscal review (already explained)"])
        self.assertEqual(missing_again, [])

    def test_original_term_and_case_are_preserved(self):
        source = "The Constitutional Threshold was not reached."
        updated, _, missing = annotate(source, [["constitutional threshold", "the minimum number required by the Constitution"]])
        self.assertTrue(updated.startswith("The Constitutional Threshold (*the minimum number required by the Constitution*)"))
        self.assertEqual(missing, [])

    def test_all_published_articles_have_curated_annotations(self):
        config = json.loads((ROOT / "config" / "section3_english_clarity_annotations.json").read_text(encoding="utf-8"))
        annotations = config["annotations"]
        expected = {
            "2026-12-30": 10,
            "2026-12-31": 8,
            "2027-01-01": 7,
            "2027-01-02": 11,
        }
        self.assertEqual(len(annotations), 36)
        self.assertEqual(sum(len(v) for v in annotations.values()), 387)
        for date, count in expected.items():
            keys = [key for key in annotations if key.startswith(date + "/")]
            self.assertEqual(len(keys), count, date)
            for key in keys:
                self.assertTrue((ROOT / "analysis-output" / key).is_file(), key)
                self.assertGreaterEqual(len(annotations[key]), 5, key)


if __name__ == "__main__":
    unittest.main()
