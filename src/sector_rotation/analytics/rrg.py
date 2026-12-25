"""JdK-style Relative Rotation Graph (RRG) computation."""

from typing import Dict, List

import numpy as np
import pandas as pd

from sector_rotation.models import RRGTrailPoint, SectorRRGResult, TickerSpec

QUADRANT_LABELS = {
    "Leading": "领涨",
    "Weakening": "走弱",
    "Lagging": "落后",
    "Improving": "改善",
}

MIN_HISTORY_BARS = 50
ROLLING_WINDOW = 20
EMA_SPAN = 10
ROC_PERIOD = 5


def classify_quadrant(rs_ratio: float, rs_momentum: float) -> str:
    """Classify an (RS-Ratio, RS-Momentum) pair into one of four RRG quadrants.

    Args:
        rs_ratio: Horizontal RRG coordinate (trend strength vs benchmark).
        rs_momentum: Vertical RRG coordinate (rate of change).

    Returns:
        One of ``Leading``, ``Weakening``, ``Lagging``, ``Improving``.
    """
    if rs_ratio >= 100.0 and rs_momentum >= 100.0:
        return "Leading"
    if rs_ratio >= 100.0 and rs_momentum < 100.0:
        return "Weakening"
    if rs_ratio < 100.0 and rs_momentum < 100.0:
        return "Lagging"
    return "Improving"


def _normalized_ratio(series: pd.Series, window: int = ROLLING_WINDOW) -> pd.Series:
    """Map a series to a ratio centered at 100 against its rolling mean.

    ``100 * series / SMA_window(series)`` is the classic JdK RS-Ratio
    construction: it expresses "how far above/below its recent average" in
    percent, which is trend-consistent (a steadily rising input yields a
    value above 100 that stays above 100). A rolling z-score was rejected
    because it turns a trending series into a mean-reverting one: the
    z-score peaks early in a trend and decays even while the input keeps
    rising, inverting the real relative-strength direction.
    """
    mean = series.rolling(window=window, min_periods=window).mean()
    ratio = 100.0 * series / mean.replace(0.0, np.nan)
    return ratio.fillna(100.0)


def compute_sector_rrg(
    sectors: List[TickerSpec],
    bars: Dict[str, pd.DataFrame],
    benchmark: str = "SPY",
    trail_len: int = 5,
) -> List[SectorRRGResult]:
    """Compute RRG coordinates, trailing trail, and quadrant transitions.

    Args:
        sectors: Configured list of sector ETF specs.
        bars: Cleaned daily OHLCV DataFrames keyed by symbol.
        benchmark: Benchmark symbol (default ``SPY``).
        trail_len: Number of trailing trading days to keep.

    Returns:
        List of :class:`SectorRRGResult` sorted by latest ``rs_ratio`` desc.

    Raises:
        ValueError: If the benchmark symbol is missing from ``bars``.
    """
    if benchmark not in bars:
        raise ValueError(f"Benchmark '{benchmark}' missing from market bars")
    bench_close = bars[benchmark]["Close"]
    results: List[SectorRRGResult] = []

    for spec in sectors:
        df = bars.get(spec.symbol)
        if df is None or len(df) < MIN_HISTORY_BARS:
            continue
        aligned = pd.concat(
            [df["Close"].rename("sector"), bench_close.rename("bench")],
            axis=1,
        ).dropna()
        if len(aligned) < MIN_HISTORY_BARS:
            continue

        rs_raw = 100.0 * (aligned["sector"] / aligned["bench"])
        rs_ema = rs_raw.ewm(span=EMA_SPAN, adjust=False).mean()
        rs_ratio = _normalized_ratio(rs_ema)
        roc_5 = rs_ratio - rs_ratio.shift(ROC_PERIOD)
        rs_momentum = _normalized_ratio(roc_5 + 100.0)

        combined = pd.DataFrame(
            {"rs_ratio": rs_ratio, "rs_momentum": rs_momentum},
            index=aligned.index,
        ).tail(trail_len)

        trail: List[RRGTrailPoint] = []
        for idx, row in combined.iterrows():
            ratio_val = round(float(row["rs_ratio"]), 2)
            mom_val = round(float(row["rs_momentum"]), 2)
            trail.append(
                RRGTrailPoint(
                    date=pd.Timestamp(idx).strftime("%Y-%m-%d"),
                    rs_ratio=ratio_val,
                    rs_momentum=mom_val,
                    quadrant=classify_quadrant(ratio_val, mom_val),
                )
            )
        if not trail:
            continue

        first_quad = trail[0].quadrant
        last_pt = trail[-1]
        transition = (
            f"{first_quad} → {last_pt.quadrant}"
            if first_quad != last_pt.quadrant
            else None
        )
        results.append(
            SectorRRGResult(
                symbol=spec.symbol,
                name=spec.name,
                short_label=spec.short_label,
                rs_ratio=last_pt.rs_ratio,
                rs_momentum=last_pt.rs_momentum,
                quadrant=last_pt.quadrant,
                previous_quadrant=first_quad,
                transition=transition,
                trail=trail,
            )
        )

    return sorted(results, key=lambda item: item.rs_ratio, reverse=True)
