#!/usr/bin/env python3
"""
LongPan Multi-League Data Ingest & Basic Poisson Predictor
Supports OpenFootball JSON for major leagues: en.1, de.1, es.1, it.1, pt.1, fr.1, etc.

Usage:
  python multileague_ingest_predict.py --leagues it.1,pt.1 --seasons 2024-25,2025-26 --predict-upcoming
"""

import argparse
import json
import urllib.request
import hashlib
from collections import defaultdict
from datetime import datetime
import math
import csv
from pathlib import Path

BASE_URL = "https://raw.githubusercontent.com/openfootball/football.json/master/{season}/{league}.json"

def download_json(url):
    try:
        with urllib.request.urlopen(url, timeout=30) as resp:
            data = resp.read()
            sha = hashlib.sha256(data).hexdigest()
            return json.loads(data.decode("utf-8")), sha
    except Exception as e:
        print(f"Failed to download {url}: {e}")
        return None, None

def parse_matches(data, league, season):
    matches = []
    if not data:
        return matches
    raw_matches = data.get("matches", [])
    for m in raw_matches:
        if "score" not in m or "ft" not in m["score"]:
            continue  # unfinished
        ft = m["score"]["ft"]
        if not isinstance(ft, list) or len(ft) != 2:
            continue
        home_goals, away_goals = ft
        matches.append({
            "league": league,
            "season": season,
            "date": m.get("date"),
            "round": m.get("round", ""),
            "home": m.get("team1", "").strip(),
            "away": m.get("team2", "").strip(),
            "home_goals": int(home_goals),
            "away_goals": int(away_goals),
        })
    return matches

def fit_simple_poisson(matches, alpha=0.1):
    """Simple independent Poisson with home advantage and team strengths (ridge-like)."""
    if not matches:
        return None
    teams = set()
    for m in matches:
        teams.add(m["home"])
        teams.add(m["away"])
    teams = sorted(teams)
    n = len(teams)
    team_idx = {t: i for i, t in enumerate(teams)}

    # Parameters: mu, home_adv, attack[0..n-1], defence[0..n-1]
    # Use iterative or simple average for prototype
    total_home = sum(m["home_goals"] for m in matches)
    total_away = sum(m["away_goals"] for m in matches)
    n_matches = len(matches)
    mu = math.log((total_home + total_away) / (2 * n_matches) + 1e-6)
    home_adv = math.log(total_home / n_matches + 1e-6) - math.log(total_away / n_matches + 1e-6)

    attack = [0.0] * n
    defence = [0.0] * n
    counts = [0] * n

    for m in matches:
        hi = team_idx[m["home"]]
        ai = team_idx[m["away"]]
        attack[hi] += m["home_goals"]
        defence[ai] += m["home_goals"]
        attack[ai] += m["away_goals"]
        defence[hi] += m["away_goals"]
        counts[hi] += 1
        counts[ai] += 1

    avg_attack = sum(attack) / max(sum(counts), 1)
    for i in range(n):
        if counts[i] > 0:
            attack[i] = math.log((attack[i] / counts[i] + alpha) / (avg_attack + alpha))
            defence[i] = math.log((defence[i] / counts[i] + alpha) / (avg_attack + alpha))

    return {
        "mu": mu,
        "home_adv": home_adv,
        "teams": teams,
        "attack": attack,
        "defence": defence,
        "team_idx": team_idx,
    }

def predict_match(model, home, away):
    if model is None or home not in model["team_idx"] or away not in model["team_idx"]:
        return None
    hi = model["team_idx"][home]
    ai = model["team_idx"][away]
    lambda_h = math.exp(model["mu"] + model["home_adv"] + model["attack"][hi] - model["defence"][ai])
    lambda_a = math.exp(model["mu"] + model["attack"][ai] - model["defence"][hi])
    # Simple 1X2 from independent Poisson (truncated matrix)
    p_home = 0.0
    p_draw = 0.0
    p_away = 0.0
    max_goals = 8
    for hg in range(max_goals + 1):
        for ag in range(max_goals + 1):
            p = (math.exp(-lambda_h) * lambda_h**hg / math.factorial(hg)) * \
                (math.exp(-lambda_a) * lambda_a**ag / math.factorial(ag))
            if hg > ag:
                p_home += p
            elif hg == ag:
                p_draw += p
            else:
                p_away += p
    return {
        "lambda_home": round(lambda_h, 3),
        "lambda_away": round(lambda_a, 3),
        "p_home": round(p_home, 4),
        "p_draw": round(p_draw, 4),
        "p_away": round(p_away, 4),
        "expected_goals": round(lambda_h + lambda_a, 3),
    }

def main():
    parser = argparse.ArgumentParser(description="Multi-league OpenFootball ingest + basic Poisson")
    parser.add_argument("--leagues", default="it.1,pt.1,es.1,fr.1", help="Comma-separated league codes")
    parser.add_argument("--seasons", default="2024-25,2025-26", help="Comma-separated seasons")
    parser.add_argument("--output-dir", default="outputs/multileague", help="Output directory")
    parser.add_argument("--predict-upcoming", action="store_true", help="Also fetch current season and list unfinished")
    args = parser.parse_args()

    leagues = [l.strip() for l in args.leagues.split(",") if l.strip()]
    seasons = [s.strip() for s in args.seasons.split(",") if s.strip()]
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    all_matches = []
    for league in leagues:
        for season in seasons:
            url = BASE_URL.format(season=season, league=league)
            print(f"Downloading {league} {season} ...")
            data, sha = download_json(url)
            if data:
                ms = parse_matches(data, league, season)
                print(f"  -> {len(ms)} finished matches (SHA {sha[:8]})")
                all_matches.extend(ms)

    # Group by league for modeling
    by_league = defaultdict(list)
    for m in all_matches:
        by_league[m["league"]].append(m)

    predictions = []
    for league, ms in by_league.items():
        print(f"\nFitting model for {league} ({len(ms)} matches)")
        model = fit_simple_poisson(ms)
        if not model:
            continue
        # Example: predict a few known strong teams if present
        teams = model["teams"]
        # Simple demo: if both teams exist, generate sample predictions later
        print(f"  Teams: {len(teams)}")

    # Save all finished matches
    csv_path = out_dir / "finished_matches.csv"
    if all_matches:
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=all_matches[0].keys())
            writer.writeheader()
            writer.writerows(all_matches)
        print(f"\nSaved {len(all_matches)} finished matches to {csv_path}")

    print("\nDone. For production use, integrate with existing LongPan Poisson fitting and frozen training boundaries.")

if __name__ == "__main__":
    main()
