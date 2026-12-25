"""Tests for US market holiday detection."""

from datetime import datetime, timezone

import pandas as pd

from sector_rotation.market_calendar import is_us_trading_day_settled


def _make_spy_df(dates: list[str]) -> pd.DataFrame:
    idx = pd.to_datetime(dates)
    return pd.DataFrame(
        {
            "Open": [500.0] * len(dates),
            "High": [505.0] * len(dates),
            "Low": [498.0] * len(dates),
            "Close": [502.0] * len(dates),
            "Volume": [1_000_000.0] * len(dates),
        },
        index=idx,
    )


def test_trading_day_settled_matches_ny_date() -> None:
    spy_df = _make_spy_df(["2026-12-23", "2026-12-24"])
    # 2026-12-24 22:30 UTC is 2026-12-24 17:30 EST
    now_utc = datetime(2026, 12, 24, 22, 30, tzinfo=timezone.utc)
    settled, latest = is_us_trading_day_settled(spy_df, now_utc=now_utc)
    assert settled is True
    assert latest == "2026-12-24"


def test_holiday_returns_false() -> None:
    spy_df = _make_spy_df(["2026-12-23", "2026-12-24"])
    # 2026-12-25 22:30 UTC is Christmas Day in NY
    now_utc = datetime(2026, 12, 25, 22, 30, tzinfo=timezone.utc)
    settled, latest = is_us_trading_day_settled(spy_df, now_utc=now_utc)
    assert settled is False
    assert latest == "2026-12-24"
