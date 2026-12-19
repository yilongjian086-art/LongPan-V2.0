from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs"
CLASS_COLUMNS = ["p_home_win", "p_draw", "p_away_win"]
ELO_COLUMNS = ["elo_p_home_win", "elo_p_draw", "elo_p_away_win"]
FREQUENCY_COLUMNS = ["baseline_p_home_win", "baseline_p_draw", "baseline_p_away_win"]
K_FACTOR = 20.0
HOME_ADVANTAGE = 65.0
INITIAL_RATING = 1500.0
ELO_FACTOR = np.log(10.0) / 400.0


def actual_class(home_goals: int, away_goals: int) -> int:
    return 0 if home_goals > away_goals else (1 if home_goals == away_goals else 2)


def elo_probabilities(rating_difference: float, draw_parameter: float) -> np.ndarray:
    """Davidson three-outcome probabilities from a pre-match Elo difference."""
    if not np.isfinite(rating_difference) or not np.isfinite(draw_parameter) or draw_parameter <= 0:
        raise ValueError("Elo difference must be finite and draw parameter must be positive.")
    strength = np.clip(ELO_FACTOR * rating_difference, -20.0, 20.0)
    home_weight = np.exp(strength / 2.0)
    away_weight = np.exp(-strength / 2.0)
    draw_weight = float(draw_parameter)
    weights = np.array([home_weight, draw_weight, away_weight], dtype=float)
    return weights / weights.sum()


def binary_expected_home_score(rating_difference: float) -> float:
    value = np.clip(ELO_FACTOR * rating_difference, -30.0, 30.0)
    return float(1.0 / (1.0 + np.exp(-value)))


def update_ratings(
    ratings: dict[str, float],
    home_team: str,
    away_team: str,
    outcome: int,
    *,
    k_factor: float = K_FACTOR,
    home_advantage: float = HOME_ADVANTAGE,
) -> None:
    """Update ratings only after the match result is known."""
    home_rating = ratings.setdefault(home_team, INITIAL_RATING)
    away_rating = ratings.setdefault(away_team, INITIAL_RATING)
    expected = binary_expected_home_score(home_rating + home_advantage - away_rating)
    actual = 1.0 if outcome == 0 else (0.5 if outcome == 1 else 0.0)
    change = k_factor * (actual - expected)
    ratings[home_team] = home_rating + change
    ratings[away_team] = away_rating - change


def fit_draw_parameter(differences: np.ndarray, outcomes: np.ndarray) -> float:
    """Fit one Davidson draw parameter using training matches only."""
    differences = np.asarray(differences, dtype=float)
    outcomes = np.asarray(outcomes, dtype=int)
    if len(differences) != len(outcomes) or len(outcomes) == 0:
        raise ValueError("Training Elo differences and outcomes must be non-empty and aligned.")

    def objective(log_nu: float) -> float:
        nu = float(np.exp(log_nu))
        probs = np.vstack([elo_probabilities(d, nu) for d in differences])
        return float(-np.log(np.clip(probs[np.arange(len(outcomes)), outcomes], 1e-15, 1.0)).mean())

    result = minimize_scalar(objective, bounds=(-5.0, 3.0), method="bounded")
    if not result.success or not np.isfinite(result.fun):
        raise RuntimeError("Could not fit Elo draw parameter on training data.")
    return float(np.exp(result.x))


