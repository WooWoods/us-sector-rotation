"""Tests for Alpaca Market Data v2 fallback fetcher."""

from typing import Any, Dict, List

import pytest

from sector_rotation.fetchers.alpaca_data import fetch_alpaca_bars


class _FakeResponse:
    def __init__(self, status_code: int, payload: Dict[str, Any]) -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = str(payload)

    def json(self) -> Dict[str, Any]:
        return self._payload


def test_fetch_alpaca_bars_paginates_and_skips_indices() -> None:
    calls: List[Dict[str, Any]] = []

    def fake_get(
        url: str, headers: Dict[str, str], params: Dict[str, Any], timeout: int
    ) -> _FakeResponse:
        calls.append({"url": url, "headers": headers, "params": params})
        assert headers["APCA-API-KEY-ID"] == "key1"
        assert headers["APCA-API-SECRET-KEY"] == "sec1"
        assert "^VIX" not in params["symbols"]
        assert "SPY" in params["symbols"]

        if params.get("page_token") is None:
            return _FakeResponse(
                200,
                {
                    "bars": {
                        "SPY": [
                            {
                                "t": "2026-12-23T05:00:00Z",
                                "o": 500.0,
                                "h": 505.0,
                                "l": 499.0,
                                "c": 502.0,
                                "v": 1000,
                            }
                        ]
                    },
                    "next_page_token": "page2",
                },
            )
        return _FakeResponse(
            200,
            {
                "bars": {
                    "SPY": [
                        {
                            "t": "2026-12-24T05:00:00Z",
                            "o": 502.0,
                            "h": 506.0,
                            "l": 501.0,
                            "c": 504.0,
                            "v": 1200,
                        }
                    ],
                    "XLK": [
                        {
                            "t": "2026-12-24T05:00:00Z",
                            "o": 200.0,
                            "h": 202.0,
                            "l": 199.0,
                            "c": 201.0,
                            "v": 800,
                        }
                    ],
                },
                "next_page_token": None,
            },
        )

    class _Session:
        get = staticmethod(fake_get)

    bars = fetch_alpaca_bars(
        ["SPY", "XLK", "^VIX"], "key1", "sec1", session=_Session()
    )
    assert len(calls) == 2
    assert len(bars["SPY"]) == 2
    assert len(bars["XLK"]) == 1
    assert "^VIX" not in bars
    assert list(bars["SPY"].columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert float(bars["SPY"]["Close"].iloc[-1]) == 504.0


def test_fetch_alpaca_bars_raises_on_http_error() -> None:
    class _ErrSession:
        @staticmethod
        def get(*args: Any, **kwargs: Any) -> _FakeResponse:
            return _FakeResponse(401, {"message": "forbidden"})

    with pytest.raises(RuntimeError, match="Alpaca API HTTP 401"):
        fetch_alpaca_bars(["SPY"], "bad", "bad", session=_ErrSession())
