"""Stateless, conservative comparison of explicit CV evidence with up to three vacancies."""

import re
import unicodedata
from decimal import Decimal

_TRANSLATE = str.maketrans(
    "經驗廣東門灣區點寧長慶蘇萬幣資個職務習學備須無會實際劃與發開數據視覺計報庫網絡轉運專時愛興關過賬對術項親負責應練還從寫標崗還產選擇優願們檔業",
    "经验广东门湾区点宁长庆苏万币资个职务习学备须无会实际划与发开数据视觉计报库网络转运专时爱兴关过账对术项亲负责应练还从写标岗还产选择优愿们档业",
)
_TRANSLATE.update(
    str.maketrans(
        "歷應聘暫現議圖證書輪採購電倉儲銷貨樣獨僅種職廣華聯試簡備課練習稅報區這門認達標簽帳",
        "历应聘暂现议图证书轮采购电仓储销货样独仅种职广华联试简备课练习税报区这门认达标签账",
    )
)


def _norm(s):
    return unicodedata.normalize("NFKC", s).translate(_TRANSLATE).casefold()


# A heading can govern multiple lines. A subsequent positive section reopens evidence.
_EXCLUDED = re.compile(
    r"求职(?:意向|目标|方向)|目标职位|期望(?:岗位|职位)|意向岗位|岗位(?:描述|要求)|职位(?:要求|描述)|"
    r"任职要求|招聘要求|必备技能|所需技能|技能要求|申请目标|职业目标|"
    r"^\s*(?:jd\b|学习计划|希望学习|职业规划)|"
    r"\b(?:job requirements?|job description|career objective|objective|desired role|target role|required skills)\b"
)
_POS = re.compile(
    r"工作经历|项目(?:经历|经验|实践)|实习经历|实际经[历验]|专业技能|已掌握|技能清单|"
    r"^\s*(?:经历|技能|项目|实践|实习|experience|projects?|skills|employment|work history)\s*[:：\s]|"
    r"^\s*(?:我|曾|曾经|本人)?(?:负责|使用|熟练|掌握|熟悉|精通|会|运用|开发|编写|搭建|独立|完成|通过|维护|制作)|"
    r"实际使用|使用了|做过|实操|有过|参与了|曾用|曾在|曾使用|已熟悉|"
    r"^(?:i )?(?:built|developed|used|created|implemented|proficient|skilled)\b"
)
_DOUBT = re.compile(
    r"不会|不能|不熟|不懂|不具备|不掌握|未掌握|未学|未用|未做|未参与|未接触|未曾|未使用|尚未|"
    r"不曾|从未|没(?:有)?(?:学|用|做|接触|掌握|参与|使用|实际|相关)|没有|暂无|无(?:相关|任何|实际|实操)?经验|"
    r"未实际|未独立|未实践|未具备|未实操|未负责|不擅长|不精通|未熟悉|没接触|没经验|未有|还没|"
    r"只(?:了解|学过)|仅了解|仅学过|学习中|在学(?!校|院|期)|学习阶段|正在学|自学中|在自学|正学习|正自学|计划学习|计划学|计划考|准备学习|想学|希望|拟学|"
    r"打算|感兴趣|有意向|求职意向|应聘|想从事|想转|想做|想成为|目标岗位|期望|要求熟练|必须掌握|"
    r"\b(?:no|not|never|without|lack|learning|studying|plan to|want to|hope to|interested in|seeking|aspiring|looking for|beginner|haven't|don't|can't)\b"
)
_CLAUSE = re.compile(
    r"[,，。；;！!?？]|(?<=\.)\s+|但是|不过|但|然而|\b(?:but|however)\b", re.IGNORECASE
)


def _cv_lines(text):
    block = False
    for number, line in enumerate(text.splitlines(), 1):
        s = _norm(line.strip())
        if not s:
            continue
        if _EXCLUDED.search(s):
            # A one-line goal must not swallow the next independent experience.
            block = bool(
                re.search(r"要求|岗位描述|职位描述|job description|\bjd\b|[:：]$", s)
            )
            continue
        if _POS.search(s) or re.search(r"^(?:相关经验|只接受城市|最低固定月薪)\s*:", s):
            block = False
        if not block:
            yield number, line


