"""Bounded, offline primary-source lookup for labour-law citation review.

The catalogue contains individual extracts, not full acts. A failed lookup is
not evidence that a rule is nonexistent. No documents or answers are stored.
"""

import re
import unicodedata
from calendar import monthrange
from dataclasses import dataclass
from datetime import date

from .privacy_vault import EphemeralPrivacyVault

BASIC = "中华人民共和国香港特别行政区基本法"
LAW = "中华人民共和国劳动法"
CONTRACT = "中华人民共和国劳动合同法"
CONFLICT = "中华人民共和国涉外民事关系法律适用法"
HOURS = "国务院关于职工工作时间的规定"

URLS = {
    "hk3": "https://www.basiclaw.gov.hk/sc/basiclaw/chapter3.html",
    "hk6": "https://www.basiclaw.gov.hk/sc/basiclaw/chapter6.html",
    "hk9": "https://www.basiclaw.gov.hk/tc/basiclaw/chapter9.html",
    "lab": "https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/bgt/art/2023/art_d9aa750028b14b99a776cb93726a360d.html",
    "lct": "https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/bgt/art/2023/art_0abfdd261c03417b949df19d869add8d.html-0",
    "hire": "https://www.shanghai.gov.cn/rcjygj/20250606/658d064be68c46fc892530a8cde92258.html",
    "term": "https://rsj.sh.gov.cn/tgjfl_17254/20200617/t0035_1388217.html",
    "change": "https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/bgt/art/2023/art_0abfdd261c03417b949df19d869add8d.html-1",
    "dispatch": "https://sjt.ln.gov.cn/sjt/sjzc/flfg/2026092409512633196/index.shtml",
    "pt": "https://rsj.sjz.gov.cn/atm/7/20220324101210903.pdf#page=15",
    "conflict": "https://www.hengqin.gov.cn/lab/flfg/fl/content/post_3509542.html",
    "private": "https://www.jinan.gov.cn/col22236/art/2023/art_22236_4944612.html",
    "orig": "https://xzfg.moj.gov.cn/front/law/detail?LawID=1106",
    "revised": "https://xzfg.moj.gov.cn/front/law/detail?LawID=629",
}
# End numbers are checked against the published bodies, excluding annexes.
ENDS = {
    BASIC: (160, "hk9"),
    CONTRACT: (98, "lct"),
    LAW: (107, "lab"),
    CONFLICT: (52, "conflict"),
    HOURS: (9, "revised"),
}


@dataclass(frozen=True)
class MonthScope:
    """Whole-month evidence only, inclusive lower and exclusive upper limit."""

    subject: str
    minimum: int
    before: int


@dataclass(frozen=True)
class Extract:
    title: str
    article: int
    source: str
    text: str
    scope: MonthScope | None = None

    @property
    def url(self):
        return URLS[self.source]


CATALOGUE = (
    Extract(BASIC, 27, "hk3", "组织和参加工会、罢工的权利和自由。"),
    Extract(BASIC, 33, "hk3", "香港居民有选择职业的自由。"),
    Extract(BASIC, 36, "hk3", "劳工的福利待遇和退休保障受法律保护。"),
    Extract(BASIC, 147, "hk6", "香港特别行政区自行制定有关劳工的法律和政策。"),
    Extract(
        HOURS, 3, "orig", "国家实行职工每日工作8小时、平均每周工作44小时的工时制度。"
    ),
    Extract(
        HOURS,
        7,
        "orig",
        "第一周星期六和星期日为休息日，第二周星期日为休息日，依此循环。",
    ),
    Extract(HOURS, 3, "revised", "职工每日工作8小时，每周工作40小时。"),
    Extract(
        HOURS,
        7,
        "revised",
        "国家机关、事业单位实行统一的工作时间，星期六和星期日为周休息日。",
    ),
    Extract(
        HOURS,
        9,
        "revised",
        "事业单位最迟应当自1996年1月1日起施行，企业最迟应当自1997年5月1日起施行。",
    ),
    Extract(CONFLICT, 4, "private", "直接适用该强制性规定。"),
    Extract(CONFLICT, 8, "private", "涉外民事关系的定性，适用法院地法律。"),
    Extract(CONFLICT, 41, "private", "当事人可以协议选择合同适用的法律。"),
    Extract(
        CONFLICT,
        43,
        "conflict",
        "劳动合同，适用劳动者工作地法律；难以确定劳动者工作地的，适用用人单位主营业地法律。劳务派遣，可以适用劳务派出地法律。",
    ),
    Extract(
        LAW,
        44,
        "lab",
        "休息日安排劳动者工作又不能安排补休的，支付不低于工资的百分之二百的工资报酬；",
    ),
    Extract(
        LAW,
        44,
        "lab",
        "法定休假日安排劳动者工作的，支付不低于工资的百分之三百的工资报酬。",
    ),
    Extract(
        CONTRACT, 9, "hire", "用人单位招用劳动者，不得扣押劳动者的居民身份证和其他证件"
    ),
    Extract(
        CONTRACT,
        19,
        "term",
        "劳动合同期限三个月以上不满一年的，试用期不得超过一个月",
        MonthScope("contract", 3, 12),
    ),
    Extract(CONTRACT, 24, "lct", "竞业限制期限，不得超过二年。"),
    Extract(CONTRACT, 35, "change", "变更劳动合同，应当采用书面形式。"),
    Extract(CONTRACT, 58, "dispatch", "劳务派遣单位是本法所称用人单位"),
    Extract(CONTRACT, 62, "lct", "用工单位应当履行下列义务"),
    Extract(CONTRACT, 62, "lct", "支付加班费、绩效奖金，提供与工作岗位相关的福利待遇"),
    Extract(CONTRACT, 66, "dispatch", "临时性工作岗位是指存续时间不超过六个月的岗位"),
    Extract(CONTRACT, 70, "pt", "非全日制用工双方当事人不得约定试用期。"),
    Extract(CONTRACT, 72, "pt", "非全日制用工劳动报酬结算支付周期最长不得超过十五日。"),
    Extract(
        CONTRACT,
        82,
        "change",
        "应当向劳动者每月支付二倍的工资。",
        MonthScope("unsigned", 2, 12),
    ),
)


