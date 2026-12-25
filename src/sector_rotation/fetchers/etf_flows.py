"""Scraper for sector ETF 5-day net fund flows (ETFdb) with graceful fallback."""

import logging
import re
from typing import Any, Callable, Dict, List, Optional

from bs4 import BeautifulSoup
from curl_cffi import requests as cffi_requests

from sector_rotation.models import EtfFlowResult, SourceStatus

logger = logging.getLogger(__name__)
ETFDB_URL_TEMPLATE = "https://etfdb.com/etf/{symbol}/#fund-flows"
REQUEST_TIMEOUT_SECONDS = 12
SOURCE_NAME = "ETF申赎"
AMOUNT_RE = re.compile(r"([+-]?)\(?\$?([\d,]+\.?\d*)\s*([KMB]?)\)?", re.IGNORECASE)
NA_TOKENS = {"", "N/A", "-", "--"}


def _default_get(url: str) -> Any:
    """Fetch a URL while impersonating a desktop Chrome TLS fingerprint."""
    return cffi_requests.get(
        url,
        impersonate="chrome",
        timeout=REQUEST_TIMEOUT_SECONDS,
        headers={"Accept-Language": "en-US,en;q=0.9"},
    )


def parse_flow_amount(raw: str) -> Optional[float]:
    """Parse a dollar flow string such as ``'$412.50M'`` into millions.

    Supports ``$1.2B`` (thousands of millions), ``$500K`` (fraction of a
    million), leading ``-`` and accounting-style parentheses for negatives.
    Returns ``None`` for empty or non-numeric input.
    """
    text = raw.strip()
    if text.upper() in NA_TOKENS:
        return None
    is_negative = text.startswith("-") or (
        text.startswith("(") and text.endswith(")")
    )
    match = AMOUNT_RE.search(text)
    if not match:
        return None
    sign_str, num_str, unit = match.groups()
    if sign_str == "-":
        is_negative = True
    value = float(num_str.replace(",", ""))
    unit_upper = unit.upper()
    if unit_upper == "B":
        value *= 1000.0
    elif unit_upper == "K":
        value /= 1000.0
    return round(-value if is_negative else value, 2)


def _extract_5d_flow(html: str) -> Optional[float]:
    """Find the ``Net Flows`` row and return its first numeric column in $M."""
    soup = BeautifulSoup(html, "html.parser")
    for tr in soup.find_all("tr"):
        cells = [cell.get_text(" ", strip=True) for cell in tr.find_all(["th", "td"])]
        if len(cells) >= 2 and "net flow" in cells[0].lower():
            return parse_flow_amount(cells[1])
    return None


def fetch_etf_flows(
    symbols: List[str],
    http_get: Optional[Callable[[str], Any]] = None,
) -> EtfFlowResult:
    """Fetch 5-day net flows ($M) for sector ETFs from ETFdb.

    Never raises; partial results are kept, and a total failure degrades to
    an empty mapping with a reason in ``status``.

    Args:
        symbols: Sector ETF ticker symbols to look up.
        http_get: Optional callable replacing the network layer for testing.

    Returns:
        :class:`EtfFlowResult` with a symbol-to-$M mapping and health status.
    """
    getter = http_get or _default_get
    flows: Dict[str, float] = {}
    last_reason = "无返回数据"

    for symbol in symbols:
        url = ETFDB_URL_TEMPLATE.format(symbol=symbol)
        try:
            resp = getter(url)
            if resp.status_code != 200:
                last_reason = f"HTTP {resp.status_code}"
                continue
            parsed = _extract_5d_flow(resp.text)
            if parsed is not None:
                flows[symbol] = parsed
        except Exception as exc:  # noqa: BLE001
            last_reason = type(exc).__name__
            logger.debug("ETF flow fetch failed for %s: %s", symbol, exc)

    if not flows:
        logger.warning("ETF net flows unavailable: %s", last_reason)
        return EtfFlowResult(
            flows_5d_musd={},
            status=SourceStatus(name=SOURCE_NAME, ok=False, reason=last_reason),
        )
    return EtfFlowResult(
        flows_5d_musd=flows,
        status=SourceStatus(
            name=SOURCE_NAME, ok=True, reason=f"{len(flows)}/{len(symbols)}"
        ),
    )
