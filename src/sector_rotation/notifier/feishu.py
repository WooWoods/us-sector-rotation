"""Feishu image uploader, signed webhook builder, and interactive card sender."""

import base64
import hashlib
import hmac
import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from sector_rotation.analytics.rrg import QUADRANT_LABELS
from sector_rotation.models import DailyRotationReport

logger = logging.getLogger(__name__)
TOKEN_URL = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
UPLOAD_IMAGE_URL = "https://open.feishu.cn/open-apis/im/v1/images"
TOKEN_TIMEOUT_SECONDS = 15
UPLOAD_TIMEOUT_SECONDS = 20
WEBHOOK_TIMEOUT_SECONDS = 15
NO_DATA_PLACEHOLDER = "—"


def generate_feishu_sign(timestamp: str, secret: str) -> str:
    """Compute the Feishu custom-bot HMAC-SHA256 base64 signature.

    Args:
        timestamp: Unix timestamp string included in the webhook body.
        secret: Bot signing secret from the Feishu group settings.

    Returns:
        Base64-encoded HMAC-SHA256 of ``"{timestamp}\\n{secret}"``.
    """
    string_to_sign = f"{timestamp}\n{secret}"
    hmac_code = hmac.new(
        string_to_sign.encode("utf-8"), digestmod=hashlib.sha256
    ).digest()
    return base64.b64encode(hmac_code).decode("utf-8")


def upload_image_to_feishu(
    image_path: Path,
    app_id: str,
    app_secret: str,
    session: Optional[Any] = None,
) -> Optional[str]:
    """Upload a PNG to the Feishu Open API and return its ``image_key``.

    Args:
        image_path: Local PNG file to upload.
        app_id: Feishu custom-app ID.
        app_secret: Feishu custom-app secret.
        session: Optional requests-compatible client injected for testing.

    Returns:
        The uploaded ``image_key``, or ``None`` on any failure so the caller
        can degrade to a text-only card.
    """
    client = session or requests
    try:
        token_resp = client.post(
            TOKEN_URL,
            json={"app_id": app_id, "app_secret": app_secret},
            timeout=TOKEN_TIMEOUT_SECONDS,
        )
        token_data = token_resp.json()
        if token_data.get("code") != 0 or not token_data.get("tenant_access_token"):
            logger.warning("Feishu token request failed: %s", token_data.get("msg"))
            return None
        token = token_data["tenant_access_token"]

        with image_path.open("rb") as fh:
            img_resp = client.post(
                UPLOAD_IMAGE_URL,
                headers={"Authorization": f"Bearer {token}"},
                data={"image_type": "message"},
                files={"image": (image_path.name, fh, "image/png")},
                timeout=UPLOAD_TIMEOUT_SECONDS,
            )
        img_data = img_resp.json()
        if img_data.get("code") != 0:
            logger.warning("Feishu image upload failed: %s", img_data.get("msg"))
            return None
        return img_data.get("data", {}).get("image_key")
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Feishu image upload exception (degrading to text card): %s", exc
        )
        return None


def _fmt_pct(val: float) -> str:
    sign = "+" if val >= 0 else ""
    return f"{sign}{val:.2f}%"


def _fmt_flow(val: Optional[float]) -> str:
    if val is None:
        return NO_DATA_PLACEHOLDER
    sign = "+" if val >= 0 else ""
    return f"{sign}{val:.0f}M"


def _regime_markdown(report: DailyRotationReport) -> str:
    r = report.regime
    rsp_ma = "多头上方" if r.rsp_spy_above_ma20 else "弱于20MA"
    return (
        "**一、市场风格与宏观风向标**\n"
        f"- **SPY**: 1D `{_fmt_pct(r.spy_1d)}` | 5D `{_fmt_pct(r.spy_5d)}`\n"
        f"- **RSP/SPY (等权宽度)**: 5D `{_fmt_pct(r.rsp_spy_5d)}` | "
        f"20D `{_fmt_pct(r.rsp_spy_20d)}` | 均线: `{rsp_ma}`\n"
        f"- **IWM/QQQ (小盘vs科技)**: 5D `{_fmt_pct(r.iwm_qqq_5d)}` | "
        f"20D `{_fmt_pct(r.iwm_qqq_20d)}`\n"
        f"- **宏观风险**: VIX `{r.vix_level:.2f}` (`{r.vix_change:+.2f}`) | "
        f"US10Y `{r.tnx_yield_pct:.2f}%` (`{r.tnx_change_bps:+.1f} bps`)\n"
        f"- **风格定性**: **{r.summary}**"
    )


def _transition_markdown(report: DailyRotationReport) -> str:
    transitions = [sec for sec in report.sector_rrg if sec.transition]
    if not transitions:
        return (
            "**二、近5日象限跃迁信号**\n"
            "- 今日 11 大板块无象限跃迁，维持原轮动方向"
        )
    lines = [
        f"- **{sec.symbol} {sec.name}**: `{sec.transition}` "
        f"(Ratio `{sec.rs_ratio:.1f}` / Mom `{sec.rs_momentum:.1f}`)"
        for sec in transitions
    ]
    return "**二、近5日象限跃迁信号**\n" + "\n".join(lines)


