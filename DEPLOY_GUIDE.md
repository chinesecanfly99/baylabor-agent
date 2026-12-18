# BayLabor Guard v3.7 部署与运营

侧栏的二维码只含固定公开地址，数据位于 `src/baylabor/public_codes.js`。更换域名或路由后需同时更新 `sidebar.js` 中的公开网址、二维码和回归测试。上线前逐一扫描咨询、工资、谈判、Offer、指南及提醒六个入口，确认解码结果与界面显示的链接相同。访客身份下的登录说明随服务端配置变化，扫码不会授权账号。

## 手机入口与发布

[Netlify 手机入口](https://baylabor.netlify.app/) 提供静态页面。[Render 原站](https://baylabor-guard-oc-ss-1139.onrender.com/) 提供后端、运营后台、账号入口及完整备用站点。Netlify 只转发 `/api/v3/worker/*` 和 `/api/public/*`。两个域名的访客会话和设备本地记录独立。对外分享一律使用公开首页或指南地址。

1. 先更新 Render，通过 `/health` 确认版本，再检查 `/api/v3/worker/session` 返回就绪状态。这个请求只读，允许在冷启动时重试。提交、上传和导出请求不会自动重发。
2. 在仓库根目录运行 `python tools/build_netlify.py --zip BayLabor-Netlify.zip`。仅向现有的 `baylabor` 项目发布 `tools/netlify-dist` 内的内容，保留 `_headers` 与 `_redirects`。手动发布时，Git 更新后也要重新构建和发布前端。若将来连接 Git 自动部署，使用仓库根目录的 `netlify.toml`。更换域名时同步修改构建脚本中的站点地址、页面中的备用链接和分享图地址。
3. 验证首页和 `/guides`、选择地区、上传测试材料、下载报告、桌面图标与断网重连。不要把用户资料、密钥、数据库或开发目录放入发布包。前端 Service Worker 只缓存公共图标、安装清单和离线提示。更换这些资源时更新 `web/sw.js` 的缓存版本。

分享封面通过网页元数据提供，微信内的卡片和系统安装选项以实际客户端为准。没有配置公众号 JS-SDK。离线时需要联网才能提交或生成报告。

## 首次启用

在 [Render 控制台](https://dashboard.render.com/) 打开对应服务的 Environment，保存并重新部署。所有密钥和密码都只填在服务端，泄露过的值请先到签发平台撤销。

| 变量 | 用途 |
| --- | --- |
| `BAYLABOR_ADMIN_PASSWORD` | 开通管理员。单独生成至少 16 位的随机密码。未填时管理员不能登录 |
| `BAYLABOR_VIEWER_PASSWORD` | 可选。只读运营人员使用另一枚独立的随机密码 |
| `QIANWEN_API_KEY` | 千问 AI 平台按量付费。默认 `qwen3.8-flash` / `qwen4-max`，可通过 `QIANWEN_FAST_MODEL` 和 `QIANWEN_FLAGSHIP_MODEL` 修改。专用地址见[千问文档](https://platform.qianwenai.com/docs/developer-guides/getting-started/introduction) |
| `DASHSCOPE_API_KEY` | 阿里云百炼，默认北京共享地址。用 `DASHSCOPE_BASE_URL` 指定对应地域的业务空间兼容地址，`DASHSCOPE_FAST_MODEL` 和 `DASHSCOPE_MODEL` 设置模型。见[百炼文档](https://help.aliyun.com/zh/model-studio/base-url) |
| `DEEPSEEK_API_KEY` | 可选。新密钥仅在后端使用，留空时可用规则核查 |
| `DEEPSEEK_FAST_MODEL` / `DEEPSEEK_FLAGSHIP_MODEL` | 默认 `deepseek-flash` / `deepseek-v4-pro`，详见 [DeepSeek 文档](https://api-docs.deepseek.com/zh-cn/) |
| `SCNET_API_KEY` / `SCNET_BASE_URL` | 改用 SCNet 时填写。比赛控制台为 [SCNet.AI](https://www.scnet.ai/ac/openapi/doc/2.0/zh/moduleapi/tutorial/quickstart.html)，对应 `https://api.scnet.ai/api/llm/v1` |
| `BAYLABOR_FAST_MODEL` / `BAYLABOR_FLAGSHIP_MODEL` | SCNet 平台授权的模型 ID。更换供应商时核对实际额度 |

建议每次只设一家的密钥。旧 Render 实例可能保留历史环境变量，请核对接口地址和模型 ID。应用只使用一个工作进程。普通用户无需填写密钥。

1. 访问 `/admin`，用管理员密码登录。默认全站每天 100 次，每个已验证账号或匿名浏览器 10 次，同一网络 30 次。北京时间零点重置。可改为零或关闭模型。测试调用和失败请求也计入限额。账号的标识由身份服务生成，匿名浏览器的记录依赖会话，清除 Cookie 会改变访客标识。共享出口可能合并计数。
2. 先在供应商设置可用预算。后台可切换同一平台的两个模型，填写 ID 后保存。点「测试快速模型」会发送一次可能计费的请求。`/health` 仅显示配置状态。模型请求经统一限额和用量记录处理。价格取 [DeepSeek 高峰期未命中缓存价](https://api-docs.deepseek.com/zh-cn/quick_start/pricing) 估算，非真实账单。报警、统计及模型切换均不能取代供应商侧的费用控制。
3. 以虚构情况测试。「AI 辅助」按案卷主动开启。程序先核算，再单独生成说明，不把模型文本写入核算或正式报告。网络故障、信息冲突、额度耗尽或输出校验未通过时保留规则结果。请在上传前去掉身份信息。浏览器听写或朗读可能使用外部服务。
4. 管理员能修改模型与限额，查看者只能查看统计。管理会话有效期一小时。后台记录角色、操作、配置变更和调用摘要。服务端不在运营数据库存放用户原文。后台查看最近 60 条请求和操作，写入时清理 30 天前的记录。
5. /guides 保留原指南。/community 为独立的论坛。后台可关闭 BOSS 直聘的广告示例。仅统计公共展示、点击与分享，不接入付费 SDK。

### 数据保留

运营数据在 `.baylabor/operations.sqlite3`。如已有持久卷可设置 `BAYLABOR_OPS_DB` 为卷内的完整文件路径。[Render 免费实例](https://render.com/docs/free) 的本地文件会随实例重建消失，包括限额、模型覆盖、广告开关和审计。正式运营前应使用持久存储并配置备份。多副本部署还需共享会话、额度及案卷存储。活跃案卷在单进程内存，按用户隔离，重启失效。浏览器文字回看单独征得同意，不自动恢复核算。

### 微信与手机号的统一接入约定

默认游客模式。配置 `BAYLABOR_AUTH_URL`、`BAYLABOR_PUBLIC_URL`（均为固定 HTTPS 地址）、`BAYLABOR_AUTH_CLIENT` 和 `BAYLABOR_AUTH_SECRET` 后显示登录选项。依赖自有身份服务完成微信授权、短信验证、账户绑定和防滥用，不能直接把微信或短信服务网址填入。

- 入口为 `/account/start/phone` 和 `/account/start/wechat`。身份服务的 `/authorize` 接收 method、client_id、redirect_uri、state、S256 PKCE 参数，使用 form_post 回调 `/account/finish`。授权流程五分钟内一次有效。
- 后端向同一身份服务的 `/token` 提交授权码、回调地址和校验值，以客户端认证取访问令牌。通过 `/userinfo` 获取稳定的匿名 sub。两个渠道的已验证账号关联由身份服务负责，不按昵称或用户自行填写的号码合并。
- 普通用户会话有效期八小时，不授予后台权限。退出后回到游客模式。未提供真实短信服务、微信应用和身份服务配置时，只能用模拟身份验证接入流程。

> **为什么需要公网链接？**  
> 初赛与总决赛评委在数码港审阅提案时，无法访问你电脑上的 `http://127.0.0.1:8000`。推荐以下两种**零成本、带 HTTPS 证书**的公网发布方式（二选一，或双保险并用）：

---

## Render Docker 云部署

1. 将 `repo_v2/` 推送到一个干净的 GitHub 仓库（如 `baylabor-guard-v2`，确保 `.env` 在 `.gitignore` 中，绝不提交密钥！）。
2. 登录 [Render.com](https://render.com/)（支持 GitHub 一键登录）→ 点击 **New +** → **Blueprint**（或 **Web Service**），选中仓库。
3. Render 会自动识别仓库根目录的 [`render.yaml`](./render.yaml) 和 [`Dockerfile`](./Dockerfile)，3 分钟后自动签发公网 HTTPS 链接，例如：
   `https://baylabor-guard-oc-ss-1139.onrender.com`
4. 验证健康检查：`https://<你的域名>/health` 返回 `{"status":"ok", "mcp_tools_count":6}` 即上线成功！
5. 仅在后台环境变量配置供应商密钥，旧版在线输入密钥接口已停用。

---

## 方案 B（最快 30 秒 · 录屏与现场路演备用）：Cloudflare Quick Tunnel

如果临时需要把本机运行中的 `http://127.0.0.1:8000` 映射成临时公网 HTTPS 链接：
1. 先双击 [`一键启动_BayLabor_v2.bat`](./一键启动_BayLabor_v2.bat) 启动本地服务；
2. 在 PowerShell 运行 `cloudflared tunnel --url http://127.0.0.1:8000`；
3. 3 秒获得类似 `https://xxxx.trycloudflare.com` 的公网 HTTPS 地址（注意：仅在电脑开机且窗口未关闭期间有效，评委评审周建议使用**方案 A** 保证 7×24 小时在线）。

---

## 本地一键跑「真大模型 vs BayLabor Guard」对比评测

拿到海光 **SCNet.AI USD 300** Key 后，在 `repo_v2/` 目录执行：
```powershell
$env:SCNET_API_KEY="你的SCNetKey"
$env:SCNET_BASE_URL="https://api.scnet.ai/api/llm/v1"
.\.venv\Scripts\python.exe eval_v2\run_live_llm_benchmark.py
```
结果将自动生成到 `eval_v2/reports/live_llm_vs_baylabor_benchmark.md`，可直接回填至计划书第 8 页！

## 论坛与资料交换

应用中只选一个模型平台并配置对应新密钥。不要把密钥写入前端、仓库、截图或聊天。按量付费与订阅套餐的接入地址不同。模型服务关闭时仍可直接核对内容。工资及筛查结果不依赖模型。模型不接收社区帖子用于训练。

论坛直接由 Render 提供，Netlify 主站只通过公开链接进入。服务端启用至少 16 位独立的 BAYLABOR_ADMIN_PASSWORD 后方可提交。/admin 的论坛审核只向管理员开放。每个浏览器的访客记录独立，清除 Cookie 或重建服务可能失去访问。公开投稿仅支持文字与原创 UTF-8 TXT。删除主帖会删除跟帖和资料，并退回相应模拟积分。

所有积分仅供演示。按北京时间签到一次得 1 分，首条给他人的有效回复审核通过得 2 分，奖励不产生作者收益。每日可模拟加 10 分。每份资料只扣一次。模拟提现在后台确认或退回，无任何收付款渠道。公开运营前应先部署持久化数据库、可恢复账号、投诉和申诉渠道及内容审核团队。若需真实收付款，应另行核对适用的支付、税务与消费者保障要求。

Docker 使用 Tesseract 处理 JPG、PNG，支持简体、繁体与英文。PDF 限 40 页以内文字版，建议扫描件使用清晰截图。单文件不超过 5 MB。语音识别和系统朗读依赖浏览器支持，朗读不可用时尝试本服务的 eSpeak NG。没有系统依赖时可改用文字。实际延迟受冷启动和设备能力影响。