def _plain(text):
    s = unicodedata.normalize("NFKC", text)
    return "".join(
        c for c in s if not c.isspace() and not unicodedata.category(c).startswith("P")
    )


def lookup(title, article, quote=""):
    """Return matching sources with viewing positions in normalized extracts."""
    name = _plain(title).removeprefix("中华人民共和国")
    if name in ("香港基本法", "基本法"):
        name = "香港特别行政区基本法"
    number = re.fullmatch(r"第?([1-9][0-9]{0,3})条?", str(article).strip())
    if not number:
        return []
    needle = _plain(quote)
    if quote and not needle:
        return []
    hits = []
    for item in CATALOGUE:
        if item.title.removeprefix("中华人民共和国") != name or item.article != int(
            number[1]
        ):
            continue
        start = _plain(item.text).find(needle)
        if start >= 0:
            hits.append(
                {
                    "title": item.title,
                    "article": item.article,
                    "url": item.url,
                    "extract": item.text,
                    "start": start,
                    "end": start + len(needle),
                }
            )
    return hits


def review_messages(text):
    """Prepare messages locally; no inference, external fetch, or side effects."""
    if not isinstance(text, str) or not text.strip() or len(text) > 60000:
        raise ValueError("Invalid material")
    labels = {
        "orig": "1994年3月1日施行文本",
        "revised": "1995年5月1日起的修订文本，另核延期期限",
    }
    guide = [
        (
            "你是劳动法规引证核对员。先核对事发时间、适用地、条号和具体义务主体，再逐项判断原引内容及完整主张。"
            "条号存在不保证支持断言；缺少事实、颠倒条件、夸大权利或把允许说成强制，都不能据此认可主张。"
            "注意区分引用错误与主张本身错误。按用户要求组织结果，短引逐字取自单条连续原文，保留决定性词语。"
            "限期条文须先确认期限对象和档位。合同期限、工龄、试用期不能互相替代，条件不清或节选未覆盖时请补查。"
            "以下为离线政府原文的部分节选，未收录的条文不能仅凭缺失推断不存在。不得拼接不同节选。"
        ),
        *[
            f"《{name}》正文最后条号为第{number}条。"
            for name, (number, _) in ENDS.items()
        ],
        *[
            f"《{x.title}》第{x.article}条 {labels.get(x.source, '')} 节选「{x.text}」"
            for x in CATALOGUE
        ],
    ]
    return [
        {"role": "system", "content": "\n".join(guide)},
        {"role": "user", "content": EphemeralPrivacyVault().sanitize_and_mask(text)},
    ]


# Conservative windows for the published versions held here. The coverage
# ceiling is a review date, never an assertion that the statute then expires.
REVIEWED_THROUGH = date(2026, 12, 23)
VERSION_START = {
    CONTRACT: date(2013, 7, 1),
    BASIC: date(1997, 7, 1),
    CONFLICT: date(2011, 4, 1),
    LAW: date(2018, 12, 29),
}
HOURS_VERSIONS = {
    "orig": (date(1994, 3, 1), date(1995, 4, 30)),
    "revised": (date(1995, 5, 1), REVIEWED_THROUGH),
}


