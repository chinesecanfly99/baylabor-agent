"""Offline, evidence-linked comparison of two supplied texts. No legal conclusions.

The latest draft is always 'after'. Never send these texts to another service.
Line references count the supplied, untrimmed text, including empty lines.
"""
from dataclasses import dataclass
from decimal import Decimal
import re
import unicodedata

from .privacy_vault import EphemeralPrivacyVault, ZERO_WIDTH_RE


_TOPICS = {
    "salary": (
        ("固定月薪", "固定月薪", "Fixed monthly pay"),
        ("请写明每月税前固定工资、币种及另计的浮动项目。", "請列明每月稅前固定薪金、幣別及另計的浮動項目。", "Could you confirm guaranteed monthly gross pay, currency and any separate variable pay?"),
        ("索取薪资构成表和计薪示例。", "索取薪酬明細和計薪例子。", "Request a pay breakdown and a worked example.")),
    "probation": (
        ("试用期", "試用期", "Probation"),
        ("试用期具体从哪天到哪天，如何确认转正？", "試用期由哪天至哪天，如何確認轉正？", "What are the probation dates and how is confirmation decided?"),
        ("索取试用期日程与考核标准。", "索取試用期日程與考核準則。", "Request the probation schedule and assessment criteria.")),
    "hours": (
        ("每周工时", "每週工時", "Weekly hours"),
        ("每周正常工作几小时，休息和轮班如何安排？", "每週正常工作幾小時，休息及輪班如何安排？", "How many regular hours per week are required, and how are breaks and shifts arranged?"),
        ("索取一周排班表，另核加班安排。", "索取一週值班表，另核加班安排。", "Ask for a weekly roster. Check overtime separately.")),
    "location": (
        ("工作地点", "工作地點", "Workplace"),
        ("请写明常驻地点、调动范围和跨城调整的确认方式。", "請列明常駐地點、調職範圍及跨區調動的確認方式。", "Which site is my normal workplace, and how would a relocation be agreed?"),
        ("索取办公地址及调动说明。", "索取辦公地址及調職安排。", "Get the work address and relocation terms in writing.")),
    "role": (
        ("岗位", "職位", "Job title"),
        ("签约岗位的正式名称、职责和汇报对象是什么？", "受聘職位的正式名稱、職責和匯報對象是誰？", "Could you confirm my title, duties and reporting line?"),
        ("索取对应版本的岗位说明书。", "索取相應版本的職位說明書。", "Request the matching job description.")),
    "employer": (
        ("签约主体", "簽約僱主", "Employer"),
        ("与我签约、安排工作和支付工资的分别是哪家单位？", "與我簽約、安排工作和發薪的分別是哪一間機構？", "Which entities will sign, direct my work and pay my salary?"),
        ("核对签章页、主体全称和发薪单位。", "核對簽署頁、僱主全名和發薪機構。", "Check the signature page, registered name and payroll entity.")),
    "bonus": (
        ("奖金条件", "花紅條件", "Bonus"),
        ("奖金是否保证发放，金额、考核和发放日资格如何约定？", "花紅是否保證發放，金額、考核及發放日資格如何訂明？", "Is the bonus guaranteed? Please confirm its amount, targets and eligibility on payment day."),
        ("索取奖金制度和计算示例。", "索取花紅制度和計算例子。", "Request the bonus plan and a worked example.")),
    "overtime": (
        ("加班安排", "加班安排", "Overtime"),
        ("加班由谁确认，如何记录和结算？", "加班由誰確認，如何記錄及結算？", "Who approves overtime and how is it recorded and compensated?"),
        ("索取加班审批与结算办法。", "索取加班批核與結算辦法。", "Request the overtime approval and compensation policy.")),
    "insurance": (
        ("参保与供款", "參保與供款", "Contributions"),
        ("参保从何时开始，在哪里查供款记录？", "參保由何時開始，在哪裏查閱供款紀錄？", "When does enrolment start and where can I check contributions?"),
        ("索取参保计划和登记安排。", "索取參保計劃和登記安排。", "Request the enrolment details.")),
    "competition": (
        ("竞业限制", "競業限制", "Non-compete"),
        ("竞业限制涉及哪些业务、地区、期限和补偿？", "競業限制涉及哪些業務、地區、期限和補償？", "Which activities, locations, period and compensation does this restriction cover?"),
        ("索取完整限制条款和解除流程。", "索取完整限制條款和解除程序。", "Request the full restriction and release process.")),
    "training": (
        ("培训费用", "培訓費用", "Training costs"),
        ("什么情况下需偿还培训费，依据和上限是什么？", "何時需要償還培訓費，依據及上限是甚麼？", "What triggers repayment and how is the cap determined?"),
        ("核对培训协议、费用明细和递减规则。", "核對培訓協議、費用明細和遞減安排。", "Check the training agreement, invoices and reduction schedule.")),
    "exit": (
        ("离职与通知", "離職與通知", "Notice and termination"),
        ("请写明双方的通知方式、期限和尾薪结算安排。", "請列明雙方的通知方式、期限和尾薪結算安排。", "Could you confirm notice periods, delivery methods and final pay arrangements?"),
        ("核对终止条款和交接清单。", "核對終止條款和交接清單。", "Check termination terms and the handover checklist.")),
}

