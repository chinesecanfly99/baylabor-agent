# 小湾的工具与交付验收

2026 年 12 月 19 日 · 湾劳智核 Agent 独立版

扩展工具、专业对话、联网核对和权限现状见[新版使用指南](SERVICE_TOOLS.md)。下文记录第一版常用工具和选型依据。

## 从用户的目标开始

首页保留原来的提问框。回复下方最多推荐一项操作。点工具右上角的「⋯」可切换分组，当前表单会暂时收起。设置中的「工具与连接」按相同顺序排列，可以单独关闭本机的主动推荐。直接提出需求仍能打开对应工具。

| 分组 | 选好工作地后可以这样说 | 可以拿走什么 |
| --- | --- | --- |
| 核对情况 | 我在深圳工作一年，公司说给 N2，帮我看看 | 离职核对单 Word、缺什么资料、给 HR 的询问稿。N2 的含义需本人核实。 |
| 核对情况 | 查深圳违法解除案例，或查找仲裁机构 | 官方原文及查询状态、工作地办事入口。内地覆盖深圳、广州、北京、上海、杭州，香港独立展示。 |
| 准备材料 | 帮我整理证据 | 可编辑的 Word 证据目录和本机 CSV，按日期排序。每行可改来源和证明目的。 |
| 准备材料 | 帮我写仲裁申请书 | 从当前案卷带入已知情况。用户补充具体请求、金额依据、事实理由后生成 Word。香港使用调停准备单。均需本人核对，未向机构提交。 |
| 沟通跟进 | 帮我投递简历 | 带求职模板的邮件草稿、可带一个 PDF 的 EML 文件。可交给兼容的邮箱应用自行发送。 |
| 沟通跟进 | 跟进回复 | 粘贴回信，按内容给出下一步、待确认事项与回信建议，用户自选日期生成 ICS。 |

简历与选岗结果内可展开「核实岗位与雇主」，对照招聘、企业登记和工资统计，下载求职跟进表。香港另可查询政府职位，检索词留在浏览器。谈判演练可导出复盘记录。文书样例使用虚构材料，身份和住址请下载后线下补全。

## 分工和可信边界

| 职责 | 本版做法 |
| --- | --- |
| 感知交互 | 处理文字、语音转写和已选择上传的材料。交互模型优先生成追问和沟通稿，已知事实不应反复追问。 |
| 推理与规划 | 执行模型在允许的工具中选动作，处理工具错误并调整下一步。程序复核参数与结果。每轮至多 6 次模型请求、12 步，规划器模型预算 40 秒。 |
| 记忆 | 沿用分用户、分对话的案卷与可选长期偏好。切换工作地作废旧结果并清除当前工具草稿。临时目录、邮件附件和自定义地址不作为跨案记忆。 |
| 工具调度 | 只执行规定的动作，计算与文书按程序处理。选中一个工具建议不会触发发信或提交申请。查看执行记录可见来源、操作数及耗时。 |

两路可共用一个已配置模型，个人设置里可填写同一服务商的执行模型 ID。未接通模型时以规则或模板完成可用步骤。耗时字段按每次运行独立校验，流式与普通响应其余字段逐项比较。账号登录、邮件代发和模型配置分别授权。

## 工具选型与资料核验

