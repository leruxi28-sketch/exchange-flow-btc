#!/usr/bin/env python3
"""
fetch_data.py — 抓取真实公开数据并保存为 CSV

数据源:
  1) Coin Metrics 社区版免费 API (无需 key)
     指标: PriceUSD (BTC 参考价格), FlowInExNtv (每日流入交易所的 BTC 数量),
           FlowOutExNtv (每日流出交易所的 BTC 数量)
     频率: 1d, 时间范围: 2024-01-01 ~ 数据可得的最新日期 (约 2 年)
  2) Binance 公共 API 日线 K 线 (BTCUSDT), 仅用于价格交叉验证

输出:
  data/btc_exchange_flow_coinmetrics_raw.csv  (Coin Metrics 原始日频数据)
  data/btc_price_binance_raw.csv              (Binance 日线收盘价, 交叉验证用)
"""
import time
import requests
import pandas as pd
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

START = "2024-01-01T00:00:00Z"


def fetch_coinmetrics() -> pd.DataFrame:
    """带分页抓取 Coin Metrics 社区版日频数据。"""
    url = (
        "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
        "?assets=btc&metrics=PriceUSD,FlowInExNtv,FlowOutExNtv"
        f"&frequency=1d&page_size=10000&start_time={START}"
    )
    rows = []
    while url:
        resp = requests.get(url, timeout=60)
        resp.raise_for_status()
        payload = resp.json()
        rows.extend(payload.get("data", []))
        url = payload.get("next_page_url")
        if url:
            time.sleep(0.5)
    df = pd.DataFrame(rows)
    keep = ["time", "PriceUSD", "FlowInExNtv", "FlowOutExNtv"]
    df = df[keep].copy()
    df.columns = ["date", "price_usd", "flow_in_btc", "flow_out_btc"]
    for c in ["price_usd", "flow_in_btc", "flow_out_btc"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None).dt.normalize()
    df = df.sort_values("date").reset_index(drop=True)
    return df


def fetch_binance() -> pd.DataFrame:
    """Binance 公共 API 日线, 分段抓取 (单次上限 1000 根)。"""
    start_ms = int(pd.Timestamp("2024-01-01", tz="UTC").timestamp() * 1000)
    rows = []
    while True:
        resp = requests.get(
            # api.binance.com 在部分地区返回 451, 用其官方公开数据镜像域名
            "https://data-api.binance.vision/api/v3/klines",
            params={"symbol": "BTCUSDT", "interval": "1d",
                    "startTime": start_ms, "limit": 1000},
            timeout=60,
        )
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        rows.extend(batch)
        start_ms = batch[-1][0] + 86_400_000
        if len(batch) < 1000:
            break
        time.sleep(0.3)
    df = pd.DataFrame(rows, columns=[
        "open_time", "open", "high", "low", "close", "volume",
        "close_time", "qav", "trades", "tbb", "tbq", "ignore"])
    df["date"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)\
        .dt.tz_localize(None).dt.normalize()
    df["close_usdt"] = pd.to_numeric(df["close"], errors="coerce")
    return df[["date", "close_usdt"]].sort_values("date").reset_index(drop=True)


if __name__ == "__main__":
    cm = fetch_coinmetrics()
    out1 = DATA_DIR / "btc_exchange_flow_coinmetrics_raw.csv"
    cm.to_csv(out1, index=False)
    print(f"CoinMetrics: {len(cm)} rows, {cm['date'].min().date()} ~ "
          f"{cm['date'].max().date()} -> {out1.name}")

    try:
        bn = fetch_binance()
        out2 = DATA_DIR / "btc_price_binance_raw.csv"
        bn.to_csv(out2, index=False)
        print(f"Binance: {len(bn)} rows, {bn['date'].min().date()} ~ "
              f"{bn['date'].max().date()} -> {out2.name}")
        merged = cm.merge(bn, on="date", how="inner")
        corr = merged["price_usd"].corr(merged["close_usdt"])
        md = (merged["price_usd"] - merged["close_usdt"]).abs() \
            / merged["price_usd"] * 100
        print(f"Price cross-check: n={len(merged)}, corr={corr:.6f}, "
              f"median |diff| = {md.median():.3f}%")
    except Exception as e:  # Binance 在部分网络环境不可达时如实记录, 不阻断主流程
        print(f"Binance fetch failed ({e}); CoinMetrics price used as primary.")
