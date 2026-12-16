#!/usr/bin/env python3
"""SmartTrader 的 Exness Trading API 最小验证脚本（冒烟脚本）。

协议层在 src/smart_trader/exness/；这里只保留命令行入口和打印。

流程：
  1. 用 .env 里的凭据向 Gateway 发签名请求 GET /v1/trading/access-point?account_id=...
     发现该账户的 Access Point（结果缓存到 .cache/access_point.json，避免重复发现）
  2. 读取账户信息，确认签名 / 主机 / 权限都正常
  3. 拉一段最近已收盘的 K 线：GET /v1/market-data/accounts/{id}/candles
  4. 连 ticks WebSocket，订阅实时 bid/ask 几秒

用法：
  python exness_minimal.py                         # 读取脚本同目录的 .env
  python exness_minimal.py --instrument XAUUSD --timeframe M5 --candles 10 --ticks-seconds 5
  python exness_minimal.py --skip-ticks            # 只跑 REST
  python exness_minimal.py --refresh-ap            # 忽略缓存的 Access Point，重新发现
  python exness_minimal.py --self-test             # 只用文档测试向量校验签名实现，不联网
  python exness_minimal.py --env-file D:/path/to/.env
  python exness_minimal.py --cache-file D:/path/to/access_point.json

依赖：cryptography（必需），websockets（仅 ticks 需要）。
"""
from __future__ import annotations

import argparse
import sys
import urllib.parse
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_ENV_FILE = SCRIPT_DIR / ".env"
DEFAULT_CACHE_FILE = SCRIPT_DIR / ".cache" / "access_point.json"
_SRC_DIR = SCRIPT_DIR / "src"
if _SRC_DIR.is_dir() and str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

try:
    from smart_trader.exness import (
        AccessPointCache,
        ApiError,
        ConfigError,
        ExnessClient,
        TransportError,
        candle_range,
        check_test_vector,
        find_max_candles,
        format_api_error,
        load_config,
        resolve_access_point,
        run_ticks,
    )
except ImportError as _import_error:  # pragma: no cover
    if getattr(_import_error, "name", "") == "cryptography":
        print("缺少依赖 cryptography，请先运行: python -m pip install -r requirements.txt", file=sys.stderr)
        raise SystemExit(2)
    raise


