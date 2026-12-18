from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import gammaln
from scipy.stats import poisson

REQUIRED_COLUMNS = [
    "match_id", "season", "date", "home_team", "away_team",
    "home_goals", "away_goals",
]


def clean_matches(df: pd.DataFrame) -> pd.DataFrame:
    """Validate and standardize historical full-time results."""
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    out = df[REQUIRED_COLUMNS].copy()
    out["date"] = pd.to_datetime(out["date"], errors="coerce")
    out["home_goals"] = pd.to_numeric(out["home_goals"], errors="coerce")
    out["away_goals"] = pd.to_numeric(out["away_goals"], errors="coerce")
    out = out.dropna(subset=REQUIRED_COLUMNS)

    out["home_team"] = out["home_team"].astype(str).str.strip()
    out["away_team"] = out["away_team"].astype(str).str.strip()
    valid = (
        (out["home_team"] != "") & (out["away_team"] != "") &
        (out["home_team"] != out["away_team"]) &
        (out["home_goals"] >= 0) & (out["away_goals"] >= 0) &
        (out["home_goals"] % 1 == 0) & (out["away_goals"] % 1 == 0)
    )
    out = out.loc[valid].copy()
    out = out.sort_values(["date", "match_id"]).drop_duplicates("match_id", keep="last")
    out["home_goals"] = out["home_goals"].astype(int)
    out["away_goals"] = out["away_goals"].astype(int)
    return out.sort_values(["date", "match_id"]).reset_index(drop=True)


@dataclass
class AttackDefenceModel:
    teams: List[str]
    mu: float
    home_advantage: float
    attack: Dict[str, float]
    defence: Dict[str, float]
    regularization_alpha: float
    success: bool
    message: str

    def predict_lambda(self, home_team: str, away_team: str) -> Tuple[float, float]:
        # Teams unseen in training receive neutral league-average effects.
        ah = self.attack.get(home_team, 0.0)
        aa = self.attack.get(away_team, 0.0)
        dh = self.defence.get(home_team, 0.0)
        da = self.defence.get(away_team, 0.0)
        return (
            math.exp(self.mu + self.home_advantage + ah - da),
            math.exp(self.mu + aa - dh),
        )


def fit_attack_defence(matches: pd.DataFrame, alpha: float = 0.08) -> AttackDefenceModel:
    """Joint Poisson attack/defence fit with sum-to-zero team effects and ridge shrinkage."""
    df = clean_matches(matches)
    if len(df) < 30:
        raise ValueError("At least 30 valid matches are required for a first fit.")

    teams = sorted(set(df.home_team) | set(df.away_team))
    n = len(teams)
    idx = {team: i for i, team in enumerate(teams)}
    hi = df.home_team.map(idx).to_numpy(dtype=int)
    ai = df.away_team.map(idx).to_numpy(dtype=int)
    yh = df.home_goals.to_numpy(dtype=float)
    ya = df.away_goals.to_numpy(dtype=float)

    def unpack(theta):
        mu, home_adv = theta[:2]
        att_free = theta[2:2 + n - 1]
        def_free = theta[2 + n - 1:2 + 2 * (n - 1)]
        att = np.r_[att_free, -np.sum(att_free)]
        deff = np.r_[def_free, -np.sum(def_free)]
        return mu, home_adv, att, deff

    def objective(theta):
        mu, home_adv, att, deff = unpack(theta)
        eta_h = np.clip(mu + home_adv + att[hi] - deff[ai], -8, 5)
        eta_a = np.clip(mu + att[ai] - deff[hi], -8, 5)
        nll = np.sum(np.exp(eta_h) - yh * eta_h + gammaln(yh + 1))
        nll += np.sum(np.exp(eta_a) - ya * eta_a + gammaln(ya + 1))
        return float(nll + alpha * (np.sum(att ** 2) + np.sum(deff ** 2)))

    avg_goals = max((yh.sum() + ya.sum()) / (2 * len(df)), 0.2)
    x0 = np.zeros(2 + 2 * (n - 1), dtype=float)
    x0[0] = math.log(avg_goals)
    result = minimize(
        objective, x0, method="L-BFGS-B",
        options={"maxiter": 3000, "ftol": 1e-11},
    )
    mu, home_adv, att, deff = unpack(result.x)

    return AttackDefenceModel(
        teams=teams,
        mu=float(mu),
        home_advantage=float(home_adv),
        attack={t: float(att[idx[t]]) for t in teams},
        defence={t: float(deff[idx[t]]) for t in teams},
        regularization_alpha=float(alpha),
        success=bool(result.success),
        message=str(result.message),
    )


def score_matrix(
    lam_home: float, lam_away: float, tail_tolerance: float = 1e-12
):
    """Independent Poisson score matrix; W/D/L are derived from this same matrix."""
    if not (
        np.isfinite(lam_home) and np.isfinite(lam_away)
        and lam_home > 0 and lam_away > 0
    ):
        raise ValueError("Expected goals must be finite positive numbers.")

    max_h = min(max(8, int(poisson.ppf(1 - tail_tolerance, lam_home))), 40)
    max_a = min(max(8, int(poisson.ppf(1 - tail_tolerance, lam_away))), 40)
    ph = poisson.pmf(np.arange(max_h + 1), lam_home)
    pa = poisson.pmf(np.arange(max_a + 1), lam_away)
    raw = np.outer(ph, pa)
    raw_mass = float(raw.sum())
    tail_mass = max(0.0, 1.0 - raw_mass)
    matrix = raw / raw_mass

    home_win = float(np.tril(matrix, k=-1).sum())
    draw = float(np.trace(matrix))
    away_win = float(np.triu(matrix, k=1).sum())
    return {
        "matrix": matrix,
        "max_home_goals": max_h,
        "max_away_goals": max_a,
        "raw_matrix_mass": raw_mass,
        "truncated_tail_mass": tail_mass,
        "home_win": home_win,
        "draw": draw,
        "away_win": away_win,
    }


def top_scorelines(matrix: np.ndarray, top_n: int = 10):
    cells = [
        (h, a, float(matrix[h, a]))
        for h in range(matrix.shape[0])
        for a in range(matrix.shape[1])
    ]
    return sorted(cells, key=lambda x: x[2], reverse=True)[:top_n]


def assert_probability_integrity(result: dict, tolerance: float = 1e-10) -> bool:
    matrix = result["matrix"]
    assert np.all(matrix >= 0), "Negative score probability found."
    assert abs(float(matrix.sum()) - 1.0) <= tolerance, "Score matrix does not sum to 1."
    total = result["home_win"] + result["draw"] + result["away_win"]
    assert abs(total - 1.0) <= tolerance, "W/D/L probabilities do not sum to 1."
    assert abs(result["home_win"] - np.tril(matrix, -1).sum()) <= tolerance
    assert abs(result["draw"] - np.trace(matrix)) <= tolerance
    assert abs(result["away_win"] - np.triu(matrix, 1).sum()) <= tolerance
    return True