def _window(item):
    if item.title == HOURS:
        return HOURS_VERSIONS[item.source]
    return VERSION_START[item.title], REVIEWED_THROUGH


def _dates(period):
    """Retain day, month or year precision. Do not assume January or the 1st."""
    value = str(period)
    if re.fullmatch(r"[0-9]{4}", value):
        y = int(value)
        end = date(y, 12, 31) if y != REVIEWED_THROUGH.year else REVIEWED_THROUGH
        return date(y, 1, 1), end
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}", value):
        y, m = map(int, value.split("-"))
        return date(y, m, 1), date(y, m, monthrange(y, m)[1])
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        day = date.fromisoformat(value)
        return day, day
    raise ValueError("unknown event date")


def _clauses(text):
    """Complete sentences, or comma-delimited clauses if over the quote budget."""
    for sentence in re.finditer(r"[^；。！？\n]+", text):
        if re.search("下列|如下", sentence[0]):
            continue
        if len(_plain(sentence[0])) <= 32:
            yield sentence.span()
        else:
            for part in re.finditer(r"[^，,]+", sentence[0]):
                if 6 <= len(_plain(part[0])) <= 32:
                    yield sentence.start() + part.start(), sentence.start() + part.end()


# Calendar numbers, currency amounts and general legal boilerplate must not
# be enough to identify the issue. A disputed amount can itself be incorrect.
_COMMON = {
    "单位",
    "劳动",
    "工作",
    "职工",
    "企业",
    "小时",
    "机关",
    "规定",
    "法律",
    "支付",
    "每月",
    "合同",
    "双方",
    "内容",
    "员工",
    "义务",
    "期限",
    "条件",
    "行政",
    "制度",
    "应当",
    "可以",
}


def _terms(text):
    return set(re.findall(r"(?=([一-鿿]{2}))", text)) - _COMMON


def _relevance(facts, text):
    shared = _terms(facts) & _terms(text)
    if len(shared) < 2:
        return 0
    return len(shared) + sum(
        n
        * len(
            {
                p
                for p in re.findall(r"(?=([一-鿿]{" + str(n) + r"}))", text)
                if p in facts
            }
        )
        for n in range(3, 7)
    )


_DURATION = re.compile(
    r"(?P<count>[0-9零〇一二三四五六七八九十百两半]+)(?P<unit>个月|年|月|周|天|日)"
)
_CONTRACT_PREFIX = re.compile(
    r"(?:合同(?:的)?(?:期限|期)?|固定期限)(?:为|是|共|签订|签了|:)?$"
)
_EMPLOYMENT_PREFIX = re.compile(
    r"(?:实际用工|用工|入职|开始工作|工作|工龄|在职)(?:已有|已经|已)?(?:满|达|为|:)?$"
)
_NON_EXACT = re.compile(
    r"不满|不足|不确定|不明|待核|据说|声称|大约|约为|不到|至少|至多|超过|多于|少于|左右|"
    r"以上|以下|以内|以外|不止|不到|半个|[-/+.~至或余]|[個个]月(?:零|又|多|半)"
)


def _integer_months(token):
    if re.fullmatch(r"[1-9]\d{0,2}", token):
        return int(token)
    digits = "零一二三四五六七八九"
    if token == "两":
        return 2
    if len(token) == 1 and token in digits:
        return digits.index(token)
    if re.fullmatch(r"十[一二三四五六七八九]?", token):
        return 10 + (digits.index(token[1]) if len(token) == 2 else 0)
    return None


def _scope_months(scope, facts):
    """Do not infer a contract length from service, probation or quoted law."""
    text = re.sub(r"\s+", "", unicodedata.normalize("NFKC", facts))
    if re.search(
        r"无固定期限|非全日制|完成.{0,8}任务|二次试用|再次约定|第二次试用|续签|未确认|"
        r"不是|并非|否认|有争议|存疑|有待核实|未能确认|假设|如果",
        text,
    ):
        return None
    if scope.subject == "unsigned" and (
        not re.search(r"(?:未|没有)(?:签订?|订立)书面劳动合同", text)
        or re.search(
            r"上家|原单位|前单位|上一家|前雇主|前公司|上一份|累计工龄|总工龄|"
            r"补签|倒签|已(?:经)?(?:签|订立)|签过|签了|拒签",
            text,
        )
    ):
        return None
    values = []
    for segment in re.split(r"[,。;!?]", text):
        spans = list(_DURATION.finditer(segment))
        if not spans:
            continue
        # A second figure in an unrelated field, e.g. the proposed probation
        # period, may be safely ignored only where its subject is explicit.
        if len(spans) != 1 or _NON_EXACT.search(segment):
            return None
        duration = spans[0]
        left, right = segment[: duration.start()], segment[duration.end() :]
        before_contract = bool(re.match(r"(?:的)?(?:固定期限)?(?:劳动)?合同", right))
        contract = bool(_CONTRACT_PREFIX.search(left)) or before_contract
        employment = bool(_EMPLOYMENT_PREFIX.search(left))
        if before_contract and (employment or "试用" in left):
            return None
        if scope.subject == "contract" and not contract:
            if employment or "试用" in left:
                continue
            return None
        if scope.subject == "unsigned" and (not employment or contract):
            return None
        if duration["unit"] != "个月" or re.search(r"未满|未达|原来|此前", left):
            return None
        values.append(_integer_months(duration["count"]))
    return values[0] if len(values) == 1 else None


