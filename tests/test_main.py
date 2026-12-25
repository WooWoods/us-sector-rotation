"""Tests for end-to-end CLI pipeline orchestration in dry-run and holiday modes."""

from pathlib import Path
from typing import List

import numpy as np
import pandas as pd
import pytest

from sector_rotation.config import load_settings
from sector_rotation.main import parse_args, run_pipeline
from sector_rotation.models import (
    AppSettings,
    EtfFlowResult,
    FinvizResult,
    SourceStatus,
)


def _mock_bars(
    universe_symbols: List[str], end_date: str = "2026-12-24"
) -> dict[str, pd.DataFrame]:
    dates = pd.bdate_range(end=end_date, periods=80)
    bars = {}
    for idx, sym in enumerate(universe_symbols):
        base = np.linspace(100.0, 105.0 + idx, len(dates))
        bars[sym] = pd.DataFrame(
            {
                "Open": base,
                "High": base * 1.01,
                "Low": base * 0.99,
                "Close": base,
                "Volume": np.full(len(dates), 1_000_000.0),
            },
            index=dates,
        )
    return bars


def _settings(tmp_path: Path) -> AppSettings:
    root = Path(__file__).resolve().parents[1]
    return load_settings(
        universe_path=root / "config" / "universe.json",
        output_dir=tmp_path,
    )


