import json
import unittest

import pandas as pd

from prospective_monitoring_v177 import (
    append_only_predictions,
    append_snapshot_record,
    cumulative_summary,
    validate_predictions,
)

MODELS = [
    "policy_a_carry_forward",
    "policy_b_season_regression_10",
    "v16_independent_poisson",
]


def rows(match_id, match_date):
    return pd.DataFrame([{
        "model": model,
        "league": "epl",
        "season": "2026-27",
        "match_id": match_id,
        "date": match_date,
        "home_team": "Arsenal",
        "away_team": "Chelsea",
        "actual_score": "1-0",
        "actual_class": 0,
        "score_matrix_json": json.dumps([[0.05, 0.05, 0.05], [0.1, 0.1, 0.05], [0.4, 0.1, 0.1]]),
        "p_home_win": 0.6,
        "p_draw": 0.25,
        "p_away_win": 0.15,
        "wdl_log_loss": 0.5108256238,
        "wdl_brier": 0.2225,
        "score_log_loss": 2.3,
        "score_brier": 0.9,
        "top_scoreline_correct": True,
        "matrix_sum": 1.0,
        "wdl_sum": 1.0,
    } for model in MODELS])


class ProspectiveMonitoringV177Tests(unittest.TestCase):
    def setUp(self):
        self.baseline = rows("epl:2026-27:1", "2026-12-18")
        self.empty = pd.DataFrame(columns=self.baseline.columns)
        self.new = rows("epl:2026-27:2", "2026-12-19")

    def test_append_new_fixture(self):
        updated, count = append_only_predictions(
            self.baseline, self.empty, self.new,
            previous_cutoff="2026-12-18", new_cutoff="2026-12-19",
        )
        self.assertEqual(count, 1)
        self.assertEqual(len(updated), 3)
        self.assertEqual(len(self.baseline), 3)

    def test_identical_overlap_is_idempotent(self):
        first, _ = append_only_predictions(
            self.baseline, self.empty, self.new,
            previous_cutoff="2026-12-18", new_cutoff="2026-12-19",
        )
        second, count = append_only_predictions(
            self.baseline, first, self.new,
            previous_cutoff="2026-12-18", new_cutoff="2026-12-19",
        )
        self.assertEqual(count, 0)
        self.assertEqual(len(second), 3)

    def test_conflicting_prediction_is_rejected(self):
        bad = self.new.copy()
        bad["home_team"] = "Aston Villa"
        with self.assertRaisesRegex(ValueError, "Immutable prediction conflict"):
            append_only_predictions(
                self.baseline, self.new, bad,
                previous_cutoff="2026-12-18", new_cutoff="2026-12-19",
            )

    def test_backdated_new_fixture_is_rejected(self):
        old = rows("epl:old", "2026-12-17")
        with self.assertRaisesRegex(ValueError, "not later than prior cutoff"):
            append_only_predictions(
                self.baseline, self.empty, old,
                previous_cutoff="2026-12-18", new_cutoff="2026-12-19",
            )

    def test_post_cutoff_fixture_is_rejected(self):
        future = rows("epl:future", "2026-12-20")
        with self.assertRaisesRegex(ValueError, "post-cutoff match date"):
            append_only_predictions(
                self.baseline, self.empty, future,
                previous_cutoff="2026-12-18", new_cutoff="2026-12-19",
            )

    def test_incomplete_model_triplet_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "exactly one A"):
            validate_predictions(self.new.iloc[:2], "2026-12-19")

    def test_probability_sum_is_enforced(self):
        bad = self.new.copy()
        bad.loc[0, "p_home_win"] = 0.9
        with self.assertRaisesRegex(ValueError, "sum to one"):
            validate_predictions(bad, "2026-12-19")

    def test_cross_model_fixture_identity_must_match(self):
        bad = self.new.copy()
        bad.loc[0, "date"] = "2026-12-20"
        with self.assertRaisesRegex(ValueError, "cross-model date mismatch"):
            validate_predictions(bad, "2026-12-20")

    def test_score_matrix_must_be_valid_and_match_wdl(self):
        bad = self.new.copy()
        bad.loc[0, "score_matrix_json"] = json.dumps([[0.5, 0.5], [0.2, 0.2]])
        with self.assertRaisesRegex(ValueError, "Score matrix"):
            validate_predictions(bad, "2026-12-19")

    def test_actual_class_must_match_score(self):
        bad = self.new.copy()
        bad["actual_class"] = 2
        with self.assertRaisesRegex(ValueError, "actual_class does not match"):
            validate_predictions(bad, "2026-12-19")


    def test_rectangular_score_matrix_is_supported(self):
        bad = self.new.copy()
        matrix = [[0.2, 0.1, 0.1], [0.3, 0.2, 0.1]]
        bad["score_matrix_json"] = json.dumps(matrix)
        bad["p_home_win"] = 0.3
        bad["p_draw"] = 0.4
        bad["p_away_win"] = 0.3
        validate_predictions(bad, "2026-12-19")
    def test_cumulative_summary_has_league_and_overall_rows(self):
        frame = pd.concat([self.baseline, self.new], ignore_index=True)
        summary = cumulative_summary(frame)
        self.assertEqual(len(summary), 6)
        self.assertEqual(set(summary.league), {"epl", "OVERALL"})
        self.assertTrue(all(isinstance(value, str) for value in summary.model))
        overall = summary[summary.league == "OVERALL"]
        self.assertTrue((overall.matches == 2).all())

    def test_snapshot_id_is_immutable_and_cutoffs_are_monotonic(self):
        columns = [
            "snapshot_id", "cutoff", "source_sha256", "predictions_sha256",
            "matches_added", "cumulative_matches", "recorded_on",
        ]
        manifest = pd.DataFrame(columns=columns)
        first = {
            "snapshot_id": "2026-12-18-baseline",
            "cutoff": "2026-12-18",
            "source_sha256": "src-a",
            "predictions_sha256": "pred-a",
            "matches_added": 268,
            "cumulative_matches": 268,
            "recorded_on": "2026-12-19",
        }
        manifest = append_snapshot_record(manifest, first)
        self.assertEqual(len(append_snapshot_record(manifest, first)), 1)
        with self.assertRaisesRegex(ValueError, "already exists"):
            append_snapshot_record(manifest, dict(first, predictions_sha256="changed"))
        later = dict(
            first, snapshot_id="2026-12-19", cutoff="2026-12-19",
            source_sha256="src-b", predictions_sha256="pred-b",
            matches_added=1, cumulative_matches=269,
        )
        self.assertEqual(len(append_snapshot_record(manifest, later)), 2)
        with self.assertRaisesRegex(ValueError, "later than the previous"):
            append_snapshot_record(manifest, dict(later, snapshot_id="old", cutoff="2026-12-17"))


if __name__ == "__main__":
    unittest.main()
