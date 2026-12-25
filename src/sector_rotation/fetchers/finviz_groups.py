"""Scraper for Finviz Industry Groups 1W/1M performance with graceful fallback."""

import logging
from typing import Any, Callable, List, Optional

from bs4 import BeautifulSoup
from curl_cffi import requests as cffi_requests

from sector_rotation.models import FinvizResult, IndustryPerf, SourceStatus

logger = logging.getLogger(__name__)
FINVIZ_GROUPS_URL = "https://finviz.com/groups.ashx?g=industry&v=140&o=-perf1w"
REQUEST_TIMEOUT_SECONDS = 15
SOURCE_NAME = "Finviz"


def _default_get(url: str) -> Any:
    """Fetch a URL while impersonating a desktop Chrome TLS fingerprint."""
    return cffi_requests.get(
        url,
        impersonate="chrome",
        timeout=REQUEST_TIMEOUT_SECONDS,
        headers={"Accept-Language": "en-US,en;q=0.9"},
    )


def _parse_pct(raw: str) -> Optional[float]:
    """Parse a percentage cell like ``'6.25%'`` into ``6.25``."""
    cleaned = raw.strip().replace("%", "").replace(",", "")
    if not cleaned or cleaned == "-":
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _extract_industry_rows(html: str) -> List[IndustryPerf]:
    """Locate the Finviz groups table and parse it into :class:`IndustryPerf`."""
    soup = BeautifulSoup(html, "html.parser")
    rows: List[IndustryPerf] = []
    for table in soup.find_all("table"):
        headers = [th.get_text(strip=True) for th in table.find_all("th")]
        if "Name" not in headers or "Perf Week" not in headers:
            continue
        name_idx = headers.index("Name")
        w_idx = headers.index("Perf Week")
        m_idx = headers.index("Perf Month") if "Perf Month" in headers else w_idx
        for tr in table.find_all("tr")[1:]:
            cells = [td.get_text(strip=True) for td in tr.find_all("td")]
            if len(cells) <= max(name_idx, w_idx, m_idx):
                continue
            p1w = _parse_pct(cells[w_idx])
            if p1w is None:
                continue
            p1m = _parse_pct(cells[m_idx])
            rows.append(
                IndustryPerf(
                    name=cells[name_idx],
                    perf_1w=round(p1w, 2),
                    perf_1m=round(p1m if p1m is not None else 0.0, 2),
                )
            )
        if rows:
            break
    return rows


def fetch_finviz_industries(
    top_n: int = 5,
    http_get: Optional[Callable[[str], Any]] = None,
) -> FinvizResult:
    """Fetch top and bottom Finviz industry groups by 1-week performance.

    Never raises; every failure mode (HTTP error, timeout, Cloudflare block,
    changed HTML layout) is captured in ``FinvizResult.status`` so the daily
    report can degrade gracefully.

    Args:
        top_n: Number of leading and lagging industries to return.
        http_get: Optional callable replacing the network layer for testing.

    Returns:
        :class:`FinvizResult` with ranked rows and a health status.
    """
    getter = http_get or _default_get
    try:
        resp = getter(FINVIZ_GROUPS_URL)
        if resp.status_code != 200:
            reason = f"HTTP {resp.status_code}"
            logger.warning("Finviz fetch failed: %s", reason)
            return FinvizResult(
                status=SourceStatus(name=SOURCE_NAME, ok=False, reason=reason)
            )

        rows = _extract_industry_rows(resp.text)
        if not rows:
            return FinvizResult(
                status=SourceStatus(
                    name=SOURCE_NAME, ok=False, reason="未解析到行业表格"
                )
            )

        sorted_rows = sorted(rows, key=lambda item: item.perf_1w, reverse=True)
        return FinvizResult(
            top_1w=sorted_rows[:top_n],
            bottom_1w=list(reversed(sorted_rows[-top_n:])),
            status=SourceStatus(name=SOURCE_NAME, ok=True),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Finviz scraper exception: %s", exc)
        return FinvizResult(
            status=SourceStatus(name=SOURCE_NAME, ok=False, reason=type(exc).__name__)
        )
