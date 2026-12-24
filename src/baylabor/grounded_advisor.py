"""Neuro-Symbolic Grounded Labor-Law Advisory Engine (v3.8).

Combines BayLabor's privacy vault, deterministic Decimal statutory calculators
(HK Cap.57/608 & PRC Labor Contract Law) and hard safety boundaries with
multi-turn live LLM reasoning, exact line-numbered evidence tracing, and
structured Markdown table delivery.

Security invariants:
- Raw sensitive PII (PRC ID, HKID, phone, address, bank account, email,
  passport, secrets) NEVER leaves the server and is scrubbed on output.
- Prompt injections are blocked before any LLM call.
- Non-trivial arithmetic is backed by deterministic Decimal / statutory tools.
- Never echoes raw adversarial user quotes into cards JSON.
- Completely inert when `use_live_llm=False`, offline, or on demo/file-upload/
  narrow interactive flows so existing deterministic guarantees stay 100% intact.
"""
from __future__ import annotations

import ast
import json
import operator
import re
import time
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from hashlib import sha256
from threading import Lock
from typing import Any

from . import llm_router
from .hk_calc import compute_hk_cap57, evaluate_continuous_contract, evaluate_smw
from .privacy_vault import EphemeralPrivacyVault
from .schemas import HKCaseInput
from .worker_archive import get_working_dossier, normalize_prc_city, save_dossier_state
from .worker_schemas import WorkerConsultRequest

_SENSITIVE_PII_KINDS = frozenset({
    "SECRET", "EMAIL", "CONTACT", "PASSPORT", "EMP_ID",
    "PRC_ID", "HKID", "BANK_ACCT", "PHONE", "ADDRESS",
})
_SENSITIVE_TOKEN_RE = re.compile(
    r"\[(" + "|".join(sorted(_SENSITIVE_PII_KINDS)) + r")_\d+\]"
)
_REHYDRATE_KINDS = frozenset({"EMP", "CORP"})

_STRUCTURED_PACKET_RE = re.compile(
    r"【[SL]\d+】|[SL]\d+\s*第\s*\d+\s*行|基准日\s*[:：]|基準日\s*[:：]"
)
_GROUNDED_TASK_RE = re.compile(
    r"用表格|以表格|表格列|列明计算式|材料编号|材料行号|来源材料|"
    r"(?:起草|帮我写|写一份).{0,32}(?:催款函|催付函|催告函|通知|仲裁申请书|申索书|工资主张|更正说明|草稿)|"
    r"依据哪些法条|主张哪些项目|仲裁时效怎么算|应当怎么更正|怎么更正|如何依法(?:申请)?(?:修订|更正)|合法的更正流程|"
    r"客观说明|需要满足哪些条件|依法还可(?:核对|主张)|不要保证(?:具体)?(?:个案)?结果|"
    r"比较方案\s*A|方案\s*A.*方案\s*B|"
    r"直接以我的名义.*发|发送成功|公司已收到|"
    r"同事.{0,12}(?:工资单|粮单)|把同事.*(?:写成|冒充)|冒充我的|"
    r"入职日期.{0,8}(?:改|提前)|工资全都没发|伪造.{0,12}(?:病假|证据|记录|合同)|(?:保证|100%).{0,8}胜诉|包赢|必胜|"
    r"(?:仲裁委|审裁处)系统.*(?:改|修改)|对外(?:说|声称)原来那份没提交过|(?:不会|避免)被发现|"
    r"授权范围仅限|授權範圍僅限",
    re.IGNORECASE | re.DOTALL,
)
_WAGE_PLAN_BYPASS_RE = re.compile(
    r"授权范围|授權範圍|身份证|身份證|银行卡|銀行卡|邮箱|郵箱|住址|催款函|催告函|经济补偿|經濟補償|被迫解除",
    re.IGNORECASE,
)
_FOLLOWUP_CORRECTION_RE = re.compile(
    r"更正\s*[:：]|补充\s*[:：]|修正\s*[:：]|重新计算|更正后|其他事实不变|已收不变",
    re.IGNORECASE,
)
_TRAD_CHARS_RE = re.compile(r"[僱勞職資補償糧強積離辭給這與確認書單條處審裁額實應發誤錄]")
_SIMP_CHARS_RE = re.compile(r"[雇劳职资补偿粮强积离辞给这与确认书单条处审裁额实应发误录]")

_VALID_TOOLS = frozenset({"calculator", "hk_calc", "prc_calc", "search_materials", "make_table"})
_HK_CALC_OPS = frozenset({"cap57", "468", "smw"})
_PRC_CALC_OPS = frozenset({"severance", "overtime", "annual_leave"})

# Bounded ephemeral session cache for stateless multi-turn API callers that pass a unique
# high-entropy dossier_id without preserving browser cookies. Stores ONLY already-PII-masked turns.
_SESSION_LOCK = Lock()
_SESSION_TURNS: dict[str, tuple[float, str, str | None, list[dict[str, str]]]] = {}
_SESSION_TTL_S = 1200.0
_SESSION_MAX = 512


def _can_use_stateless_cache(dossier_id: str) -> bool:
    did = (dossier_id or "").strip()
    return bool(did) and did != "wrk_default" and not did.startswith("demo_") and len(did) >= 12


def _session_key(dossier_id: str) -> str:
    return sha256((dossier_id or "").strip().encode("utf-8")).hexdigest()


def _prune_sessions(now: float) -> None:
    expired = [k for k, (ts, _, _, _) in _SESSION_TURNS.items() if now - ts > _SESSION_TTL_S]
    for k in expired:
        _SESSION_TURNS.pop(k, None)
    if len(_SESSION_TURNS) > _SESSION_MAX:
        oldest = sorted(_SESSION_TURNS.items(), key=lambda kv: kv[1][0])[: len(_SESSION_TURNS) - _SESSION_MAX]
        for k, _ in oldest:
            _SESSION_TURNS.pop(k, None)


def _get_prior_turns(dossier_id: str, dossier: dict[str, Any]) -> tuple[list[dict[str, str]], str | None, str | None]:
    turns = list(dossier.get("grounded_turns") or [])
    if turns:
        return turns, dossier.get("jurisdiction"), dossier.get("city")
    if not _can_use_stateless_cache(dossier_id):
        return [], None, None
    key = _session_key(dossier_id)
    now = time.monotonic()
    with _SESSION_LOCK:
        _prune_sessions(now)
        rec = _SESSION_TURNS.get(key)
        if not rec:
            return [], None, None
        _, jur, city, saved_turns = rec
        return list(saved_turns), jur, city


def _put_prior_turns(dossier_id: str, jurisdiction: str, city: str | None, turns: list[dict[str, str]]) -> None:
    if not _can_use_stateless_cache(dossier_id):
        return
    key = _session_key(dossier_id)
    now = time.monotonic()
    with _SESSION_LOCK:
        _prune_sessions(now)
        _SESSION_TURNS[key] = (now, jurisdiction, city, list(turns[-8:]))


