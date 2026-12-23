"""Explainable fixed salary and weekly-hours extraction for job comparison."""
from decimal import Decimal, ROUND_HALF_UP
import re
import unicodedata

from .signing import FOREIGN_PAY

_CURRENCY = r"(?:HK\$|HKD|CNY|RMB|人民币|人民幣|港币|港幣|港元|[¥￥])"
_NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_PAY = re.compile(
    r"(?:月薪|月工资|月工資|底薪|基本工资|基本工資|固定工资|固定工資|月給|月给|月基本薪金|"
    r"monthly\s+(?:base\s+)?(?:salary|pay)|base\s+(?:monthly\s+)?salary)\s*"
    r"(?:每月|按月|/\s*月|per month|after (?:the )?probation(?:ary period)?|on confirmation)?\s*"
    r"(?P<link>约为|約為|为|為|是|约|約|:|of|is|about|around)?\s*"
    + _CURRENCY + r"?\s*(?P<number>" + _NUMBER + r")\s*(?P<scale>[kK万萬]?)(?!\d|[.,]\d)",re.I)
_WEEK = re.compile(
    r"(?:每(?:[周週]|星期)|一[周週]|[周週]工[时時]|weekly\s+(?:working\s+)?hours|hours\s+(?:per|a)\s+week)"
    r"\s*(?:实际|實際|工作时间|工作時間|工作|平均|工[时時]|:|为|為|是|is|\s){0,10}"
    r"(?P<number>\d{1,3}(?:\.\d+)?)\s*(?:小[时時]|[时時]|hours?|h\b|(?<=\d)(?=[,.;。]|$))"
    r"|(?<![\d.])(?P<reverse>\d{1,3}(?:\.\d+)?)\s*(?:hours?|hrs?|h)\s*"
    r"(?:(?:and\s+)?(?P<reverse_minutes>\d{1,2})\s*(?:minutes?|mins?)\s*)?(?:per |a |/)\s*week\b", re.I)
_UNSURE = re.compile(
    r"^(?:[—–\-~～至到或]|/月\s*(?:起|以上)|以上|以下|左右|起(?:步|薪)?|上下|不等|封顶|封頂|"
    r"税后|稅後|含(?:浮动|提成|绩效|績效)|\s*to\s*\d|and up|or more|or less|net\b|after tax|on probation|during probation)",re.I)
_SKIP = re.compile(r"试用期|試用期|probation|trial period|最高|最多|上限|至少|最低|(?<![合签簽])[约約]|税后|稅後|综合|綜合|"
                   r"up to|at (?:least|most)|no (?:more|less) than|minimum|maximum|about|after tax|net\b|around|approx|估算|预计|預計|大概",re.I)
_OTHER_DOCUMENT = re.compile(
    r"(?:附件|附表|附[录錄]|补充协议|補充協議|另[一份]+通知|annex|appendix|addendum|attachment|other (?:letter|offer))"
    r"\s*(?:列明|注明|[写寫]明?|列|[为為]|lists?|states?|specifies|shows?|says?|:|is|as|\s){0,5}"
    + _CURRENCY + r"\s*(?P<number>" + _NUMBER + r")\s*(?P<scale>[kK万萬]?)(?!\d|[.,]\d)",re.I)


def _prefix(source,pos):
    return re.split(r"[,。;!?\n]|\.(?=\s)",source[max(0,pos-48):pos])[-1]


def _unknown_suffix(tail):
    tail=re.sub(r"^\s*(?:(?:元|港元|人民币|人民幣|HKD|CNY|RMB)\s*)?(?:\(\s*)?","",tail,flags=re.I)
    return bool(_UNSURE.match(tail))


