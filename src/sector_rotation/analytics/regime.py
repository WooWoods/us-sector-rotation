"""Market style ratios (RSP/SPY, IWM/QQQ) and macro risk indicators."""

from typing import Dict, Optional, Tuple

import pandas as pd

from sector_rotation.models import RegimeSnapshot

MA_WINDOW = 20
SHORT_WINDOW = 5
VIX_PANIC_LEVEL = 22.0
VIX_SPIKE_CHANGE = 2.0
SPY_DROP_THRESHOLD = -0.8
RSP_OUTPERFORM_THRESHOLD = 0.3
IWM_UNDERPERFORM_THRESHOLD = -0.5


def _ratio_stats(
    num_df: pd.DataFrame, den_df: pd.DataFrame
) -> Tuple[float, float, bool]:
    """Return (5d change %, 20d change %, above MA20) for a price ratio."""
    aligned = pd.concat(
        [num_df["Close"].rename("num"), den_df["Close"].rename("den")],
        axis=1,
    ).dropna()
    ratio = aligned["num"] / aligned["den"]
    latest = float(ratio.iloc[-1])
    ret_5d = (latest / float(ratio.iloc[-1 - SHORT_WINDOW]) - 1.0) * 100.0
    ret_20d = (latest / float(ratio.iloc[-1 - MA_WINDOW]) - 1.0) * 100.0
    ma20 = float(ratio.tail(MA_WINDOW).mean())
    return round(ret_5d, 2), round(ret_20d, 2), latest >= ma20


def _pct_change(series: pd.Series, periods: int) -> float:
    return round(
        (float(series.iloc[-1]) / float(series.iloc[-1 - periods]) - 1.0) * 100.0,
        2,
    )


def _read_vix(vix_df: Optional[pd.DataFrame]) -> Tuple[float, float]:
    if vix_df is None or len(vix_df) < 2:
        return 0.0, 0.0
    level = round(float(vix_df["Close"].iloc[-1]), 2)
    change = round(float(vix_df["Close"].iloc[-1] - vix_df["Close"].iloc[-2]), 2)
    return level, change


def _read_tnx(tnx_df: Optional[pd.DataFrame]) -> Tuple[float, float]:
    if tnx_df is None or len(tnx_df) < 2:
        return 0.0, 0.0
    raw_curr = float(tnx_df["Close"].iloc[-1])
    raw_prev = float(tnx_df["Close"].iloc[-2])
    # Newer yfinance versions report ^TNX directly in percent (e.g. 4.55),
    # while some feeds report yield * 10 (e.g. 45.5).
    divisor = 10.0 if raw_curr > 20.0 else 1.0
    yield_pct = round(raw_curr / divisor, 2)
    prev_pct = raw_prev / divisor
    change_bps = round((yield_pct - prev_pct) * 100.0, 1)
    return yield_pct, change_bps


def _classify_regime(
    vix_level: float,
    vix_change: float,
    spy_1d: float,
    rsp_spy_5d: float,
    rsp_above: bool,
    iwm_qqq_5d: float,
    iwm_above: bool,
) -> Tuple[str, str]:
    """Map indicator readings to a one-line summary and card theme color."""
    if vix_level >= VIX_PANIC_LEVEL or (
        vix_change >= VIX_SPIKE_CHANGE and spy_1d <= SPY_DROP_THRESHOLD
    ):
        return "波动率抬升，市场偏向避险防御", "orange"
    if rsp_spy_5d > RSP_OUTPERFORM_THRESHOLD and rsp_above:
        return "等权跑赢市值加权，市场宽度健康扩散", "green"
    if iwm_qqq_5d < IWM_UNDERPERFORM_THRESHOLD and not iwm_above:
        return "资金回流大盘科技，小盘成长偏弱", "blue"
    return "结构均衡轮动，关注象限切换板块", "blue"


def compute_regime_snapshot(
    benchmarks: Dict[str, str],
    bars: Dict[str, pd.DataFrame],
) -> RegimeSnapshot:
    """Summarize market breadth, size/style rotation, VIX, and US10Y yield.

    Args:
        benchmarks: Dict containing keys ``spy``, ``rsp``, ``qqq``, ``iwm``
            and optionally ``vix``, ``tnx``.
        bars: Mapping of symbol to cleaned OHLCV DataFrames.

    Returns:
        :class:`RegimeSnapshot` with qualitative summary and card color.
    """
    spy_df = bars[benchmarks["spy"]]
    rsp_df = bars[benchmarks["rsp"]]
    qqq_df = bars[benchmarks["qqq"]]
    iwm_df = bars[benchmarks["iwm"]]
    vix_df = bars.get(benchmarks.get("vix", ""))
    tnx_df = bars.get(benchmarks.get("tnx", ""))

    spy_1d = _pct_change(spy_df["Close"], 1)
    spy_5d = _pct_change(spy_df["Close"], SHORT_WINDOW)
    rsp_spy_5d, rsp_spy_20d, rsp_above = _ratio_stats(rsp_df, spy_df)
    iwm_qqq_5d, iwm_qqq_20d, iwm_above = _ratio_stats(iwm_df, qqq_df)
    vix_level, vix_change = _read_vix(vix_df)
    tnx_yield_pct, tnx_change_bps = _read_tnx(tnx_df)
    summary, card_color = _classify_regime(
        vix_level,
        vix_change,
        spy_1d,
        rsp_spy_5d,
        rsp_above,
        iwm_qqq_5d,
        iwm_above,
    )

    return RegimeSnapshot(
        spy_1d=spy_1d,
        spy_5d=spy_5d,
        rsp_spy_5d=rsp_spy_5d,
        rsp_spy_20d=rsp_spy_20d,
        rsp_spy_above_ma20=rsp_above,
        iwm_qqq_5d=iwm_qqq_5d,
        iwm_qqq_20d=iwm_qqq_20d,
        iwm_qqq_above_ma20=iwm_above,
        vix_level=vix_level,
        vix_change=vix_change,
        tnx_yield_pct=tnx_yield_pct,
        tnx_change_bps=tnx_change_bps,
        summary=summary,
        card_color=card_color,
    )
