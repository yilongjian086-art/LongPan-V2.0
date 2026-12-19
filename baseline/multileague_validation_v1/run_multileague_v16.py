from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent.parent
LALIGA_ENGINE = REPO_ROOT / "baseline" / "laliga_pipeline_v1"
sys.path.insert(0, str(LALIGA_ENGINE))

from longpan_engine import fit_attack_defence, score_matrix  # noqa: E402

SEASONS = ["2015-16", "2016-17", "2017-18", "2018-19", "2019-20", "2020-21"]
ALPHA = 0.08
REQUIRED_ALIAS_COLUMNS = {"league", "raw_name", "canonical_name"}


def load_config(path: Path | None = None) -> dict:
    path = path or ROOT / "config.json"
    return json.loads(path.read_text(encoding="utf-8"))


def load_aliases(path: Path) -> dict[tuple[str, str], str]:
    if not path.exists():
        return {}
    aliases = pd.read_csv(path, dtype=str).fillna("")
    missing = REQUIRED_ALIAS_COLUMNS - set(aliases.columns)
    if missing:
        raise ValueError(f"Alias file missing columns: {sorted(missing)}")
    result = {}
    for row in aliases.itertuples(index=False):
        league, raw, canonical = row.league.strip(), row.raw_name.strip(), row.canonical_name.strip()
        if not league or not raw or not canonical:
            raise ValueError("Alias rows must have non-empty league/raw_name/canonical_name.")
        key = (league, raw)
        if key in result and result[key] != canonical:
            raise ValueError(f"Conflicting alias mapping for {key}.")
        result[key] = canonical
    return result