_LABELS = {
    "salary": r"固定(?:月)?(?:工[资資]|薪[酬金资資]?)|月(?:基本)?(?:薪[酬金资資]?|工[资資])|底薪|基本(?:月薪|工[资資]|薪金)|(?:税前|稅前)工[资資]|月度固定收入|(?:工[资資]|薪[酬资資])(?=\s*[:：])|(?:fixed |gross |base |monthly ){0,4}(?:salary|base pay|monthly pay|gross pay)\b",
    "probation": r"[试試]用(?:期)?|probation(?:ary)?(?: period)?|trial period",
    "hours": r"每[周週]|一[周週]|[周週](?:正常|工作|标准|標準|工時|工时)|工[时時]|工作[时時][间間]|weekly|work\s?week|(?:a|per|each)\s+week|hours?\s*/\s*week|/\s*[周週]",
    "location": r"工作(?:地[点點址]?|城市|场所|場所|位置)|常[驻駐](?:地[点點]?)?|[办辦]公(?:地[点點址]?|城市)|工作[区區]域|work(?:ing)? (?:location|site|address)|place of work|workplace|based in|\blocation\b",
    "role": r"(?:工作|任[职職]|聘用)?[岗崗]位(?:名[称稱])?|[职職](?:位|务|務|称|稱)(?:名[称稱])?|[职職]能|\b(?:job title|job position|position|role)\b",
    "employer": r"用人[单單]位|[签簽][约約](?:主体|主體|公司|[单單]位)|[雇僱]主|甲方|聘用[单單]位|(?:^|\s)公司(?=\s*:)|employer\b|employing entity|contracting (?:party|entity)|direct hire|[直自][签簽]|[劳勞][务務]派遣",
    "bonus": r"年[终終]?[奖獎]金?|[奖獎]金|花[红紅]|(?:1[3-9]|十[三四五六七八九])\s*薪|[双雙]薪|bonus(?:es)?\b|13th[- ]month",
    "overtime": r"加班|超[时時]工作|包薪|overtime|extra hours",
    "insurance": r"社保|社[会會]保[险險]|[强強][积積]金|五[险險]|social insurance|\bmpf\b",
    "competition": r"[竞競][业業]|[竞競][争爭]限制|non[- ]?compete|non[- ]?competition",
    "training": r"服[务務]期|培[训訓][费費]|[违違][约約]金|training (?:fee|cost|repayment)|liquidated damages",
    "exit": r"解除合同|[终終]止合[同約]|通知期|代通知金|提前.{0,8}通知|解[雇僱]|notice period|termination|without notice",
}
_MATCH = {key: re.compile(pattern, re.I) for key, pattern in _LABELS.items()}
_BLANK = re.compile(r"_{2,}|[□…]{2,}|待[定填核商议議补補]|(?:待|未)\s*[确確](?:定|[认認])|另[行议議]|未[定填写寫明列]|面[议議]|空[白缺]|留白|\(\s*空?\s*\)|[详詳][见見](?:附件|[制规規]度)|\b(?:tbd|tbc|n/a|negotiable|blank|unspecified)\b|to be (?:agreed|confirmed|decided|determined)",re.I)
_NUMBER = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,9})(?:\.[0-9]{1,4})?"
_EN_COUNTS = "zero one two three four five six seven eight nine ten eleven twelve".split()
_COUNT = (r"(?:[0-9]{1,4}(?:\.[0-9]{1,2})?|[零一二两兩三四五六七八九十]{1,3}|"
          r"\b(?:"+"|".join(_EN_COUNTS)+r")\b)")