def evidence_lines(text):
    """Keep line numbers from the original CV, including blank lines."""
    for number, line in _cv_lines(text):
        suppress = False
        for clause in _CLAUSE.split(line):
            s = _norm(clause.strip())
            if _POS.search(s):
                suppress = False
            if _DOUBT.search(s) or re.search(
                r"^无\s*[\da-z\u4e00-\u9fff]|(?:经验|技能)\s*[:：]?\s*无$", s
            ):
                suppress = True
            if s and not suppress:
                yield number, clause


def _one(values):
    vals = set(values)
    return next(iter(vals)) if len(vals) == 1 else None


def _city(s, cv):
    pref = (
        r"(?:只|仅)(?:能|愿意|接受|考虑|限)(?:在|工作地点|工作地|城市)?|可接受城市|限定城市|"
        r"(?:accepted|allowed|only|acceptable) cit(?:y|ies)|(?:can )?only work in"
        if cv
        else r"工作地点|工作城市|工作地|办公地点|上班地点|工作区域|(?:work )?location|place of work|city"
    )
    names = {
        "guangzhou": "广州",
        "shenzhen": "深圳",
        "hong kong": "香港",
        "shanghai": "上海",
        "beijing": "北京",
        "dongguan": "东莞",
        "foshan": "佛山",
        "zhuhai": "珠海",
        "hangzhou": "杭州",
        "macau": "澳门",
    }
    choices = []
    for m in re.finditer(r"(?:" + pref + r")\s*[:为]?\s*([^\n,。;:.]{1,48})", s):
        value = re.sub(r"(?:办公|工作|上班|的岗位|市)$", "", m[1].strip())
        if re.search(
            "班|工资|薪|待|未|不限|面议|协商|远程|不确定|另议|可选|不详|灵活|暂|全国|tbd|unknown|flexible|remote|negotiable",
            value,
        ):
            continue
        cities = []
        for city in re.split(r"、|或|/|和|\bor\b", value):
            c = city.strip().removesuffix("市")
            if re.fullmatch("[\u4e00-\u9fff]{2,8}|[a-z ]{2,25}", c):
                cities.append(names.get(c, c))
        if cities:
            choices.append(tuple(sorted(set(cities))))
    return _one(choices)


def _pay(s, cv):
    field = (
        r"(?:最低(?:可接受)?|保底|至少)(?:税前)?(?:固定)?(?:月薪|月工资|月收入|底薪)|"
        r"(?:固定)?月薪(?:不得低于|不低于|下限|最低|至少)|minimum (?:fixed )?monthly (?:salary|pay)"
        if cv
        else r"(?:固定)?月薪|每月固定工资|月固定工资|每月固定薪金|底薪|(?:fixed )?monthly (?:salary|pay)"
    )
    out = []
    for m in re.finditer(
        r"(?:" + field + r")\s*[:为是]?\s*(?:税前)?\s*"
        r"(港币|hkd|hk\$|cny|rmb|人民币|¥)?\s*"
        r"(\d{1,3}(?:,\d{3})+|\d{1,7})(?:\.(\d{1,4}))?\s*([万k])?\s*(港元|元|hkd|cny)?",
        s,
    ):
        tail = s[m.end() : m.end() + 12]
        if re.match(
            r"[\d.~\-–至到起约]|以上|以下|左右|含(?:绩效|奖金)|\(含", tail.strip()
        ):
            continue
        n = (
            Decimal(m[2].replace(",", "") + "." + (m[3] or "0"))
            * {"万": 10000, "k": 1000, None: 1}[m[4]]
        )
        if n <= 1_000_000:
            cur = m[1] or m[5]
            out.append(
                (
                    n,
                    "HKD"
                    if cur in ("hkd", "港币", "港元", "hk$")
                    else "CNY"
                    if cur and cur != "元"
                    else "",
                )
            )
    return _one(out)


