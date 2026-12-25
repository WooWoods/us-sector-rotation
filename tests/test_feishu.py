"""Tests for Feishu signature, image upload degradation, and card payload."""

import base64
import hashlib
import hmac
from pathlib import Path
from typing import Any, Dict

import pytest

from sector_rotation.models import (
    DailyRotationReport,
    EtfFlowResult,
    FinvizResult,
    FlowMetrics,
    IndustryPerf,
    RRGTrailPoint,
    RegimeSnapshot,
    SectorRRGResult,
    SourceStatus,
)
from sector_rotation.notifier.feishu import (
    build_feishu_card_payload,
    generate_feishu_sign,
    send_feishu_card,
    upload_image_to_feishu,
)


def _regime() -> RegimeSnapshot:
    return RegimeSnapshot(
        spy_1d=0.45,
        spy_5d=1.20,
        rsp_spy_5d=0.65,
        rsp_spy_20d=1.10,
        rsp_spy_above_ma20=True,
        iwm_qqq_5d=0.30,
        iwm_qqq_20d=-0.20,
        iwm_qqq_above_ma20=True,
        vix_level=14.8,
        vix_change=-0.6,
        tnx_yield_pct=4.22,
        tnx_change_bps=-3.0,
        summary="等权跑赢市值加权，市场宽度健康扩散",
        card_color="green",
    )


def _sector(
    symbol: str, quadrant: str, prev: str, x: float, y: float
) -> SectorRRGResult:
    return SectorRRGResult(
        symbol=symbol,
        name="工业" if symbol == "XLI" else "科技",
        short_label=f"{symbol} · X",
        rs_ratio=x,
        rs_momentum=y,
        quadrant=quadrant,
        previous_quadrant=prev,
        transition=f"{prev} → {quadrant}" if prev != quadrant else None,
        trail=[RRGTrailPoint("2026-12-24", x, y, quadrant)],
    )


def _sample_report() -> DailyRotationReport:
    return DailyRotationReport(
        trade_date="2026-12-24",
        regime=_regime(),
        sector_rrg=[
            _sector("XLI", "Leading", "Improving", 100.4, 101.2),
            _sector("XLK", "Weakening", "Leading", 101.5, 99.1),
        ],
        sector_flows={
            "XLI": FlowMetrics("XLI", "工业", 0.8, 2.1, 4.5, 0.9, 2.0, 0.21, 1.35, 2.1),
            "XLK": FlowMetrics("XLK", "科技", -0.5, 1.0, 3.0, -0.2, 0.5, -0.05, 0.9, 0.3),
        },
        theme_top5=[
            FlowMetrics("SMH", "半导体", 1.5, 3.8, 8.2, 2.6, 5.1, 0.32, 1.42, 3.5)
        ],
        finviz=FinvizResult(
            top_1w=[IndustryPerf("Semiconductors", 6.2, 11.4)],
            bottom_1w=[IndustryPerf("Solar", -3.1, -6.4)],
            status=SourceStatus("Finviz", True),
        ),
        etf_flows=EtfFlowResult(
            flows_5d_musd={"XLI": 320.5},
            status=SourceStatus("ETF申赎", True, "1/11"),
        ),
        statuses=[SourceStatus("行情", True), SourceStatus("Finviz", True)],
    )


def test_generate_feishu_sign_matches_official_spec() -> None:
    ts = "1700000000"
    secret = "my_secret"
    expected = base64.b64encode(
        hmac.new(f"{ts}\n{secret}".encode("utf-8"), digestmod=hashlib.sha256).digest()
    ).decode("utf-8")
    assert generate_feishu_sign(ts, secret) == expected


def test_build_feishu_card_with_and_without_image() -> None:
    report = _sample_report()
    with_img = build_feishu_card_payload(
        report, image_key="img_v2_abc", secret="sec", timestamp="1700000000"
    )
    assert with_img["msg_type"] == "interactive"
    assert "sign" in with_img
    assert with_img["timestamp"] == "1700000000"
    elements = with_img["card"]["elements"]
    assert elements[0]["tag"] == "img"
    assert elements[0]["img_key"] == "img_v2_abc"

    without_img = build_feishu_card_payload(report, image_key=None)
    assert without_img["card"]["elements"][0]["tag"] != "img"
    assert "sign" not in without_img
    assert "timestamp" not in without_img


