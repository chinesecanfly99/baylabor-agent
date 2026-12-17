"""Contract X-Ray & Redlining Agent (Module 2 — High-Frequency B-End Flagship Innovation).

Accepts REAL uploaded `.docx`, `.pdf`, `.txt` contracts or termination notices, runs Local PII
Privacy Vault masking first, inspects every clause against 2025–2026 HK Cap.57/Cap.608 & PRC
Labor Law rules, highlights toxic/outdated clauses in red, and produces ready-to-use compliant
clause rewrites + a full revised 2026 compliant contract download!
"""
from __future__ import annotations

import io
import re
from typing import Any

from .privacy_vault import EphemeralPrivacyVault


SAMPLE_HK_LEGACY_CONTRACT = """雇佣合约（香港 2023 旧版模板 — 含多项 2025/2026 已违法过时条款）
EMPLOYMENT CONTRACT (2023 Legacy Template — BayTech Innovation Limited)

第1条 雇佣身份与薪资
员工姓名：陈大文，香港身份证：A123456(7)，受雇于 BayTech Innovation Limited 担任高级产品专员，月基本薪金 HKD 28,000，另每月固定发放岗位津贴 HKD 4,000。

第2条 强积金与遣散费对冲条款
本公司郑重保留权利：如日后发生裁员或终止雇佣，本公司有权使用雇主强制性强积金供款（ERMC）累算权益全额抵销雇员所有遣散费及长期服务金（含 2025 年 5 月 1 日之后之服务年资）。

第3条 兼职及连续性合约资格
所有兼职或排班员工必须连续 4 周且每周工时均达到 18 小时或以上（418 规则），凡任一周工时低于 18 小时者一律不构成连续性合约，不享有法定有薪年假及疾病津贴。

第4条 最低时薪与薪酬核算
兼职人员统一按每小时 HKD 41.0 计薪；计算代通知金及未休年假薪酬时，仅按基本底薪计算，所有每月固定岗位津贴与佣金一律不计入平均工资。

第5条 即时解雇与尾薪结算时限
若员工连续两月业绩未达 KPI 指标或迟到满三次，本公司有权依据即时解雇条款无需通知亦无需支付代通知金立即解雇；雇员离职后，所有未付工资及代通知金将于终止合约后 30 日内随下月发薪日统一结算。

第6条 未休年假处理
雇员每年法定有薪年假须于当年 12 月 31 日前休完，逾期未休之法定年假一律自动清零作废，离职时不予折现补偿。
"""


