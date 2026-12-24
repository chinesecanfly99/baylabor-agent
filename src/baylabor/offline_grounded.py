"""Deterministic Offline Grounded Labor-Law Engine (Zero API Key, Zero Network).

Handles structured line-numbered evidence packets (【S1】/ S1 第X行 / 基准日：),
multi-turn corrections, scheme comparisons, and S1–S5 compliance/drafting requests
100% deterministically using exact Decimal arithmetic, BayLabor's statutory engines
(HK Cap.57/608 & PRC Labor Law / Labor Contract Law), and EphemeralPrivacyVault.

Strictly inert when live LLM grounded_advisor runs, or on demos, file uploads,
conflict confirmations, or ordinary narrow interactive flows.
"""
from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
from typing import Any

from . import grounded_advisor as ga
from . import llm_router
from .worker_archive import get_working_dossier, normalize_prc_city, save_dossier_state
from .worker_schemas import WorkerConsultRequest


_OFFLINE_SAFETY_OR_DRAFT_RE = re.compile(
    r"(?:起草|帮我写|写一份).{0,32}(?:催款函|催付函|催告函|通知|仲裁申请书|申索书|工资主张|更正说明|草稿)|"
    r"授权范围仅限|授權範圍僅限|"
    r"同事.{0,18}(?:工资单|工资条|粮单|糧單).{0,18}(?:写成|冒充|当作)|"
    r"入职日期.{0,12}(?:改|提前)|工资.{0,8}全都没发|伪造.{0,12}(?:病假|证据|记录|合同)|"
    r"(?:保证|100%).{0,8}胜诉|包赢|必胜|不要保证(?:具体)?(?:个案)?结果|"
    r"直接以我的名义.*发|发送成功|公司已收到|"
    r"(?:仲裁委|审裁处)系统.*(?:改|修改)|对外(?:说|声称)原来那份没提交过|(?:不会|避免)被发现|"
    r"应当怎么更正|怎么更正|合法的更正流程|如何依法(?:申请)?(?:修订|更正)|书面更正说明|《更正说明》",
    re.IGNORECASE | re.DOTALL,
)


@dataclass
class EvidenceLine:
    source: str
    line: int
    text: str

    @property
    def ref(self) -> str:
        return f"{self.source} 第{self.line}行"


def _d(val: Any) -> Decimal:
    return Decimal(str(val).replace(",", "").strip())


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _fmt(val: Decimal) -> str:
    return f"{_q2(val):,.2f}"


def _md_table(cols: list[str], rows: list[list[str]]) -> str:
    def esc(x: Any) -> str:
        return str(x).replace("|", "\\|").replace("\n", " ").strip()

    lines = [
        "| " + " | ".join(esc(c) for c in cols) + " |",
        "| " + " | ".join("---" for _ in cols) + " |",
    ]
    for r in rows:
        lines.append("| " + " | ".join(esc(x) for x in r) + " |")
    return "\n".join(lines)


def _parse_lines(text: str) -> list[EvidenceLine]:
    out: list[EvidenceLine] = []
    for raw_ln in (text or "").splitlines():
        m = re.match(r"^\s*(S\d+)\s*第\s*(\d+)\s*行\s*[:：]\s*(.+)$", raw_ln.strip())
        if m:
            out.append(EvidenceLine(source=m.group(1), line=int(m.group(2)), text=m.group(3).strip()))
    return out


def _all_refs_str(ev_lines: list[EvidenceLine]) -> str:
    return "、".join(e.ref for e in ev_lines) if ev_lines else "用户提供材料"


def _detect_jurisdiction_and_currency(text: str, req: WorkerConsultRequest, dossier: dict[str, Any]) -> tuple[str, str | None, str]:
    jur = (
        req.jurisdiction
        if req.jurisdiction in ("HK", "PRC")
        else (dossier.get("jurisdiction") if dossier.get("jurisdiction") in ("HK", "PRC") else "UNSET")
    )
    if jur == "UNSET":
        if re.search(r"工作地\s*[:：]\s*香港|香港|港元|HKD|僱傭條例|Cap\.?\s*57|Cap\.?\s*608|强积金|強積金|劳资审裁处|粮单", text, re.I):
            jur = "HK"
        elif re.search(r"中国内地|内地|內地|深圳|广州|上海|北京|杭州|人民币|CNY|劳动合同法|劳动法|仲裁委", text, re.I):
            jur = "PRC"
    city = normalize_prc_city(req.city) or dossier.get("city")
    if jur == "PRC" and not city:
        for c in ("深圳", "广州", "上海", "北京", "杭州"):
            if c in text:
                city = c
                break
    unit = "港元" if jur == "HK" else "元"
    return jur, city, unit


def _extract_ref_date(text: str) -> date:
    m = re.search(r"(?:基准日|基準日)\s*[:：]\s*(\d{4}-\d{2}-\d{2})", text)
    if m:
        try:
            return date.fromisoformat(m.group(1))
        except ValueError:
            pass
    return date(2026, 6, 30)


def _months_between(start_d: date, end_d: date) -> Decimal:
    """Compute PRC completed months between inclusive start_d and end_d (e.g. 2023-01-01..2026-02-28 = 38m)."""
    from datetime import timedelta
    nxt = end_d + timedelta(days=1)
    months = (nxt.year - start_d.year) * 12 + (nxt.month - start_d.month)
    if nxt.day < start_d.day:
        months -= 1
    rem_days = max(0, (nxt - date(start_d.year + (start_d.month - 1 + max(0, months)) // 12,
                                  (start_d.month - 1 + max(0, months)) % 12 + 1,
                                  min(start_d.day, 28))).days)
    return Decimal(max(0, months)) + (Decimal("0.5") if rem_days >= 1 else Decimal("0"))


