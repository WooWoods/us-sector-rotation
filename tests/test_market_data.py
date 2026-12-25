"""Tests for yfinance batch OHLCV fetcher and retry handling."""

import pandas as pd
import pytest

from sector_rotation.fetchers.market_data import fetch_ohlcv_batch


def _mock_multiindex_frame() -> pd.DataFrame:
    dates = pd.date_range("2026-12-01", periods=3, freq="B")
    cols = pd.MultiIndex.from_product(
        [["SPY", "XLK"], ["Open", "High", "Low", "Close", "Volume"]]
    )
    data = [
        [500, 505, 498, 502, 1000, 200, 203, 199, 201, 500],
        [502, 506, 501, 504, 1100, 201, 204, 200, 203, 550],
        [504, 508, 502, 507, 1200, None, None, None, None, None],
    ]
    return pd.DataFrame(data, index=dates, columns=cols)


def test_fetch_ohlcv_batch_splits_and_drops_na_rows() -> None:
    def fake_download(*args, **kwargs):
        return _mock_multiindex_frame()

    result = fetch_ohlcv_batch(["SPY", "XLK"], downloader=fake_download)
    assert "SPY" in result and "XLK" in result
    assert len(result["SPY"]) == 3
    assert len(result["XLK"]) == 2
    assert list(result["SPY"].columns) == ["Open", "High", "Low", "Close", "Volume"]


def test_fetch_ohlcv_batch_retries_and_raises_on_persistent_error() -> None:
    attempts = {"count": 0}

    def failing_download(*args, **kwargs):
        attempts["count"] += 1
        raise RuntimeError("network down")

    with pytest.raises(RuntimeError, match="Failed to fetch market data"):
        fetch_ohlcv_batch(
            ["SPY"], max_retries=3, retry_delay=0.0, downloader=failing_download
        )
    assert attempts["count"] == 3


def test_fetch_ohlcv_batch_uses_exponential_backoff_on_rate_limit(
    monkeypatch,
) -> None:
    sleeps: list[float] = []
    sleep_target = "sector_rotation.fetchers.market_data.time.sleep"
    monkeypatch.setattr(sleep_target, sleeps.append)
    attempts = {"count": 0}

    def flaky_download(*args, **kwargs):
        attempts["count"] += 1
        if attempts["count"] < 3:
            raise RuntimeError("429 Too Many Requests")
        return _mock_multiindex_frame()

    result = fetch_ohlcv_batch(
        ["SPY", "XLK"], max_retries=3, retry_delay=10.0, downloader=flaky_download
    )
    assert "SPY" in result
    assert attempts["count"] == 3
    # Backoff doubles: 10s, then 20s (jitter adds up to 25% on top)
    assert len(sleeps) == 2
    assert 10.0 <= sleeps[0] <= 12.5
    assert 20.0 <= sleeps[1] <= 25.0


def test_fetch_ohlcv_batch_recovers_after_transient_failure() -> None:
    attempts = {"count": 0}

    def flaky_download(*args, **kwargs):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise RuntimeError("transient")
        return _mock_multiindex_frame()

    result = fetch_ohlcv_batch(
        ["SPY", "XLK"], max_retries=3, retry_delay=0.0, downloader=flaky_download
    )
    assert "SPY" in result and "XLK" in result
    assert attempts["count"] == 2
