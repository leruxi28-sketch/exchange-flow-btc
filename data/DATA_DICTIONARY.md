# 数据字典 DATA DICTIONARY

## btc_exchange_flow_coinmetrics_raw.csv（原始数据，主数据源）

来源：Coin Metrics 社区版免费 API
`https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets=btc&metrics=PriceUSD,FlowInExNtv,FlowOutExNtv&frequency=1d`
抓取脚本：`analysis/fetch_data.py`；抓取日期：2026-12-08。
时间范围：2024-01-01 ~ 2026-12-07，共 1072 天，无缺失。

| 字段 | 含义 | 单位 |
|---|---|---|
| date | 日期（UTC 日） | — |
| price_usd | BTC 参考价格（Coin Metrics PriceUSD，当日参考价） | USD |
| flow_in_btc | 当日流入交易所地址的 BTC 总量（FlowInExNtv） | BTC |
| flow_out_btc | 当日流出交易所地址的 BTC 总量（FlowOutExNtv） | BTC |

注意：Coin Metrics 对最近数日的资金流数据标注为 `flash`（初步数据，后续可能修订）。主分析已做稳健性检验：剔除最后 7 天后核心结论不变（见 REPORT.md）。

## btc_price_binance_raw.csv（交叉验证数据）

来源：Binance 公共 API 日线 K 线（BTCUSDT，经官方公开数据镜像 data-api.binance.vision；api.binance.com 在本机网络返回 HTTP 451）。
仅用于验证价格序列：与 Coin Metrics PriceUSD 相关系数 0.99998，中位相对偏差 0.093%。

| 字段 | 含义 | 单位 |
|---|---|---|
| date | 日期（UTC 日） | — |
| close_usdt | BTCUSDT 日线收盘价 | USDT |

## btc_daily_clean.csv（清洗后的分析表，由 analysis/analysis.py 生成）

| 字段 | 含义 |
|---|---|
| date / price_usd / flow_in_btc / flow_out_btc | 同原始数据 |
| net_flow_btc | 每日净流入 = flow_in_btc − flow_out_btc（BTC） |
| net_flow_usd | 每日净流入（USD 近似口径）= net_flow_btc × 当日 price_usd |
| log_ret | 当日对数收益 ln(P_t / P_{t−1}) |
| next_ret | 次日对数收益（log_ret 前移一日） |
| next_abs_ret | 次日波动率代理（主口径）= \|next_ret\| |
| rv7_next | 次日 7 日滚动波动率（稳健口径）= 以次日为终点的 7 日对数收益标准差 |
| nf_z | 净流入 Z-score = (net_flow_btc − 均值) / 标准差 |