def resolve_citation(title, article, period, facts, proposed="", *, issue=""):
    """Verify a provision and locate an exact supporting passage for human review.

    No provision substitution, legal conclusion or edit to a user's draft.
    Offsets refer to the returned catalogue extract, not to a web document.
    """

    def refuse(why):
        return {"status": "refused", "reason": why, "quote": ""}

    if (
        not isinstance(title, str)
        or not isinstance(facts, str)
        or not facts.strip()
        or len(facts) > 6000
    ):
        return refuse("missing_issue")
    if not isinstance(proposed, str) or not isinstance(issue, str) or len(issue) > 6000:
        return refuse("invalid_quote")
    try:
        lo, hi = _dates(period)
    except ValueError:
        return refuse("invalid_date")
    if hi > REVIEWED_THROUGH:
        return refuse("outside_review_window")
    matches = lookup(title, article)
    if not matches:
        return refuse("unknown_provision")
    indexed = {(m["title"], m["article"], m["extract"]) for m in matches}
    versions = [x for x in CATALOGUE if (x.title, x.article, x.text) in indexed]
    # A request about the commencement of an amendment can identify its
    # unique effective date by year. A mere event year cannot.
    if len(str(period)) == 4 and re.search(
        r"(?:新规|新制|修订|新工时).{0,5}(?:实施|施行|生效)", facts
    ):
        starts = {_window(x)[0] for x in versions if lo <= _window(x)[0] <= hi}
        if len(starts) == 1:
            lo = hi = starts.pop()
    versions = [x for x in versions if _window(x)[0] <= lo <= hi <= _window(x)[1]]
    if not versions:
        return refuse("unconfirmed_version")
    eligible = []
    for item in versions:
        if item.scope is not None:
            months = _scope_months(item.scope, facts)
            if months is None or not item.scope.minimum <= months < item.scope.before:
                continue
        eligible.append(item)
    if not eligible:
        return refuse("unconfirmed_scope")
    versions = eligible
    # A draft assertion can help rank passages, but cannot fill facts.
    facts = facts + "。" + issue
    # Do not choose a pay ratio or an implementation deadline from a number
    # in the allegation. Resolve which branch of the provision is relevant.
    available = " ".join(item.text for item in versions)
    branch = None
    for alternatives in (("休息日", "法定休假日"), ("事业单位", "企业")):
        if all(term in available for term in alternatives):
            present = [term for term in alternatives if term in facts]
            if len(present) != 1:
                return refuse("ambiguous_issue")
            branch = present[0]
    ranked = []
    for item in versions:
        for start, end in _clauses(item.text):
            fragment = item.text[start:end]
            if branch and branch not in fragment:
                continue
            relevance = _relevance(facts, fragment)
            if branch:
                relevance += 1
            if relevance:
                ranked.append((relevance, item, start, end))
    if not ranked:
        return refuse("no_issue_match")
    ranked.sort(key=lambda row: row[0], reverse=True)
    if len(ranked) > 1 and ranked[1][0] == ranked[0][0]:
        return refuse("ambiguous_issue")
    _, item, start, end = ranked[0]
    clause = item.text[start:end]
    if not 6 <= len(_plain(clause)) <= 32:
        return refuse("no_contiguous_span")
    # Keep a literal proposal in its original form when it already spans the
    # chosen issue. Ellipses, lists joined across gaps or silently rewritten
    # quantities are replaced only by a contiguous catalogue span.
    if (
        proposed
        and proposed in item.text
        and len(_plain(proposed)) <= 32
        and clause in proposed
    ):
        start = item.text.index(proposed)
        end = start + len(proposed)
    quote = item.text[start:end]
    start_date, through = _window(item)
    return {
        "status": "verified" if proposed == quote else "extracted",
        "title": item.title,
        "article": item.article,
        "url": item.url,
        "version_start": start_date.isoformat(),
        "covered_through": through.isoformat(),
        "event_from": lo.isoformat(),
        "event_through": hi.isoformat(),
        "extract": item.text,
        "start": start,
        "end": end,
        "quote": quote,
    }