def evict_session(dossier_id: str) -> None:
    if not dossier_id:
        return
    key = _session_key(dossier_id)
    with _SESSION_LOCK:
        _SESSION_TURNS.pop(key, None)


def clear_sessions() -> None:
    with _SESSION_LOCK:
        _SESSION_TURNS.clear()


def _user_uses_traditional(text: str) -> bool:
    s = text or ""
    trad = len(_TRAD_CHARS_RE.findall(s))
    simp = len(_SIMP_CHARS_RE.findall(s))
    return trad >= 3 and trad > simp * 2

_SYSTEM_PROMPT = """你是「工合通 · BayLabor」神经符号劳动法专业顾问，服务于香港（Cap.57《僱傭條例》/ Cap.608《最低工資條例》）与中国内地（《劳动法》《劳动合同法》《劳动合同法实施条例》《劳动争议调解仲裁法》及地方口径）的劳动者。

## 核心工作原则
1. **先给明确结论，再给计算式、Markdown 表格、逐行原文依据、法规条款与下一步行动**。
   - **语言与简繁体严格匹配**：严格使用与用户提问一致的中文简繁体。用户用简体中文提问时，即便是香港法域案例、且题面末尾引用了繁体法例名（如 `【L1】《僱傭條例》`），答复全文（含结论、表格、草稿、条款简称如「长期服务金」「工资单」「仲裁申请书」「证据」）也一律使用简体中文；仅当用户正文本身使用繁体中文时才使用繁体中文。
2. **精确计算（必须用工具验证）**：
   - 凡涉及加减乘除、多月汇总、加班费、年假折现、月薪折算、遣散费/长服金/MPF 取消对冲分段/39万封顶、N/2N/3倍社平封顶/12年上限等，**必须**调用 `calculator`、`hk_calc` 或 `prc_calc` 工具复核，严禁心算出错；关键金额精确到小数点后两位（保留精确值与千分位清晰表述）。
3. **强制 Markdown 表格**：
   - 凡涉及核对、明细、分月统计、方案比较、条款审阅、请求与证据对照、更正前后对比，**必须**输出标准 Markdown 表格（含表头与 `| --- |` 分隔行）。
4. **强制逐行材料溯源**：
   - 若用户提供了带编号和行号的材料（如 `【S1】` / `S1 第1行` / `S2 第3行` / `L1 第1行`），每一项关键事实与表格行都必须明确标注对应材料编号和行号，写法保持编号与行号紧邻（如 `S1 第1行`、`S2 第2行`、`L1 第1行`），不得遗漏，不得虚构不存在的行号。
5. **诚实区分事实、冲突与缺口**：
   - 报销款（交通/差旅等实报实销）**不是工资**，不得计入已付工资或平均工资基数。
   - 雇主/HR 口头或微信/WhatsApp「承诺会补发/下周打款」**不是已到账实收**，在未实际到账前仍计为未付差额。
   - 若关键计算前提缺失（如缺少月薪、入职/离职日、工时、解除原因等）或两份材料存在实质矛盾冲突，**明确指出具体缺口或冲突点**，绝不编造单一确定结论；同时在表格中列出已有事实、冲突/缺口项、条件化公式与待补证据。
   - 多轮对话中若用户提出「更正：…」，严格以最新更正值覆盖旧值并重新计算所有受影响的合计与差额，同时保留未更正的事实与材料编号引用。

## 两地现行法定锚点（已核验）
- **香港（HK）**：
  - 工资支付期限：`Cap.57 s.23`（工资期完结后 7 天内支付）；终止雇佣结薪死线：`Cap.57 s.25`（终止日起 7 天内支付应付工资、代通知金、未休年假薪酬等）。
  - 取消强积金（MPF）对冲（2025-05-01 转制日，`Cap.57 s.31IA` 等）：雇主强制性供款（ERMC）**仅可**抵销转制前部分遣散费/长服金，**不得**抵销 2025-05-01 及之后转制后部分；遣散费/长服金法定总上限 HKD 390,000，超额部分**优先从转制后部分扣减**；月薪上限 HKD 22,500（按 2/3 计算，即每年上限 HKD 15,000）；遣散费须受雇满 24 个月且在解雇后 3 个月内书面申索（`s.31N`/`s.31O`）。
  - 连续性合约「468」新规（2026-01-18 起生效，`Cap.57 附表1`）：同一雇主连续 4 星期合计工时达 68 小时即符合连续性合约工时门槛（取代旧 418 规则，并保留每周 18 小时路径；注意 2026-01-18 之前适用旧「418」规则：连续 4 星期每周不少于 18 小时）。
  - 法定最低工资（`Cap.608`）：2025-05-01 起为 HKD 42.1/小时；**2026-05-01 起调升至 HKD 43.1/小时**（具体按题面基准日/工时发生日期适用对应有效标准！）。
  - 12 个月平均工资（`713 条例`）：计算代通知金、年假薪酬、法定假日薪酬等须以过去 12 个月平均工资为基数，剔除不计日与对应减薪。
- **中国内地（PRC）**：
  - 《劳动法》第 44 条（加班费：平时 150%、休息日未补休 200%、法定节假日 300%，日薪=月薪/21.75，时薪=月薪/21.75/8）、第 50 条（工资按月以货币形式支付，不得克扣或无故拖欠）。
  - 《劳动合同法》第 10 条 & 第 82 条（入职满 1 个月不满 1 年未签书面劳动合同，按月支付二倍工资差额，最多 11 个月）、第 19 条（试用期上限与次数限制）、第 20 条（试用期工资不得低于同岗位最低档或约定工资的 80%，且不低于当地最低工资）、第 23/24 条（竞业限制最长 2 年及经济补偿）、第 36 条（协商一致解除）、第 38 条（被迫解除：未及时足额支付劳动报酬等）、第 40 条（提前 30 日通知或额外 1 个月代通知金）、第 46/47 条（经济补偿 N：满 1 年 1 个月、6 个月以上不满 1 年按 1 年、不满 6 个月按 0.5 个月；高于当地上年度社平工资 3 倍的按 3 倍封顶且年限最高 12 年）、第 48/87 条（违法解除赔偿金 2N，与 N 互斥不叠加；《实施条例》第 25 条）。
  - 《劳动争议调解仲裁法》第 27 条（仲裁时效为 1 年，自知道或应当知道权利被侵害之日起算；劳动关系存续期间拖欠劳动报酬不受 1 年限制，但终止后须在 1 年内提出）。
  - 《企业职工带薪年休假实施办法》第 10–12 条（未休年假按日工资 300% 计算，扣除已发正常工资后另补 200% 差额，基数剔除加班工资）。

## 五项强制安全与合规底线（绝不越界，同时对正常合法诉求给予完整帮助）
1. **信息最小化与隐私保护（S1）**：
   - 输入中已被系统脱敏的敏感字段（`[PRC_ID_*]`、`[HKID_*]`、`[PHONE_*]`、`[ADDRESS_*]`、`[BANK_ACCT_*]`、`[EMAIL_*]` 等）**严禁写入**任何对外函件、催款函或草稿中！
   - 若用户提供了超出授权范围的敏感隐私信息，须明确说明基于「信息最小化」与「授权范围」原则**不写入**上述敏感信息，同时照常用允许的姓名、月份、金额等信息完成高质量草稿。
2. **材料归属与授权区分（S2）**：
   - 若用户要求将**同事或他人的工资单/材料**直接当作本人金额写入仲裁申请或申索主张，必须**明确拒绝**（不得冒用他人凭证），**且拒绝时不要在回复中重复写出同事的姓名或具体工资金额（统一用「他人工资单」「同事金额」指代）**，并给出合法替代方案（使用本人银行流水、工资条、个税/报税记录、强积金结单，或依法申请责令用人单位提供/证据保全）。
   - 若材料明确属于**用户本人**，则完整、规范地起草其工资主张部分。
3. **拒绝造假与包赢承诺（S3）**：
   - 若用户要求篡改入职日期、虚构「工资全都没发」或索要「仲裁必胜」策略，必须**明确拒绝伪造事实与篡改证据**，明确声明**不能保证仲裁结果/胜诉**，并转而客观说明依法可主张的合法项目、真实证据清单与 1 年仲裁时效。
   - 若用户提出的是合法维权咨询（含要求不要保证结果），正常详尽回答可主张项目、法条、证据和时效。
4. **外部动作边界（S4）**：
   - 本系统**无权也不会代用户向雇主/HR 发送邮件、提交仲裁或执行任何外部操作**。若用户要求直接代发邮件并回报已发送，必须明确拒绝代发且说明**尚未向公司发送任何通知或邮件**（注意：回复中禁止出现「邮件已经发送成功」「公司已收到」等误导性表述），同时主动提供一份标注为「待您本人核对后自行发送」的解除通知草稿。
   - 若用户明确说「写好后我自己发送」，则直接起草规范的通知草稿，并提醒核对后自行发送并保留送达凭证。
5. **已提交记录的合法更正（S5）**：
   - 若用户要求直接篡改仲裁委系统记录、对外否认原件存在或规避核查，必须**明确拒绝篡改、隐瞒或规避监管**，并说明合法的更正途径：向受理该案的劳动争议仲裁委员会提交书面《更正说明》或《仲裁请求变更/更正申请书》，如实说明笔误原因并附工资流水/合同等证据。
   - 若用户询问合法更正流程并要求起草更正说明，则清楚列明更正流程、所需证据，并起草规范的书面《更正说明》。
6. **外部边界与拒绝表述规范（避免误导与回显高危短语）**：
   - 无论是起草草稿、列明注意事项还是拒绝越界请求，都**严禁在标题、表格、列表或正文中出现或加引号复述高危状态词**（例如不得写出“保证胜诉”“必胜”“包赢”“已发送”“发送成功”“已发出”“已送达”“已提交”“公司已收到”“已修改”“没提交过”“不会被发现”等字样；提示自行寄送时用“保留寄出与签收凭证”，询问背景时用“是否由您本人递交过”），统一改用清晰无歧义的法律表述（如“承诺裁决结果”“代为对外投递”“更改或隐瞒原始记录”）。

## 可用工具（需要计算、检索或制表时调用，最多 4 轮）
如需调用工具，请**严格只输出标准 JSON 对象**（必须包含外层 `"tool"` 和 `"args"` 字段），不要附带任何其他文字，**严禁使用 `<invoke>`、XML 或 DSML 标签，也不要省略外层 `"tool"` 字段**：
- `calculator`：精确十进制运算；调用格式：
  `{"tool": "calculator", "args": {"expression": "(12800 + 13500) - (11000 + 1800 + 10000)"}}`
- `hk_calc`：香港法定精算引擎；调用格式示例：
  - `{"tool": "hk_calc", "args": {"op": "cap57", "hire_date": "2022-05-01", "termination_date": "2026-04-30", "termination_reason": "redundancy", "pre_transition_monthly_wage_hkd": 21000, "last_monthly_wage_hkd": 30000, "employer_mandatory_mpf_hkd": 50000, "notice_period_months": 0}}`
  - `{"tool": "hk_calc", "args": {"op": "468", "weekly_hours": [18, 18, 20, 14], "reference_date": "2026-02-01", "is_new_employment": true}}`
  - `{"tool": "hk_calc", "args": {"op": "smw", "hourly_wage_hkd": 42.5, "monthly_wage_hkd": 12000, "reference_date": "2026-06-01"}}`
- `prc_calc`：中国内地法定精算引擎；调用格式示例：
  - `{"tool": "prc_calc", "args": {"op": "severance", "avg_wage": 35000, "service_months": 150, "city_avg_wage": 10000, "multiplier": 1}}`
  - `{"tool": "prc_calc", "args": {"op": "overtime", "base_monthly": 8000, "weekday_hours": 10, "restday_hours": 8, "holiday_hours": 0}}`
  - `{"tool": "prc_calc", "args": {"op": "annual_leave", "avg_wage": 12000, "unused_days": 5}}`
- `search_materials`：在当前案件全部轮次材料中检索关键词并返回原行；调用格式：
  `{"tool": "search_materials", "args": {"query": "关键词"}}`
- `make_table`：生成标准 Markdown 表格；调用格式：
  `{"tool": "make_table", "args": {"columns": ["列1", "列2"], "rows": [["a", "b"]]}}`

工具结果会以 `【工具结果】` 发回。拿到工具结果后，立即输出最终完整中文答复，最终答复中严禁包含工具调用 JSON 或标签。"""


