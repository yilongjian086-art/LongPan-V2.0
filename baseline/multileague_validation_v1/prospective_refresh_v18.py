#!/usr/bin/env python3
"""LongPan V1.8 - Automated prospective source refresh and prediction snapshot.

Downloads the latest OpenFootball 2026-27 JSON for EPL and Bundesliga,
identifies newly completed matches after the previous monitoring cutoff,
fits the frozen models (Policy A, Policy B, V1.6) on training data through
2025-26 only, and emits a complete prediction triplet CSV suitable for
appending to the V1.7.7 monitoring ledger.

No 2026-27 results are used to refit any coefficient.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs"
REPO_ROOT = ROOT.parent.parent
sys.path.insert(0, str(REPO_ROOT / "baseline" / "laliga_pipeline_v1"))
sys.path.insert(0, str(ROOT))

from longpan_engine import fit_attack_defence, score_matrix  # noqa: E402
from elo_integrated_scoreline_v17 import (  # noqa: E402
    actual_class,
    fit_elo_poisson,
    matrix_wdl,
    padded_score_brier,
    predict_lambdas,
)
from elo_season_transition_v173 import pre_match_elo_features_policy  # noqa: E402
from openfootball_ingest_v21 import parse_openfootball_json  # noqa: E402
from run_multileague_v16 import apply_aliases, load_aliases  # noqa: E402

from prospective_validation_v175 import (  # noqa: E402
    ALPHA,
    ALLOWED_UNSEEN,
    TRAIN_LAST_SEASON,
    TEST_SEASON,
    load_training,
    score_prediction,
    validate_temporal_split,
)

OPENFOOTBALL_BASE = "https://raw.githubusercontent.com/openfootball/football.json/master"
LEAGUE_FILES = {
    "epl": "2026-27/en.1.json",
    "bundesliga": "2026-27/de.1.json",
}
MODELS = {
    "policy_a_carry_forward": {"base_decay": 0.0, "absence_extra_decay": 0.0},
    "policy_b_season_regression_10": {"base_decay": 0.10, "absence_extra_decay": 0.0},
}

REQUIRED_PREDICTION_COLUMNS = [
    "model", "league", "season", "match_id", "date", "home_team", "away_team",
    "actual_score", "actual_class", "p_home_win", "p_draw", "p_away_win",
    "wdl_log_loss", "wdl_brier", "score_log_loss", "score_brier",
    "top_scoreline_correct", "matrix_sum", "wdl_sum",
]


def download_json(url: str) -> tuple[bytes, str]:
    with urlopen(url, timeout=45) as resp:
        raw = resp.read()
    if not raw:
        raise RuntimeError(f"Empty response from {url}")
    sha = hashlib.sha256(raw).hexdigest()
    return raw, sha


def load_previous_cutoff() -> str:
    manifest = OUT / "multileague_v177_snapshot_manifest.csv"
    if manifest.exists():
        df = pd.read_csv(manifest)
        if not df.empty and "cutoff" in df.columns:
            return str(df.cutoff.max())
    return "2026-12-18"


def _extract_matchday(raw_round: str | None) -> str:
    if not raw_round:
        return "unknown"
    match = re.search(r"(\d+)", str(raw_round))
    return match.group(1) if match else "unknown"


def extract_finished_matches(raw: bytes, league: str, aliases) -> pd.DataFrame:
    """Parse OpenFootball JSON and return only finished matches with canonical teams."""
    parsed = parse_openfootball_json(raw, competition=league, season=TEST_SEASON)
    rows = []
    for m in parsed:
        if m.get("status") != "finished" or m.get("home_goals") is None or m.get("away_goals") is None:
            continue
        matchday = _extract_matchday(m.get("round") or m.get("source_round"))
        date_str = pd.to_datetime(m["date"]).strftime("%Y-%m-%d")
        home = str(m["home_team"]).strip()
        away = str(m["away_team"]).strip()
        rows.append({
            "match_id_raw": f"{league}:{TEST_SEASON}:{matchday}:{date_str}:{home}:{away}",
            "league": league,
            "season": TEST_SEASON,
            "date": pd.to_datetime(m["date"]),
            "matchday": matchday,
            "home_team": home,
            "away_team": away,
            "home_goals": int(m["home_goals"]),
            "away_goals": int(m["away_goals"]),
            "source_row": m.get("source_row"),
        })
    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame(rows)
    frame = apply_aliases(frame, aliases, league)
    frame["match_id"] = (
        frame.league.astype(str) + ":"
        + frame.season.astype(str) + ":"
        + frame.matchday.astype(str) + ":"
        + frame.date.dt.strftime("%Y-%m-%d") + ":"
        + frame.home_team.astype(str) + ":"
        + frame.away_team.astype(str)
    )
    if frame.duplicated("match_id").any():
        raise AssertionError(f"{league}: duplicate match_id after alias normalization")
    return frame.sort_values(["date", "match_id"]).reset_index(drop=True)


def build_new_predictions(
    training: pd.DataFrame,
    new_test: pd.DataFrame,
    all_seasons: list[str],
) -> pd.DataFrame:
    """Generate A / B / V1.6 prediction rows for newly completed fixtures only."""
    if new_test.empty:
        return pd.DataFrame()

    prediction_rows: list[dict] = []

    for policy_name, policy in MODELS.items():
        combined = pd.concat([training, new_test], ignore_index=True)
        features = pre_match_elo_features_policy(
            combined,
            all_seasons + [TEST_SEASON],
            base_decay=float(policy["base_decay"]),
            absence_extra_decay=float(policy["absence_extra_decay"]),
        )
        enriched = combined.merge(
            features, on=["match_id", "league", "season"], how="left", validate="one_to_one"
        )
        if enriched["elo_diff_scaled"].isna().any():
            raise AssertionError(f"Missing Elo features for {policy_name}")

        train = enriched[enriched.season != TEST_SEASON].copy()
        test_enriched = enriched[enriched.season == TEST_SEASON].copy()
        validate_temporal_split(train, test_enriched)

        for league, train_league in train.groupby("league", sort=True):
            test_league = test_enriched[test_enriched.league == league].sort_values(["date", "match_id"])
            if test_league.empty:
                continue
            known = set(train_league.home_team) | set(train_league.away_team)
            unseen = sorted((set(test_league.home_team) | set(test_league.away_team)) - known)
            unexpected = set(unseen) - ALLOWED_UNSEEN.get(league, set())
            if unexpected:
                raise AssertionError(f"{league}: unexpected unseen teams {sorted(unexpected)}")

            elo_model = fit_elo_poisson(train_league, alpha=ALPHA)
            baseline_model = fit_attack_defence(
                train_league[["match_id", "season", "date", "home_team", "away_team", "home_goals", "away_goals"]],
                alpha=ALPHA,
            )
            if not baseline_model.success:
                raise RuntimeError(f"V1.6 fit failed for {league}: {baseline_model.message}")

            for row in test_league.itertuples(index=False):
                scored = score_prediction(row, elo_model, baseline_model, use_elo=True)
                prediction_rows.append({
                    "model": policy_name,
                    "league": league,
                    "season": TEST_SEASON,
                    "match_id": str(row.match_id),
                    "date": pd.Timestamp(row.date).date().isoformat(),
                    "home_team": row.home_team,
                    "away_team": row.away_team,
                    "actual_score": f"{int(row.home_goals)}-{int(row.away_goals)}",
                    "actual_class": actual_class(int(row.home_goals), int(row.away_goals)),
                    "elo_beta": float(elo_model["elo_beta"]),
                    **scored,
                })

    for league, train_league in training.groupby("league", sort=True):
        test_league = new_test[new_test.league == league].sort_values(["date", "match_id"])
        if test_league.empty:
            continue
        baseline_model = fit_attack_defence(
            train_league[["match_id", "season", "date", "home_team", "away_team", "home_goals", "away_goals"]],
            alpha=ALPHA,
        )
        if not baseline_model.success:
            raise RuntimeError(f"V1.6 fit failed for {league}")
        for row in test_league.itertuples(index=False):
            scored = score_prediction(row, None, baseline_model, use_elo=False)
            prediction_rows.append({
                "model": "v16_independent_poisson",
                "league": league,
                "season": TEST_SEASON,
                "match_id": str(row.match_id),
                "date": pd.Timestamp(row.date).date().isoformat(),
                "home_team": row.home_team,
                "away_team": row.away_team,
                "actual_score": f"{int(row.home_goals)}-{int(row.away_goals)}",
                "actual_class": actual_class(int(row.home_goals), int(row.away_goals)),
                "elo_beta": np.nan,
                **scored,
            })

    result = pd.DataFrame(prediction_rows)
    if not result.empty:
        if result.duplicated(["model", "match_id"]).any():
            raise AssertionError("Duplicate (model, match_id) in generated predictions")
        for match_id, group in result.groupby("match_id"):
            if len(group) != 3 or set(group.model) != set(MODELS) | {"v16_independent_poisson"}:
                raise AssertionError(f"{match_id}: expected exactly one A, B, and V1.6 row")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="V1.8 prospective refresh and snapshot")
    parser.add_argument(
        "--output",
        default=str(OUT / "multileague_v18_incoming_predictions.csv"),
        help="Path for the generated prediction triplet CSV",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Download and report new matches only; do not fit models",
    )
    args = parser.parse_args()

    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    all_seasons = list(config["seasons"]) + [TRAIN_LAST_SEASON]
    aliases = load_aliases(ROOT / "team_name_aliases.csv")

    previous_cutoff = load_previous_cutoff()
    print(f"Previous monitoring cutoff: {previous_cutoff}")

    source_hashes = []
    new_frames = []
    for league, rel in LEAGUE_FILES.items():
        url = f"{OPENFOOTBALL_BASE}/{rel}"
        print(f"Downloading {url} ...")
        raw, sha = download_json(url)
        source_hashes.append({"league": league, "url": url, "sha256": sha, "bytes": len(raw)})
        frame = extract_finished_matches(raw, league, aliases)
        if not frame.empty:
            new = frame[frame.date.dt.strftime("%Y-%m-%d") > previous_cutoff].copy()
            print(f"  {league}: {len(frame)} finished total, {len(new)} after cutoff")
            if not new.empty:
                new_frames.append(new)
        else:
            print(f"  {league}: no finished matches")

    if not new_frames:
        print("No new completed matches found. Nothing to predict.")
        return

    new_test = (
        pd.concat(new_frames, ignore_index=True)
        .sort_values(["league", "date", "match_id"])
        .reset_index(drop=True)
    )
    new_cutoff = new_test.date.max().date().isoformat()
    print(f"New matches: {len(new_test)}  |  proposed cutoff: {new_cutoff}")

    if args.dry_run:
        cols = ["league", "date", "matchday", "home_team", "away_team", "home_goals", "away_goals", "match_id"]
        print(new_test[cols].to_string(index=False))
        return

    print("Loading training data through 2025-26 ...")
    training, _ = load_training(config, aliases)
    print(f"Training matches: {len(training)}")

    print("Fitting frozen models and generating prediction triplets ...")
    predictions = build_new_predictions(training, new_test, all_seasons)
    if predictions.empty:
        print("No predictions generated.")
        return

    missing = [c for c in REQUIRED_PREDICTION_COLUMNS if c not in predictions.columns]
    if missing:
        raise RuntimeError(f"Missing columns: {missing}")

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    predictions[REQUIRED_PREDICTION_COLUMNS].to_csv(out_path, index=False)
    print(f"Wrote {len(predictions)} prediction rows ({predictions.match_id.nunique()} matches) to {out_path}")
    print("Source hashes:")
    for h in source_hashes:
        print(f"  {h['league']}: {h['sha256']}")
    print("\nNext: run prospective_monitoring_v177.py with --incoming this file")


if __name__ == "__main__":
    main()
