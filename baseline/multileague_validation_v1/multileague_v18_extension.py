#!/usr/bin/env python3
"""
LongPan Multi-League V1.8 Extension with Elo Fusion

Formal integration of V1.7 Elo-integrated Poisson logic into multi-league
prospective pipeline for pt.1 / it.1 and other OpenFootball leagues.

Usage:
  # 1. Download historical data first
  python download_multileague_history.py

  # 2. Run training + prediction (strict time split)
  python multileague_v18_extension.py --leagues primeiraliga,seriea --cutoff 2025-12-31
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

# Reuse existing Elo + Poisson components
try:
    from elo_integrated_scoreline_v17 import (
        pre_match_elo_features,
        fit_elo_poisson,
        predict_lambdas,
    )
    from longpan_engine import score_matrix
    HAS_ELO = True
except ImportError as e:
    print(f"Elo engine import failed: {e}")
    HAS_ELO = False

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = ROOT / "outputs"


def load_league_matches(league_key: str, seasons: list[str]) -> pd.DataFrame:
    """Load archived OpenFootball JSON for a league across seasons."""
    rows = []
    for season in seasons:
        path = DATA / f"{league_key}_{season}.json"
        if not path.exists():
            print(f"  Missing {path}")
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


def run_elo_pipeline(league_key: str, train_seasons: list[str], cutoff: str, fixtures: list[dict]) -> list[dict]:
    """Strict time-split Elo-Poisson training + prediction for upcoming fixtures."""
    if not HAS_ELO:
        print("Elo components unavailable")
        return []

    matches = load_league_matches(league_key, train_seasons)
    if matches.empty:
        print(f"No training matches for {league_key}")
        return []

    matches["date"] = pd.to_datetime(matches["date"])
    matches = matches[matches["date"] <= cutoff].copy()
    print(f"  Training on {len(matches)} matches up to {cutoff}")

    features = pre_match_elo_features(matches)
    enriched = matches.merge(features, on="match_id", how="left")

    model = fit_elo_poisson(enriched, alpha=0.08)
    print(f"  Fitted Elo beta={model['elo_beta']:.3f}")

    rows = []
    for fix in fixtures:
        # Placeholder Elo diff (replace with live ratings in production)
        elo_diff_scaled = 0.0
        lh, la = predict_lambdas(model, fix["home"], fix["away"], elo_diff_scaled)
        scored = score_matrix(lh, la)
        matrix = scored["matrix"]
        wdl = [np.tril(matrix, -1).sum(), np.trace(matrix), np.triu(matrix, 1).sum()]
        rows.append({
            "league": league_key,
            "date": fix["date"],
            "home_team": fix["home"],
            "away_team": fix["away"],
            "lambda_home": round(lh, 3),
            "lambda_away": round(la, 3),
            "p_home_win": round(float(wdl[0]), 4),
            "p_draw": round(float(wdl[1]), 4),
            "p_away_win": round(float(wdl[2]), 4),
            "elo_beta": model["elo_beta"],
            "matrix_sum": round(float(matrix.sum()), 6),
        })
    return rows


def main():
    parser = argparse.ArgumentParser(description="Multi-league Elo-fused prospective pipeline")
    parser.add_argument("--leagues", default="primeiraliga,seriea")
    parser.add_argument("--train-seasons", default="2020-21,2021-22,2022-23,2023-24,2024-25")
    parser.add_argument("--cutoff", default="2025-12-31")
    parser.add_argument("--output", default="outputs/multileague_v18_elo_predictions.csv")
    args = parser.parse_args()

    leagues = [k.strip() for k in args.leagues.split(",") if k.strip()]
    seasons = [s.strip() for s in args.train_seasons.split(",") if s.strip()]

    # Example fixtures for 2026-12-22 (replace with live upcoming list)
    fixtures = [
        {"league": "primeiraliga", "date": "2026-12-22", "home": "Braga", "away": "Academico Viseu"},
        {"league": "seriea", "date": "2026-12-22", "home": "Inter Milan", "away": "Lazio"},
    ]

    all_rows = []
    for league in leagues:
        print(f"\n=== {league} ===")
        league_fix = [f for f in fixtures if f["league"] == league]
        rows = run_elo_pipeline(league, seasons, args.cutoff, league_fix)
        all_rows.extend(rows)

    if all_rows:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(all_rows).to_csv(out, index=False)
        print(f"\nWrote {len(all_rows)} Elo-fused predictions to {out}")
    else:
        print("No predictions produced. Ensure historical data is downloaded.")


if __name__ == "__main__":
    main()
