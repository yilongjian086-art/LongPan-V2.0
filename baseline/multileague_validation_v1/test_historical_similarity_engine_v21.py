"""Tests for V2.1 point-in-time similarity retrieval and leakage guards."""
import unittest

from historical_similarity_engine_v21 import (
    retrieve_similar_matches,
    validate_fixture_features,
)


def feature(value, observed="2026-12-01T10:00:00Z", snapshot="snap-1"):
    return {
        "value": value,
        "observed_at": observed,
        "source_snapshot_id": snapshot,
        "source_quality": "verified",
    }


def fixture(fixture_id, kickoff, elo=80, odds=2.0, form=10, result="home",
            cutoff="2026-12-01T12:00:00Z", competition_class="league"):
    return {
        "fixture_id": fixture_id,
        "competition": "EPL",
        "competition_class": competition_class,
        "kickoff_utc": kickoff,
        "cutoff_utc": cutoff,
        "feature_schema_version": "v2.1.0",
        "features": {
            "strength": {"elo_difference": feature(elo)},
            "market": {"opening_home_odds_difference": feature(odds)},
            "recent_form": {"form_points_last5_difference": feature(form)},
            "venue": {"venue_type": feature("home")},
            "competition": {"competition_type": feature("league")},
        },
        "outcome": {"result": result, "home_goals": 2, "away_goals": 1},
    }


class HistoricalSimilarityTests(unittest.TestCase):
    def test_future_observed_feature_rejected(self):
        row = fixture("target", "2026-12-20T15:00:00Z", result="home")
        row["features"]["market"]["opening_home_odds_difference"] = feature(
            2.0, observed="2026-12-20T13:00:00Z"
        )
        with self.assertRaisesRegex(ValueError, "after its cutoff"):
            validate_fixture_features(row)

    def test_outcome_field_cannot_be_a_feature(self):
        row = fixture("target", "2026-12-20T15:00:00Z")
        row["features"]["strength"]["actual_result"] = feature("home")
        with self.assertRaisesRegex(ValueError, "outcome-leaking"):
            validate_fixture_features(row)

    def test_nearest_matches_sorted_deterministically(self):
        target = fixture("target", "2026-12-20T15:00:00Z")
        near = fixture("near", "2026-12-10T15:00:00Z", elo=82, odds=2.1, form=11)
        far = fixture("far", "2026-12-11T15:00:00Z", elo=300, odds=4.5, form=2)
        result = retrieve_similar_matches(target, [far, near], minimum_neighbours=1)
        self.assertEqual(result["neighbours"][0]["fixture_id"], "near")
        self.assertTrue(result["evidence_sufficient"])

    def test_future_fixture_excluded(self):
        target = fixture("target", "2026-12-20T15:00:00Z")
        future = fixture("future", "2026-12-21T15:00:00Z")
        result = retrieve_similar_matches(target, [future], minimum_neighbours=1)
        self.assertEqual(result["eligible_neighbour_count"], 0)
        self.assertEqual(result["excluded_counts"]["future_or_same_fixture"], 1)

    def test_competition_class_mismatch_excluded(self):
        target = fixture("target", "2026-12-20T15:00:00Z")
        cup = fixture("cup", "2026-12-10T15:00:00Z", competition_class="cup")
        result = retrieve_similar_matches(target, [cup], minimum_neighbours=1)
        self.assertEqual(result["excluded_counts"]["competition_mismatch"], 1)

    def test_missing_outcome_excluded(self):
        target = fixture("target", "2026-12-20T15:00:00Z")
        past = fixture("past", "2026-12-10T15:00:00Z")
        del past["outcome"]
        result = retrieve_similar_matches(target, [past], minimum_neighbours=1)
        self.assertEqual(result["excluded_counts"]["missing_outcome"], 1)

    def test_insufficient_history_fails_closed(self):
        target = fixture("target", "2026-12-20T15:00:00Z")
        past = fixture("past", "2026-12-10T15:00:00Z")
        result = retrieve_similar_matches(target, [past], minimum_neighbours=20)
        self.assertEqual(result["status"], "insufficient_historical_evidence")
        self.assertFalse(result["evidence_sufficient"])

    def test_invalid_top_k_rejected(self):
        target = fixture("target", "2026-12-20T15:00:00Z")
        with self.assertRaisesRegex(ValueError, "top_k"):
            retrieve_similar_matches(target, [], top_k=51)


if __name__ == "__main__":
    unittest.main()
