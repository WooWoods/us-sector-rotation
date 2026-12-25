"""Tests for CMF, dollar volume ratio, and relative returns."""

import numpy as np
import pandas as pd
import pytest

from sector_rotation.analytics.money_flow import compute_flow_metrics, select_top_themes
from sector_rotation.models import TickerSpec


def _make_bars(
    closes: np.ndarray,
    close_pos: float = 0.8,
    vol_base: float = 1_000_000.0,
    last5_mult: float = 1.0,
) -> pd.DataFrame:
    """Build OHLCV bars whose close sits at ``close_pos`` of the day range."""
    n = len(closes)
    dates = pd.bdate_range("2026-10-01", periods=n)
    lows = closes * 0.99
    highs = closes * 1.01
    spread = highs - lows
    adj_closes = lows + spread * close_pos
    vols = np.full(n, vol_base)
    vols[-5:] = vol_base * last5_mult
    return pd.DataFrame(
        {
            "Open": closes,
            "High": highs,
            "Low": lows,
            "Close": adj_closes,
            "Volume": vols,
        },
        index=dates,
    )


def test_compute_flow_metrics_cmf_and_volume_ratio() -> None:
    n = 30
    spy_bars = _make_bars(np.full(n, 100.0), close_pos=0.5, last5_mult=1.0)
    # Bullish close near high (MFM = +0.6) and 2x volume in last 5 days
    smh_closes = np.linspace(100.0, 115.0, n)
    smh_bars = _make_bars(smh_closes, close_pos=0.8, last5_mult=2.0)

    # Flat High == Low to verify zero-division guard
    flat_dates = pd.bdate_range("2026-10-01", periods=n)
    flat_bars = pd.DataFrame(
        {
            "Open": np.full(n, 50.0),
            "High": np.full(n, 50.0),
            "Low": np.full(n, 50.0),
            "Close": np.full(n, 50.0),
            "Volume": np.full(n, 100_000.0),
        },
        index=flat_dates,
    )

    metrics = compute_flow_metrics(
        [TickerSpec("SMH", "半导体", "SMH"), TickerSpec("FLAT", "测试", "FLAT")],
        {"SPY": spy_bars, "SMH": smh_bars, "FLAT": flat_bars},
    )
    assert metrics["SMH"].cmf_20 == pytest.approx(0.6, abs=0.01)
    assert metrics["SMH"].vol_ratio_5_20 > 1.4
    assert metrics["SMH"].excess_5d > 0.0
    assert metrics["FLAT"].cmf_20 == 0.0

    top = select_top_themes(metrics, top_n=1)
    assert len(top) == 1
    assert top[0].symbol == "SMH"