_NON_WORK_SITE = re.compile(
    r"(?:面[试試談谈]|笔试|筆試|培[训訓]|[报報]到|[签簽][约約]|[会會][议議]|[寄收]件|[联聯][络絡系]|"
    r"interview|assessment|orientation|training|meeting|signing|mailing|recruitment)"
    r"(?:的|所[在於]| site| venue| office)?\s*[:：-]?\s*$",re.I)
_OTHER_PARTICIPANT = re.compile(
    r"(?:面[试試]官|招聘(?:人[员員]|主管|代表|[经經]理)|[联聯][络絡系]人|上[级級司]|(?:直[属屬]|直接|部[门門])主管|"
    r"[签簽](?:字人|署人|[约約]代表)|[授委]权代表|授權代表|代理人|法定代表人|"
    r"interviewer|recruiter|supervisor|line manager|reporting manager|signator(?:y|ies)|representative|contact person)"
    r"\s*(?:的|本人|['’]s)?\s*(?:现任|現任|current)?\s*[:：-]?\s*$",re.I)
_DELEGATE = re.compile(
    r"^\s*(?:的\s*)?(?:[签簽]署人|[签簽]字人|[授委][权權]代表|代理人|代表|[联聯][系絡络]人|"
    r"['’]s\s+(?:representative|contact|signatory)\b|(?:contact person|representative|signatory)\b)",re.I)
_RANGE = re.compile(r"\d\s*(?:[k万萬]|个月|個月|小时|小時)?\s*(?:-|–|—|~|至|到|to)\s*(?:[A-Z¥$]+\s*)?\d", re.I)
_CAUTION = re.compile(r"不保[证證]|由.{0,12}决定|酌情|另行|[单單]方|自行|服[从從]|[调調][动動派岗崗]|全[国國]|浮[动動]|[视視].{0,8}考核|[须須]在[职職]|discretion|subject to|may change|variable|any location", re.I)
_CORE = ("salary", "hours", "location", "role", "employer", "probation")
_SPLIT = re.compile(r"(?<=[。；;！？!?])|(?<=\.)\s+|(?<!\d)[，,]|[，,](?!\d{3}(?:\D|$))|[|｜]")
_NORMAL = str.maketrans("資崗職務點間時週個兩試區廣東門灣遠現辦處發議業獎紅幣為臺廈萬", "资岗职务点间时周个两试区广东门湾远现办处发议业奖红币为台厦万")
_NAMES = re.compile(
    r"(?P<prefix>(?:乙方|[员員]工|[雇僱][员員]|求[职職]者|[应應]聘人|候[选選]人|[签簽]署人)"
    r"(?:姓名)?\s*[:：]?\s*)(?P<name>[\u3400-\u9fff]{2,4}?)(?=$|\s|[（(，。；:：]|的|[签簽]订|簽訂|[与與]|[税稅]前|固定|月薪|[工薪][资資]|底薪|工作|[岗崗]位|[试試]用|[职職]位|[电電][话話])")
_EN_NAME = re.compile(r"(\b(?:employee|candidate|applicant|worker|interviewer|signatory|representative)(?: name)?\s*[:=]\s*)"
                      r"[A-Za-z'-]+(?:\s+[A-Za-z'-]+){0,3}?(?=$|\s*[,;(]|[.]|\s+(?:monthly|annual|base|salary|probation|role|position|job|workplace)\b)", re.I)
