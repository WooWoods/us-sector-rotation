"""Headless matplotlib renderer for 5-day sector RRG quadrant trajectories."""

from pathlib import Path
from typing import List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from sector_rotation.models import SectorRRGResult  # noqa: E402

NEUTRAL = 100.0
MIN_HALF_RANGE = 3.5
AXIS_PADDING_FACTOR = 1.15
FIGSIZE = (8, 6)
DPI = 150

QUADRANT_COLORS = {
    "Leading": "#e8f5e9",
    "Weakening": "#fff8e1",
    "Lagging": "#ffebee",
    "Improving": "#e3f2fd",
}

QUADRANT_TEXT = {
    "Leading": ("LEADING", "#2e7d32"),
    "Weakening": ("WEAKENING", "#ef6c00"),
    "Lagging": ("LAGGING", "#c62828"),
    "Improving": ("IMPROVING", "#1565c0"),
}

LINE_PALETTE = [
    "#1b5e20",
    "#0d47a1",
    "#b71c1c",
    "#e65100",
    "#4a148c",
    "#006064",
    "#880e4f",
    "#33691e",
    "#3e2723",
    "#263238",
    "#f57f17",
]


def _axis_bounds(
    sectors: List[SectorRRGResult],
) -> tuple[float, float, float, float]:
    """Return symmetric (x_min, x_max, y_min, y_max) around the neutral point."""
    all_x = [pt.rs_ratio for sec in sectors for pt in sec.trail] or [NEUTRAL]
    all_y = [pt.rs_momentum for sec in sectors for pt in sec.trail] or [NEUTRAL]
    half_x = max([abs(v - NEUTRAL) for v in all_x] + [MIN_HALF_RANGE])
    half_y = max([abs(v - NEUTRAL) for v in all_y] + [MIN_HALF_RANGE])
    half_x *= AXIS_PADDING_FACTOR
    half_y *= AXIS_PADDING_FACTOR
    return (
        NEUTRAL - half_x,
        NEUTRAL + half_x,
        NEUTRAL - half_y,
        NEUTRAL + half_y,
    )


def _shade_quadrants(ax: plt.Axes, x_min: float, x_max: float) -> None:
    """Paint the four RRG quadrant backgrounds split at the neutral lines."""
    ax.axvspan(
        NEUTRAL, x_max, ymin=0.5, ymax=1.0, color=QUADRANT_COLORS["Leading"], zorder=0
    )
    ax.axvspan(
        NEUTRAL,
        x_max,
        ymin=0.0,
        ymax=0.5,
        color=QUADRANT_COLORS["Weakening"],
        zorder=0,
    )
    ax.axvspan(
        x_min,
        NEUTRAL,
        ymin=0.0,
        ymax=0.5,
        color=QUADRANT_COLORS["Lagging"],
        zorder=0,
    )
    ax.axvspan(
        x_min,
        NEUTRAL,
        ymin=0.5,
        ymax=1.0,
        color=QUADRANT_COLORS["Improving"],
        zorder=0,
    )


def _label_quadrants(
    ax: plt.Axes,
    x_min: float,
    x_max: float,
    y_min: float,
    y_max: float,
    pad_x: float,
    pad_y: float,
) -> None:
    """Place quadrant names in their respective corners."""
    positions = {
        "Leading": (x_max - pad_x, y_max - pad_y, "right", "top"),
        "Weakening": (x_max - pad_x, y_min + pad_y, "right", "bottom"),
        "Lagging": (x_min + pad_x, y_min + pad_y, "left", "bottom"),
        "Improving": (x_min + pad_x, y_max - pad_y, "left", "top"),
    }
    for quadrant, (qx, qy, ha, va) in positions.items():
        text, color = QUADRANT_TEXT[quadrant]
        ax.text(
            qx,
            qy,
            text,
            ha=ha,
            va=va,
            fontsize=10,
            fontweight="bold",
            color=color,
        )


def _draw_sector(ax: plt.Axes, sec: SectorRRGResult, color: str) -> None:
    """Draw one sector's trail, arrowhead, endpoint, and short label."""
    xs = [pt.rs_ratio for pt in sec.trail]
    ys = [pt.rs_momentum for pt in sec.trail]
    ax.plot(xs, ys, color=color, linewidth=1.8, alpha=0.85, zorder=2)
    if len(xs) > 1:
        ax.scatter(xs[:-1], ys[:-1], color=color, s=18, alpha=0.55, zorder=3)
        ax.annotate(
            "",
            xy=(xs[-1], ys[-1]),
            xytext=(xs[-2], ys[-2]),
            arrowprops={"arrowstyle": "->", "color": color, "lw": 1.6},
            zorder=4,
        )
    ax.scatter(
        [xs[-1]],
        [ys[-1]],
        color=color,
        s=64,
        edgecolors="white",
        linewidth=1.0,
        zorder=5,
    )
    ax.annotate(
        sec.short_label,
        xy=(xs[-1], ys[-1]),
        xytext=(5, 4),
        textcoords="offset points",
        fontsize=8.5,
        fontweight="bold",
        color=color,
        zorder=6,
    )


def render_rrg_chart(
    sectors: List[SectorRRGResult],
    trade_date: str,
    output_path: Path,
) -> Path:
    """Render a 1200x900 PNG of 5-day sector RRG quadrant trajectories.

    Uses English short labels so the chart renders cleanly on Linux CI
    runners that lack CJK system fonts.

    Args:
        sectors: RRG results with trailing points, sorted by preference.
        trade_date: ISO date shown in the chart title.
        output_path: Destination PNG path (parent dirs are created).

    Returns:
        The ``output_path`` that was written.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    x_min, x_max, y_min, y_max = _axis_bounds(sectors)

    fig, ax = plt.subplots(figsize=FIGSIZE, dpi=DPI)
    _shade_quadrants(ax, x_min, x_max)
    ax.axhline(NEUTRAL, color="#616161", linestyle="--", linewidth=1.0, zorder=1)
    ax.axvline(NEUTRAL, color="#616161", linestyle="--", linewidth=1.0, zorder=1)

    for idx, sec in enumerate(sectors):
        if not sec.trail:
            continue
        _draw_sector(ax, sec, LINE_PALETTE[idx % len(LINE_PALETTE)])

    pad_x = (x_max - x_min) * 0.03
    pad_y = (y_max - y_min) * 0.03
    _label_quadrants(ax, x_min, x_max, y_min, y_max, pad_x, pad_y)

    ax.set_xlim(x_min, x_max)
    ax.set_ylim(y_min, y_max)
    ax.set_xlabel("RS-Ratio (Relative Trend Strength vs SPY)", fontsize=9.5)
    ax.set_ylabel("RS-Momentum (Rate of Change)", fontsize=9.5)
    ax.set_title(
        f"US Sector Rotation Graph (5-Day Trail) | {trade_date}",
        fontsize=11.5,
        fontweight="bold",
        pad=10,
    )
    ax.grid(True, linestyle=":", linewidth=0.5, alpha=0.5)
    fig.tight_layout()
    fig.savefig(output_path, dpi=DPI)
    plt.close(fig)
    return output_path
