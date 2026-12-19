from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from run_multileague import (
    apply_aliases,
    load_aliases,
    probabilities_from_matrix,
    read_season_json,
    score_metrics,
    strict_audit,
)
from longpan_engine import score_matrix


class MultiLeaguePipelineTests(unittest.TestCase):
    def test_reads_full_time_scores_and_audits_rows(self):
        payload = {
            "matches": [{
                "date": "2020-08-01",
                "team1": "Alpha FC",
                "team2": "Beta FC",
                "score": {"ft": [2, 1]}
            }]
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            rows, audit = read_season_json(path, "test", "2020-21")
        self.assertEqual(len(rows), 1)
        self.assertEqual(audit["source_rows"], 1)
        self.assertEqual(audit["valid_ft_rows"], 1)
        self.assertEqual(audit["issue_count"], 0)
        self.assertEqual(rows[0]["home_goals"], 2)

    def test_missing_score_is_reported_not_silently_hidden(self):
        payload = {
            "matches": [{
                "date": "2020-08-01",
                "team1": "Alpha FC",
                "team2": "Beta FC",
                "score": {"ft": None}
            }]
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            rows, audit = read_season_json(path, "test", "2020-21")
        self.assertEqual(rows, [])
        self.assertEqual(audit["issue_count"], 1)
        self.assertIn("missing full-time score", audit["issues"])

    def test_strict_audit_stops_when_season_counts_are_wrong(self):
        frame = pd.DataFrame([{
            "season": "2020-21",
            "date": pd.Timestamp("2021-01-01"),
            "home_team": "Alpha",
            "away_team": "Beta"
        }])
        cfg = {"expected_matches_per_season": 2, "expected_teams": 2}
        audit = [{
            "season": "2020-21",
            "source_rows": 1,
            "valid_ft_rows": 1,
            "issue_count": 0,
            "issues": ""
        }]
        with self.assertRaisesRegex(ValueError, "STRICT DATA AUDIT FAILED"):
            strict_audit(frame, audit, cfg)

    def test_explicit_alias_is_applied_only_to_target_league(self):
        frame = pd.DataFrame([{
            "home_team": "Man Utd",
            "away_team": "Other FC"
        }])
        aliases = {("epl", "Man Utd"): "Manchester United"}
        epl = apply_aliases(frame, aliases, "epl")
        bundesliga = apply_aliases(frame, aliases, "bundesliga")
        self.assertEqual(epl.loc[0, "home_team"], "Manchester United")
        self.assertEqual(bundesliga.loc[0, "home_team"], "Man Utd")

    def test_score_matrix_and_wdl_are_consistent(self):
        result = score_matrix(1.45, 1.10)
        probs = probabilities_from_matrix(result["matrix"])
        self.assertAlmostEqual(float(result["matrix"].sum()), 1.0, places=10)
        self.assertAlmostEqual(float(probs.sum()), 1.0, places=10)
        self.assertAlmostEqual(probs[0], result["home_win"], places=10)
        self.assertAlmostEqual(probs[1], result["draw"], places=10)
        self.assertAlmostEqual(probs[2], result["away_win"], places=10)

    def test_metrics_are_finite(self):
        probabilities = pd.DataFrame([
            [0.55, 0.25, 0.20],
            [0.30, 0.35, 0.35]
        ]).to_numpy()
        metrics = score_metrics(probabilities, pd.Series([0, 2]).to_numpy())
        self.assertTrue(all(pd.notna(value) for value in metrics.values()))
        self.assertGreaterEqual(metrics["log_loss"], 0.0)


if __name__ == "__main__":
    unittest.main()