_IDENTIFIER = re.compile(r"((?:工[号號]|微信[号號]?|[员員]工[编編][号號]|微信ID|[证證]件[号號]?|"
                         r"staff id|employee id|wechat|passport)\s*[:：=]?\s*)[A-Za-z0-9_.()@-]{3,64}", re.I)
_SECTION = re.compile(r"^(?:第[一二三四五六七八九十百0-9]+[条條章节章節部分]|"
                      r"(?:(?:section|article|appendix|part)\s+)?[一二三四五六七八九十0-9A-Za-z]+[、.)．:]\s*)",re.I)
_HEADING = re.compile(
    r"(?:[新旧舊原本拟擬现現修訂订版入职職聘调調动動更变變任用招聘工作安排员工員僱雇劳勞合同約书書]{0,12})?"
    r"(?:[岗崗]位|[职職][位务務]|工作(?:地[点點]|[时時][间間])|工[时時]|任[职職]|薪[资資酬金]|"
    r"工[资資]|[试試]用期?|[奖獎]金|年[终終][奖獎]|[签簽][约約]主体|雇主|僱主|聘用|[录錄]用|加班|社保)"
    r"(?:与|與|及|和|、)?(?:[职職][责責]|福利|休假|休息|薪酬|加班|待遇|日程|考核|[调調]整|变更|變更|[岗崗]位)?"
    r"(?:的)?(?:通知[书書]?|[说說]明[书書]?|[确確][认認][书書]?|安排|[条條]款|政策|制度|[细細][则則]|"
    r"[规規]定|指引|摘要|一[览覽]表|[清明][单細]|方案|文件|[协協][议議]|[补補]充[协協][议議]|[简簡]介)?"
    r"|(?:(?:new|updated|revised|employment|job|draft|previous|proposed)\s+)*"
    r"(?:position|job|job title|role|working hours|work location|pay|salary|compensation|probation|overtime|offer|employer|bonus)"
    r"(?:\s+(?:and|&)\s+(?:responsibilities|benefits|duties|overtime))?"
    r"(?:\s+(?:change|adjustment|review|employment))?"
    r"(?:\s+(?:notice|letter|description|summary|policy|guide|terms|overview|schedule|details))?",re.I)


def _heading(line):
    """Discard standalone document or section names, never a labelled value."""
    label = unicodedata.normalize("NFKC", line).strip(" \t#*【】《》[]")
    if not label or len(label) > 96:
        return False
    label = _SECTION.sub("", label).strip(" \t#*【】《》[]、:.-")
    if line.rstrip().endswith((":", "：")) and not re.search(r"通知|[说說]明|[条條]款|description|notice",label,re.I):
        return False
    label = re.sub(r"\s*\((?:修[订訂]版|草稿|新版|旧版|舊版|draft|revised)\)$","",label,flags=re.I)
    return bool(_HEADING.fullmatch(label))


def _redact(clause, vault):
    text = vault.sanitize_and_mask(clause)
    text = re.sub(r"((?:面[试試]官|[签簽]字人|[授委][权權]代表|法定代表人|甲方代表|代理人)"
                  r"(?:姓名)?\s*[:：=]\s*)[\u3400-\u9fff]{2,4}(?=\s|[，。；:：]|$)",r"\1[PRIVATE]",text)
    text = _NAMES.sub(r"\g<prefix>[PRIVATE]", text)
    text = _IDENTIFIER.sub(r"\1[PRIVATE]", text)
    return _EN_NAME.sub(r"\1[PRIVATE]", text)


def _clauses(source):
    """Keep short qualifiers attached without folding the next topic into this one."""
    pending = ""
    for part in _SPLIT.split(source):
        if not part.strip():
            continue
        if (pending and not pending.endswith(("。",";","；","!","?","！","？","."))
                and _CAUTION.search(part) and not any(rx.search(part) for rx in _MATCH.values())):
            pending += "，" + part
        else:
            if pending:
                yield pending
            pending = part
    if pending:
        yield pending


