"""P0-03: Personal Pre-Sign Contract Health Check (Worker-First perspective, reusing `contract_redliner.py`).

Differences from B-End contract redliner:
- Perspective: Helps an individual employee BEFORE signing (or reviewing an existing contract).
- Every finding includes:
  1. `source_location` (original clause/line position) & `masked_excerpt` (zero raw PII)
  2. `plain_explanation` (plain-language impact on the worker)
  3. `statute_basis` (region-specific statute & policy version)
  4. `missing_facts` (what additional fact is needed before a final conclusion)
  5. `hr_question` (1 polite, copy-ready question to ask HR before signing)
  6. `verification_status`: "已核实" | "条件性估算" | "待补资料" | "待专业复核"
- Covers reliable rules first: salary structure/SMW/713 allowances, probation caps, hours & leave (HK 2026 '468'
  & annual leave forfeiture), termination notice/s.9/s.25/MPF abolition & PRC social insurance waiver.
- Explicitly marks Non-Compete (竞业限制), Liquidated Damages (违约金), Equity/RSU, and IP ownership clauses as
  `待专业复核` (never overclaiming deterministic legality where case-by-case legal review is needed!).
"""
from __future__ import annotations

import re
from typing import Any

from .contract_redliner import REDLINE_RULES, _detect_contract_jurisdiction
from .privacy_vault import EphemeralPrivacyVault


SAMPLE_WORKER_CONTRACT_HK = """雇佣合约（个人签约前体检示例 — 香港）
第1条 薪资与津贴
员工姓名：陈大文，香港身份证：A123456(7)，月基本薪金 HKD 22,000，另每月固定发放岗位津贴 HKD 3,000。计算代通知金及未休年假薪酬时，仅按基本底薪计算，固定津贴不计入平均工资。

第2条 强积金与遣散费对冲
如日后裁员，本公司有权使用雇主强制性强积金供款（ERMC）累算权益全额抵销雇员所有遣散费及长期服务金（含 2025 年 5 月 1 日之后之年资）。

第3条 兼职与年假
兼职人员须连续 4 周且每周工时均达到 18 小时以上（418 规则）才构成连续性合约；每年法定年假须当年休完，逾期自动清零作废，离职不予折现。

第4条 离职与结薪
连续两月 KPI 未达标即按即时解雇处理，无需支付代通知金；离职后尾薪于 30 日内随下月发薪日统一结算。

第5条 竞业限制与保密
员工离职后 12 个月内不得加入香港及大湾区任何同业竞争公司，违约须赔偿 6 个月薪金作为违约金。
"""

SAMPLE_WORKER_CONTRACT_PRC = """劳动合同（个人签约前体检示例 — 深圳）
第1条 合同期限与试用期
甲方（深圳某科技公司）与乙方签订 1 年期固定期限劳动合同，其中试用期为 6 个月；试用期工资按转正基本工资的 70% 发放。

第2条 社会保险
乙方自愿放弃缴纳社会保险，甲方每月随工资发放 500 元社保补贴作为替代。

第3条 年休假
员工每年法定带薪年休假须于当年 12 月 31 日前休完，逾期未休一律自动清零作废，离职时不予折现补偿。

第4条 竞业限制与违约金
员工离职后 24 个月内不得从事同类业务，且如提前离职须向公司支付违约金 5 万元。
"""

