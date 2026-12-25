"""Batch historical OHLCV fetcher using yfinance with retry and cleaning."""

import logging
import random
import time
from typing import Callable, Dict, List, Optional

import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)
REQUIRED_COLS = ["Open", "High", "Low", "Close", "Volume"]
DEFAULT_RETRY_DELAY_SECONDS = 10.0
BACKOFF_MULTIPLIER = 2.0
JITTER_FRACTION = 0.25


def _backoff_delay(base_delay: float, attempt: int) -> float:
    """Exponential backoff with jitter: ``base * 2^(attempt-1)`` + up to 25%.

    Yahoo Finance rate limits typically persist for tens of seconds, so a
    fixed short delay makes every retry land inside the same limited window.
    """
    scaled = base_delay * (BACKOFF_MULTIPLIER ** (attempt - 1))
    return scaled * (1.0 + random.random() * JITTER_FRACTION)


def _clean_single_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize a single-symbol frame to required columns and naive dates."""
    if df is None or df.empty:
        return pd.DataFrame(columns=REQUIRED_COLS)
    available = [col for col in REQUIRED_COLS if col in df.columns]
    if "Close" not in available:
        return pd.DataFrame(columns=REQUIRED_COLS)
    cleaned = df[available].copy()
    for col in REQUIRED_COLS:
        if col not in cleaned.columns:
            cleaned[col] = 0.0
    cleaned = cleaned[REQUIRED_COLS]
    cleaned = cleaned.dropna(subset=["Close"])
    cleaned.index = pd.to_datetime(cleaned.index).tz_localize(None)
    return cleaned.sort_index()


def fetch_ohlcv_batch(
    symbols: List[str],
    period: str = "1y",
    max_retries: int = 3,
    retry_delay: float = DEFAULT_RETRY_DELAY_SECONDS,
    downloader: Optional[Callable[..., pd.DataFrame]] = None,
) -> Dict[str, pd.DataFrame]:
    """Fetch daily OHLCV bars for multiple symbols in one batch request.

    Args:
        symbols: List of Yahoo Finance ticker symbols.
        period: Historical period string passed to yfinance (default "1y").
        max_retries: Maximum download attempts before raising.
        retry_delay: Base seconds before the first retry; subsequent retries
            wait ``retry_delay * 2^(attempt-1)`` plus up to 25% jitter.
        downloader: Optional callable replacing ``yf.download`` for testing.

    Returns:
        Mapping of symbol to cleaned OHLCV DataFrame.

    Raises:
        RuntimeError: If all download attempts fail or return empty data.
    """
    download_fn = downloader or yf.download
    last_error: Optional[Exception] = None
    raw_df: Optional[pd.DataFrame] = None

    for attempt in range(1, max_retries + 1):
        try:
            raw_df = download_fn(
                tickers=symbols,
                period=period,
                interval="1d",
                group_by="ticker",
                auto_adjust=True,
                progress=False,
                threads=True,
            )
            if raw_df is not None and not raw_df.empty:
                break
            raise ValueError("yfinance returned an empty DataFrame")
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            logger.warning(
                "Market data fetch attempt %d/%d failed: %s",
                attempt,
                max_retries,
                exc,
            )
            if attempt < max_retries and retry_delay > 0:
                wait_seconds = _backoff_delay(retry_delay, attempt)
                logger.info("Retrying in %.1f seconds", wait_seconds)
                time.sleep(wait_seconds)
    else:
        raise RuntimeError(f"Failed to fetch market data: {last_error}")

    assert raw_df is not None
    result: Dict[str, pd.DataFrame] = {}

    if isinstance(raw_df.columns, pd.MultiIndex):
        level0 = set(raw_df.columns.get_level_values(0))
        for symbol in symbols:
            if symbol in level0:
                cleaned = _clean_single_frame(raw_df[symbol])
                if not cleaned.empty:
                    result[symbol] = cleaned
    elif len(symbols) == 1:
        cleaned = _clean_single_frame(raw_df)
        if not cleaned.empty:
            result[symbols[0]] = cleaned

    return result