def _plain(text):
    return re.sub(r"[\s。.;:：,，、！？()（）]+", "", text.casefold().translate(_NORMAL))


def _count(raw):
    if raw[0].isdigit():
        return Decimal(raw)
    if raw.casefold() in _EN_COUNTS:
        return Decimal(_EN_COUNTS.index(raw.casefold()))
    digits = "零一二三四五六七八九"
    raw = raw.replace("两", "二").replace("兩", "二")
    if "十" in raw:
        left, _, right = raw.partition("十")
        if len(left) < 2 and len(right) < 2 and right != "十":
            return Decimal((digits.find(left) if left else 1) * 10 + (digits.find(right) if right else 0))
    if len(raw) == 1:
        return Decimal(digits.find(raw))
    return None


def _term(topic, text, match):
    """Return a comparable key, or None if evidence is explicit but inconclusive."""
    tail = text[match.end():].strip(" :：;。.")
    if _BLANK.search(text):
        return None
    if topic in {"salary", "hours", "probation"} and _RANGE.search(text):
        return None
    if topic == "salary":
        if re.search(r"税后|稅後|到手|实发|實發|综合|綜合|预计|最高|上限|年薪|年包|[约約]\s*\d|不低于|net (?:salary|pay)|up to|annual salary|per year|after tax", text, re.I):
            return None
        money = re.search(r"("+_NUMBER+r")\s*([kK万萬]?)", tail)
        if not money or re.search(r"[%％]|左右|以上|以下|[起至]", tail[money.end():money.end()+4]):
            return None
        number = Decimal(money[1].replace(",", ""))*{"":1, "k":1000, "万":10000, "萬":10000}[money[2].lower()]
        currency = ("HKD" if re.search(r"港[币幣元]|HKD|HK\$", text, re.I)
                    else "CNY" if re.search(r"人民[币幣]|[￥¥]|CNY|RMB", text, re.I) else "")
        return number, currency
    if topic == "hours":
        if not re.search(r"[周週]|\bweek(?:ly)?\b|workweek", text, re.I):
            return None
        qty = re.search(r"("+_COUNT+r")\s*[-‐‑]?\s*(?:个|個)?\s*(?:小[时時]|[时時]|hours?\b|hrs?\b|h\b)", text, re.I)
        if not qty:
            qty = re.search(r"(?:[周週]工[时時]|weekly (?:working )?hours|hours per week)\s*[:：]?\s*("+_COUNT+r")\s*[.;。；]?$", text, re.I)
        if not qty:
            return None
        total = _count(qty[1])
        tail = text[qty.end():]
        minutes = re.match(
            r"\s*(?:(?:and|零|又|及|和)\s*)?("+_COUNT+r")\s*(?:分[钟鐘]?|minutes?\b|mins?\b)",tail,re.I)
        if minutes:
            extra = _count(minutes[1])
            if (total is None or extra is None or extra < 0 or extra >= 60
                    or extra % 1 or total % 1):
                return None
            total += extra / Decimal(60)
        elif re.match(r"\s*(?:半|and a half\b)",tail,re.I):
            if total is None or total % 1:
                return None
            total += Decimal("0.5")
        elif re.search(r"分[钟鐘]|minutes?\b|mins?\b",tail,re.I):
            return None
        return total if total is not None and 0 < total <= 168 else None
    if topic == "probation":
        if re.search(r"[无無免不]设?[试試]用|[不無无]設試用|[不无無]设[置立]?[试試]用|no probation|without probation|probation\s*[:：]?\s*none", text, re.I) or tail in ("无","無","免","不设","不設"):
            return ("month", 0)
        if re.search(_COUNT+r"\s*(?:-|–|—|~|至|到|to|or)\s*"+_COUNT,text,re.I):
            return None
        qty = re.search(r"("+_COUNT+r")\s*[-‐‑]?\s*(?:[个個]\s*)?(月|天|日|周|週|months?|days?|weeks?)", text, re.I)
        if not qty:
            return None
        unit = qty[2].lower()
        return ("month" if unit == "月" or unit.startswith("month") else
                "day" if unit in {"日","天"} or unit.startswith("day") else "week", _count(qty[1]))
    if topic in {"location", "employer", "role"}:
        tail = re.sub(r"^(?:[说說]明|名[称稱]|全[称稱])\s*:\s*", "", tail)
        value = re.sub(r"^(?:(?:[为為是]|固定在|位于|位於|设在|設在|在|is\b|will be\b)\s*[:：]?\s*)", "", tail, flags=re.I)
        if topic == "location":
            value = re.sub(r"市$", "", value)
        if not value and topic == "employer" and re.search(r"直[签簽]|派遣|direct hire", text, re.I):
            value = match[0]
        return _plain(value) or None
    if topic == "bonus":
        if not tail and not re.search(r"\d+|[双雙]薪|十[三四五六七八九]薪",text):
            return None
        qty = re.search(r"("+_COUNT+r")\s*(?:[个個]\s*)?(?:月|months?)", text, re.I)
        if qty:
            return ("months", _count(qty[1]), bool(_CAUTION.search(text)))
    return _plain(text)


