# US Sector Rotation Feishu Notifier

美股板块轮动自动监控与飞书图文推送系统，支持 GitHub Actions 零服务器自动运行。

## 功能亮点

- **RRG 相对轮动图**：基于 `yfinance` 日线计算 11 大板块相对 `SPY` 的 `RS-Ratio` 与 `RS-Momentum`（JdK 归一化：`100 × EMA10(RS) / SMA20(EMA10(RS))`），识别近 5 日象限跃迁信号，并生成高清 5 日拖尾轨迹图。
- **量价与外部资金双维度**：计算 20 日 CMF、成交额放缩比与超额收益，并尝试抓取 Finviz 细分行业 1W/1M 排行及 ETFdb 净申赎数据（外部源受限时自动优雅降级，不影响推送）。
- **市场风格风向标**：追踪 `RSP/SPY` 等权宽度、`IWM/QQQ` 大小盘强弱、`^VIX` 与 `^TNX` 10 年期美债收益率。
- **休市日自动跳过**：自动校验 `SPY` 最新结算日与美东当日，美股休市日不重复推送。
- **图文双重降级**：配置飞书自建应用时推送带 RRG 图的卡片；未配置或上传失败时自动降级为纯文本交互卡片。

## 项目结构

```
us-sector-rotation/
├── .github/workflows/daily-rotation.yml   # 定时调度 (UTC 22:30 Mon-Fri) + 手动触发
├── config/universe.json                   # 可配置标的池 (基准 / 11 大板块 / 16 主题 ETF)
├── src/sector_rotation/
│   ├── main.py                            # CLI 入口
│   ├── config.py / models.py              # 配置加载与数据契约
│   ├── market_calendar.py                 # 美股交易日校验
│   ├── fetchers/                          # yfinance 行情、Finviz、ETFdb (curl_cffi)
│   ├── analytics/                         # RRG、CMF 资金流、市场风格
│   ├── charting/rrg_plot.py               # matplotlib RRG 四象限图
│   └── notifier/feishu.py                 # 飞书图片上传 + 加签卡片推送
└── tests/                                 # pytest 单元测试
```

## 本地运行与测试

```bash
pip install -r requirements.txt
pytest -v
PYTHONPATH=src python -m sector_rotation.main --dry-run --force
```

输出保存在 `output/rrg_chart.png` 和 `output/feishu_card.json`（`--dry-run` 不会向飞书发任何请求）。

## 飞书配置

### 1. 群机器人 Webhook（必填）

在飞书群中「设置 → 群机器人 → 添加机器人 → 自定义机器人」，复制 Webhook 地址。如需安全校验，勾选「签名校验」并记录密钥。

### 2. 自建应用（可选，用于在卡片中嵌入 RRG 轨迹图）

1. 在[飞书开放平台](https://open.feishu.cn/)创建一个**企业自建应用**。
2. 在「权限管理」中开通 `im:resource`（获取与上传图片或文件资源）。
3. 创建应用版本并发布，获取 `App ID` 与 `App Secret`。

> 不配置自建应用时，日报仍会正常推送，只是卡片顶部不包含 RRG 图片。

## GitHub Actions 部署步骤

1. 将 `us-sector-rotation/` 目录内的**全部文件**（不含 `output/`）推送到一个独立的 GitHub 仓库，确保 `.github/workflows/daily-rotation.yml` 位于仓库根目录的 `.github/workflows/` 下。
2. 在仓库 `Settings → Secrets and variables → Actions` 中配置 Secrets：

   | Secret | 必填 | 说明 |
   | :--- | :--- | :--- |
   | `FEISHU_WEBHOOK_URL` | ✅ | 飞书群机器人 Webhook URL |
   | `FEISHU_WEBHOOK_SECRET` | 可选 | 机器人加签密钥（开启签名校验时填写） |
   | `FEISHU_APP_ID` | 可选 | 飞书自建应用 App ID（用于上传 RRG 图片） |
   | `FEISHU_APP_SECRET` | 可选 | 飞书自建应用 App Secret |
   | `APCA_API_KEY_ID` | 推荐 | Alpaca API Key（Yahoo 限流时自动切换为 Alpaca IEX 备选行情） |
   | `APCA_API_SECRET_KEY` | 推荐 | Alpaca Secret Key（与 `APCA_API_KEY_ID` 成对配置） |

3. 打开仓库 **Actions** 标签页，选择 `Daily US Sector Rotation`，点击 `Run workflow`。建议先勾选 `dry_run` 验证流水线能跑通并下载 Artifact 查看卡片 JSON，再取消勾选进行真实推送。

### 调度说明

- 定时任务 `cron: "30 22 * * 1-5"`（UTC 22:30 = 北京时间周二至周六 06:30），兼容美股夏令时与冬令时收盘时间。
- 手动触发时默认附加 `--force`（不受休市日限制）；勾选 `force_run` 可在定时任务中强制运行。
- 每次运行的 `rrg_chart.png` 与 `feishu_card.json` 会作为 Artifact 保留 14 天。

## 卡片内容示例

```
美股板块轮动日报 | 2026-12-24                        [RRG 轨迹图]
一、市场风格与宏观风向标
  SPY 1D +0.45% | RSP/SPY 5D +0.65% | VIX 14.80 | US10Y 4.22%
  风格定性: 等权跑赢市值加权，市场宽度健康扩散
二、近5日象限跃迁信号
  XLI 工业: Improving → Leading
三、11大板块轮动与资金排行 (按RS-Ratio降序)
  XLI 工业 | 领涨 | 5D超额 +0.90% | CMF +0.21 | 量比 1.35x | 申赎 +321M
四、细分主题 ETF 动量资金 Top 5 + Finviz 细分行业 1W
```

## 可配置项

编辑 `config/universe.json` 可随时增删监控标的：

- `benchmarks`：基准与风格风向标（`SPY` / `RSP` / `QQQ` / `IWM` / `^VIX` / `^TNX`）
- `sectors`：参与 RRG 四象限与板块排行的 ETF
- `themes`：参与"细分主题 Top 5"排名的 ETF

## 依赖

Python 3.11+，主要依赖：`yfinance`、`pandas`、`numpy`、`curl-cffi`、`beautifulsoup4`、`matplotlib`、`requests`。

> 本工具仅用于市场研究与学习，不构成投资建议。
