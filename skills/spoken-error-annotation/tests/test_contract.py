import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import annotate as ann  # noqa: E402

SAMPLES = json.loads((ROOT / "examples" / "samples.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "references" / "schema.json").read_text(encoding="utf-8"))


def assert_contract(case, result):
    """Minimal structural validation against references/schema.json."""
    assert set(result) == {"items", "metrics"}, case
    assert isinstance(result["items"], list), case
    assert set(result["metrics"]) == {"words", "wpm"}, case
    assert isinstance(result["metrics"]["words"], int)
    assert result["metrics"]["wpm"] is None or isinstance(result["metrics"]["wpm"], int)
    for item in result["items"]:
        assert set(item) == {"type", "subtype", "evidence", "suggestion", "confidence"}, case
        assert item["type"] in SCHEMA["properties"]["items"]["items"]["properties"]["type"]["enum"]
        assert 0 <= item["confidence"] <= 1
        assert ann.contains(item["evidence"], case["transcript"]), (case["id"], item)
        assert not ann.format_only(item["evidence"], item["suggestion"]), (case["id"], item)


class SampleContractTests(unittest.TestCase):
    def test_ten_handwritten_samples(self):
        self.assertEqual(len(SAMPLES), 10)
        for case in SAMPLES:
            result = ann.annotate(case["transcript"], mock=True)
            assert_contract(case, result)
            self.assertEqual(len(result["items"]), case["expect_items"], case["id"])
            if "expect_suggestion" in case:
                self.assertIn(case["expect_suggestion"], [i["suggestion"] for i in result["items"]])

    def test_metrics_words_and_wpm(self):
        result = ann.annotate("I am agree with your proposal", mock=True, duration_s=6)
        self.assertEqual(result["metrics"]["words"], 6)
        self.assertEqual(result["metrics"]["wpm"], 60)

    def test_short_transcript_is_skipped(self):
        result = ann.annotate("I am agree", mock=True)
        self.assertEqual(result["items"], [])


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.config = dict(ann.DEFAULT_CONFIG)
        self.transcript = "I am agree with you and we should discuss about it"

    def test_evidence_must_be_a_substring(self):
        items = [{"type": "grammar", "subtype": "x", "evidence": "not in text",
                  "suggestion": "something", "confidence": 0.9}]
        self.assertEqual(ann.validate(items, self.transcript, self.config), [])

    def test_case_and_punctuation_insensitive_match(self):
        items = [{"type": "grammar", "subtype": "x", "evidence": "I  AM  agree.",
                  "suggestion": "I agree", "confidence": 0.9}]
        self.assertEqual(len(ann.validate(items, self.transcript, self.config)), 1)

    def test_format_only_difference_is_dropped(self):
        items = [{"type": "word", "subtype": "x", "evidence": "discuss about",
                  "suggestion": "Discuss about", "confidence": 0.9}]
        self.assertEqual(ann.validate(items, self.transcript, self.config), [])

    def test_filler_noise_is_dropped(self):
        items = [{"type": "word", "subtype": "x", "evidence": "um",
                  "suggestion": "uh", "confidence": 0.9}]
        self.assertEqual(ann.validate(items, "um I am agree", self.config), [])

    def test_low_confidence_is_dropped(self):
        items = [{"type": "grammar", "subtype": "x", "evidence": "I am agree",
                  "suggestion": "I agree", "confidence": 0.1}]
        self.assertEqual(ann.validate(items, self.transcript, self.config), [])

    def test_per_type_cap(self):
        items = [
            {"type": "grammar", "subtype": "a", "evidence": "I am agree",
             "suggestion": "I agree", "confidence": 0.9},
            {"type": "grammar", "subtype": "b", "evidence": "we should discuss",
             "suggestion": "we discussed", "confidence": 0.9},
        ]
        self.assertEqual(len(ann.validate(items, self.transcript, self.config)), 1)

    def test_total_cap(self):
        config = dict(self.config, max_per_type=5, max_items=1)
        items = [
            {"type": "grammar", "subtype": "a", "evidence": "I am agree",
             "suggestion": "I agree", "confidence": 0.9},
            {"type": "word", "subtype": "b", "evidence": "discuss about",
             "suggestion": "discuss", "confidence": 0.9},
        ]
        self.assertEqual(len(ann.validate(items, self.transcript, config)), 1)

    def test_parse_json_strips_code_fence(self):
        raw = '```json\n{"items": []}\n```'
        self.assertEqual(ann.parse_json_object(raw), {"items": []})


class CliTests(unittest.TestCase):
    def test_mock_run_matches_example_output(self):
        completed = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "annotate.py"),
             "--input", str(ROOT / "examples" / "input.json"), "--mock"],
            capture_output=True, text=True, check=True,
        )
        actual = json.loads(completed.stdout)
        expected = json.loads((ROOT / "examples" / "output.json").read_text(encoding="utf-8"))
        self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
