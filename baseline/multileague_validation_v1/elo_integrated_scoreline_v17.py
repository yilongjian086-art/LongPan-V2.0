from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import gammaln

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs"
REPO_ROOT = ROOT.parent.parent
sys.path.insert(0, str(REPO_ROOT / "baseline" / "laliga_pipeline_v1"))
from longpan_engine import score_matrix  # noqa: E402

INITIAL_RATING = 1500.0
K_FACTOR = 20.0
HOME_ADVANTAGE_ELO = 65.0
ELO_SCALE = 400.0
WDL_COLUMNS = ["p_home_win", "p_draw", "p_away_win"]
BASELINE_COLUMNS = ["base_p_home_win", "base_p_draw", "base_p_away_win"]
MAX_SCORE = 41


def actual_class(hg: int, ag: int) -> int:
    return 0 if hg > ag else (1 if hg == ag else 2)


def expected_home_score(diff: float) -> float:
    value = np.clip(np.log(10.0) * diff / 400.0, -30.0, 30.0)
    return float(1.0 / (1.0 + np.exp(-value)))


def update_elo(ratings: dict[str, float], home: str, away: str, outcome: int) -> None:
    rh = ratings.setdefault(home, INITIAL_RATING)
    ra = ratings.setdefault(away, INITIAL_RATING)
    expected = expected_home_score(rh + HOME_ADVANTAGE_ELO - ra)
    actual = 1.0 if outcome == 0 else (0.5 if outcome == 1 else 0.0)
    change = K_FACTOR * (actual - expected)
    ratings[home] = rh + change
    ratings[away] = ra - change


def pre_match_elo_features(matches: pd.DataFrame) -> pd.DataFrame:
    """Causal Elo feature: same-date fixtures are all predicted before any date update."""
    required = {"match_id", "date", "home_team", "away_team", "home_goals", "away_goals"}
    missing = required - set(matches.columns)
    if missing:
        raise ValueError(f"Missing Elo feature columns: {sorted(missing)}")
    frame = matches.copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="raise")
    if frame["match_id"].duplicated().any():
        raise ValueError("match_id must be unique when building Elo features.")
    rows = []
    for _, league_group in frame.groupby("league", sort=True):
        ratings: dict[str, float] = {}
        ordered = league_group.sort_values(["date", "match_id"])
        for date, day in ordered.groupby("date", sort=True):
            updates = []
            for row in day.itertuples(index=False):
                rh = ratings.setdefault(row.home_team, INITIAL_RATING)
                ra = ratings.setdefault(row.away_team, INITIAL_RATING)
                diff = rh - ra
                rows.append({
                    "match_id": row.match_id,
                    "elo_home_pre": rh,
                    "elo_away_pre": ra,
                    "elo_diff_pre": diff,
                    "elo_diff_scaled": diff / ELO_SCALE,
                    "elo_feature_date": pd.Timestamp(date).date().isoformat(),
                })
                updates.append((row.home_team, row.away_team, actual_class(int(row.home_goals), int(row.away_goals))))
            for home, away, outcome in updates:
                update_elo(ratings, home, away, outcome)
    result = pd.DataFrame(rows)
    if len(result) != len(frame) or result["match_id"].duplicated().any():
        raise AssertionError("Elo features do not cover every match exactly once.")
    return result