def test_run_pipeline_dry_run_writes_artifacts(monkeypatch, tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    monkeypatch.setattr(
        "sector_rotation.main.fetch_ohlcv_batch",
        lambda symbols: _mock_bars(symbols),
    )
    monkeypatch.setattr(
        "sector_rotation.main.fetch_finviz_industries",
        lambda: FinvizResult(status=SourceStatus("Finviz", False, "mocked")),
    )
    monkeypatch.setattr(
        "sector_rotation.main.fetch_etf_flows",
        lambda symbols: EtfFlowResult(status=SourceStatus("ETF申赎", False, "mocked")),
    )
    sent: list = []
    monkeypatch.setattr(
        "sector_rotation.main.send_feishu_card",
        lambda payload, url: sent.append(payload),
    )

    code = run_pipeline(dry_run=True, force=True, settings=settings)
    assert code == 0
    assert (tmp_path / "rrg_chart.png").exists()
    assert (tmp_path / "feishu_card.json").exists()
    assert sent == []


def test_run_pipeline_live_mode_sends_card(monkeypatch, tmp_path: Path) -> None:
    settings = AppSettings(
        webhook_url="https://example.com/hook",
        webhook_secret=None,
        app_id=None,
        app_secret=None,
        universe_path=_settings(tmp_path).universe_path,
        output_dir=tmp_path,
    )
    monkeypatch.setattr(
        "sector_rotation.main.fetch_ohlcv_batch",
        lambda symbols: _mock_bars(symbols),
    )
    monkeypatch.setattr(
        "sector_rotation.main.fetch_finviz_industries",
        lambda: FinvizResult(status=SourceStatus("Finviz", False, "mocked")),
    )
    monkeypatch.setattr(
        "sector_rotation.main.fetch_etf_flows",
        lambda symbols: EtfFlowResult(status=SourceStatus("ETF申赎", False, "mocked")),
    )
    sent: list = []
    monkeypatch.setattr(
        "sector_rotation.main.send_feishu_card",
        lambda payload, url: sent.append((payload, url)),
    )

    code = run_pipeline(dry_run=False, force=True, settings=settings)
    assert code == 0
    assert len(sent) == 1
    assert sent[0][1] == "https://example.com/hook"
    assert sent[0][0]["msg_type"] == "interactive"


def test_run_pipeline_live_mode_without_webhook_raises(
    monkeypatch, tmp_path: Path
) -> None:
    settings = AppSettings(
        webhook_url=None,
        webhook_secret=None,
        app_id=None,
        app_secret=None,
        universe_path=_settings(tmp_path).universe_path,
        output_dir=tmp_path,
    )
    monkeypatch.setattr(
        "sector_rotation.main.fetch_ohlcv_batch",
        lambda symbols: _mock_bars(symbols),
    )
    monkeypatch.setattr(
        "sector_rotation.main.fetch_finviz_industries",
        lambda: FinvizResult(status=SourceStatus("Finviz", False, "mocked")),
    )
    monkeypatch.setattr(
        "sector_rotation.main.fetch_etf_flows",
        lambda symbols: EtfFlowResult(status=SourceStatus("ETF申赎", False, "mocked")),
    )
    with pytest.raises(RuntimeError, match="FEISHU_WEBHOOK_URL"):
        run_pipeline(dry_run=False, force=True, settings=settings)


def test_run_pipeline_skips_holiday_without_force(monkeypatch, tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    monkeypatch.setattr(
        "sector_rotation.main.fetch_ohlcv_batch",
        lambda symbols: _mock_bars(symbols, end_date="2020-01-02"),
    )
    monkeypatch.setattr(
        "sector_rotation.main.fetch_finviz_industries",
        lambda: pytest.fail("Finviz must not be called on a holiday"),
    )

    code = run_pipeline(dry_run=True, force=False, settings=settings)
    assert code == 0
    assert not (tmp_path / "feishu_card.json").exists()


def test_run_pipeline_raises_when_too_few_sectors(monkeypatch, tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    full = _mock_bars(["SPY", "XLK", "XLF", "RSP", "QQQ", "IWM"])
    monkeypatch.setattr("sector_rotation.main.fetch_ohlcv_batch", lambda symbols: full)
    with pytest.raises(RuntimeError, match="Insufficient valid sectors"):
        run_pipeline(dry_run=True, force=True, settings=settings)


def test_run_pipeline_raises_when_spy_missing(monkeypatch, tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    monkeypatch.setattr("sector_rotation.main.fetch_ohlcv_batch", lambda symbols: {})
    with pytest.raises(RuntimeError, match="Benchmark 'SPY'"):
        run_pipeline(dry_run=True, force=True, settings=settings)


def test_parse_args_defaults_and_flags() -> None:
    defaults = parse_args([])
    assert defaults.dry_run is False
    assert defaults.force is False
    assert defaults.output_dir is None

    flagged = parse_args(["--dry-run", "--force", "--output-dir", "out"])
    assert flagged.dry_run is True
    assert flagged.force is True
    assert str(flagged.output_dir) == "out"


def test_run_pipeline_falls_back_to_alpaca_on_yahoo_error(
    monkeypatch, tmp_path: Path
) -> None:
    settings = AppSettings(
        webhook_url=None,
        webhook_secret=None,
        app_id=None,
        app_secret=None,
        universe_path=_settings(tmp_path).universe_path,
        output_dir=tmp_path,
        alpaca_api_key="apca_key",
        alpaca_secret_key="apca_sec",
    )

    def yahoo_rate_limited(symbols):
        raise RuntimeError("Failed to fetch market data: 429")

    monkeypatch.setattr("sector_rotation.main.fetch_ohlcv_batch", yahoo_rate_limited)
    monkeypatch.setattr(
        "sector_rotation.main.fetch_alpaca_bars",
        lambda symbols, key, sec: _mock_bars(
            [s for s in symbols if not s.startswith("^")]
        ),
    )
    monkeypatch.setattr(
        "sector_rotation.main.fetch_finviz_industries",
        lambda: FinvizResult(status=SourceStatus("Finviz", False, "mocked")),
    )
    monkeypatch.setattr(
        "sector_rotation.main.fetch_etf_flows",
        lambda symbols: EtfFlowResult(status=SourceStatus("ETF申赎", False, "mocked")),
    )

    code = run_pipeline(dry_run=True, force=True, settings=settings)
    assert code == 0
    assert (tmp_path / "rrg_chart.png").exists()
    card_text = (tmp_path / "feishu_card.json").read_text(encoding="utf-8")
    assert "Alpaca备选" in card_text
