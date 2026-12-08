#!/usr/bin/env python3
"""
analysis.py — 主分析脚本 (可从头跑通)

研究问题: 过去约 3 年, BTC 交易所每日净流入 (流入 − 流出) 与
          次日收益、次日波动率之间, 是否存在统计显著的关系?

口径说明:
  - 净流入 net_flow_btc = FlowInExNtv − FlowOutExNtv (单位: BTC, Coin Metrics)
    net_flow_usd = net_flow_btc × 当日 PriceUSD (近似 USD 口径)
  - 对数收益 r_t = ln(P_t / P_{t-1})
  - 次日已实现波动率代理 (主口径): |r_{t+1}| (次日对数收益的绝对值)
    稳健口径: 以 t+1 日为终点、过去 7 日对数收益的滚动标准差 rv7
  - 所有回归使用 Newey-West (HAC) 稳健标准误

输出:
  data/btc_daily_clean.csv   清洗后的日频分析表
  figures/*.png               全部图表
  analysis/results.json       全部关键统计量 (README / REPORT 数字以此为准)
"""
import json
import numpy as np
import pandas as pd
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats
import statsmodels.api as sm

plt.rcParams["font.family"] = "Noto Sans CJK SC"
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(__file__).resolve().parent.parent
FIG = ROOT / "figures"
FIG.mkdir(exist_ok=True)

# ---------------------------------------------------------------- 1. 清洗
raw = pd.read_csv(ROOT / "data" / "btc_exchange_flow_coinmetrics_raw.csv",
                  parse_dates=["date"])
df = raw.sort_values("date").reset_index(drop=True)
n_raw = len(df)
# 缺失处理: 报告缺失数; 价格/流量缺失日整行剔除 (不插值, 避免人为制造数据)
missing = df[["price_usd", "flow_in_btc", "flow_out_btc"]].isna().sum().to_dict()
df = df.dropna(subset=["price_usd", "flow_in_btc", "flow_out_btc"])

df["net_flow_btc"] = df["flow_in_btc"] - df["flow_out_btc"]
df["net_flow_usd"] = df["net_flow_btc"] * df["price_usd"]
df["log_ret"] = np.log(df["price_usd"] / df["price_usd"].shift(1))
df["next_ret"] = df["log_ret"].shift(-1)                    # 次日对数收益
df["next_abs_ret"] = df["next_ret"].abs()                   # 次日波动率代理(主)
df["rv7_next"] = df["log_ret"].rolling(7).std().shift(-1)   # 次日 7 日滚动波动率
df["nf_z"] = (df["net_flow_btc"] - df["net_flow_btc"].mean()) \
    / df["net_flow_btc"].std(ddof=1)                         # 净流入 Z-score
df.to_csv(ROOT / "data" / "btc_daily_clean.csv", index=False)

a = df.dropna(subset=["log_ret", "next_ret"]).copy()        # 可用于收益分析的样本
res = {"meta": {
    "source": "Coin Metrics Community API (PriceUSD, FlowInExNtv, FlowOutExNtv)",
    "date_start": str(df["date"].min().date()),
    "date_end": str(df["date"].max().date()),
    "n_raw_days": int(n_raw),
    "n_days": int(len(df)),
    "n_analysis": int(len(a)),
    "missing_by_col": {k: int(v) for k, v in missing.items()},
}}

# ---------------------------------------------------------------- 2. 描述统计
desc_cols = ["price_usd", "flow_in_btc", "flow_out_btc", "net_flow_btc",
             "net_flow_usd", "log_ret"]
desc = df[desc_cols].describe(percentiles=[.25, .5, .75]).T
res["descriptive"] = {
    c: {k: float(desc.loc[c, k]) for k in ["mean", "std", "min", "25%", "50%", "75%", "max"]}
    for c in desc_cols}
res["net_flow_sign_share"] = {
    "pct_days_net_inflow": float((df["net_flow_btc"] > 0).mean() * 100),
    "total_net_flow_btc": float(df["net_flow_btc"].sum()),
}

# ---------------------------------------------------------------- 3. 相关分析
def corr_block(frame, x, ys):
    out = {}
    for y in ys:
        sub = frame[[x, y]].dropna()
        pr = stats.pearsonr(sub[x], sub[y])
        sr = stats.spearmanr(sub[x], sub[y])
        out[y] = {"n": int(len(sub)),
                  "pearson_r": float(pr.statistic), "pearson_p": float(pr.pvalue),
                  "spearman_rho": float(sr.statistic), "spearman_p": float(sr.pvalue)}
    return out

res["corr_btc"] = corr_block(a, "net_flow_btc",
                             ["log_ret", "next_ret", "next_abs_ret", "rv7_next"])
res["corr_usd"] = corr_block(a, "net_flow_usd", ["next_ret", "next_abs_ret"])

