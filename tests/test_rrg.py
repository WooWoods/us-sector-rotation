"""Tests for JdK-style RRG rotation calculations and quadrant transitions."""

import numpy as np
import pandas as pd

from sector_rotation.analytics.rrg import classify_quadrant, compute_sector_rrg
from sector_rotation.models import TickerSpec


def _make_close_series(closes: np.ndarray, start: str = "2026-08-01") -> pd.DataFrame:
    dates = pd.bdate_range(start=start, periods=len(closes))
    return pd.DataFrame(
        {
            "Open": closes,
            "High": closes * 1.01,
            "Low": closes * 0.99,
            "Close": closes,
            "Volume": np.full(len(closes), 1_000_000.0),
        },
        index=dates,
    )


def test_classify_quadrant_boundaries() -> None:
    assert classify_quadrant(101.0, 100.5) == "Leading"
    assert classify_quadrant(101.0, 99.5) == "Weakening"
    assert classify_quadrant(99.0, 99.5) == "Lagging"
    assert classify_quadrant(99.0, 100.5) == "Improving"


def test_compute_sector_rrg_identifies_leader_and_transition() -> None:
    n = 80
    spy_close = np.linspace(100.0, 110.0, n)
    # Strong steady outperformance -> Leading
    xlk_close = np.linspace(100.0, 140.0, n)
    # Sluggish first 55 bars, then an accelerating quadratic rebound over
    # the last 25 bars -> RS-Ratio strongly above 100 with still-rising momentum
    xli_close = np.concatenate(
        [
            np.linspace(100.0, 92.0, 55),
            92.0 + np.linspace(0.0, 1.0, 25) ** 2 * 16.0,
        ]
    )
    # Identical to benchmark -> zero relative variance, must map to (100, 100)
    xlp_close = spy_close.copy()

    bars = {
        "SPY": _make_close_series(spy_close),
        "XLK": _make_close_series(xlk_close),
        "XLI": _make_close_series(xli_close),
        "XLP": _make_close_series(xlp_close),
    }
    specs = [
        TickerSpec("XLK", "科技", "XLK · Tech"),
        TickerSpec("XLI", "工业", "XLI · Ind"),
        TickerSpec("XLP", "必选消费", "XLP · Stap"),
    ]
    results = compute_sector_rrg(specs, bars, benchmark="SPY", trail_len=5)
    by_sym = {item.symbol: item for item in results}

    assert len(results) == 3
    assert len(by_sym["XLK"].trail) == 5
    assert by_sym["XLK"].rs_ratio > 100.0
    assert by_sym["XLI"].rs_momentum > 100.0
    assert by_sym["XLP"].rs_ratio == 100.0
    assert by_sym["XLP"].rs_momentum == 100.0