@dataclass
class _Evidence:
    line: int
    quote: str
    key: object
    rank: int
    caution: bool


def _collect(raw, vault):
    found = {topic: [] for topic in _TOPICS}
    for line, source in enumerate(raw.splitlines(), 1):
        if _heading(source):
            continue
        for clause in _clauses(source):
            text = unicodedata.normalize("NFKC", ZERO_WIDTH_RE.sub("", clause.strip()))
            if not text:
                continue
            quote = None
            for topic, pattern in _MATCH.items():
                match = pattern.search(text)
                if not match:
                    continue
                # A contract contains other people's titles and administrative
                # venues too. Check the owner of this label, never its value.
                if topic == "role" and _OTHER_PARTICIPANT.search(text[:match.start()]):
                    continue
                if topic == "location" and _NON_WORK_SITE.search(text[:match.start()]):
                    continue
                if topic == "employer" and _DELEGATE.match(text[match.end():]):
                    continue
                if topic == "salary" and re.search(r"[试試]用|probation|加班[费費]|overtime pay|(?:[个個]月|months?['’]?)\s*(?:的)?(?:工[资資]|月薪|salary)", text, re.I):
                    continue
                if topic == "hours" and re.search(r"加班|overtime", text, re.I) and not re.search(r"正常|标准|標準|regular", text, re.I):
                    continue
                if topic == "hours" and re.search(r"[培受][训訓]|授[课課]|面[试試]|training|interviews?", text, re.I) and not re.search(r"正常|标准|標準|每[周週]工作|regular|working hours", text,re.I):
                    continue
                if topic == "probation" and re.search(r"月薪|底薪|工资|工資|salary|probation pay", text, re.I) and not re.search(r"\d\s*[个個]?[月天周]", text):
                    continue
                if topic == "employer" and re.match(r"\s*(?:可|有[权權]|按|[须須]|应|應|提供|支付|shall\b|may\b|will pay\b)", text[match.end():],re.I):
                    continue
                key = _term(topic, text, match)
                rank = 2 if key is not None or _BLANK.search(text) else 1
                if topic == "hours" and not re.search(r"[周週]|week",text,re.I):
                    rank = 1
                if quote is None:
                    quote = _redact(clause.strip(), vault)
                found[topic].append(_Evidence(line,quote,key,rank,bool(_CAUTION.search(text))))
    for topic, seq in found.items():
        rank = max((item.rank for item in seq), default=0)
        found[topic] = [item for item in seq if item.rank == rank]
    return found


def _keys(topic, items):
    values = [item.key for item in items if item.key is not None]
    if topic == "salary":
        currencies = {c for _,c in values if c}
        if len(currencies) <= 1:
            return {amount for amount,_ in values}
    return set(values)


