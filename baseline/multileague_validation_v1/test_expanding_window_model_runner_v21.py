import unittest

from expanding_window_model_runner_v21 import run_folds


def row(fid, date, home, away, score, kickoff=None, forecast=None):
    return {"fixture_id": fid, "date": date, "home_team": home, "away_team": away,
            "ft_score": score,
            "kickoff_at": kickoff or f"{date}T18:00:00+00:00",
            "forecast_at": forecast or f"{date}T12:00:00+00:00"}


def training_rows():
    rows = []
    teams = ["A", "B", "C", "D"]
    for i in range(40):
        date = f"2020-01-{(i % 28) + 1:02d}"
        home, away = teams[i % 4], teams[(i + 1) % 4]
        rows.append(row(f"tr{i}", date, home, away, [1 + (i % 2), i % 2]))
    return rows


class ExpandingWindowRunnerTests(unittest.TestCase):
    def test_generates_valid_frozen_oos_artifact(self):
        fixtures = training_rows() + [
            row("te1", "2021-02-01", "A", "B", [1, 0]),
            row("te2", "2021-02-02", "C", "D", [0, 0]),
        ]
        result = run_folds(fixtures, [{"fold_id": "f1", "train_end": "2021-01-01",
                                      "test_start": "2021-01-15", "test_end": "2021-02-03"}])
        fold = result["folds"][0]
        self.assertEqual(fold["status"], "frozen_forecasts")
        self.assertEqual(fold["test_matches"], 2)
        self.assertEqual(len(fold["forecasts"]), 2)
        self.assertTrue(fold["model_fit_performed"])

    def test_boundary_dates_purged_and_not_tested(self):
        fixtures = training_rows() + [
            row("boundary", "2021-01-15", "A", "B", [1, 0]),
            row("later", "2021-01-16", "C", "D", [0, 0]),
        ]
        result = run_folds(fixtures, [{"fold_id": "f1", "train_end": "2021-01-01",
                                      "test_start": "2021-01-15", "test_end": "2021-01-20"}])
        fold = result["folds"][0]
        self.assertEqual(fold["purged_boundary_matches"], 1)
        self.assertEqual(fold["test_matches"], 1)
        self.assertEqual(fold["forecasts"][0]["fixture_id"], "later")

    def test_rejects_forecast_time_after_kickoff(self):
        fixtures = training_rows() + [
            row("bad", "2021-02-01", "A", "B", [1, 0],
                kickoff="2021-02-01T10:00:00+00:00",
                forecast="2021-02-01T11:00:00+00:00")
        ]
        with self.assertRaisesRegex(ValueError, "strictly before"):
            run_folds(fixtures, [{"fold_id": "f1", "train_end": "2021-01-01",
                                  "test_start": "2021-01-15", "test_end": "2021-02-03"}])


if __name__ == "__main__":
    unittest.main()
