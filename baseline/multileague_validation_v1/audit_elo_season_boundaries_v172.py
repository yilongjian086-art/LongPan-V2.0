from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs"
sys.path.insert(0, str(ROOT))
from elo_integrated_scoreline_v17 import INITIAL_RATING, pre_match_elo_features, update_elo  # noqa: E402


def season_boundary_audit(matches: pd.DataFrame, seasons: list[str]) -> pd.DataFrame:
    required = {"league", "season", "date", "match_id", "home_team", "away_team", "home_goals", "away_goals"}
    missing = required - set(matches.columns)
    if missing:
        raise ValueError(f"Missing season-boundary fields: {sorted(missing)}")
    rows = []
    for league, league_matches in matches.groupby("league", sort=True):
        ratings: dict[str, float] = {}
        last_seen_season: dict[str, str] = {}
        last_seen_date: dict[str, pd.Timestamp] = {}
        previous_season_end = None
        for season_index, season in enumerate(seasons):
            current = league_matches[league_matches.season == season].copy()
            if current.empty:
                raise ValueError(f"{league}/{season}: no matches in audited data.")
            current["date"] = pd.to_datetime(current["date"], errors="raise")
            season_start = current.date.min()
            season_end = current.date.max()
            teams = sorted(set(current.home_team) | set(current.away_team))
            previous_teams = {
                team for team, last_season in last_seen_season.items()
                if last_season == (seasons[season_index - 1] if season_index > 0 else None)
            }
            offseason_gap_days = (
                int((season_start - previous_season_end).days)
                if previous_season_end is not None else None
            )
            for team in teams:
                last_season = last_seen_season.get(team)
                gap = (season_index - seasons.index(last_season)) if last_season in seasons else None
                if last_season is None:
                    status = "new_to_dataset"
                elif last_season == (seasons[season_index - 1] if season_index > 0 else None):
                    status = "continuous"
                else:
                    status = "returning_after_gap"
                rows.append({
                    "league": league,
                    "season": season,
                    "season_index": season_index,
                    "season_start": season_start.date().isoformat(),
                    "season_end": season_end.date().isoformat(),
                    "offseason_gap_days_from_previous_season": offseason_gap_days,
                    "team": team,
                    "elo_rating_at_season_start": float(ratings.get(team, INITIAL_RATING)),
                    "rating_offset_from_neutral": float(ratings.get(team, INITIAL_RATING) - INITIAL_RATING),
                    "last_seen_season": last_season or "",
                    "seasons_since_last_appearance": gap,
                    "entry_status": status,
                    "team_played_in_previous_season": team in previous_teams,
                    "rating_policy": "carry_forward_without_offseason_decay" if last_season else "initialize_at_1500",
                })

            # Update the rating ledger chronologically. Same-date fixtures all
            # share the pre-date ratings; updates happen only after the date.
            ordered = current.sort_values(["date", "match_id"])
            for _, day in ordered.groupby("date", sort=True):
                updates = []
                for row in day.itertuples(index=False):
                    outcome = 0 if row.home_goals > row.away_goals else (1 if row.home_goals == row.away_goals else 2)
                    updates.append((row.home_team, row.away_team, outcome))
                for home, away, outcome in updates:
                    update_elo(ratings, home, away, outcome)
            for team in teams:
                last_seen_season[team] = season
                last_seen_date[team] = season_end
            previous_season_end = season_end

    result = pd.DataFrame(rows)
    if result.duplicated(["league", "season", "team"]).any():
        raise AssertionError("Duplicate team-season boundary records.")
    return result


