"""Unit tests for V1.8 prospective refresh helpers (no network, no model fitting)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

try:
    from prospective_refresh_v18 import (
        _extract_matchday,
        extract_finished_matches,
        REQUIRED_PREDICTION_COLUMNS,
    )
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from prospective_refresh_v18 import (
        _extract_matchday,
        extract_finished_matches,
        REQUIRED_PREDICTION_COLUMNS,
    )


def test_extract_matchday():
    assert _extract_matchday("Matchday 14") == "14"
    assert _extract_matchday("Round 3") == "3"
    assert _extract_matchday(None) == "unknown"
    assert _extract_matchday("") == "unknown"
    assert _extract_matchday("Final") == "unknown"


def test_extract_finished_matches_minimal(tmp_path):
    payload = {
        "name": "English Premier League",
        "matches": [
            {
                "round": "Matchday 1",
                "date": "2026-12-20",
                "team1": "Arsenal FC",
                "team2": "Chelsea FC",
                "score": {"ft": [2, 1]},
            },
            {
                "round": "Matchday 1",
                "date": "2026-12-20",
                "team1": "Liverpool FC",
                "team2": "Manchester City FC",
                "score": {"ft": [1, 1]},
            },
            {
                "date": "2026-12-21",
                "team1": "Scheduled Home",
                "team2": "Scheduled Away",
            },
        ],
    }
    raw = json.dumps(payload).encode("utf-8")
    aliases = pd.DataFrame(columns=["league", "raw_name", "canonical_name"])
    frame = extract_finished_matches(raw, "epl", aliases)
    assert len(frame) == 2
    assert set(frame.home_team) == {"Arsenal FC", "Liverpool FC"}
    assert all(frame.date.dt.strftime("%Y-%m-%d") == "2026-12-20")
    assert frame.match_id.nunique() == 2
    assert all(frame.match_id.str.startswith("epl:2026-27:1:2026-12-20:"))


def test_required_columns_constant():
    expected = {
        "model", "league", "season", "match_id", "date", "home_team", "away_team",
        "actual_score", "actual_class", "p_home_win", "p_draw", "p_away_win",
        "wdl_log_loss", "wdl_brier", "score_log_loss", "score_brier",
        "top_scoreline_correct", "matrix_sum", "wdl_sum",
    }
    assert set(REQUIRED_PREDICTION_COLUMNS) == expected