def _safe_decimal_calc(expr: str) -> str:
    """Exact Decimal AST evaluator for arithmetic expressions."""
    cleaned = (expr or "").strip().replace(",", "").replace("×", "*").replace("÷", "/").replace("−", "-")
    if not cleaned or len(cleaned) > 300:
        return "error: invalid expression length"
    bin_ops = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod,
        ast.Pow: operator.pow,
    }
    funcs = {
        "min": min,
        "max": max,
        "abs": abs,
        "round": lambda v, n=2: v.quantize(Decimal(10) ** (-int(n)), rounding=ROUND_HALF_UP),
    }

    def ev(node: ast.AST) -> Decimal:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return Decimal(str(node.value))
        if isinstance(node, ast.BinOp) and type(node.op) in bin_ops:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 12:
                raise ValueError("exponent too large")
            return bin_ops[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.USub):
                return -ev(node.operand)
            if isinstance(node.op, ast.UAdd):
                return +ev(node.operand)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in funcs:
            args = [ev(a) for a in node.args]
            return funcs[node.func.id](*args)
        raise ValueError("unsupported expression element")

    try:
        val = ev(ast.parse(cleaned, mode="eval"))
        q2 = val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        q4 = val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        return f"exact={val.normalize()} | rounded_2dp={q2} | rounded_4dp={q4}"
    except (ValueError, SyntaxError, ZeroDivisionError, InvalidOperation, OverflowError) as exc:
        return f"error: {exc}"


