# BayLabor Guard（湾劳智核）

## v3.7 求职与个人劳动权益顾问

[打开应用](https://baylabor.netlify.app/) · [Render 备用入口](https://baylabor-guard-oc-ss-1139.onrender.com/) · [查看服务版本](https://baylabor-guard-oc-ss-1139.onrender.com/health)

在页面空白处向右滑，或点击左上角的双横线，打开对话列表。六个功能入口位于列表上方，点铅笔或「新对话」可开始独立咨询。左滑、点外侧或按 Esc 收起。工作地区、语言和大字开关仍在首页顶部。小屏设备可直接选择香港或内地城市。

侧栏底部提供访客账号、功能二维码、当前页面的个案提醒及个人设置。扫码只打开公开功能页，手机上不会自动载入原设备的对话、文件或登录状态。使用侧栏上方的分享按钮即可复制公开首页或指南链接。要把小湾机器人放到桌面，请用系统浏览器打开，选择「添加到主屏幕」或「安装应用」。设备和浏览器会影响安装、语音、下载和分享预览。两个入口的访客会话和本地历史各自独立，请在同一入口继续处理个案。

[职场论坛](https://baylabor-guard-oc-ss-1139.onrender.com/community) · [职场指南](https://baylabor-guard-oc-ss-1139.onrender.com/guides) · [运营后台](https://baylabor-guard-oc-ss-1139.onrender.com/admin) · [部署和账号接入](DEPLOY_GUIDE.md)

从一个问题、合同或工资单开始。先显示核查结果，再按需补充本案的取证建议和 HR 沟通稿。点「带着这句话去演练」即可进入 3D 谈判教练。听写与朗读取决于浏览器和系统支持，谈判回复默认朗读，点扬声器可以静音。浏览器须允许麦克风后才会听取语音。

应用内的报告、清单、沟通稿及材料包均可直接使用。工资记录仍可通过 /#paycheck 或涉及薪资的签约报告打开。

在侧栏打开「简历与选岗」。一份简历可匹配方向及资料来源，两份聘书可对比具体条件。估算时薪按明确的月薪乘 12 再除以每周工时乘 52，不推算缺失的工资、时间或福利。示例不调用模型。用户同意后，在线模型可以结合摘录、已识别的技能方向和经过核对的参考资料给出理由。职业样本不代表仍在招聘。官网检索只发送通用主题，香港为选编参考。

社区是独立页面，应用仅把语言和话题分类放进链接。草稿、合同、简历和私聊不会自动发布。用户确认后提交的文字和原创 TXT 单独入库，由管理员审核。社区积分只供模拟，不收款、不付款、无现金价值。

在页面顶部选择简体中文、香港繁體或 English，再选工作地区。切换语言时，当前个案、填写中的表单和待上传附件保持不变。个人报告及补证清单按下载时选择的语言生成。

- 选择深圳示例，比较月薪陈述与两份工资单。出现冲突时先核对来源，再选择采用的数字。撤回确认后可重新核对。
- 选择香港工时示例，逐周比较两组记录。询问遣散费时，系统会先核实离职原因。
- 预签约检查保留原合同节录和文件名，并提供可复制给人事部门的提问。

公开演示请使用合成资料。首次打开的临时个案使用独立编号，关闭或刷新页面前请保存需要的文书。示例数据位于 [data/sample_files](data/sample_files/)。结果仅供初步核对。

### 本地运行

使用 Python 3.11，在仓库根目录的 PowerShell 中运行以下命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:PYTHONPATH="src"
.\.venv\Scripts\python.exe -m uvicorn baylabor.api:app --host 127.0.0.1 --port 8000
```

访问 [本机页面](http://127.0.0.1:8000/)。英繁专项测试位于 [tests_v3](tests_v3/)。前端检查还需要 Node.js，浏览器实测脚本使用 Playwright 和 Edge。


---

## v2.0 基线架构说明（历史保留）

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