def fit_elo_poisson(matches: pd.DataFrame, alpha: float = 0.08) -> dict:
    """Fit attack/defence Poisson with one training-estimated pre-match Elo coefficient."""
    required = {"home_team", "away_team", "home_goals", "away_goals", "elo_diff_scaled"}
    missing = required - set(matches.columns)
    if missing:
        raise ValueError(f"Training data missing columns: {sorted(missing)}")
    if len(matches) < 30:
        raise ValueError("At least 30 training matches are required.")
    teams = sorted(set(matches.home_team) | set(matches.away_team))
    n = len(teams)
    idx = {team: i for i, team in enumerate(teams)}
    hi = matches.home_team.map(idx).to_numpy(dtype=int)
    ai = matches.away_team.map(idx).to_numpy(dtype=int)
    yh = matches.home_goals.to_numpy(dtype=float)
    ya = matches.away_goals.to_numpy(dtype=float)
    z = matches.elo_diff_scaled.to_numpy(dtype=float)

    def unpack(theta):
        mu, home_adv, beta = theta[:3]
        att_free = theta[3:3 + n - 1]
        def_free = theta[3 + n - 1:3 + 2 * (n - 1)]
        att = np.r_[att_free, -np.sum(att_free)]
        deff = np.r_[def_free, -np.sum(def_free)]
        return mu, home_adv, beta, att, deff

    def objective(theta):
        mu, home_adv, beta, att, deff = unpack(theta)
        eta_h = np.clip(mu + home_adv + att[hi] - deff[ai] + beta * z, -8, 5)
        eta_a = np.clip(mu + att[ai] - deff[hi] - beta * z, -8, 5)
        nll = np.sum(np.exp(eta_h) - yh * eta_h + gammaln(yh + 1))
        nll += np.sum(np.exp(eta_a) - ya * eta_a + gammaln(ya + 1))
        return float(nll + alpha * (np.sum(att ** 2) + np.sum(deff ** 2) + beta ** 2))

    avg_goals = max((yh.sum() + ya.sum()) / (2 * len(matches)), 0.2)
    x0 = np.zeros(3 + 2 * (n - 1), dtype=float)
    x0[0] = math.log(avg_goals)
    result = minimize(objective, x0, method="L-BFGS-B", options={"maxiter": 3000, "ftol": 1e-11})
    mu, home_adv, beta, att, deff = unpack(result.x)
    if not result.success or not np.isfinite(result.fun):
        raise RuntimeError(f"Elo-Poisson optimizer failed: {result.message}")
    return {
        "teams": teams,
        "mu": float(mu),
        "home_advantage": float(home_adv),
        "elo_beta": float(beta),
        "attack": {team: float(att[idx[team]]) for team in teams},
        "defence": {team: float(deff[idx[team]]) for team in teams},
        "regularization_alpha": float(alpha),
        "optimizer_message": str(result.message),
    }


def predict_lambdas(model: dict, home: str, away: str, elo_diff_scaled: float) -> tuple[float, float]:
    ah = model["attack"].get(home, 0.0)
    aa = model["attack"].get(away, 0.0)
    dh = model["defence"].get(home, 0.0)
    da = model["defence"].get(away, 0.0)
    effect = model["elo_beta"] * float(elo_diff_scaled)
    lh = math.exp(np.clip(model["mu"] + model["home_advantage"] + ah - da + effect, -8, 5))
    la = math.exp(np.clip(model["mu"] + aa - dh - effect, -8, 5))
    return lh, la


def matrix_wdl(matrix: np.ndarray) -> np.ndarray:
    return np.array([np.tril(matrix, -1).sum(), np.trace(matrix), np.triu(matrix, 1).sum()], dtype=float)


def padded_score_brier(matrix: np.ndarray, hg: int, ag: int) -> float:
    if matrix.shape[0] > MAX_SCORE or matrix.shape[1] > MAX_SCORE:
        raise ValueError("Score matrix exceeds the registered score grid.")
    padded = np.zeros((MAX_SCORE, MAX_SCORE), dtype=float)
    padded[:matrix.shape[0], :matrix.shape[1]] = matrix
    actual = np.zeros_like(padded)
    if hg >= MAX_SCORE or ag >= MAX_SCORE:
        raise ValueError("Observed score exceeds score-grid maximum.")
    actual[hg, ag] = 1.0
    return float(np.square(padded - actual).sum())