def _experience(s, cv):
    key = (
        r"(?:相关|工作|从业|专业)经验(?:年限)?|经验年限|工龄|(?:relevant |work )?experience"
        if cv
        else r"最低(?:相关|工作)?经验(?:年限)?|相关经验|工作经验|经验(?:要求|年限)|(?:minimum |required )?(?:relevant )?experience"
    )
    out = []
    if re.search(
        r"经验(?:要求)?[: ]*(?:不限|无要求)|不限经验|无经验要求|no experience required",
        s,
    ):
        out.append(Decimal(0))
    for m in re.finditer(
        r"(?:(?:" + key + r")\s*[:为]?\s*(?:至少|满|不低于|minimum|at least)?\s*"
        r"(\d{1,2}(?:\.\d{1,2})?|[一二两三四五六七八九十])\+?\s*(?:年|years?|yrs?)|"
        r"(?<![\d.])(\d{1,2}(?:\.\d{1,2})?)\+?\s*(?:年(?:以上)?(?:相关|工作|从业)?经验|years? (?:of )?(?:relevant )?experience))",
        s,
    ):
        num = m[1] or m[2]
        out.append(
            Decimal(
                "零一二三四五六七八九十".index(num.replace("两", "二"))
                if not num[0].isdigit()
                else num
            )
        )
    return _one(out)


def _night(s, cv):
    out = []
    for line in re.split("[,。;\n]", s):
        if re.search(
            r"(?:不(?:能|可|愿意)?(?:上|接受|安排|值|做|需要)?|无须?|无需|只上白班|免)\s*夜班|"
            r"(?:夜班|通宵班)[: ]*(?:不接受|不可|否|无)|(?:只接受|仅限)?白班(?!.*夜班)|日班(?!.*夜班)|"
            r"\b(?:no|cannot work|unavailable for|do not accept) night shifts?|\bday shifts?\b(?!.*night)|"
            r"night shifts?\s*:\s*no\b",
            line,
        ):
            out.append(False)
        elif not re.search(
            r"待定|待确|可能|可选|optional|tbd|是否|面议|未定|另议", line
        ):
            if cv:
                if re.search(
                    r"(?:可(?:以)?(?:上|接)?|能|愿意|接受|可接受|可值)\s*夜班|夜班[: ]*(?:可|接受|是)|"
                    r"(?:available for|accept|can work|willing to work) night shifts?|night shifts?\s*:\s*yes\b",
                    line,
                ):
                    out.append(True)
            elif re.search(r"夜班|通宵班|\bnight shifts?", line):
                out.append(True)
    return _one(out)


def _facts(text, cv=False):
    s = _norm(text)
    return {
        "city": _city(s, cv),
        "salary": _pay(s, cv),
        "night": _night(s, cv),
        "experience": _experience(s, cv),
    }


def _check(k, a, b):
    if a is None or b is None:
        return "unknown"
    if k == "city":
        if set(b) <= set(a):
            return "pass"
        if set(a) & set(b) or any(
            x.startswith(y) or y.startswith(x) for x in a for y in b
        ):
            return "unknown"
        ok = False
    elif k == "salary":
        if a[1] and b[1] and a[1] != b[1]:
            return "unknown"
        ok = b[0] >= a[0]
    elif k == "night":
        ok = a or not b
    else:
        ok = a >= b
    return "pass" if ok else "fail"


def _skills(text):
    labels = r"必[备備]技能|必[须須]具[备備]|必[须須]掌握|技能要求|必要技能|核心技能|[职職]位技能|required skills?|must[- ]haves?|skills required"
    found = []
    for m in re.finditer(
        r"(?:" + labels + r")\s*[:：]?\s*([^\n;；。]+)", text, re.IGNORECASE
    ):
        v = re.split(
            r"加分项|加分項|优先考虑|優先考慮|preferred|nice to have",
            m[1],
            flags=re.IGNORECASE,
        )[0]
        for word in re.split(r"[,，、/|]|和|及|与|與|\band\b", v, flags=re.IGNORECASE):
            w = re.sub(
                r"^(?:熟练|熟練|熟悉|掌握|精通|使用|具备|具備|能使用|proficient in)\s*",
                "",
                word.strip(),
                flags=re.IGNORECASE,
            )
            w = " ".join(w.strip(" .。*·-").split())
            if not w or _norm(w) in {
                "待定",
                "未写",
                "待确认",
                "面议",
                "不限",
                "无",
                "tbd",
                "none",
                "unknown",
            }:
                continue
            if (
                len(w) <= 38
                and re.fullmatch(r"[\w +#.&-]+", w)
                and not re.search(r"\d{6,}", w)
                and _norm(w) not in {_norm(x) for x in found}
            ):
                found.append(w)
                if len(found) > 32:
                    raise ValueError("skills")
    return found


