"""Tests for Finviz and ETFdb scrapers and graceful degradation."""

from dataclasses import dataclass
from typing import Any

import pytest

from sector_rotation.fetchers.etf_flows import fetch_etf_flows, parse_flow_amount
from sector_rotation.fetchers.finviz_groups import fetch_finviz_industries


@dataclass
class _FakeResponse:
    status_code: int
    text: str


FINVIZ_HTML = """
<html><body>
<table class="styled-table-new">
  <tr>
    <th>No.</th><th>Name</th><th>Perf Week</th><th>Perf Month</th>
    <th>Perf Quart</th><th>Perf Half</th><th>Perf Year</th><th>Perf YTD</th>
    <th>Recom</th><th>Avg Volume</th><th>Rel Volume</th><th>Change</th><th>Volume</th>
  </tr>
  <tr><td>1</td><td>Semiconductors</td><td>6.25%</td><td>12.10%</td><td>0</td><td>0</td><td>0</td><td>0</td><td>0</td><td>0</td><td>0</td><td>0</td><td>0</td></tr>
  <tr><td>2</td><td>Gold</td><td>4.10%</td><td>8.00%</td><td>0</td><td>0</td><td>0</td><td>0</td><td>0</td><td>0</td><td>0</td><td>0</td><td>0</td></tr>
  <tr><td>3</td><td>Solar</td><td>-3.50%</td><td>-7.20%</td><td>0</td><td>0</td><td>0</td><td>0</td><td>0</td><td>0</td><td>0</td><td>0</td><td>0</td></tr>
</table>
</body></html>
"""

ETFDB_HTML = """
<html><body>
<table>
  <tr><th>Metric</th><th>5 Day</th><th>1 Month</th></tr>
  <tr><td>Net Flows</td><td>$412.50M</td><td>$1.20B</td></tr>
</table>
</body></html>
"""


def test_parse_flow_amount_units() -> None:
    assert parse_flow_amount("$412.50M") == 412.5
    assert parse_flow_amount("-$1.20B") == -1200.0
    assert parse_flow_amount("($85.0M)") == -85.0
    assert parse_flow_amount("N/A") is None


def test_fetch_finviz_industries_parses_top_and_bottom() -> None:
    def fake_get(url: str) -> _FakeResponse:
        return _FakeResponse(status_code=200, text=FINVIZ_HTML)

    res = fetch_finviz_industries(top_n=2, http_get=fake_get)
    assert res.status.ok is True
    assert len(res.top_1w) == 2
    assert res.top_1w[0].name == "Semiconductors"
    assert res.top_1w[0].perf_1w == 6.25
    assert res.bottom_1w[0].name == "Solar"


def test_fetch_finviz_handles_403_gracefully() -> None:
    def blocked_get(url: str) -> _FakeResponse:
        return _FakeResponse(status_code=403, text="Cloudflare")

    res = fetch_finviz_industries(http_get=blocked_get)
    assert res.status.ok is False
    assert "403" in res.status.reason
    assert res.top_1w == []


def test_fetch_finviz_handles_exception_gracefully() -> None:
    def exploding_get(url: str) -> Any:
        raise TimeoutError("timed out")

    res = fetch_finviz_industries(http_get=exploding_get)
    assert res.status.ok is False
    assert res.status.reason == "TimeoutError"


def test_fetch_etf_flows_parses_and_degrades() -> None:
    def mixed_get(url: str) -> _FakeResponse:
        if "XLK" in url:
            return _FakeResponse(status_code=200, text=ETFDB_HTML)
        raise TimeoutError("timed out")

    res = fetch_etf_flows(["XLK", "XLF"], http_get=mixed_get)
    assert res.status.ok is True
    assert res.flows_5d_musd["XLK"] == 412.5
    assert "XLF" not in res.flows_5d_musd

    res_all_fail = fetch_etf_flows(["XLF"], http_get=mixed_get)
    assert res_all_fail.status.ok is False
    assert res_all_fail.flows_5d_musd == {}


def test_fetch_etf_flows_non_200_records_reason() -> None:
    def blocked_get(url: str) -> _FakeResponse:
        return _FakeResponse(status_code=403, text="blocked")

    res = fetch_etf_flows(["XLE"], http_get=blocked_get)
    assert res.status.ok is False
    assert "403" in res.status.reason