def _state(topic, left, right, paired):
    strict = topic in _CORE
    if strict and any(len(_keys(topic, side)) > 1 for side in (left, right)):
        return "conflict"
    if topic=="bonus" and any(len({item.key[1] for item in side if isinstance(item.key,tuple)})>1
                              for side in (left,right)):
        return "conflict"
    if not right:
        return "absent"
    if any(item.key is None for item in left + right):
        return "unclear"
    if not paired:
        return "present"
    if not left:
        return "added"
    if topic == "salary" and len({item.key[1] for item in left + right if item.key[1]}) > 1:
        return "conflict"
    return "same" if _keys(topic, left) == _keys(topic, right) else "changed"


_REDACTED_OR_PERSONAL = re.compile(
    r"\[[A-Z_]+(?:_\d+)?\]|[＊*×●□…]{2,}|(?<=\d)[xX]{2,}|"
    r"姓名|私[密隱隐]|保密|[个個]人底[线線]|[证證]件|身[份分][证證]|[电電][话話]|手机|手機|"
    r"[银銀]行卡|[账帳賬][户戶号號]|[邮郵]箱|[联聯][络絡系]方式|@|"
    r"\b(?:private|confidential|redacted|phone|passport|employee id|contact details)\b", re.I)
_CURRENCY_UNIT = r"(?:HK\$|HKD|CNY|RMB|人民[币幣]|港[币幣元]|[¥￥])"
_MONTHLY_FIGURE = re.compile(
    r"(?:(?:税前|稅前)?(?:每月)?(?:固定)?(?:月薪|月[给給]|月工[资資]|月薪金|"
    r"(?:每月|月)固定工[资資]|基本月薪|底薪|基本工[资資])|"
    r"(?:(?:gross|fixed|base)\s+)?monthly\s+(?:base\s+)?(?:salary|pay))"
    r"\s*(?:每月)?\s*(?:为|為|是|:|is|of)?\s*(?P<prefix>" + _CURRENCY_UNIT + r")?\s*"
    r"(?P<value>" + _NUMBER + r")\s*(?P<scale>[kK万萬]?)\s*(?P<suffix>"
    + _CURRENCY_UNIT + r"|元)?\s*(?:/\s*月|每月|per month)?", re.I)
_WEEKLY_FIGURE = re.compile(
    r"(?:(?:每[周週]|[周週])(?:正常|标准|標準)?(?:工作(?:[时時][间間]|[时時][数數])?|工[时時])?|"
    r"weekly (?:working )?hours|hours (?:of work )?per week)"
    r"\s*(?:为|為|是|:|is)?\s*" + _COUNT + r"\s*(?:小[时時]|hours?|hrs?|h)?"
    r"(?:\s*(?:and\s*)?" + _COUNT + r"\s*(?:分[钟鐘]?|minutes?))?"
    r"|" + _COUNT + r"\s*(?:hours?|hrs?)\s*(?:per|a)\s+week",re.I)


def _comparable(topic, evidence, raw, region):
    # Require a full, unmasked line. A readable clause within a mixed numeric
    # line is still useful evidence, but insufficient for an automatic delta.
    lines = raw.splitlines()
    line = lines[evidence.line-1].strip()
    # The comparison ranks explicit values above vague wording. A second
    # unresolved reference must nevertheless prevent automatic arithmetic.
    if any(idx != evidence.line and _MATCH[topic].search(other) and not _heading(other)
           for idx,other in enumerate(lines,1)):
        return None
    if line != evidence.quote or evidence.key is None or evidence.caution:
        return None
    line = unicodedata.normalize("NFKC",line).strip("。.;； \t")
    if topic == "hours":
        if not _WEEKLY_FIGURE.fullmatch(line) or evidence.key != evidence.key.quantize(Decimal(".01")):
            return None
        return evidence.key, "hour", "weekly"
    if re.search(r"税后|稅後|到手|[综綜]合收入|含浮[动動]|after.tax|\bnet (?:pay|salary|of tax)",raw,re.I):
        return None
    match = _MONTHLY_FIGURE.fullmatch(line)
    if not match or not re.search(r"月|monthly", line, re.I):
        return None
    amount, unit = evidence.key
    if not 0 < amount <= 10_000_000 or amount != amount.quantize(Decimal(".01")):
        return None
    if not unit and match["suffix"]=="元" and region=="PRC":
        unit = "CNY"
    if not unit or (unit=="HKD" and region=="PRC") or (unit=="CNY" and region=="HK"):
        return None
    basis = "base" if re.search(r"底薪|基本|\bbase\b",line,re.I) else "fixed"
    return amount, unit, basis