def test_card_content_reflects_transitions_flows_and_degradation() -> None:
    report = _sample_report()
    payload = build_feishu_card_payload(report)
    card = payload["card"]
    assert card["header"]["template"] == "green"
    assert "2026-12-24" in card["header"]["title"]["content"]

    markdown = "\n".join(
        el["content"] for el in card["elements"] if el["tag"] == "markdown"
    )
    # Transition section lists XLI's quadrant jump and omits XLK's none-transition
    assert "XLI" in markdown and "Improving → Leading" in markdown
    assert "XLK" in markdown and "Weakening" in markdown
    # Sector ranking shows money-flow and ETF flow columns
    assert "+320M" in markdown
    assert "—" in markdown  # XLK has no ETF flow -> placeholder
    # Finviz section present when source OK
    assert "Semiconductors" in markdown and "Solar" in markdown

    degraded = DailyRotationReport(
        trade_date="2026-12-24",
        regime=_regime(),
        sector_rrg=[_sector("XLK", "Weakening", "Weakening", 101.5, 99.1)],
        sector_flows={},
        theme_top5=[],
        finviz=FinvizResult(
            status=SourceStatus("Finviz", False, "HTTP 403")
        ),
        etf_flows=EtfFlowResult(
            status=SourceStatus("ETF申赎", False, "TimeoutError")
        ),
        statuses=[SourceStatus("Finviz", False, "HTTP 403")],
    )
    degraded_md = "\n".join(
        el["content"]
        for el in build_feishu_card_payload(degraded)["card"]["elements"]
        if el["tag"] == "markdown"
    )
    assert "无象限跃迁" in degraded_md
    assert "HTTP 403" in degraded_md
    assert "暂无有效主题 ETF 数据" in degraded_md


def test_upload_image_success_and_degrade(tmp_path: Path) -> None:
    img = tmp_path / "rrg.png"
    img.write_bytes(b"fake-png")

    class _OkResp:
        def __init__(self, data: Dict[str, Any]) -> None:
            self._data = data

        def json(self) -> Dict[str, Any]:
            return self._data

    class _OkSession:
        def post(self, url: str, **kwargs: Any) -> _OkResp:
            if "tenant_access_token" in url:
                return _OkResp({"code": 0, "tenant_access_token": "tok123"})
            assert kwargs["headers"]["Authorization"] == "Bearer tok123"
            return _OkResp({"code": 0, "data": {"image_key": "img_key_9"}})

    key = upload_image_to_feishu(img, "id", "secret", session=_OkSession())
    assert key == "img_key_9"

    class _BadSession:
        def post(self, *args: Any, **kwargs: Any) -> Any:
            raise RuntimeError("feishu unreachable")

    assert upload_image_to_feishu(img, "id", "secret", session=_BadSession()) is None

    class _TokenFailSession:
        def post(self, *args: Any, **kwargs: Any) -> _OkResp:
            return _OkResp({"code": 10003, "msg": "invalid app"})

    assert (
        upload_image_to_feishu(img, "id", "secret", session=_TokenFailSession()) is None
    )


def test_send_feishu_card_raises_on_nonzero_code() -> None:
    class _ErrResp:
        status_code = 200

        @staticmethod
        def json() -> Dict[str, Any]:
            return {"code": 19021, "msg": "sign match failed"}

    class _Session:
        def post(self, *args: Any, **kwargs: Any) -> _ErrResp:
            return _ErrResp()

    with pytest.raises(RuntimeError, match="sign match failed"):
        send_feishu_card(
            {"msg_type": "interactive"}, "https://example.com", session=_Session()
        )


def test_send_feishu_card_raises_on_http_error() -> None:
    class _HttpResp:
        status_code = 500

        @staticmethod
        def json() -> Dict[str, Any]:
            return {}

    class _Session:
        def post(self, *args: Any, **kwargs: Any) -> _HttpResp:
            return _HttpResp()

    with pytest.raises(RuntimeError, match="HTTP 500"):
        send_feishu_card({}, "https://example.com", session=_Session())


def test_send_feishu_card_success_passes_payload() -> None:
    captured: Dict[str, Any] = {}

    class _OkResp:
        status_code = 200

        @staticmethod
        def json() -> Dict[str, Any]:
            return {"code": 0, "msg": "success"}

    class _Session:
        def post(self, url: str, json: Dict[str, Any], timeout: int) -> _OkResp:
            captured["url"] = url
            captured["json"] = json
            return _OkResp()

    send_feishu_card({"msg_type": "text"}, "https://hook", session=_Session())
    assert captured["url"] == "https://hook"
    assert captured["json"] == {"msg_type": "text"}
