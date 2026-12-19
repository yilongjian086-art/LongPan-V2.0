import hashlib
import unittest

from match_schema_v18 import normalize_open_matchday_results, reconcile_overlapping_sources

BASE = (
    "gw,date,home,away,ft_home,ft_away,ft_result,source\n"
    "1,2026-08-21,Arsenal,Coventry,3,0,H,fixturedl\n"
    "1,2026-08-22,Hull,Man Utd,2,0,H,fixturedl\n"
    "2,2026-12-20,Spurs,Newcastle,1,1,D,fixturedl\n"
).encode()


def normalize(content=BASE, cutoff="2026-12-18"):
    return normalize_open_matchday_results(
        content,
        league="epl",
        season="2026-27",
        cutoff=cutoff,
        snapshot_id="epl-2026-27-001",
        source_url="https://raw.githubusercontent.com/example/data.csv",
        source_sha256=hashlib.sha256(content).hexdigest(),
    )


class MatchSchemaV18Tests(unittest.TestCase):
    def test_normalizes_and_excludes_post_cutoff_rows(self):
        rows, audit = normalize()
        self.assertEqual(len(rows), 2)
        self.assertEqual(audit.raw_rows, 3)
        self.assertEqual(audit.accepted_rows, 2)
        self.assertEqual(audit.excluded_after_cutoff, 1)
        self.assertEqual(rows[0]["result"], "H")
        self.assertEqual(rows[0]["provider_id"], "open-matchday")
        self.assertEqual(rows[0]["snapshot_id"], "epl-2026-27-001")

    def test_valid_canonical_dates_are_accepted(self):
        rows, audit = normalize(cutoff="2026-12-20")
        self.assertEqual(len(rows), 3)
        self.assertEqual(audit.last_match_date, "2026-12-20")

    def test_invalid_calendar_date_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "valid ISO"):
            normalize(cutoff="2026-02-30")

    def test_cutoff_requires_canonical_iso_date(self):
        with self.assertRaisesRegex(ValueError, "canonical ISO"):
            normalize(cutoff="2026-8-1")

    def test_fixture_date_requires_canonical_iso_date(self):
        content = BASE.replace(b"2026-08-21", b"20260821", 1)
        with self.assertRaisesRegex(ValueError, "canonical ISO"):
            normalize(content)

    def test_hash_mismatch_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            normalize_open_matchday_results(
                BASE, league="epl", season="2026-27", cutoff="2026-12-18",
                snapshot_id="epl-2026-27-001", source_url="https://example.test/data.csv",
                source_sha256="0" * 64,
            )

    def test_missing_provider_column_is_rejected(self):
        content = b"gw,date,home,away,ft_home,ft_away,source\n1,2026-08-21,A,B,1,0,feed\n"
        with self.assertRaisesRegex(ValueError, "ft_result"):
            normalize(content)

    def test_result_code_must_match_score(self):
        content = BASE.replace(b",3,0,H,", b",3,0,A,")
        with self.assertRaisesRegex(ValueError, "disagrees"):
            normalize(content)

    def test_duplicate_fixture_is_rejected(self):
        content = BASE.replace(
            b"2,2026-12-20,Spurs,Newcastle,1,1,D,fixturedl\n",
            b"1,2026-08-21,Arsenal,Coventry,3,0,H,fixturedl\n",
        )
        with self.assertRaisesRegex(ValueError, "duplicate fixture"):
            normalize(content)

    def test_cross_source_scores_are_corroborated(self):
        primary, _ = normalize()
        secondary = [dict(row, provider_id="independent-feed") for row in primary]
        result = reconcile_overlapping_sources(primary, secondary)
        self.assertEqual(result["corroborated_fixtures"], 2)
        self.assertEqual(result["status"], "PASS")

    def test_cross_source_score_conflict_is_rejected(self):
        primary, _ = normalize()
        secondary = [dict(row) for row in primary]
        secondary[0]["home_goals"] = 2
        with self.assertRaisesRegex(ValueError, "Cross-source score conflict"):
            reconcile_overlapping_sources(primary, secondary)


    def test_unexpected_extra_csv_fields_are_rejected(self):
        content = BASE.replace(
            b"Arsenal,Coventry,3,0,H,fixturedl",
            b"Arsenal,Coventry,3,0,H,fixturedl,unexpected",
        )
        with self.assertRaisesRegex(ValueError, "unexpected extra fields"):
            normalize(content)



if __name__ == "__main__":
    unittest.main()