REDLINE_RULES: list[dict[str, Any]] = [
    {
        "rule_id": "HK_RL_01_POST_MPF_OFFSET",
        "jurisdiction": "HK",
        "severity": "P0_CRITICAL",
        "pattern": re.compile(r"(?:强制性?强积金|強制性?強積金|ERMC|mandatory\s+MPF).{0,35}(?:全额抵销|全額抵銷|全部对冲|全部對沖|抵销.{0,15}2025|offset\s+all)", re.IGNORECASE),
        "title": "严重违法：2025-05-01 取消强积金对冲后严禁以 ERMC 抵销转制后遣散费/长服金",
        "statute_ref": "香港《僱傭條例》Cap.57 s.31G & s.31IA（2025-05-01 生效）",
        "reason": "2023 旧合同常见的「全额强积金对冲」条款自 2025 年 5 月 1 日起对转制后服务年资彻底失效且违法，继续沿用将导致劳工处检控及现金全额补付。",
        "compliant_rewrite": "【2026 合规修订条款】遣散费及长期服务金严格遵循 2025 年 5 月 1 日生效之取消强积金对冲安排：2025 年 5 月 1 日前之转制前部分按转制前月薪核算并可合法以雇主强制性供款（ERMC）对冲；2025 年 5 月 1 日及之后之转制后部分按最后月薪核算，严禁使用 ERMC 对冲，由本公司另行现金支付（雇主自愿供款 ERVC 除外）。",
    },
    {
        "rule_id": "HK_RL_02_OUTDATED_418",
        "jurisdiction": "HK",
        "severity": "P0_CRITICAL",
        "pattern": re.compile(r"(?:418|每周.{0,8}18\s*小时|每週.{0,8}18\s*小時|18\s*hours\s+per\s+week).{0,35}(?:连续性合约|連續性合約|不构成|不享有|continuous\s+contract)", re.IGNORECASE),
        "title": "条款已过期违法：旧「418」已于 2026-01-18 被「468」连续性合约新规取代",
        "statute_ref": "《2025年僱傭（修訂）條例》Cap.57 第一附表（2026-01-18 生效）",
        "reason": "自 2026 年 1 月 18 日起，只要连续受雇 4 周且「每周 ≥17 小时」或「连续 4 周累计 ≥68 小时」即构成连续性合约。继续按旧 18 小时条款克扣法定年假与病假属违法行为。",
        "compliant_rewrite": "【2026 合规修订条款】依 2026 年 1 月 18 日生效之连续性合约「468」新规：雇员连续受雇满 4 周，且满足每周工时 ≥17 小时或连续 4 周累计工时 ≥68 小时，即依法享有连续性合约下全部法定假期、有薪年假及疾病津贴。",
    },
    {
        "rule_id": "HK_RL_03_BELOW_SMW_2026",
        "jurisdiction": "HK",
        "severity": "P0_CRITICAL",
        "pattern": re.compile(r"(?:时薪|時薪|每小时|每小時|hourly\s+rate)\s*(?:HKD|HK\$|\$)?\s*(3\d(?:\.\d+)?|4[012](?:\.\d+)?|43\.0)\b", re.IGNORECASE),
        "title": "涉嫌刑事违规：约定兼职时薪低于 2026 香港法定最低工资（HKD 43.1/小时）",
        "statute_ref": "香港《最低工資條例》Cap.608（2026-05-01 生效 HKD 43.1/小时）",
        "reason": "香港法定最低工资已按年检机制于 2026 年 5 月 1 日调升至每小时 HKD 43.1（工时纪录豁免上限 HKD 17,600/月），低于法定标准支付工资属刑事罪行。",
        "compliant_rewrite": "【2026 合规修订条款】所有全职及兼职雇员时薪不得低于生效中之香港法定最低工资（2026 年 5 月 1 日起为 HKD 43.1/小时），并按年度检讨自动调整；月薪低于 HKD 17,600 者本公司依法完整保存总工时纪录。",
    },
    {
        "rule_id": "HK_RL_04_713_EXCLUSION",
        "jurisdiction": "HK",
        "severity": "P1_HIGH",
        "pattern": re.compile(r"(?:仅按基本底薪|僅按基本底薪|仅按基本工资|津贴.{0,12}不计入|佣金.{0,12}不计入|exclude.{0,15}allowance)", re.IGNORECASE),
        "title": "高危违规：排除固定津贴/佣金违反香港「713 条例」12 个月平均工资基数",
        "statute_ref": "《僱傭條例》Cap.57 s.2 / s.7 / s.41AA（713 平均工资条款）",
        "reason": "固定发放的岗位津贴及属于工资定义的佣金依法必须计入过去 12 个月平均工资，用于核算代通知金、法定假日薪酬及年假薪酬，单方约定“仅按底薪算”依法无效。",
        "compliant_rewrite": "【2026 合规修订条款】代通知金、法定假期及未休年假薪酬严格依据《僱傭條例》过去 12 个月平均每日/每月工资（713 条例）计算，依法包含基本薪金、固定津贴及属工资性质之佣金。",
    },
    {
        "rule_id": "HK_RL_05_UNLAWFUL_SUMMARY_DISMISSAL",
        "jurisdiction": "HK",
        "severity": "P0_CRITICAL",
        "pattern": re.compile(r"(?:业绩未达|業績未達|KPI|迟到|遲到).{0,25}(?:即时解雇|即時解僱|无需通知|無需通知|无需支付代通知金|summary\s+dismissal)", re.IGNORECASE),
        "title": "严重违法：将一般 KPI 不达标/迟到扩权为 s.9「无赔偿即时解雇」",
        "statute_ref": "香港《僱傭條例》Cap.57 s.9 & s.70（减损法定权利条款无效）",
        "reason": "s.9 即时解雇仅限于故意抗命、严重不当行为、欺诈或惯常严重疏忽。凭一般 KPI 不达标即时解雇在劳资审裁处几乎必败，将反赔代通知金与诉讼费。",
        "compliant_rewrite": "【2026 合规修订条款】即时解雇严格限于《僱傭條例》第 9 条规定之严重过失情形并须经书面纪律调查留痕；一般绩效未达预期之终止雇佣，须按合约及第 7 条给予完整通知期或支付代通知金。",
    },
    {
        "rule_id": "HK_RL_06_7DAY_PAY_VIOLATION",
        "jurisdiction": "HK",
        "severity": "P0_CRITICAL",
        "pattern": re.compile(r"(?:终止合约后|終止合約後|离职后|離職後).{0,25}(?:15\s*[天日]|30\s*[天日]|下月发薪日|下月發薪日|次月|30\s*days)", re.IGNORECASE),
        "title": "触犯刑事死线：尾薪拖至 30 日或下月发薪日违反「7 天结薪」强制规定",
        "statute_ref": "香港《僱傭條例》Cap.57 s.25（终结雇佣 7 天内支付）",
        "reason": "雇主须于合约终止后 7 天内清付欠薪、代通知金及未休年假薪酬（遣散费另计），故意及无合理辩解逾期即构成刑事罪行。",
        "compliant_rewrite": "【2026 合规修订条款】本公司依法于雇佣合约终止日起计 7 天内，一次性清付所有应得工资、代通知金及未休法定年假薪酬（遣散费则于雇员书面申索后 2 个月内依法结清）。",
    },
    {
        "rule_id": "HK_RL_07_ANNUAL_LEAVE_FORFEIT",
        "jurisdiction": "BOTH",
        "severity": "P1_HIGH",
        "pattern": re.compile(r"(?:未休.{0,8}年假|法定年假).{0,25}(?:清零|作废|作廢|不予折现|不予補償|forfeit)", re.IGNORECASE),
        "title": "违规条款：法定有薪年假严禁「年底自动清零作废」或离职不予折现",
        "statute_ref": "香港 Cap.57 s.41AA / 内地《职工带薪年休假条例》第5条",
        "reason": "雇主负有统筹安排法定年假的法定义务，不得以单方「逾期作废」条款剥夺法定年假权益及离职折现薪酬。",
        "compliant_rewrite_hk": "【2026 合规修订条款】法定有薪年假（香港按连续受雇年资 7–14 天递进）由公司依法统筹安排休假；未休之法定年假离职时依法按 Cap.57 过去 12 个月平均日薪折算薪酬支付。",
        "compliant_rewrite_prc": "【2026 合规修订条款】法定带薪年休假（按累计工作年限 5–15 天）由用人单位统筹安排；确因工作需要未安排且劳动者未休之法定年休假，依法按《职工带薪年休假条例》折算支付未休年假工资报酬。",
        "compliant_rewrite": "【2026 合规修订条款】法定有薪年假由用人单位依法统筹安排；未休法定年假依法折算薪酬，不得约定自动清零作废。",
    },
    {
        "rule_id": "PRC_RL_08_SOCIAL_INSURANCE_WAIVER",
        "jurisdiction": "PRC",
        "severity": "P0_CRITICAL",
        "pattern": re.compile(r"(?:自愿放弃|自願放棄|不缴纳|不繳納).{0,10}(?:社保|社会保险|社會保險)", re.IGNORECASE),
        "title": "严重违法（内地）：「员工自愿放弃社保」条款依法绝对无效",
        "statute_ref": "《社会保险法》第58条 & 《最高法劳动争议司法解释（二）》",
        "reason": "缴纳社会保险系法定强制义务，即使员工签字放弃亦属无效；不仅面临补缴与滞纳金，员工还可据此被迫解除并主张经济补偿金 N。",
        "compliant_rewrite": "【2026 合规修订条款】用人单位与劳动者依法在入职 30 日内共同办理社会保险登记并按实际工资基数足额缴纳法定社会保险。",
    },
]


