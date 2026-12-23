#!/usr/bin/env python3
"""
LongPan Multi-League V1.8 Extension with Full Real-time Elo Differential

Computes causal pre-match Elo ratings from archived historical data,
then produces Elo-fused Poisson predictions suitable for the monitoring ledger.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

try:
    from elo_integrated_scoreline_v17 import (
        INITIAL_RATING,
        HOME_ADVANTAGE_ELO,
        ELO_SCALE,
        pre_match_elo_features,
        fit_elo_poisson,
        predict_lambdas,
        update_elo,
        actual_class,
    )
    from longpan_engine import score_matrix
    HAS_ELO = True
except ImportError as e:
    print(f"Elo engine import failed: {e}")
    HAS_ELO = False

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"


def load_league_matches(league_key: str, seasons: list[str]) -> pd.DataFrame:
    rows = []
    for season in seasons:
        path = DATA / f"{league_key}_{season}.json"
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        for m in data.get("matches", []):
            score = m.get("score", {})
            ft = score.get("ft")
            if not isinstance(ft, list) or len(ft) != 2:
                continue
            rows.append({
                "league": league_key,
                "season": season,
                "date": m.get("date"),
                "home_team": m.get("team1", "").strip(),
                "away_team": m.get("team2", "").strip(),
                "home_goals": int(ft[0]),
                "away_goals": int(ft[1]),
                "match_id": f"{league_key}:{season}:{m.get('date')}:{m.get('team1')}:{m.get('team2')}",
            })
    return pd.DataFrame(rows)


def current_elo_ratings(matches: pd.DataFrame, as_of_date: str) -> dict[str, float]:
    """Compute Elo ratings immediately before as_of_date (causal)."""
    if matches.empty:
        return {}
    frame = matches.copy()
    frame["date"] = pd.to_datetime(frame["date"])
    frame = frame[frame["date"] < as_of_date].sort_values(["date", "match_id"])
    ratings: dict[str, float] = {}
    for _, day in frame.groupby("date", sort=True):
        updates = []
        for row in day.itertuples(index=False):
            updates.append((row.home_team, row.away_team, actual_class(int(row.home_goals), int(row.away_goals))))
        for home, away, outcome in updates:
            update_elo(ratings, home, away, outcome)
    return ratings


def run_full_elo_pipeline(league_key: str, train_seasons: list[str], cutoff: str, fixtures: list[dict]) -> list[dict]:
    if not HAS_ELO:
        return []

    matches = load_league_matches(league_key, train_seasons)
    if matches.empty:
        print(f"No training matches for {league_key}")
        return []

    matches["date"] = pd.to_datetime(matches["date"])
    train = matches[matches["date"] <= cutoff].copy()
    print(f"  Training on {len(train)} matches up to {cutoff}")

    features = pre_match_elo_features(train)
    enriched = train.merge(features, on="match_id", how="left")
    model = fit_elo_poisson(enriched, alpha=0.08)
    print(f"  Fitted Elo beta={model['elo_beta']:.3f}")

    rows = []
    for fix in fixtures:
        ratings = current_elo_ratings(matches, fix["date"])
        rh = ratings.get(fix["home"], INITIAL_RATING)
        ra = ratings.get(fix["away"], INITIAL_RATING)
        elo_diff = rh - ra
        elo_diff_scaled = elo_diff / ELO_SCALE
        lh, la = predict_lambdas(model, fix["home"], fix["away"], elo_diff_scaled)
        scored = score_matrix(lh, la)
        matrix = scored["matrix"]
        wdl = [float(np.tril(matrix, -1).sum()), float(np.trace(matrix)), float(np.triu(matrix, 1).sum())]
        rows.append({
            "league": league_key,
            "date": fix["date"],
            "home_team": fix["home"],
            "away_team": fix["away"],
            "elo_home_pre": round(rh, 1),
            "elo_away_pre": round(ra, 1),
            "elo_diff_scaled": round(elo_diff_scaled, 4),
            "lambda_home": round(lh, 3),
            "lambda_away": round(la, 3),
            "p_home_win": round(wdl[0], 4),
            "p_draw": round(wdl[1], 4),
            "p_away_win": round(wdl[2], 4),
            "elo_beta": model["elo_beta"],
            "matrix_sum": round(float(matrix.sum()), 6),
        })
    return rows


def main():
    parser = argparse.ArgumentParser(description="Multi-league full Elo differential pipeline")
    parser.add_argument("--leagues", default="primeiraliga,seriea")
    parser.add_argument("--train-seasons", default="2020-21,2021-22,2022-23,2023-24,2024-25")
    parser.add_argument("--cutoff", default="2025-12-31")
    parser.add_argument("--output", default="outputs/multileague_v18_elo_full_predictions.csv")
    args = parser.parse_args()

    leagues = [k.strip() for k in args.leagues.split(",") if k.strip()]
    seasons = [s.strip() for s in args.train_seasons.split(",") if s.strip()]

    fixtures = [
        {"league": "primeiraliga", "date": "2026-12-22", "home": "Braga", "away": "Academico Viseu"},
        {"league": "seriea", "date": "2026-12-22", "home": "Inter Milan", "away": "Lazio"},
    ]

    all_rows = []
    for league in leagues:
        print(f"\n=== {league} ===")
        league_fix = [f for f in fixtures if f["league"] == league]
        rows = run_full_elo_pipeline(league, seasons, args.cutoff, league_fix)
        all_rows.extend(rows)

    if all_rows:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(all_rows).to_csv(out, index=False)
        print(f"\nWrote {len(all_rows)} full Elo predictions to {out}")
        print(pd.DataFrame(all_rows).to_string(index=False))
    else:
        print("No predictions produced.")


if __name__ == "__main__":
    main()
