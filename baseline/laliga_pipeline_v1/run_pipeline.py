from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd
import requests

from longpan_engine import (
    clean_matches,
    fit_attack_defence,
    score_matrix,
    top_scorelines,
    assert_probability_integrity,
)

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
OUT_DIR = ROOT / "outputs"
CONFIG_PATH = ROOT / "config.json"
DATA_DIR.mkdir(exist_ok=True)
OUT_DIR.mkdir(exist_ok=True)

DEFAULT_CONFIG = {
    "seasons": ["2015-16", "2016-17", "2017-18", "2018-19", "2019-20", "2020-21"],
    "regularization_alpha": 0.08,
    "train_seasons": ["2015-16", "2016-17", "2017-18", "2018-19"],
    "validation_seasons": ["2019-20"],
    "test_seasons": ["2020-21"],
}
BASE_URL = "https://raw.githubusercontent.com/openfootball/football.json/master/{season}/es.1.json"


def load_config():
    if not CONFIG_PATH.exists():
        return DEFAULT_CONFIG
    with CONFIG_PATH.open("r", encoding="utf-8") as f:
        cfg = json.load(f)
    merged = DEFAULT_CONFIG.copy()
    merged.update(cfg)
    return merged


def fetch_season(season: str):
    path = DATA_DIR / f"laliga_{season}.json"
    if not path.exists():
        url = BASE_URL.format(season=season)
        print(f"Downloading {season} ...")
        response = requests.get(url, timeout=60)
        response.raise_for_status()
        path.write_bytes(response.content)

    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for i, match in enumerate(payload.get("matches", []), start=1):
        score = (match.get("score") or {}).get("ft")
        if not isinstance(score, list) or len(score) != 2:
            continue
        if score[0] is None or score[1] is None:
            continue
        rows.append({
            "match_id": f"{season}-{i}",
            "season": season,
            "date": match.get("date"),
            "home_team": match.get("team1"),
            "away_team": match.get("team2"),
            "home_goals": score[0],
            "away_goals": score[1],
        })
    return rows


def evaluate_split(train, evaluation, season, split_name, alpha):
    model = fit_attack_defence(train, alpha=alpha)
    print(f"\n{split_name.upper()} MODEL")
    print(f"Train matches: {len(train)} | Evaluation matches: {len(evaluation)}")
    print(f"Optimizer success: {model.success} ({model.message})")
    print(f"League log-goal baseline mu: {model.mu:.4f}")
    print(f"Home advantage (log scale): {model.home_advantage:.4f}")

    predictions = []
    for row in evaluation.itertuples(index=False):
        lambda_home, lambda_away = model.predict_lambda(row.home_team, row.away_team)
        result = score_matrix(lambda_home, lambda_away)
        assert_probability_integrity(result)

        if row.home_goals > row.away_goals:
            actual_class = 0
        elif row.home_goals == row.away_goals:
            actual_class = 1
        else:
            actual_class = 2

        probs = [result["home_win"], result["draw"], result["away_win"]]
        log_loss = -math.log(max(probs[actual_class], 1e-15))
        brier = sum(
            (probs[j] - (1.0 if j == actual_class else 0.0)) ** 2
            for j in range(3)
        )

        matrix = result["matrix"]
        hg, ag = int(row.home_goals), int(row.away_goals)
        actual_score_probability = (
            float(matrix[hg, ag])
            if hg < matrix.shape[0] and ag < matrix.shape[1]
            else 1e-15
        )
        best = top_scorelines(matrix, 5)
        predictions.append({
            "season": season,
            "split": split_name,
            "date": row.date.date().isoformat(),
            "home_team": row.home_team,
            "away_team": row.away_team,
            "actual_score": f"{hg}-{ag}",
            "lambda_home": lambda_home,
            "lambda_away": lambda_away,
            "p_home_win": result["home_win"],
            "p_draw": result["draw"],
            "p_away_win": result["away_win"],
            "matrix_mass_before_normalization": result["raw_matrix_mass"],
            "truncated_tail_mass": result["truncated_tail_mass"],
            "actual_score_probability": actual_score_probability,
            "top_5_scores": " | ".join(
                f"{h}-{a}:{p:.4f}" for h, a, p in best
            ),
            "log_loss": log_loss,
            "brier": brier,
        })

    pred_df = pd.DataFrame(predictions)
    summary = {
        "split": split_name,
        "season": season,
        "matches": len(pred_df),
        "mean_log_loss": pred_df["log_loss"].mean(),
        "mean_brier": pred_df["brier"].mean(),
        "mean_actual_score_probability": pred_df["actual_score_probability"].mean(),
    }
    return predictions, summary


def main():
    config = load_config()
    seasons = config["seasons"]
    alpha = float(config["regularization_alpha"])

    all_rows = []
    for season in seasons:
        all_rows.extend(fetch_season(season))

    raw = pd.DataFrame(all_rows)
    clean = clean_matches(raw)
    clean.to_csv(
        OUT_DIR / "laliga_matches_clean.csv",
        index=False,
        encoding="utf-8-sig",
    )

    print("\nDATA QUALITY")
    print(f"Rows fetched with FT scores: {len(raw)}")
    print(f"Rows after cleaning: {len(clean)}")
    print(f"Invalid/duplicate rows removed: {len(raw) - len(clean)}")
    print(clean.groupby("season").size().to_string())

    splits = [
        (config["train_seasons"], config["validation_seasons"], "validation"),
        (
            config["train_seasons"] + config["validation_seasons"],
            config["test_seasons"],
            "test",
        ),
    ]

    all_predictions = []
    summaries = []
    for train_seasons, eval_seasons, split_name in splits:
        train = clean[clean["season"].isin(train_seasons)].copy()
        evaluation = clean[clean["season"].isin(eval_seasons)].copy()
        if train.empty or evaluation.empty:
            print(f"Skipping {split_name}: missing training or evaluation data.")
            continue

        for eval_season in eval_seasons:
            season_eval = evaluation[evaluation["season"] == eval_season].copy()
            if season_eval.empty:
                continue
            predictions, summary = evaluate_split(
                train, season_eval, eval_season, split_name, alpha
            )
            all_predictions.extend(predictions)
            summaries.append(summary)

    pd.DataFrame(all_predictions).to_csv(
        OUT_DIR / "match_predictions.csv",
        index=False,
        encoding="utf-8-sig",
    )
    pd.DataFrame(summaries).to_csv(
        OUT_DIR / "backtest_summary.csv",
        index=False,
        encoding="utf-8-sig",
    )

    print("\nBACKTEST SUMMARY")
    if summaries:
        print(pd.DataFrame(summaries).to_string(index=False))
    print("\nIntegrity checks passed for every generated score matrix.")
    print(f"Outputs saved to: {OUT_DIR}")


if __name__ == "__main__":
    main()
