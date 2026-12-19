import unittest
from v21_data_audit import RegistryError, audit_matches, build_team_index, normalize_team_name, resolve_team

REGISTRY = {"teams": [
    {"team_id": "ENG-LIV", "canonical_name": "Liverpool", "aliases": ["Liverpool FC", "LFC"]},
    {"team_id": "ENG-ARS", "canonical_name": "Arsenal", "aliases": ["Arsenal FC"]},
]}

def match(**overrides):
    row = {"date": "2025-08-15", "competition": "Premier League",
           "home_team": "Liverpool FC", "away_team": "Arsenal",
           "home_goals": 2, "away_goals": 1, "status": "finished"}
    row.update(overrides)
    return row

class TeamIdentityTests(unittest.TestCase):
    def test_unicode_case_and_punctuation_normalization(self):
        self.assertEqual(normalize_team_name("  ＬＩＶＥＲＰＯＯＬ-FC "), "liverpool fc")

    def test_alias_resolves_to_stable_id(self):
        self.assertEqual(resolve_team("LFC", build_team_index(REGISTRY))["team_id"], "ENG-LIV")

    def test_unknown_alias_is_not_fuzzy_matched(self):
        self.assertIsNone(resolve_team("Liverpool City", build_team_index(REGISTRY)))

    def test_ambiguous_alias_is_rejected(self):
        registry = {"teams": [
            {"team_id": "A", "canonical_name": "Alpha", "aliases": ["United"]},
            {"team_id": "B", "canonical_name": "Beta", "aliases": ["united"]}]}
        with self.assertRaises(RegistryError):
            build_team_index(registry)

class MatchAuditTests(unittest.TestCase):
    def test_canonicalizes_names_and_adds_ids(self):
        result = audit_matches([match()], REGISTRY)
        self.assertEqual(result["summary"]["accepted_rows"], 1)
        self.assertEqual(result["accepted"][0]["home_team_id"], "ENG-LIV")
        self.assertEqual(result["accepted"][0]["home_team"], "Liverpool")

    def test_unresolved_team_is_rejected(self):
        result = audit_matches([match(home_team="Liverpool City")], REGISTRY)
        self.assertIn("unresolved home team: Liverpool City", result["rejected"][0]["errors"])

    def test_partial_score_is_rejected(self):
        result = audit_matches([match(away_goals=None)], REGISTRY)
        self.assertIn("partial score: both goal fields must be present or null", result["rejected"][0]["errors"])

    def test_finished_without_score_is_rejected(self):
        result = audit_matches([match(home_goals=None, away_goals=None)], REGISTRY)
        self.assertIn("finished match has no full-time score", result["rejected"][0]["errors"])

    def test_duplicate_candidates_are_reported_not_dropped(self):
        result = audit_matches([match(), match(home_team="Liverpool", away_team="Arsenal FC")], REGISTRY)
        self.assertEqual(result["summary"]["duplicate_groups"], 1)
        self.assertEqual(result["duplicate_row_numbers"], [1, 2])
        self.assertEqual(result["summary"]["accepted_rows"], 2)

    def test_invalid_iso_date_is_rejected(self):
        result = audit_matches([match(date="not-a-date")], REGISTRY)
        self.assertIn("date must use ISO YYYY-MM-DD format", result["rejected"][0]["errors"])

if __name__ == "__main__":
    unittest.main()