def evaluate_fold(league_matches: pd.DataFrame, season: str, train_seasons: list[str], alpha: float) -> tuple[pd.DataFrame, dict]:
    train = league_matches[league_matches.season.isin(train_seasons)].copy()
    evaluation = league_matches[league_matches.season == season].copy()
    model = fit_elo_poisson(train, alpha=alpha)
    rows = []
    for row in evaluation.sort_values(["date", "match_id"]).itertuples(index=False):
        lh, la = predict_lambdas(model, row.home_team, row.away_team, row.elo_diff_scaled)
        scored = score_matrix(lh, la)
        matrix = scored["matrix"]
        wdl = matrix_wdl(matrix)
        hg, ag = int(row.home_goals), int(row.away_goals)
        exact_p = float(matrix[hg, ag]) if hg < matrix.shape[0] and ag < matrix.shape[1] else 1e-15
        top_h, top_a = np.unravel_index(int(np.argmax(matrix)), matrix.shape)
        rows.append({
            "league": row.league, "season": row.season,
            "date": pd.Timestamp(row.date).date().isoformat(),
            "match_id": row.match_id, "home_team": row.home_team, "away_team": row.away_team,
            "actual_score": f"{hg}-{ag}", "actual_class": actual_class(hg, ag),
            "elo_diff_pre": row.elo_diff_pre, "elo_diff_scaled": row.elo_diff_scaled,
            "elo_beta": model["elo_beta"], "lambda_home": lh, "lambda_away": la,
            "p_home_win": float(wdl[0]), "p_draw": float(wdl[1]), "p_away_win": float(wdl[2]),
            "score_exact_probability": exact_p,
            "score_log_loss": float(-np.log(max(exact_p, 1e-15))),
            "score_brier": padded_score_brier(matrix, hg, ag),
            "top_scoreline": f"{top_h}-{top_a}",
            "top_scoreline_correct": bool(top_h == hg and top_a == ag),
            "score_matrix_sum": float(matrix.sum()), "wdl_probability_sum": float(wdl.sum()),
        })
    return pd.DataFrame(rows), {"league": league_matches.iloc[0].league, "season": season,
        "train_matches": len(train), "evaluation_matches": len(evaluation),
        "elo_beta": model["elo_beta"], "optimizer_message": model["optimizer_message"]}


