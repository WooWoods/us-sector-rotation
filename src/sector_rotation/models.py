"""Shared dataclasses for fetcher, analytics, and notifier contracts."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set


@dataclass(frozen=True)
class TickerSpec:
    """Metadata for a sector or thematic ETF."""

    symbol: str
    name: str
    short_label: str


@dataclass(frozen=True)
class UniverseConfig:
    """Configured symbols for benchmarks, sectors, and thematic ETFs."""

    benchmarks: Dict[str, str]
    sectors: List[TickerSpec]
    themes: List[TickerSpec]

    def all_symbols(self) -> List[str]:
        """Return deduplicated list of all symbols in deterministic order."""
        seen: Set[str] = set()
        result: List[str] = []
        ordered = (
            list(self.benchmarks.values())
            + [item.symbol for item in self.sectors]
            + [item.symbol for item in self.themes]
        )
        for symbol in ordered:
            if symbol not in seen:
                seen.add(symbol)
                result.append(symbol)
        return result


@dataclass(frozen=True)
class AppSettings:
    """Runtime settings loaded from environment variables and defaults."""

    webhook_url: Optional[str]
    webhook_secret: Optional[str]
    app_id: Optional[str]
    app_secret: Optional[str]
    universe_path: Path
    output_dir: Path
    alpaca_api_key: Optional[str] = None
    alpaca_secret_key: Optional[str] = None


@dataclass(frozen=True)
class SourceStatus:
    """Health status for a single data or delivery stage."""

    name: str
    ok: bool
    reason: str = ""


@dataclass(frozen=True)
class RRGTrailPoint:
    """Single day coordinate on the RRG chart."""

    date: str
    rs_ratio: float
    rs_momentum: float
    quadrant: str


@dataclass(frozen=True)
class SectorRRGResult:
    """RRG state and 5-day trajectory for a sector ETF."""

    symbol: str
    name: str
    short_label: str
    rs_ratio: float
    rs_momentum: float
    quadrant: str
    previous_quadrant: str
    transition: Optional[str]
    trail: List[RRGTrailPoint]


@dataclass(frozen=True)
class FlowMetrics:
    """Price/volume return and Chaikin Money Flow metrics for one ETF."""

    symbol: str
    name: str
    return_1d: float
    return_5d: float
    return_20d: float
    excess_5d: float
    excess_20d: float
    cmf_20: float
    vol_ratio_5_20: float
    composite_score: float


@dataclass(frozen=True)
class RegimeSnapshot:
    """Broad market style and macro risk indicators."""

    spy_1d: float
    spy_5d: float
    rsp_spy_5d: float
    rsp_spy_20d: float
    rsp_spy_above_ma20: bool
    iwm_qqq_5d: float
    iwm_qqq_20d: float
    iwm_qqq_above_ma20: bool
    vix_level: float
    vix_change: float
    tnx_yield_pct: float
    tnx_change_bps: float
    summary: str
    card_color: str


@dataclass(frozen=True)
class IndustryPerf:
    """Single industry row scraped from Finviz Groups."""

    name: str
    perf_1w: float
    perf_1m: float


@dataclass(frozen=True)
class FinvizResult:
    """Top and bottom performing industries from Finviz."""

    top_1w: List[IndustryPerf] = field(default_factory=list)
    bottom_1w: List[IndustryPerf] = field(default_factory=list)
    status: SourceStatus = field(
        default_factory=lambda: SourceStatus(
            name="Finviz", ok=False, reason="未运行"
        )
    )


@dataclass(frozen=True)
class EtfFlowResult:
    """5-day net fund flows (in $M) for sector ETFs."""

    flows_5d_musd: Dict[str, float] = field(default_factory=dict)
    status: SourceStatus = field(
        default_factory=lambda: SourceStatus(
            name="ETF申赎", ok=False, reason="未运行"
        )
    )


@dataclass(frozen=True)
class DailyRotationReport:
    """Complete aggregated report rendered to Feishu card."""

    trade_date: str
    regime: RegimeSnapshot
    sector_rrg: List[SectorRRGResult]
    sector_flows: Dict[str, FlowMetrics]
    theme_top5: List[FlowMetrics]
    finviz: FinvizResult
    etf_flows: EtfFlowResult
    statuses: List[SourceStatus]
