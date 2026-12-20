import unittest

from walkforward_scoring_runner_v21 import score_artifact, evaluate_artifacts
from pathlib import Path
import json
import tempfile


def fixture(fid="fx1", kickoff="2026-01-10T15:00:00+00:00"):
    return {
        "fixture_id": fid,
        "forecast_at": "2026-01-10T12:00:00+00:00",
        "kickoff_at": kickoff,
        "actual_home_goals": 1,
        "actual_away_goals": 0,
        "score_matrix": [[0.2, 0.1], [0.6, 0.1]],
    }


class WalkforwardScoringRunnerTests(unittest.TestCase):
    def test_scores_frozen_fold_and_labels_non_fit(self):
        report = score_artifact({"status": "frozen_forecasts", "fold_id": "f1",
                                 "forecasts": [fixture()]})
        self.assertEqual(report["n"], 1)
        self.assertGreaterEqual(report["wdl_accuracy"], 0)
        self.assertLessEqual(report["wdl_accuracy"], 1)

    def test_rejects_wrong_artifact_status(self):
        with self.assertRaisesRegex(ValueError, "artifact_status"):
            score_artifact({"status": "manifest_only_not_a_backtest",
                            "fold_id": "f1", "forecasts": [fixture()]})

    def test_rejects_duplicate_fixture_ids(self):
        with self.assertRaisesRegex(ValueError, "duplicate_fixture_id"):
            score_artifact({"status": "frozen_forecasts", "fold_id": "f1",
                            "forecasts": [fixture(), fixture()]})

    def test_rejects_forecast_after_kickoff(self):
        row = fixture()
        row["forecast_at"] = "2026-01-10T16:00:00+00:00"
        with self.assertRaisesRegex(ValueError, "strictly before"):
            score_artifact({"status": "forecast_artifact", "fold_id": "f1",
                            "forecasts": [row]})

    def test_pooled_is_match_weighted(self):
        one = {"status": "frozen_forecasts", "fold_id": "small",
               "forecasts": [fixture("a")]}
        many = {"status": "frozen_forecasts", "fold_id": "large",
                "forecasts": [fixture("b"), fixture("c"), fixture("d")]}
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for i, payload in enumerate((one, many)):
                p = Path(tmp) / f"{i}.json"
                p.write_text(json.dumps(payload), encoding="utf-8")
                paths.append(p)
            report = evaluate_artifacts(paths)
            self.assertEqual(report["pooled_match_weighted"]["n"], 4)
            self.assertEqual(report["fold_count"], 2)


if __name__ == "__main__":
    unittest.main()