WORKER_EXTRA_RULES: list[dict[str, Any]] = [
    {
        "rule_id": "PRC_WK_PROBATION_CAP",
        "jurisdiction": "PRC",
        "category": "试用期",
        "severity": "P0_CRITICAL",
        "verification_status": "已核实",
        "pattern": re.compile(
            r"(?<![\d十])(?:1\s*年|一年).{0,25}(?:试用期|試用期).{0,12}(?:[3-9]|1[0-2]|[三四五六七八九十])\s*(?:个月|個月)|"
            r"\b(?:one|1)[ -]year\b.{0,32}\bprobation(?:ary period)?\b.{0,15}\b(?:[3-9]|1[0-2]|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s+months?\b|"
            r"\b(?:one|1)[ -]year\b.{0,32}\b(?:[3-9]|1[0-2]|three|four|five|six|seven|eight|nine|ten|eleven|twelve)[ -]months?\s+probation\b|"
            r"(?:试用期工资|試用期工資).{0,20}(?:[1-7]\d%|7\d%)",
            re.IGNORECASE,
        ),
        "title": "试用期期限或试用期工资比例涉嫌违反《劳动合同法》强制上限",
        "plain_explanation": "在内地，1 年期合同（满 1 年不满 3 年）试用期最长只能约定 2 个月；且试用期工资不得低于转正约定工资的 80% 和当地最低工资。超过法定上限的试用期条款对你明显不利。",
        "statute_basis": "《中华人民共和国劳动合同法》第十九条、第二十条、第八十三条",
        "missing_facts": ["请核对合同总期限、转正后明确约定的固定月薪及当地最低工资标准"],
        "hr_question": "请问按《劳动合同法》第19、20条，1年期合同的试用期上限是2个月且试用期工资不低于转正工资80%，这份合同里的试用期条款能否按法定标准修改后再签署？",
    },
    {
        "rule_id": "PRC_WK_NO_SOCIAL_INSURANCE_PROBATION",
        "jurisdiction": "PRC",
        "category": "社会保险",
        "severity": "P0_CRITICAL",
        "verification_status": "已核实",
        "pattern": re.compile(
            r"(?:试用期|試用期).{0,10}(?:不缴纳|不繳納|不交|不买|不買|不参保|不參保|暂不缴纳|暫不繳納).{0,8}(?:社保|社会保险|社會保險|五险|五險)|"
            r"\b(?:no social insurance(?: contributions)? (?:will be paid )?(?:during|in) (?:the )?probation|probation.{0,18}no social insurance)\b|"
            r"(?:不缴纳|不繳納|不买|不買).{0,6}(?:社保|社会保险|社會保險)",
            re.IGNORECASE,
        ),
        "title": "试用期不缴纳社保 / 不缴社会保险条款依法无效",
        "plain_explanation": "依内地《社会保险法》第五十八条，用人单位应当自用工之日起三十日内为职工办理社会保险登记，试用期同样包含在劳动合同期限内，公司不得以“试用期”为由拒缴社保。",
        "statute_basis": "《中华人民共和国社会保险法》第五十八条、《劳动合同法》第十九条",
        "missing_facts": ["请核对入职首月是否自用工之日起 30 日内为您办理参保及缴费基数"],
        "hr_question": "请问按《社会保险法》规定试用期也须依法自入职 30 日内缴纳社保，合同里关于试用期不缴社保的表述能否修改为入职即依法参保？",
    },
    {
        "rule_id": "HK_WK_PROBATION_INFO",
        "jurisdiction": "HK",
        "category": "试用期",
        "severity": "INFO",
        "verification_status": "待补资料",
        "pattern": re.compile(r"(?:试用期|試用期|probation)", re.IGNORECASE),
        "title": "试用期终止通知安排须核对是否清晰约定",
        "plain_explanation": "在香港，如合同设有试用期，试用期内首个月双方通常无需通知期或代通知金；第 2 个月起若合约有约定通知期则按合约（不少于 7 天），无约定则不少于 7 天。",
        "statute_basis": "香港《僱傭條例》Cap.57 s.6",
        "missing_facts": ["请核对试用期长度及第 2 个月起的书面通知期约定"],
        "hr_question": "请问合同中试用期满第 1 个月后，双方解除合约的具体通知期是几天？转正后通知期是否会变化？",
    },
]