def _pattern(name):
    word = _norm(name)
    left = r"(?<![a-z0-9_])" if word[0].isascii() else ""
    right = r"(?![a-z0-9_+#])" if word[-1].isascii() else ""
    return re.compile(left + re.escape(word).replace(r"\ ", r"\s+") + right)


ASK = {
    "city": (
        "合同写明的常驻城市是哪里，是否需要异地轮岗？",
        "合約列明的常駐城市在哪裏，須否異地輪崗？",
        "What is the contractual work city? Are rotations required?",
    ),
    "salary": (
        "不含奖金和补贴的固定月薪是多少，按什么币种结算？",
        "不含花紅及津貼的固定月薪是多少，以哪種貨幣支付？",
        "What is the fixed monthly pay and currency, excluding bonuses and allowances?",
    ),
    "night": (
        "是否必须上夜班，能否固定白班？",
        "是否必須上夜班，可否固定日班？",
        "Are night shifts mandatory? Is a day-only schedule possible?",
    ),
    "experience": (
        "最低相关经验要求是多少，实习是否计入？",
        "相關經驗至少要多少年，實習是否計算在內？",
        "How many years of experience are required? Do internships count?",
    ),
    "skills": (
        "哪些技能是入职前必须具备的？",
        "入職前必須具備哪些技能？",
        "Which skills are required on day one?",
    ),
    "proof": (
        "能否用脱敏项目或现场任务证明这些技能？",
        "可否用已遮蓋私隱的項目或現場測試證明技能？",
        "May I demonstrate these skills with a redacted project or a live task?",
    ),
}


def compare(resume: str, jobs: list[str], *, lang="zh-CN", display=False) -> list[dict]:
    """Return input order, one-based original evidence lines and four independent checks."""
    if (
        not isinstance(resume, str)
        or not resume.strip()
        or len(resume) > 12000
        or not isinstance(jobs, list)
        or not 1 <= len(jobs) <= 3
        or any(not isinstance(j, str) or not j.strip() or len(j) > 6000 for j in jobs)
    ):
        raise ValueError("material")
    idx = {"zh-CN": 0, "zh-HK": 1, "en": 2}[lang]
    facts = _facts("\n".join(row for _, row in _cv_lines(resume)), True)
    evidence = [(n, _norm(row)) for n, row in evidence_lines(resume)]
    results = []
    for letter, job in zip("ABC", jobs):
        target = _facts(job)
        checks = {k: _check(k, v, target[k]) for k, v in facts.items()}
        required = _skills(job)
        matched, missing = {}, []
        for skill in required:
            pattern = _pattern(skill)
            rows = sorted({n for n, row in evidence if pattern.search(row)})
            if rows:
                matched[skill] = rows
            else:
                missing.append(skill)
        ask = [k for k, v in checks.items() if v != "pass"]
        if missing or not required:
            ask.append("proof" if missing else "skills")
        status = (
            "mismatch"
            if "fail" in checks.values()
            else "confirm"
            if ask
            else "priority"
        )
        results.append(
            {
                "id": letter,
                "status": status,
                "required": required,
                "matched": matched,
                "missing": missing,
                "checks": checks,
                "questions": [ASK[k][idx] for k in ask],
                "incomplete": [k for k, v in facts.items() if v is None],
            }
        )
        if display:
            # No CV text, private pay threshold or candidate location goes back.
            pay = target["salary"]
            results[-1]["job_terms"] = {
                "city": " / ".join(target["city"] or ()),
                "salary": (pay[1] + " " + format(pay[0].normalize(), "f")).strip()
                if pay
                else "",
                "night": target["night"],
                "experience": str(target["experience"])
                if target["experience"] is not None
                else "",
            }
            results[-1]["translations"] = [ASK[k] for k in ask]
    return results
