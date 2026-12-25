"""Price/volume money flow metrics (CMF, dollar-volume ratio, excess return)."""

from typing import Dict, List

import numpy as np
import pandas as pd

from sector_rotation.models import FlowMetrics, TickerSpec

CMF_WINDOW = 20
SHORT_WINDOW = 5
MIN_HISTORY_BARS = 21

# Composite score weights for thematic ETF ranking.
W_EXCESS_5D = 0.45
W_EXCESS_20D = 0.25
W_CMF = 0.20
W_VOL_RATIO = 0.10


def _pct_return(series: pd.Series, periods: int) -> float:
    """Return percentage change over ``periods`` bars (0.0 when undefined)."""
    if len(series) <= periods:
        return 0.0
    prev = float(series.iloc[-1 - periods])
    curr = float(series.iloc[-1])
    if prev == 0.0:
        return 0.0
    return (curr / prev - 1.0) * 100.0


def _compute_cmf_20(df: pd.DataFrame) -> float:
    """Compute Chaikin Money Flow over the last 20 bars.

    Days with ``High == Low`` contribute zero money-flow multiplier, and a
    zero total volume window yields ``0.0`` instead of dividing by zero.
    """
    tail = df.tail(CMF_WINDOW)
    if tail.empty:
        return 0.0
    hl_range = (tail["High"] - tail["Low"]).replace(0.0, np.nan)
    mfm = ((tail["Close"] - tail["Low"]) - (tail["High"] - tail["Close"])) / hl_range
    mfm = mfm.fillna(0.0)
    vol_sum = float(tail["Volume"].sum())
    if vol_sum <= 0.0:
        return 0.0
    mfv_sum = float((mfm * tail["Volume"]).sum())
    return mfv_sum / vol_sum


def _compute_vol_ratio(df: pd.DataFrame) -> float:
    """Ratio of 5-day mean dollar volume to 20-day mean dollar volume."""
    dollar_vol = df["Close"] * df["Volume"]
    mean_20 = float(dollar_vol.tail(CMF_WINDOW).mean())
    if mean_20 <= 0.0:
        return 1.0
    mean_5 = float(dollar_vol.tail(SHORT_WINDOW).mean())
    return mean_5 / mean_20


def compute_flow_metrics(
    specs: List[TickerSpec],
    bars: Dict[str, pd.DataFrame],
    benchmark: str = "SPY",
) -> Dict[str, FlowMetrics]:
    """Compute return, excess return, CMF(20), and volume ratio for ETFs.

    Args:
        specs: List of :class:`TickerSpec` objects to evaluate.
        bars: Mapping of symbol to cleaned OHLCV DataFrames.
        benchmark: Benchmark ticker symbol (default ``SPY``).

    Returns:
        Dictionary keyed by symbol containing :class:`FlowMetrics`.

    Raises:
        ValueError: If the benchmark lacks sufficient history.
    """
    if benchmark not in bars or len(bars[benchmark]) < MIN_HISTORY_BARS:
        raise ValueError(f"Benchmark '{benchmark}' lacks sufficient history")

    bench_close = bars[benchmark]["Close"]
    bench_5d = _pct_return(bench_close, SHORT_WINDOW)
    bench_20d = _pct_return(bench_close, CMF_WINDOW)

    results: Dict[str, FlowMetrics] = {}
    for spec in specs:
        df = bars.get(spec.symbol)
        if df is None or len(df) < MIN_HISTORY_BARS:
            continue
        close = df["Close"]
        ret_1d = _pct_return(close, 1)
        ret_5d = _pct_return(close, SHORT_WINDOW)
        ret_20d = _pct_return(close, CMF_WINDOW)
        excess_5d = ret_5d - bench_5d
        excess_20d = ret_20d - bench_20d
        cmf_20 = _compute_cmf_20(df)
        vol_ratio = _compute_vol_ratio(df)

        composite = (
            excess_5d * W_EXCESS_5D
            + excess_20d * W_EXCESS_20D
            + (cmf_20 * 100.0) * W_CMF
            + ((vol_ratio - 1.0) * 10.0) * W_VOL_RATIO
        )
        results[spec.symbol] = FlowMetrics(
            symbol=spec.symbol,
            name=spec.name,
            return_1d=round(ret_1d, 2),
            return_5d=round(ret_5d, 2),
            return_20d=round(ret_20d, 2),
            excess_5d=round(excess_5d, 2),
            excess_20d=round(excess_20d, 2),
            cmf_20=round(cmf_20, 3),
            vol_ratio_5_20=round(vol_ratio, 2),
            composite_score=round(composite, 2),
        )
    return results


def select_top_themes(
    theme_metrics: Dict[str, FlowMetrics], top_n: int = 5
) -> List[FlowMetrics]:
    """Return top N thematic ETFs ranked by composite momentum-flow score."""
    ordered = sorted(
        theme_metrics.values(),
        key=lambda item: item.composite_score,
        reverse=True,
    )
    return ordered[:top_n]
