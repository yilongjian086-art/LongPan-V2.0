import unittest

from fixture_reconciliation_v21 import reconcile_fixtures, normalize_team_name


def row(fid, home="Manchester United", away="Chelsea", date="2025-03-01",
        competition="ENG-PL", season="2024-25", ft=(2, 1), **extra):
    value = {
        "fixture_id": fid, "competition_id": competition, "season": season,
        "kickoff_local_date": date, "home_team": home, "away_team": away,
        "full_time_score": list(ft) if ft is not None else None,
        "regulation_score": None, "extra_time_score": None, "penalties_score": None,
    }
    value.update(extra)
    return value


class FixtureReconciliationTests(unittest.TestCase):
    def test_exact_identity_and_result_agreement(self):
        result = reconcile_fixtures(
            [row("of-1")], [row("provider-1")],
            primary_source="openfootball", secondary_source="provider-x",
        )
        self.assertEqual(result["counts"]["matched_agree"], 1)
        self.assertEqual(result["records"][0]["decision"], "eligible_for_result_label_review")

    def test_explicit_alias_maps_provider_name(self):
        result = reconcile_fixtures(
            [row("of-1")],
            [row("p-1", home="Man Utd", away="Chelsea FC")],
            primary_source="openfootball", secondary_source="provider-x",
            secondary_team_aliases={"Man Utd": "Manchester United", "Chelsea FC": "Chelsea"},
        )
        self.assertEqual(result["counts"]["matched_agree"], 1)

    def test_score_conflict_is_quarantined(self):
        result = reconcile_fixtures(
            [row("of-1", ft=(2, 1))], [row("p-1", ft=(1, 1))],
            primary_source="openfootball", secondary_source="provider-x",
        )
        self.assertEqual(result["counts"]["score_conflict"], 1)
        self.assertEqual(result["records"][0]["decision"], "quarantine")

    def test_date_mismatch_does_not_fuzzy_match(self):
        result = reconcile_fixtures(
            [row("of-1")], [row("p-1", date="2025-03-02")],
            primary_source="openfootball", secondary_source="provider-x",
        )
        self.assertEqual(result["counts"]["no_secondary_match"], 1)

    def test_reversed_home_away_does_not_match(self):
        result = reconcile_fixtures(
            [row("of-1")], [row("p-1", home="Chelsea", away="Manchester United", ft=(1, 2))],
            primary_source="openfootball", secondary_source="provider-x",
        )
        self.assertEqual(result["counts"]["no_secondary_match"], 1)

    def test_ambiguous_secondary_candidates_are_quarantined(self):
        result = reconcile_fixtures(
            [row("of-1")], [row("p-1"), row("p-2")],
            primary_source="openfootball", secondary_source="provider-x",
        )
        self.assertEqual(result["counts"]["ambiguous_secondary_match"], 1)

    def test_unresolved_outcome_never_agrees_as_a_result(self):
        result = reconcile_fixtures(
            [row("of-1", ft=None)], [row("p-1", ft=(0, 0))],
            primary_source="openfootball", secondary_source="provider-x",
        )
        self.assertEqual(result["counts"]["primary_unresolved"], 1)
        self.assertEqual(result["records"][0]["decision"], "quarantine")

    def test_extra_time_and_penalties_fields_are_compared(self):
        primary = row("of-1", ft=None, regulation_score=[1, 1],
                      extra_time_score=[2, 1], penalties_score=[4, 3])
        secondary = row("p-1", ft=None, regulation_score=[1, 1],
                        extra_time_score=[2, 1], penalties_score=[4, 3])
        result = reconcile_fixtures(
            [primary], [secondary],
            primary_source="openfootball", secondary_source="provider-x",
        )
        self.assertEqual(result["counts"]["matched_agree"], 1)

    def test_invalid_score_shape_rejected(self):
        with self.assertRaises(ValueError):
            reconcile_fixtures(
                [row("of-1", ft=(2, 1))],
                [row("p-1", ft="2-1")],
                primary_source="openfootball", secondary_source="provider-x",
            )

    def test_duplicate_primary_identity_is_quarantined(self):
        result = reconcile_fixtures(
            [row("of-1"), row("of-2")], [row("p-1")],
            primary_source="openfootball", secondary_source="provider-x",
        )
        self.assertEqual(result["counts"]["duplicate_primary_identity"], 1)

    def test_sources_must_be_distinct(self):
        with self.assertRaises(ValueError):
            reconcile_fixtures([], [], primary_source="same", secondary_source="same")

    def test_team_normalization_is_not_fuzzy(self):
        self.assertEqual(normalize_team_name("Paris Saint-Germain"), "paris saint germain")
        self.assertNotEqual(normalize_team_name("PSG"), normalize_team_name("Paris Saint-Germain"))


if __name__ == "__main__":
    unittest.main()
