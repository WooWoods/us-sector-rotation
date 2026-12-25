"""Configuration loader for universe JSON and environment variables."""

import json
import os
from pathlib import Path
from typing import Optional

from sector_rotation.models import AppSettings, TickerSpec, UniverseConfig

DEFAULT_ROOT = Path(__file__).resolve().parents[2]


def _clean_env(key: str) -> Optional[str]:
    """Read an environment variable and return None if empty."""
    value = os.environ.get(key, "").strip()
    return value if value else None


def load_universe(path: Optional[Path] = None) -> UniverseConfig:
    """Load universe configuration from JSON file.

    Args:
        path: Optional override path to universe.json.

    Returns:
        Parsed UniverseConfig instance.
    """
    target = path or (DEFAULT_ROOT / "config" / "universe.json")
    raw = json.loads(target.read_text(encoding="utf-8"))
    sectors = [TickerSpec(**item) for item in raw["sectors"]]
    themes = [TickerSpec(**item) for item in raw["themes"]]
    return UniverseConfig(
        benchmarks=dict(raw["benchmarks"]),
        sectors=sectors,
        themes=themes,
    )


def load_settings(
    universe_path: Optional[Path] = None,
    output_dir: Optional[Path] = None,
) -> AppSettings:
    """Load runtime settings from environment variables.

    Args:
        universe_path: Optional custom path to universe.json.
        output_dir: Optional custom directory for generated artifacts.

    Returns:
        AppSettings populated from environment and defaults.
    """
    return AppSettings(
        webhook_url=_clean_env("FEISHU_WEBHOOK_URL"),
        webhook_secret=_clean_env("FEISHU_WEBHOOK_SECRET"),
        app_id=_clean_env("FEISHU_APP_ID"),
        app_secret=_clean_env("FEISHU_APP_SECRET"),
        universe_path=universe_path or (DEFAULT_ROOT / "config" / "universe.json"),
        output_dir=output_dir or (DEFAULT_ROOT / "output"),
        alpaca_api_key=(
            _clean_env("APCA_API_KEY_ID") or _clean_env("ALPACA_API_KEY")
        ),
        alpaca_secret_key=(
            _clean_env("APCA_API_SECRET_KEY") or _clean_env("ALPACA_SECRET_KEY")
        ),
    )