# 稳健性: 剔除最后 7 天 (Coin Metrics 对最近数日标注为 flash 初步数据)
a_trim = a.iloc[:-7]
res["corr_trim_last7"] = corr_block(a_trim, "net_flow_btc",
                                    ["next_ret", "next_abs_ret"])

# ---------------------------------------------------------------- 4. 分组检验
q75, q25 = a["net_flow_btc"].quantile([.75, .25])
grp_in = a[a["net_flow_btc"] >= q75]      # 大净流入日 (前 25%)
grp_out = a[a["net_flow_btc"] <= q25]     # 大净流出日 (后 25%)
grp_mid = a[(a["net_flow_btc"] > q25) & (a["net_flow_btc"] < q75)]

def group_test(g1, g2, col):
    x, y = g1[col].dropna(), g2[col].dropna()
    mw = stats.mannwhitneyu(x, y, alternative="two-sided")
    tt = stats.ttest_ind(x, y, equal_var=False)
    # Cohen's d (pooled sd)
    sp = np.sqrt(((len(x) - 1) * x.var(ddof=1) + (len(y) - 1) * y.var(ddof=1))
                 / (len(x) + len(y) - 2))
    return {"n1": int(len(x)), "n2": int(len(y)),
            "mean1": float(x.mean()), "mean2": float(y.mean()),
            "median1": float(x.median()), "median2": float(y.median()),
            "mw_p": float(mw.pvalue), "ttest_p": float(tt.pvalue),
            "cohens_d": float((x.mean() - y.mean()) / sp)}

res["groups"] = {
    "q25_btc": float(q25), "q75_btc": float(q75),
    "n_in": int(len(grp_in)), "n_out": int(len(grp_out)), "n_mid": int(len(grp_mid)),
    "vol_in_vs_out": group_test(grp_in, grp_out, "next_abs_ret"),
    "vol_in_vs_mid": group_test(grp_in, grp_mid, "next_abs_ret"),
    "ret_in_vs_out": group_test(grp_in, grp_out, "next_ret"),
}

# ---------------------------------------------------------------- 5. 回归
def ols_hac(frame, y, xs, lags=5):
    sub = frame[[y] + xs].dropna()
    X = sm.add_constant(sub[xs])
    m = sm.OLS(sub[y], X).fit(cov_type="HAC", cov_kwds={"maxlags": lags})
    return {"n": int(m.nobs), "r2": float(m.rsquared),
            "params": {k: float(v) for k, v in m.params.items()},
            "pvalues": {k: float(v) for k, v in m.pvalues.items()},
            "bse": {k: float(v) for k, v in m.bse.items()}}

a["nf_std"] = (a["net_flow_btc"] - a["net_flow_btc"].mean()) / a["net_flow_btc"].std()
a["nf_std_lag1"] = a["nf_std"].shift(1)
a["abs_ret"] = a["log_ret"].abs()
res["reg_next_ret"] = ols_hac(a, "next_ret", ["nf_std", "nf_std_lag1"])
res["reg_next_vol"] = ols_hac(a, "next_abs_ret", ["nf_std", "nf_std_lag1", "abs_ret"])

# ---------------------------------------------------------------- 6. 异常检测
ext = df[df["nf_z"].abs() >= 2.5].copy()
ext["day_ret_pct"] = (np.exp(ext["log_ret"]) - 1) * 100
ext["next_ret_pct"] = (np.exp(ext["next_ret"]) - 1) * 100
res["extremes"] = {
    "threshold_z": 2.5, "n_extreme": int(len(ext)),
    "days": [{"date": str(r.date.date()), "net_flow_btc": float(r.net_flow_btc),
              "z": float(r.nf_z), "price_usd": float(r.price_usd),
              "day_ret_pct": float(r.day_ret_pct) if pd.notna(r.day_ret_pct) else None,
              "next_ret_pct": float(r.next_ret_pct) if pd.notna(r.next_ret_pct) else None}
             for r in ext.itertuples()],
}