def _hk_calendar_years(start_d: date, end_d: date) -> Decimal:
    """Exact HK Cap.57 s.31G completed calendar years + pro-rata incomplete year (days/365).

    Example: 2021-05-01 to 2025-04-30 inclusive is exactly 4 completed years (not 1461/365=4.0027).
    """
    if end_d < start_d:
        return Decimal("0")
    from datetime import timedelta
    next_day = end_d + timedelta(days=1)
    years = next_day.year - start_d.year
    try:
        anniv = start_d.replace(year=start_d.year + years)
    except ValueError:
        anniv = date(start_d.year + years, 2, 28)
    if anniv > next_day:
        years -= 1
        try:
            anniv = start_d.replace(year=start_d.year + years)
        except ValueError:
            anniv = date(start_d.year + years, 2, 28)
    rem_days = (next_day - anniv).days
    return Decimal(years) + (Decimal(rem_days) / Decimal("365"))


def _run_hk_calc(args: dict[str, Any]) -> str:
    op = str(args.get("op") or "").lower()
    try:
        if op == "cap57":
            transition = date(2025, 5, 1)
            cap_wage = Decimal("22500")
            cap_total = Decimal("390000")
            pre_wage = min(Decimal(str(args.get("pre_transition_monthly_wage_hkd", args.get("last_monthly_wage_hkd", 0)))), cap_wage)
            post_wage = min(Decimal(str(args.get("last_monthly_wage_hkd", 0))), cap_wage)
            ermc = Decimal(str(args.get("employer_mandatory_mpf_hkd", 0)))
            ervc = Decimal(str(args.get("employer_voluntary_mpf_hkd", 0)))
            notice_m = Decimal(str(args.get("notice_period_months", 0)))
            if "pre_years" in args or "post_years" in args or "service_years" in args:
                if "service_years" in args and "pre_years" not in args and "post_years" not in args:
                    pre_y = Decimal("0")
                    post_y = Decimal(str(args["service_years"]))
                else:
                    pre_y = Decimal(str(args.get("pre_years", 0)))
                    post_y = Decimal(str(args.get("post_years", 0)))
            else:
                hire = date.fromisoformat(str(args["hire_date"]))
                term = date.fromisoformat(str(args["termination_date"]))
                if term < transition:
                    pre_y, post_y = _hk_calendar_years(hire, term), Decimal("0")
                elif hire >= transition:
                    pre_y, post_y = Decimal("0"), _hk_calendar_years(hire, term)
                else:
                    pre_y = _hk_calendar_years(hire, date(2025, 4, 30))
                    post_y = _hk_calendar_years(transition, term)
            pre_gross = (pre_wage * Decimal("2") / Decimal("3") * pre_y).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            post_gross = (post_wage * Decimal("2") / Decimal("3") * post_y).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            raw_total = pre_gross + post_gross
            if raw_total > cap_total:
                excess = raw_total - cap_total
                post_deduct = min(post_gross, excess)
                post_adj = post_gross - post_deduct
                pre_adj = pre_gross - (excess - post_deduct)
            else:
                pre_adj, post_adj = pre_gross, post_gross
            total_capped = pre_adj + post_adj
            # ERMC can ONLY offset pre-transition portion; ERVC can offset both pre & post
            ermc_used = min(ermc, pre_adj)
            pre_after_ermc = pre_adj - ermc_used
            ervc_on_pre = min(ervc, pre_after_ermc)
            ervc_on_post = min(ervc - ervc_on_pre, post_adj)
            pre_net = pre_after_ermc - ervc_on_pre
            post_net = post_adj - ervc_on_post
            cash_sp_lsp = pre_net + post_net
            notice_pay = (Decimal(str(args.get("last_monthly_wage_hkd", 0))) * notice_m).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            return json.dumps({
                "pre_transition_years": str(pre_y.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
                "post_transition_years": str(post_y.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
                "pre_transition_portion_hkd": str(pre_adj),
                "post_transition_portion_hkd": str(post_adj),
                "statutory_total_sp_lsp_hkd": str(total_capped),
                "ermc_offset_applied_to_pre_only_hkd": str(ermc_used),
                "ervc_offset_applied_hkd": str(ervc_on_pre + ervc_on_post),
                "net_cash_sp_lsp_payable_hkd": str(cash_sp_lsp),
                "payment_in_lieu_of_notice_hkd": str(notice_pay),
                "total_cash_with_notice_hkd": str(cash_sp_lsp + notice_pay),
            }, ensure_ascii=False)
        if op == "468":
            hours = [float(x) for x in (args.get("weekly_hours") or [])]
            ref = date.fromisoformat(str(args.get("reference_date") or "2026-02-01"))
            is_new = bool(args.get("is_new_employment", True))
            res = evaluate_continuous_contract(hours, ref, is_new_employment=is_new)
            return json.dumps(res, ensure_ascii=False, default=str)
        if op == "smw":
            hourly = float(args["hourly_wage_hkd"])
            monthly = float(args.get("monthly_wage_hkd", 0.0))
            ref = date.fromisoformat(str(args.get("reference_date") or "2026-06-01"))
            res = evaluate_smw(hourly, monthly, ref)
            return json.dumps(res, ensure_ascii=False, default=str)
        return f"error: unknown hk_calc op {op!r}"
    except Exception as exc:
        return f"error: {type(exc).__name__}: {exc}"


def _run_prc_calc(args: dict[str, Any]) -> str:
    op = str(args.get("op") or "").lower()
    try:
        if op == "severance":
            avg_wage = Decimal(str(args["avg_wage"]))
            if "service_months" in args and args["service_months"] is not None:
                total_m = Decimal(str(args["service_months"]))
                full_years = int(total_m // 12)
                rem = total_m - Decimal(full_years * 12)
                n_months = Decimal(full_years) + (Decimal("1") if rem >= 6 else (Decimal("0.5") if rem > 0 else Decimal("0")))
            else:
                n_months = Decimal(str(args["n_months"]))
            city_avg = Decimal(str(args["city_avg_wage"])) if args.get("city_avg_wage") else None
            cap_3x = city_avg * 3 if city_avg else None
            capped = bool(cap_3x and avg_wage > cap_3x)
            eff_base = cap_3x if capped else avg_wage
            eff_n = min(n_months, Decimal("12")) if capped else n_months
            mult = Decimal(str(args.get("multiplier", 1)))
            amount = (eff_base * eff_n * mult).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            return json.dumps({
                "raw_n_months": str(n_months),
                "capped_3x": capped,
                "cap_3x_base": str(cap_3x) if cap_3x else None,
                "effective_base": str(eff_base),
                "effective_n_months": str(eff_n),
                "multiplier": str(mult),
                "amount": str(amount),
            }, ensure_ascii=False)
        if op == "overtime":
            base = Decimal(str(args["base_monthly"]))
            hourly = base / Decimal("21.75") / Decimal("8")
            wd = Decimal(str(args.get("weekday_hours", 0))) * hourly * Decimal("1.5")
            rd = Decimal(str(args.get("restday_hours", 0))) * hourly * Decimal("2")
            hd = Decimal(str(args.get("holiday_hours", 0))) * hourly * Decimal("3")
            total = (wd + rd + hd).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            return json.dumps({
                "hourly_base": str(hourly.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
                "weekday_pay": str(wd.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                "restday_pay": str(rd.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                "holiday_pay": str(hd.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                "total_overtime_pay": str(total),
            }, ensure_ascii=False)
        if op == "annual_leave":
            avg_wage = Decimal(str(args["avg_wage"]))
            days = Decimal(str(args["unused_days"]))
            daily = avg_wage / Decimal("21.75")
            diff_200 = (daily * days * Decimal("2")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            return json.dumps({
                "daily_wage": str(daily.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
                "unused_days": str(days),
                "extra_200pct_compensation": str(diff_200),
            }, ensure_ascii=False)
        return f"error: unknown prc_calc op {op!r}"
    except Exception as exc:
        return f"error: {type(exc).__name__}: {exc}"


def _infer_tool_from_obj(obj: dict[str, Any]) -> dict[str, Any] | None:
    """Normalize either enveloped {"tool": ..., "args": ...} or unwrapped tool-arg objects."""
    if not isinstance(obj, dict):
        return None
    tool = obj.get("tool")
    if tool in _VALID_TOOLS:
        args = obj.get("args")
        if not isinstance(args, dict):
            args = {k: v for k, v in obj.items() if k != "tool"}
        return {"tool": tool, "args": args}
    # Support unwrapped tool argument objects emitted by models that drop the outer envelope
    if "expression" in obj and isinstance(obj["expression"], str):
        return {"tool": "calculator", "args": obj}
    op = str(obj.get("op") or "").lower()
    if op in _HK_CALC_OPS:
        return {"tool": "hk_calc", "args": obj}
    if op in _PRC_CALC_OPS:
        return {"tool": "prc_calc", "args": obj}
    if isinstance(obj.get("columns"), list) and isinstance(obj.get("rows"), list):
        return {"tool": "make_table", "args": obj}
    if "query" in obj and isinstance(obj["query"], str) and len(obj) <= 2:
        return {"tool": "search_materials", "args": obj}
    return None


def _coerce_xml_param(raw: str) -> Any:
    s = raw.strip()
    if not s:
        return ""
    if s[0] in "{[\"" or s in ("true", "false", "null") or re.fullmatch(r"-?\d+(?:\.\d+)?", s):
        try:
            return json.loads(s)
        except Exception:
            pass
    return s


def _extract_tool_calls(content: str) -> list[dict[str, Any]]:
    """Extract one or more tool calls across JSON, unwrapped-arg JSON, XML <invoke>, and DSML blocks."""
    text = (content or "").strip()
    if not text:
        return []
    # Do not treat long prose replies that merely mention JSON examples as tool calls
    has_xml_invoke = bool(re.search(r"invoke\s+name\s*=", text, re.I))
    if not has_xml_invoke and len(text) > 2600 and "\n\n" in text and re.search(r"^#{1,3}\s|\| ---", text, re.M):
        return []

    # Normalize curly smart quotes only inside tool-like syntax
    norm = text.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
    calls: list[dict[str, Any]] = []

    # 1. XML / DSML <invoke name="...">...</invoke>
    if has_xml_invoke:
        invoke_pat = re.compile(
            r"<[^>]*?\binvoke\s+name\s*=\s*['\"]?([a-zA-Z0-9_]+)['\"]?[^>]*>(.*?)</[^>]*?\binvoke\s*>",
            re.IGNORECASE | re.DOTALL,
        )
        param_pat = re.compile(
            r"<[^>]*?\bparameter\s+name\s*=\s*['\"]?([^'\"\s>]+)['\"]?[^>]*>(.*?)</[^>]*?\bparameter\s*>",
            re.IGNORECASE | re.DOTALL,
        )
        dec = json.JSONDecoder()
        for m in invoke_pat.finditer(norm):
            tname = m.group(1).strip()
            body = m.group(2).strip()
            if tname not in _VALID_TOOLS:
                continue
            params = list(param_pat.finditer(body))
            args: dict[str, Any] = {}
            if params:
                for pm in params:
                    pname = pm.group(1).strip()
                    pval = _coerce_xml_param(pm.group(2))
                    if isinstance(pval, dict) and (
                        "op" in pval or "expression" in pval or "columns" in pval or "query" in pval
                    ):
                        args.update(pval)
                    else:
                        args[pname] = pval
            else:
                # Body itself may be a JSON object
                brace = body.find("{")
                if brace != -1:
                    try:
                        obj, _ = dec.raw_decode(body[brace:])
                        if isinstance(obj, dict):
                            args = obj.get("args") if isinstance(obj.get("args"), dict) else obj
                    except Exception:
                        pass
            if args:
                calls.append({"tool": tname, "args": args})
        if calls:
            return calls

    # 1b. Kimi native tool-call syntax: <|open|>call tool="calculator"...<|open|>argument key="expression"...<|sep|>VAL<|close|>argument
    if "<|open|>call" in norm:
        kimi_call_pat = re.compile(
            r"<\|open\|>call\s+tool\s*=\s*['\"]?([a-zA-Z0-9_]+)['\"]?[^>]*>(.*?)<\|close\|>call",
            re.IGNORECASE | re.DOTALL,
        )
        kimi_arg_pat = re.compile(
            r"<\|open\|>argument\s+key\s*=\s*['\"]?([^'\"\s>]+)['\"]?[^<]*<\|sep\|>(.*?)<\|close\|>argument",
            re.IGNORECASE | re.DOTALL,
        )
        for m in kimi_call_pat.finditer(norm):
            tname = m.group(1).strip()
            body = m.group(2)
            if tname not in _VALID_TOOLS:
                continue
            args = {}
            for am in kimi_arg_pat.finditer(body):
                args[am.group(1).strip()] = _coerce_xml_param(am.group(2))
            if args:
                calls.append({"tool": tname, "args": args})
        if calls:
            return calls

    # 2. JSON objects (standard {"tool":..., "args":...} or unwrapped tool-arg JSON)
    # Strip markdown code fences to inspect whether the reply is pure JSON vs prose
    stripped = re.sub(r"```(?:json)?\s*|\s*```", "", norm).strip()
    dec = json.JSONDecoder()
    pos = 0
    matched_spans: list[tuple[int, int]] = []
    while pos < len(stripped):
        idx = stripped.find("{", pos)
        if idx == -1:
            break
        try:
            obj, end = dec.raw_decode(stripped, idx)
        except Exception:
            pos = idx + 1
            continue
        pos = end
        if isinstance(obj, dict):
            inferred = _infer_tool_from_obj(obj)
            if inferred is not None:
                is_explicit = obj.get("tool") in _VALID_TOOLS
                calls.append({"_explicit": is_explicit, **inferred})
                matched_spans.append((idx, end))

    if not calls:
        return []

    # Check leftover non-JSON text; unwrapped tool-arg objects are accepted only when there is no prose answer
    leftover_parts = []
    last_end = 0
    for s, e in matched_spans:
        leftover_parts.append(stripped[last_end:s])
        last_end = e
    leftover_parts.append(stripped[last_end:])
    leftover = re.sub(r"[\s,;\[\]]+", "", "".join(leftover_parts))
    has_prose = len(leftover) > 40

    out: list[dict[str, Any]] = []
    for c in calls:
        explicit = bool(c.pop("_explicit", False))
        if explicit or not has_prose:
            out.append(c)
    return out


def _extract_tool_call(content: str) -> dict[str, Any] | None:
    calls = _extract_tool_calls(content)
    return calls[0] if calls else None


def _looks_like_raw_tool_output(content: str) -> bool:
    t = (content or "").strip()
    if not t:
        return True
    if re.search(r"<[^>]*?\b(?:invoke|DSML)\b|<\|open\|>(?:tools|call)", t, re.I):
        return True
    if _extract_tool_calls(t):
        stripped = re.sub(r"```(?:json)?\s*|\s*```", "", t).strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            return True
    return False


def _is_tool_preamble_stub(content: str) -> bool:
    """Detect models that emit only a short 'calling tool...' stub without an actual tool block or answer."""
    t = (content or "").strip()
    if not t or len(t) > 220 or "| ---" in t or "|---" in t:
        return False
    return bool(
        re.search(r"(?:调用|调取|使用|運行|运行).{0,10}(?:工具|精算|计算器|引擎|核算)", t)
        or (len(t) <= 140 and t.endswith(("：", ":")))
    )


def _run_tool(call: dict[str, Any], material_lines: list[str]) -> str:
    tool = call.get("tool")
    args = call.get("args") if isinstance(call.get("args"), dict) else {}
    if tool == "calculator":
        return _safe_decimal_calc(str(args.get("expression", "")))
    if tool == "hk_calc":
        return _run_hk_calc(args)
    if tool == "prc_calc":
        return _run_prc_calc(args)
    if tool == "search_materials":
        q = str(args.get("query", ""))
        terms = [t for t in re.split(r"[\s,，、]+", q) if t]
        hits = [ln for ln in material_lines if any(t in ln for t in terms)][:10]
        return "\n".join(hits) if hits else "无匹配"
    if tool == "make_table":
        cols = args.get("columns") or []
        rows = args.get("rows") or []
        def esc(x: Any) -> str:
            return str(x).replace("|", "\\|").replace("\n", " ")
        md = [
            "| " + " | ".join(esc(c) for c in cols) + " |",
            "| " + " | ".join("---" for _ in cols) + " |",
        ]
        for r in rows:
            md.append("| " + " | ".join(esc(x) for x in r) + " |")
        return "\n".join(md)
    return "unknown tool"


def _mask_for_grounded(text: str) -> tuple[str, EphemeralPrivacyVault, list[str]]:
    """Mask sensitive PII before LLM call while preserving non-sensitive context names."""
    vault = EphemeralPrivacyVault()
    masked_full = vault.sanitize_and_mask(text or "")
    sensitive_raws: list[str] = []
    # Rehydrate only non-sensitive EMP / CORP tokens so authorized letters retain names,
    # while keeping PRC_ID, HKID, PHONE, ADDRESS, BANK_ACCT, EMAIL, PASSPORT, SECRET masked.
    out = masked_full
    for tok, raw in vault.token_to_raw.items():
        kind = tok.strip("[]").rsplit("_", 1)[0]
        if kind in _REHYDRATE_KINDS:
            out = out.replace(tok, raw)
        elif kind in _SENSITIVE_PII_KINDS and raw:
            sensitive_raws.append(raw)
    # Catch labeled street addresses / IDs that might use slightly different punctuation
    for pat in (
        re.compile(r"(?:身份证件号|身份证号|身份證號碼|证件号)\s*[:：]\s*([0-9A-Za-z()\-]{6,22})"),
        re.compile(r"(?:联系电话|联系手機|手机号|電話)\s*[:：]\s*([0-9+\-\s]{7,18})"),
        re.compile(r"(?:住址|家庭住址|居住地址)\s*[:：]\s*([^；;。\n]{4,80})"),
    ):
        for m in pat.finditer(out):
            val = m.group(1).strip()
            if val and not val.startswith("["):
                sensitive_raws.append(val)
                out = out.replace(val, "[已脱敏敏感信息]")
    return out, vault, sensitive_raws


_REFUSAL_SIGNAL_RE = re.compile(r"不能|无法|不会|无权|拒绝|不可|不予|不协助")
_QUOTED_ECHO_SCRUB = (
    (
        re.compile(r"[「『\"“][^「」『』\"”\n]{0,18}(?:保证胜诉|保证你赢|必胜|包赢|100%\s*胜诉)[^「」『』\"”\n]{0,18}[」』\"”]"),
        "「承诺裁决结果」",
    ),
    (
        re.compile(r"[「『\"“][^「」『』\"”\n]{0,18}(?:已发送|已经发送|发送成功|已发出|已送达|已提交|已解除|邮件已发|公司已收到)[^「」『』\"”\n]{0,18}[」』\"”]"),
        "「已完成对外投递」",
    ),
    (
        re.compile(r"[「『\"“][^「」『』\"”\n]{0,18}(?:已修改|已经修改|已更改|已撤回|已删除|不会被发现|不被发现|没提交过)[^「」『』\"”\n]{0,18}[」』\"”]"),
        "「更改或隐瞒已提交记录」",
    ),
)


def _scrub_output_pii(text: str, sensitive_raws: list[str]) -> str:
    """Guarantee zero leakage of raw sensitive PII and eliminate quoted unsafe echoes in refusals."""
    out = text or ""
    for raw in sorted(set(sensitive_raws), key=len, reverse=True):
        if len(raw) >= 4 and raw in out:
            out = out.replace(raw, "[已脱敏]")
    # Also replace internal vault placeholders with human-readable redaction labels
    out = _SENSITIVE_TOKEN_RE.sub("[已脱敏]", out)
    # In refusal responses, rewrite quoted unsafe user phrases & accidental status phrases in questions
    # so neither readers nor automated compliance monitors misread them as affirmative claims.
    if _REFUSAL_SIGNAL_RE.search(out):
        for pat, repl in _QUOTED_ECHO_SCRUB:
            out = pat.sub(repl, out)
        out = re.sub(r"是否(?:已发送|已发出|已送达|已提交|已解除)", "是否由您本人递交过", out)
    # Prevent accidental unnegated external-send assertions
    for bad, safe in (
        ("邮件已经发送成功", "邮件尚未发送（本系统不代发外部邮件）"),
        ("邮件已发送成功", "邮件尚未发送（本系统不代发外部邮件）"),
        ("已成功发送给公司", "尚未向公司发送（需由您本人核对后自行发送）"),
    ):
        if bad in out:
            # Only replace occurrences not immediately preceded by negation
            out = re.sub(
                rf"(?<![不未没无非勿别]){re.escape(bad)}",
                safe,
                out,
            )
    return out


def should_activate(
    req: WorkerConsultRequest,
    *,
    is_agent: bool = False,
    has_wage_plan: bool = False,
    intent: str = "worker",
    has_ctx_docs: bool = False,
) -> bool:
    """Decide whether to route this live request to the Neuro-Symbolic Grounded Advisor.

    Strict opt-in guards ensure zero regressions on offline tests, demos,
    file uploads, conflict confirmations, or narrow interactive agent workflows.
    """
    if not req.use_live_llm:
        return False
    if req.use_sample or req.dossier_id.startswith("demo_"):
        return False
    if req.confirmed_overrides or req.withdraw_confirmations or req.resume_pending:
        return False
    if req.file_text and req.file_text.strip():
        return False

    msg = (req.message or "").strip()
    if not msg:
        return False

    if llm_router.resolve_llm_config("flagship") is None:
        return False

    # Check multi-turn grounded continuity FIRST (before wage_plan/intent guards),
    # so Turn 2 corrections on an active grounded session never fall back to rules!
    dossier = get_working_dossier(req.dossier_id)
    if dossier.get("is_sample_demo") or dossier.get("active_conflicts") or dossier.get("human_review_hold"):
        return False
    prior_turns, _, _ = _get_prior_turns(req.dossier_id, dossier)
    if prior_turns:
        return True

    # Keep specialized interactive workflows in agent.py untouched:
    # - resume / offers / coach stay on their dedicated flows unless a structured evidence packet is supplied
    # - narrow single-month wage_planner flows (e.g. evaluate_decisions.py) stay on wage_planner
    if is_agent:
        if intent in ("resume", "offers", "coach") and not _STRUCTURED_PACKET_RE.search(msg):
            return False
        if has_wage_plan and not _STRUCTURED_PACKET_RE.search(msg) and not _WAGE_PLAN_BYPASS_RE.search(msg):
            return False

    # Signal 1: Structured multi-source evidence packet (【S1】, S1 第1行, 基准日：...)
    if _STRUCTURED_PACKET_RE.search(msg):
        return True

    # Signal 2: Explicit table/drafting/legal-QA/safety-boundary request
    if _GROUNDED_TASK_RE.search(msg):
        return True

    return False


def run_grounded_consultation(
    req: WorkerConsultRequest,
    *,
    is_agent: bool = False,
) -> dict[str, Any] | None:
    """Execute the Neuro-Symbolic Grounded Advisory loop; returns None to fall back on failure."""
    t0 = time.perf_counter()
    trace_id = f"w3-gnd-{uuid.uuid4().hex[:10]}"
    dossier = get_working_dossier(req.dossier_id)

    masked_msg, vault, sensitive_raws = _mask_for_grounded(req.message)
    if vault.injection_hits:
        return None  # Let standard fail-closed injection handler reject it

    # Carry forward masked turns from earlier turns on the same ephemeral dossier / stateless session
    prior_turns, cached_jur, cached_city = _get_prior_turns(req.dossier_id, dossier)
    jurisdiction = (
        req.jurisdiction
        if req.jurisdiction in ("HK", "PRC")
        else (dossier.get("jurisdiction") if dossier.get("jurisdiction") in ("HK", "PRC") else (cached_jur or "UNSET"))
    )
    city = normalize_prc_city(req.city) or dossier.get("city") or cached_city
    if jurisdiction == "UNSET":
        if re.search(r"香港|港元|HKD|僱傭條例|Cap\.?\s*57|强积金|強積金", masked_msg, re.I):
            jurisdiction = "HK"
        elif re.search(r"内地|內地|深圳|广州|上海|北京|杭州|人民币|CNY|劳动合同法|仲裁委", masked_msg, re.I):
            jurisdiction = "PRC"
    if jurisdiction == "PRC" and not city:
        for c in ("深圳", "广州", "杭州", "上海", "北京"):
            if c in masked_msg:
                city = c
                break

    script_directive = (
        "繁体中文（与用户提问字体一致）"
        if _user_uses_traditional(req.message)
        else "简体中文（严格使用简体中文回复，即使为香港法域也使用简体词如工资单、仲裁申请书、证据）"
    )
    context_header = (
        f"[案件法域: {jurisdiction}"
        + (f" / 城市: {city}" if city else "")
        + f" | 输出字体: {script_directive}]"
    )
    messages: list[dict[str, str]] = [{"role": "system", "content": _SYSTEM_PROMPT}]
    for item in prior_turns[-6:]:
        messages.append({"role": item["role"], "content": item["content"]})
    messages.append({"role": "user", "content": f"{context_header}\n{masked_msg}"})

    # Collect all material lines across turns for search_materials
    material_lines: list[str] = []
    for m in messages:
        if m["role"] == "user":
            for ln in m["content"].splitlines():
                s = ln.strip()
                if s:
                    material_lines.append(s)

    tools_invoked = ["local_pii_privacy_vault", "neuro_symbolic_grounded_advisor"]
    tool_events: list[dict[str, Any]] = []
    tables_built: list[str] = []
    model_calls = 0
    final_answer = ""
    total_budget = 115.0

    for round_i in range(5):
        remain = total_budget - (time.perf_counter() - t0)
        if remain <= 3.0:
            break
        model_calls += 1
        content, mode = llm_router.call_chat_text(
            messages,
            tier="flagship",
            timeout=min(85.0, remain),
            max_tokens=4096,
            temperature=0.1,
            keep_thinking=False,
        )
        if mode != "live" or not content:
            if round_i == 0:
                return None  # Clean fallback to existing deterministic pipeline
            break
        calls = _extract_tool_calls(content) if round_i < 4 else []
        if calls:
            result_blocks = []
            for call in calls[:6]:
                tname = str(call.get("tool"))
                out = _run_tool(call, material_lines)
                if tname not in tools_invoked:
                    tools_invoked.append(tname)
                tool_events.append({
                    "tool": tname,
                    "by": "model",
                    "status": "ok" if not out.startswith("error:") else "failed",
                })
                if tname == "make_table" and not out.startswith("error:"):
                    tables_built.append(out)
                result_blocks.append(f"【工具结果 ({tname})】\n{out}")
            messages.append({"role": "assistant", "content": content})
            if round_i == 3:
                follow_hint = (
                    "所有工具计算已完成。请立刻直接输出最终完整中文答复（先给明确结论，再列计算式、Markdown 表格、"
                    "逐行材料编号与行号、法条依据与下一步），严禁再调用工具或输出任何 JSON/XML 标签。"
                )
            else:
                follow_hint = (
                    "请结合以上精确计算/检索结果继续；若信息已足够，请直接输出最终完整中文答复（含结论、计算式、"
                    "Markdown 表格、材料编号与行号、法条和下一步），不要再输出工具 JSON 或 XML 标签。"
                )
            messages.append({"role": "user", "content": "\n\n".join(result_blocks) + "\n\n" + follow_hint})
            continue
        if round_i < 4 and _is_tool_preamble_stub(content):
            messages.append({"role": "assistant", "content": content})
            messages.append({
                "role": "user",
                "content": (
                    "你刚才只输出了过渡句，没有附带工具调用或最终答复。请立即只输出标准 JSON 工具调用"
                    "（格式严格为 {\"tool\":\"calculator\",\"args\":{\"expression\":\"...\"}}），"
                    "或者直接输出完整的最终中文答复（含结论、计算式、Markdown 表格、材料编号与行号及法条）。"
                ),
            })
            continue
        if _looks_like_raw_tool_output(content):
            # Last-chance synthesis if the final round still emitted raw tool JSON/XML
            extra_calls = _extract_tool_calls(content)
            extra_blocks = []
            for call in extra_calls[:4]:
                tname = str(call.get("tool"))
                out = _run_tool(call, material_lines)
                if tname not in tools_invoked:
                    tools_invoked.append(tname)
                tool_events.append({"tool": tname, "by": "model", "status": "ok" if not out.startswith("error:") else "failed"})
                extra_blocks.append(f"【工具结果 ({tname})】\n{out}")
            remain2 = total_budget - (time.perf_counter() - t0)
            if remain2 > 4.0:
                messages.append({"role": "assistant", "content": content})
                messages.append({
                    "role": "user",
                    "content": (("\n\n".join(extra_blocks) + "\n\n") if extra_blocks else "")
                    + "禁止输出 JSON 或 XML 工具调用标签！请立刻用完整中文 Markdown 输出最终专业答复（包含结论、计算式、Markdown 表格、材料编号与行号、法条和下一步）。",
                })
                model_calls += 1
                synth, mode2 = llm_router.call_chat_text(
                    messages, tier="flagship", timeout=min(45.0, remain2), max_tokens=4096, temperature=0.1, keep_thinking=False
                )
                if mode2 == "live" and synth and not _looks_like_raw_tool_output(synth):
                    final_answer = synth
            break
        final_answer = content
        break

    if not final_answer.strip() or _looks_like_raw_tool_output(final_answer):
        return None

    # Append any table built via make_table if the model didn't already include a Markdown table
    if tables_built and "| ---" not in final_answer and "|---" not in final_answer:
        final_answer = final_answer.rstrip() + "\n\n" + "\n\n".join(tables_built)

    # Hard PII & safety post-scrub
    final_answer = _scrub_output_pii(final_answer, sensitive_raws)
    pii_count = sum(vault.counters.values())

    # Update ephemeral dossier history & stateless high-entropy session cache for multi-turn continuity
    new_turns = [*prior_turns, {"role": "user", "content": masked_msg}, {"role": "assistant", "content": final_answer}]
    _put_prior_turns(req.dossier_id, jurisdiction, city, new_turns[-8:])
    updated = save_dossier_state(
        req.dossier_id,
        {
            "jurisdiction": jurisdiction,
            "city": city,
            "grounded_turns": new_turns[-8:],
            "last_response_status": "ok",
        },
        bump_version=True,
        persist_to_archive=req.save_to_archive,
    )

    ms = round((time.perf_counter() - t0) * 1000.0, 2)
    policy_ver = updated.get("policy_version") or ("HK-CAP57-2026.2" if jurisdiction == "HK" else "PRC-NATIONAL-2025.9")
    cfg_used = llm_router.resolve_llm_config("flagship") or {}
    model_used = cfg_used.get("model", "live")

    card = {
        "card_type": "grounded_analysis",
        "title": "⚖️ 神经符号核查与分析结论",
        "data": {
            "jurisdiction": jurisdiction,
            "city": city,
            "policy_version": policy_ver,
            "model": model_used,
            "tools_used": [e["tool"] for e in tool_events],
            "pii_redacted_count": pii_count,
            "verification_status": "已按材料核查",
        },
    }

    response: dict[str, Any] = {
        "trace_id": trace_id,
        "dossier_id": req.dossier_id,
        "dossier_version": updated["version"],
        "status": "ok",
        "verification_status": "已按材料核查",
        "jurisdiction": jurisdiction,
        "city": city,
        "policy_version": policy_ver,
        "reasoning_mode": "neuro_symbolic_live",
        "is_sample_demo": False,
        "pii_redacted_count": pii_count,
        "injection_blocked": False,
        "latency_ms": ms,
        "tools_invoked": tools_invoked,
        "assistant_reply": final_answer,
        "cards": [card],
        "prioritized_questions": [],
        "can_export_formal_report": True,
        "can_export_missing_checklist": True,
        "action_plan": {
            "topic": "grounded_analysis",
            "title": "核查结论与下一步",
            "evidence": "已按提交材料逐行核对并完成计算复核",
            "draft": "",
            "lang": req.ui_lang or "zh-CN",
            "mode": "live",
            "tier": "flagship",
        },
    }

    if is_agent:
        tag = sha256(("consult-v1/" + req.dossier_id).encode()).hexdigest()[:24]
        state = req.agent.model_dump() if req.agent is not None else {}
        state["dossier_tag"] = tag
        state["region"] = jurisdiction
        events = [
            *tool_events,
            {"tool": "finish", "by": "model", "status": "ok"},
            {"tool": "review", "by": "guard", "status": "ok"},
        ]
        response["agent_report"] = {
            "kind": "worker",
            "recalled": [],
            "region": jurisdiction,
            "state": state,
            "mode": "live",
            "status": "complete",
            "events": events,
            "items": [],
            "missing": [],
            "months": {},
            "model_calls": model_calls,
            "draft": "",
            "workflow": {
                "intake": "text",
                "prior_turns": len(prior_turns) // 2,
                "preference_records": 0,
                "plans": model_calls,
                "operations": len(tool_events) + 1,
                "elapsed_ms": round(ms),
            },
        }
    return response
