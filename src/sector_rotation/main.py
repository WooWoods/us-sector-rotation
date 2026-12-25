"""CLI entrypoint orchestrating US sector rotation analysis and Feishu delivery."""

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import List, Optional

from sector_rotation.analytics.money_flow import compute_flow_metrics, select_top_themes
from sector_rotation.analytics.regime import compute_regime_snapshot
from sector_rotation.analytics.rrg import compute_sector_rrg
from sector_rotation.charting.rrg_plot import render_rrg_chart
from sector_rotation.config import load_settings, load_universe
from sector_rotation.fetchers.alpaca_data import fetch_alpaca_bars
from sector_rotation.fetchers.etf_flows import fetch_etf_flows
from sector_rotation.fetchers.finviz_groups import fetch_finviz_industries
from sector_rotation.fetchers.market_data import fetch_ohlcv_batch
from sector_rotation.market_calendar import is_us_trading_day_settled
from sector_rotation.models import AppSettings, DailyRotationReport, SourceStatus
from sector_rotation.notifier.feishu import (
    build_feishu_card_payload,
    send_feishu_card,
    upload_image_to_feishu,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

MIN_VALID_SECTORS = 8
THEME_TOP_N = 5
CHART_FILENAME = "rrg_chart.png"
CARD_FILENAME = "feishu_card.json"


def run_pipeline(
    dry_run: bool = False,
    force: bool = False,
    settings: Optional[AppSettings] = None,
) -> int:
    """Execute the full daily sector rotation pipeline.

    Args:
        dry_run: Generate artifacts locally without calling Feishu APIs.
        force: Run even if today is not a settled US trading day.
        settings: Optional pre-built settings (defaults to env-derived).

    Returns:
        Process exit code (0 on success or holiday skip).

    Raises:
        RuntimeError: On fatal errors (missing benchmark, too few sectors,
            missing webhook in live mode, or webhook delivery failure).
    """
    cfg = settings or load_settings()
    universe = load_universe(cfg.universe_path)
    spy_symbol = universe.benchmarks["spy"]

    all_symbols = universe.all_symbols()
    market_source = "Yahoo"
    try:
        bars = fetch_ohlcv_batch(all_symbols)
    except RuntimeError as exc:
        if cfg.alpaca_api_key and cfg.alpaca_secret_key:
            logger.warning(
                "Yahoo market fetch failed (%s); falling back to Alpaca IEX.",
                exc,
            )
            bars = fetch_alpaca_bars(
                all_symbols, cfg.alpaca_api_key, cfg.alpaca_secret_key
            )
            market_source = "Alpaca备选"
        else:
            raise

    if spy_symbol not in bars or bars[spy_symbol].empty:
        raise RuntimeError(f"Benchmark '{spy_symbol}' bars missing")

    settled, trade_date = is_us_trading_day_settled(bars[spy_symbol])
    if not settled and not force:
        logger.info(
            "US market closed today (latest SPY bar: %s). Skipping push.",
            trade_date,
        )
        return 0

    sector_rrg = compute_sector_rrg(universe.sectors, bars, benchmark=spy_symbol)
    if len(sector_rrg) < MIN_VALID_SECTORS:
        raise RuntimeError(
            f"Insufficient valid sectors ({len(sector_rrg)} < {MIN_VALID_SECTORS})"
        )

    regime = compute_regime_snapshot(universe.benchmarks, bars)
    sector_flows = compute_flow_metrics(universe.sectors, bars, benchmark=spy_symbol)
    theme_flows = compute_flow_metrics(universe.themes, bars, benchmark=spy_symbol)
    theme_top5 = select_top_themes(theme_flows, top_n=THEME_TOP_N)

    finviz_res = fetch_finviz_industries()
    etf_flows_res = fetch_etf_flows([sec.symbol for sec in universe.sectors])

    statuses: List[SourceStatus] = [
        SourceStatus(f"行情({market_source})", True, f"{len(sector_rrg)}板块"),
        finviz_res.status,
        etf_flows_res.status,
    ]
    report = DailyRotationReport(
        trade_date=trade_date,
        regime=regime,
        sector_rrg=sector_rrg,
        sector_flows=sector_flows,
        theme_top5=theme_top5,
        finviz=finviz_res,
        etf_flows=etf_flows_res,
        statuses=statuses,
    )

    cfg.output_dir.mkdir(parents=True, exist_ok=True)
    chart_path = cfg.output_dir / CHART_FILENAME
    render_rrg_chart(sector_rrg, trade_date, chart_path)

    image_key: Optional[str] = None
    if dry_run:
        statuses.append(SourceStatus("图片", False, "dry-run跳过"))
    elif not (cfg.app_id and cfg.app_secret):
        logger.info("FEISHU_APP_ID/SECRET not set; sending text-only card.")
        statuses.append(SourceStatus("图片", False, "未配置App凭证"))
    else:
        image_key = upload_image_to_feishu(chart_path, cfg.app_id, cfg.app_secret)
        if image_key:
            statuses.append(SourceStatus("图片", True))
        else:
            statuses.append(SourceStatus("图片", False, "上传失败"))

    payload = build_feishu_card_payload(
        report=report,
        image_key=image_key,
        secret=cfg.webhook_secret,
    )
    card_path = cfg.output_dir / CARD_FILENAME
    card_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    logger.info("Artifacts written to %s", cfg.output_dir)

    if dry_run:
        logger.info("Dry-run enabled; skipping Feishu webhook POST.")
        return 0

    if not cfg.webhook_url:
        raise RuntimeError("FEISHU_WEBHOOK_URL is not configured")

    send_feishu_card(payload, cfg.webhook_url)
    logger.info("Feishu rotation report pushed successfully for %s.", trade_date)
    return 0


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse CLI flags."""
    parser = argparse.ArgumentParser(description="US Sector Rotation Feishu Notifier")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate RRG PNG and card JSON locally without calling Feishu APIs.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Run even if today is not a settled US trading day.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Directory for rrg_chart.png and feishu_card.json.",
    )
    return parser.parse_args(argv)


def main() -> int:
    """CLI entrypoint."""
    args = parse_args()
    settings = load_settings(output_dir=args.output_dir)
    return run_pipeline(dry_run=args.dry_run, force=args.force, settings=settings)


if __name__ == "__main__":
    sys.exit(main())
