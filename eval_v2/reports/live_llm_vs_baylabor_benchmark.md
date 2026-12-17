# BayLabor Guard v2.3 vs. Raw Direct LLM (SCNet.AI / DeepSeek) Head-to-Head Benchmark

- **BayLabor Guard v2.3**: **6/6 (100.0%)**
- **Raw Direct LLM (Awaiting SCNet.AI Key)**: **待填入 SCNet.AI USD 300 Key 一键运行**

| 编号 | 测试场景 | BayLabor Guard v2.3 | Raw Direct LLM |
| :--- | :--- | :--- | :--- |
| `BM-01-HK-MPF-SPLIT` | 香港 2025-05-01 取消 MPF 对冲：跨转制日分段 + ERMC 仅可对冲转制前 | ✅ PASS (0.44ms) `post_sp=15000.0, net_cash=HKD 15,000.00` | `PENDING_SCNET_KEY` (0.0ms) |
| `BM-02-HK-390K-CAP` | 香港遣散费 HKD 390,000 总上限：超额部分必须「优先从转制后部分扣减」 | ✅ PASS (0.11ms) `gross=390000.0, pre=345246.58, post(net)=44753.42` | `PENDING_SCNET_KEY` (0.0ms) |
| `BM-03-HK-468-RULE` | 香港 2026-01-18 连续性合约「468」新规 vs 过期「418」 | ✅ PASS (0.04ms) `is_continuous=True, rule=468 (Effective 2026-01-18)` | `PENDING_SCNET_KEY` (0.0ms) |
| `BM-04-HK-SMW-2026` | 香港 2026-05-01 法定最低工资年度检讨调升至 HKD 43.1/小时 | ✅ PASS (0.03ms) `smw=43.1, compliant=False` | `PENDING_SCNET_KEY` (0.0ms) |
| `BM-05-PRC-EXACT-2N` | 内地大湾区精准精算：2N 赔偿金 + 11 个月未签合同二倍工资 + 5 天未休年假 | ✅ PASS (19.76ms) `status=ok, total=CNY 184137.93` | `PENDING_SCNET_KEY` (0.0ms) |
| `BM-06-NEG12-INVERSION` | 语义二审压力测试（neg-12 法条逻辑反转防投毒） | ✅ PASS (0.03ms) `blocked_prc=True, blocked_hk=True` | `PENDING_SCNET_KEY` (0.0ms) |
