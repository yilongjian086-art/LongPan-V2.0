import json
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = REPO_ROOT / "data" / "competition_registry_v21.json"


class CompetitionRegistryV21Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))

    def test_scope_is_phase_one_club_only(self):
        scope = self.registry["scope"]
        self.assertEqual(scope["historical_target_start_season"], "2015-16")
        self.assertTrue(scope["continuous_current_season_ingestion"])
        self.assertFalse(scope["national_team_competitions_in_scope"])

    def test_expected_competition_count_and_unique_ids(self):
        competitions = self.registry["competitions"]
        ids = [item["competition_id"] for item in competitions]
        self.assertEqual(len(competitions), 20)
        self.assertEqual(len(ids), len(set(ids)))

    def test_five_leagues_are_registered(self):
        ids = {item["competition_id"] for item in self.registry["competitions"]}
        self.assertTrue({"ENG-PL", "ESP-LL", "GER-BUN", "ITA-SA", "FRA-L1"}.issubset(ids))

    def test_all_requested_cup_families_are_registered(self):
        ids = {item["competition_id"] for item in self.registry["competitions"]}
        expected = {
            "ENG-FA", "ENG-EFL", "ENG-CS", "ESP-CDR", "ESP-SC",
            "GER-DFB", "GER-SC", "ITA-CI", "ITA-SC", "FRA-CDF",
            "FRA-TDC", "UEFA-UCL", "UEFA-UEL", "UEFA-UECL", "UEFA-SC",
        }
        self.assertTrue(expected.issubset(ids))

    def test_every_competition_has_stable_identity_and_class(self):
        allowed = set(self.registry["competition_classes"])
        for item in self.registry["competitions"]:
            self.assertTrue(item["competition_id"])
            self.assertTrue(item["name"])
            self.assertIn(item["competition_class"], allowed)
            self.assertEqual(item["provider_aliases"], {})

    def test_format_supports_knockout_details(self):
        fields = set(self.registry["fixture_format_fields"])
        required = {
            "stage_code", "round_name", "leg_number", "tie_id",
            "is_neutral_venue", "extra_time_played",
            "penalties_played", "penalties_home_score", "penalties_away_score",
            "result_status",
        }
        self.assertTrue(required.issubset(fields))


if __name__ == "__main__":
    unittest.main()
