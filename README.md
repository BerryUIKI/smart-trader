# SmartTrader

基于 Exness Trading API v1.0.2 的智能交易台，目标是做成类似 MT5 的交易终端：多品种行情与 K 线、下单/持仓/历史、风控闸门、回测、策略自动运行，以及规则 / ML / LLM 研判辅助。

当前进度：**阶段 0（工程地基）**。Exness 协议层已拆成可复用包 `smart_trader.exness`，配套单元测试和端到端 mock 测试；`exness_minimal.py` 保留为冒烟脚本。

## 目录结构

```text
src/smart_trader/exness/   Exness 协议层
  signing.py                Ed25519 请求签名、私钥解析、文档测试向量
  config.py                 .env / 环境变量配置加载与校验
  transport.py              HTTP 调用、ExnessClient（重试/退避/Retry-After）
  discovery.py              Access Point 发现与缓存
  market_data.py            K 线时间区间、/limits 解析
  ticks.py                  ticks WebSocket 订阅
  errors.py                 异常与错误提示
exness_minimal.py           冒烟脚本：发现 → 账户 → K 线 → ticks
tests/                      pytest 单测 + mock e2e
doc/exness-api/             Exness API 本地文档（OpenAPI + pages）
```

## 快速开始

```powershell
python -m pip install -r requirements.txt
```

在仓库根目录创建 `.env`（键名见 `.env.example`；`.env` 已被 `.gitignore` 忽略）：

```powershell
python exness_minimal.py --self-test      # 只用文档测试向量校验签名，不联网
python exness_minimal.py                  # 发现 AP → 账户 → K 线 → ticks
python exness_minimal.py --skip-ticks     # 只跑 REST
python exness_minimal.py --refresh-ap     # 忽略缓存的 Access Point 重新发现
```

其它选项：`--instrument`、`--timeframe`、`--candles`、`--ticks-seconds`、`--env-file`、`--cache-file`（见 `--help`）。

## 测试

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

- `tests/test_signing.py`：官方签名测试向量（hex / PEM）、body_hash、幂等键
- `tests/test_config.py`：.env 解析、地址校验、配置覆盖
- `tests/test_market_data.py`：K 线时间区间、max_candles 解析
- `tests/test_transport.py`：重试/退避/Retry-After、429 不自动重试、重定向不跟随
- `tests/test_discovery.py`：Access Point 缓存与回退
- `tests/test_mock_e2e.py`：启动本地 mock REST + WebSocket，运行真实的 `exness_minimal.py` 并校验每个请求签名

## 约定

- 凭据只放在 `.env` 或环境变量，不进仓库、不打印、不写日志。
- 时间一律用 UTC。
- 当前只用到只读接口；下单等写接口在后续阶段加入，并会带幂等键与审计。

## 许可证

[Apache License 2.0](LICENSE)
