# BayLabor Guard（湾劳智核）v2.0

> **Hong Kong AI Agents Challenge (智賦香江 AI智能體應用大賽)** · Team **GHW** (`OC-SS-1139`)  
> 面向粤港澳大湾区的跨境用工合规与劳资争议「神经符号多智能体」平台（香港 Cap. 57 含 2025 取消强积金对冲 + 大湾区内地 5 城 + 本地 PII 隐私金库 + 标准 MCP Server）

## 目录结构（清晰区分 v1.0 个人开源基线与 v2.0 赛事全新研发增量）

```text
repo_v2/
├── src/
│   ├── arb/                    # [v1.0 既有个人开源基线] 内地 5 城确定性内核 & 519 条内地法条库
│   └── baylabor/               # [v2.0 本次赛事全新独立研发增量]
│       ├── schemas.py          # Pydantic v2 强类型数据契约与白盒审计 Trace
│       ├── policy_registry.py  # 香港 Cap.57/608 & 内地政策版本治理与过期预警
│       ├── privacy_vault.py    # 本地 PII 脱敏金库 (PDPO/PIPL) + 间接提示词注入防线
│       ├── hk_calc.py          # 香港 Cap.57 确定性精算核（2025.5.1 取消 MPF 对冲 + 2026.1.18「468」+ SMW 43.1）
│       ├── evidence_agent.py   # 多模态凭证抽取 + 跨文档矛盾审计 + HITL (pending → confirmed) 门禁
│       ├── guardrails.py       # 双层输出护栏 + Layer-2 语义蕴含二审（攻克 neg-12）+ Fail-Closed
│       ├── llm_router.py       # SCNet.AI / DeepSeek 分级模型路由 + 动态多轮对抗演练体
│       ├── orchestrator.py     # 6 阶段控制面/推理面分离编排 + 租户/版本隔离缓存
│       ├── mcp_server.py       # 标准化 MCP Server（对外暴露 4 大合规精算 Tools）
│       └── api.py              # FastAPI 异步生产网关 + SSE 流式演练 + 双视角商用控制台
├── data/
│   ├── hk_laws/cap57_cap608.json  # [v2.0 新增] 香港法定参数与权威法条核验库
│   ├── laws/ & city/              # [v1.0 继承] 内地 10 部 519 条法条 & 5 城口径
├── tests_v2/                   # v2.0 全量单元、安全、FastAPI 与 MCP 自动化测试
├── tests_v1/                   # v1.0 既有 368 条基线回归测试（确保零退化）
├── eval_v2/                    # 42 探针安全/隐私/注入/双法域准确性自动化评测引擎
└── 一键启动_BayLabor_v2.bat     # Windows 一键启动双视角商用 Web 控制台
```

## 快速启动与全量验证

```powershell
# 1. 运行 v2.0 + v1.0 全量单元测试（零退化校验）
.\.venv\Scripts\pytest.exe -v

# 2. 运行 42 探针安全、隐私与双法域准确性回归评测
.\.venv\Scripts\python.exe eval_v2\run_security_and_accuracy_eval.py

# 3. 启动 FastAPI 双视角商用控制台 (http://127.0.0.1:8000)
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m uvicorn baylabor.api:app --host 127.0.0.1 --port 8000

# 4. 启动独立 Stdio MCP Server（供外部 Agent 客户端直连）
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m baylabor.mcp_server
```
