"""US market trading day validation based on SPY latest bar date."""

from datetime import datetime, timezone
from typing import Optional, Tuple
from zoneinfo import ZoneInfo

import pandas as pd

NY_TZ = ZoneInfo("America/New_York")


def is_us_trading_day_settled(
    spy_df: pd.DataFrame, now_utc: Optional[datetime] = None
) -> Tuple[bool, str]:
    """Check whether today in New York has a settled daily bar for SPY.

    Args:
        spy_df: Cleaned daily OHLCV DataFrame for SPY.
        now_utc: Optional UTC timestamp override for deterministic tests.

    Returns:
        Tuple of (is_settled_today, latest_bar_date_iso).
    """
    if spy_df.empty:
        return False, ""
    latest_ts = pd.Timestamp(spy_df.index.max())
    latest_date_str = latest_ts.strftime("%Y-%m-%d")
    current_utc = now_utc or datetime.now(timezone.utc)
    ny_today_str = current_utc.astimezone(NY_TZ).strftime("%Y-%m-%d")
    return latest_date_str == ny_today_str, latest_date_str