with open(ROOT / "analysis" / "results.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)

# ---------------------------------------------------------------- 7. 图表
BLUE, RED, GREY = "#1f6fb2", "#c0392b", "#7f8c8d"

# 图1: 净流入分布
fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
axes[0].hist(df["net_flow_btc"] / 1000, bins=60, color=BLUE, alpha=.85)
axes[0].axvline(0, color=RED, lw=1.2)
axes[0].set_xlabel("每日净流入 (千 BTC)  Daily Net Flow (k BTC)")
axes[0].set_ylabel("天数 Days")
axes[0].set_title("图1a BTC 交易所每日净流入分布\nDistribution of Daily BTC Exchange Net Flow")
axes[1].hist(df["net_flow_usd"] / 1e6, bins=60, color="#2e86ab", alpha=.85)
axes[1].axvline(0, color=RED, lw=1.2)
axes[1].set_xlabel("每日净流入 (百万美元)  Daily Net Flow (M USD)")
axes[1].set_ylabel("天数 Days")
axes[1].set_title("图1b 净流入分布 (USD 口径)\nDistribution of Daily Net Flow (USD)")
fig.tight_layout(); fig.savefig(FIG / "fig1_netflow_distribution.png", dpi=150); plt.close(fig)

# 图2: 价格与净流入叠加
fig, ax1 = plt.subplots(figsize=(12, 5))
ax1.plot(df["date"], df["price_usd"] / 1000, color="#222", lw=1.2, label="BTC 价格 (千美元)")
ax1.set_ylabel("BTC 价格 (千 USD)  Price (k USD)")
ax1.set_title("图2 BTC 价格与交易所每日净流入\nBTC Price and Daily Exchange Net Flow")
colors = np.where(df["net_flow_btc"] >= 0, RED, BLUE)
ax2 = ax1.twinx()
ax2.bar(df["date"], df["net_flow_btc"] / 1000, width=2.2, color=colors, alpha=.45)
ax2.set_ylabel("净流入 (千 BTC)  Net Flow (k BTC)")
ax2.axhline(0, color=GREY, lw=.8)
ax1.legend(loc="upper left")
fig.tight_layout(); fig.savefig(FIG / "fig2_price_netflow_overlay.png", dpi=150); plt.close(fig)

# 图3: 净流入 vs 次日收益 / 次日波动 (双面板散点)
fig, axes = plt.subplots(1, 2, figsize=(11, 4.4))
for ax, y, ylab, ttl in [
        (axes[0], "next_ret", "次日对数收益 Next-day Log Return",
         "图3a 净流入 vs 次日收益\nNet Flow vs Next-day Return"),
        (axes[1], "next_abs_ret", "次日 |对数收益| Next-day |Log Return|",
         "图3b 净流入 vs 次日波动率代理\nNet Flow vs Next-day Volatility Proxy")]:
    sub = a[["net_flow_btc", y]].dropna()
    ax.scatter(sub["net_flow_btc"] / 1000, sub[y], s=8, alpha=.35, color=BLUE)
    sl, ic, *_ = stats.linregress(sub["net_flow_btc"] / 1000, sub[y])
    xs = np.linspace(sub["net_flow_btc"].min() / 1000, sub["net_flow_btc"].max() / 1000, 50)
    ax.plot(xs, ic + sl * xs, color=RED, lw=1.4)
    ax.axvline(0, color=GREY, lw=.8); ax.axhline(0, color=GREY, lw=.8)
    ax.set_xlabel("当日净流入 (千 BTC) Net Flow (k BTC)")
    ax.set_ylabel(ylab); ax.set_title(ttl)
fig.tight_layout(); fig.savefig(FIG / "fig3_scatter_nextday.png", dpi=150); plt.close(fig)

# 图4: 分组次日波动率箱线图
fig, ax = plt.subplots(figsize=(8, 4.6))
data = [grp_out["next_abs_ret"].dropna() * 100,
        grp_mid["next_abs_ret"].dropna() * 100,
        grp_in["next_abs_ret"].dropna() * 100]
bp = ax.boxplot(data, patch_artist=True, showfliers=False,
                tick_labels=["大净流出日\nLarge Outflow", "中间组\nMiddle",
                             "大净流入日\nLarge Inflow"])
for patch, c in zip(bp["boxes"], [BLUE, GREY, RED]):
    patch.set_facecolor(c); patch.set_alpha(.55)
ax.set_ylabel("次日 |对数收益| (%)  Next-day |Log Return| (%)")
ax.set_title("图4 不同资金流分组的次日波动率分布\nNext-day Volatility by Net-Flow Group")
fig.tight_layout(); fig.savefig(FIG / "fig4_group_vol_boxplot.png", dpi=150); plt.close(fig)

# 图5: 净流入 Z-score 与极端日
fig, ax = plt.subplots(figsize=(12, 4.6))
ax.plot(df["date"], df["nf_z"], color=BLUE, lw=.9)
ax.axhline(2.5, color=RED, ls="--", lw=1); ax.axhline(-2.5, color=RED, ls="--", lw=1)
ax.axhline(0, color=GREY, lw=.8)
exd = df[df["nf_z"].abs() >= 2.5]
ax.scatter(exd["date"], exd["nf_z"], color=RED, s=26, zorder=5,
           label=f"极端日 |Z|≥2.5 (n={len(exd)})")
ax.set_ylabel("净流入 Z-score")
ax.set_title("图5 净流入 Z-score 与极端资金流日\nNet-Flow Z-score and Extreme Days")
ax.legend(loc="upper left")
fig.tight_layout(); fig.savefig(FIG / "fig5_zscore_extremes.png", dpi=150); plt.close(fig)

print("analysis done. n =", len(df), "| analysis sample =", len(a))
print(json.dumps({k: res[k] for k in ["corr_btc"]}, indent=1)[:1200])