def wdl_losses(p: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    p = np.clip(np.asarray(p, dtype=float), 1e-15, 1.0)
    p /= p.sum(axis=1, keepdims=True)
    onehot = np.eye(3)[np.asarray(y, dtype=int)]
    return -np.log(p[np.arange(len(y)), y]), np.square(p - onehot).sum(axis=1)


def paired_cluster_bootstrap(frame: pd.DataFrame, candidate_ll: str, candidate_br: str,
                             baseline_ll: str, baseline_br: str, seed: int,
                             replicates: int = 20000) -> tuple[float, float, float, float, float, float]:
    rng = np.random.default_rng(seed)
    ll_sums, br_sums, counts = [], [], []
    for _, league in frame.groupby("league", sort=True):
        blocks = []
        for _, block in league.groupby("season", sort=True):
            blocks.append((
                float((block[baseline_ll] - block[candidate_ll]).sum()),
                float((block[baseline_br] - block[candidate_br]).sum()),
                len(block),
            ))
        if len(blocks) < 2:
            raise ValueError("At least two season clusters per league are required.")
        arr = np.asarray(blocks, dtype=float)
        idx = rng.integers(0, len(arr), size=(replicates, len(arr)))
        ll_sums.append(arr[idx, 0].sum(axis=1))
        br_sums.append(arr[idx, 1].sum(axis=1))
        counts.append(arr[idx, 2].sum(axis=1))
    total_ll = np.sum(ll_sums, axis=0)
    total_br = np.sum(br_sums, axis=0)
    total_n = np.sum(counts, axis=0)
    ll_samples, br_samples = total_ll / total_n, total_br / total_n
    point_ll = float(sum((frame[baseline_ll] - frame[candidate_ll]).sum() for _ in [0]) / len(frame))
    point_br = float((frame[baseline_br] - frame[candidate_br]).sum() / len(frame))
    ll_low, ll_high = np.quantile(ll_samples, [0.025, 0.975])
    br_low, br_high = np.quantile(br_samples, [0.025, 0.975])
    return point_ll, float(ll_low), float(ll_high), point_br, float(br_low), float(br_high)


def main() -> None:
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    matches = pd.read_csv(OUT / "multileague_v16_matches_clean.csv", parse_dates=["date"])
    matches["match_id"] = matches["match_id"].astype(str)
    feature_parts = []
    for _, group in matches.groupby("league", sort=True):
        feature_parts.append(pre_match_elo_features(group))
    features = pd.concat(feature_parts, ignore_index=True)
    matches["match_id"] = matches["match_id"].astype(str)
    enriched = matches.merge(features, on="match_id", how="left", validate="one_to_one")
    if enriched[["elo_diff_pre", "elo_diff_scaled"]].isna().any().any():
        raise AssertionError("Missing pre-match Elo features.")
    all_predictions, fold_rows = [], []
    for league in config["leagues"]:
        group = enriched[enriched.league == league].copy()
        for i in range(2, len(config["seasons"])):
            season = config["seasons"][i]
            pred, fold = evaluate_fold(group, season, config["seasons"][:i], float(config["regularization_alpha"]))
            all_predictions.append(pred)
            fold_rows.append(fold)
    candidate = pd.concat(all_predictions, ignore_index=True)
    baseline = pd.read_csv(OUT / "multileague_v16_rolling_predictions.csv")
    baseline["match_id"] = baseline.apply(
        lambda r: f"{r['league']}:{r['season']}:{r.name + 1}", axis=1
    ) if "match_id" not in baseline.columns else baseline["match_id"].astype(str)
    # Stable fixture keys avoid relying on row order or generated source indices.
    keys = ["league", "season", "date", "home_team", "away_team", "actual_class"]
    base_keys = baseline[keys + ["lambda_home", "lambda_away", *WDL_COLUMNS]].copy()
    base_keys = base_keys.rename(columns={"p_home_win": "base_p_home_win", "p_draw": "base_p_draw", "p_away_win": "base_p_away_win"})
    candidate = candidate.merge(base_keys, on=keys, how="inner", validate="one_to_one", suffixes=("", "_base"))
    if len(candidate) != len(baseline):
        raise AssertionError("V1.7 and V1.6 predictions do not align one-to-one.")
    base_rows = []
    for row in candidate.itertuples(index=False):
        result = score_matrix(float(row.lambda_home_base), float(row.lambda_away_base))
        matrix = result["matrix"]
        hg, ag = map(int, row.actual_score.split("-"))
        exact = float(matrix[hg, ag]) if hg < matrix.shape[0] and ag < matrix.shape[1] else 1e-15
        base_rows.append({
            "base_score_log_loss": float(-np.log(max(exact, 1e-15))),
            "base_score_brier": padded_score_brier(matrix, hg, ag),
            "base_top_scoreline_correct": bool(np.unravel_index(int(np.argmax(matrix)), matrix.shape) == (hg, ag)),
        })
    candidate = pd.concat([candidate.reset_index(drop=True), pd.DataFrame(base_rows)], axis=1)
    y = candidate.actual_class.to_numpy(dtype=int)
    cand_ll, cand_br = wdl_losses(candidate[WDL_COLUMNS].to_numpy(), y)
    base_ll, base_br = wdl_losses(candidate[BASELINE_COLUMNS].to_numpy(), y)
    candidate["wdl_log_loss"] = cand_ll
    candidate["wdl_brier"] = cand_br
    candidate["base_wdl_log_loss"] = base_ll
    candidate["base_wdl_brier"] = base_br
    overall = {
        "scope": "OVERALL", "matches": len(candidate),
        "v16_wdl_log_loss": float(base_ll.mean()), "v17_wdl_log_loss": float(cand_ll.mean()),
        "v16_wdl_brier": float(base_br.mean()), "v17_wdl_brier": float(cand_br.mean()),
        "v16_score_log_loss": float(candidate.base_score_log_loss.mean()),
        "v17_score_log_loss": float(candidate.score_log_loss.mean()),
        "v16_score_brier": float(candidate.base_score_brier.mean()),
        "v17_score_brier": float(candidate.score_brier.mean()),
        "v16_top_scoreline_accuracy": float(candidate.base_top_scoreline_correct.mean()),
        "v17_top_scoreline_accuracy": float(candidate.top_scoreline_correct.mean()),
        "v17_mean_elo_beta": float(candidate.elo_beta.mean()),
    }
    comparison = [overall]
    for league, block in candidate.groupby("league", sort=True):
        comparison.append({
            "scope": league, "matches": len(block),
            "v16_wdl_log_loss": block.base_wdl_log_loss.mean(), "v17_wdl_log_loss": block.wdl_log_loss.mean(),
            "v16_wdl_brier": block.base_wdl_brier.mean(), "v17_wdl_brier": block.wdl_brier.mean(),
            "v16_score_log_loss": block.base_score_log_loss.mean(), "v17_score_log_loss": block.score_log_loss.mean(),
            "v16_score_brier": block.base_score_brier.mean(), "v17_score_brier": block.score_brier.mean(),
            "v16_top_scoreline_accuracy": block.base_top_scoreline_correct.mean(),
            "v17_top_scoreline_accuracy": block.top_scoreline_correct.mean(),
            "v17_mean_elo_beta": block.elo_beta.mean(),
        })
    for (league, season), block in candidate.groupby(["league", "season"], sort=True):
        comparison.append({
            "scope": f"{league}/{season}", "matches": len(block),
            "v16_wdl_log_loss": block.base_wdl_log_loss.mean(), "v17_wdl_log_loss": block.wdl_log_loss.mean(),
            "v16_wdl_brier": block.base_wdl_brier.mean(), "v17_wdl_brier": block.wdl_brier.mean(),
            "v16_score_log_loss": block.base_score_log_loss.mean(), "v17_score_log_loss": block.score_log_loss.mean(),
            "v16_score_brier": block.base_score_brier.mean(), "v17_score_brier": block.score_brier.mean(),
            "v16_top_scoreline_accuracy": block.base_top_scoreline_correct.mean(),
            "v17_top_scoreline_accuracy": block.top_scoreline_correct.mean(),
            "v17_mean_elo_beta": block.elo_beta.mean(),
        })
    comparisons = pd.DataFrame(comparison)
    bootstrap_rows = []
    bootstrap_scopes = [("OVERALL", candidate)] + [
        (league, block) for league, block in candidate.groupby("league", sort=True)
    ]
    for scope_index, (scope, scope_frame) in enumerate(bootstrap_scopes):
        for metric_index, (metric, cand_ll, cand_br, base_ll, base_br) in enumerate([
            ("wdl", "wdl_log_loss", "wdl_brier", "base_wdl_log_loss", "base_wdl_brier"),
            ("scoreline", "score_log_loss", "score_brier", "base_score_log_loss", "base_score_brier"),
        ]):
            ci = paired_cluster_bootstrap(
                scope_frame, cand_ll, cand_br, base_ll, base_br,
                20261230 + scope_index * 100 + metric_index,
            )
            bootstrap_rows.append({
                "scope": scope,
                "metric": metric,
                "delta_v16_minus_v17_log_loss": ci[0],
                "log_loss_ci95_low": ci[1],
                "log_loss_ci95_high": ci[2],
                "delta_v16_minus_v17_brier": ci[3],
                "brier_ci95_low": ci[4],
                "brier_ci95_high": ci[5],
                "resampling_unit": "league-season",
                "bootstrap_replicates": 20000,
            })
    OUT.mkdir(exist_ok=True)
    candidate.to_csv(OUT / "multileague_v17_predictions.csv", index=False)
    comparisons.to_csv(OUT / "multileague_v17_comparison.csv", index=False)
    pd.DataFrame(fold_rows).to_csv(OUT / "multileague_v17_folds.csv", index=False)
    pd.DataFrame(bootstrap_rows).to_csv(OUT / "multileague_v17_bootstrap.csv", index=False)
    report = [
        "# LongPan V1.7 - Dynamic Elo-integrated scoreline model", "",
        "## Protocol",
        "- The Elo feature is computed chronologically from historical results only. Every match uses ratings immediately before its date.",
        "- All fixtures on the same date are predicted before any result from that date updates ratings.",
        "- Each expanding-window fold fits the Elo coefficient jointly with attack, defence, league scoring level and home advantage using training matches only.",
        "- Elo difference is scaled by 400 rating points. The coefficient is regularized using the existing alpha=0.08; no evaluation-season tuning is performed.",
        "- V1.6 Poisson and V1.7 predictions are compared on exactly the same OOS fixtures. W/D/L is always summed from the model's own score matrix.",
        "- Scoreline Log Loss uses the probability assigned to the observed exact score. Scoreline Brier uses a fixed 41x41 score grid.",
        "- Bootstrap resamples complete league-season blocks within each league (20,000 replicates).", "",
        "## Overall, league and league-season metrics",
        comparisons.to_string(index=False), "",
        "## Overall and per-league season-block paired bootstrap",
        pd.DataFrame(bootstrap_rows).to_string(index=False), "",
        "Positive V1.6-minus-V1.7 delta means V1.7 has lower loss. The small number of season clusters requires cautious interpretation.",
        "",
        "## Production decision",
        "The pooled result is not sufficient for promotion. Each league must be reviewed independently; a gain concentrated in one league does not establish cross-league robustness.",
        "V1.7 remains experimental until both leagues show consistent out-of-sample improvement in W/D/L and exact-score metrics with season-block intervals excluding zero. V1.6 remains the production baseline unless that gate is met.",
    ]
    (ROOT / "V1_7_ELO_INTEGRATED_SCORELINE_REPORT.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(comparisons.to_string(index=False))
    print(pd.DataFrame(bootstrap_rows).to_string(index=False))


if __name__ == "__main__":
    main()
