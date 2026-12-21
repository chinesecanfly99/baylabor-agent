# 工作区发布核验

使用新版独立仓库和独立临时数据目录。先按 README 准备虚拟环境和 Edge。首次运行后台测试需要在 followup 目录执行 npm ci。测试数据均为虚构，运行命令不需要填写模型密钥。

## 最低回归范围

```powershell
$env:PYTHON_DOTENV_DISABLED = "1"
$python = ".\.venv\Scripts\python.exe"
& $python -m pytest -q
if ($LASTEXITCODE) { throw "pytest failed" }
foreach ($test in "check_agent","check_desk","check_account_ui","check_work_orders","check_case_switching","check_voice_sessions","check_voice_pauses") {
    & $python "tests_v3/$test.py"
    if ($LASTEXITCODE) { throw "$test failed" }
}
Push-Location followup
try {
    npm.cmd test
    if ($LASTEXITCODE) { throw "followup failed" }
} finally { Pop-Location }
& $python -m pip check
```

浏览器检查使用本地服务或 ASGI 路由。登录回调、验证码、语音设备和模型错误场景含模拟。另按 README 运行带授权的模型验收才可报告真模型结果。模拟回调不能证明供应商已正式启用。

## 重放与性能

在仓库外选空目录保存报告。在 PowerShell 中把下方的 $out 指向该目录。

```powershell
& $python tools/evaluate_cases.py --output "$out/gate.json"
& $python tools/evaluate_cases.py --case offer-003
& $python tools/evaluate_decisions.py --output "$out/decisions.json"
& $python tools/measure_workspace.py --output "$out/performance.json" --example "$out/sample.zip"
```

* pytest 已调用离线检查。五组各 240 个输入变体分别检查跨月与加班计算、原文定位、录用条件、离职数字的一致性、工具入参范围。任一失败应暂停发布，按失败编号重放并增加独立回归题。测试集不参与训练。各组耗时仅指组件调用。
* 性能脚本用 6 个顺序请求、6 个三路并发请求和 2 个各含 50 份材料的请求，通过本机接口运行真实进程内 MCP 工具和文件导出。仅用合成文本摘录。报告给出每次耗时、各组中位数与最大值。生产网络、浏览器、OCR 和大模型不在计时范围。--baseline 仅适用于没有新字段的旧代码。
* 对照同一台机器、相同输入和并发条件的历史基线。检查部分生成、工具降级、地区混用和性能变化。避免把本机中位数当成线上服务承诺。

## 六轮续办和故障演练

默认运行规则模式，输入均为虚构数据，不连接模型。用真实本机 MCP 生成催付函，第五轮人为停用催付函工具，核对原金额保留和第六轮手动重试。第一轮应付 10000、已付 7000，新增 1000.25 后必须先追问。“是”不应改变金额，明确新增后差额应为 1999.75。中间两轮不得请求模型。输出仅记录步骤、用量、耗时和判定，不保存对话、文书或密钥。

需要模型实测时，在交互终端运行 .\.venv\Scripts\python.exe tools/evaluate_decisions.py --live --output decisions-live.json。仅使用经授权的临时 DeepSeek 密钥，在隐藏提示中输入。此模式会计费，预期 5 次调用。验证实际调用记录、模型决定、二次改道和恢复。故障为人工注入，即使模型真实也不能称为供应商真实故障。非交互输入、路由异常、调用次数或交付不符合预期均应调查，不得用规则结果替代此项。

## 解释结果

* 生成的 Word、PDF、表格和 ZIP 可能含用户原文。仅由本人决定保存或转交。交接时优先使用不含原文的匿名执行计时。生成成功只说明文件就绪，法律适用和证据真实性仍须核实。
* event_date 仅用于本次复核单和用户选择保存的加密草稿。只把工作地与主题传给官方检索。政策登记日期只用于维护。检索遇到超时、旧版本、只有案例或仅有标题时应核对官方原文。
* 续办记录最多存最近六次的日期、数量、主题进度、回信标记和本机输入摘要。没有旧摘要时不判断内容变化。恢复不包含回信、摘录、确认状态或模型密钥。
* 用本地 Blobs 测试环境验证同日自动恢复、取消、过期和重复调度。仅当前已发布的站点可以使用匿名任务存储。匿名任务只有跟进清单和公开标题，用户回站查看。没有自动发信或提交申请权限。

## 企业试点复核

另按 [企业试点操作说明](PILOT_GUIDE.md) 执行多轮回放、人工独立复核和机构试点检查。测试身份与虚构样本须单列，不能计入专业人员完成的真实案例。

## 发布与恢复

按 DEPLOY_GUIDE 对新版执行发布后核验。发布前检查目标仓库、站点、无密钥构建目录以及本地存档提示。后端先兼容旧客户端，再发布静态入口和两个函数。发生故障时停用受影响入口，用修复提交重新构建并复测。回退代码不能找回临时数据库。禁止把真实案卷放入预览环境或测试数据。
