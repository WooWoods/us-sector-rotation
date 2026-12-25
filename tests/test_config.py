"""Tests for configuration and data models."""

from pathlib import Path

import pytest

from sector_rotation.config import load_settings, load_universe


def test_load_universe_reads_expected_counts() -> None:
    """Verify universe config loads expected benchmarks, sectors, and themes."""
    root = Path(__file__).resolve().parents[1]
    universe = load_universe(root / "config" / "universe.json")
    assert universe.benchmarks["spy"] == "SPY"
    assert len(universe.sectors) == 11
    assert len(universe.themes) == 16
    assert universe.sectors[0].symbol == "XLK"


def test_load_settings_reads_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify settings loader reads Feishu environment variables."""
    monkeypatch.setenv("FEISHU_WEBHOOK_URL", "https://example.com/hook")
    monkeypatch.setenv("FEISHU_WEBHOOK_SECRET", "sec123")
    monkeypatch.delenv("FEISHU_APP_ID", raising=False)
    settings = load_settings(output_dir=tmp_path)
    assert settings.webhook_url == "https://example.com/hook"
    assert settings.webhook_secret == "sec123"
    assert settings.app_id is None
    assert settings.output_dir == tmp_path