def _changes(result, left, right, before, after, vault):
    from .signing import FOREIGN_PAY
    if not before or result["partial"] or result["region"]=="conflict":
        return
    for raw in (before, after):
        if (_REDACTED_OR_PERSONAL.search(raw) or ZERO_WIDTH_RE.search(raw)
                or FOREIGN_PAY.search(raw) or _redact(raw, vault)!=raw or vault.injection_hits):
            return
    for row in result["items"]:
        topic = row["topic"]
        if topic not in ("salary", "hours") or row["state"] not in ("same","changed"):
            continue
        if len(left[topic])!=1 or len(right[topic])!=1:
            continue
        a = _comparable(topic, left[topic][0], before, result["region"])
        b = _comparable(topic, right[topic][0], after, result["region"])
        if a and b and a[1:]==b[1:]:
            row["delta"] = {"before":format(a[0],"f"), "after":format(b[0],"f"),
                            "change":format(b[0]-a[0],"f"), "unit":a[1]}


def review(after, before="", *, kind="offer", region="UNSET", lang="zh-CN"):
    """Compare an offer or previous contract against a draft, or inspect a single draft."""
    from .signing import HK, PRC
    if (not isinstance(after,str) or not after.strip() or len(after)>12000
            or not isinstance(before,str) or len(before)>12000 or (before and not before.strip())
            or re.search(r"[\ud800-\udfff]", before+after)
            or kind not in ("offer","contract") or region not in ("PRC","HK","UNSET")
            or lang not in ("zh-CN","zh-HK","en")):
        raise ValueError("invalid materials")
    index = ("zh-CN","zh-HK","en").index(lang)
    vault = EphemeralPrivacyVault()
    left, right = _collect(before, vault), _collect(after, vault)
    areas = {label for label, rx in (("HK", HK), ("PRC", PRC))
             if region == label or rx.search(before+"\n"+after)}
    result = {"kind": kind, "paired": bool(before), "items": [], "partial": False,
              "region": "conflict" if len(areas)>1 else next(iter(areas),"UNSET"),
              "missing": [k for k in _CORE if not right[k]], "follow_up": []}
    for topic, (title, question, action) in _TOPICS.items():
        a,b = left[topic], right[topic]
        if not a and not b:
            if topic in _CORE:
                result["follow_up"].append({"topic": topic, "title": title[index],
                                            "question": question[index], "action": action[index]})
            continue
        state = _state(topic, a, b, bool(before))
        item = {"topic": topic, "title": title[index], "state": state, "question": question[index],
                "action": action[index], "priority": state in ("absent","changed","unclear","conflict")
                or any(mark.caution for mark in b) or (state=="added" and topic in ("training","competition"))}
        for label, refs in (("before",a),("after",b)):
            item[label+"_lines"] = list(dict.fromkeys(ref.line for ref in refs[:40]))
            item[label] = []
            if len(refs)>40:
                result["partial"] = True
            for ref in refs[:40]:
                safe = vault.sanitize_and_mask(ref.quote)
                if len(safe)>240:
                    anchor = _MATCH[topic].search(safe)
                    start = max(0, anchor.start()-60) if anchor else 0
                    end = start + 238
                    safe = ("…" if start else "") + safe[start:end] + ("…" if end < len(safe) else "")
                    result["partial"] = True
                item[label].append({"line": ref.line, "quote": safe})
        result["items"].append(item)
    _changes(result, left, right, before, after, vault)
    result["items"].sort(key=lambda x: (not x["priority"], x["state"]!="conflict"))
    return result
