"""Typed worker inputs and deterministic, reviewable reports. No network or side effects."""

import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from statistics import median
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .action_desk import Evidence
from .pay_mentions import pay_mentions, pay_period
from .public_search import TRACKS
from .worker_mcp import Area


class Entry(Evidence):
    excerpt: str = Field("", max_length=1200)
    basis: str = Field("", max_length=80)


class Sheet(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    period: str = Field(pattern=r"^20\d\d-(?:0[1-9]|1[0-2])$")
    due: Decimal = Field(ge=0, le=10000000, decimal_places=2)
    paid: Decimal = Field(ge=0, le=10000000, decimal_places=2)
    hourly: Decimal | None = Field(None, gt=0, le=100000, decimal_places=4)
    weekday: Decimal = Field(Decimal(0), ge=0, le=744, decimal_places=2)
    rest: Decimal = Field(Decimal(0), ge=0, le=744, decimal_places=2)
    holiday: Decimal = Field(Decimal(0), ge=0, le=744, decimal_places=2)

    @model_validator(mode="after")
    def validate_hours(self):
        if self.weekday + self.rest + self.holiday > 744 or (
            self.weekday + self.rest + self.holiday and not self.hourly
        ):
            raise ValueError("hours")
        return self


class Request(Area):
    kind: Literal[
        "bundle",
        "timeline",
        "pay",
        "letter",
        "employer",
        "jobs",
        "resume",
        "policy",
        "monitor",
    ]
    lang: Literal["zh-CN", "zh-HK", "en"] = "zh-CN"
    dossier_id: str = Field("", max_length=80)
    version: int = Field(0, ge=0)
    evidence: list[Entry] = Field(default_factory=list, max_length=50)
    requests: str = Field("", max_length=1400)
    narrative: str = Field("", max_length=3000)
    wages: list[Sheet] = Field(default_factory=list, max_length=36)
    standard: bool = False
    summary: str = Field("", max_length=3000)
    employer: str = Field("", max_length=80)
    signer: str = Field("", max_length=80)
    flags: list[Literal["advance", "personal", "identity", "vague"]] = Field(
        default_factory=list, max_length=4
    )
    track: str = Field("tech", max_length=18)
    listings: str = Field("", max_length=6000)
    cv: str = Field("", max_length=12000)
    targets: str = Field("", max_length=3000)
    query: str = Field("", max_length=400)
    engines: list[Literal["exa", "tavily", "brave", "deepseek"]] = Field(
        default_factory=list, max_length=4
    )
    consent: bool = False

    @model_validator(mode="after")
    def validate_scope(self):
        if (self.narrative or self.requests) and (
            self.kind != "bundle"
            or not self.narrative.strip()
            or not self.requests.strip()
            or not self.dossier_id
            or self.version < 1
        ):
            raise ValueError("application")
        if self.region == "HK" and self.city or self.track not in TRACKS:
            raise ValueError("region")
        if self.engines and (
            not self.consent
            or self.kind not in {"employer", "jobs", "policy"}
            or len(set(self.engines)) != len(self.engines)
        ):
            raise ValueError("permission")
        if len({x.period for x in self.wages}) != len(self.wages):
            raise ValueError("period")
        if self.region == "HK" and any(x.rest or x.holiday for x in self.wages):
            raise ValueError("region")
        if (
            self.region == "PRC"
            and not self.standard
            and any(x.weekday or x.rest or x.holiday for x in self.wages)
        ):
            raise ValueError("working hours not confirmed")
        return self


def report(title, summary=""):
    return {
        "title": title,
        "summary": summary,
        "sections": [],
        "links": [],
        "sheets": {},
    }


def block(out, heading, *lines):
    out["sections"].append({"heading": heading, "lines": [str(x) for x in lines if x]})


def link(out, title, url):
    if not any(x["url"] == url for x in out["links"]):
        out["links"].append({"title": title, "url": url})


def employer_review(q: Request):
    out = report("雇主核对报告", q.employer + " · 请核实签约、用工及收款主体。")
    risks = []
    if (
        q.signer
        and re.sub(r"\s", "", q.signer).casefold()
        != re.sub(r"\s", "", q.employer).casefold()
    ):
        risks.append(
            f"招聘主体与拟签约主体名称不同。拟签约方为 {q.signer}，请核对是否涉及派遣、外包或关联公司。"
        )
    if not q.signer:
        risks.append("尚无签约主体全称，请索取合同首页。")
    rules = {
        "advance": "要求预付费用，付款前先核实收费依据和退款条款。",
        "personal": "收款人为个人，先核实账户归属及书面授权。",
        "identity": "要求交出证件原件，先明确用途、保管及归还安排。",
        "vague": "待遇仅口头说明，请把岗位、固定工资、奖金条件写入书面文件。",
    }
    risks.extend(rules[k] for k in dict.fromkeys(q.flags))
    block(
        out,
        "需核实的线索",
        *(risks or ["未发现所选异常项。未查到公开记录也不能证明企业安全。"]),
    )
    if q.region == "HK":
        link(
            out,
            "香港公司注册处 · 查册",
            "https://www.cr.gov.hk/tc/electronic/e-servicesportal/faq/e-search.htm",
        )
        block(
            out,
            "登记核验",
            "核对中英文名称、商业登记号码与现况。周报仅覆盖近期成立或更名记录。",
        )
    else:
        link(out, "国家企业信用信息公示系统", "https://www.gsxt.gov.cn/")
        link(out, "信用中国", "https://www.creditchina.gov.cn/")
        block(
            out,
            "登记核验",
            "在官方入口核对统一社会信用代码、登记状态、经营异常和行政处罚。尚未取得企业完整档案。",
        )
    block(
        out,
        "发给招聘方",
        f"您好，烦请确认「{q.employer}」的登记编号、实际签约及发薪主体，并提供书面岗位和薪资说明，方便我核对。",
    )
    return out


def chronology(q: Request):
    out = report("证据时间线", "日期以材料标注为准。下列差异需按原件、期间和口径核实。")
    rows = [["原目录序号", "日期", "材料", "来源", "拟证明事项", "识别范围"]]
    observations = {}
    gaps = []

    def day(r):
        try:
            return date.fromisoformat(r.date).isoformat()
        except ValueError:
            return ""

    for i, r in sorted(enumerate(q.evidence, 1), key=lambda x: day(x[1]) or "9999"):
        dt = day(r)
        rows.append([i, dt or "待核", r.name, r.source, r.purpose, r.basis])
        block(
            out,
            f"{dt or '日期待核'}   /   {i}. {r.name}",
            r.source + " · " + r.purpose,
            r.basis,
        )
        if not dt:
            gaps.append(f"材料 {i} 缺少有效日期")
        if not r.excerpt:
            gaps.append(f"材料 {i} 未读取正文")
        period, _ = pay_period(r)
        for obs in pay_mentions(r.excerpt, q.region):
            label = obs.label
            if label in {"实发", "应发", "到账"}:
                if not period:
                    continue
                label += f"（参考月 {period}）"
            label += f" {obs.currency}"
            observations.setdefault(label, {}).setdefault(obs.value, []).append(
                f"#{i} {obs.quote}"
            )
        date_pattern = r"(入职日|入職日|离职日|離職日|入职日期|最後工作日|最后工作日)\s*[:：]?\s*(20\d\d[-/年]\d{1,2}[-/月]\d{1,2})"
        for m in re.finditer(date_pattern, r.excerpt):
            name = m[1].translate(str.maketrans("職離後", "职离后")).removesuffix("期")
            y, month, d = map(int, re.split("[-/年月]", m[2]))
            try:
                day_value = date(y, month, d).isoformat()
            except ValueError:
                gaps.append(f"材料 {i} 的「{m[0]}」不是有效日期")
                continue
            observations.setdefault(name, {}).setdefault(day_value, []).append(
                f"#{i} {m[0][:70]}"
            )
    conflicts = [
        f"{label}出现不同记录，请核对原件、版本与适用期间。"
        + " / ".join(v[0] for v in values.values())
        for label, values in observations.items()
        if len(values) > 1
    ]
    block(
        out,
        "可能存在差异",
        *(conflicts[:12] or ["已读取片段中未发现同名字段差异。仍需逐份核对。"]),
    )
    block(out, "补充材料", *(gaps[:50] or ["请保留原件和完整上下文。"]))
    out["summary"] = (
        f"{len(q.evidence)} 份材料 · {len(conflicts)} 组差异线索 · {len(gaps)} 个待核项"
    )
    out["sheets"]["证据时间线"] = rows
    return out


def payroll(q: Request):
    hk = q.region == "HK"
    cur = "HKD" if hk else "CNY"
    out = report("工资与加班核对表")
    rows = [
        [
            "月份",
            "币种",
            "同口径应付",
            "同口径已付",
            "差额",
            "时薪",
            "加班时数",
            "休息日未补休",
            "法定休假日",
            "加班参考额",
        ]
    ]
    total = ot = excess = Decimal(0)

    def money(n):
        return n.quantize(Decimal(".01"), rounding=ROUND_HALF_UP)

    for r in sorted(q.wages, key=lambda x: x.period):
        gap = r.due - r.paid
        total += max(gap, Decimal(0))
        excess += max(-gap, Decimal(0))
        hours = (
            r.weekday if hk else r.weekday * Decimal("1.5") + r.rest * 2 + r.holiday * 3
        )
        overtime = money((r.hourly or Decimal(0)) * hours)
        ot += overtime
        rows.append(
            [
                r.period,
                cur,
                float(r.due),
                float(r.paid),
                float(gap),
                float(r.hourly or 0),
                float(r.weekday),
                float(r.rest),
                float(r.holiday),
                float(overtime),
            ]
        )
        block(
            out,
            r.period,
            f"应付 {r.due:,.2f} - 已付 {r.paid:,.2f} = {gap:,.2f} {cur}",
            f"加班参考 {overtime:,.2f} {cur}" if hours else "未填加班时数",
        )
    if not q.wages:
        out["summary"] = "使用当前案卷已核对的项目。未单独提供月度工资差额或加班时数。"
        return out
    out["sheets"]["月度工资"] = rows
    out["amounts"] = [cur, f"{total:,.2f}", f"{ot:,.2f}"]
    out["summary"] = (
        f"同口径差额 {cur} {total:,.2f} · 加班参考 {ot:,.2f}（独立列示，避免重复相加）"
    )
    out["excess"] = f"{excess:,.2f}"
    if excess:
        block(out, "跨月款项待查",
              f"高于应付的部分 {cur} {excess:,.2f}，单独列示，未冲抵其他月份。请核实补发期间。")
    if hk:
        block(out, "计算口径", "仅按填写的约定加班时薪乘时数。请对照合约及工资记录。")
        link(out, "香港劳工处", "https://www.labour.gov.hk/tc/legislat/content2.htm")
    else:
        block(
            out,
            "计算口径",
            "仅作标准工时情景测算。核实的时薪 ×（工作日延时 × 1.5 + 休息日未补休 × 2 + 法定休假日 × 3）。已付加班费需另核减。",
        )
        link(
            out,
            "劳动法第四十四条",
            "https://sjt.ln.gov.cn/sjt/sjzc/flfg/2026092409524138388/index.shtml",
        )
    block(
        out,
        "复核",
        "先统一税前或税后口径。负差额请核对跨月补发及扣款，差额不直接认定为欠薪。",
    )
    return out


def terms(s):
    return set(re.findall(r"(?=([\u3400-\u9fff]{2}))", s.lower())) - {""} | set(
        re.findall(r"[a-z][a-z0-9+#.]{1,29}", s.lower())
    )


def display_skills(text, experience):
    # Keep bigrams for search scoring only. Display complete, supported terms.
    skill_names = (
        "自动化测试", "软件测试", "数据分析", "项目管理", "市场营销", "内容策划",
        "软件开发", "客户服务", "人力资源", "平面设计", "产品设计", "销售", "运营",
        "财务", "教育", "医疗", "工程", "人工智能", "机器学习", "電腦", "軟件測試",
        "自動化測試", "數據分析", "項目管理", "市場營銷", "客戶服務", "營運",
    )
    common = terms(experience) & terms(text)
    return [s for s in skill_names if s in text and s in experience] + sorted(
        token for token in common if token.isascii()
    )


def targeted_cv(q: Request):
    out = report(
        "岗位定制简历",
        "每份草稿只引用本人提供的经历。请在本机补齐联系方式并删除无关内容。",
    )
    out["resume"] = True
    lines = [s.strip()[:500] for s in q.cv.splitlines() if s.strip()][:100]
    for goal in [s.strip() for s in q.targets.splitlines() if s.strip()][:3]:
        tokens = terms(goal)

        def score(s, tokens=tokens):
            return len(terms(s) & tokens)

        ranked = sorted(lines, key=score, reverse=True)
        selected = [s for s in ranked if score(s)][:10]
        if not selected:
            selected = ranked[:5]
        matched = display_skills(goal, " ".join(selected))
        block(out, goal[:120], *selected)
        block(
            out,
            "修改提示",
            "已在经历中找到的岗位关键词片段 · " + "、".join(matched[:12])
            if matched
            else "未找到直接关键词重合。下列经历仅按原顺序选取，请手动匹配。",
            "核实项目日期、个人职责和可证明的成果。不要添加未经证实的技能。",
        )
    return out


def rank_jobs(q: Request, jobs):
    out = report(
        "岗位与薪资对照", "候选来自公开职位或自行录入的清单。请核实截止日和薪资口径。"
    )
    track = TRACKS[q.track]
    header = ["职位", "单位", "薪酬原文", "截止", "来源", "匹配词"]
    rows = [header]
    inputs = []
    for s in q.listings.splitlines()[:40]:
        if not s.strip():
            continue
        title, org, pay, end = (s.split("|") + [""] * 3)[:4]
        inputs.append({"title": title, "org": org, "pay": pay, "end": end, "url": ""})
    for j in [*inputs, *jobs]:
        key = j["title"].lower()
        hits = [w for w in track if (w.lower() in key)]
        hits += display_skills(key, q.cv)[:8]
        if not hits and j not in inputs:
            continue
        rows.append(
            [
                j["title"][:180],
                j["org"][:180],
                j["pay"][:180],
                j["end"][:30],
                j["url"] or "自行提供",
                "、".join(dict.fromkeys(hits)) or "待比对",
            ]
        )
    rows[1:] = sorted(
        rows[1:],
        key=lambda r: 0 if r[-1] == "待比对" else len(r[-1].split("、")),
        reverse=True,
    )[:30]
    for title, org, pay, end, url, hit in rows[1:]:
        block(
            out,
            title,
            " · ".join(filter(None, [org.strip(), pay.strip() or "薪酬待核", end.strip() or "截止日期待核"])),
            "匹配词 · " + hit,
        )
        if url.startswith("https://csboa2.csb.gov.hk/"):
            link(out, title, url)
    if len(rows) == 1:
        block(
            out,
            "缺少匹配职位",
            "请切换方向或粘贴招聘信息，按职位、单位、薪酬、截止日期逐行核对。",
        )
    cur = "HKD" if q.region == "HK" else "CNY"
    # Compare only unambiguous monthly salaries explicitly entered in this regional table.
    unit = (
        r"(?:HKD|港元|港币|HK\$)" if q.region == "HK" else r"(?:CNY|RMB|人民币|元|￥)"
    )
    salaries = []
    for row in rows[1:]:
        if row[4] != "自行提供":
            continue
        raw = re.sub(r"\s", "", row[2])
        m = re.fullmatch(
            rf"(?:月薪)?{unit}?(\d{{1,7}}|\d{{1,3}}(?:,\d{{3}}){{1,2}}){unit}?(?:/月)?",
            raw,
            re.IGNORECASE,
        )
        if m and 0 < (n := int(m[1].replace(",", ""))) <= 10000000:
            salaries.append(n)
    if len(salaries) >= 2:
        block(
            out,
            "自填职位月薪对比",
            f"{len(salaries)} 个明确月薪样本 · {cur} {min(salaries):,} 至 {max(salaries):,} · 中位数 {median(salaries):,.2f}。仅限表内自填样本，不代表市场水平。",
        )
    out["sheets"]["岗位对照"] = rows
    if q.region == "HK":
        link(out, "互动就业服务", "https://www.jobs.gov.hk/")
        link(
            out,
            "统计处 · 行业月收入中位数",
            "https://www.censtatd.gov.hk/sc/web_table.html?id=210-06316A",
        )
    else:
        link(out, "就业在线", "https://www.jobonline.cn/")
        link(
            out,
            "国家统计局 · 城镇单位平均工资",
            "https://www.stats.gov.cn/sj/zxfb/202605/t20260515_1963707.html",
        )
    return out