def parse_uploaded_file_bytes(filename: str, content_bytes: bytes) -> str:
    """Extract clean UTF-8 text from real uploaded `.docx`, `.pdf`, or `.txt` files."""
    low = filename.lower()
    if low.endswith(".docx"):
        import docx
        d = docx.Document(io.BytesIO(content_bytes))
        parts = [p.text.strip() for p in d.paragraphs if p.text.strip()]
        for tbl in d.tables:
            for row in tbl.rows:
                parts.append(" | ".join(c.text.strip() for c in row.cells if c.text.strip()))
        return "\n".join(parts)
    if low.endswith(".pdf"):
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(content_bytes))
        return "\n".join((page.extract_text() or "").strip() for page in reader.pages)
    return content_bytes.decode("utf-8", errors="replace")


def _detect_contract_jurisdiction(text: str, requested: str = "AUTO") -> str:
    if requested in ("HK", "PRC"):
        return requested
    has_hk = bool(re.search(r"(?:香港|Hong\s*Kong|HKD|HK\$|強積金|强积金|MPF|Cap\.?\s*57|僱傭條例|雇佣条例|418|468)", text, re.IGNORECASE))
    has_prc = bool(re.search(r"(?:中华人民共和国|中国内地|深圳|广州|北京|上海|杭州|人民币|RMB|CNY|社会保险|社保|公积金|劳动合同法)", text, re.IGNORECASE))
    if has_prc and not has_hk:
        return "PRC"
    if has_hk and not has_prc:
        return "HK"
    if has_hk and has_prc:
        return "BOTH"
    return "BOTH"