MANUAL_REVIEW_CLAUSE_RULES: list[dict[str, Any]] = [
    {
        "rule_id": "MANUAL_REVIEW_NON_COMPETE",
        "category": "竞业限制 / 违约金（待专业复核）",
        "pattern": re.compile(r"(?:竞业限制|競業限制|竞业协议|競業協議|non[- ]?compete|违约金|違約金|服务期|服務期)", re.IGNORECASE),
        "title": "检测到竞业限制或违约金条款 — 暂不下定论，建议专业复核",
        "plain_explanation": (
            "竞业限制与违约金条款的法律效力高度依赖岗位是否属负有保密义务人员、限制范围/地域/期限合理性、"
            "是否约定离职后按月支付经济补偿（内地）或是否存在合法商业利益保护（香港普通法）。当前规则库尚未具备逐案裁判依据，不会直接判为有效或无效。"
        ),
        "statute_basis_hk": "香港普通法限制贸易原则（Restraint of Trade，须结合个案合理性评估）",
        "statute_basis_prc": "《劳动合同法》第二十二条、第二十三条、第二十四条、第二十五条（仅专项培训服务期与竞业限制可约定违约金）",
        "missing_facts": [
            "您是否属于高管、核心技术人员或其他负有保密义务人员？",
            "条款是否明确约定了离职后按月支付的竞业经济补偿金标准与发放方式？",
            "如涉及违约金，是否对应公司真实出资的专项技术培训服务期？",
        ],
        "hr_question": "请问条款中的竞业限制/违约金具体适用范围是什么？如果启动竞业限制，离职后每月的经济补偿金标准和发放方式是否会写明在合同里？",
    },
    {
        "rule_id": "MANUAL_REVIEW_EQUITY_IP",
        "category": "股权期权 / 知识产权（待专业复核）",
        "pattern": re.compile(r"(?:期权|期權|RSU|ESOP|股权激励|股權激勵|知识产权归属|知識產權歸屬)", re.IGNORECASE),
        "title": "检测到股权期权/RSU 或知识产权归属条款 — 建议专业复核",
        "plain_explanation": "期权/RSU 归属（Vesting）、离职回购及个人业余成果知识产权边界涉及商事合约与劳动法交叉，建议单独索取完整期权授予协议并请专业律师核阅。",
        "statute_basis_hk": "香港合约法及雇佣合约条款审查（非标准法定公式项）",
        "statute_basis_prc": "《劳动合同法》及《民法典》合同编 / 著作权与专利职务成果规则",
        "missing_facts": ["请索取完整的《期权/RSU 授予协议》及离职回购价格定义"],
        "hr_question": "请问期权/RSU 的归属计划、行权窗口及非本人过错离职时的处理规则，能否在签约前提供完整的授予协议文本核阅？",
    },
]