def _sector_markdown(report: DailyRotationReport) -> str:
    lines = []
    for sec in report.sector_rrg:
        flow = report.sector_flows.get(sec.symbol)
        ex5 = _fmt_pct(flow.excess_5d) if flow else NO_DATA_PLACEHOLDER
        cmf = f"{flow.cmf_20:+.2f}" if flow else NO_DATA_PLACEHOLDER
        vr = f"{flow.vol_ratio_5_20:.2f}x" if flow else NO_DATA_PLACEHOLDER
        net_flow = _fmt_flow(report.etf_flows.flows_5d_musd.get(sec.symbol))
        q_cn = QUADRANT_LABELS.get(sec.quadrant, sec.quadrant)
        lines.append(
            f"- **{sec.symbol}** {sec.name} | `{q_cn}` | 5D超额 `{ex5}` | "
            f"CMF `{cmf}` | 量比 `{vr}` | 申赎 `{net_flow}`"
        )
    header = "**三、11大板块轮动与资金排行 (按RS-Ratio降序)**\n"
    return header + ("\n".join(lines) if lines else "- 暂无板块数据")


def _theme_markdown(report: DailyRotationReport) -> str:
    theme_lines = [
        f"- **{t.symbol}** {t.name} | 5D超额 `{_fmt_pct(t.excess_5d)}` | "
        f"20D超额 `{_fmt_pct(t.excess_20d)}` | CMF `{t.cmf_20:+.2f}` | "
        f"量比 `{t.vol_ratio_5_20:.2f}x`"
        for t in report.theme_top5
    ]
    md = "**四、细分主题 ETF 动量资金 Top 5**\n" + (
        "\n".join(theme_lines) if theme_lines else "- 暂无有效主题 ETF 数据"
    )
    if report.finviz.status.ok and report.finviz.top_1w:
        fv_top = " / ".join(
            f"{ind.name} ({_fmt_pct(ind.perf_1w)})" for ind in report.finviz.top_1w
        )
        fv_bot = " / ".join(
            f"{ind.name} ({_fmt_pct(ind.perf_1w)})" for ind in report.finviz.bottom_1w
        )
        md += f"\n\n**Finviz 细分行业 1W**\n- 领涨: {fv_top}\n- 领跌: {fv_bot}"
    else:
        md += (
            f"\n\n**Finviz 细分行业**: 今日外部源受限 "
            f"({report.finviz.status.reason})，已降级展示量价资金"
        )
    return md


def _note_element(report: DailyRotationReport) -> Dict[str, Any]:
    status_str = " | ".join(
        f"{st.name}: {'OK' if st.ok else f'降级({st.reason})'}"
        for st in report.statuses
    )
    return {
        "tag": "note",
        "elements": [
            {
                "tag": "plain_text",
                "content": f"美股结算日: {report.trade_date} | {status_str}",
            }
        ],
    }


def build_feishu_card_payload(
    report: DailyRotationReport,
    image_key: Optional[str] = None,
    secret: Optional[str] = None,
    timestamp: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a Feishu interactive card payload from the aggregated report.

    Args:
        report: Fully populated daily rotation report.
        image_key: Optional uploaded image key for the RRG chart.
        secret: Optional bot signing secret; adds ``timestamp``/``sign``.
        timestamp: Optional explicit timestamp for deterministic signing.

    Returns:
        A dict suitable for POSTing to the Feishu webhook endpoint.
    """
    elements: List[Dict[str, Any]] = []

    if image_key:
        elements.append(
            {
                "tag": "img",
                "img_key": image_key,
                "alt": {
                    "tag": "plain_text",
                    "content": f"RRG 轮动图 {report.trade_date}",
                },
            }
        )

    elements.append({"tag": "markdown", "content": _regime_markdown(report)})
    elements.append({"tag": "hr"})
    elements.append({"tag": "markdown", "content": _transition_markdown(report)})
    elements.append({"tag": "hr"})
    elements.append({"tag": "markdown", "content": _sector_markdown(report)})
    elements.append({"tag": "hr"})
    elements.append({"tag": "markdown", "content": _theme_markdown(report)})
    elements.append(_note_element(report))

    payload: Dict[str, Any] = {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "template": report.regime.card_color,
                "title": {
                    "tag": "plain_text",
                    "content": f"美股板块轮动日报 | {report.trade_date}",
                },
            },
            "elements": elements,
        },
    }
    if secret:
        ts = timestamp or str(int(time.time()))
        payload["timestamp"] = ts
        payload["sign"] = generate_feishu_sign(ts, secret)
    return payload


def send_feishu_card(
    payload: Dict[str, Any],
    webhook_url: str,
    session: Optional[Any] = None,
) -> None:
    """POST an interactive card payload to a Feishu custom-bot webhook.

    Args:
        payload: Card payload from :func:`build_feishu_card_payload`.
        webhook_url: Group bot webhook URL.
        session: Optional requests-compatible client injected for testing.

    Raises:
        RuntimeError: On a non-200 HTTP status or a non-zero Feishu ``code``.
    """
    client = session or requests
    resp = client.post(webhook_url, json=payload, timeout=WEBHOOK_TIMEOUT_SECONDS)
    if resp.status_code != 200:
        raise RuntimeError(f"Feishu webhook HTTP {resp.status_code}")
    data = resp.json()
    if data.get("code", 0) != 0:
        raise RuntimeError(f"Feishu webhook error: {data.get('msg', data)}")
