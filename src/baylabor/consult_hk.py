"""Local, period-aware HK employment checks. Never reproduce free-form input."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta
from decimal import Decimal as D

_EFFECTIVE = date(2026, 1, 18)
_VERIFIED_THROUGH = date(2026, 12, 31)
_MW_URL = "https://www.labour.gov.hk/tc/faq/smw_basic_principles.htm"
_CC_URL = "https://www.labour.gov.hk/tc/labour/Continuous_Contract_EduTool.htm"
_RATES = (
    (
        date(2019, 5, 1),
        D("37.50"),
        "https://www.labour.gov.hk/tc/public/iprd/2019/chapter6.html",
    ),
    (
        date(2023, 5, 1),
        D("40.00"),
        "https://www.info.gov.hk/gia/general/202305/01/P2023042700422.htm",
    ),
    (
        date(2025, 5, 1),
        D("42.10"),
        "https://www.info.gov.hk/gia/general/202505/01/P2025042900229.htm",
    ),
    (date(2026, 5, 1), D("43.10"), "https://www.labour.gov.hk/tc/news/mwo.htm"),
)
_MONTHS = [
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
]
_DAY = re.compile(
    r"(?<!\d)(?P<y>20\d\d)[年./-]\s*(?P<m>\d{1,2})[月./-]\s*(?P<d>\d{1,2})(?!\d)"
    r"(?![.]\d|\s*(?:[个個半]|小[时時]|hours?\b|元|港元))[日号號]?"
    r"|\b(?:(?P<day>\d{1,2})\s+(?P<month>" + "|".join(_MONTHS) + r")|"
    r"(?P<mo>" + "|".join(_MONTHS) + r")\s+(?P<dd>\d{1,2})),?\s+(?P<year>20\d\d)\b",
    re.IGNORECASE,
)
_SHORT_DAY = re.compile(r"(?<![\d年月./-])(?P<m>\d{1,2})月\s*(?P<d>\d{1,2})[日号號]")
_NON_WORK_PREFIX = re.compile(
    r"(?:[发發](?:薪|[粮糧]|工[资資])日?|付款日?|入[账帳賬]日?|[签簽][发發]日?|出生日期|生日|"
    r"payday|date of birth|issued on|paid on|paid in)\s*(?:[为為是:=]|on|in)?\s*$",
    re.IGNORECASE,
)
_NON_WORK_SUFFIX = re.compile(
    r"^\s*(?:底|初|末)?\s*(?:才|是|[为為]|实际|實際)?\s*"
    r"(?:[发發](?:薪|[粮糧]|工[资資]|[钱錢]|的)|付款|入[账帳賬]|到账|到賬|[领領](?:薪|工[资資]))"
)
_UNRESOLVED_DATE = re.compile(
    r"20\d\d|日期.{0,5}(?:不[详詳]|未知|未明)|[没沒].{0,5}日期|(?:上|去|明|前|往)年|"
    r"上[个個]?月|[这這]几年|[过過]去|去年同期|旧[粮糧][单單]|舊糧單|date (?:unknown|missing)|last (?:year|month)",
    re.IGNORECASE,
)
_HK = re.compile(
    r"香港|港[元币幣]|hk\$|\bhong\s*kong\b|\bhk(?:d)?\b|[僱雇][傭佣][条條]例",
    re.IGNORECASE,
)
_MW = re.compile(
    r"最低(?:工[资資]|[时時]薪|薪金|薪酬)|minimum (?:hourly )?wage|\bsmw\b",
    re.IGNORECASE,
)
_CC = re.compile(
    r"[连連][续續]性?(?:合[同约約]|[雇僱]佣|僱傭)|[四4]星期.{0,10}合[约約]|continuous (?:employment|contract)|(?:418|468)\s*(?:[准準][则則]|[规規][则則定]|rule|test)",
    re.IGNORECASE,
)
_CROSS = re.compile(
    r"跨境|[两兩]地|深圳|上海|北京|[广廣]州|[内內]地|人民[币幣]|\b(?:RMB|CNY|mainland|shenzhen|guangzhou)\b",
    re.IGNORECASE,
)
_NUMBER = r"(?<![\d.,])(?:\d{1,3}(?:,\d{3})+|\d{1,6})(?:\.\d{1,2})?(?!\d|[.,/-]\d|[A-Za-z万萬%年月日])"
_HOUR_UNIT = r"(?:[个個]?\s*(?:(?:可|能|[应應])[计計算](?:入)?的?)?(?:小[时時]|工[时時]|[钟鐘][头頭]?)|hours?\b|hrs?\b|h\b)"
_HOURS = re.compile(
    r"(?<![\d.+-])(\d{1,3}(?:\.\d{1,3})?)\s*(?:(?P<half>[个個]半小[时時])|"
    + _HOUR_UNIT
    + r")(?:\s*(?:and\s*)?(?P<minutes>\d{1,2})\s*(?:分[钟鐘]?|min(?:ute)?s?\b))?",
    re.IGNORECASE,
)
_WAGES = re.compile(
    r"(?:(?:可|能|可以)?(?:[计計]入|算[进進入])(?:法定)?最低工[资資]的(?:款[项項]?|工[资資]|薪金|[报報]酬|金[额額])|"
    r"可(?:[计計]入|计算|計算)(?:的)?(?:工[资資]|薪金|薪酬)?|[应應]付工[资資]|本(?:期|月)(?:工[资資]|薪金|薪酬)|"
    r"工[资資](?:合[计計]|[总總][额額])?|[总總]薪金|(?:countable|qualifying|eligible|total|assessable) (?:pay|wages?|salary)|"
    r"(?:paid|received|earned)(?: wages?)?)\s*(?:为|為|是|一?共|共[计計]|只有|合[计計]|is|was|of|:|=)?\s*"
    r"(?:港[币幣]|hk[d$]|\$)?\s*(" + _NUMBER + r")",
    re.IGNORECASE,
)
_UNCLEAR = re.compile(
    r"(?:[約约]|大概|估[计計]|最多|至少|左右|上下|以上|以下|不足|不[超少]于|about|around|up to|at least|approx(?:imately)?)\s*\d|"
    r"(?<![\d./-])[\d零一二两兩三四五六七八九十百]+\s*(?:至|到|~|–|—|-|to)\s*\d+(?:\.\d+)?\s*"
    r"(?:[个個]?(?:小[时時]|[钟鐘][头頭]?)|hours?|hrs?)",
    re.IGNORECASE,
)
_EXEMPT = re.compile(
    r"留宿家庭[佣傭]工|外[佣傭]|[实實][习習][学學]?生|工作[体體][验驗][学學]生|[学學]徒|live.in domestic|student intern|apprentice|work experience student",
    re.IGNORECASE,
)
_FOREIGN = re.compile(
    r"美[元金]|美元|英[镑鎊]|[欧歐]元|(?:USD|GBP|EUR|AUD|CAD)\b|US\$|[£€]",
    re.IGNORECASE,
)

_VALID_WEEK_HOURS = r"(?:\d{1,3}(?:\.\d{1,2})?|\?|待[核定]|不[详詳]|unknown)"
_SEP = r"\s*(?:[,、/;|]|和|及|及[其]?|and\b)\s*"
_SERIES = re.compile(
    r"(?<![\d./-])("
    + _VALID_WEEK_HOURS
    + r"(?:\s*(?:小[时時]|[个個]?[钟鐘][头頭]?|hours?|hrs?))?(?:"
    + _SEP
    + _VALID_WEEK_HOURS
    + r"(?:\s*(?:小[时時]|[个個]?[钟鐘][头頭]?|hours?|hrs?))?){3,11})(?!\d|\.\d)",
    re.IGNORECASE,
)
_SAME = re.compile(
    r"同(?:一|个|個|一家|一位)(?:[家个個])?(?:[雇僱]主|公司|[单單]位|老[板闆])|同一[間间]公司|same (?:company|employer)|"
    r"(?:[没沒]有?|[从從]?未|不曾)(?:更|[变變])?[换換更](?:[过過了])?(?:[雇僱]主|公司|老[板闆])|"
    r"(?:[雇僱]主|公司|老[板闆])(?:一直|始[终終])?(?:[没沒]有?|[从從]?未)(?:更[换換]|[变變换換])",
    re.IGNORECASE,
)
_EMPLOYMENT = re.compile(
    r"入[职職]|到[职職]|[开開]始(?:返工|上班|受[雇僱]|工作|[雇僱](?:我|用))|[日号號](?:[周週]日|星期日)?[开開]始|"
    r"[自從从].{0,16}起|初次上班|第一次(?:上班|返工)|new hire|joined|started|hired|since",
    re.IGNORECASE,
)
_FOUR = re.compile(
    r"(?:四|4)\s*[个個]?(?:完整|整)?(?:[週周]|星期)|(?:four|4)\s+(?:full\s+)?weeks?|week (?:four|4)",
    re.IGNORECASE,
)
_EACH_WEEK = re.compile(
    r"(?:每(?:[周週]|星期)(?:核(?:好|[实實]|[对對])的?|已[确確][认認]的?|[实實][际際]|可[计計](?:入)?的?)?"
    r"(?:工作|工[时時]|[实實]做|做了)?(?:都|全|均|一律)?"
    r"(?:[为為是]|正好|恰好|刚好|剛好|固定|做足)?|each week|per week|weekly hours)"
    r"\s*[:=]?\s*(\d{1,3}(?:\.\d{1,2})?)\s*" + _HOUR_UNIT,
    re.IGNORECASE,
)
_THRESHOLD_CLAUSE = re.compile(
    r"(?:[经經]理[说說]|老[板闆][说說]|[听聽][说說]|(?:朋友|店[长長]|同事)[说說]|[规規]定|[门門]槛|[门門]檻|非要|必[须須]|"
    r"one must|manager says|the rule requires)[^,，;；。!！?？\n]{0,60}"
    r"(?:每[周週]|每星期|小[时時]|[钟鐘]|hours?|weekly)[^,，;；。!！?？\n]{0,35}",
    re.IGNORECASE,
)
_REPEATED_WEEK = re.compile(
    r"(?:(?:第([一二三四1234]))|(?:最[后後]一))[个個]?(?:[週周]|星期)"
    r"(?:的?工[时時]|[实實][际際]|[实實]做)?(?:只有|共|[为為是]|才|做了|做)?"
    r"\s*(\d{1,3}(?:\.\d{1,2})?)\s*" + _HOUR_UNIT,
    re.IGNORECASE,
)


def _pay_date(text, m):
    return _NON_WORK_PREFIX.search(
        text[max(0, m.start() - 28) : m.start()]
    ) or _NON_WORK_SUFFIX.search(text[m.end() : m.end() + 15])


def _validate_work_date(text, m):
    before, after = (
        text[max(0, m.start() - 18) : m.start()],
        text[m.end() : m.end() + 22],
    )
    if re.search(
        r"(?:不是|并非|並非|[没沒]在|[记記]不清|[记記][错錯]|not (?:on|in))\s*$",
        before,
        re.IGNORECASE,
    ) or re.match(
        r"^\s*(?:不是工作日|不是上班日|(?:[没沒]有?|未|不)(?:上班|工作|返工))", after
    ):
        raise ValueError("negated work date")


def _stated_work_year(text, before):
    # Permit a single stated year for a run of dated shifts, but never borrow
    # a birth year, a payment year, or a year from a different period.
    markers = list(re.finditer(r"(?<!\d)(20\d\d)年", text))
    if len(markers) != 1 or markers[0].end() > before:
        raise ValueError("missing work year")
    marker = markers[0]
    tail = text[marker.end() : before]
    if (
        len(tail) > 96
        or _pay_date(text, marker)
        or re.search(
            r"翌|年|次月|另一期|[发發]薪|出生|生日|入[职職]|[签簽][约約]|公告|[颁頒]布|[調调]整|修[订訂]|生效",
            tail,
        )
        or re.search(
            r"不是|[记記][错錯]|并非|並非|出生|入[职職]|[签簽][约約]",
            text[max(0, marker.start() - 9) : marker.start()],
        )
    ):
        raise ValueError("ambiguous work year")
    return int(marker[1])


def _dates(text):
    """Infer a shared year only for a local sequence of unambiguous work dates."""
    events = []
    full = list(_DAY.finditer(text))
    short = _SHORT_DAY.finditer(_DAY.sub(lambda m: " " * len(m[0]), text))
    for m in sorted([*full, *short], key=lambda x: x.start()):
        if _pay_date(text, m):
            continue
        _validate_work_date(text, m)
        if m.re is _SHORT_DAY:
            if not events:
                year = _stated_work_year(text, m.start())
                events.append(
                    (date(year, int(m["m"]), int(m["d"])), m.start(), m.end())
                )
                continue
            last, _, end = events[-1]
            gap = text[end : m.start()]
            if (
                len(gap) > 100
                or re.search(r"年|翌|[？?。!！]", gap)
                or abs(int(m["m"]) - last.month) > 1
            ):
                raise ValueError("ambiguous work year")
            day = date(last.year, int(m["m"]), int(m["d"]))
        elif m["y"]:
            day = date(int(m["y"]), int(m["m"]), int(m["d"]))
        else:
            day = date(
                int(m["year"]),
                _MONTHS.index((m["month"] or m["mo"]).lower()) + 1,
                int(m["day"] or m["dd"]),
            )
        events.append((day, m.start(), m.end()))
    return events


def _value(x):
    return format(x.normalize(), "f")


def _line(text, pos):
    return text.count("\n", 0, pos) + 1 if pos is not None else 0


_CN_DIGITS = str.maketrans("零〇一二两兩三四五六七八九", "0012223456789")
_CN_NUMBERS = "零〇一二两兩三四五六七八九十百"
_TIME_NUMBER = re.compile(
    rf"(?<![{_CN_NUMBERS}\d千萬万])([{_CN_NUMBERS}]{{1,6}})"
    r"(?=[ \t]*(?:[个個]?(?:半)?(?:小[时時]|[钟鐘][头頭]?)|分[钟鐘]|月|[日号號]|[、,，/;；]))"
)


def _time_number(m):
    """Read only conventional integer forms. Leave ranges like 三四小时 unresolved."""
    s = m[1].translate(_CN_DIGITS)
    if len(s) == 1 and s.isdigit():
        return s
    if re.fullmatch(r"[1-9]?十[1-9]?", s):
        left, right = s.split("十")
        return (left or "1") + (right or "0")
    if re.fullmatch(r"[1-9]百(?:0[1-9]|[1-9]十[1-9]?)?", s):
        tail = s[2:]
        if "十" in tail:
            tail = tail[0] + (tail[2:] or "0")
        return s[0] + (tail or "00")
    return m[0]


def _spoken_time(text):
    text = re.sub(
        r"二[零〇][零〇一二三四五六七八九]{2}(?=年)",
        lambda m: m[0].translate(_CN_DIGITS),
        text,
    )
    text = _TIME_NUMBER.sub(_time_number, text)
    # Keep source-line offsets. Never rewrite a decimal or a questionable range.
    text = re.sub(
        r"(?<![\d.])(\d{1,3})[个個]半(?:小[时時]|[钟鐘][头頭]?)", r"\1.5小时", text
    )
    return re.sub(
        rf"(?<![\d个個{_CN_NUMBERS}])半(?:[个個])?(?:小[时時]|[钟鐘][头頭]?)",
        "0.5小时",
        text,
    )


def _normalize(text):
    # Preserve line provenance but prevent backtracking over huge whitespace runs.
    if not isinstance(text, str) or not text.strip() or len(text) > 16000:
        return ""
    text = re.sub(r"[^\S\n]+", " ", unicodedata.normalize("NFKC", text))
    return "" if re.search(r"\s{40}", text) else _spoken_time(text)


def _t(lang):
    lang = (lang or "").replace("_", "-").lower()
    i = (
        2
        if lang.startswith("en")
        else 1
        if lang.startswith(("zh-hk", "zh-hant", "zh-tw"))
        else 0
    )
    return lambda a, b, c: (a, b, c)[i]


def _report(t, cc):
    source = {
        "title": t("香港劳工处", "香港勞工處", "Hong Kong Labour Department"),
        "article": t(
            "《雇佣条例》第57章 · 附表1",
            "《僱傭條例》第57章 · 附表1",
            "Employment Ordinance, Cap. 57, Schedule 1",
        )
        if cc
        else t(
            "《最低工资条例》第608章 · 计算原则问1、2",
            "《最低工資條例》第608章 · 計算原則問1、2",
            "Minimum Wage Ordinance, Cap. 608, basic principles Q1–2",
        ),
        "url": _CC_URL if cc else _MW_URL,
        "reason": t(
            "核对四周受雇和逐周工时门槛",
            "核對四週受僱及逐週工時門檻",
            "Check employment continuity and weekly thresholds",
        )
        if cc
        else t(
            "按工资期可计工时计算最低工资",
            "按工資期可計工時計算最低工資",
            "Compute the minimum from countable hours in the wage period",
        ),
    }
    scope = (
        t(
            "仅核对同一雇主的连续受雇与工时条件，其他权益另有条件。",
            "僅核對同一僱主的連續受僱及工時，其他權益另有條件。",
            "Only the continuity and hours tests for one employer. Other benefits have separate conditions.",
        )
        if cc
        else t(
            "限一般受保障雇员。工时和可计入工资须对应同一工资期，餐休、假日及特殊豁免另核。",
            "限一般受保障僱員。工時及可計入工資須屬同一工資期，膳食、假日及豁免另核。",
            "For covered employees. Check countable hours and wages in the same period. Meals, holidays and exemptions need separate review.",
        )
    )
    return {
        "region": "HK",
        "title": t("连续性合约核对", "連續性合約核對", "Continuous contract check")
        if cc
        else t("法定最低工资核对", "法定最低工資核對", "Statutory minimum wage check"),
        "summary": "",
        "status": "ask",
        "as_of": "",
        "facts": [],
        "calculation": [],
        "formula": "",
        "sources": [source],
        "questions": [],
        "actions": [
            t(
                "保留雇佣记录、排班、考勤及法定缺勤记录，按星期书面核对。",
                "保留僱傭紀錄、更表、考勤及法定缺勤紀錄，按星期書面核對。",
                "Keep employment, shift, attendance and qualifying absence records. Check each week in writing.",
            )
            if cc
            else t(
                "对照工资单及打卡记录，要求雇主书面说明计薪项目和工时。",
                "對照糧單及打卡紀錄，請僱主書面列明計薪項目及工時。",
                "Compare pay and attendance records. Ask for an itemized written breakdown of hours and pay.",
            )
        ],
        "scope": scope,
        "check_id": "continuous_contract" if cc else "minimum_wage",
        "outcome": "unknown",
        "amount": None,
        "missing": "",
    }


def _ask(r, t, field, question):
    r["missing"] = field
    r["summary"] = t(
        "还缺一项关键事实，暂不作结论。",
        "尚缺關鍵資料，暫不作結論。",
        "One point needs confirmation before a conclusion.",
    )
    r["questions"] = [question]
    return r


def _fact(r, label, value, line=0):
    r["facts"].append({"label": label, "value": value, "line": line})


def _calc(r, label, value, emphasis=False):
    r["calculation"].append({"label": label, "value": value, "emphasis": emphasis})


def _result(r, ok, summary):
    r["status"], r["outcome"] = ("ok", "sufficient") if ok else ("risk", "shortfall")
    r["summary"] = summary
    return r


def _rate(day):
    return next((x for x in reversed(_RATES) if x[0] <= day <= _VERIFIED_THROUGH), None)


def _rate_source(r, t, rate_info):
    effective, rate, url = rate_info
    r["sources"].append(
        {
            "title": t("最低工资调整", "最低工資調整", "Minimum wage revision"),
            "article": effective.isoformat(),
            "url": url,
            "reason": t("每小时港元费率", "每小時港元費率", "Hourly rate in HKD")
            + " "
            + str(rate),
        }
    )


def _uncertain_hours(text, match):
    prefix = text[max(0, match.start() - 22) : match.start()]
    suffix = text[match.end() : match.end() + 22]
    return re.search(
        r"(?:[没沒]有?|不是|并非|並非|不足|不到|未[满滿]|不算|不[计計]|[预預][计計]|原定|[负負]|[没沒]到|"
        r"不包括|[扣减減剔去]掉?|休息|午[饭飯]|[饭飯][钟鐘]|not|excluding|less than)"
        r"\s*(?:的|上班|工作|做了|做足|返工|做|工[时時](?:[为為是])?)?\s*$",
        prefix,
        re.IGNORECASE,
    ) or re.match(
        r"^\s*(?:不能[计計算]|不[计計算]|[并並]非|不包括|是(?:休息|[饭飯][钟鐘])|左右|以上|以下|半|"
        r"(?:were |are )?(?:excluded|not counted))",
        suffix,
        re.IGNORECASE,
    )


def _split_hours(r, t, periods):
    bands = sorted(set(periods))
    if len(bands) < 2:
        return _ask(
            r,
            t,
            "split",
            t(
                "请核对打卡记录，逐日注明对应的可计工时，避免重计。",
                "請對照打卡紀錄，逐日註明對應的可計工時，避免重計。",
                "Match each work date with its countable hours to avoid double counting.",
            ),
        )
    notices = []
    for info in bands:
        _rate_source(r, t, info)
        start, rate, _ = info
        notices.append(
            t(
                f"{start} 起每小时 {rate} 港元",
                f"{start} 起每小時 {rate} 港元",
                f"HKD {rate} per hour from {start}",
            )
        )
    return _ask(
        r,
        t,
        "split",
        t(
            "，".join(notices)
            + "。请对照打卡记录，调价前后各有多少可计工时？不能按发薪日或平均费率核对。",
            "，".join(notices)
            + "。請對照打卡紀錄，調整前後各有多少可計工時？不能按發薪日或平均費率核對。",
            ", ".join(notices)
            + ". Check time records. How many hours were worked at each rate? Do not use the payday or an average rate.",
        ),
    )


def _wages(r, t, text, dates, monthly):
    if _EXEMPT.search(text):
        return _ask(
            r,
            t,
            "coverage",
            t(
                "请先核实聘用类别及是否适用最低工资豁免。",
                "請先核實聘用類別及是否有最低工資豁免。",
                "Could you confirm the employment category and any exemption?",
            ),
        )
    periods = []
    for day, _, _ in dates:
        rate = _rate(day)
        if not rate:
            return _ask(
                r,
                t,
                "date",
                t(
                    "日期早于本表的覆盖期，请向劳工处查当时的费率。",
                    "日期早於本表涵蓋範圍，請向勞工處查當時費率。",
                    "This date predates the verified table. Please confirm the historical rate with the Labour Department.",
                ),
            )
        periods.append(rate)
    units = list(_HOURS.finditer(text))
    if (
        not units
        or len(units) > 12
        or _UNCLEAR.search(text)
        or re.search(rf"[{_CN_NUMBERS}几幾][个個]?半?(?:小[时時]|[钟鐘])", text)
        or any(_uncertain_hours(text, m) for m in units)
        or re.search(
            r"(?:小[时時]|hours?)\s*(?:左右|以上|以下|上下|半|[123456789]\d{2,}\s*分|per (?:day|week)|a day|[至到~\-]\d)|"
            r"每(?:天|日|星期|[周週])\s*(?:工作|做|上班)?\s*\d|daily hours|每天工作",
            text,
            re.IGNORECASE,
        )
    ):
        return _ask(
            r,
            t,
            "hours",
            t(
                "该工资期可计入的实际总工时是多少？包括不足一小时的部分。",
                "該工資期實際可計工時共多少？應包括不足一小時的部分。",
                "What were the countable hours for this wage period, including partial hours?",
            ),
        )
    changed = len(set(periods)) > 1
    if changed and len(units) != len(dates):
        return _split_hours(r, t, periods)
    if len(units) > 1:
        if len(units) != len(dates):
            return _ask(
                r,
                t,
                "hours",
                t(
                    "有多笔工时，请核对同一工资期的总数，避免重复计算。",
                    "有多筆工時，請核對同一工資期總數，避免重複計算。",
                    "Confirm the total, avoiding overlapping entries.",
                ),
            )
        pattern = "".join(
            k
            for _, k in sorted(
                [(x[1], "D") for x in dates] + [(m.start(), "H") for m in units]
            )
        )
        if pattern not in {"DH" * len(units), "HD" * len(units)}:
            return _split_hours(r, t, periods)
    total = D(0)
    terms = []
    sources = set()
    for idx, m in enumerate(units):
        hours = D(m[1])
        if m["minutes"] or m["half"]:
            minutes = int(m["minutes"] or 30)
            if minutes >= 60 or hours % 1 or (m["minutes"] and m["half"]):
                return _ask(
                    r,
                    t,
                    "hours",
                    t(
                        "请核对小时和分钟。",
                        "請核對小時和分鐘。",
                        "Check the hour and minute values.",
                    ),
                )
            hours += D(minutes) / 60
        if not 0 < hours <= 744:
            return _ask(
                r,
                t,
                "hours",
                t(
                    "请核对该工资期实际工时。",
                    "請核對該工資期實際工時。",
                    "Please verify total hours for this period.",
                ),
            )
        effective, rate, _ = periods[idx]
        if effective not in sources:
            sources.add(effective)
            _rate_source(r, t, periods[idx])
        term = f"{_value(hours.quantize(D('.0001')))} × {rate}"
        label = (
            dates[idx][0].isoformat()[: 7 if monthly else 10]
            if len(dates) == len(units)
            else t("本工资期", "本工資期", "Wage period")
        )
        _fact(
            r,
            label,
            t("工时 ", "工時 ", "Hours ") + _value(hours.quantize(D(".0001"))),
            _line(text, m.start()),
        )
        terms.append(term)
        total += hours * rate
    r["formula"] = " + ".join(terms)
    if changed:
        r["actions"].insert(
            0,
            t(
                "按实际工作日适用的时薪分段相加，发薪日不改变上述分段。",
                "按實際工作日適用的時薪分段相加，發薪日不改變上述分段。",
                "Add the amounts at the rate on each work date. The payday does not change the split.",
            ),
        )
    if total != total.quantize(D(".01")):
        return _ask(
            r,
            t,
            "rounding",
            t(
                "计算结果不足整分，请核实名义工时、分钟和实际支付精度。",
                "計算結果不足整仙，請核實工時、分鐘及付款精度。",
                "The result contains fractions of a cent. Verify minutes and payment precision.",
            ),
        )
    r["amount"] = format(total, ".2f")
    _calc(
        r,
        t("本期最低工资", "本期最低工資", "Period minimum"),
        "HKD " + r["amount"],
        True,
    )
    paid = [
        m
        for m in _WAGES.finditer(text)
        if not re.search(
            r"最低|每小[时時]|[时時]薪", text[max(0, m.start() - 4) : m.start()]
        )
    ]
    if (
        len(paid) != 1
        or _FOREIGN.search(text)
        or re.search(
            r"(?:不是|[没沒]有?|不[计計]入|不包括|並非|并非|not|excluding)\s*$",
            text[max(0, paid[0].start() - 12) : paid[0].start()],
            re.IGNORECASE,
        )
        or re.search(
            r"税后|稅後|实发|實發|实收|實收|到手|净工资|淨工資|net pay|after.tax|take.home",
            text,
            re.IGNORECASE,
        )
    ):
        r["status"] = "estimate"
        r["missing"] = "wage"
        r["summary"] = t(
            "可计算最低工资，可计入工资仍待核实。",
            "可計算最低工資，可計入工資仍待核實。",
            "The minimum is calculated. Countable wages remain unverified.",
        )
        r["questions"] = [
            t(
                "同一工资期依法可计入的工资合计多少港元？",
                "同一工資期依法可計入的工資合共多少港元？",
                "What are the total countable wages for this period in HKD?",
            )
        ]
        return r
    wage = D(paid[0][1].replace(",", ""))
    _fact(
        r,
        t("本期可计工资", "本期可計工資", "Countable pay"),
        f"HKD {wage:.2f}",
        _line(text, paid[0].start()),
    )
    _calc(
        r,
        t("待补差额", "待補差額", "Shortfall"),
        f"HKD {max(total - wage, D(0)):.2f}",
        wage < total,
    )
    return _result(
        r,
        wage >= total,
        t(
            "按所给数字，本工资期达到法定最低工资。",
            "按所給數字，本工資期達到法定最低工資。",
            "The supplied wages meet the period minimum.",
        )
        if wage >= total
        else t(
            "按所给数字，本工资期低于法定最低工资，请核对补差。",
            "按所給數字，本工資期低於法定最低工資，請核對補差。",
            "The supplied wages fall below the period minimum. Check the shortfall.",
        ),
    )


def _same_employer(text):
    """Require positive continuity evidence, while distinguishing gaps from 'no gap'."""
    if not _SAME.search(text) or re.search(
        r"(?:[没沒]有?|[不非](?:是|属|屬)?)同(?:一|个|個|家|位|[雇僱]主|公司|老[板闆])|"
        r"不[确確]定|不清楚|[说說]不[准準]|不是[没沒]|不[敢能][说說]|有[没沒]有|"
        r"different employers?|employment gap|not (?:the )?same employer",
        text,
        re.IGNORECASE,
    ):
        return False
    rest = _SAME.sub(" ", text)
    rest = re.sub(
        r"(?:[没沒]有?|[从從]?未|不曾|[无無])(?:中[断斷]|[断斷][过過])", " ", rest
    )
    return not re.search(
        r"中[断斷]|[断斷][过過]|[离離][职職]后|[离離][职職]後|[复復][职職]|"
        r"(?:更?[换換]|改[为為]|[转轉调調]到)(?:[过過了])?(?:另[一家位个個]*|新)?(?:[雇僱]主|公司|老[板闆])|"
        r"(?:[雇僱]主|老[板闆]|公司)(?:中途)?(?:[变變]更|更?[换換][过過了])",
        rest,
    )


def _continuous(r, t, text, dates):
    hours_prompt = t(
        "请按先后列出同一雇主下四个完整星期的可计工时，注明依法应计的缺勤。",
        "請依次列出同一僱主下四個完整星期的可計工時，列明法定應計缺勤。",
        "What were the countable hours in each full week, including qualifying absences?",
    )
    if not _same_employer(text):
        return _ask(
            r,
            t,
            "employer",
            t(
                "是否连续为同一雇主工作了至少四星期？",
                "是否已連續受僱於同一僱主最少四星期？",
                "Were you employed continuously by the same employer for at least four weeks?",
            ),
        )
    if not _FOUR.search(text) or re.search(
        r"(?:[没沒]有?|未|尚未|不)(?:[满滿足到够夠]|做足|做[满滿])\s*[四4]|"
        r"(?:打算|[预預][计計]|准[备備]|準備).{0,8}[四4](?:[个個]?(?:完整|整)?)?(?:[周週]|星期)|"
        r"less than (?:four|4)|under (?:four|4) weeks",
        text,
        re.IGNORECASE,
    ):
        return _ask(
            r,
            t,
            "tenure",
            t(
                "实际受雇的起止日和已满的星期数是多少？",
                "實際受僱的起止日及已滿的星期數是多少？",
                "What were the dates and completed weeks of employment?",
            ),
        )
    # Never take a reported threshold as a measured week. Preserve all offsets.
    observations = _THRESHOLD_CLAUSE.sub(lambda m: " " * len(m[0]), text)
    observations = _DAY.sub(lambda m: " " * len(m[0]), observations)
    matches = list(_SERIES.finditer(observations))
    each = list(_EACH_WEEK.finditer(observations))
    values = []
    positions = []
    if len(matches) == 1 and not each:
        raw = matches[0][1]
        if re.search(r"\?|待[定核]|不[详詳]|unknown", raw, re.IGNORECASE):
            return _ask(r, t, "hours", hours_prompt)
        for value in re.finditer(r"\d+(?:\.\d+)?", raw):
            values.append(D(value[0]))
            positions.append(matches[0].start() + value.start())
    elif not matches and len(each) == 1:
        values = [D(each[0][1])] * 4
        positions = [each[0].start(1)] * 4
    if len(values) == 4:
        # A separately stated week is corroboration only, never a fifth time entry.
        for mention in _REPEATED_WEEK.finditer(observations):
            index = int((mention[1] or "4").translate(_CN_DIGITS)) - 1
            if values[index] != D(mention[2]):
                return _ask(r, t, "hours", hours_prompt)
    if (
        len(values) != 4
        or _UNCLEAR.search(observations)
        or re.search(
            r"不是|[并並]非|未能[确確][认認]|最多|(?<!合)[约約]|大概|not\b",
            observations[max(0, positions[0] - 12) : positions[0]],
            re.IGNORECASE,
        )
        or re.search(
            r"^\s*(?:"
            + _HOUR_UNIT
            + r")?\s*(?:才(?:算|行)|以上|左右|以下|上下|半|[0-9]+\s*分)",
            observations[positions[-1] :].lstrip("0123456789."),
            re.IGNORECASE,
        )
        or any(not 0 <= h <= 168 for h in values)
    ):
        return _ask(r, t, "hours", hours_prompt)
    # Avoid filling any prior week from a four-week total. This check only
    # handles a full four-week span wholly within a single rule period.
    start = dates[0][0]
    later = bool(
        re.search(
            r"(?:[不非]是?|并非|並非)(?:入[职職])?(?:[头頭首]|最初)|入[职職](?:已|[后後]).{0,6}(?:年|月)|"
            r"not (?:the )?first (?:four|4)|already employed",
            text,
            re.IGNORECASE,
        )
    )
    starts_here = not later and bool(_EMPLOYMENT.search(text))
    if len(dates) > 1:
        end = dates[-1][0]
        if len(dates) != 2 or (end - start).days != 27:
            return _ask(
                r,
                t,
                "date",
                t(
                    "这四个完整星期各从哪天开始？",
                    "這四個完整星期各從哪天開始？",
                    "When did these four full weeks begin?",
                ),
            )
    elif starts_here:
        end = start + timedelta(days=27)
    else:
        end = start
        start = end - timedelta(days=27)
    if start < _EFFECTIVE <= end or end > _VERIFIED_THROUGH:
        return _ask(
            r,
            t,
            "date",
            t(
                "核对期可能跨越制度生效日，请分列各星期日期并向劳工处核实。",
                "核對期可能跨越生效日，請分列各星期日期並向勞工處核實。",
                "The period may span a rule change. Confirm week dates with the Labour Department.",
            ),
        )
    modern = start >= _EFFECTIVE
    first_four = not later and bool(
        starts_here
        or re.search(
            r"(?:首|[头頭])(?:4|四)|first (?:four|4)|exactly four", text, re.IGNORECASE
        )
    )
    if modern and min(values[:3]) < 17 and not first_four:
        return _ask(
            r,
            t,
            "hours",
            t(
                "这是入职首四周吗？若不是，请补低工时周之前三个星期的记录。",
                "這是入職首四週嗎？若不是，請補低工時星期之前三週的紀錄。",
                "Are these the first four weeks? Otherwise provide the preceding three weeks for each short week.",
            ),
        )
    threshold = 17 if modern else 18
    total = sum(values)
    r["formula"] = t(
        "每周至少18小时，须连续四周。",
        "每週最少18小時，須連續四週。",
        "At least 18 hours in every week for four continuous weeks.",
    )
    if modern:
        r["formula"] = t(
            "每周至少17小时。入职首三周须逐周达标。从第四周起，若当周不足17小时，须连同前面三周合计至少68小时。",
            "每週最少17小時。入職首三週須逐週達標。由第四週起，若該週不足17小時，連同前三週須合共最少68小時。",
            "At least 17 hours each week. Each of the first three weeks must qualify separately. From week four, a short week must reach 68 hours together with the preceding three weeks.",
        )
    weekly, failed = [], []
    for idx, hour in enumerate(values, 1):
        hours = _value(hour)
        detail = t(
            f"第{idx}周 {hours} 小时",
            f"第{idx}週 {hours} 小時",
            f"Week {idx} ({hours} h)",
        )
        weekly.append(detail)
        if hour < threshold and not (modern and idx == 4 and total >= 68):
            failed.append(detail)
        _fact(
            r,
            t(f"第{idx}周工时", f"第{idx}週工時", f"Week {idx} hours"),
            _value(hour),
            _line(text, positions[idx - 1]),
        )
    r["formula"] = t("，", "，", ", ").join(weekly) + t("。", "。", ". ") + r["formula"]
    ok = not failed
    _calc(
        r,
        t("逐周门槛（小时）", "每週門檻（小時）", "Weekly threshold (hours)"),
        str(threshold),
    )
    _calc(
        r,
        t("四周合计（小时）", "四週合計（小時）", "Total hours in four weeks"),
        _value(total),
        modern and values[3] < 17,
    )
    if modern and min(values[:3]) < 17:
        summary = t(
            "入职首三周须分别达标，不能用后面的工时补足。",
            "入職首三週須分別達標，不能用其後的工時補足。",
            "Each of the first three weeks must qualify separately. Later hours cannot replace a short week.",
        )
    elif ok:
        summary = t(
            "所列四周达到连续性合约的工时门槛。",
            "所列四週達到連續性合約的工時門檻。",
            "The four weeks meet the continuous contract hours test.",
        )
    else:
        summary = (
            ""
            if modern
            else t(
                "当时须逐周达标，不能套用后来的四周合计规则。",
                "當時須逐週達標，不可套用後來的四週合計規則。",
                "The weekly test applied at that time. The later four-week total rule cannot be applied retroactively.",
            )
        )
    if failed:
        summary = (
            t("、", "、", ", ").join(failed)
            + t(
                f"，未达到每周 {threshold} 小时的门槛。",
                f"，未達每週 {threshold} 小時的門檻。",
                f" fell below the {threshold}-hour threshold. ",
            )
            + summary
        )
    if modern and values[3] < 17:
        combined = _value(total)
        if total < 68:
            summary += t(
                f"第4周连同此前三周共 {combined} 小时，也未满 68 小时。",
                f"第4週連同前三週共 {combined} 小時，亦不足 68 小時。",
                f" The four-week total was {combined} h, below 68 h.",
            )
        elif ok:
            summary += t(
                f"第4周虽少于 17 小时，但四周合计 {combined} 小时，达到 68 小时要求。",
                f"第4週雖少於 17 小時，但四週合共 {combined} 小時，達到 68 小時要求。",
                f" Week 4 was below 17 h, but {combined} h over four weeks meets the 68-hour test.",
            )
    return _result(r, ok, summary)


def check(text: str, lang: str, business_date: str = ""):
    """Return a local assessment, or None for unsupported topics/jurisdictions."""
    text = _normalize(text)
    if not text:
        return None
    cc = bool(_CC.search(text))
    # A question about the minimum total still needs a payroll context and time records.
    mw = bool(
        _MW.search(text)
        or (
            re.search(
                r"最低(?:[总總][数數额額]|合[计計]|[应應]付|要[给給]|[应應][给給])",
                text,
            )
            and re.search(r"工[资資]|[粮糧][单單]|[时時]薪|[计計]薪", text)
            and _HOURS.search(text)
        )
    )
    if not _HK.search(text) or _CROSS.search(text) or cc == mw:
        return None
    t = _t(lang)
    r = _report(t, cc)
    monthly = False
    try:
        dates = _dates(text)
        if not dates and not cc and not _DAY.search(text):
            dates = _months(text)
            monthly = bool(dates)
        if not dates and business_date and not _UNRESOLVED_DATE.search(text):
            dates = [(date.fromisoformat(business_date), -1, -1)]
    except (ValueError, TypeError):
        dates = []
    if not dates or any(d[0] > _VERIFIED_THROUGH for d in dates):
        return _ask(
            r,
            t,
            "date",
            t(
                "请确认实际工作日期或核对期起止日，以便采用当时的规则。",
                "請確認實際工作日期或核對期起止日，以採用當時的規則。",
                "What were the actual work dates or period boundaries? The applicable rules depend on them.",
            ),
        )
    r["as_of"] = max(d[0] for d in dates).isoformat()
    if len(dates) > 12:
        return _ask(
            r,
            t,
            "date",
            t(
                "请先按工资期分开工作日期。",
                "請先按工資期分開工作日期。",
                "Please separate dates by wage period.",
            ),
        )
    for day, pos, _ in dates:
        label = (
            t("工作月份", "工作月份", "Work month")
            if monthly
            else t("核对日期", "核對日期", "Relevant date")
        )
        _fact(
            r,
            label,
            day.isoformat()[: 7 if monthly else 10],
            _line(text, pos if pos >= 0 else None),
        )
    return _continuous(r, t, text, dates) if cc else _wages(r, t, text, dates, monthly)


_MONTH_ONLY = re.compile(
    r"(?<!\d)(?P<y>20\d{2})(?:年\s*|[-/.])(?P<m>\d{1,2})(?!\d|[-/.]\d)月?"
    r"|\b(?P<name>" + "|".join(_MONTHS) + r")\s+(?P<year>20\d{2})\b",
    re.IGNORECASE,
)


def _months(text):
    periods = []
    bare = _DAY.sub(lambda m: " " * len(m[0]), text)
    for m in _MONTH_ONLY.finditer(bare):
        if _pay_date(text, m):
            continue
        _validate_work_date(text, m)
        month = int(m["m"]) if m["m"] else _MONTHS.index(m["name"].lower()) + 1
        year = int(m["y"] or m["year"])
        periods.append((date(year, month, 1), m.start(), m.end()))
        # Explicit ranges such as "2025年4月至5月" cannot use just the first rate.
        extra = re.match(
            r"\s*(?:至|到|[、,和及~-])\s*(\d{1,2})月", bare[m.end() : m.end() + 14]
        )
        if extra:
            other = int(extra[1])
            if other < month:
                raise ValueError("ambiguous year")
            start = m.end() + extra.start(1)
            periods.append((date(year, other, 1), start, m.end() + extra.end()))
    return periods


_CLAIM_SUM = r"(?:HKD|HK\$|\$|港[币幣]|港元)?\s*(\d{1,3}(?:\.\d{1,2})?)(?![\d%万萬]|[.,]\d|[A-Za-z])"
_CLAIM_AFTER = re.compile(
    r"^\s*(?:(?:[时時]薪|每小[时時]|每[钟鐘]|[标標][准準]|[费費]率|rate)\s*)?"
    r"(?:(?:仍然|仍|[还還]|[现現]在|已|一直|仍[旧舊]|[调調]整|[为為]每小[时時]|still|has been)\s*)?"
    r"(?:(?:[为為]|是|[达達]|[涨漲]到|[调調]至|至|=|:|is|of|was|equals?)\s*)?"
    r"(?:(?:每小[时時]|still)\s*)?" + _CLAIM_SUM,
    re.IGNORECASE,
)
_CLAIM_BEFORE = re.compile(
    r"(?<![\d.])"
    + _CLAIM_SUM
    + r"\s*(?:港元|港[币幣]|元|HKD)?\s*(?:每小[时時]|an hour|per hour|/hr)?\s*(?:是|[为為]|[属屬]于|is|as)\s*(?:the )?(?:香港|Hong Kong(?:'s)?)?\s*(?:法定|statutory )?$",
    re.IGNORECASE,
)


def rate_claim(text: str, lang: str, business_date: str = ""):
    """Check an explicit hourly-rate assertion, not an employee's own pay."""
    text = _normalize(text)
    if not text:
        return None
    if not _HK.search(text) or _CROSS.search(text) or _CC.search(text):
        return None
    claims = []
    for topic in _MW.finditer(text):
        tail = text[topic.end() : topic.end() + 60]
        head = text[max(0, topic.start() - 70) : topic.start()]
        after = _CLAIM_AFTER.match(tail)
        before = _CLAIM_BEFORE.search(head)
        if after and not re.match(
            r"\s*(?:小[时時]|hours?|年|月|日|/月|每月)",
            tail[after.end() :],
            re.IGNORECASE,
        ):
            claims.append((D(after[1]), topic.end() + after.start(1)))
        if before:
            claims.append((D(before[1]), topic.start() - len(head) + before.start(1)))
    if not claims or _HOURS.search(text):
        return None
    t = _t(lang)
    r = _report(t, False)
    r.update(
        check_id="hourly_rate",
        outcome="unverified",
        title=t("法定最低时薪查证", "法定最低時薪查證", "Statutory hourly rate check"),
        actions=[
            t(
                "对照实际工作日期和劳工处公告，再核对当期工时与计薪项目。",
                "對照實際工作日期及勞工處公告，再核對當期工時與計薪項目。",
                "Check the work dates against the official notice, then reconcile hours and pay.",
            )
        ],
    )
    if _EXEMPT.search(text):
        return _ask(
            r,
            t,
            "coverage",
            t(
                "是否属于一般适用最低工资的雇员？",
                "是否屬於一般適用最低工資的僱員？",
                "Does the ordinary statutory minimum apply?",
            ),
        )
    # Match a month only when it is not part of an already parsed full date.
    try:
        dates = _dates(text)
        month_matches = _months(text)
        dates.extend(month_matches)
        if (
            not dates
            and business_date
            and "日期" not in text
            and not _UNRESOLVED_DATE.search(text)
        ):
            dates = [(date.fromisoformat(business_date), -1, -1)]
    except (ValueError, TypeError):
        dates = []
    if len(dates) != 1 or not _rate(dates[0][0]):
        return _ask(
            r,
            t,
            "date",
            t(
                "请给出一个可核实的工作年月或具体工作日。",
                "請提供一個可核實的工作年月或具體工作日。",
                "Which work month or exact work date should be checked?",
            ),
        )
    day, pos, _ = dates[0]
    r["as_of"] = day.isoformat()
    _fact(
        r,
        t("工作时期", "工作時期", "Work period"),
        day.isoformat()[:7] if month_matches else day.isoformat(),
        _line(text, pos if pos >= 0 else None),
    )
    if (
        len(claims) != 1
        or _FOREIGN.search(text)
        or _UNCLEAR.search(text)
        or re.search(
            r"不是|不[为為]|不[等低]于|[还還]是|或者|[~～]|[至到-]\s*\d+(?:\.\d+)?\s*(?:港元|元)|isn['’]t|is not|\bor\b",
            text,
            re.IGNORECASE,
        )
    ):
        return _ask(
            r,
            t,
            "rate",
            t(
                "要核实的单一法定时薪是多少港元？",
                "要核實的單一法定時薪是多少港元？",
                "What single statutory hourly rate in HKD should be checked?",
            ),
        )
    proposed, pos = claims[0]
    verified = _rate(day)
    effective, actual, _ = verified
    _rate_source(r, t, verified)
    _fact(
        r,
        t("待核说法", "待核說法", "Claimed hourly rate"),
        f"HKD {proposed:.2f}",
        _line(text, pos),
    )
    _calc(
        r,
        t("当期法定时薪", "當期法定時薪", "Applicable statutory hourly rate"),
        f"HKD {actual:.2f}",
        True,
    )
    _calc(
        r,
        t("本次调价生效日", "本次調價生效日", "Effective from"),
        effective.isoformat(),
    )
    r["amount"] = format(actual, ".2f")
    match = proposed == actual
    r["outcome"] = "supported" if match else "unsupported"
    r["status"] = "ok" if match else "risk"
    r["summary"] = (
        t(
            "说法与公告相符。",
            "說法與公告相符。",
            "The claim matches the official notice. ",
        )
        if match
        else t(
            "说法与公告不符。",
            "說法與公告不符。",
            "The claim contradicts the official notice. ",
        )
    ) + t(
        f"当期法定最低工资为每小时{actual:.2f}港元。",
        f"當期法定最低工資為每小時{actual:.2f}港元。",
        f"The statutory rate was HKD {actual:.2f} per hour.",
    )
    return r