_WORKER_REDLINE_TRANSLATIONS: dict[str, dict[str, Any]] = {
    "HK_RL_01_POST_MPF_OFFSET": {
        "category": "解除与强积金",
        "plain_explanation": "自 2025 年 5 月 1 日起，香港已取消用雇主强制性强积金（ERMC）对冲转制后遣散费/长期服务金。如果合同仍写“全额对冲”，意味着日后若被裁员，公司可能试图少付一大笔现金。",
        "missing_facts": ["您的实际入职日期（是否跨越 2025-05-01）以及雇主是否有额外自愿供款（ERVC）"],
        "hr_question": "了解到香港已于 2025 年 5 月 1 日取消强积金强制供款对冲转制后遣散费，这份合约第2条的“全额抵销”表述能否更新为符合现行《僱傭條例》的版本？",
    },
    "HK_RL_02_OUTDATED_418": {
        "category": "工时与休假",
        "plain_explanation": "香港已于 2026 年 1 月 18 日实施新「468」连续性合约规则（同一雇主新入职首三周逐周 ≥17h，第 4 周起不足 17h 可结合紧接前三周累计 ≥68h）。沿用旧“每周必满 18 小时（418）”会变相剥夺你的年假、病假与法定假日权益。",
        "missing_facts": ["您的实际每周排班工时与用工性质（全职或兼职）"],
        "hr_question": "请问合约中关于兼职连续性合约的“418”表述，能否按 2026 年 1 月 18 日生效的「468」新规更新？",
    },
    "HK_RL_03_BELOW_SMW_2026": {
        "category": "薪资标准",
        "plain_explanation": "条款中的标称时薪低于香港 2026 年 5 月 1 日起生效的法定最低工资 HKD 43.1/小时（具体是否违法仍须结合工资期总工时与可计工资核定，但签约前应先把时薪写合标）。",
        "missing_facts": ["工资期起止、实际工作总时数及是否存在非工作时数薪酬拆算"],
        "hr_question": "请问该岗位的标称时薪能否按 2026 年 5 月起生效的香港法定最低工资 HKD 43.1/小时及以上明确写入合约？",
    },
    "HK_RL_04_713_EXCLUSION": {
        "category": "薪资构成",
        "plain_explanation": "按香港「713 条例」，固定发放的岗位津贴和属工资性质的佣金依法应计入过去 12 个月平均工资，用于计算代通知金、年假和病假薪酬。若条款写“只按底薪算”，你请假或离职时会被少算钱。",
        "missing_facts": ["各项津贴/佣金是否属固定或经常性工资性质（而非实报实销报销）"],
        "hr_question": "请问每月的固定岗位津贴在计算法定年假、病假和代通知金时，是否会依据香港《僱傭條例》713 条例计入 12 个月平均工资？",
    },
    "HK_RL_05_UNLAWFUL_SUMMARY_DISMISSAL": {
        "category": "解除条件",
        "plain_explanation": "香港《僱傭條例》第 9 条的“无赔偿即时解雇”门槛极高，仅限于严重过失/欺诈等极端情况。把一般 KPI 不达标或迟到写成可直接无偿即时解雇，会把极高的离职风险转嫁给你。",
        "missing_facts": ["公司现行纪律处分制度与绩效改善流程（PIP）的书面约定"],
        "hr_question": "请问对于一般绩效评估或考勤问题，公司是否会遵循正常的书面沟通与法定通知期流程，能否把 KPI 不达标从“即时解雇”条款中移除？",
    },
    "HK_RL_06_7DAY_PAY_VIOLATION": {
        "category": "结薪时限",
        "plain_explanation": "香港《僱傭條例》第 25 条要求雇主在合约终止后 7 天内付清工资、代通知金与未休年假薪酬，不能拖到 30 天或下月发薪日。",
        "missing_facts": ["离职结算流程中各项法定款项（除遣散费另计法定周期外）的实际打款周期"],
        "hr_question": "请问离职尾薪结算时限能否按《僱傭條例》第 25 条调整为终止合约日起 7 天内支付？",
    },
    "HK_RL_07_ANNUAL_LEAVE_FORFEIT": {
        "category": "工时与休假",
        "plain_explanation": "法定有薪年假依法不能由公司单方“年底自动清零作废”，离职时未休的法定年假应依法折算薪酬（超法定福利年假则需看具体公司政策）。",
        "missing_facts": ["条款所指年假是法定年假还是超出法定天数的公司福利年假"],
        "hr_question": "请问条款中“年底清零”是否仅针对超出法定天数的额外福利年假？法定有薪年假若因工作安排未休完，能否明确按法定规则结转或离职折算？",
    },
    "PRC_RL_08_SOCIAL_INSURANCE_WAIVER": {
        "category": "社会保险",
        "plain_explanation": "在内地，缴纳社会保险是法定强制义务，“自愿放弃社保”或用现金补贴替代的约定依法无效；不缴社保会直接影响你的医疗报销、生育津贴、工伤保障及积分/落户资格。",
        "missing_facts": ["具体参保城市、缴费基数是否按实际工资核定"],
        "hr_question": "请问公司是否会在入职后 30 日内依法为我办理当地社会保险和公积金参保登记，并去掉“自愿放弃社保”的表述？",
    },
}