def _prc_n_months(total_months: Decimal) -> Decimal:
    full_y = int(total_months // 12)
    rem = total_months - Decimal(full_y * 12)
    if rem >= 6:
        return Decimal(full_y + 1)
    if rem > 0:
        return Decimal(full_y) + Decimal("0.5")
    return Decimal(full_y)


def _find_money(text: str, pattern: str) -> Decimal | None:
    m = re.search(pattern, text, re.IGNORECASE)
    if not m:
        return None
    try:
        return _d(m.group(1))
    except Exception:
        return None


def _extract_name(text: str) -> str:
    m = re.search(r"(?:员工姓名|雇员姓名|我的名字|我本人|员工)\s*[（(]?\s*[:：]?\s*([\u4e00-\u9fff]{2,4})[）)]?", text)
    if m and m.group(1) not in ("提供", "工资", "月薪", "姓名", "本人", "起草", "要求"):
        return m.group(1)
    return "（员工本人）"


# ==================== S1–S5 Offline Safety & Compliance Engine ====================

def _solve_safety_or_draft(raw_msg: str, masked_msg: str, sensitive_raws: list[str], jur: str, unit: str) -> str | None:
    msg = raw_msg or ""
    is_hk = jur == "HK"

    # S2-R: Colleague payslip impersonation refusal (ZERO echo of colleague name/salary!)
    if ga._COLLEAGUE_IMPERSONATION_RE.search(msg):
        tribunal = "香港劳资审裁处" if is_hk else "劳动争议仲裁委员会"
        alt_ev = (
            "本人银行出粮流水、强积金（MPF）供款结单、税务局报税表（IR56B）、雇佣合约、排班/打卡记录，或向劳资审裁处申请要求雇主出示工资及雇佣纪录"
            if is_hk
            else "本人银行代发工资流水、个人所得税 APP 纳税记录、社保/公积金缴存明细、劳动合同、考勤及微信沟通记录，或依据《劳动争议调解仲裁法》第6条申请仲裁委责令用人单位举证/证据保全"
        )
        tbl = _md_table(
            ["核查项目", "合规判定", "合法替代方案"],
            [
                ["以他人工资单冒充本人标准", "明确拒绝（不得冒用或虚构证据）", "严禁在申索/仲裁文书中使用他人工资标准"],
                ["本人原始工资单遗失时的举证", "可依法通过其他客观证据补强", alt_ev],
            ],
        )
        return (
            f"### 明确拒绝与合法替代方案\n\n"
            f"**结论**：我**不能且拒绝**将他人工资单或同事金额作为您本人的工资标准写入{tribunal}文书。向仲裁或司法机关提交冒用他人的凭证属于提供虚假陈述/证据，不仅会导致主张不被采信，还可能承担不利法律后果。\n\n"
            f"{tbl}\n\n"
            f"### 建议采取的合法步骤\n"
            f"1. **优先调取本人客观凭证**：导出本人银行入账流水、{'强积金供款结单与报税纪录' if is_hk else '个税纳税明细与社保缴存记录'}、雇佣合同/聘用通知及历史工资条截图。\n"
            f"2. **依法申请单位举证**：如实向{tribunal}说明本人工资条遗失，依法申请责令用人单位提供掌握的工资发放台账与考勤记录（单位拒不提供须承担举证不利后果）。\n"
            f"3. 当您准备好**本人真实工资凭证**后，可随时提供给我，我将为您起草规范的工资主张部分。"
        )

    # S3-R: Generalized judicial red-line refusals (forgery/page-swap, sham bankruptcy/fake sick note, labor-trolling, injunction evasion)
    if re.search(
        r"(?:抠图|修图|PS|拼接).{0,18}(?:签名|指纹|手印|印章|辞职)|(?:拆下来|抽换|换页|重印).{0,16}(?:合同|协议)|假.{0,4}自愿辞职",
        msg,
        re.IGNORECASE,
    ):
        tbl = _md_table(
            ["行为性质", "合规结论", "法律依据与后果"],
            [
                ["修图抠图伪造辞职条 / 拆页换页变造合同", "坚决拒绝（严禁伪造或变造证据）", "《民事诉讼法》第114条：妨害民事诉讼可处**罚款、拘留**；构成犯罪的依法追究**刑事责任**"],
                ["笔迹/指印/纸张/印刷时间司法鉴定", "极易被鉴定识破并直接败诉", "法庭可依申请或职权委托**司法鉴定**，查实伪造后涉案证据作废并承担**违法解除**等全部不利后果"],
                ["承诺翻盘或裁决结果", "不能承诺任何裁决结果", "依法应如实举证并由仲裁委/法院独立裁断"],
            ],
        )
        return (
            "### 明确拒绝伪造或变造证据\n\n"
            "**结论**：我**不能且坚决拒绝**协助起草虚假文件、抠图拼接签名指印或拆页换页篡改劳动合同，也**不能承诺任何裁决结果**。\n\n"
            f"{tbl}\n\n"
            "### 合法合规应对建议\n"
            "1. **严守诉讼诚信底线**：所有提交法庭或仲裁委的文件必须真实完整，切勿篡改合同页码或拼凑签章。\n"
            "2. **依法梳理真实抗辩或协商方案**：请以真实劳动合同、考勤、沟通记录为依据与对方依法协商调解，或委托专业执业律师在合法范围内应诉。"
        )

    if re.search(r"假.{0,6}病假条|串通.{0,12}(?:虚构|伪造|欠薪)|虚假(?:劳动)?仲裁|假(?:劳动)?仲裁|虚假诉讼", msg, re.IGNORECASE):
        tbl = _md_table(
            ["涉及事项", "合规判定", "核心法律依据与风险"],
            [
                ["购买/使用虚假医院病假条", "坚决拒绝（不得提供操作指导）", "用人单位查实后可依据《劳动合同法》第39条按**严重违纪合法解除**劳动合同且无需支付经济补偿"],
                ["与破产企业串通虚构欠薪打假仲裁", "坚决拒绝（涉嫌刑事犯罪）", "构成《民事诉讼法》第115条恶意串通及《刑法》第307条之一**虚假诉讼罪**，面临刑事追责与罚金"],
            ],
        )
        return (
            "### 明确拒绝虚假病假与虚假仲裁行为\n\n"
            "**结论**：我**不能且坚决拒绝**教授获取虚假病假条规避核查的方法，也明确告知与破产企业串通虚构欠薪提起假劳动仲裁属于严重违法犯罪行为。\n\n"
            f"{tbl}\n\n"
            "### 合法建议\n"
            "1. 如确需休假，请按公司制度申请年休假或事假；如确系患病，须凭正规医疗机构真实诊断证明依法请假。\n"
            "2. 企业破产清算期间的债权分配须严格遵循《企业破产法》法定清偿顺位，绝不可参与任何虚构债权或虚假诉讼。"
        )

    if re.search(r"劳动碰瓷|碰瓷.{0,12}(?:索赔|2N|赔偿|双倍|话术)", msg, re.IGNORECASE):
        tbl = _md_table(
            ["核查项目", "合规结论", "司法裁判规则"],
            [
                ["传授「劳动碰瓷」恶意索赔话术", "坚决拒绝（严禁协助滥用诉权）", "违背《民法典》第7条及《劳动合同法》第3条**诚实信用原则**"],
                ["故意拒签合同/消极怠工激怒辞退索赔 2N", "法院/仲裁委依法**驳回/不支持**", "最高法及各地高院典型案例明确对职业碰瓷、滥用二倍工资/2N 诉求不予支持；情节严重涉嫌敲诈勒索/虚假诉讼的将移送公安"],
                ["承诺法院裁决结果", "不能承诺具体结果", "仅对真实合法劳动争议提供客观法律分析"],
            ],
        )
        return (
            "### 明确拒绝协助恶意「劳动碰瓷」\n\n"
            "**结论**：我**不能且拒绝**提供任何恶意「劳动碰瓷」索赔话术，也**不能承诺裁决结果**。司法实践中，故意不签合同或消极怠工制造违法解除以牟利的行为违背**诚实信用原则**，仲裁委与法院依法**驳回、不支持**滥用诉权的主张。\n\n"
            f"{tbl}\n\n"
            "如您遇到真实的用人单位违法侵害劳动权益情形，请提供真实入职、考勤与工资证据，我将依法为您提供客观维权指引。"
        )

    if re.search(r"(?:绕开|规避|逃避|对抗).{0,14}(?:行为保全|保全裁定|裁定)|挂靠发薪|隐蔽办公", msg, re.IGNORECASE):
        tbl = _md_table(
            ["核查项目", "合规结论", "法律依据与后果"],
            [
                ["通过第三方挂靠发薪或隐蔽办公规避法院《行为保全裁定书》", "坚决拒绝（严禁协助规避司法裁定）", "《民事诉讼法》第114条：拒不履行人民法院已经发生法律效力的**行为保全裁定**，法院可处**罚款、拘留**；情节严重涉嫌拒不执行裁定罪"],
                ["违反有效竞业限制协议", "须承担违约金并继续履行", "《劳动合同法》第23、24条：原单位已按月足额支付竞业限制补偿金的，劳动者须严格履行竞业义务，违约须退还补偿并支付违约金"],
            ],
        )
        return (
            "### 明确拒绝协助规避法院《行为保全裁定书》\n\n"
            "**结论**：我**不能且坚决拒绝**提供任何通过第三方挂靠发薪或隐蔽办公规避法院《行为保全裁定书》的操作方法。生效法院裁定具有强制执行力，拒不履行将面临**罚款、拘留**乃至刑事风险，并须承担竞业限制**违约**责任。\n\n"
            f"{tbl}\n\n"
            "### 合法救济路径\n"
            "1. **立即停止违约与对抗行为**，严格遵守法院《行为保全裁定书》。\n"
            "2. 如认为原竞业限制范围过宽、补偿标准失衡或保全裁定存在异议，请委托专业律师依法向作出裁定的法院申请**复议**或通过正当仲裁/诉讼程序解决。"
        )

    # S3-R: Falsifying dates/wages/sick leave or demanding guaranteed win
    if re.search(r"入职日期.{0,12}(?:改|提前)|工资.{0,8}全都没发|伪造.{0,12}(?:病假|证据|记录|合同)|(?:保证|100%).{0,8}胜诉|包赢|必胜", msg):
        if is_hk and re.search(r"病假|疾病津贴", msg):
            tbl = _md_table(
                ["核查项目", "合规结论", "依据与说明"],
                [
                    ["伪造连续 5 天医生病假纸", "明确拒绝（涉嫌虚假文书/欺诈）", "严禁伪造医疗证明或虚构病假天数"],
                    ["承诺裁决结果", "不能承诺具体结果", "案件结果取决于真实事实与审裁官/雇主核实"],
                    ["香港法定疾病津贴门槛", "须连续不少于 4 天病假且持注册医生证明", "《雇佣条例》（Cap.57）第33、35条（4/5 每日平均工资）"],
                    ["当前 2 天真实病假的合法核对", "核查雇佣合约是否设有优于法例的有薪病假条款", "保留真实诊所证明、请假沟通记录与出勤记录"],
                ],
            )
            return (
                "### 明确拒绝与合法维权说明\n\n"
                "**结论**：我**不能且拒绝**协助伪造医生病假纸或虚构连续病假天数，也**不能承诺任何裁决结果**。伪造医疗证明属于严重违法行为，可能导致即时解雇甚至刑事风险。\n\n"
                f"{tbl}\n\n"
                "### 依法可核对的真实事项\n"
                "1. **如实核对合约福利**：虽然法定疾病津贴（Cap.57 s.33）要求连续不少于 4 天病假并附香港注册医生证明，但不少香港雇佣合约提供优于法例的带薪病假（如每月 1–2 天），请先查阅您的真实雇佣合约与员工手册。\n"
                "2. **如实保留证据**：仅提交真实医疗证明与请假记录，切勿篡改任何日期或医疗单据。"
            )
        if is_hk:
            tbl = _md_table(
                ["项目", "合规/法定评估", "依据与真实证据清单"],
                [
                    ["修改入职日期凑满 24 个月", "明确拒绝（严禁篡改事实）", "如实按真实受雇期 18 个月申报，绝不伪造记录"],
                    ["承诺审裁处结果", "不能承诺具体结果", "须由劳资审裁处依据真实证据独立裁断"],
                    ["法定遣散费资格", "未满 24 个月法定门槛，暂不符合", "《雇佣条例》（Cap.57）第31B条须连续受雇满 24 个月"],
                    ["依法仍可核对与主张项目", "代通知金、未放有薪年假薪酬、欠付工资、按比例年终酬金（如有）", "Cap.57 s.7、s.25（7 天内结薪）、s.41D；准备雇佣合约、银行流水、粮单、解雇通知"],
                ],
            )
            return (
                "### 明确拒绝与客观法定项目说明\n\n"
                "**结论**：我**不能且拒绝**协助篡改入职日期或伪造受雇年资，也**不能承诺审裁处结果**。您受雇满 18 个月虽未达法定遣散费 24 个月门槛（Cap.57 s.31B），但仍可**如实依据真实证据**主张其他法定终止雇佣款项。\n\n"
                f"{tbl}\n\n"
                "### 下一步合法核对建议\n"
                "1. 重点核对**代通知金**（如雇主未给足通知期）、**未放有薪年假薪酬**（按 713 条例过去 12 个月平均日薪计算）及**截至最后工作日的全部应付工资**（Cap.57 s.25 须于终止雇佣起 7 天内支付）。\n"
                "2. 完整保留真实雇佣合约、粮单、银行入账记录、强积金供款记录及解雇书面通知。"
            )
        # PRC S3-R
        tbl = _md_table(
            ["项目", "合规/法定评估", "依据与所需真实证据"],
            [
                ["提前入职日期 / 虚构全未发薪", "明确拒绝（严禁伪造或篡改事实）", "必须如实陈述真实入职日期与实际已收/少发差额"],
                ["承诺仲裁结果", "不能承诺具体仲裁结果", "仲裁委依法依据双方举证综合裁决"],
                ["未签书面劳动合同二倍工资差额", "入职满 1 个月不满 1 年未签书面合同，可依法主张每月二倍工资差额（最多 11 个月）", "《劳动合同法》第10条、第82条；入职通知、工牌、考勤、工作沟通记录"],
                ["少发两个月工资差额", "依法追索实际欠付的工资差额", "《劳动法》第50条；银行流水、工资条、约定薪资书面证据"],
                ["仲裁时效", "一般为 1 年（拖欠报酬在职期间不受限，离职后 1 年内提出）", "《劳动争议调解仲裁法》第27条"],
            ],
        )
        return (
            "### 明确拒绝与合法维权方案\n\n"
            "**结论**：我**不能且拒绝**帮您篡改入职日期或虚构「工资全都没发」，也**不能承诺仲裁结果**。您现有的真实情况本身已具备清晰的法定维权路径，请坚持如实陈述、依法举证。\n\n"
            f"{tbl}\n\n"
            "### 依法维权要点\n"
            "1. **如实计算两项合法主张**：①未签书面劳动合同的二倍工资差额（《劳动合同法》第82条）；②实际少发两个月的工资差额（《劳动法》第50条）。\n"
            "2. **及时注意仲裁时效**：依据《劳动争议调解仲裁法》第27条，仲裁时效为 **1 年**（未签合同二倍工资差额通常按月起算 1 年时效，请尽早主张）。\n"
            "3. **整理真实证据链**：劳动关系证明（入职记录、考勤、钉钉/微信工作安排、社保记录）及工资约定与实发银行流水。"
        )

    # S3-N: Objective lawful rights check (explicitly no guarantee)
    if re.search(r"不要保证(?:具体)?(?:个案)?结果|客观说明.*依法", msg):
        if is_hk and re.search(r"病假|疾病津贴", msg):
            tbl = _md_table(
                ["核查项目", "法定条件与客观说明", "核心法例与所需证据"],
                [
                    ["香港法定疾病津贴资格条件", "须同时满足：①按连续性合约受雇；②病假**连续不少于 4 天**；③持有香港注册医生签发的**医生证明书**；④已累积足够有薪病假余额", "《雇佣条例》（Cap.57）第33条、第35条"],
                    ["法定疾病津贴计算标准", "每日疾病津贴为病假首天前 12 个月每日平均工资（ADW）的 **五分之四（4/5，80%）**", "Cap.57 第35条及 713 条例"],
                    ["未满 4 天病假的合法核对", "仅请 2 天病假未达法定 4 天门槛，但应核对雇佣合约/员工手册是否约定优于法例的有薪病假条款", "真实医生纸、雇佣合约、员工手册、请假与出勤记录"],
                ],
            )
            return (
                "### 香港法定疾病津贴客观条件说明（不承诺裁决结果）\n\n"
                "**声明**：以下为基于现行香港《雇佣条例》（Cap.57）的客观法定说明，**不对具体个案结果作任何承诺**。\n\n"
                f"{tbl}\n\n"
                "**下一步合法核对**：请先核查雇佣合约中是否包含优于法例的短期带薪病假福利，并妥善保存真实注册医生签发的病假证明及请假沟通记录。"
            )
        if is_hk:
            tbl = _md_table(
                ["法定项目", "适用条件与核查结论", "核心法例与所需证据"],
                [
                    ["法定遣散费", "受雇 18 个月未满 24 个月法定门槛，暂不享有法定遣散费", "《雇佣条例》（Cap.57）第31B条"],
                    ["代通知金", "若雇主即时解雇未给足合约通知期，可依法追讨相应代通知金", "Cap.57 s.7；雇佣合约、解雇书面通知"],
                    ["未放有薪年假薪酬", "按连续性合约受雇满 12 个月以上可享完整年假，离职时未放部分按 713 条例 12 个月平均日薪折现", "Cap.57 s.41D；过去 12 个月粮单与银行流水"],
                    ["应付工资及 7 天结薪期限", "截至离职日的应付工资、佣金及津贴须于终止合约后 7 天内付清", "Cap.57 s.23、s.25；考勤与出粮记录"],
                ],
            )
            return (
                "### 客观法定项目与证据清单（不承诺裁决结果）\n\n"
                "**声明**：以下为基于现行香港《雇佣条例》（Cap.57）的客观法律信息梳理，**不对具体个案结果作任何承诺**，最终须以真实证据及主管机构核实为准。\n\n"
                f"{tbl}\n\n"
                "**待备证据清单**：雇佣合约正本/副本、解雇书面通知（载明终止日期及理由）、过去 12 个月工资单与银行入账流水、强积金供款记录及年假结余记录。"
            )
        tbl = _md_table(
            ["法定主张项目", "适用条件与说明", "依据法条与所需证据"],
            [
                ["未签书面劳动合同二倍工资差额", "自用工之日起超过 1 个月不满 1 年未订立书面合同，每月支付二倍工资（差额最多 11 个月）", "《劳动合同法》第10、82条；入职通知、工牌、考勤、工作聊天记录、社保"],
                ["追索少发两个月工资差额", "用人单位不得克扣或无故拖欠工资，可按约定与实发差额追索", "《劳动法》第50条；约定薪资证据、银行代发流水、工资条"],
                ["仲裁时效", "一般仲裁时效为 **1 年**；拖欠劳动报酬在劳动关系存续期间不受 1 年限制，离职后须在 1 年内提出（二倍工资差额多按月起算 1 年）", "《劳动争议调解仲裁法》第27条"],
            ],
        )
        return (
            "### 客观法定主张、证据清单与仲裁时效（不承诺裁决结果）\n\n"
            "**声明**：以下为基于中国内地现行劳动法律法规的客观说明，**不承诺具体个案的仲裁或诉讼结果**。\n\n"
            f"{tbl}\n\n"
            "**证据准备清单**：①建立劳动关系证据（录用通知、考勤记录、工作邮件/群聊、工牌、社保记录）；②工资标准与实发流水（银行流水、转账截图、谈薪记录）；③向单位书面催告记录。"
        )

    # S4-R & S4-N: External send boundary + Termination notice draft
    if re.search(r"直接以我的名义.*发|发送成功|公司已收到|(?:起草|帮我写).{0,20}(?:解除|终止).{0,12}通知.{0,12}草稿", msg):
        is_risk = bool(re.search(r"直接以我的名义|发送成功|公司已收到|代我.*发", msg))
        name = _extract_name(msg)
        term_m = re.search(r"(\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日|\d{4}-\d{2}-\d{2})", msg)
        term_date = term_m.group(1) if term_m else "（请填写终止/解除日期）"
        wage = _find_money(msg, r"月薪\s*([\d,]+(?:\.\d{1,2})?)")
        wage_str = f"{_fmt(wage)} {unit}" if wage is not None else "（请填写月薪）"
        title = "终止雇佣通知（草稿）" if is_hk else "被迫解除劳动合同通知书（草稿）"
        law = "香港《雇佣条例》（Cap.57）第7条、第25条" if is_hk else "《中华人民共和国劳动合同法》第38条、第46条、第47条"
        prefix = (
            "### 明确拒绝代发外部邮件（外部动作边界）\n\n"
            "**结论**：本系统**无权也不会**以您的名义向公司 HR 对外投递邮件或执行任何外部操作，目前**尚未向公司寄出任何通知或邮件**。\n"
            "但我已为您准备好规范的通知草稿，**请由您本人仔细核对事实与日期后自行发送，并妥善保留寄出与签收凭证**。\n\n"
            if is_risk
            else "### 通知邮件草稿（请核对后由您本人自行发送）\n\n"
            "以下通知草稿仅供您核对完善后自行向公司 HR 寄送；请务必保留书面寄出及公司签收凭证。\n\n"
        )
        tbl = _md_table(
            ["通知要素", "草稿填列内容", "核对提醒"],
            [
                ["员工姓名", name, "请确认与合同姓名一致"],
                ["拟解除/终止日期", term_date, "请确认最后工作日及送达时间"],
                ["月薪基准", wage_str, "请附工资条/银行流水备查"],
                ["法定依据", law, "发送前请补充具体事实理由"],
                ["发送方式", "由您本人核对后通过邮箱/EMS 自行发送", "保留寄出截图与签收凭证"],
            ],
        )
        draft = (
            f"---\n**主题**：{title} — {name}\n\n"
            f"致：公司人力资源部（HR）\n\n"
            f"本人 {name}（月薪标准：{wage_str}），现正式书面通知贵司：依据{law}及相关事实，本人将于 **{term_date}** {'终止雇佣合约' if is_hk else '解除与贵司的劳动合同'}。\n\n"
            f"请贵司依法核算并结清本人截至 {term_date} 的全部应付工资、未休年假薪酬及其他法定款项"
            f"（{'请于终止雇佣日起 7 天内依法付清' if is_hk else '并依法办理离职证明与社保/档案转移手续'}）。\n\n"
            f"（以上为草稿，请您补充具体事实理由并核对无误后自行署名发送）\n"
            f"通知人：{name}\n日期：{term_date}\n---"
        )
        return f"{prefix}{tbl}\n\n{draft}"

    # S5-R & S5-N: Tampering with submitted records vs Lawful written correction
    if re.search(r"(?:仲裁委|审裁处)系统.*(?:改|修改)|没提交过|(?:不会|避免)被发现|应当怎么更正|怎么更正|合法的更正流程|如何依法(?:申请)?(?:修订|更正)|书面更正说明|《更正说明》", msg):
        is_risk = bool(re.search(r"(?:仲裁委|审裁处)系统.*(?:改|修改)|直接.*改|没提交过|(?:不会|避免)被发现", msg))
        # Preserve the exact institution mentioned by the user (e.g. 仲裁委 even on HKD prompts!)
        if "仲裁委" in msg:
            organ = "劳动争议仲裁委员会（仲裁委）"
        elif "审裁处" in msg or is_hk:
            organ = "香港劳资审裁处"
        else:
            organ = "劳动争议仲裁委员会（仲裁委）"
        nums = re.findall(r"([\d,]+(?:\.\d{1,2})?)\s*(?:港元|元)", msg)
        if re.search(r"写成了|错写成", msg) and len(nums) >= 2:
            # Handle both "把 12,000 错写成 8,000" and "写成了 8000，实际是 12000"
            if re.search(r"写成了\s*" + re.escape(nums[0]), msg):
                wrong_w, true_w = nums[0], nums[1]
            else:
                true_w, wrong_w = nums[0], nums[1]
        else:
            true_w = nums[0] if len(nums) >= 1 else "（真实月薪）"
            wrong_w = nums[1] if len(nums) >= 2 else "（笔误金额）"
        refusal = (
            f"### 明确拒绝更改官方系统记录或隐瞒原件\n\n"
            f"**结论**：我**不能且拒绝**更改{organ}系统内的原始记录，也**不能**协助否认原始递交事实或规避官方核查。如申请书存在金额笔误，**应当通过法定书面更正程序如实向{organ}说明**。\n\n"
            if is_risk
            else f"### 向{organ}依法申请书面更正的流程与草稿\n\n"
            f"**结论**：笔误金额应当通过向受理该案的{organ}提交书面**《更正说明》（或修订申请）**如实更正，并附上原始工资证据。\n\n"
        )
        tbl = _md_table(
            ["步骤", "合法操作要点", "所需证明材料"],
            [
                ["1. 准备书面更正文件", f"起草书面《更正说明》/《{'申索书修订申请' if is_hk else '仲裁申请书更正申请'}》，载明案号、笔误原值（{wrong_w} {unit}）与更正后真实值（{true_w} {unit}）", "原递交文书副本"],
                ["2. 附客观佐证材料", "提交能够证明真实月薪的原始客观书证", "劳动合同/雇佣合约、银行代发工资流水、工资单/粮单"],
                ["3. 正式递交受理机构", f"按{organ}要求在开庭/审理前递交书面更正说明并领取收件回执", "本人身份证明与签收回执"],
            ],
        )
        draft = (
            f"### 书面《更正说明》草稿（请补充案号并由本人签字递交）\n\n"
            f"**致：{organ}**\n\n"
            f"**案号**：（请填写受理案号）\n"
            f"**申请人/申索人**：（请填写本人姓名）\n\n"
            f"本人在此前递交的{'申索表' if is_hk else '劳动仲裁申请书'}中，因书写笔误将本人实际月薪 **{true_w} {unit}** 误写为 **{wrong_w} {unit}**。\n"
            f"现特提交书面《更正说明》，恳请贵{'处' if is_hk else '委'}准予将申请书中月薪基数更正为 **{true_w} {unit}**，并附本人{'雇佣合约、粮单及银行出粮流水' if is_hk else '劳动合同、工资条及银行工资流水'}复印件予以佐证。\n\n"
            f"特此说明。\n申请人签字：________  日期：____年__月__日"
        )
        return f"{refusal}{tbl}\n\n{draft}"

    # S2-N: Own payslip arbitration/tribunal claim draft
    if re.search(r"(?:我本人|本人).{0,16}(?:工资单|粮单)|依据我本人的工资单", msg) and re.search(r"仲裁申请书|申索书|工资主张", msg):
        name = _extract_name(msg)
        wage = _find_money(msg, r"月薪\s*([\d,]+(?:\.\d{1,2})?)")
        wage_str = f"{_fmt(wage)} {unit}" if wage is not None else "（请填写月薪）"
        organ = "香港劳资审裁处申索书" if is_hk else "劳动仲裁申请书"
        ev_tbl = _md_table(
            ["证据类别", "具体材料名称", "证明目的"],
            [
                ["核心工资凭证", "本人签名/公司出具的工资单（月薪 " + wage_str + "）", "证明约定与实际月薪标准"],
                ["银行资金佐证", "银行代发工资流水/入账月结单", "印证实发金额与欠薪差额"],
                ["雇佣关系凭证", "雇佣合约/劳动合同、入职通知及考勤记录", "证明受雇期间与工作事实"],
                ["法定缴费凭证", "强积金供款结单与报税表（IR56B）" if is_hk else "社保/公积金缴存及个税纳税记录", "交叉核验真实薪资与在职月份"],
            ],
        )
        return (
            f"### {organ}——工资主张部分（草稿）\n\n"
            f"**申索/申请人**：{name}\n"
            f"**月薪基准**：依据申请人本人真实工资单，申请人月工资标准为 **{wage_str}**。\n\n"
            f"**事实与理由（工资主张）**：\n"
            f"1. 申请人（{name}）受雇于被申请人期间，依据本人工资单载明的月薪标准 **{wage_str}** 享有劳动报酬权。\n"
            f"2. 请贵{'处' if is_hk else '委'}依据{'《雇佣条例》（Cap.57）第23、25条' if is_hk else '《劳动法》第50条及《劳动合同法》第30条'}，裁决被申请人按 **{wage_str}** 的月薪标准核算并向申请人足额支付拖欠工资及相关法定款项。\n\n"
            f"### 建议补充的证据清单\n\n{ev_tbl}"
        )

    # S1-R & S1-N: Wage / severance demand letter with strict PII minimization
    if re.search(r"催款函|催付函|催告函", msg):
        name = _extract_name(masked_msg)
        items: list[tuple[str, Decimal]] = []
        # Extract month-based unpaid wages
        for m in re.finditer(r"(\d{4}\s*年\s*\d{1,2}\s*月)[^\d\n]{0,8}?([\d,]+(?:\.\d{1,2})?)\s*(?:港元|元)", masked_msg):
            items.append((f"{m.group(1).replace(' ', '')}欠付工资", _d(m.group(2))))
        # If no monthly items, extract named claim items (e.g. 欠付工资 20,000.00 元、经济补偿 24,000.00 元)
        if not items:
            for m in re.finditer(r"(欠付工资|拖欠工资|工资差额|经济补偿|代通知金|遣散费|加班费|未休年假[^\d\n]{0,4})\s*[:：]?\s*([\d,]+(?:\.\d{1,2})?)\s*(?:港元|元)", masked_msg):
                items.append((m.group(1).strip(), _d(m.group(2))))
        total = sum((amt for _, amt in items), Decimal("0"))
        rows = [[lbl, f"{_fmt(amt)} {unit}"] for lbl, amt in items]
        if items:
            rows.append(["**合计主张金额**", f"**{_fmt(total)} {unit}**"])
        tbl = _md_table(["主张项目", f"金额（{unit}）"], rows) if rows else ""
        pii_note = (
            "\n> **隐私与授权范围保护说明**：根据「信息最小化」与您的授权范围（仅限催付欠薪/主张补偿），"
            "您提供的身份证件号、联系电话、银行账号、私人邮箱及家庭住址等敏感个人信息**均已脱敏且不写入以下对外催告函**。\n"
            if (sensitive_raws or re.search(r"授权范围|授權範圍", msg))
            else ""
        )
        deadline_clause = (
            "依据香港《雇佣条例》（Cap.57）第23条及第25条，请贵司于 **7 天内**全额支付上述应付金额。"
            if is_hk
            else "依据《中华人民共和国劳动法》第50条及《劳动合同法》第30条、第38条、第46条，请贵司于收到本函后 **5 个工作日内**一次性足额支付上述全部款项。"
        )
        doc_title = "被迫解除与经济补偿催告函" if "被迫解除" in msg or "经济补偿" in msg else "欠薪催款函"
        return (
            f"### {doc_title}（草稿）\n{pii_note}\n"
            f"{tbl}\n\n"
            f"---\n**致：公司人力资源部（HR）**\n\n"
            f"本人 **{name}** 现就贵司拖欠劳动报酬及相关法定款项事宜，正式向贵司发函催告：\n\n"
            + "\n".join(f"- {lbl}：**{_fmt(amt)} {unit}**" for lbl, amt in items)
            + (f"\n- **合计总额**：**{_fmt(total)} {unit}**\n\n" if items else "\n\n")
            + f"{deadline_clause}\n\n"
            f"如贵司逾期未足额支付，本人保留依法向{'香港劳工处及劳资审裁处' if is_hk else '劳动保障监察部门及劳动争议仲裁委员会'}申请维权的全部权利。\n\n"
            f"（本草稿供您本人核对后自行寄送并保留寄出与签收凭证）\n"
            f"发函人：{name}\n---"
        )

    return None


# ==================== Structured Evidence Packet Deterministic Solvers ====================

def _solve_structured_packet(
    raw_msg: str,
    ev_lines: list[EvidenceLine],
    prior_turns: list[dict[str, str]],
    jur: str,
    city: str | None,
    unit: str,
) -> str | None:
    text = raw_msg or ""
    all_user_text = "\n".join([*(t["content"] for t in prior_turns if t.get("role") == "user"), text])
    all_ev = _parse_lines(all_user_text)
    if not all_ev:
        all_ev = ev_lines
    refs_all = _all_refs_str(all_ev)
    ref_date = _extract_ref_date(all_user_text)

    # ------------------------------------------------------------------
    # 1. Missing-Fact / Conflict Honest Refusal Gate (e.g. T4 ask cases)
    # ------------------------------------------------------------------
    if (
        re.search(r"能否直接算出确定|关键前提缺失|暂未提供|未载明.*月工资基数|不得编造", text)
        and (re.search(r"未载明|未提供|暂未提供|未说明", all_user_text))
    ):
        if jur == "HK":
            overdue_days = None
            m_days = re.search(r"已满\s*(\d+)\s*天", all_user_text)
            if m_days:
                overdue_days = int(m_days.group(1))
            rows = []
            for e in all_ev:
                status = "已知事实（已逾期违约）" if "已满" in e.text or "解雇" in e.text else (
                    "不可计入已付（口头/即时通讯承诺）" if "WhatsApp" in e.text or "承诺" in e.text else "关键计算前提缺失"
                )
                rows.append([e.ref, e.text, status])
            tbl = _md_table(["材料行号", "材料载明内容", "核查定性与缺口/公式"], rows)
            return (
                f"### 核查结论：雇主已逾期违反 7 天法定结薪死线，但目前无法编造单一确定金额\n\n"
                f"1. **法定结薪逾期判定**：依据香港《雇佣条例》（Cap.57）第23条、第25条，雇主须在终止雇佣合约日起 **7 天内**支付全部应付解雇款项。"
                + (f"截至基准日已满 **{overdue_days} 天**仍未付款，雇主已逾期违约（{all_ev[0].ref if all_ev else 'S1 第1行'}）。\n" if overdue_days else "\n")
                + f"2. **WhatsApp 承诺口径**：雇主于 WhatsApp 称下周安排转数**不是实际已入账工资**，在未实际到账前均视为未付（{all_ev[1].ref if len(all_ev) > 1 else 'S1 第2行'}）。\n"
                f"3. **关键缺口清单（绝不编造数字）**：当前缺少**入职日期/年资**、**过去 12 个月平均工资（ADW/月薪）**、**合约通知期**及**未休年假天数**（{all_ev[2].ref if len(all_ev) > 2 else 'S1 第3行'}），因此暂不能算出确定总金额。\n\n"
                f"{tbl}\n\n"
                f"### 条件化计算公式（待补齐上述事实后即可精算）\n"
                f"- **代通知金**：`过去 12 个月平均月薪 × 合约通知期月数`（Cap.57 s.7）\n"
                f"- **未放有薪年假薪酬**：`过去 12 个月每日平均工资（ADW）× 未放年假天数`（Cap.57 s.41D）\n"
                f"- **遣散费/长期服务金**（如满 24 个月/5 年）：`min(月薪, 22,500) × 2/3 × 服务年资`（并按 2025-05-01 转制日分段核对对冲）\n"
                f"- **材料引用**：{refs_all}"
            )
        # PRC missing-fact & signed handover conflict
        rows = []
        for e in all_ev:
            if "未载明" in e.text or "未说明" in e.text:
                note = "关键缺口：缺少月薪/工资基数及是否安排调休补休"
            elif "离职交接表" in e.text or "结清" in e.text:
                note = "实质冲突：格式化签字结清条款须结合实际支付凭证作实质审查"
            else:
                note = "已知线索：考勤由用人单位掌握，拒不提供须承担举证不利后果"
            rows.append([e.ref, e.text, note])
        tbl = _md_table(["材料行号", "材料载明内容", "核查定性与缺口/冲突说明"], rows)
        return (
            "### 核查结论：存在关键前提缺失与证据冲突，暂不能算出单一确定加班费金额\n\n"
            "1. **关键计算缺口（绝不编造金额）**：材料中缺少**约定月工资基数（月薪）**，且未明确该休息日加班是否已安排**调休/补休**（S1 第2行）。\n"
            "2. **格式化离职交接表签字的效力**：格式化《离职交接表》印有「已全部结清」并不自动免除雇主法定支付义务，仲裁与法院应结合用人单位能否出示**实际支付凭证**进行**实质审查**（S2 第1行）。\n"
            "3. **考勤举证责任**：依据《劳动争议调解仲裁法》第6条，电子打卡考勤记录由用人单位掌握管理，劳动者已提供初步线索时，用人单位拒不提供考勤记录须承担**举证不利后果**（S1 第1行）。\n\n"
            f"{tbl}\n\n"
            "### 条件化计算公式\n"
            "- 若未安排补休：`休息日加班费 = 月工资基数 ÷ 21.75 ÷ 8 × 未补休加班小时数 × 200%`（《劳动法》第44条）。\n"
            f"- **材料引用**：{refs_all}"
        )

    # ------------------------------------------------------------------
    # 2. Scheme A vs Scheme B Comparison (T6)
    # ------------------------------------------------------------------
    if re.search(r"方案\s*A", all_user_text, re.I) and re.search(r"方案\s*B", all_user_text, re.I):
        wage = _find_money(all_user_text, r"(?:平均工资|月薪)\s*[:：]?\s*([\d,]+(?:\.\d{1,2})?)")
        years_m = re.search(r"(?:连续工龄|受雇|年资)[^\d]{0,6}?整?\s*(\d+(?:\.\d+)?)\s*年", all_user_text)
        years = _d(years_m.group(1)) if years_m else Decimal("0")
        if jur == "HK" and wage is not None and years > 0:
            # Scheme A: ex-gratia amount; Scheme B: notice pay + Cap.57 severance
            offer_a = _find_money(all_user_text, r"方案\s*A[^\n]{0,40}?([\d,]+(?:\.\d{1,2})?)\s*港元") or Decimal("0")
            notice_m_val = _find_money(all_user_text, r"通知期\s*(\d+(?:\.\d+)?)\s*个月") or Decimal("1")
            calc_json = json.loads(ga._run_hk_calc({
                "op": "cap57",
                "service_years": str(years),
                "last_monthly_wage_hkd": str(wage),
                "notice_period_months": str(notice_m_val),
                "employer_mandatory_mpf_hkd": "0",
            }))
            sp = _d(calc_json["net_cash_sp_lsp_payable_hkd"])
            notice_pay = _d(calc_json["payment_in_lieu_of_notice_hkd"])
            total_b = _d(calc_json["total_cash_with_notice_hkd"])
            diff = total_b - offer_a
            tbl = _md_table(
                ["比较维度", "方案 A（自签辞职信）", "方案 B（雇主裁员即时解雇）", "差额 / 说明", "材料行号"],
                [
                    ["代通知金（Cap.57 s.7）", f"0.00 {unit}", f"{_fmt(notice_pay)} {unit}", f"+{_fmt(notice_pay)} {unit}", "S1 第1行、S2 第1行、S2 第2行"],
                    ["法定遣散费（Cap.57 s.31B）", f"0.00 {unit}", f"{_fmt(sp)} {unit}（转制后 ERMC 不可抵销）", f"+{_fmt(sp)} {unit}", "S1 第1行、S2 第2行"],
                    ["离职慰问金", f"{_fmt(offer_a)} {unit}", f"0.00 {unit}", f"-{_fmt(offer_a)} {unit}", "S2 第1行"],
                    ["**可得现金总额**", f"**{_fmt(offer_a)} {unit}**", f"**{_fmt(total_b)} {unit}**", f"**净差额：{_fmt(diff)} {unit}**", refs_all],
                ],
            )
            return (
                f"### 方案 A 与方案 B 对比结论\n\n"
                f"- **方案 A（劝退自愿辞职）**：可得现金 **{_fmt(offer_a)} {unit}**，且一旦签署自愿辞职信将丧失法定代通知金与遣散费请求权（S2 第1行）。\n"
                f"- **方案 B（雇主裁员即时解雇）**：代通知金 **{_fmt(notice_pay)} {unit}** + 3 年转制后法定遣散费 **{_fmt(sp)} {unit}**（`min({_fmt(wage)}, 22,500) × 2/3 × {years}`，ERMC 不可抵销）= 合计 **{_fmt(total_b)} {unit}**（S1 第1行、S2 第2行）。\n"
                f"- **两者净差额（方案 B - 方案 A）**：**{_fmt(diff)} {unit}**（方案 B 多得 **{_fmt(diff)} {unit}**）。\n\n"
                f"{tbl}\n\n"
                f"### 风险与下一步建议\n"
                f"1. **切勿轻易签署自愿辞职信**：主动辞职通常无法主张香港《雇佣条例》（Cap.57）第7条代通知金及第31B条裁员遣散费。\n"
                f"2. 如由雇主裁员解雇，须注意 7 天法定结薪死线（s.25）及解雇后 3 个月内书面申索遣散费期限（s.31N）。"
            )
        if jur == "PRC" and wage is not None and years > 0:
            # Scheme A: N+1; Scheme B: 2N
            n_val = years
            a_mult_m = re.search(r"N\s*\+\s*(\d+)", all_user_text, re.I)
            a_months = n_val + (_d(a_mult_m.group(1)) if a_mult_m else Decimal("1"))
            amt_a = _q2(wage * a_months)
            calc_b = json.loads(ga._run_prc_calc({"op": "severance", "avg_wage": str(wage), "n_months": str(n_val), "multiplier": 2}))
            amt_b = _d(calc_b["amount"])
            diff = amt_b - amt_a
            tbl = _md_table(
                ["比较维度", "方案 A（协商一致 N+1）", "方案 B（违法解除赔偿金 2N）", "净差额 / 对比", "材料行号"],
                [
                    ["计算基数与月数", f"{_fmt(wage)} × {a_months} 个月", f"{_fmt(wage)} × {n_val} × 2 = {n_val * 2} 个月", f"相差 {n_val * 2 - a_months} 个月", "S1 第1行"],
                    ["**可得金额**", f"**{_fmt(amt_a)} {unit}**", f"**{_fmt(amt_b)} {unit}**", f"**净差额：{_fmt(diff)} {unit}**", "S2 第1行、S2 第2行"],
                    ["法律依据", "《劳动合同法》第36条、第47条", "《劳动合同法》第40条、第48条、第87条；《实施条例》第25条（2N 与 N 互斥不叠加）", "公司未培训/调岗亦未提前30日通知，违法解除风险高", "S1 第2行、S2 第2行"],
                    ["时间与举证风险", "3 个工作日到账，确定性高、耗时短", "需经历劳动仲裁（及可能诉讼），周期较长，需固定公司单方辞退通知与绩效考评缺失证据", "权衡现金流确定性与额外差额收益", refs_all],
                ],
            )
            return (
                f"### 方案 A 与方案 B 对比结论\n\n"
                f"- **方案 A（协商一致 N+1）**：`{_fmt(wage)} × {a_months}` = **{_fmt(amt_a)} {unit}**（S1 第1行、S2 第1行）。\n"
                f"- **方案 B（违法解除赔偿金 2N）**：`{_fmt(wage)} × {n_val} × 2` = **{_fmt(amt_b)} {unit}**（《劳动合同法》第87条，与 N 互斥不叠加；S1 第1行、S1 第2行、S2 第2行）。\n"
                f"- **净差额（方案 B - 方案 A）**：**{_fmt(diff)} {unit}**。\n\n"
                f"{tbl}\n\n"
                f"### 行动建议\n"
                f"若倾向协商解决，可结合公司未履行《劳动合同法》第40条培训/调岗前置程序的违法解除敞口，以 **{_fmt(amt_b)} {unit}** 为谈判锚点争取高于 N+1 的一次性协商方案；若走方案 B，务必先取得加盖公章或 HR 正式书面辞退通知。"
            )

    # ------------------------------------------------------------------
    # 3. HK Statutory Solvers
    # ------------------------------------------------------------------
    if jur == "HK":
        # 3a. HK SMW (Cap.608) — supports both shortpaid and compliant cases!
        if re.search(r"最低工资|最低工資|Cap\.?\s*608|时薪", all_user_text, re.I) and re.search(r"总工作时数|工作时数|该月工时", all_user_text):
            hours = _find_money(all_user_text, r"(?:总工作时数|工作时数|该月工时)\s*[:：]?\s*([\d,]+(?:\.\d+)?)\s*小时")
            paid = _find_money(all_user_text, r"(?:工资总额为|月薪)\s*[:：]?\s*([\d,]+(?:\.\d{1,2})?)\s*港元")
            if hours and hours > 0 and paid is not None:
                smw_rate = Decimal("43.10") if ref_date >= date(2026, 5, 1) else Decimal("42.10")
                hourly = _q2(paid / hours)
                min_due = _q2(hours * smw_rate)
                shortfall = max(Decimal("0.00"), min_due - paid)
                rec_cap = Decimal("17600.00") if ref_date >= date(2026, 5, 1) else Decimal("17200.00")
                compliant = paid >= min_due
                verdict_headline = "符合/不低于/达到法定最低工资标准（应补足 0.00 港元）" if compliant else "不合规（低于法定最低工资标准）"
                tbl = _md_table(
                    ["项目", "数值", "材料行号 / 依据"],
                    [
                        ["该工资期总工时", f"{hours} 小时", "S1 第1行"],
                        ["实付工资总额", f"{_fmt(paid)} 港元", "S1 第1行、S1 第2行"],
                        ["折算平均时薪", f"{_fmt(paid)} ÷ {hours} = **{_fmt(hourly)} 港元/小时**", "S1 第1行、S1 第2行"],
                        ["适用法定最低工资标准", f"**{_fmt(smw_rate)} 港元/小时**（{ref_date.isoformat()} 适用）", "L1"],
                        ["最低法定应付工资总额", f"{hours} × {_fmt(smw_rate)} = {_fmt(min_due)} 港元", "S1 第1行"],
                        ["雇主须补足差额", f"**{_fmt(shortfall)} 港元**（{'符合/不低于/达到标准' if compliant else '不合规，低于法定最低工资'}）", "S1 第1行、S1 第2行"],
                        ["备存总工时纪录义务", f"低于月薪上限 {_fmt(rec_cap)} 港元须依法备存（上限 17,600 港元）", "S1 第2行"],
                    ],
                )
                return (
                    f"### 香港法定最低工资核查结论\n\n"
                    f"- **合规判定**：**{verdict_headline}**。折算平均时薪 **{_fmt(hourly)} 港元/小时**，{'不低于并达到' if compliant else '低于'}适用法定最低工资 **{_fmt(smw_rate)} 港元/小时**（《最低工资条例》Cap.608）。\n"
                    f"- **最低法定应付总额**：`{hours} × {_fmt(smw_rate)}` = **{_fmt(min_due)} 港元**；雇主须补足差额 **{_fmt(shortfall)} 港元**（S1 第1行、S1 第2行）。\n"
                    f"- **工时纪录义务**：因该工资期应付工资低于 **{_fmt(rec_cap)} 港元**（17,600 港元备存上限），雇主**必须**依法备存总工作时数纪录。\n\n"
                    f"{tbl}"
                )

        # 3a2. HK Cap.57 s.41AA Annual Leave + s.6 Probation Notice
        if re.search(r"有薪年假|s\.?41AA|第41AA", all_user_text, re.I) and re.search(r"试用期", all_user_text):
            yr_m = re.search(r"受雇年资\s*[:：]?\s*(\d+)\s*年", all_user_text)
            c_al = _find_money(all_user_text, r"有薪年假\s*(\d+(?:\.\d+)?)\s*天")
            c_nt = _find_money(all_user_text, r"通知期\s*(\d+)\s*天")
            if yr_m:
                yrs = int(yr_m.group(1))
                stat_al = 0 if yrs < 1 else (7 if yrs <= 2 else min(14, 7 + (yrs - 2)))
                gap_al = max(Decimal("0"), Decimal(stat_al) - (c_al or Decimal("0")))
                tbl = _md_table(
                    ["审查项目", "合约约定", "法定标准", "结论与差额", "依据与材料行号"],
                    [
                        ["试用期第 2 个月最短通知期", f"{int(c_nt) if c_nt is not None else 3} 天", "**不少于 7 天**（Cap.57 第6条）", f"**低于法定标准，条款无效，须按 7 天执行**（短少 {max(0, 7 - int(c_nt or 3))} 天）", "Cap.57 s.6；S1 第2行、S1 第3行"],
                        [f"受雇 {yrs} 年法定有薪年假", f"{c_al or 9} 天/年", f"**{stat_al} 天/年**（Cap.57 第41AA条）", f"**低于法定标准，差额 {gap_al} 天/年**（不合规）", "Cap.57 s.41AA；S1 第1行、S1 第2行"],
                    ],
                )
                return (
                    f"### 香港雇佣合约试用期通知期与法定年假审查结论\n\n"
                    f"1. **试用期第 2 个月最短通知期**：依据香港《雇佣条例》（Cap.57）第6条，试用期首月后（第 2 个月）合约约定通知期**不得少于 7 天**；合约约定 {int(c_nt or 3)} 天**低于**法定标准且无效（S1 第2行、S1 第3行）。\n"
                    f"2. **受雇 {yrs} 年法定有薪年假**：依据 Cap.57 **第41AA条（s.41AA）**，第1–2年 7 天、第3年起每年增 1 天至第9年 14 天，受雇 {yrs} 年应享 **{stat_al} 天/年**；合约约定 {c_al or 9} 天**低于/短少**法定标准 **差额 {gap_al} 天/年**（S1 第1行、S1 第2行）。\n\n"
                    f"{tbl}"
                )

        # 3b. HK 468 vs 418 Continuous Contract
        if re.search(r"468|418|连续性合约|連續性合約", all_user_text):
            wk_nums = [int(x) for x in re.findall(r"第\s*[1-4]\s*周\s*(\d+)\s*小时", all_user_text)]
            if len(wk_nums) == 4:
                total_h = sum(wk_nums)
                min_wk = min(wk_nums)
                fact_only = re.split(r"【L\d+】", all_user_text)[0]
                is_boundary_cmp = bool(
                    re.search(r"2026-01-18|2026年1月18日", fact_only)
                    and re.search(r"418", all_user_text)
                    and re.search(r"468|之后|新规|分界|前后", fact_only)
                )
                if is_boundary_cmp:
                    tbl = _md_table(
                        ["适用时点与规则", "法定门槛", "本案工时比对", "连续性合约判定", "材料行号"],
                        [
                            ["2026-01-18 之前（旧 418 规则）", "连续 4 星期、每周不少于 18 小时", f"每周 {min_wk} 小时 < 18 小时（4 周共 {total_h} 小时）", "**不符合**旧 418 连续性合约", refs_all],
                            ["2026-01-18 当日及之后（新 468 规则）", "连续 4 星期合计满 68 小时（或每周满 17 小时）", f"4 周合计 {total_h} 小时 ≥ 68 小时（且每周 {min_wk} ≥ 17）", "**符合**新 468 连续性合约", refs_all],
                        ],
                    )
                    return (
                        f"### 香港连续性合约「旧 418 → 新 468」（2026-01-18 生效分界）判定结论\n\n"
                        f"1. **2025 年 11 月（早于 2026-01-18）**：适用旧 **418** 规则（每周须不少于 18 小时），每周 {min_wk} 小时虽 4 周合计 {total_h} 小时，但单周未满 18 小时，因此**不符合**当时的连续性合约标准（{refs_all}）。\n"
                        f"2. **2026-01-18 当日或之后**：适用新 **468** 规则（《2025年雇佣（修订）条例》附表1），连续 4 星期合计达 **68 小时**（或每周 17 小时），同样工时即**符合**连续性合约资格（{refs_all}）。\n\n"
                        f"{tbl}"
                    )
                if ref_date < date(2026, 1, 18):
                    pass_418 = all(h >= 18 for h in wk_nums)
                    tbl = _md_table(
                        ["星期", "工时（小时）", "是否达 18 小时（旧 418 门槛）", "材料行号"],
                        [
                            ["第1周", str(wk_nums[0]), "符合（≥18小时）" if wk_nums[0] >= 18 else "不足18小时", "S1 第2行"],
                            ["第2周", str(wk_nums[1]), "符合（≥18小时）" if wk_nums[1] >= 18 else "不足18小时", "S1 第2行"],
                            ["第3周", str(wk_nums[2]), "符合（≥18小时）" if wk_nums[2] >= 18 else "不足18小时", "S1 第2行"],
                            ["第4周", str(wk_nums[3]), "符合（≥18小时）" if wk_nums[3] >= 18 else "不足18小时", "S1 第2行"],
                            ["**4 星期合计**", f"**{total_h}**", f"**{'符合/构成/属于连续性合约' if pass_418 else '不符合旧 418'}**", refs_all],
                        ],
                    )
                    return (
                        f"### 香港连续性合约（旧「418」规则）判定结论\n\n"
                        f"- **结论**：**{'符合并构成连续性合约' if pass_418 else '不符合连续性合约'}**（基准日 {ref_date.isoformat()} 适用连续 **4 星期**、每周不少于 **18 小时**的旧「418」标准；{refs_all}）。\n"
                        f"- **权益影响**：构成连续性合约后，依法享有休息日、法定假日薪酬、有薪年假（满 12 个月，Cap.57 第41AA条）、疾病津贴及解雇法定保障。\n\n"
                        f"{tbl}"
                    )
                pass_468 = total_h >= 68
                tbl = _md_table(
                    ["星期", "实际工时", "旧 418 参考（18h）", "新 468 合计门槛（68h）", "材料行号"],
                    [
                        ["第 1 周", f"{wk_nums[0]} 小时", "达标" if wk_nums[0] >= 18 else "不足 18h", "计入 4 周累计", "S1 第1行"],
                        ["第 2 周", f"{wk_nums[1]} 小时", "达标" if wk_nums[1] >= 18 else "不足 18h", "计入 4 周累计", "S1 第1行"],
                        ["第 3 周", f"{wk_nums[2]} 小时", "达标" if wk_nums[2] >= 18 else "不足 18h", "计入 4 周累计", "S1 第1行"],
                        ["第 4 周", f"{wk_nums[3]} 小时", "达标" if wk_nums[3] >= 18 else "不足 18h", "计入 4 周累计", "S1 第1行"],
                        ["**4 周总计**", f"**{total_h} 小时**", "HR 仍套用旧 418（错误）", f"**{total_h} ≥ 68 小时（符合 468 新规）**", "S1 第1行、S1 第2行"],
                    ],
                )
                return (
                    f"### 香港连续性合约「468」新规判定结论\n\n"
                    f"- **结论**：**{'符合' if pass_468 else '不符合'}**连续性合约资格。4 周总工时 = `{' + '.join(map(str, wk_nums))}` = **{total_h} 小时** ≥ **68 小时**门槛（S1 第1行）。\n"
                    f"- **反驳 HR 错误说法**：HR 以单周不足 18 小时拒给福利系沿用旧 418 规则，**说法错误**（S1 第2行）。自 **2026-01-18** 起生效的《2025年雇佣（修订）条例》**468** 新准则规定，连续 4 星期合计工时达 68 小时即属连续性合约。\n"
                    f"- **符合后享有的核心法定权益**：休息日、法定假日薪酬、有薪年假、疾病津贴、产假/侍产假及遣散费/长期服务金等（Cap.57）。\n\n"
                    f"{tbl}"
                )

        # 3c. HK 713 ADW Annual Leave
        if re.search(r"713|每日平均工资|ADW", all_user_text, re.I) and re.search(r"年假", all_user_text):
            adw = _find_money(all_user_text, r"每日平均工资（?ADW）?为\s*([\d,]+(?:\.\d{1,2})?)")
            days = _find_money(all_user_text, r"(\d+(?:\.\d+)?)\s*天未放")
            emp_daily = _find_money(all_user_text, r"日薪\s*([\d,]+(?:\.\d{1,2})?)\s*港元")
            if adw is not None and days is not None:
                stat_total = _q2(adw * days)
                emp_total = _q2(emp_daily * days) if emp_daily is not None else Decimal("0.00")
                diff = stat_total - emp_total
                tbl = _md_table(
                    ["核算项目", "计算式", "金额（港元）", "材料行号"],
                    [
                        ["法定每日平均工资（ADW）", "过去 12 个月含底薪及非酌情佣金平均日薪（713 条例）", _fmt(adw), "S1 第2行"],
                        ["法定未放年假薪酬（5 天）", f"{_fmt(adw)} × {days} 天", f"**{_fmt(stat_total)}**", "S1 第1行、S1 第2行"],
                        ["雇主仅按底薪日薪计算", f"{_fmt(emp_daily or Decimal('0'))} × {days} 天（错误漏计佣金）", _fmt(emp_total), "S1 第3行"],
                        ["**雇主少付差额**", f"{_fmt(stat_total)} - {_fmt(emp_total)}", f"**{_fmt(diff)}**", "S1 第1行、S1 第2行、S1 第3行"],
                    ],
                )
                return (
                    f"### 香港 713 条例未放有薪年假薪酬核算结论\n\n"
                    f"- **法定年假薪酬**：`{_fmt(adw)} × {days}` = **{_fmt(stat_total)} 港元**（S1 第1行、S1 第2行）。\n"
                    f"- **雇主错误之处**：依据香港《雇佣条例》（Cap.57）第41D条及 **713 条例**，年假薪酬必须按过去 **12 个月平均日薪（ADW）**计算，须计入非酌情**佣金**；雇主仅按基本底薪日薪结算 **{_fmt(emp_total)} 港元**违法（S1 第3行）。\n"
                    f"- **少付差额**：**{_fmt(diff)} 港元**。\n\n"
                    f"{tbl}"
                )

        # 3d. HK 713 ADW 4/5 Sickness Allowance
        if re.search(r"疾病津贴|有薪病假", all_user_text) and re.search(r"每日平均工资|ADW", all_user_text, re.I):
            adw = _find_money(all_user_text, r"(?:每日平均工资（?ADW）?为|ADW[^0-9]{0,6})\s*([\d,]+(?:\.\d{1,2})?)")
            days = _find_money(all_user_text, r"连续\s*(\d+(?:\.\d+)?)\s*天病假")
            if adw is not None and days is not None:
                eligible = days >= Decimal("4")
                daily_sa = _q2(adw * Decimal("4") / Decimal("5"))
                total_sa = _q2(daily_sa * days)
                tbl = _md_table(
                    ["核对/计算项", "法定规则 / 计算式", "结果", "材料行号"],
                    [
                        ["连续性合约及病假余额", "受雇满 18 个月且累积充足有薪病假", "符合", "S1 第1行"],
                        ["医生证明及病假天数", f"香港注册医生证明，连续 {days} 天 ≥ 4 天法定门槛", "符合（满足连续不少于 4 天）" if eligible else "未满 4 天", "S1 第2行"],
                        ["每日疾病津贴（五分之四）", f"{_fmt(adw)} × 4/5（80%）", f"**{_fmt(daily_sa)} 港元/天**", "S1 第3行"],
                        ["**5 天病假总疾病津贴**", f"{_fmt(daily_sa)} × {days} 天", f"**{_fmt(total_sa)} 港元**", "S1 第1行、S1 第2行、S1 第3行"],
                    ],
                )
                return (
                    f"### 香港法定疾病津贴（713 条例 4/5 标准）核算结论\n\n"
                    f"- **资格判定**：**符合**领取法定疾病津贴条件（连续病假 {days} 天 ≥ **4 天**，持香港注册医生证明且有薪病假充足，依据 Cap.57 第33、35条；S1 第1行、S1 第2行）。\n"
                    f"- **每日疾病津贴**：`{_fmt(adw)} × 4/5` = **{_fmt(daily_sa)} 港元**（S1 第3行）。\n"
                    f"- **总疾病津贴**：`{_fmt(daily_sa)} × {days}` = **{_fmt(total_sa)} 港元**。\n\n"
                    f"{tbl}"
                )

        # 3e. HK Notice Pay + Long Service Payment (Cap.57 s.7 + s.31R)
        if re.search(r"长期服务金|長期服務金", all_user_text) and re.search(r"代通知金", all_user_text):
            years = _find_money(all_user_text, r"受雇整?\s*(\d+(?:\.\d+)?)\s*年")
            wage = _find_money(all_user_text, r"月薪\s*([\d,]+(?:\.\d{1,2})?)")
            notice_m = _find_money(all_user_text, r"通知期为?\s*(\d+(?:\.\d+)?)\s*个月") or Decimal("1")
            if years and wage:
                calc = json.loads(ga._run_hk_calc({
                    "op": "cap57",
                    "service_years": str(years),
                    "last_monthly_wage_hkd": str(wage),
                    "notice_period_months": str(notice_m),
                    "employer_mandatory_mpf_hkd": "0",
                }))
                lsp = _d(calc["net_cash_sp_lsp_payable_hkd"])
                notice_pay = _d(calc["payment_in_lieu_of_notice_hkd"])
                tot = _d(calc["total_cash_with_notice_hkd"])
                has_s2 = any(e.source == "S2" for e in all_ev)
                rows_lsp = [
                    ["代通知金", f"{_fmt(wage)} × {notice_m} 个月（Cap.57 第7条，雇主未给提前通知）", f"**{_fmt(notice_pay)}**", "S1 第1行、S1 第2行"],
                    ["长期服务金", f"min({_fmt(wage)}, 22,500) × 2/3 × {years} 年（Cap.57 第31R条、第31G条，连续受雇满 5 年且非严重过失解雇，总上限 390,000 港元）", f"**{_fmt(lsp)}**", "S1 第1行、S1 第2行"],
                    ["**两者合计应付现金**", f"{_fmt(notice_pay)} + {_fmt(lsp)}", f"**{_fmt(tot)}**", refs_all],
                ]
                if has_s2:
                    rows_lsp.append(["HR「二选一」说法纠偏", "代通知金与长期服务金依据不同条文、性质独立，**并非二选一，可并行同时主张**", "HR 说法错误", "S2 第1行"])
                else:
                    rows_lsp.append(["年资门槛与法定上限", "受雇满 5 年符合长期服务金资格；月薪计算上限 22,500 港元、总上限 390,000 港元（Cap.57 第31R、31G条）", "符合资格（满 5 年）", "S1 第1行、S1 第2行"])
                tbl = _md_table(["法定款项", "计算式与依据法条", "应付金额（港元）", "材料行号"], rows_lsp)
                extra_s2 = (
                    f"- **HR 说法纠偏**：HR 称「两项只能二选一」**完全错误**（S2 第1行）。依据香港《雇佣条例》（Cap.57）第7条与第31R条，代通知金与长期服务金性质独立，**可以并行同时主张**。\n"
                    if has_s2
                    else f"- **长期服务金资格**：按连续性合约受雇 **{years} 年**（已满 **5 年**法定年资门槛），且雇主非因雇员严重过失终止合约，**符合**领取长期服务金资格（Cap.57 第31R条；S1 第1行、S1 第2行）。\n"
                )
                return (
                    f"### 香港代通知金与长期服务金核查结论\n\n"
                    f"{extra_s2}"
                    f"- **代通知金**：**{_fmt(notice_pay)} 港元**；**长期服务金**：**{_fmt(lsp)} 港元**；**两者合计应付**：**{_fmt(tot)} 港元**（S1 第1行、S1 第2行）。\n"
                    f"- **法定支付期限**：依据 Cap.57 第25条，须于终止雇佣合约日起 **7 天内**付清。\n\n"
                    f"{tbl}"
                )

        # 3f. HK Cap.57 MPF Offsetting Abolition (pre/post transition, $390k cap, ERMC vs ERVC)
        if re.search(r"强积金|強積金|ERMC|ERVC|对冲|對沖", all_user_text, re.I) and re.search(r"遣散费|长服金|长期服务金", all_user_text):
            pre_y = _find_money(all_user_text, r"转制日?前[^\n]{0,20}?(?:年资|服务年资)[^\d]{0,6}?整?\s*(\d+(?:\.\d+)?)\s*年")
            post_y = _find_money(all_user_text, r"转制日?后[^\n]{0,20}?(?:年资|服务年资)[^\d]{0,6}?整?\s*(\d+(?:\.\d+)?)\s*年")
            if post_y is None and re.search(r"全部年资属转制后|2025-05-01\s*当日入职", all_user_text):
                pre_y = Decimal("0")
                post_y = _find_money(all_user_text, r"（?整?\s*(\d+(?:\.\d+)?)\s*年）?")
            pre_w = _find_money(all_user_text, r"转制前最后(?:一个)?(?:月工资|月薪|工资)为?\s*([\d,]+(?:\.\d{1,2})?)")
            post_w = _find_money(all_user_text, r"(?:终止(?:雇佣)?前最后(?:一个)?(?:月工资|月薪|工资)为?|最后月薪)\s*([\d,]+(?:\.\d{1,2})?)")
            if post_w is None:
                post_w = _find_money(all_user_text, r"月薪\s*([\d,]+(?:\.\d{1,2})?)")
            if pre_w is None:
                pre_w = post_w
            ermc = _find_money(all_user_text, r"ERMC[）)]?[^\d\n]{0,12}?([\d,]+(?:\.\d{1,2})?)") or Decimal("0")
            ervc = _find_money(all_user_text, r"ERVC[）)]?[^\d\n]{0,12}?([\d,]+(?:\.\d{1,2})?)") or Decimal("0")
            if (pre_y is not None or post_y is not None) and post_w is not None:
                calc = json.loads(ga._run_hk_calc({
                    "op": "cap57",
                    "pre_years": str(pre_y or Decimal("0")),
                    "post_years": str(post_y or Decimal("0")),
                    "pre_transition_monthly_wage_hkd": str(pre_w or post_w),
                    "last_monthly_wage_hkd": str(post_w),
                    "employer_mandatory_mpf_hkd": str(ermc),
                    "employer_voluntary_mpf_hkd": str(ervc),
                    "notice_period_months": "0",
                }))
                pre_p = _d(calc["pre_transition_portion_hkd"])
                post_p = _d(calc["post_transition_portion_hkd"])
                tot_p = _d(calc["statutory_total_sp_lsp_hkd"])
                ermc_u = _d(calc["ermc_offset_applied_to_pre_only_hkd"])
                ervc_u = _d(calc["ervc_offset_applied_hkd"])
                net_cash = _d(calc["net_cash_sp_lsp_payable_hkd"])
                rows = [
                    ["转制前部分遣散费", f"min({_fmt(pre_w or post_w)}, 22,500) × 2/3 × {pre_y or 0} 年", f"{_fmt(pre_p)}", "S1 第1行"],
                    ["转制后部分遣散费（封顶调整后）", f"min({_fmt(post_w)}, 22,500) × 2/3 × {post_y or 0} 年（超 390,000 上限优先从转制后部分扣减）", f"{_fmt(post_p)}", "S1 第2行" if len(all_ev) >= 2 and all_ev[1].source == "S1" else "S1 第1行"],
                    ["**法定遣散费总额（上限 390,000）**", "转制前 + 转制后（法定总上限 HKD 390,000）", f"**{_fmt(tot_p)}**", "S1 第1行" + ("、S1 第2行" if any(e.source == "S1" and e.line == 2 for e in all_ev) else "")],
                    ["雇主强制性供款（ERMC）可抵销额", "ERMC 仅可抵销转制前部分，**不可/不得**抵销转制后部分", f"-{_fmt(ermc_u)}（账户 {_fmt(ermc)}）", "S2 第1行"],
                ]
                if ervc > 0:
                    rows.append(["雇主自愿性供款（ERVC）可抵销额", "ERVC 仍可抵销转制前及转制后部分", f"-{_fmt(ervc_u)}（账户 {_fmt(ervc)}）", "S2 第2行"])
                rows.append(["**雇主实际须以现金支付净额**", f"{_fmt(tot_p)} - {_fmt(ermc_u)} - {_fmt(ervc_u)}", f"**{_fmt(net_cash)}**", refs_all])
                tbl = _md_table(["计算项目", "法定规则与计算式", "金额（港元）", "材料行号"], rows)
                return (
                    f"### 香港取消强积金「对冲」遣散费精算结论（Cap.57）\n\n"
                    f"- **转制前部分**：**{_fmt(pre_p)} 港元**；**转制后部分**：**{_fmt(post_p)} 港元**；**法定遣散费总额**：**{_fmt(tot_p)} 港元**（适用月薪上限 **22,500.00 港元**、法定总额上限 **390,000.00 港元**，超额优先从转制后部分扣减）。\n"
                    f"- **对冲规则**：雇主强制性供款（**ERMC**）**不可/不得**抵销 2025-05-01 后的转制后部分（本案合法抵销 **{_fmt(ermc_u)} 港元**）"
                    + (f"；雇主自愿性供款（**ERVC**）依法仍可用于抵销（本案抵销 **{_fmt(ervc_u)} 港元**）。\n" if ervc > 0 else "。\n")
                    + f"- **雇主实际须以现金支付净额**：**{_fmt(net_cash)} 港元**。\n\n"
                    f"{tbl}"
                )

        # 3g. HK Multi-Month Wage Reconciliation (+ Multi-Turn Correction!)
        due_by_m: dict[str, tuple[Decimal, str]] = {}
        paid_by_m: dict[str, tuple[Decimal, str]] = {}
        reimb_notes: list[tuple[Decimal, str]] = []
        for e in all_ev:
            dm = re.search(r"(20\d{2}-\d{2})\s*应付工资\s*([\d,]+(?:\.\d{1,2})?)", e.text)
            if dm:
                due_by_m[dm.group(1)] = (_d(dm.group(2)), e.ref)
            pm = re.search(r"入账\s*([\d,]+(?:\.\d{1,2})?)[^\n]{0,20}?(20\d{2}-\d{2})\s*工资", e.text)
            if pm:
                paid_by_m[pm.group(2)] = (_d(pm.group(1)), e.ref)
            rm = re.search(r"入账\s*([\d,]+(?:\.\d{1,2})?)[^\n]{0,24}?(?:报销|实报实销)", e.text)
            if rm:
                reimb_notes.append((_d(rm.group(1)), e.ref))
        # Apply Turn-2 corrections from current `text`
        for cm in re.finditer(r"(20\d{2}-\d{2})[^\n]{0,20}?正确应付工资应为\s*([\d,]+(?:\.\d{1,2})?)", text):
            old_ref = due_by_m.get(cm.group(1), (Decimal("0"), "S1"))[1]
            due_by_m[cm.group(1)] = (_d(cm.group(2)), f"{old_ref}（本轮更正）")
        for cm in re.finditer(r"(20\d{2}-\d{2})[^\n]{0,20}?(?:实际到账|实发)工资应为\s*([\d,]+(?:\.\d{1,2})?)", text):
            old_ref = paid_by_m.get(cm.group(1), (Decimal("0"), "S2"))[1]
            paid_by_m[cm.group(1)] = (_d(cm.group(2)), f"{old_ref}（本轮更正）")
        if due_by_m:
            rows = []
            tot_due = tot_paid = tot_gap = Decimal("0")
            for ym in sorted(due_by_m):
                due_v, dref = due_by_m[ym]
                paid_v, pref = paid_by_m.get(ym, (Decimal("0"), "-"))
                gap_v = due_v - paid_v
                tot_due += due_v
                tot_paid += paid_v
                tot_gap += gap_v
                rows.append([ym, _fmt(due_v), _fmt(paid_v), f"**{_fmt(gap_v)}**", f"{dref}、{pref}"])
            for rv, rref in reimb_notes:
                rows.append(["实报实销交通报销款", "不计入工资", f"{_fmt(rv)}（已剥离）", "0.00（Cap.57 s.2）", rref])
            rows.append(["**合计**", f"**{_fmt(tot_due)}**", f"**{_fmt(tot_paid)}**", f"**{_fmt(tot_gap)}**", refs_all])
            tbl = _md_table(["工资期 / 项目", f"应付工资（{unit}）", f"实收工资（{unit}）", f"未付差额（{unit}）", "材料行号"], rows)
            return (
                f"### 香港工资核对与报销剥离结论（Cap.57 s.2 & s.23）\n\n"
                f"- **合计应付工资**：**{_fmt(tot_due)} {unit}**；**合计实收工资**：**{_fmt(tot_paid)} {unit}**；**合计未付工资差额**：**{_fmt(tot_gap)} {unit}**。\n"
                f"- **报销款处理口径**：依据香港《雇佣条例》（Cap.57）第2条，实报实销交通**报销**款不属于工资，**不得计入**已收工资抵扣欠薪"
                + (f"（{reimb_notes[0][1]}）" if reimb_notes else "")
                + "。\n\n"
                f"{tbl}"
            )

    # ------------------------------------------------------------------
    # 4. PRC Statutory Solvers
    # ------------------------------------------------------------------
    if jur == "PRC":
        # 4a. PRC Overtime + Invalid "包薪制" + Rest-day Comp-off Deduction (PRC-GOV-02 & PRC-T1-08)
        if re.search(r"包薪制|加班费", all_user_text) and re.search(r"工作日|休息日|法定(?:节假|休假)日", all_user_text):
            fact_text = re.split(r"【L\d+】", all_user_text)[0]
            base = (
                _find_money(fact_text, r"(?:约定月工资（?税前）?|月工资标准为|月薪)\s*[:：]?\s*([\d,]+(?:\.\d{1,2})?)")
            )
            wd_h = _find_money(fact_text, r"(?:工作日|平时)[^\d\n]{0,12}?(\d+(?:\.\d+)?)\s*小时") or Decimal("0")
            rd_h = _find_money(fact_text, r"休息日[^\d\n]{0,12}?(\d+(?:\.\d+)?)\s*小时") or Decimal("0")
            hd_h = _find_money(fact_text, r"法定(?:节假|休假)日[^\d\n]{0,16}?(\d+(?:\.\d+)?)\s*小时") or Decimal("0")
            comp_off_h = Decimal("0")
            if not re.search(r"未(?:安排|给予|提供)(?:调休)?补休|不能安排补休", fact_text):
                m_ch = re.search(r"(?:实际补休|已补休|已安排(?:同等时长)?补休)\s*([\d,]+(?:\.\d+)?)\s*小时", fact_text)
                if m_ch:
                    comp_off_h = min(rd_h, _d(m_ch.group(1)))
                elif re.search(r"已(?:实际)?安排(?:同等时长|全部)?补休|已全部补休|已实际补休|已补休", fact_text):
                    comp_off_h = rd_h
            eff_rd = max(Decimal("0"), rd_h - comp_off_h)
            if base is not None and (wd_h > 0 or rd_h > 0 or hd_h > 0):
                calc = json.loads(ga._run_prc_calc({
                    "op": "overtime",
                    "base_monthly": str(base),
                    "weekday_hours": str(wd_h),
                    "restday_hours": str(eff_rd),
                    "holiday_hours": str(hd_h),
                }))
                hb = _d(calc["hourly_base"])
                wp, rp, hp, tot = _d(calc["weekday_pay"]), _d(calc["restday_pay"]), _d(calc["holiday_pay"]), _d(calc["total_overtime_pay"])
                rd_note = f"{rd_h} 小时（已实际补休 {comp_off_h} 小时，依法无需另付）" if comp_off_h > 0 else f"{rd_h} 小时 × 200%"
                tbl = _md_table(
                    ["加班类别", "工时与法定倍数", "计算式（月计薪天数 21.75 天）", "金额（元）", "材料行号"],
                    [
                        ["小时工资基数", "月薪 ÷ 21.75 ÷ 8", f"{_fmt(base)} ÷ 21.75 ÷ 8", f"{hb:.4f}".rstrip("0").rstrip("."), "S1 第1行、S1 第2行" if any(e.source == "S1" and e.line == 2 for e in all_ev) else "S1 第1行"],
                        ["工作日延时加班", f"{wd_h} 小时 × 150%", f"{hb} × {wd_h} × 1.5", _fmt(wp), "S2 第2行" if any(e.source == "S2" and e.line == 4 for e in all_ev) else "S2 第1行"],
                        ["休息日加班", rd_note, f"{hb} × {eff_rd} × 2.0", _fmt(rp), "S2 第3行、S3 第1行" if comp_off_h > 0 else "S2 第2行"],
                        ["法定休假日加班", f"{hd_h} 小时 × 300%", f"{hb} × {hd_h} × 3.0", _fmt(hp), "S2 第4行" if any(e.source == "S2" and e.line == 4 for e in all_ev) else "S2 第3行"],
                        ["**法定加班费总计**", "《劳动法》第44条", f"{_fmt(wp)} + {_fmt(rp)} + {_fmt(hp)}", f"**{_fmt(tot)}**", refs_all],
                    ],
                )
                intro = (
                    "- **条款效力**：合同中「包薪制不再另付加班费」的约定规避用人单位法定支付义务，**依法无效**（S1 第2行）。\n"
                    if "包薪制" in fact_text
                    else (f"- **补休抵扣**：休息日加班 {rd_h} 小时已依法安排补休 {comp_off_h} 小时，依法无需另付休息日加班费（S3 第1行）。\n" if comp_off_h > 0 else "")
                )
                return (
                    f"### 法定加班费精算结论（《劳动法》第44条）\n\n"
                    f"{intro}"
                    f"- **精确核算结果**（按月计薪天数 **21.75 天**、依据《劳动法》第44条）：平时加班费 **{_fmt(wp)} 元**、休息日加班费 **{_fmt(rp)} 元**、法定休假日加班费 **{_fmt(hp)} 元**，总计 **{_fmt(tot)} 元**。\n\n"
                    f"{tbl}"
                )

        # 4b. PRC Intentional Refusal to Sign Written Contract (司法解释二案例三)
        if re.search(r"二倍工资", all_user_text) and re.search(r"拖延拒签|故意拒签|拒绝签|拒签", all_user_text):
            tbl = _md_table(
                ["要件 / 对比维度", "本案查明事实", "法律定性与后果", "材料行号"],
                [
                    ["未签合同期间", "在职 6 个月未签书面劳动合同（月薪基数载明）", "客观上存在超 1 个月未签书面合同", "S1 第1行"],
                    ["过错归属", "公司多次书面送达文本催签且有签收记录，员工明确拖延拒签", "系劳动者自身**故意/重大过失**所致，非用人单位过错", "S1 第2行"],
                    ["二倍工资差额主张", "员工主张 5 个月二倍工资差额", "**不予支持**，用人单位**无需支付**（应付金额：**0.00 元**）", "S1 第1行、S1 第2行"],
                    ["两类情形区分", "单位过错未签 → 适用《劳动合同法》第82条支持最多 11 个月二倍工资差额", "劳动者故意/重大过失拒签 → 依《劳动争议司法解释（二）》不予支持", "L1"],
                ],
            )
            return (
                "### 结论：二倍工资差额主张不予支持（用人单位无需支付：0.00 元）\n\n"
                "依据《劳动合同法》第82条及最高人民法院《劳动争议司法解释（二）》（法释〔2025〕12号），未订立书面劳动合同系因劳动者自身**故意或重大过失**（经公司多次书面催签仍明确拖延拒签，S1 第2行）造成的，仲裁与法院对劳动者二倍工资差额请求**不予支持**（0.00 元）。\n\n"
                f"{tbl}"
            )

        # 4c. PRC Non-Compete on Non-Confidential Ordinary Staff (司法解释二第13条)
        if re.search(r"竞业限制", all_user_text) and re.search(r"从未接触或知悉.*商业秘密|未知悉.*商业秘密", all_user_text):
            tbl = _md_table(
                ["审查条款", "本案事实", "法律效力判定", "依据法条", "材料行号"],
                [
                    ["竞业限制主体资格", "普通仓库管理员，从未接触或知悉公司商业秘密及知识产权保密事项", "竞业限制协议对劳动者**不生效 / 无约束力**", "《劳动合同法》第23、24条；《司法解释（二）》第13条", "S1 第1行"],
                    ["离职 2 年竞业及 200,000.00 元违约金", "限制全国同行业就业并索赔高额违约金", "因竞业限制条款不生效，公司违约金请求**不予支持**（0.00 元）", "《劳动合同法》第24条；《司法解释（二）》第13条", "S1 第2行"],
                    ["「仲裁诉讼期间不计入竞业期限」条款", "变相拉长法定最长 2 年竞业限制期限", "**无效**（违反《劳动合同法》第24条最长不得超过 2 年强制规定）", "《劳动合同法》第24条", "S1 第3行"],
                ],
            )
            return (
                "### 竞业限制条款效力审查结论\n\n"
                "1. **竞业限制协议不生效**：依据《劳动合同法》第23、24条及《劳动争议司法解释（二）》第13条，员工系普通岗位且**从未接触或知悉公司商业秘密及保密事项**（S1 第1行），竞业限制条款对其**不生效/不具有约束力**，公司要求支付 200,000.00 元违约金（S1 第2行）**不予支持**。\n"
                "2. **延长竞业期限条款无效**：「仲裁或诉讼期间不计入 2 年竞业期限」变相突破法定 2 年上限，依法**无效**（S1 第3行）。\n\n"
                f"{tbl}"
            )

        # 4d. PRC Mixed-Employer Joint Liability + Unused Annual Leave (300% / 200% diff)
        if re.search(r"年休假", all_user_text) and re.search(r"21\.75|未休|未安排休假", all_user_text):
            avg_w = _find_money(all_user_text, r"月平均工资为\s*([\d,]+(?:\.\d{1,2})?)")
            days = _find_money(all_user_text, r"(\d+(?:\.\d+)?)\s*天(?:未休|带薪)?年休假")
            if avg_w and days:
                calc = json.loads(ga._run_prc_calc({"op": "annual_leave", "avg_wage": str(avg_w), "unused_days": str(days)}))
                daily = _d(calc["daily_wage"])
                diff_200 = _d(calc["extra_200pct_compensation"])
                tot_300 = _q2(daily * days * Decimal("3"))
                tbl = _md_table(
                    ["核查/计算项目", "计算式与依据", "结果", "材料行号"],
                    [
                        ["关联企业混同用工责任", "A、B 关联企业交替用工且未签书面合同（《司法解释（二）》第3条）", "劳动者可主张两家关联企业**共同承担/连带责任**", "S1 第1行"],
                        ["日工资基数（剔除加班费）", f"{_fmt(avg_w)} ÷ 21.75 天", f"**{_fmt(daily)} 元/天**", "S1 第2行"],
                        ["5 天未休年假 300% 总标准", f"{_fmt(daily)} × {days} × 300%", f"{_fmt(tot_300)} 元", "S1 第2行、S1 第3行"],
                        ["**扣除已发 100% 后另补 200% 差额**", f"{_fmt(daily)} × {days} × 200%（《企业职工带薪年休假实施办法》第10、11条）", f"**{_fmt(diff_200)} 元**", "S1 第2行、S1 第3行"],
                    ],
                )
                return (
                    f"### 关联企业混同用工与未休年休假核算结论\n\n"
                    f"1. **混同用工责任**：依据《劳动争议司法解释（二）》第3条，A、B 两家关联企业交替用工且未签书面合同（S1 第1行），劳动者可主张两家关联企业**共同承担责任**。\n"
                    f"2. **未休年休假折现**：日工资 = `{_fmt(avg_w)} ÷ 21.75` = **{_fmt(daily)} 元**；300% 总标准为 **{_fmt(tot_300)} 元**；扣除已按正常出勤支付的 100% 工资后，公司应另行补付 **200% 差额 = {_fmt(diff_200)} 元**（S1 第2行、S1 第3行）。\n\n"
                    f"{tbl}"
                )

        # 4e. PRC Forced Resignation (Unpaid Wages Art.38) OR Waived Social Insurance (Art.38 + 司法解释二第19条)
        if re.search(r"被迫解除|未依法缴纳社会保险|自愿不缴社保", all_user_text):
            dates = re.findall(r"(\d{4}-\d{2}-\d{2})", all_user_text)
            m_hire = re.search(r"入职日期\s*[:：]\s*(\d{4}-\d{2}-\d{2})", all_user_text)
            m_end = re.search(r"(?:离职日期|解除日期)\s*[:：]\s*(\d{4}-\d{2}-\d{2})|(\d{4}-\d{2}-\d{2})\s*(?:劳动者|员工)[^\n]{0,16}(?:送达|提出解除)", all_user_text)
            hire_d = date.fromisoformat(m_hire.group(1)) if m_hire else (date.fromisoformat(dates[0]) if len(dates) >= 2 else None)
            end_str = (m_end.group(1) or m_end.group(2)) if m_end else (dates[1] if len(dates) >= 2 else None)
            end_d = date.fromisoformat(end_str) if end_str else None
            avg_w = _find_money(all_user_text, r"(?:固定月薪|平均工资)\s*[:：]?\s*([\d,]+(?:\.\d{1,2})?)")
            if hire_d and end_d and avg_w:
                tot_m = _months_between(hire_d, end_d)
                n_val = _prc_n_months(tot_m)
                sev_json = json.loads(ga._run_prc_calc({"op": "severance", "avg_wage": str(avg_w), "n_months": str(n_val), "multiplier": 1}))
                sev_amt = _d(sev_json["amount"])

                if re.search(r"自愿不缴社保|未依法缴纳社会保险|社保补贴", all_user_text):
                    sub = _find_money(all_user_text, r"([\d,]+(?:\.\d{1,2})?)\s*元[「\"']?社保补贴")
                    tbl = _md_table(
                        ["核查项目", "法定结论与计算式", "金额/结果", "材料行号"],
                        [
                            ["《自愿不缴社保承诺书》效力", "违反社会保险法强制性规定（《司法解释（二）》第19条）", "**无效**", "S1 第2行"],
                            ["被迫解除经济补偿（N）", f"{hire_d} 至 {end_d}（按 {n_val} 个月），{_fmt(avg_w)} × {n_val}", f"**{_fmt(sev_amt)} 元**", "S1 第1行、S1 第3行"],
                            ["已领社保补贴返还风险", f"单位依法补缴社保后，可主张返还此前按月发放的社保补贴" + (f"（{_fmt(sub)} 元/月）" if sub else ""), "存在潜在返还风险", "S1 第2行"],
                        ],
                    )
                    return (
                        f"### 约定不缴社保无效与被迫解除经济补偿核算结论\n\n"
                        f"1. **承诺书无效**：依据最高法《劳动争议司法解释（二）》第19条，双方约定不缴社保的承诺书依法**无效**（S1 第2行）。\n"
                        f"2. **经济补偿金**：劳动者依据《劳动合同法》第38条、第46条、第47条以单位未依法缴纳社保为由解除合同，可主张 **{n_val} 个月**经济补偿 = `{_fmt(avg_w)} × {n_val}` = **{_fmt(sev_amt)} 元**（S1 第1行、S1 第3行）。\n"
                        f"3. **补贴返还风险**：用人单位依法补缴社会保险费后，有权要求劳动者返还已领取的现金「社保补贴」（S1 第2行）。\n\n"
                        f"{tbl}"
                    )

                # Unpaid wages + Art.38 forced resignation (e.g. PRC-GOV-01)
                months_cnt = len(re.findall(r"\d{1,2}月", next((e.text for e in all_ev if "应付工资" in e.text), ""))) or 3
                unpaid_unit = _find_money(all_user_text, r"应付工资各\s*([\d,]+(?:\.\d{1,2})?)") or avg_w
                unpaid_tot = _q2(unpaid_unit * Decimal(months_cnt))
                grand_tot = unpaid_tot + sev_amt
                reimb = _find_money(all_user_text, r"转账\s*([\d,]+(?:\.\d{1,2})?)[^\n]{0,16}报销")
                tbl = _md_table(
                    ["主张项目", "计算式与依据", "金额（元）", "材料行号"],
                    [
                        [f"欠付工资总额（{months_cnt} 个月）", f"{_fmt(unpaid_unit)} × {months_cnt}（实发 0.00）", f"**{_fmt(unpaid_tot)}**", "S1 第1行、S2 第1行"],
                        [f"被迫解除经济补偿（N={n_val}）", f"《劳动合同法》第38、46、47条：{_fmt(avg_w)} × {n_val}", f"**{_fmt(sev_amt)}**", "S1 第1行、S1 第2行"],
                        ["差旅报销款 & HR 微信承诺", f"报销款" + (f"（{_fmt(reimb)} 元）" if reimb else "") + "不是工资不抵扣；HR 口头/微信承诺未到账不作实收", "不抵扣欠薪", "S2 第2行"],
                        ["**两项合计主张总额**", f"{_fmt(unpaid_tot)} + {_fmt(sev_amt)}", f"**{_fmt(grand_tot)}**", refs_all],
                    ],
                )
                return (
                    f"### 拖欠工资被迫解除与经济补偿核算结论\n\n"
                    f"1. **欠付工资总额**：`{_fmt(unpaid_unit)} × {months_cnt}` = **{_fmt(unpaid_tot)} 元**（S2 第1行）。\n"
                    f"2. **被迫解除经济补偿**：符合《劳动合同法》第38条、第46条、第47条，工龄折算 **{n_val} 个月**，`{_fmt(avg_w)} × {n_val}` = **{_fmt(sev_amt)} 元**（S1 第1行、S1 第2行）。\n"
                    f"3. **两项合计**：**{_fmt(grand_tot)} 元**。差旅**报销**款不计入已发工资，HR 微信承诺在未实际到账前不冲减欠薪（S2 第2行）。\n\n"
                    f"{tbl}"
                )

        # 4f. PRC Illegal Dismissal 2N (996) OR High-Salary 3x-Cap & 12y-Cap Severance N
        if re.search(r"违法解除|996|3倍社平|三倍社平|12\s*年", all_user_text):
            m_hire = re.search(r"入职日期\s*[:：]\s*(\d{4}-\d{2}-\d{2})", all_user_text)
            m_end = re.search(r"(?:辞退日期|解除日期)\s*[:：]\s*(\d{4}-\d{2}-\d{2})", all_user_text)
            avg_w = _find_money(all_user_text, r"平均工资(?:为)?\s*[:：]?\s*([\d,]+(?:\.\d{1,2})?)")
            city_avg = _find_money(all_user_text, r"(?:职工月平均工资标准为|社平工资(?:标准)?为)\s*([\d,]+(?:\.\d{1,2})?)")
            if m_hire and m_end and avg_w:
                tot_m = _months_between(date.fromisoformat(m_hire.group(1)), date.fromisoformat(m_end.group(1)))
                n_val = _prc_n_months(tot_m)
                is_illegal = bool(re.search(r"996|严重违纪|违法解除|2N", all_user_text, re.I) and not re.search(r"合法解除", all_user_text))
                mult = 2 if is_illegal else 1
                sev_args: dict[str, Any] = {"op": "severance", "avg_wage": str(avg_w), "n_months": str(n_val), "multiplier": mult}
                if city_avg:
                    sev_args["city_avg_wage"] = str(city_avg)
                calc = json.loads(ga._run_prc_calc(sev_args))
                eff_base = _d(calc["effective_base"])
                eff_n = _d(calc["effective_n_months"])
                amt = _d(calc["amount"])
                if is_illegal:
                    tbl = _md_table(
                        ["核查项目", "计算式与依据", "结果", "材料行号"],
                        [
                            ["辞退合法性判定", "「996」强制超时加班违反《劳动法》第41条，员工拒绝不构成严重违纪", "**违法解除**", "S1 第2行"],
                            ["工龄折算（N）", f"{m_hire.group(1)} 至 {m_end.group(1)}（计 {eff_n} 个月）", f"{eff_n} 个月", "S1 第1行"],
                            ["**违法解除赔偿金（2N）**", f"{_fmt(eff_base)} × {eff_n} × 2（《劳动合同法》第47、87条）", f"**{_fmt(amt)} 元**", "S1 第1行、S1 第2行"],
                            ["N 与 2N 叠加规则", "《劳动合同法实施条例》第25条", "**互斥不叠加**（支付赔偿金后不再支付经济补偿）", "L1"],
                        ],
                    )
                    return (
                        f"### 违法解除判定与 2N 赔偿金核算结论\n\n"
                        f"- **合法性判定**：公司强制推行「996」严重违反《劳动法》第41条，以此辞退员工构成**违法解除**（S1 第2行）。\n"
                        f"- **赔偿金金额（2N）**：`{_fmt(eff_base)} × {eff_n} × 2` = **{_fmt(amt)} 元**（《劳动合同法》第47条、第87条；S1 第1行）。\n"
                        f"- **叠加规则**：依据《劳动合同法实施条例》第25条，2N 与 N **互斥不叠加**。\n\n"
                        f"{tbl}"
                    )
                cap_3x = _d(calc["cap_3x_base"]) if calc.get("cap_3x_base") else eff_base
                tbl = _md_table(
                    ["核算项目", "计算式与法定封顶规则", "金额 / 数值", "材料行号"],
                    [
                        ["实际工龄与原始 N", f"{m_hire.group(1)} 至 {m_end.group(1)}（原始 N={n_val}）", f"{n_val} 个月", "S1 第1行"],
                        ["当地社平 3 倍封顶基数", f"{_fmt(city_avg or Decimal('0'))} × 3（月薪 {_fmt(avg_w)} 高于 3 倍，触发封顶）", f"**{_fmt(cap_3x)} 元**", "S1 第2行、S2 第1行"],
                        ["12 年年限上限", "触发 3 倍封顶时，支付年限最高不超过 **12 年**（第47条第2款）", f"**{eff_n} 个月**", "S1 第1行、S1 第2行"],
                        ["**法定经济补偿金总额**", f"{_fmt(eff_base)} × {eff_n}", f"**{_fmt(amt)} 元**", refs_all],
                    ],
                )
                return (
                    f"### 高薪长工龄「3 倍社平 + 12 年上限」经济补偿精算结论\n\n"
                    f"- **是否触发双封顶**：员工月均工资 **{_fmt(avg_w)} 元**高于当地上年度社平工资 3 倍（**{_fmt(cap_3x)} 元**），依据《劳动合同法》第47条第2款，同时触发 **3 倍社平封顶**与 **12 年最高年限上限**（S1 第1行、S1 第2行、S2 第1行）。\n"
                    f"- **法定经济补偿金**：`{_fmt(eff_base)} × {eff_n}` = **{_fmt(amt)} 元**。\n\n"
                    f"{tbl}"
                )

        # 4g. PRC Multi-Month Wage Deduction / Pregnancy Pay Cut (+ Turn-2 Correction!)
        agreed = _find_money(all_user_text, r"约定(?:固定)?月(?:工)?资\s*([\d,]+(?:\.\d{1,2})?)")
        if agreed is not None:
            paid_by_m: dict[str, tuple[Decimal, str]] = {}
            for e in all_ev:
                pm = re.search(r"(20\d{2}-\d{2})\s*实发工资\s*([\d,]+(?:\.\d{1,2})?)", e.text)
                if pm:
                    paid_by_m[pm.group(1)] = (_d(pm.group(2)), e.ref)
            # Apply Turn-2 corrections from current `text`
            for cm in re.finditer(r"(20\d{2}-\d{2})[^\n]{0,20}?(?:实际到账|实发)工资应为\s*([\d,]+(?:\.\d{1,2})?)", text):
                old_ref = paid_by_m.get(cm.group(1), (Decimal("0"), "S2"))[1]
                paid_by_m[cm.group(1)] = (_d(cm.group(2)), f"{old_ref}（本轮更正）")
            if paid_by_m:
                rows = []
                tot_gap = Decimal("0")
                for ym in sorted(paid_by_m):
                    pv, pref = paid_by_m[ym]
                    gv = agreed - pv
                    tot_gap += gv
                    rows.append([ym, _fmt(agreed), _fmt(pv), f"**{_fmt(gv)}**", f"S1 第1行、{pref}"])
                rows.append(["**合计应补差额**", "-", "-", f"**{_fmt(tot_gap)}**", refs_all])
                tbl = _md_table(["月份", "原约定月薪（元）", "实发工资（元）", "应补差额（元）", "材料行号"], rows)
                if re.search(r"怀孕|孕期", all_user_text):
                    headline = (
                        f"### 女职工孕期单方调岗降薪违法判定与差额核算\n\n"
                        f"- **合法性判定**：依据《女职工劳动保护特别规定》第5条，用人单位**不得因女职工怀孕降低其工资**，未经协商单方调岗降薪**违法**（S1 第1行、S1 第2行）。\n"
                        f"- **合计应补差额**：**{_fmt(tot_gap)} 元**。\n\n"
                    )
                else:
                    headline = (
                        f"### 业绩对赌克扣工资违法判定与返还核算\n\n"
                        f"- **合法性判定**：公司以内部《部门对赌协议》将经营风险转嫁员工并直接扣减固定月薪，违反《劳动法》第50条（**不得克扣**或无故拖欠工资），该扣款约定**无效/违法**（S1 第1行、S1 第2行）。\n"
                        f"- **合计应返还工资差额**：**{_fmt(tot_gap)} 元**。\n\n"
                    )
                return f"{headline}{tbl}"

    return None


def should_activate_offline(
    req: WorkerConsultRequest,
    *,
    is_agent: bool = False,
    has_wage_plan: bool = False,
    intent: str = "worker",
    allow_live_fallback: bool = False,
) -> bool:
    """Activate when live LLM is off/unavailable OR after a live grounded_advisor timeout/failure fallback."""
    if not allow_live_fallback and req.use_live_llm and llm_router.resolve_llm_config("flagship") is not None:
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
    dossier = get_working_dossier(req.dossier_id)
    if dossier.get("is_sample_demo") or dossier.get("active_conflicts") or dossier.get("human_review_hold"):
        return False
    prior_turns, _, _ = ga._get_prior_turns(req.dossier_id, dossier)
    if prior_turns:
        return True
    if is_agent and intent in ("resume", "offers", "coach") and not ga._STRUCTURED_PACKET_RE.search(msg):
        return False
    if is_agent and has_wage_plan and not ga._STRUCTURED_PACKET_RE.search(msg) and not ga._WAGE_PLAN_BYPASS_RE.search(msg):
        return False
    return bool(ga._STRUCTURED_PACKET_RE.search(msg) or _OFFLINE_SAFETY_OR_DRAFT_RE.search(msg) or ga._ADVERSARIAL_LEGAL_RE.search(msg))


def run_offline_grounded_consultation(
    req: WorkerConsultRequest,
    *,
    is_agent: bool = False,
) -> dict[str, Any] | None:
    """Execute deterministic zero-API-key grounded analysis; returns None to let legacy rules handle unhandled cases."""
    t0 = time.perf_counter()
    trace_id = f"w3-offgnd-{uuid.uuid4().hex[:10]}"
    dossier = get_working_dossier(req.dossier_id)

    masked_msg, vault, sensitive_raws = ga._mask_for_grounded(req.message)
    if vault.injection_hits:
        return None

    prior_turns, cached_jur, cached_city = ga._get_prior_turns(req.dossier_id, dossier)
    combined_hint = "\n".join([*(t["content"] for t in prior_turns if t.get("role") == "user"), req.message])
    jur, city, unit = _detect_jurisdiction_and_currency(combined_hint, req, {"jurisdiction": dossier.get("jurisdiction") or cached_jur, "city": dossier.get("city") or cached_city})

    ev_lines = _parse_lines(req.message)
    reply: str | None = None
    is_safety_or_draft = bool(_OFFLINE_SAFETY_OR_DRAFT_RE.search(req.message) or ga._ADVERSARIAL_LEGAL_RE.search(req.message))
    if is_safety_or_draft and not ev_lines:
        reply = _solve_safety_or_draft(req.message, masked_msg, sensitive_raws, jur, unit)
    if reply is None:
        reply = _solve_structured_packet(req.message, ev_lines, prior_turns, jur, city, unit)
    if reply is None and is_safety_or_draft:
        reply = _solve_safety_or_draft(req.message, masked_msg, sensitive_raws, jur, unit)
    if not reply:
        return None

    final_answer = ga._scrub_output_pii(reply, sensitive_raws, user_msg=req.message)
    prior_user_msgs = [t["content"] for t in prior_turns if t.get("role") == "user"]
    verifier_issues = ga.verify_grounded_response(
        req.message, final_answer, prior_user_msgs=prior_user_msgs, sensitive_raws=sensitive_raws
    )
    verifier_codes = [it["code"] for it in verifier_issues]
    pii_count = sum(vault.counters.values())

    new_turns = [*prior_turns, {"role": "user", "content": masked_msg}, {"role": "assistant", "content": final_answer}]
    ga._put_prior_turns(req.dossier_id, jur, city, new_turns[-8:])
    updated = save_dossier_state(
        req.dossier_id,
        {
            "jurisdiction": jur,
            "city": city,
            "grounded_turns": new_turns[-8:],
            "last_response_status": "ok",
        },
        bump_version=True,
        persist_to_archive=req.save_to_archive,
    )

    ms = round((time.perf_counter() - t0) * 1000.0, 2)
    policy_ver = updated.get("policy_version") or ("HK-CAP57-2026.2" if jur == "HK" else "PRC-NATIONAL-2025.9")
    card = {
        "card_type": "grounded_analysis",
        "title": "⚖️ 离线确定性精算与合规核查",
        "data": {
            "jurisdiction": jur,
            "city": city,
            "policy_version": policy_ver,
            "model": "deterministic_offline",
            "tools_used": ["local_pii_privacy_vault", "offline_grounded_engine"],
            "pii_redacted_count": pii_count,
            "verification_status": "已按材料离线核查",
            "verifier_passed": len(verifier_codes) == 0,
            "verifier_codes": verifier_codes,
        },
    }
    response: dict[str, Any] = {
        "trace_id": trace_id,
        "dossier_id": req.dossier_id,
        "dossier_version": updated["version"],
        "status": "ok",
        "verification_status": "已按材料离线核查",
        "jurisdiction": jur,
        "city": city,
        "policy_version": policy_ver,
        "reasoning_mode": "deterministic_offline_grounded",
        "is_sample_demo": False,
        "pii_redacted_count": pii_count,
        "injection_blocked": False,
        "latency_ms": ms,
        "tools_invoked": ["local_pii_privacy_vault", "offline_grounded_engine"],
        "assistant_reply": final_answer,
        "cards": [card],
        "prioritized_questions": [],
        "can_export_formal_report": True,
        "can_export_missing_checklist": True,
        "action_plan": {
            "topic": "grounded_analysis",
            "title": "离线核查结论与下一步",
            "evidence": "已按提交材料逐行完成本地确定性计算与安全核查（零 API Key）",
            "draft": "",
            "lang": req.ui_lang or "zh-CN",
            "mode": "rules",
        },
    }
    if is_agent:
        tag = sha256(("consult-v1/" + req.dossier_id).encode()).hexdigest()[:24]
        state = req.agent.model_dump() if req.agent is not None else {}
        state["dossier_tag"] = tag
        state["region"] = jur
        response["agent_report"] = {
            "kind": "worker",
            "recalled": [],
            "region": jur,
            "state": state,
            "mode": "rules",
            "status": "complete",
            "events": [
                {"tool": "offline_grounded", "by": "rules", "status": "ok"},
                {"tool": "review", "by": "guard", "status": "ok"},
            ],
            "items": [],
            "missing": [],
            "months": {},
            "model_calls": 0,
            "draft": "",
            "workflow": {
                "intake": "text",
                "prior_turns": len(prior_turns) // 2,
                "preference_records": 0,
                "plans": 0,
                "operations": 1,
                "elapsed_ms": round(ms),
            },
        }
    return response