筛选入口包括 [官方 MCP Registry](https://registry.modelcontextprotocol.io/)、[GitHub MCP](https://github.com/mcp/tavily-ai/tavily-mcp)、[Smithery](https://www.smithery.ai/servers/Tavily) 和 [Glama](https://glama.ai/mcp/servers)。下面的候选只作资料比对，未把它们安装进生产环境，也未对每个候选做代码审计。

| 功能 | 比对与取舍 |
| --- | --- |
| 法规与案例 | 比对 [chinese-law-mcp](https://github.com/lttxzmj/chinese-law-mcp)、[法信社区项目](https://github.com/Emnllawlab/faxin-mcp)、[北大法宝](https://mcp.pkulaw.com/) 和 [香港法例第三方接口](https://pipeworx.io/packs/hk-elegislation/)。本版优先用内部地区索引和官方来源，避免要求用户交出网站 Cookie。 |
| 内地与香港分域 | 内地参考[劳动合同法文本](https://www.gjxfj.gov.cn/2012-12/28/c_139960029.htm)、[最高人民法院案例](https://www.court.gov.cn/shenpan/xiangqing/364641.html)。香港参考[法例目录](https://data.gov.hk/en-data/dataset/hk-doj-hkel-list-of-legislation-current)、[雇佣条例](https://www.elegislation.gov.hk/hk/cap57)与[劳工处资料](https://www.labour.gov.hk/tc/legislat/content2.htm)。分别标记本地索引、仅标题、正文命中和未核实。只有不同站点的两类正文都含相关主题，才标明双来源命中。仍须核对生效时间、事实差异与管辖。 |
| 搜索 | 对照 [Brave](https://github.com/brave/brave-search-mcp-server)、[Exa](https://exa.ai/mcp) 和 [Firecrawl](https://github.com/mcp/firecrawl/firecrawl-mcp-server)。内建官方源先行，预留 [Tavily Search API](https://docs.tavily.com/documentation/api-reference/endpoint/search) 可选扩展。仅以预设地区和主题词查找允许域名，结果只作待核实的链接。 |
| 材料与文书 | 比对 [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR/blob/main/docs/version3.x/integrations/mcp_server.en.md)、[Docling](https://github.com/docling-project/docling-mcp)、[MarkItDown](https://github.com/microsoft/markitdown/blob/main/packages/markitdown-mcp/README.md)、[Office](https://github.com/famano/mcp-server-office) 和 [Excel](https://github.com/eschaq/excel-mcp-server)。使用本站限量提取、本机 CSV、内置 Word 生成器。参照[深圳官方表格说明](https://hrss.sz.gov.cn/ztfw/yshj/ldgx/content/post_13061251.html)和[香港调停入口](https://www.labour.gov.hk/tc/labour/content1_1.htm)，具体受理要求以当地机构为准。 |
| 邮件和日历 | 对照 [Gmail](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/send)、[Microsoft Graph](https://learn.microsoft.com/en-us/graph/api/user-sendmail)、[日历 MCP](https://github.com/Puhavik/apple-calendar-mcp)。默认只导出 EML 和 ICS。可选代理发送使用官方接口，未引入全邮箱 MCP 或后台常驻扫描。 |
| 岗位与投递 | 对照 [HireLayer](https://github.com/HireLayer/hirelayer-mcp) 与 [Playwright MCP](https://github.com/microsoft/playwright-mcp)。采用[政府职位开放数据](https://data.gov.hk/tc-data/dataset/hk-csb-csb-gov-vacancies/resource/18489da8-4a66-4e8c-8b3c-5a5d0758cf25)、[就业在线](https://www.jobonline.cn/)和[国家统计局](https://www.stats.gov.cn/sj/zxfb/202605/t20260515_1963707.html)等入口。未授权自动登录网站或批量投递。 |
| 语音、论坛与评测 | 对照 [voice-mcp](https://github.com/swiftkimani/voice-mcp)、[Discourse MCP](https://github.com/discourse/discourse-mcp)、[Promptfoo](https://github.com/promptfoo/promptfoo)。留用原有语音、论坛和离线回归，不把私密案卷作为公开训练样本。 |

## 配置与权限

- 配置示例中的密钥留空。个人模型只在用户主动连接后验证。站点可用 `BAYLABOR_EXECUTION_MODEL` 指定执行模型，空值沿用原模型。未配置的登录、代发邮箱、联网扩展都保持关闭。
- 内置 MCP 直接在服务进程内通信。公开目录服务还可以通过 `python -m baylabor.worker_mcp` 用 stdio 启动，只有 local_sources 和 office_directory，参数使用地区、城市和主题枚举。文件服务 `python -m baylabor.deliverable_mcp` 仅接受证据行或日历日期等结构化数据，只建议在可信本机运行。MCP 超时可切换到本地同一生成器，响应头 X-BayLabor-Builder 标明路径。邮件不会自动重试。
- 本机最多选 50 份材料，每份最大 5 MB。默认在浏览器按文件名与 TXT 前段整理，按内容去重。勾选后才会上传所选 PDF、DOCX、图片至本站提取正文。提取失败仅按文件名整理。生成 Word 时需把目录文字发送至本站。导出的 CSV 对公式起始符作转义。请核对日期、来源和证明目的。
- 在「设置 → 工具与连接 → 添加 MCP 服务」可暂存至多 8 个不含密钥的 HTTPS /mcp 地址，刷新即清除。默认无外部许可。运营者核验后，在静态构建和 API 两端配置一致的 `BAYLABOR_MCP_PUBLIC_DIRECTORIES`，以逗号分隔精确地址。用户再次确认后，浏览器只用匿名 JSON 进行 initialize、notifications/initialized、tools/list。禁用凭据、跳转和 tools/call，限制 5 秒、128 KiB 及 30 个名称。外部站点能看到网络地址，须支持 CORS。目录可读不代表已获执行权限。
- 扩展搜索需配置 `BAYLABOR_WEB_SEARCH=tavily` 和 `BAYLABOR_TAVILY_API_KEY`，再由用户主动勾选，可能消耗服务额度。默认不调用。官方网页正文仅用于程序匹配，外部搜索条目不进入模型指令。
- 代发需设置 `BAYLABOR_PUBLIC_URL` 为目标站点的 HTTPS 源、`BAYLABOR_MAIL_PROVIDERS=gmail,outlook`，以及对应的 `BAYLABOR_GMAIL_CLIENT_ID`、`BAYLABOR_GMAIL_CLIENT_SECRET` 或 Outlook 同名变量。注册回调路径为 `/api/v3/worker/desk/mail/callback/gmail` 或 `/api/v3/worker/desk/mail/callback/outlook`。不要在日志中保留 OAuth 查询参数。使用 PKCE 与状态校验，授权绑定当前用户、案卷和标签页，单进程内存保存，最长 30 分钟，不自动刷新。
- 仅预览不发信。收件人、主题、正文和附件经确认后凭 120 秒有效的一次性票据发送。附件限 3 MB 的 PDF，仅检查类型和文件头，未做病毒扫描。读取回信须另行授权，邮箱平台授予的读取范围可能更广。站内仅在当前案卷页面前台每分钟轮询最近发送线程或主题标识，并按发件地址过滤。不会自动回应，也不保证送达。未授权时手动粘贴，QQ、163 和企业邮箱等可用邮件草稿或系统邮箱。
- 对照 [MCP 安全实践](https://modelcontextprotocol.io/specification/latest/basic/security_best_practices)评估数据外发、权限范围和重定向。项目固定 [mcp 2.3.0](https://pypi.org/project/mcp/2.3.0/) 与 mcp-types 2.3.0，核对了[相关公告](https://github.com/advisories/GHSA-rwrf-2pqf-9j8j)。检查 43 个直接锁定版本的 PyPI 漏洞记录，查询时未返回未撤回的已知条目。pip check 通过。本轮未新增第三方依赖。此范围不含全部传递依赖或第三方服务端审计。

## 验收范围与实测数据

本地使用隔离临时案卷和虚构数据，未在本轮调用真实大模型，未调用 GPT 训练、购买服务、发信或递交申请。

| 项目 | 验收结果 |
| --- | --- |
| 自动化 | pytest 546 项通过。另有页面回归 81 项通过，Agent 多轮与三语 7 组通过。两种返回格式除本次耗时外逐项相同。 |
| 移动端与桌面端 | Edge 无头浏览器，320×844 和 390×844 触摸模拟，1440×950 桌面。测试分类切换、授权拦截、证据去重与编辑、上传上限、区域隔离、文书、附件草稿和日历下载。未使用真机、微信内置浏览器或真实麦克风。 |
| 真实本机运行 | MCP 客户端与服务、Word 和 CSV、EML、ICS。用 Microsoft Word 打开虚构目录、申请书、核对单及 50 条多页目录，导出 PDF 检查排版。 |
| 模拟 | 两路模型选择与过期、Tavily 过滤、第三方 MCP 目录、OAuth 与邮件服务、回信和重复确认、语音输入与停顿。未验证实际运营账号和真实模型响应质量。 |

下表是开发机 TestClient 计时。中位数包含首次，未计公网往返、浏览器渲染、模型生成或批量文件文字识别。

| 任务 | 次数 | 首次 | 中位数 |
| --- | ---: | ---: | ---: |
| 本地主题索引 | 12 | 26.1 ms | 2.55 ms |
| 工资问题规则回复 | 12 | 54.6 ms | 3.35 ms |
| 本地 MCP 生成日历 | 12 | 5.1 ms | 4.1 ms |
| 4 条证据生成 Word | 5 | 39.9 ms | 32.0 ms |
| 50 条证据生成 Word | 3 | 92.4 ms | 88.9 ms |

开发机实际访问官方来源，末轮深圳首次 4.41 秒，香港 4.53 秒，复查缓存分别 4.9 和 6.2 毫秒。两地均有不同站点正文命中，但动态源过期或不可用，深圳有一条法规页未核实。此前一轮内地全部页面超时。模拟慢源约 4.50 秒后标明未核实。双来源命中缓存 90 秒，单类命中 15 秒，整组未命中 5 秒。香港政府职位接口当时返回 56 条，繁中首次 2.20 秒、英文首次 3.77 秒，缓存 10 分钟，过期职位再次过滤。数据随时变化。

在独立测试环境运行 `python -m pytest -q`、`python tests_v3/check_case_switching.py`、`python tests_v3/check_agent.py`。分别设置 `DESK_WIDTH` 为 320、390、1440 后运行 `python tests_v3/check_desk.py`。用 `DESK_EXAMPLES` 指定已创建的本机目录可保留合成样例。测试须使用隔离的数据库，浏览器需 Playwright 与 Edge 或 Chromium。