def read_season_json(path: Path, league: str, season: str) -> tuple[list[dict], dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    matches = payload.get("matches")
    if not isinstance(matches, list):
        raise ValueError(f"{path}: 'matches' must be a list.")

    rows, issues = [], []
    for index, match in enumerate(matches, start=1):
        date = match.get("date")
        home = str(match.get("team1") or "").strip()
        away = str(match.get("team2") or "").strip()
        ft = (match.get("score") or {}).get("ft")
        if not date:
            issues.append(f"row {index}: missing date")
            continue
        parsed_date = pd.to_datetime(date, errors="coerce")
        if pd.isna(parsed_date):
            issues.append(f"row {index}: invalid date {date!r}")
            continue
        if not home or not away:
            issues.append(f"row {index}: missing team name")
            continue
        if home == away:
            issues.append(f"row {index}: same home and away team {home!r}")
            continue
        if not isinstance(ft, list) or len(ft) != 2 or any(v is None for v in ft):
            issues.append(f"row {index}: missing full-time score")
            continue
        try:
            hg, ag = float(ft[0]), float(ft[1])
        except (TypeError, ValueError):
            issues.append(f"row {index}: non-numeric full-time score {ft!r}")
            continue
        if not np.isfinite(hg) or not np.isfinite(ag) or hg < 0 or ag < 0 or hg % 1 or ag % 1:
            issues.append(f"row {index}: invalid full-time score {ft!r}")
            continue
        rows.append({
            "match_id": f"{league}:{season}:{index}",
            "league": league,
            "season": season,
            "date": parsed_date,
            "home_team": home,
            "away_team": away,
            "home_goals": int(hg),
            "away_goals": int(ag),
        })

    audit = {
        "league": league,
        "season": season,
        "source_rows": len(matches),
        "valid_ft_rows": len(rows),
        "issue_count": len(issues),
        "issues": " | ".join(issues[:30]),
    }
    return rows, audit


def apply_aliases(matches: pd.DataFrame, aliases: dict, league: str) -> pd.DataFrame:
    out = matches.copy()
    out["home_team_raw"] = out["home_team"]
    out["away_team_raw"] = out["away_team"]
    out["home_team"] = out["home_team"].map(
        lambda name: aliases.get((league, name), name)
    )
    out["away_team"] = out["away_team"].map(
        lambda name: aliases.get((league, name), name)
    )
    return out


def strict_audit(rows: pd.DataFrame, season_audits: list[dict], league_cfg: dict) -> pd.DataFrame:
    issues = []
    expected_matches = int(league_cfg["expected_matches_per_season"])
    expected_teams = int(league_cfg["expected_teams"])
    for audit in season_audits:
        season = audit["season"]
        if audit["source_rows"] != expected_matches:
            issues.append(f"{season}: expected {expected_matches} source matches, got {audit['source_rows']}")
        if audit["valid_ft_rows"] != expected_matches:
            issues.append(f"{season}: expected {expected_matches} valid FT scores, got {audit['valid_ft_rows']}")
        if audit["issue_count"]:
            issues.append(f"{season}: {audit['issue_count']} source data issues: {audit['issues']}")

        subset = rows[rows["season"] == season]
        team_count = len(set(subset["home_team"]) | set(subset["away_team"]))
        if team_count != expected_teams:
            issues.append(f"{season}: expected {expected_teams} teams, got {team_count}")

        duplicates = subset.duplicated(["date", "home_team", "away_team"], keep=False)
        if duplicates.any():
            examples = subset.loc[duplicates, ["date", "home_team", "away_team"]].head(5)
            issues.append(f"{season}: duplicate fixtures detected: {examples.to_dict('records')}")

    if rows.empty:
        issues.append("No valid matches were loaded.")
    if rows[["date", "home_team", "away_team"]].isna().any().any():
        issues.append("Null dates or team names remain after parsing.")
    if (rows["home_team"] == rows["away_team"]).any():
        issues.append("A team is listed as both home and away.")

    if issues:
        raise ValueError("STRICT DATA AUDIT FAILED:\n- " + "\n- ".join(issues))
    return pd.DataFrame(season_audits)


def load_league(config: dict, league: str, aliases: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    league_cfg = config["leagues"][league]
    rows, audits = [], []
    for season in config["seasons"]:
        path = ROOT / "data" / league_cfg["file_pattern"].format(season=season)
        if not path.exists():
            raise FileNotFoundError(f"Missing source file: {path}")
        season_rows, audit = read_season_json(path, league, season)
        rows.extend(season_rows)
        audits.append(audit)

    frame = pd.DataFrame(rows)
    frame = apply_aliases(frame, aliases, league)
    audit_frame = strict_audit(frame, audits, league_cfg)
    frame = frame.sort_values(["date", "match_id"]).reset_index(drop=True)
    return frame, audit_frame


def actual_class(home_goals: int, away_goals: int) -> int:
    return 0 if home_goals > away_goals else (1 if home_goals == away_goals else 2)


def probabilities_from_matrix(matrix: np.ndarray) -> np.ndarray:
    return np.array([
        np.tril(matrix, -1).sum(),
        np.trace(matrix),
        np.triu(matrix, 1).sum(),
    ], dtype=float)


def score_metrics(probabilities: np.ndarray, outcomes: np.ndarray) -> dict:
    p = np.clip(np.asarray(probabilities, dtype=float), 1e-15, 1.0)
    p /= p.sum(axis=1, keepdims=True)
    y = np.asarray(outcomes, dtype=int)
    one_hot = np.eye(3)[y]
    return {
        "log_loss": float(-np.log(p[np.arange(len(y)), y]).mean()),
        "brier": float(((p - one_hot) ** 2).sum(axis=1).mean()),
        "accuracy": float((p.argmax(axis=1) == y).mean()),
    }


def run_league_backtest(matches: pd.DataFrame, league: str, config: dict) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    alpha = float(config["regularization_alpha"])
    predictions = []
    folds = []

    for index in range(2, len(config["seasons"])):
        season = config["seasons"][index]
        train_seasons = config["seasons"][:index]
        train = matches[matches["season"].isin(train_seasons)].copy()
        evaluation = matches[matches["season"] == season].copy()
        model = fit_attack_defence(train, alpha=alpha)
        if not model.success:
            raise RuntimeError(f"{league} {season}: optimizer failed: {model.message}")

        # Leakage-safe reference: smoothed W/D/L frequencies from training matches only.
        train_classes = np.where(
            train["home_goals"].to_numpy() > train["away_goals"].to_numpy(), 0,
            np.where(train["home_goals"].to_numpy() == train["away_goals"].to_numpy(), 1, 2),
        )
        baseline_counts = np.bincount(train_classes, minlength=3).astype(float) + 1.0
        baseline_probs = baseline_counts / baseline_counts.sum()

        unseen = 0
        for row in evaluation.itertuples(index=False):
            if row.home_team not in model.teams or row.away_team not in model.teams:
                unseen += 1
            lambda_home, lambda_away = model.predict_lambda(row.home_team, row.away_team)
            result = score_matrix(lambda_home, lambda_away)
            matrix = result["matrix"]
            probs = probabilities_from_matrix(matrix)
            if not np.isclose(matrix.sum(), 1.0, atol=1e-10) or not np.isclose(probs.sum(), 1.0, atol=1e-10):
                raise AssertionError(f"{league} {season}: probability integrity failure")
            outcome = actual_class(int(row.home_goals), int(row.away_goals))
            hg, ag = int(row.home_goals), int(row.away_goals)
            score_p = float(matrix[hg, ag]) if hg < matrix.shape[0] and ag < matrix.shape[1] else 1e-15
            predictions.append({
                "league": league,
                "season": season,
                "date": row.date.date().isoformat(),
                "home_team": row.home_team,
                "away_team": row.away_team,
                "actual_score": f"{hg}-{ag}",
                "actual_class": outcome,
                "lambda_home": lambda_home,
                "lambda_away": lambda_away,
                "p_home_win": probs[0],
                "p_draw": probs[1],
                "p_away_win": probs[2],
                "baseline_p_home_win": float(baseline_probs[0]),
                "baseline_p_draw": float(baseline_probs[1]),
                "baseline_p_away_win": float(baseline_probs[2]),
                "actual_score_probability": score_p,
                "truncated_tail_mass": result["truncated_tail_mass"],
                "unseen_team_match": row.home_team not in model.teams or row.away_team not in model.teams,
                "score_matrix_sum": float(matrix.sum()),
                "wdl_probability_sum": float(probs.sum()),
            })

        folds.append({
            "league": league,
            "season": season,
            "train_seasons": ",".join(train_seasons),
            "train_matches": len(train),
            "evaluation_matches": len(evaluation),
            "unseen_team_matches": unseen,
            "optimizer_success": model.success,
            "optimizer_message": model.message,
        })

    pred = pd.DataFrame(predictions)
    summary_rows = []
    for season, group in pred.groupby("season", sort=True):
        probs = group[["p_home_win", "p_draw", "p_away_win"]].to_numpy()
        outcomes = group["actual_class"].to_numpy(dtype=int)
        summary_rows.append({
            "league": league,
            "season": season,
            "matches": len(group),
            **score_metrics(probs, outcomes),
            "mean_actual_score_probability": float(group["actual_score_probability"].mean()),
            "unseen_team_matches": int(group["unseen_team_match"].sum()),
        })
    summary = pd.DataFrame(summary_rows)
    return pred, pd.DataFrame(folds), summary


def main() -> None:
    config = load_config()
    aliases = load_aliases(ROOT / "team_name_aliases.csv")
    output_dir = ROOT / "outputs"
    output_dir.mkdir(exist_ok=True)

    all_audits, all_matches, all_predictions, all_folds, all_summaries = [], [], [], [], []
    for league in config["leagues"]:
        matches, audit = load_league(config, league, aliases)
        all_matches.append(matches)
        all_audits.append(audit)
        predictions, folds, summary = run_league_backtest(matches, league, config)
        all_predictions.append(predictions)
        all_folds.append(folds)
        all_summaries.append(summary)

    pd.concat(all_matches, ignore_index=True).to_csv(output_dir / "multileague_v16_matches_clean.csv", index=False)
    pd.concat(all_audits, ignore_index=True).to_csv(output_dir / "multileague_v16_data_audit.csv", index=False)
    pd.concat(all_predictions, ignore_index=True).to_csv(output_dir / "multileague_v16_rolling_predictions.csv", index=False)
    pd.concat(all_folds, ignore_index=True).to_csv(output_dir / "multileague_v16_rolling_folds.csv", index=False)
    pd.concat(all_summaries, ignore_index=True).to_csv(output_dir / "multileague_v16_rolling_summary.csv", index=False)

    print("DATA AUDIT")
    print(pd.concat(all_audits, ignore_index=True).to_string(index=False))
    print("\nROLLING BACKTEST SUMMARY")
    print(pd.concat(all_summaries, ignore_index=True).to_string(index=False))


if __name__ == "__main__":
    main()