def extract(text):
    s=unicodedata.normalize("NFKC",text)
    # A clause followed by a clock time is not a thousands separator.
    s=re.sub(r"(?<=\d),(?=(?:[01]?\d|2[0-3]):[0-5]\d(?!\d))",", ",s)
    hk=bool(re.search(r"港元|港币|港幣|HKD|HK\$",s,re.I))
    cn=bool(re.search(r"人民币|人民幣|CNY|RMB|[¥￥]",s,re.I))
    # A bare yuan amount in a separate clause may not be comparable with an HKD payment.
    unlabelled_yuan=any(re.search(r"\d\s*[万萬kK]?元",clause) and
        not re.search(r"HKD|HK\$|港元|港幣|港币",clause,re.I) for clause in re.split(r"(?<!\d),|,(?!\d)|[。;\n]",s))
    unsupported=(hk and (cn or unlabelled_yuan)) or bool(FOREIGN_PAY.search(s))
    currency="" if unsupported else "HKD" if hk else "CNY" if cn or "元" in s else ""
    amounts=set()
    weeks=set()
    withheld=set()
    salary_lines=set()
    hours_lines=set()
    for m in _PAY.finditer(s):
        lead=_prefix(s,m.start())
        if re.search(r"转正后|轉正後|after (?:the )?probation(?:ary period)?",lead,re.I):
            lead=re.split(r"转正后|轉正後|after (?:the )?probation(?:ary period)?",lead,flags=re.I)[-1]
        if (_SKIP.search(lead) or _SKIP.search(m["link"] or "") or
                _unknown_suffix(s[m.end():m.end()+34]) or len(m["number"])>17):
            withheld.add("qualifier")
            continue
        value=Decimal(m["number"].replace(",",""))*{"k":1000,"万":10000,"萬":10000}.get(m["scale"].lower(),1)
        if value<100 or value>10_000_000 or value!=value.quantize(Decimal("0.01")):
            withheld.add("bounds")
            continue
        amounts.add(value)
        salary_lines.add(s.count("\n",0,m.start())+1)
    # A second document may state just a currency and amount. Without a salary
    # label it never establishes base pay, but a competing figure needs review.
    if amounts:
        for match in _OTHER_DOCUMENT.finditer(s):
            amount = Decimal(match["number"].replace(",", "")) * {
                "k":1000, "万":10000, "萬":10000,
            }.get(match["scale"].lower(), 1)
            if (amount not in amounts and not re.match(
                r"\s*(?:元)?\s*(?:(?:交通|用餐|膳食|住房|餐)?(?:津贴|津貼|补贴|補貼|补助)|餐[补補]|[奖獎]金|花[红紅]|bonus|(?:meal )?allowance|reimbursement)",
                s[match.end():], re.I,
            )):
                withheld.add("salary_conflict")
    for m in _WEEK.finditer(s):
        lead=_prefix(s,m.start())
        raw=m["number"] or m["reverse"]
        tail=s[m.end():m.end()+60]
        minutes=m["reverse_minutes"]
        suffix=re.match(r"\s*(?:and\s*)?(\d{1,2})\s*(?:分[钟鐘]?|minutes?\b|mins?\b)",tail,re.I)
        if suffix and not m["reverse"]:
            minutes=suffix[1]
            tail=tail[suffix.end():]
        elif re.match(r"\s*(?:半|and a half\b)",tail,re.I) and not m["reverse"]:
            minutes="30"
            tail=re.sub(r"^\s*(?:半|and a half\b)","",tail,flags=re.I)
        elif re.match(r"\s*(?:\d{3,}|[一二三四五六七八九十]+)\s*分",tail):
            withheld.add("week_range")
            continue
        if (len(raw)>8 or re.search(r"\d\s*(?:[-~至到—–～或]|to|or|and)\s*$",lead,re.I) or
                _SKIP.search(lead) or _unknown_suffix(tail)):
            withheld.add("week_range")
            continue
        # A unitless number is meaningful only after an explicit hours label.
        if m["number"] and not re.search(r"工[时時]|小时|小時|[时時]|hours?|\dh\b",m[0],re.I):
            continue
        value=Decimal(raw)
        if minutes is not None:
            if value % 1 or int(minutes) >= 60:
                withheld.add("bounds")
                continue
            value+=Decimal(minutes)/60
        if not 0<value<=168 or value!=value.quantize(Decimal(".01")):
            withheld.add("bounds")
            continue
        weeks.add(value)
        hours_lines.add(s.count("\n",0,m.start())+1)
    if unsupported:withheld.add("currency")
    if len(amounts)>1:withheld.add("salary_conflict")
    if len(weeks)>1:withheld.add("hours_conflict")
    base=next(iter(amounts)) if len(amounts)==1 and not unsupported and "salary_conflict" not in withheld else None
    week=next(iter(weeks)) if len(weeks)==1 else None
    rate=(base*12/(week*52)).quantize(Decimal(".01"),rounding=ROUND_HALF_UP) if base and week else None
    return dict(base=base,hours=week,currency=currency,rate=rate,checks=sorted(withheld),
                pay_lines=sorted(salary_lines) if base else [],week_lines=sorted(hours_lines) if week else [])


def compare(items):
    """Compare only like currencies. Use raw values, not rounded hourly estimates."""
    if len(items)!=2:return None
    a,b=items
    if not a["currency"] or a["currency"]!=b["currency"] or not all(x["rate"] for x in items):
        return None
    def amount(x):
        return str(x.quantize(Decimal(".01"),rounding=ROUND_HALF_UP))
    diff=a["base"]-b["base"]
    hours=a["hours"]-b["hours"]
    extra=abs(diff)*12/(abs(hours)*52) if hours and diff*hours>0 else None
    return dict(currency=a["currency"],annual_delta=amount(diff*12),annual_hours=str(hours*52),
                extra_hour=amount(extra) if extra else None,
                match_a=amount(b["base"]*a["hours"]/b["hours"]),
                match_b=amount(a["base"]*b["hours"]/a["hours"]))
