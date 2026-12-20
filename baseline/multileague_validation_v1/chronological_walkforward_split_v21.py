"""Strict chronological walk-forward split utilities for LongPan V2.1.

Date-only archives use calendar boundaries; fixtures on the boundary date are
purged from both train and test because kickoff timezone/order is unverified.
"""
from __future__ import annotations

from datetime import date
from typing import Any


def _iso_date(value: Any) -> date:
    if not isinstance(value, str):
        raise ValueError("date_must_be_iso")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("date_must_be_iso") from exc
    if parsed.isoformat() != value:
        raise ValueError("date_must_be_iso")
    return parsed


def chronological_split(fixtures: list[dict[str, Any]], train_end: str,
                        test_start: str, test_end: str) -> dict[str, Any]:
    """Split fixtures into strict prior train and test date ranges.

    Train: date < train_end
    Purge: train_end <= date < test_start
    Test: test_start < date <= test_end
    Purge test_start itself to avoid same-day ambiguity. Caller must choose
    boundaries with test_start > train_end.
    """
    if not isinstance(fixtures, list):
        raise ValueError("fixtures_must_be_list")
    end_train, start_test, end_test = map(_iso_date, (train_end, test_start, test_end))
    if not end_train < start_test < end_test:
        raise ValueError("boundaries_must_be_strictly_increasing")
    ids = set()
    train, test, purged, excluded_future = [], [], [], []
    for row in fixtures:
        if not isinstance(row, dict):
            raise ValueError("fixture_must_be_object")
        fid = row.get("fixture_id")
        if not isinstance(fid, str) or not fid.strip():
            raise ValueError("fixture_id_required")
        if fid in ids:
            raise ValueError("duplicate_fixture_id")
        ids.add(fid)
        d = _iso_date(row.get("date"))
        if d < end_train:
            train.append(row)
        elif d <= start_test:
            purged.append(row)
        elif d <= end_test:
            test.append(row)
        else:
            excluded_future.append(row)
    train.sort(key=lambda x: (x["date"], x["fixture_id"]))
    test.sort(key=lambda x: (x["date"], x["fixture_id"]))
    purged.sort(key=lambda x: (x["date"], x["fixture_id"]))
    excluded_future.sort(key=lambda x: (x["date"], x["fixture_id"]))
    return {
        "schema": "longpan_v21_chronological_split_v1",
        "train_end_exclusive": end_train.isoformat(),
        "test_start_exclusive": start_test.isoformat(),
        "test_end_inclusive": end_test.isoformat(),
        "train": train,
        "test": test,
        "purged_boundary_rows": purged,
        "excluded_future_rows": excluded_future,
        "train_test_date_overlap": False,
        "random_split_used": False,
        "limitations": ["date-only split; same-day kickoff order and timezone unavailable",
                        "boundary dates are conservatively purged"],
    }