def run_self_test() -> int:
    ok = True
    for result in check_test_vector():
        print(f"self-test [{result.label}]: EXN-DATA {'OK' if result.data_ok else 'MISMATCH'}, "
              f"EXN-SIGN {'OK' if result.sign_ok else 'MISMATCH'}")
        ok = ok and result.data_ok and result.sign_ok
    print("签名实现与文档测试向量一致 ✅" if ok else "签名实现与文档测试向量不一致 ❌")
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Exness Trading API 最小验证脚本（发现 Access Point → 账户 → K 线 → ticks）")
    parser.add_argument("--env-file", help="配置文件路径，默认脚本同目录的 .env")
    parser.add_argument("--instrument", help="品种，默认取 EXN_INSTRUMENT 或 EURUSD")
    parser.add_argument("--timeframe", help="K 线周期，默认取 EXN_TIMEFRAME 或 M15")
    parser.add_argument("--candles", type=int, help="请求的已收盘 K 线根数，默认取 EXN_CANDLES_COUNT 或 20")
    parser.add_argument("--ticks-seconds", type=float, help="订阅 ticks 的秒数，默认取 EXN_TICKS_SECONDS 或 10")
    parser.add_argument("--skip-ticks", action="store_true", help="跳过 WebSocket ticks")
    parser.add_argument("--refresh-ap", action="store_true", help="忽略缓存的 Access Point，重新调用发现接口")
    parser.add_argument("--cache-file", help="Access Point 缓存文件路径，默认脚本同目录的 .cache/access_point.json")
    parser.add_argument("--self-test", action="store_true", help="只校验签名实现（文档测试向量），不联网、不需要凭据")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.self_test:
        return run_self_test()

    env_file = Path(args.env_file).expanduser().resolve() if args.env_file else DEFAULT_ENV_FILE
    if not env_file.exists() and not args.env_file:
        print(f"提示: 没有找到 {env_file}，只从环境变量读取配置。", file=sys.stderr)
    try:
        config = load_config(env_file, args)
    except ConfigError as error:
        print(f"配置错误: {error}", file=sys.stderr)
        return 2

    cache_path = Path(args.cache_file).expanduser().resolve() if args.cache_file else DEFAULT_CACHE_FILE
    cache = AccessPointCache(cache_path)
    client = ExnessClient(config)
    try:
        print(f"[1/4] 发现 Access Point（Gateway: {config.discovery_base_url}）")
        access_point, from_cache = resolve_access_point(client, config, cache=cache, refresh=args.refresh_ap)
        print(f"      Access Point: {access_point}" + ("（来自缓存，--refresh-ap 可重新发现）" if from_cache else ""))

        print("[2/4] 读取账户信息")
        account_path = f"/v1/configuration/accounts/{config.account_id}/account"
        try:
            account = client.request_json(access_point, "GET", account_path)
        except TransportError:
            if not from_cache:
                raise
            print("      缓存的 Access Point 连不上，重新发现 ...")
            access_point, from_cache = resolve_access_point(client, config, cache=cache, refresh=True)
            print(f"      Access Point: {access_point}")
            account = client.request_json(access_point, "GET", account_path)
        settings = account.get("settings") or {}
        print(f"      account_id={account.get('account_id')}  type={account.get('account_type')}  "
              f"is_demo={account.get('is_demo')}")
        print(f"      currency={settings.get('currency')}  leverage={settings.get('leverage')}  "
              f"trade_mode={settings.get('trade_mode')}  account_status={settings.get('account_status')}  "
              f"execution_mode={settings.get('execution_mode')}")

        print(f"[3/4] 行情: {config.instrument} {config.timeframe}（bid，最近已收盘 K 线）")
        instrument_q = urllib.parse.quote(config.instrument, safe="")
        conditions = client.request_json(
            access_point, "GET",
            f"/v1/configuration/accounts/{config.account_id}/instruments/{instrument_q}/conditions",
        )
        print(f"      point_digits={conditions.get('point_digits')}  volume_min={conditions.get('volume_min')}  "
              f"volume_max={conditions.get('volume_max')}  volume_step={conditions.get('volume_step')}  "
              f"trade_mode={conditions.get('trade_mode')}")

        count = config.candle_count
        try:
            limits = client.request_json(
                access_point, "GET", f"/v1/configuration/accounts/{config.account_id}/limits")
            max_candles = find_max_candles(limits)
            if max_candles and count > max_candles:
                print(f"      /limits 返回 max_candles_per_request={max_candles}，{count} 根按上限请求")
                count = max_candles
        except ApiError as error:
            print(f"      （读取 /limits 失败，跳过上限检查: {format_api_error(error)}）")

        from_iso, to_iso = candle_range(config.timeframe, count)
        query = urllib.parse.urlencode({
            "instrument": config.instrument,
            "timeframe": config.timeframe,
            "price_type": "bid",
            "from": from_iso,
            "to": to_iso,
        })
        candles_path = f"/v1/market-data/accounts/{config.account_id}/candles?{query}"
        data = client.request_json(access_point, "GET", candles_path)
        candles = data.get("candles") or []
        print(f"      [{from_iso}, {to_iso}) 返回 {len(candles)} 根")
        for candle in candles:
            print(f"      {candle.get('time')}  O={candle.get('open')}  H={candle.get('high')}  "
                  f"L={candle.get('low')}  C={candle.get('close')}  V={candle.get('volume')}")

        print(f"[4/4] 实时 ticks: {config.instrument}，订阅 {config.ticks_seconds:g} 秒")
        if args.skip_ticks:
            print("      已用 --skip-ticks 跳过")
        else:
            ticks_path = f"/v1/server-events/accounts/{config.account_id}/ws/ticks"
            other_prints = 0

            def show_other(text: str) -> None:
                nonlocal other_prints
                other_prints += 1
                if other_prints <= 5:
                    print(f"      [其他消息] {text[:300]}")

            try:
                received = run_ticks(
                    access_point, ticks_path,
                    api_key=config.api_key, private_key=config.private_key,
                    instrument=config.instrument, seconds=config.ticks_seconds,
                    on_connected=lambda uri: print(f"      已连接 {uri}"),
                    on_tick=lambda tick: print(
                        f"      {tick.get('timestamp', '')}  {tick.get('instrument', '')}  "
                        f"bid={tick.get('bid')}  ask={tick.get('ask')}"),
                    on_other=show_other,
                    on_closed=lambda message: print(f"      连接已关闭: {message}"),
                )
            except ImportError:
                print("      未安装 websockets，跳过 ticks（python -m pip install websockets 后再试）")
                received = None
            except Exception as error:  # noqa: BLE001 - 冒烟脚本，直接给出原因
                print(f"      WebSocket 连接失败: {type(error).__name__}: {error}")
                received = None
            if received is not None:
                print(f"      收到 {received} 条 tick")
        print("完成")
        return 0
    except ApiError as error:
        print(f"API 错误: {format_api_error(error)}", file=sys.stderr)
        return 1
    except ConfigError as error:
        print(f"响应异常: {error}", file=sys.stderr)
        return 1
    except TransportError as error:
        print(f"网络错误: {error}（检查网络/代理，以及 EXN_DISCOVERY_BASE_URL 是否为 DNS widget 里的 Gateway 主机）",
              file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n已中断")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
