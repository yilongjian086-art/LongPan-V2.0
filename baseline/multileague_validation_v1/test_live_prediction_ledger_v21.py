"""Regression tests for the experimental V2.1 append-only ledger."""
import tempfile
import unittest
from pathlib import Path

from live_prediction_ledger_v21 import (
    append_ledger_record,
    read_jsonl_ledger,
    validate_prediction_record,
    validate_review_record,
)


def prediction(prediction_id="p-001"):
    return {
        "record_type": "prediction",
        "prediction_id": prediction_id,
        "fixture_id": "EPL-2026-12-20-ARS-CHE",
        "competition": "EPL",
        "season": "2026-27",
        "home_team": "Arsenal",
        "away_team": "Chelsea",
        "kickoff_utc": "2026-12-20T16:30:00Z",
        "cutoff_utc": "2026-12-20T12:00:00Z",
        "created_at_utc": "2026-12-20T12:01:00Z",
        "source_snapshot_ids": ["epl-odds-001", "epl-results-001"],
        "feature_schema_version": "v2.1.0",
        "model_version": "v1.6",
        "parameter_set_hash": "sha256:abc123",
        "data_quality": "complete",
        "wdl_probabilities": {"home": 0.3, "draw": 0.6, "away": 0.1},
        "score_matrix": [[0.2, 0.1], [0.3, 0.4]],
        "abstention_reasons": [],
    }


def review(review_id="r-001", prediction_id="p-001"):
    return {
        "record_type": "review",
        "review_id": review_id,
        "prediction_id": prediction_id,
        "reviewed_at_utc": "2026-12-20T18:45:00Z",
        "actual_home_goals": 1,
        "actual_away_goals": 1,
        "actual_result": "draw",
    }


class PredictionLedgerTests(unittest.TestCase):
    def test_valid_prediction(self):
        row = prediction()
        self.assertIs(validate_prediction_record(row), row)

    def test_wdl_must_match_score_matrix(self):
        row = prediction()
        row["wdl_probabilities"]["home"] = 0.4
        row["wdl_probabilities"]["draw"] = 0.5
        with self.assertRaisesRegex(ValueError, "disagrees"):
            validate_prediction_record(row)

    def test_score_matrix_must_be_rectangular(self):
        row = prediction()
        row["score_matrix"] = [[0.2, 0.1], [0.3]]
        with self.assertRaisesRegex(ValueError, "rectangular"):
            validate_prediction_record(row)

    def test_non_finite_probability_rejected(self):
        row = prediction()
        row["score_matrix"][0][0] = float("nan")
        with self.assertRaisesRegex(ValueError, "finite"):
            validate_prediction_record(row)

    def test_utc_fields_require_timezone(self):
        row = prediction()
        row["cutoff_utc"] = "2026-12-20T12:00:00"
        with self.assertRaisesRegex(ValueError, "timezone"):
            validate_prediction_record(row)

    def test_utc_fields_reject_non_utc_offsets(self):
        row = prediction()
        row["cutoff_utc"] = "2026-12-20T13:00:00+01:00"
        with self.assertRaisesRegex(ValueError, "UTC"):
            validate_prediction_record(row)

    def test_review_must_reference_prior_prediction(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ledger.jsonl"
            with self.assertRaisesRegex(ValueError, "unknown prediction_id"):
                append_ledger_record(path, review())

    def test_review_score_and_result_must_match(self):
        row = review()
        row["actual_result"] = "home"
        with self.assertRaisesRegex(ValueError, "disagrees"):
            validate_review_record(row)

    def test_append_and_read_prediction_and_review(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ledger.jsonl"
            append_ledger_record(path, prediction())
            append_ledger_record(path, review())
            records = read_jsonl_ledger(path)
            self.assertEqual([item["record_type"] for item in records], ["prediction", "review"])

    def test_duplicate_identity_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ledger.jsonl"
            append_ledger_record(path, prediction())
            with self.assertRaisesRegex(ValueError, "duplicate"):
                append_ledger_record(path, prediction())

    def test_corrupt_existing_ledger_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ledger.jsonl"
            path.write_text("{not-json}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "invalid JSON"):
                append_ledger_record(path, prediction())

    def test_symlink_ledger_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target.jsonl"
            target.write_text("", encoding="utf-8")
            link = root / "link.jsonl"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks are unavailable on this platform")
            with self.assertRaisesRegex(ValueError, "symlink"):
                read_jsonl_ledger(link)


if __name__ == "__main__":
    unittest.main()
