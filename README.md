# 交易所资金流对 BTC 价格波动有没有统计上的预测力？
## Do Exchange Flows Predict BTC Volatility? A Statistical Study on On-chain Data

一个链上数据统计建模项目。用约 3 年的真实日频数据，检验市场流行说法——
"币流入交易所 = 要砸盘，流出 = 囤币利好"——到底有没有统计依据。

> ⚠️ 本项目仅用于研究学习，**非投资建议**。结论是统计关联，不是买卖信号。

---

## 核心结论（数字来自实际运行，详见 REPORT.md 与 analysis/results.json）

1. **净流入预测不了次日涨跌**：净流入 vs 次日收益 Pearson r = −0.010（p = 0.755），回归 R² = 0.0005——无预测力。
2. **净流入异动与次日波动放大弱相关**：r = +0.107（p = 4.5×10⁻⁴）；大净流入日次日 |收益| 均值 2.05% vs 大净流出日 1.61%（Mann-Whitney p = 0.0095，Cohen's d = 0.23，小效应）。
3. **显著的同期负相关是陷阱**：净流入 vs 当日收益 r = −0.202（p = 2.8×10⁻¹¹），是下跌中的同步搬运，不是预测。
4. **三年资金全景**：累计净流出 595,211 BTC，净流入日仅占 46.1%。

## 关键图表

![净流入分布](figures/fig1_netflow_distribution.png)
![价格与净流入](figures/fig2_price_netflow_overlay.png)
![分组波动率](figures/fig4_group_vol_boxplot.png)

## 数据来源

- **主数据**：Coin Metrics 社区版免费 API — PriceUSD、FlowInExNtv、FlowOutExNtv，2024-01-01 ~ 2026-12-07，共 1072 天，无缺失；
- **交叉验证**：Binance 公共 API 日线价格（与主数据相关系数 0.99998）；
- 原始 CSV 在 `data/`，字段定义见 `data/DATA_DICTIONARY.md`。

## 方法

描述统计 → 相关分析（Pearson/Spearman）→ 四分位分组检验（Mann-Whitney U + Welch t + 效应量）→
OLS 回归（Newey-West 稳健标准误）→ Z-score 异常检测。
波动率口径：次日 |对数收益|（主），7 日滚动标准差（稳健性）。

## 仓库结构

```
├── README.md / REPORT.md      # 门面与中文成果报告
├── analysis/
│   ├── fetch_data.py          # 抓取真实公开数据
│   ├── analysis.py            # 主分析 (清洗/统计/出图)
│   └── results.json           # 全部关键统计量 (三处数字以此为准)
├── notebooks/
│   └── exchange_flow_btc_analysis.ipynb   # 可从头跑通的 notebook (已执行, 带输出)
├── sql/
│   └── dune_usdt_exchange_netflow.sql     # Dune 版 USDT 口径提取查询 (第二条复现路径)
├── data/
│   ├── btc_exchange_flow_coinmetrics_raw.csv
│   ├── btc_price_binance_raw.csv
│   ├── btc_daily_clean.csv
│   └── DATA_DICTIONARY.md
└── figures/                   # 5 张图表 PNG
```

## 如何复现

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python analysis/fetch_data.py
python analysis/analysis.py
```

## 局限性

交易所标签口径由数据商维护；聚合流量无法区分交易性与托管迁移等非交易性转账；
结果为统计关联而非因果；日频波动率代理噪声大；样本期（2024–2026）有其特殊性。
完整讨论见 REPORT.md 第 5 节。

## License

MIT