def _ordered_matches(frame: pd.DataFrame) -> pd.DataFrame:
    required = {"date", "home_team", "away_team", "home_goals", "away_goals"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Clean match data missing columns: {sorted(missing)}")
    out = frame.copy()
    out["date"] = pd.to_datetime(out["date"], errors="raise")
    return out.sort_values(["date", "home_team", "away_team"]).reset_index(drop=True)


def build_elo_predictions(matches: pd.DataFrame, config: dict) -> pd.DataFrame:
    """Expanding-window Elo predictions; each evaluation prediction is pre-match."""
    rows: list[dict] = []
    seasons = config["seasons"]
    for league in config["leagues"]:
        league_matches = _ordered_matches(matches[matches["league"] == league])
        for season_index in range(2, len(seasons)):
            season = seasons[season_index]
            train = _ordered_matches(league_matches[league_matches["season"].isin(seasons[:season_index])])
            evaluation = _ordered_matches(league_matches[league_matches["season"] == season])
            ratings: dict[str, float] = {}
            train_diffs, train_outcomes = [], []

            # Fixtures sharing a date are treated as simultaneous because source data
            # does not provide reliable kickoff timestamps. No same-day result can
            # influence another same-day prediction.
            for _, day in train.groupby("date", sort=True):
                day_items = []
                for match in day.itertuples(index=False):
                    home_rating = ratings.setdefault(match.home_team, INITIAL_RATING)
                    away_rating = ratings.setdefault(match.away_team, INITIAL_RATING)
                    difference = home_rating + HOME_ADVANTAGE - away_rating
                    outcome = actual_class(int(match.home_goals), int(match.away_goals))
                    train_diffs.append(difference)
                    train_outcomes.append(outcome)
                    day_items.append((match.home_team, match.away_team, outcome))
                for home_team, away_team, outcome in day_items:
                    update_ratings(ratings, home_team, away_team, outcome)

            draw_parameter = fit_draw_parameter(np.asarray(train_diffs), np.asarray(train_outcomes))
            for _, day in evaluation.groupby("date", sort=True):
                day_items = []
                day_rows = []
                for match in day.itertuples(index=False):
                    home_rating = ratings.setdefault(match.home_team, INITIAL_RATING)
                    away_rating = ratings.setdefault(match.away_team, INITIAL_RATING)
                    difference = home_rating + HOME_ADVANTAGE - away_rating
                    probs = elo_probabilities(difference, draw_parameter)
                    outcome = actual_class(int(match.home_goals), int(match.away_goals))
                    day_rows.append({
                        "league": league,
                        "season": season,
                        "date": pd.Timestamp(match.date).date().isoformat(),
                        "home_team": match.home_team,
                        "away_team": match.away_team,
                        "actual_class": outcome,
                        "elo_rating_difference_pre_match": difference,
                        "elo_draw_parameter": draw_parameter,
                        "elo_p_home_win": float(probs[0]),
                        "elo_p_draw": float(probs[1]),
                        "elo_p_away_win": float(probs[2]),
                        "elo_probability_sum": float(probs.sum()),
                        "elo_home_rating_pre_match": home_rating,
                        "elo_away_rating_pre_match": away_rating,
                    })
                    day_items.append((match.home_team, match.away_team, outcome))
                rows.extend(day_rows)
                # Apply all results only after every fixture on this date was predicted.
                for home_team, away_team, outcome in day_items:
                    update_ratings(ratings, home_team, away_team, outcome)

    result = pd.DataFrame(rows)
    if result.empty:
        raise ValueError("No Elo out-of-sample predictions were generated.")
    if not np.allclose(result[ELO_COLUMNS].sum(axis=1).to_numpy(), 1.0, atol=1e-10):
        raise AssertionError("Elo W/D/L probabilities do not sum to one.")
    return result


def temperature_scale(probabilities: np.ndarray, temperature: float) -> np.ndarray:
    if not np.isfinite(temperature) or temperature <= 0:
        raise ValueError("Temperature must be finite and positive.")
    p = np.clip(np.asarray(probabilities, dtype=float), 1e-15, 1.0)
    logits = np.log(p) / temperature
    logits -= logits.max(axis=1, keepdims=True)
    scaled = np.exp(logits)
    return scaled / scaled.sum(axis=1, keepdims=True)


def fit_temperature(probabilities: np.ndarray, outcomes: np.ndarray) -> float:
    """Fit temperature on past OOS predictions only."""
    p = np.asarray(probabilities, dtype=float)
    y = np.asarray(outcomes, dtype=int)
    if len(p) != len(y) or len(y) == 0:
        raise ValueError("Temperature fitting requires non-empty aligned history.")

    def objective(temperature: float) -> float:
        calibrated = temperature_scale(p, temperature)
        return float(-np.log(np.clip(calibrated[np.arange(len(y)), y], 1e-15, 1.0)).mean())

    result = minimize_scalar(objective, bounds=(0.5, 3.0), method="bounded")
    if not result.success or not np.isfinite(result.fun):
        raise RuntimeError("Temperature optimization failed.")
    return float(result.x)


def add_walk_forward_calibration(predictions: pd.DataFrame, seasons: list[str]) -> pd.DataFrame:
    """Calibrate each league-season using only earlier OOS seasons of that league."""
    out = predictions.copy()
    out["temperature"] = 1.0
    out["calibration_history_matches"] = 0
    out["calibration_method"] = "identity_no_prior_oos"
    out[["cal_p_home_win", "cal_p_draw", "cal_p_away_win"]] = out[CLASS_COLUMNS].to_numpy()

    season_order = {season: i for i, season in enumerate(seasons)}
    for league, league_group in out.groupby("league", sort=True):
        prior = pd.DataFrame()
        for season in sorted(league_group["season"].unique(), key=lambda s: season_order[s]):
            mask = (out["league"] == league) & (out["season"] == season)
            current = out.loc[mask].copy()
            if len(prior):
                temperature = fit_temperature(
                    prior[CLASS_COLUMNS].to_numpy(),
                    prior["actual_class"].to_numpy(dtype=int),
                )
                calibrated = temperature_scale(current[CLASS_COLUMNS].to_numpy(), temperature)
                method = "temperature_from_prior_oos_only"
            else:
                temperature = 1.0
                calibrated = current[CLASS_COLUMNS].to_numpy(dtype=float)
                method = "identity_no_prior_oos"
            out.loc[mask, "temperature"] = temperature
            out.loc[mask, "calibration_history_matches"] = len(prior)
            out.loc[mask, "calibration_method"] = method
            out.loc[mask, ["cal_p_home_win", "cal_p_draw", "cal_p_away_win"]] = calibrated
            prior = pd.concat([prior, current], ignore_index=True)
    return out


def _losses(probabilities: np.ndarray, outcomes: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    p = np.clip(np.asarray(probabilities, dtype=float), 1e-15, 1.0)
    p /= p.sum(axis=1, keepdims=True)
    y = np.asarray(outcomes, dtype=int)
    one_hot = np.eye(3)[y]
    return -np.log(p[np.arange(len(y)), y]), ((p - one_hot) ** 2).sum(axis=1)


def _paired_ci(left: np.ndarray, right: np.ndarray, seed: int, replicates: int = 20000) -> tuple[float, float, float]:
    delta = np.asarray(left, dtype=float) - np.asarray(right, dtype=float)
    rng = np.random.default_rng(seed)
    samples = np.empty(replicates, dtype=float)
    batch = 250
    for start in range(0, replicates, batch):
        size = min(batch, replicates - start)
        idx = rng.integers(0, len(delta), size=(size, len(delta)))
        samples[start:start + size] = delta[idx].mean(axis=1)
    low, high = np.quantile(samples, [0.025, 0.975])
    return float(delta.mean()), float(low), float(high)


def compare_group(group: pd.DataFrame, scope_type: str, scope: str, seed: int) -> dict:
    y = group["actual_class"].to_numpy(dtype=int)
    arrays = {
        "poisson": group[CLASS_COLUMNS].to_numpy(dtype=float),
        "elo": group[ELO_COLUMNS].to_numpy(dtype=float),
        "frequency": group[FREQUENCY_COLUMNS].to_numpy(dtype=float),
        "poisson_calibrated": group[["cal_p_home_win", "cal_p_draw", "cal_p_away_win"]].to_numpy(dtype=float),
    }
    losses = {name: _losses(p, y) for name, p in arrays.items()}
    row = {"scope_type": scope_type, "scope": scope, "matches": len(group)}
    for name, (ll, br) in losses.items():
        row[f"{name}_log_loss"] = float(ll.mean())
        row[f"{name}_brier"] = float(br.mean())
        row[f"{name}_accuracy"] = float((arrays[name].argmax(axis=1) == y).mean())
    for index, challenger in enumerate(["elo", "frequency", "poisson_calibrated"]):
        for metric_index, metric in enumerate(["log_loss", "brier"]):
            delta, low, high = _paired_ci(
                losses["poisson"][metric_index], losses[challenger][metric_index],
                seed + index * 10 + metric_index,
            )
            prefix = f"poisson_minus_{challenger}_{metric}"
            row[f"{prefix}_delta"] = delta
            row[f"{prefix}_ci95_low"] = low
            row[f"{prefix}_ci95_high"] = high
    return row


def build_comparisons(predictions: pd.DataFrame) -> pd.DataFrame:
    rows = [compare_group(predictions, "overall", "ALL", 20261221)]
    for league_index, (league, league_group) in enumerate(predictions.groupby("league", sort=True)):
        rows.append(compare_group(league_group, "league", league, 20261230 + league_index * 100))
        for season_index, (season, season_group) in enumerate(league_group.groupby("season", sort=True)):
            rows.append(compare_group(
                season_group, "league_season", f"{league}/{season}",
                20261300 + league_index * 100 + season_index,
            ))
    return pd.DataFrame(rows)


def reliability_table(predictions: pd.DataFrame, bins: int = 10) -> pd.DataFrame:
    """One-vs-rest reliability bins for each outcome class."""
    rows = []
    for model_name, columns in [
        ("poisson_raw", CLASS_COLUMNS),
        ("poisson_walk_forward_calibrated", ["cal_p_home_win", "cal_p_draw", "cal_p_away_win"]),
        ("elo", ELO_COLUMNS),
    ]:
        probabilities = predictions[columns].to_numpy(dtype=float)
        outcomes = predictions["actual_class"].to_numpy(dtype=int)
        for class_index, class_name in enumerate(["home_win", "draw", "away_win"]):
            values = probabilities[:, class_index]
            bin_ids = np.minimum((values * bins).astype(int), bins - 1)
            for bin_index in range(bins):
                mask = bin_ids == bin_index
                if not mask.any():
                    continue
                rows.append({
                    "model": model_name,
                    "class": class_name,
                    "bin": bin_index,
                    "bin_lower": bin_index / bins,
                    "bin_upper": (bin_index + 1) / bins,
                    "matches": int(mask.sum()),
                    "mean_predicted_probability": float(values[mask].mean()),
                    "observed_frequency": float((outcomes[mask] == class_index).mean()),
                    "absolute_calibration_gap": float(abs(values[mask].mean() - (outcomes[mask] == class_index).mean())),
                })
    return pd.DataFrame(rows)


def main() -> None:
    import json

    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    matches = pd.read_csv(OUT / "multileague_v16_matches_clean.csv", parse_dates=["date"])
    base_predictions = pd.read_csv(OUT / "multileague_v16_rolling_predictions.csv")
    elo = build_elo_predictions(matches, config)
    keys = ["league", "season", "date", "home_team", "away_team", "actual_class"]
    merged = base_predictions.merge(elo, on=keys, how="inner", validate="one_to_one")
    if len(merged) != len(base_predictions):
        raise AssertionError("Elo predictions do not align one-to-one with all Poisson OOS matches.")
    merged = add_walk_forward_calibration(merged, config["seasons"])
    if not np.allclose(merged[["cal_p_home_win", "cal_p_draw", "cal_p_away_win"]].sum(axis=1), 1.0, atol=1e-10):
        raise AssertionError("Calibrated probabilities do not sum to one.")

    comparisons = build_comparisons(merged)
    reliability = reliability_table(merged)
    OUT.mkdir(exist_ok=True)
    merged.to_csv(OUT / "multileague_v16_predictions.csv", index=False)
    comparisons.to_csv(OUT / "multileague_v16_comparison.csv", index=False)
    reliability.to_csv(OUT / "multileague_v16_reliability.csv", index=False)

    overall = comparisons[comparisons["scope_type"] == "overall"].iloc[0]
    league_rows = comparisons[comparisons["scope_type"] == "league"]
    report = [
        "# LongPan V1.6 - Elo benchmark and probability calibration",
        "",
        "## Protocol",
        "",
        "- Elo starts each team at 1500; promoted/unseen teams retain neutral rating until observed.",
        "- Home advantage is fixed at 65 Elo points; K-factor is fixed at 20.",
        "- Ratings update by date. All fixtures on the same date are predicted before any same-day results update ratings; current results affect only later dates.",
        "- The Davidson draw parameter is fitted separately in each rolling fold using training matches only.",
        "- Temperature scaling is fitted separately by league using earlier out-of-sample seasons only. The first OOS season uses identity temperature (1.0).",
        "- Reliability bins are one-vs-rest, equal-width probability bins.",
        "",
        "## Overall comparison",
        "",
        f"- OOS matches: {int(overall['matches'])}",
        f"- Poisson Log Loss / Brier: {overall['poisson_log_loss']:.6f} / {overall['poisson_brier']:.6f}",
        f"- Elo Log Loss / Brier: {overall['elo_log_loss']:.6f} / {overall['elo_brier']:.6f}",
        f"- Frequency baseline Log Loss / Brier: {overall['frequency_log_loss']:.6f} / {overall['frequency_brier']:.6f}",
        f"- Walk-forward calibrated Poisson Log Loss / Brier: {overall['poisson_calibrated_log_loss']:.6f} / {overall['poisson_calibrated_brier']:.6f}",
        "",
        "## League comparison",
        "",
        "| League | Matches | Poisson LL | Elo LL | Frequency LL | Calibrated Poisson LL |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in league_rows.itertuples(index=False):
        report.append(
            f"| {row.scope} | {row.matches} | {row.poisson_log_loss:.6f} | {row.elo_log_loss:.6f} | "
            f"{row.frequency_log_loss:.6f} | {row.poisson_calibrated_log_loss:.6f} |"
        )
    overall_row = overall
    elo_ll_note = (
        "interval excludes zero and favors Elo" if overall_row["poisson_minus_elo_log_loss_ci95_low"] > 0
        else "interval excludes zero and favors Poisson" if overall_row["poisson_minus_elo_log_loss_ci95_high"] < 0
        else "interval includes zero; the difference is inconclusive"
    )
    elo_br_note = (
        "interval excludes zero and favors Elo" if overall_row["poisson_minus_elo_brier_ci95_low"] > 0
        else "interval excludes zero and favors Poisson" if overall_row["poisson_minus_elo_brier_ci95_high"] < 0
        else "interval includes zero; the difference is inconclusive"
    )
    cal_ll_low = overall_row["poisson_minus_poisson_calibrated_log_loss_ci95_low"]
    cal_ll_high = overall_row["poisson_minus_poisson_calibrated_log_loss_ci95_high"]
    cal_br_low = overall_row["poisson_minus_poisson_calibrated_brier_ci95_low"]
    cal_br_high = overall_row["poisson_minus_poisson_calibrated_brier_ci95_high"]
    if cal_ll_low > 0 and cal_br_low > 0:
        calibration_note = "both Log Loss and Brier intervals support the calibrated probabilities"
    elif cal_ll_high < 0 and cal_br_high < 0:
        calibration_note = "both Log Loss and Brier intervals support retaining raw Poisson probabilities"
    else:
        calibration_note = "the evidence is mixed or inconclusive; retain raw Poisson probabilities pending further validation"
    report += [
        "",
        "## Statistical interpretation",
        "",
        f"- Poisson minus Elo Log Loss delta: {overall_row['poisson_minus_elo_log_loss_delta']:+.6f} "
        f"(95% CI {overall_row['poisson_minus_elo_log_loss_ci95_low']:+.6f} to {overall_row['poisson_minus_elo_log_loss_ci95_high']:+.6f}). "
        f"The interval {elo_ll_note}.",
        f"- Poisson minus Elo Brier delta: {overall_row['poisson_minus_elo_brier_delta']:+.6f} "
        f"(95% CI {overall_row['poisson_minus_elo_brier_ci95_low']:+.6f} to {overall_row['poisson_minus_elo_brier_ci95_high']:+.6f}). "
        f"The interval {elo_br_note}.",
        f"- Poisson minus calibrated-Poisson Log Loss delta: {overall_row['poisson_minus_poisson_calibrated_log_loss_delta']:+.6f} "
        f"(95% CI {overall_row['poisson_minus_poisson_calibrated_log_loss_ci95_low']:+.6f} to {overall_row['poisson_minus_poisson_calibrated_log_loss_ci95_high']:+.6f}).",
        f"- Poisson minus calibrated-Poisson Brier delta: {overall_row['poisson_minus_poisson_calibrated_brier_delta']:+.6f} "
        f"(95% CI {overall_row['poisson_minus_poisson_calibrated_brier_ci95_low']:+.6f} to {overall_row['poisson_minus_poisson_calibrated_brier_ci95_high']:+.6f}).",
        f"- Walk-forward calibration assessment: {calibration_note}.",
        "- Elo predicts W/D/L only and does not provide a scoreline matrix. It is therefore a benchmark, not a drop-in replacement for the scoreline model.",
        "- League-level results differ: inspect the comparison CSV before drawing a cross-league conclusion.",
        "",
        "## Interpretation guardrails",
        "",
        "- Negative Poisson-minus-challenger loss deltas favor Poisson; inspect the paired 95% intervals in the comparison CSV.",
        "- A calibration improvement is not automatically a better ranking model; inspect Log Loss, Brier, and reliability bins together.",
        "- These historical leagues and seasons do not establish future profitability or superiority to bookmaker markets.",
        "- Elo settings are fixed in advance in this experiment; do not tune them against the evaluation seasons.",
        "",
        "## Reproducible outputs",
        "",
        "- `multileague_v16_predictions.csv`: aligned Poisson, Elo, frequency, and walk-forward calibrated probabilities.",
        "- `multileague_v16_comparison.csv`: overall, league, and season-level metrics with paired bootstrap intervals.",
        "- `multileague_v16_reliability.csv`: one-vs-rest reliability bins.",
    ]
    (ROOT / "V1_6_ELO_CALIBRATION_REPORT.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(comparisons.to_string(index=False))
    print("\nRELIABILITY BINS")
    print(reliability.to_string(index=False))
    print("\nSaved V1.6 predictions, comparisons, reliability table, and report.")


if __name__ == "__main__":
    main()