def main():
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    matches = pd.read_csv(OUT / "multileague_v16_matches_clean.csv", parse_dates=["date"])
    matches["match_id"] = matches.match_id.astype(str)
    # Rebuild the same causal rating path used by V1.7. The boundary ledger is
    # independently checked against the pre-match feature generator.
    audit = season_boundary_audit(matches, config["seasons"])
    features = []
    for _, group in matches.groupby("league", sort=True):
        features.append(pre_match_elo_features(group))
    pre = pd.concat(features, ignore_index=True)
    first_date = matches.groupby(["league", "season"]).date.min().rename("season_start").reset_index()
    first_ids = matches.merge(first_date, on=["league", "season"], how="left")
    first_ids = first_ids[first_ids.date == first_ids.season_start][
        ["league", "season", "match_id", "home_team", "away_team"]
    ]
    first_feature = first_ids.merge(pre, on="match_id", how="left", validate="one_to_one")
    boundary_lookup = audit.set_index(["league", "season", "team"])["elo_rating_at_season_start"]
    if first_feature.empty:
        raise AssertionError("Could not find first-date pre-match Elo features.")
    for row in first_feature.itertuples(index=False):
        expected_home = float(boundary_lookup.loc[(row.league, row.season, row.home_team)])
        expected_away = float(boundary_lookup.loc[(row.league, row.season, row.away_team)])
        if abs(float(row.elo_home_pre) - expected_home) > 1e-9:
            raise AssertionError("Home pre-match Elo does not match season-boundary ledger.")
        if abs(float(row.elo_away_pre) - expected_away) > 1e-9:
            raise AssertionError("Away pre-match Elo does not match season-boundary ledger.")

    OUT.mkdir(exist_ok=True)
    audit.to_csv(OUT / "multileague_v172_season_boundary_audit.csv", index=False)
    summary = audit.groupby(["league", "season"], sort=True).agg(
        teams=("team", "count"),
        continuous_teams=("team_played_in_previous_season", "sum"),
        returning_after_gap=("entry_status", lambda x: int((x == "returning_after_gap").sum())),
        new_to_dataset=("entry_status", lambda x: int((x == "new_to_dataset").sum())),
        preseason_rating_mean=("elo_rating_at_season_start", "mean"),
        preseason_rating_std=("elo_rating_at_season_start", "std"),
        preseason_rating_min=("elo_rating_at_season_start", "min"),
        preseason_rating_max=("elo_rating_at_season_start", "max"),
        mean_abs_rating_offset=("rating_offset_from_neutral", lambda x: x.abs().mean()),
        offseason_gap_days=("offseason_gap_days_from_previous_season", "first"),
    ).reset_index()
    summary.to_csv(OUT / "multileague_v172_season_boundary_summary.csv", index=False)

    report = [
        "# LongPan V1.7.2 - Elo season-boundary and team-entry audit",
        "",
        "## Scope",
        "- Audit only; no Elo settings or model parameters are changed.",
        "- Ratings are replayed from the historical match table in chronological order using the V1.7 update rule.",
        "- For each season, record every participating team's rating immediately before its first match of that season.",
        "- Identify continuous teams, teams returning after an absence, and teams never previously seen in the league dataset.",
        "- No offseason decay/regression is applied in the current Elo implementation; this audit measures the resulting carried ratings.",
        "",
        "## Season-level boundary summary",
        summary.to_string(index=False),
        "",
        "## Team-level season-start ledger",
        audit.to_string(index=False),
        "",
        "## Interpretation guardrails",
        "- A returning team retains its last rating from its previous appearance; this can be stale if it missed one or more seasons.",
        "- A team never previously seen in the league dataset receives the neutral 1500 rating. This is not necessarily the same as a newly promoted team's true top-flight strength.",
        "- This audit does not establish that offseason regression or a different promoted-team prior would improve forecasts.",
        "- Any alternative carryover or promoted-team prior must be specified before a new untouched time-out test; do not tune it on V1.7 OOS seasons.",
        "",
        "## Decision",
        "Keep current Elo settings unchanged and keep V1.6 as production. Use this ledger to define a separate, pre-registered experiment only if a material season-boundary issue is confirmed.",
    ]
    (ROOT / "V1_7_2_ELO_SEASON_BOUNDARY_AUDIT_REPORT.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
