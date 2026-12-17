# BayLabor Guard v2.3 — 3 分钟公网 HTTPS 部署指南（供评委随时在线核验）

> **为什么需要公网链接？**  
> 初赛与总决赛评委在数码港审阅提案时，无法访问你电脑上的 `http://127.0.0.1:8000`。推荐以下两种**零成本、带 HTTPS 证书**的公网发布方式（二选一，或双保险并用）：

---

## 方案 A（推荐 · 永久在线）：Render / Railway 免费 Docker 云部署

1. 将 `repo_v2/` 推送到一个干净的 GitHub 仓库（如 `baylabor-guard-v2`，确保 `.env` 在 `.gitignore` 中，绝不提交密钥！）。
2. 登录 [Render.com](https://render.com/)（支持 GitHub 一键登录）→ 点击 **New +** → **Blueprint**（或 **Web Service**），选中仓库。
3. Render 会自动识别仓库根目录的 [`render.yaml`](./render.yaml) 和 [`Dockerfile`](./Dockerfile)，3 分钟后自动签发公网 HTTPS 链接，例如：
   `https://baylabor-guard-oc-ss-1139.onrender.com`
4. 验证健康检查：`https://<你的域名>/health` 返回 `{"status":"ok", "mcp_tools_count":6}` 即上线成功！
5. **激活海光 SCNet.AI 算力后**：在 Render 后台的 `Environment` 页面填入 `SCNET_API_KEY`（或在系统右上角「⚙️ 设置 · API网关」直接在线热配置测试）。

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
$env:SCNET_BASE_URL="https://api.scnet.cn/api/llm/v1"
.\.venv\Scripts\python.exe eval_v2\run_live_llm_benchmark.py
```
结果将自动生成到 `eval_v2/reports/live_llm_vs_baylabor_benchmark.md`，可直接回填至计划书第 8 页！