def analyze_and_redline_contract(
    raw_text: str,
    filename: str = "contract.txt",
    jurisdiction: str = "AUTO",
) -> dict[str, Any]:
    """Run Local PII Vault + Jurisdiction-Filtered Clause-by-Clause X-Ray Redlining + Compliant Rewrite."""
    vault = EphemeralPrivacyVault()
    masked_text = vault.sanitize_and_mask(raw_text)
    resolved_juris = _detect_contract_jurisdiction(masked_text, jurisdiction)

    # Split into logical paragraphs / clauses
    raw_blocks = [b.strip() for b in re.split(r"\n{2,}|(?=\n第[一二三四五六七八九十\d]+条)", masked_text) if b.strip()]
    if len(raw_blocks) <= 1:
        raw_blocks = [line.strip() for line in masked_text.splitlines() if line.strip()]

    active_rules = [
        r for r in REDLINE_RULES
        if resolved_juris == "BOTH" or r["jurisdiction"] in (resolved_juris, "BOTH")
    ]

    clauses: list[dict[str, Any]] = []
    rewritten_blocks: list[str] = []
    p0_count = 0
    p1_count = 0

    for idx, block in enumerate(raw_blocks, 1):
        hits = []
        for rule in active_rules:
            if rule["pattern"].search(block):
                if resolved_juris == "PRC" and "compliant_rewrite_prc" in rule:
                    rw = rule["compliant_rewrite_prc"]
                    st_ref = "内地《职工带薪年休假条例》第5条"
                elif resolved_juris == "HK" and "compliant_rewrite_hk" in rule:
                    rw = rule["compliant_rewrite_hk"]
                    st_ref = "香港《僱傭條例》Cap.57 s.41AA"
                else:
                    rw = rule["compliant_rewrite"]
                    st_ref = rule["statute_ref"]
                hits.append({
                    "rule_id": rule["rule_id"],
                    "jurisdiction": rule["jurisdiction"] if rule["jurisdiction"] != "BOTH" else resolved_juris,
                    "severity": rule["severity"],
                    "title": rule["title"],
                    "statute_ref": st_ref,
                    "reason": rule["reason"],
                    "compliant_rewrite": rw,
                })
                if rule["severity"] == "P0_CRITICAL":
                    p0_count += 1
                else:
                    p1_count += 1

        status = "TOXIC_REDLINE" if any(h["severity"] == "P0_CRITICAL" for h in hits) else ("WARNING" if hits else "CLEAN")
        clauses.append({
            "clause_index": idx,
            "status": status,
            "masked_clause_text": block,
            "findings": hits,
        })
        if hits:
            header_line = block.splitlines()[0] if block.splitlines() else f"第{idx}条"
            merged_rewrites = "\n".join(h["compliant_rewrite"] for h in hits)
            rewritten_blocks.append(f"{header_line}\n{merged_rewrites}")
        else:
            rewritten_blocks.append(block)

    score = max(0, 100 - p0_count * 18 - p1_count * 9)
    grade = "🔴 高危过时合同（严禁继续签署！）" if p0_count > 0 else ("🟡 存在合规瑕疵（建议修订）" if p1_count > 0 else "🟢 按已检查规则未见高危违规（非全面法律审阅）")

    return {
        "filename": filename,
        "jurisdiction": resolved_juris,
        "compliance_score": score,
        "grade": grade,
        "total_clauses": len(clauses),
        "p0_critical_count": p0_count,
        "p1_high_count": p1_count,
        "pii_redacted_count": sum(vault.counters.values()),
        "clauses": clauses,
        "full_compliant_contract_2026": "\n\n".join(rewritten_blocks),
    }
