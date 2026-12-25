"""Tests for market regime snapshot and macro ratio formatting."""

import numpy as np
import pandas as pd
import pytest

from sector_rotation.analytics.regime import compute_regime_snapshot


def _series_df(values: np.ndarray) -> pd.DataFrame:
    dates = pd.bdate_range("2026-10-01", periods=len(values))
    return pd.DataFrame(
        {
            "Open": values,
            "High": values,
            "Low": values,
            "Close": values,
            "Volume": np.full(len(values), 1_000_000.0),
        },
        index=dates,
    )


def test_compute_regime_snapshot_broadening_market() -> None:
    n = 30
    spy = np.linspace(100.0, 102.0, n)
    rsp = np.linspace(100.0, 110.0, n)  # Equal weight strongly outperforming
    qqq = np.linspace(100.0, 101.0, n)
    iwm = np.linspace(100.0, 108.0, n)
    vix = np.full(n, 15.0)
    vix[-1] = 14.2
    tnx = np.full(n, 42.5)  # Yahoo quotes TNX * 10
    tnx[-1] = 43.0

    bars = {
        "SPY": _series_df(spy),
        "RSP": _series_df(rsp),
        "QQQ": _series_df(qqq),
        "IWM": _series_df(iwm),
        "^VIX": _series_df(vix),
        "^TNX": _series_df(tnx),
    }
    benchmarks = {
        "spy": "SPY",
        "rsp": "RSP",
        "qqq": "QQQ",
        "iwm": "IWM",
        "vix": "^VIX",
        "tnx": "^TNX",
    }
    snap = compute_regime_snapshot(benchmarks, bars)
    assert snap.rsp_spy_5d > 0.0
    assert snap.rsp_spy_above_ma20 is True
    assert snap.tnx_yield_pct == pytest.approx(4.30, abs=0.01)
    assert snap.tnx_change_bps == pytest.approx(5.0, abs=0.1)
    assert snap.card_color == "green"
    assert "扩散" in snap.summary


def test_compute_regime_snapshot_missing_macro_degrades_to_zero() -> None:
    n = 30
    bars = {
        "SPY": _series_df(np.linspace(100.0, 101.0, n)),
        "RSP": _series_df(np.linspace(100.0, 100.5, n)),
        "QQQ": _series_df(np.linspace(100.0, 101.5, n)),
        "IWM": _series_df(np.linspace(100.0, 100.2, n)),
    }
    benchmarks = {"spy": "SPY", "rsp": "RSP", "qqq": "QQQ", "iwm": "IWM"}
    snap = compute_regime_snapshot(benchmarks, bars)
    assert snap.vix_level == 0.0
    assert snap.tnx_yield_pct == 0.0
    assert snap.card_color == "blue"


def test_compute_regime_snapshot_handles_direct_pct_tnx() -> None:
    n = 30
    tnx = np.full(n, 4.55)
    tnx[-1] = 4.60
    bars = {
        "SPY": _series_df(np.linspace(100.0, 101.0, n)),
        "RSP": _series_df(np.linspace(100.0, 100.5, n)),
        "QQQ": _series_df(np.linspace(100.0, 101.5, n)),
        "IWM": _series_df(np.linspace(100.0, 100.2, n)),
        "^TNX": _series_df(tnx),
    }
    benchmarks = {"spy": "SPY", "rsp": "RSP", "qqq": "QQQ", "iwm": "IWM", "tnx": "^TNX"}
    snap = compute_regime_snapshot(benchmarks, bars)
    assert snap.tnx_yield_pct == pytest.approx(4.60, abs=0.01)
    assert snap.tnx_change_bps == pytest.approx(5.0, abs=0.1)
