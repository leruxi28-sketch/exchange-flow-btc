-- ============================================================================
-- Dune 版提取查询: USDT 口径的交易所每日净流入 (Ethereum)
-- Exchange USDT daily net inflow on Ethereum (Dune SQL / Trino)
--
-- 这是本项目的另一条可复现路径: 主分析使用 Coin Metrics 的 BTC 原生口径
-- (FlowInExNtv / FlowOutExNtv); 本查询在 Dune 上用 ERC-20 转账事件 +
-- 地址标签, 计算 USDT 在交易所地址上的每日流入 / 流出 / 净流入,
-- 方法口径与主分析一致 (净流入 = 流入 − 流出, 按天聚合)。
--
-- 使用方法: 在 dune.com 新建 Query, 粘贴本文件内容运行。
-- 免费版注意: evt_Transfer 表数据量大, 已用 block_time 窗口 + 合约地址过滤
-- 控制扫描量; 如超时, 可缩短时间窗分段跑。
--
-- 口径说明:
--   * USDT 合约 (Ethereum): 0xdAC17F958D2ee523a2206206994597C13D831ec7
--     USDT 精度 6 位, 金额需除以 1e6
--   * 交易所地址: 用 Dune 的 labels.addresses 标签表筛选
--     (type = 'cex' 的地址集合)。不同标签版本覆盖范围不同,
--     结果会与 Coin Metrics 口径存在差异, 属正常现象, 报告中已注明。
--   * "流入交易所" = to 命中交易所地址; "流出交易所" = from 命中。
--     注意 evt_Transfer 中 "from" / "to" 是保留字, 必须加双引号。
-- ============================================================================

WITH cex AS (
    -- 交易所地址集合 (Dune 标签表; 若你的 Dune 版本标签字段不同,
    -- 可改用 dex/cex 专用标签表, 或替换为手写已知地址清单)
    SELECT address
    FROM labels.addresses
    WHERE type = 'cex'
      AND blockchain = 'ethereum'
),
flows AS (
    SELECT
        date_trunc('day', evt_block_time)                AS day,
        CAST(value AS DOUBLE) / 1e6                      AS amount_usdt,
        ("to"   IN (SELECT address FROM cex))           AS is_inflow,
        ("from" IN (SELECT address FROM cex))           AS is_outflow
    FROM erc20_ethereum.evt_Transfer
    WHERE contract_address = 0xdAC17F958D2ee523a2206206994597C13D831ec7  -- USDT
      AND evt_block_time >= TIMESTAMP '2024-01-01'
      AND evt_block_time <  now()
      AND ("to" IN (SELECT address FROM cex)
           OR "from" IN (SELECT address FROM cex))
)
SELECT
    day,
    SUM(CASE WHEN is_inflow  THEN amount_usdt ELSE 0 END)  AS inflow_usdt,
    SUM(CASE WHEN is_outflow THEN amount_usdt ELSE 0 END)  AS outflow_usdt,
    SUM(CASE WHEN is_inflow  THEN amount_usdt ELSE 0 END)
      - SUM(CASE WHEN is_outflow THEN amount_usdt ELSE 0 END) AS net_inflow_usdt,
    COUNT(*)                                               AS n_transfers
FROM flows
GROUP BY 1
ORDER BY 1;

-- 后续分析 (在 Dune 外或另开查询): 将上面结果与 BTC 日线价格按日期对齐后,
-- 即可复现主分析中的相关 / 分组 / 回归流程:
--   次日收益       = ln(P_{t+1} / P_t)
--   次日波动率代理 = |次日对数收益|
-- 注意: USDT 净流入与 BTC 原生净流入是相关但不同的指标, 结论不可直接混用。
