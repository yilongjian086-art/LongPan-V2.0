import unittest

import pandas as pd

from audit_elo_season_boundaries_v172 import season_boundary_audit
from elo_integrated_scoreline_v17 import update_elo


class EloSeasonBoundaryAuditTests(unittest.TestCase):
    def sample_matches(self):
        return pd.DataFrame([
            {"league": "x", "season": "2015-16", "date": "2015-08-01", "match_id": "a1", "home_team": "A", "away_team": "B", "home_goals": 3, "away_goals": 0},
            {"league": "x", "season": "2016-17", "date": "2016-08-01", "match_id": "b1", "home_team": "C", "away_team": "D", "home_goals": 1, "away_goals": 0},
            {"league": "x", "season": "2017-18", "date": "2017-08-01", "match_id": "c1", "home_team": "A", "away_team": "E", "home_goals": 0, "away_goals": 1},
        ])

    def test_first_seen_teams_receive_neutral_rating(self):
        audit = season_boundary_audit(self.sample_matches(), ["2015-16", "2016-17", "2017-18"])
        rows = audit[(audit.season == "2016-17") & (audit.team.isin(["C", "D"]))]
        self.assertTrue((rows.elo_rating_at_season_start == 1500.0).all())
        self.assertTrue((rows.entry_status == "new_to_dataset").all())

    def test_returning_team_carries_last_rating_without_offseason_decay(self):
        audit = season_boundary_audit(self.sample_matches(), ["2015-16", "2016-17", "2017-18"])
        first = audit[(audit.season == "2015-16") & (audit.team == "A")].iloc[0]
        returned = audit[(audit.season == "2017-18") & (audit.team == "A")].iloc[0]
        self.assertEqual(returned.entry_status, "returning_after_gap")
        self.assertEqual(returned.seasons_since_last_appearance, 2)
        ratings = {"A": 1500.0, "B": 1500.0}
        update_elo(ratings, "A", "B", 0)
        self.assertAlmostEqual(returned.elo_rating_at_season_start, ratings["A"])
        self.assertEqual(returned.rating_policy, "carry_forward_without_offseason_decay")

    def test_continuous_team_is_marked_as_continuous(self):
        frame = pd.DataFrame([
            {"league": "x", "season": "2015-16", "date": "2015-08-01", "match_id": "m1", "home_team": "A", "away_team": "B", "home_goals": 1, "away_goals": 0},
            {"league": "x", "season": "2016-17", "date": "2016-08-01", "match_id": "m2", "home_team": "A", "away_team": "C", "home_goals": 0, "away_goals": 0},
        ])
        audit = season_boundary_audit(frame, ["2015-16", "2016-17"])
        row = audit[(audit.season == "2016-17") & (audit.team == "A")].iloc[0]
        self.assertEqual(row.entry_status, "continuous")
        self.assertTrue(bool(row.team_played_in_previous_season))

    def test_duplicate_team_season_records_are_not_created(self):
        audit = season_boundary_audit(self.sample_matches(), ["2015-16", "2016-17", "2017-18"])
        self.assertFalse(audit.duplicated(["league", "season", "team"]).any())


if __name__ == "__main__":
    unittest.main()
