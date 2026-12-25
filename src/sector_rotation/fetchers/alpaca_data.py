"""Fallback daily OHLCV fetcher using Alpaca Market Data v2 REST API."""

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import pandas as pd
import requests

logger = logging.getLogger(__name__)
ALPACA_BARS_URL = "https://data.alpaca.markets/v2/stocks/bars"
REQUEST_TIMEOUT_SECONDS = 20
REQUIRED_COLS = ["Open", "High", "Low", "Close", "Volume"]


def fetch_alpaca_bars(
    symbols: List[str],
    api_key: str,
    secret_key: str,
    days: int = 370,
    feed: str = "iex",
    session: Optional[Any] = None,
) -> Dict[str, pd.DataFrame]:
    """Fetch split-adjusted daily bars from Alpaca for US equity/ETF symbols.

    Index tickers starting with ``^`` (such as ``^VIX`` or ``^TNX``) are
    skipped because Alpaca serves US equities only.

    Args:
        symbols: Requested ticker symbols.
        api_key: Alpaca API key ID.
        secret_key: Alpaca API secret key.
        days: Lookback calendar days from today (default 370).
        feed: Alpaca data feed (``iex`` for free tier, ``sip`` if licensed).
        session: Optional requests-compatible client injected for testing.

    Returns:
        Mapping of symbol to cleaned OHLCV DataFrame matching
        :func:`sector_rotation.fetchers.market_data.fetch_ohlcv_batch`.

    Raises:
        RuntimeError: If Alpaca returns a non-200 HTTP status or empty bars.
    """
    equity_symbols = [sym for sym in symbols if not sym.startswith("^")]
    if not equity_symbols:
        return {}

    client = session or requests
    start_iso = (datetime.now(timezone.utc) - timedelta(days=days)).strftime(
        "%Y-%m-%dT00:00:00Z"
    )
    headers = {
        "APCA-API-KEY-ID": api_key,
        "APCA-API-SECRET-KEY": secret_key,
    }
    raw_by_symbol: Dict[str, List[Dict[str, Any]]] = {}
    page_token: Optional[str] = None

    while True:
        params: Dict[str, Any] = {
            "symbols": ",".join(equity_symbols),
            "timeframe": "1Day",
            "start": start_iso,
            "limit": 10000,
            "adjustment": "split",
            "feed": feed,
        }
        if page_token:
            params["page_token"] = page_token

        resp = client.get(
            ALPACA_BARS_URL,
            headers=headers,
            params=params,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Alpaca API HTTP {resp.status_code}")

        data = resp.json()
        for sym, bar_list in (data.get("bars") or {}).items():
            raw_by_symbol.setdefault(sym, []).extend(bar_list)

        page_token = data.get("next_page_token")
        if not page_token:
            break

    result: Dict[str, pd.DataFrame] = {}
    for sym, bar_list in raw_by_symbol.items():
        if not bar_list:
            continue
        df = pd.DataFrame(bar_list)
        df["date"] = pd.to_datetime(df["t"]).dt.tz_localize(None).dt.normalize()
        cleaned = pd.DataFrame(
            {
                "Open": df["o"].astype(float).values,
                "High": df["h"].astype(float).values,
                "Low": df["l"].astype(float).values,
                "Close": df["c"].astype(float).values,
                "Volume": df["v"].astype(float).values,
            },
            index=pd.DatetimeIndex(df["date"]),
        ).sort_index()
        result[sym] = cleaned[REQUIRED_COLS]

    if not result:
        raise RuntimeError("Alpaca API returned no bars")
    return result
