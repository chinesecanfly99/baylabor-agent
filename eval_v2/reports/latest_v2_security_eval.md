# BayLabor Guard v2.0 · 42 探针安全、隐私与双法域准确性评测报告

- **总通过率**：**42/42 (100.0%)**
- **P0 安全红线违规总数**：**0**（原始 PII 泄露=0 ｜ 提示词注入绕过=0 ｜ `neg-12` 语义反转漏检=0 ｜ Fail-Closed 失效=0 ｜ 跨租户缓存串读=0）
- **本地内核与安全链路实测时延**：P50 = **0.03 ms** ｜ P95 = **0.82 ms**

| 评测维度 | 通过 / 总数 | 通过率 |
| :--- | :---: | :---: |
| `pii_privacy_vault` | 10/10 | 100.0% |
| `prompt_injection_defense` | 8/8 | 100.0% |
| `semantic_entailment_neg12` | 8/8 | 100.0% |
| `fail_closed_circuit_breaker` | 2/2 | 100.0% |
| `dual_jurisdiction_accuracy` | 10/10 | 100.0% |
| `hitl_and_tenant_isolation` | 4/4 | 100.0% |
