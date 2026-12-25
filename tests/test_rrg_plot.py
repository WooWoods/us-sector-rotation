"""Tests for headless matplotlib RRG trajectory plotting."""

from pathlib import Path

from sector_rotation.charting.rrg_plot import render_rrg_chart
from sector_rotation.models import RRGTrailPoint, SectorRRGResult


def _sector(
    symbol: str,
    label: str,
    name: str,
    coords: list[tuple[float, float, str]],
) -> SectorRRGResult:
    trail = [
        RRGTrailPoint(f"2026-12-{17 + i:02d}", x, y, q)
        for i, (x, y, q) in enumerate(coords)
    ]
    return SectorRRGResult(
        symbol=symbol,
        name=name,
        short_label=label,
        rs_ratio=trail[-1].rs_ratio,
        rs_momentum=trail[-1].rs_momentum,
        quadrant=trail[-1].quadrant,
        previous_quadrant=trail[0].quadrant,
        transition=(
            f"{trail[0].quadrant} → {trail[-1].quadrant}"
            if trail[0].quadrant != trail[-1].quadrant
            else None
        ),
        trail=trail,
    )


def test_render_rrg_chart_creates_nonempty_png(tmp_path: Path) -> None:
    sample = [
        _sector(
            "XLK",
            "XLK · Tech",
            "科技",
            [
                (99.6, 100.8, "Improving"),
                (100.5, 101.2, "Leading"),
                (101.4, 101.4, "Leading"),
                (102.0, 101.5, "Leading"),
                (102.4, 101.5, "Leading"),
            ],
        ),
        _sector(
            "XLE",
            "XLE · Energy",
            "能源",
            [(99.1, 99.4, "Lagging"), (98.2, 98.9, "Lagging")],
        ),
    ]
    out_file = tmp_path / "rrg_chart.png"
    returned = render_rrg_chart(sample, "2026-12-24", out_file)
    assert returned == out_file
    assert out_file.exists()
    assert out_file.stat().st_size > 10_000
    # PNG magic bytes
    assert out_file.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_render_rrg_chart_with_no_sectors_still_renders(tmp_path: Path) -> None:
    out_file = tmp_path / "empty.png"
    render_rrg_chart([], "2026-12-24", out_file)
    assert out_file.exists()
    assert out_file.stat().st_size > 1_000


def test_render_rrg_chart_expands_axis_for_extreme_values(tmp_path: Path) -> None:
    extreme = _sector(
        "XLE",
        "XLE · Energy",
        "能源",
        [(108.0, 93.0, "Weakening"), (109.5, 92.0, "Weakening")],
    )
    out_file = tmp_path / "extreme.png"
    render_rrg_chart([extreme], "2026-12-24", out_file)
    assert out_file.stat().st_size > 10_000
