# 湾劳智核 Agent 发布说明

## 独立环境

- 仅使用 [chinesecanfly99/baylabor-agent](https://github.com/chinesecanfly99/baylabor-agent) 的 main 分支。Render Web Service 和 Netlify 项目均为 baylabor-agent。
- [Render 后端及备用入口](https://baylabor-agent.onrender.com/) 使用仓库根目录的 Dockerfile，健康检查为 /health。使用独立容器、本机临时数据库 /app/.baylabor/agent.sqlite3 和独立签名，不挂接其他实例、环境组、卷或身份服务。render.yaml 仅供新建时参考，已有服务无需再创建一份。
- [Netlify 入口](https://baylabor-agent.netlify.app/) 使用 tools/build_followup.py 组装站点与独立函数，仅 public/ 里的 15 个文件作为静态资源。首页、指南和安装资源使用静态文件，论坛和公开及用户 API 转发到 Agent 后端。不同域名的浏览器会话、缓存和本机保存的材料彼此独立。
- 此版本使用个人密钥，默认输入栏留空。不复制其他站点的密钥、环境变量或论坛数据。管理员、查看者和第三方登录默认未配置。
- [Render 免费实例说明](https://render.com/docs/free) 介绍了冷启动、工作区共享免费用量和临时文件限制。实例休眠、重启或重新部署时，临时数据库、会话和上传后的工作状态可能丢失。若需要可靠持久化，请另外规划本项目专用的持久存储。

## 发布与验收

1. 在独立副本运行 Python 测试及浏览器检查，参见 [README](README.md)。确认 git remote 仅指向新仓库。
2. 发布后端。检查 /health 返回 BayLabor Agent，/api/v3/worker/session 仅包含 ready、model 和 auth 三个标志，未配置站点密钥时 model 为 false。
3. 执行 `python tools/build_followup.py --dest work/site` 到全新空目录。将生成项目作为 Netlify 构建根目录发布，包含 functions、lib、包清单和 public 子目录。单独发布纯静态资源会丢失后台任务。仅将生成目录发布到 Netlify 项目 51131ece-12fa-48b6-82d5-a7cb3a8b7449。检查 _redirects、_headers、备用入口和二维码。手动发布后，每次前端更新都需要重新构建发布。
4. 匿名打开前台和备用站，检查 API Key 空白、登录隔离、论坛入口及签约材料示例。只使用合成资料验证。模型接入需要使用者在页面主动填写个人密钥。

## 可选的消费者登录

默认是访客模式。账号、AI 模型和管理员权限相互独立。只在新版 Render 服务管理私密参数，前端不保存服务凭据。Netlify 把 /account/* 转发给同一项目的 Render 服务。用正式入口完成整条登录流程，备用域名不会共享登录 Cookie。

### 配置

- 将 BAYLABOR_PUBLIC_URL 设为 https://baylabor-agent.netlify.app，BAYLABOR_AUTH_SECRET 设为仅本项目使用、至少 32 个字符的高强度随机值。更换它会改变账号的内部标识。
- BAYLABOR_LOGIN_METHODS 是明确允许的通道，以英文逗号隔开。可选 google、wechat、phone、whatsapp。仅在提供对应参数后开放。没有这些配置时，保持旧认证代理的 AUTH_URL 和 AUTH_CLIENT 为空。若另行配置完整的旧代理且未指定新通道，仍可使用原有代理登录方式。
- Google 网站客户端使用 BAYLABOR_GOOGLE_CLIENT_ID 和 BAYLABOR_GOOGLE_CLIENT_SECRET。登记精确回调 https://baylabor-agent.netlify.app/account/callback/google 。仅申请 openid，服务器用 Google 公钥验证 ID token、受众、签发方、时效和 nonce。参见 [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect)。
- 微信使用已获准微信登录的网站应用，设置 BAYLABOR_WECHAT_APP_ID 和 BAYLABOR_WECHAT_APP_SECRET。登记域名 baylabor-agent.netlify.app，实际回调 https://baylabor-agent.netlify.app/account/callback/wechat 。当前支持网站扫码，未配置公众号网页授权。参见[腾讯云微信开放平台配置](https://cloud.tencent.com/document/api/876/129350)。
- 短信和 WhatsApp 使用 [Twilio Verify](https://www.twilio.com/docs/verify/api/verification)，设置 BAYLABOR_TWILIO_ACCOUNT_SID、BAYLABOR_TWILIO_AUTH_TOKEN 和 BAYLABOR_TWILIO_VERIFY_SID。验证码发送可能计费。先在供应商端核对目标地区、发送者、限额和防滥用设置。香港 +852 可选择短信或 WhatsApp，同一验证通过的号码对应同一账号。WhatsApp 需要[配置自己的发送者](https://www.twilio.com/docs/verify/whatsapp/byo)。内地 +86 只支持短信，完成[服务商要求的审核](https://help.twilio.com/articles/17024185400859-Use-Case-Vetting-for-Verify-Messages-to-China)后另设 BAYLABOR_VERIFY_CN_SMS=1。
- 授权与验证码请求有效期最多 5 分钟。验证码单次流程最多检查 5 次。同一号码 60 秒内最多发 1 次，每小时最多 3 次。单来源和整个实例也设置了上限。Netlify 代理后的来源可能共享限额。启用前应配置供应商端限额和费用提醒。
- 每个登录会话最多 8 小时。验证码、授权流程、限流和会话状态面向当前单进程部署，实例重启会重置这些状态。多实例前需要改为共享存储。不会自动合并 Google、微信和手机号身份。登录不会同步浏览器中的案卷。退出前可在个人设置的隐私页中清除本机记录。
- 勿记录回调查询串、验证码、模型密钥或上游响应。生产容器关闭了 Uvicorn 访问日志，第三方代理和监控的日志保留策略需在启用登录前另行核对。

### 无外部调用的验收

运行 python -m pytest -q tests_v3/test_account_signin.py 和 python tests_v3/check_account_ui.py 。浏览器脚本使用临时 HTTPS 服务、合成号码和模拟平台，需可用的 Playwright 与 Edge 或 Chromium。它验证静态首页、回调、身份隔离、退出、提醒及清除范围，无法代替已获授权的真实平台联调。上线前用各平台专用测试账号验证回调域、Cookie 和实际送达。


## 匿名任务发布检查

- 在 followup 目录用 Node 22 或 24，运行 npm ci --ignore-scripts、npm test、npm audit --omit=dev。测试包括内存模拟和本地 Blobs Server 重启。源码与生产静态资源分开。不要发布仓库根目录，不打包 .env、测试材料、node_modules 或个人密钥。
- 生产站必须同时包含 follow 与 daily 两个函数，后者使用 UTC 01:00 计划。固定站点的同源 POST 入口 /.netlify/functions/follow 只接受有限字段。可用 brief 和 area=PRC 或 HK 验证公开动态。禁止把真实案情放入这些接口。检查发布后的来源状态、日期和任务到期、取消、删除。计划执行与用户回站补办有不同标志。Render 备用入口只支持本机副本和原有工具。
- 生产只在独立站点的 bay-follow-v1 强一致存储写入。每个匿名任务使用 32 字节随机凭证，服务器只索引其摘要。读写使用条件更新，重试有上限。单个队列限制 2000 项。跟进凭证拥有者可查或取消对应任务。站点限流及额度应观察。用户增长后需迁移分区队列并重验并发与删除。
- 回滚前核对活动任务，避免只回退页面导致跟进被悄然中断。保留有兼容函数的部署直至在途任务已处理。回滚不会删除站点级 Blobs，需另行授权处理，不能恢复 Render 的临时数据。