def analyze_worker_contract(
    raw_text: str,
    *,
    filename: str = "contract.txt",
    jurisdiction: str = "UNSET",
    city: str | None = None,
    use_sample: bool = False,
) -> dict[str, Any]:
    """Run personal pre-sign contract health check with clause locations, plain explanations & HR questions."""
    vault = EphemeralPrivacyVault()
    masked_text = vault.sanitize_and_mask(raw_text)
    req_j = jurisdiction if jurisdiction in ("HK", "PRC") else "AUTO"
    resolved_juris = _detect_contract_jurisdiction(masked_text, req_j)
    if resolved_juris == "BOTH" and jurisdiction in ("HK", "PRC"):
        resolved_juris = jurisdiction

    # Preserve approximate starting line number for every clause block so worker sees exact location!
    lines = masked_text.splitlines()
    blocks: list[tuple[int, int, str]] = []  # (start_line, end_line, text)
    cur_lines: list[str] = []
    cur_start = 1
    for lineno, ln in enumerate(lines, 1):
        s = ln.strip()
        is_new_clause = bool(re.match(r"^第[一二三四五六七八九十\d]+[条款條款]", s))
        if (not s or is_new_clause) and cur_lines:
            blocks.append((cur_start, lineno - 1, "\n".join(cur_lines)))
            cur_lines = []
        if s:
            if not cur_lines:
                cur_start = lineno
            cur_lines.append(s)
    if cur_lines:
        blocks.append((cur_start, len(lines), "\n".join(cur_lines)))

    active_base_rules = [
        r for r in REDLINE_RULES
        if resolved_juris == "BOTH" or r["jurisdiction"] in (resolved_juris, "BOTH")
    ]
    active_extra_rules = [
        r for r in WORKER_EXTRA_RULES
        if resolved_juris == "BOTH" or r["jurisdiction"] == resolved_juris
    ]

    findings: list[dict[str, Any]] = []
    high_risk_count = 0
    manual_review_count = 0

    for c_idx, (ln_start, ln_end, block) in enumerate(blocks, 1):
        first_line = block.splitlines()[0][:40]
        loc = f"第 {c_idx} 段（原文第 {ln_start}–{ln_end} 行 · {first_line}）"

        # 1. Core verified statutory redlines (reused from contract_redliner.py, rewritten for worker)
        for rule in active_base_rules:
            if rule["pattern"].search(block):
                tr = _WORKER_REDLINE_TRANSLATIONS.get(rule["rule_id"], {})
                sev = rule["severity"]
                if sev == "P0_CRITICAL":
                    high_risk_count += 1
                st_basis = rule["statute_ref"]
                if rule["rule_id"] == "HK_RL_07_ANNUAL_LEAVE_FORFEIT":
                    st_basis = "香港《僱傭條例》Cap.57 s.41AA" if resolved_juris == "HK" else (
                        "内地《职工带薪年休假条例》第五条" if resolved_juris == "PRC" else rule["statute_ref"]
                    )
                v_status = "条件性估算" if rule["rule_id"] == "HK_RL_03_BELOW_SMW_2026" else "已核实"
                findings.append({
                    "rule_id": rule["rule_id"],
                    "category": tr.get("category", "法定核心条款"),
                    "severity": sev,
                    "verification_status": v_status,
                    "source_location": loc,
                    "masked_excerpt": block[:260],
                    "title": rule["title"],
                    "plain_explanation": tr.get("plain_explanation", rule["reason"]),
                    "statute_basis": st_basis,
                    "missing_facts": tr.get("missing_facts", ["请核对签章正式版条款与实际执行口径"]),
                    "hr_question": tr.get("hr_question", "请问这条约定能否按现行法定标准明确写入正式合同？"),
                })

        # 2. Worker-focused probation & extra rules
        for rule in active_extra_rules:
            if rule["pattern"].search(block):
                if rule["severity"] == "P0_CRITICAL":
                    high_risk_count += 1
                findings.append({
                    "rule_id": rule["rule_id"],
                    "category": rule["category"],
                    "severity": rule["severity"],
                    "verification_status": rule["verification_status"],
                    "source_location": loc,
                    "masked_excerpt": block[:260],
                    "title": rule["title"],
                    "plain_explanation": rule["plain_explanation"],
                    "statute_basis": rule["statute_basis"],
                    "missing_facts": rule["missing_facts"],
                    "hr_question": rule["hr_question"],
                })

        # 3. Clauses explicitly marked "待专业复核" (non-compete, liquidated damages, equity/RSU)
        for mrule in MANUAL_REVIEW_CLAUSE_RULES:
            if mrule["pattern"].search(block):
                manual_review_count += 1
                st_basis = (
                    mrule["statute_basis_hk"]
                    if resolved_juris == "HK"
                    else (mrule["statute_basis_prc"] if resolved_juris == "PRC" else f"{mrule['statute_basis_hk']} / {mrule['statute_basis_prc']}")
                )
                findings.append({
                    "rule_id": mrule["rule_id"],
                    "category": mrule["category"],
                    "severity": "P1_HIGH",
                    "verification_status": "待专业复核",
                    "source_location": loc,
                    "masked_excerpt": block[:260],
                    "title": mrule["title"],
                    "plain_explanation": mrule["plain_explanation"],
                    "statute_basis": st_basis,
                    "missing_facts": mrule["missing_facts"],
                    "hr_question": mrule["hr_question"],
                })

    # Proactive missing-clause check: things workers often forget to check BEFORE signing!
    proactive_missing_clauses: list[dict[str, str]] = []
    if not re.search(r"(?:基本工资|基本薪金|底薪|月薪|salary|wage)", masked_text, re.IGNORECASE):
        proactive_missing_clauses.append({
            "item": "未见明确薪资数字与结构",
            "why_it_matters": "口头承诺的月薪、绩效或津贴若未写进书面合同，日后发薪或计算离职补偿时极难举证。",
            "hr_question": "请问能否把基本工资、固定津贴与发薪日期明确写进正式合同中？",
        })
    if not re.search(r"(?:工作地点|工作地點|工作地址|work\s+location|place\s+of\s+work)", masked_text, re.IGNORECASE):
        proactive_missing_clauses.append({
            "item": "未见明确工作地点",
            "why_it_matters": "未写明工作城市或跨城调岗条件时，日后可能出现单方调岗或管辖地争议。",
            "hr_question": "请问正式合同能否写明主要工作城市与地址？",
        })
    if not re.search(r"(?:工时|工時|工作时间|工作時間|加班|working\s+hours)", masked_text, re.IGNORECASE):
        proactive_missing_clauses.append({
            "item": "未见明确工时制度与加班安排",
            "why_it_matters": "未约定标准工时、休息日与加班调休/计薪方式，后续容易发生加班费争议。",
            "hr_question": "请问本岗位实行标准工时还是其他工时制？法定节假日或周末加班如何结算？",
        })

    if high_risk_count > 0:
        overall_label = f"🔴 发现 {high_risk_count} 项明显不利或涉嫌违法的合同条款（建议先向 HR 确认修改后再签）"
    elif manual_review_count > 0:
        overall_label = f"🟡 未命中核心硬违法条款，但有 {manual_review_count} 项复杂条款（如竞业/违约金/期权）须人工专业复核"
    elif findings:
        overall_label = f"🟡 发现 {len(findings)} 项待确认细节，建议签约前向 HR 核清"
    else:
        overall_label = "ℹ️ 在当前已覆盖规则范围内未见明显违法条款（不代表全面法律审阅，签约前仍请核对缺省事项）"

    is_excerpt = len(masked_text.strip()) < 160
    return {
        "check_type": "personal_contract_check",
        "filename": filename,
        "jurisdiction": resolved_juris,
        "city": city if resolved_juris == "PRC" else None,
        "is_sample_demo": use_sample,
        "is_excerpt": is_excerpt,
        "excerpt_note": "本次体检仅覆盖您提供的短句/条款节选，未审阅完整合同其余章节，签约前请核对完整正式文本。" if is_excerpt else "",
        "pii_redacted_count": sum(vault.counters.values()),
        "total_clauses_scanned": len(blocks),
        "high_risk_count": high_risk_count,
        "manual_review_count": manual_review_count,
        "overall_status": "待补资料" if (resolved_juris == "BOTH" and jurisdiction == "UNSET") else ("已核实" if high_risk_count > 0 else "待专业复核" if manual_review_count > 0 else "条件性估算"),
        "overall_label": overall_label,
        "findings": findings,
        "proactive_missing_clauses": proactive_missing_clauses,
        "disclaimer": "本合同体检基于当前已覆盖之香港/内地公开法定规则初筛，竞业限制、违约金及股权等复杂商事条款须交执业律师复核，不构成正式法律意见。",
    }
