# 湾劳智核 Agent 发布说明

## 独立环境

- 仅使用 [chinesecanfly99/baylabor-agent](https://github.com/chinesecanfly99/baylabor-agent) 的 main 分支。Render Web Service 和 Netlify 项目均为 baylabor-agent。
- [Render 后端及备用入口](https://baylabor-agent.onrender.com/) 使用仓库根目录的 Dockerfile，健康检查为 /health。使用独立容器、本机临时数据库 /app/.baylabor/agent.sqlite3 和独立签名，不挂接其他实例、环境组、卷或身份服务。render.yaml 仅供新建时参考，已有服务无需再创建一份。
- [Netlify 入口](https://baylabor-agent.netlify.app/) 只发布 tools/build_netlify.py 构建的公开文件。首页、指南和安装资源使用静态文件，论坛和公开及用户 API 转发到 Agent 后端。不同域名的浏览器会话、缓存和本机保存的材料彼此独立。
- 此版本使用个人密钥，默认输入栏留空。不复制其他站点的密钥、环境变量或论坛数据。管理员、查看者和第三方登录默认未配置。
- [Render 免费实例说明](https://render.com/docs/free) 介绍了冷启动、工作区共享免费用量和临时文件限制。实例休眠、重启或重新部署时，临时数据库、会话和上传后的工作状态可能丢失。若需要可靠持久化，请另外规划本项目专用的持久存储。

## 发布与验收

1. 在独立副本运行 Python 测试及浏览器检查，参见 [README](README.md)。确认 git remote 仅指向新仓库。
2. 发布后端。检查 /health 返回 BayLabor Agent，/api/v3/worker/session 仅包含 ready、model 和 auth 三个标志，未配置站点密钥时 model 为 false。
3. 执行 `python tools/build_netlify.py`。手动发布仅上传 tools/netlify-dist 内的文件到 Netlify 项目 51131ece-12fa-48b6-82d5-a7cb3a8b7449。检查 _redirects、_headers、备用入口和二维码。手动发布后，每次前端更新都需要重新构建发布。
4. 匿名打开前台和备用站，检查 API Key 空白、登录隔离、论坛入口及签约材料示例。只使用合成资料验证。模型接入需要使用者在页面主动填写个人密钥。
