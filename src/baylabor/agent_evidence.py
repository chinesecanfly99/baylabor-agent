"""Read-only tools for one job. A user's account is labelled separately from a supplied document."""

from __future__ import annotations

import re
from decimal import Decimal

from . import promises, signing

LABEL = re.compile(
    r"(?P<offer>offer(?![a-z])|[录錄]用通知[书書]?|聘書)|(?P<chat>HR(?![a-z])|人事|招聘方|微信)"
    r"|(?P<contract>(?:[劳勞][动動])?合同|合[约約]|contract(?![a-z]))|(?P<listing>招聘[页頁]|job ad)",
    re.IGNORECASE,
)
MONTH = re.compile(
    r"(?<![\d.])(1[2-9]|2[0-4]|十[二三四五六七八九])\s*(?:薪|個?月[工薪][資金资]?|months?['’]?\s*(?:of\s+)?(?:pay|salary))",
    re.IGNORECASE,
)
UNCERTAIN = re.compile(
    r"最高|至多|最多|不保[证證]|不含|[没沒]有|[并並]?非\s*\d+薪|不[是发發]|不固定|约为|左右|待定|可能|"
    r"浮[动動]|酌情|[绩績]效|考核|达标|達標|有[条條]件|[视視].{0,8}[决決]定|不低[于於]|[税稅][后後]|到手|年薪|提成|"
    r"performance|conditional|up to|not guaranteed|at most|net (?:pay|salary)|discretion|subject to|variable|annual salary|"
    r"\d\s*薪?\s*[-–—~至到]\s*\d+\s*薪",
    re.IGNORECASE,
)
EXTRA_PAY = re.compile(
    r"额外|額外|另外|多[发發]|[两兩二三四五六七八九]薪|[奖獎]金|花[紅红]|双薪|雙薪|bonus|extra (?:pay|months?)",
    re.IGNORECASE,
)
TOPICS = {
    **promises.TOPICS,
    **{k: re.compile(p, re.IGNORECASE) for k, p in signing.PATTERNS.items() if k not in promises.TOPICS},
}
PRIORITY = (
    "months",
    "ambiguous",
    "party",
    "basis",
    "condition",
    "absent",
    "range",
    "priority",
    "review",
    "single",
    "same",
)
# The catalogue is queried locally. Never send a document to a search engine.
READINGS = {
    ("PRC", "bonus"): "https://www.court.gov.cn/fabu/xiangqing/364671.html",
    ("PRC", "overtime"): "https://www.court.gov.cn/zixun/xiangqing/319151.html",
    ("HK", "bonus"): "https://www.info.gov.hk/gia/general/202012/11/P2020121100631.htm",
}


def location(text, selected="UNSET"):
    regions = {k for k, p in [("HK", signing.HK), ("PRC", signing.PRC)] if k == selected or p.search(text)}
    return "conflict" if len(regions) > 1 else next(iter(regions), "UNSET")


def shared_rate(text):
    if (
        not text
        or "\n" in text
        or len(text) > 240
        or UNCERTAIN.search(text)
        or signing.FOREIGN_PAY.search(text)
        or not re.search(
            r"都[按是用為为]|均[按为為是]|两边|兩邊|[两兩]份|相同|both|same rate", text, re.IGNORECASE
        )
    ):
        return None
    return promises.money(re.sub(r"月薪(?:都|均)(?:为|為|是|按)?", "月薪", text), False)


def ingest(ctx, message, file_text, file_name, vault):
    """Only explicit source labels can replace a source. Unlabelled replies fill the requested gap."""
    ctx.docs = {k: vault.sanitize_and_mask(v.strip()) for k, v in ctx.docs.items() if v.strip()}
    reported = set(ctx.reported).intersection(ctx.docs)
    pending = set(ctx.pending_sources).intersection(ctx.docs)
    captures = {}
    shared = bool(ctx.docs and shared_rate(message) and not file_text and not MONTH.search(message))
    if shared:
        ctx.common_pay = message
    matches = [] if shared else list(LABEL.finditer(message))
    # A short answer supplies attribution only. Never treat it as fresh document text.
    if ctx.pending_pay and ctx.pending_pay != "…" and not file_text and len(matches) == 1:
        label = matches[0]
        if re.fullmatch(
            r"(?:是|来自|來自|出自|from|the|it was|it’s|it's)?\s*",
            message[: label.start()].strip(),
            re.IGNORECASE,
        ) and re.fullmatch(
            r"(?:(?:[说說話写寫提]|承[诺諾]|[补補]充|讲|講|回[覆复]|聊天|[邮郵]件|[里裡中]){0,3}(?:的|嘅)?|said|chat|message)?[。.！!]*",
            message[label.end() :].strip(),
            re.IGNORECASE,
        ):
            captures[label.lastgroup] = [ctx.pending_pay]
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(message)
        value = message[match.end() : end].strip(" \t\n,，。:：;；")
        if not (
            MONTH.search(value)
            or EXTRA_PAY.search(value)
            and UNCERTAIN.search(value)
            or any(p.search(value) for p in TOPICS.values())
            or re.search(r"^(?:写着|写明|寫明|[：:]|[说話說]|says?|states?)", value, re.IGNORECASE)
            and len(value) >= 5
        ):
            continue
        captures.setdefault(match.lastgroup, []).append(message[match.start() : end].strip(" \t\n,，;；"))
    # A correction without a source can invalidate an estimate but cannot change a document.
    if (
        ctx.docs
        and "contract" in ctx.docs
        and not matches
        and not shared
        and not file_text
        and (
            (EXTRA_PAY.search(message) or MONTH.search(message))
            and UNCERTAIN.search(message)
            or re.search("更正|应[为為]|改[为成為]|其[实實]|correct|actually", message, re.IGNORECASE)
            and (MONTH.search(message) or promises.money(message, False))
        )
    ):
        ctx.pending_pay = message if len(message) <= 480 else "…"
    if any(
        MONTH.search(v) or (EXTRA_PAY.search(v) and UNCERTAIN.search(v)) or promises.money(v, False)
        for parts in captures.values()
        for v in parts
    ):
        ctx.pending_pay = ""
    for k, parts in captures.items():
        addition = "\n".join(parts)
        if (
            k not in ctx.docs
            or k in reported
            or re.search("更正|改[成为為]|纠正|修正|correct|replace", message, re.IGNORECASE)
        ):
            pending.discard(k)
            old = ctx.docs.get(k, "")
            if (
                old
                and MONTH.search(old)
                and not MONTH.search(addition)
                and promises.money(addition, False)
                and not promises.money(old, False)
            ):
                addition = old + "\n" + addition
            if (
                old
                and MONTH.search(old)
                and not MONTH.search(addition)
                and (UNCERTAIN.search(addition) or k == "chat" and not promises.money(addition, False))
            ):
                addition = old + "\n" + addition
            ctx.docs[k] = addition
            ctx.common_pay = ""
            reported.add(k)
        elif addition not in ctx.docs[k] and (
            UNCERTAIN.search(addition) or MONTH.search(addition) or promises.money(addition, False)
        ):
            # A new oral account does not silently supersede a submitted document.
            pending.add(k)
    if file_text:
        label = LABEL.search(file_name or "")
        content = LABEL.search(file_text[:140])
        key = (
            label.lastgroup
            if label
            else content.lastgroup
            if content
            else matches[0].lastgroup
            if len(matches) == 1
            else "contract"
        )
        if MONTH.search(file_text) or EXTRA_PAY.search(file_text) and UNCERTAIN.search(file_text):
            ctx.pending_pay = ""
        ctx.docs[key] = vault.sanitize_and_mask(file_text.strip())
        reported.discard(key)
        pending.discard(key)
        ctx.common_pay = ""
    elif (
        not shared
        and not captures
        and not matches
        and (MONTH.search(message) or any(p.search(message) for p in TOPICS.values()))
        and "contract" not in ctx.docs
        and (ctx.docs or re.search(r"甲方|乙方|僱主|本公司|employee|雇主|不得", message, re.IGNORECASE))
    ):
        ctx.docs["contract"] = message
        reported.add("contract")
    ctx.reported = sorted(reported)
    ctx.pending_sources = sorted(pending)
    if re.search(
        r"先不算|不要算|不用算|[别別]算|不[谈談]钱|no (?:math|calculation)|don.t calculate",
        message,
        re.IGNORECASE,
    ):
        ctx.no_money = True
    elif re.search("算算|算一下|[计計]算|calculate", message, re.IGNORECASE):
        ctx.no_money = False
    if re.search(r"简短|簡短|一句|\bbrief(?:ly)?\b(?!\s*me)|short", message, re.IGNORECASE) and not re.search(
        "meeting brief|negotiation brief", message, re.IGNORECASE
    ):
        ctx.short = True
    elif re.search("详细|詳細|detail", message, re.IGNORECASE):
        ctx.short = False
    preference = re.search(
        r"(?:只[看想查]|先看|最[关關]心|在意|重点|重點|优先|優先|focus on|priority|care about)(.{1,28})",
        message,
        re.IGNORECASE,
    )
    if preference:
        ctx.focus = next((k for k, pat in promises.TOPICS.items() if pat.search(preference[1])), ctx.focus)
    here = location(message)
    if here in ("PRC", "HK"):
        ctx.region = here
    return location("\n".join([message, ctx.common_pay, *ctx.docs.values()]), ctx.region)


def terms(docs):
    counts, refs = {}, []
    for key in promises.ORDER:
        found = set()
        for n, row in promises.lines(docs.get(key, "")):
            for m in MONTH.finditer(row):
                value = int(m[1]) if m[1].isdigit() else 12 + "二三四五六七八九".index(m[1][1])
                found.add(value)
                if len(found) <= 3 and not any(x["source"] == key and x["months"] == value for x in refs):
                    refs.append(
                        {
                            "source": key,
                            "line": n,
                            "quote": row[max(0, m.start() - 32) : m.end() + 48],
                            "months": value,
                        }
                    )
        if found:
            counts[key] = sorted(found)
    return counts, refs


def verify_refs(docs, refs):
    for ref in refs:
        rows = docs[ref["source"]].splitlines()
        n, quote = ref["line"], ref["quote"].strip("…")
        if not quote or not 1 <= n <= len(rows) or quote not in rows[n - 1]:
            raise ValueError("unverified excerpt")


def inspect(ctx, region, tool):
    docs = ctx.docs
    if tool == "compare" and len(set(docs.values())) == len(docs) and min(map(len, docs.values())) >= 4:
        data = promises.Compare(
            docs=docs,
            region=region if region != "conflict" else "UNSET",
            focus=None if ctx.focus == "auto" else ctx.focus,
        )
        rows = promises.compare(data, include_cash=False)["items"]
    elif tool == "clauses":
        result = signing.scan(docs["contract"], region)
        rows = [
            {
                "topic": x["topic"],
                "state": "priority" if x["priority"] else "single",
                "refs": [{"source": "contract", "line": x["line"], "quote": x["quote"]}],
            }
            for x in result["items"]
        ]
    else:
        rows = []
    # Independent local reader for short snippets and as recovery if either specialist fails.
    if tool == "extract" or not rows or tool == "clauses":
        have = {r["topic"] for r in rows}
        for topic, pattern in TOPICS.items():
            if topic in have:
                continue
            refs = []
            for k, doc in docs.items():
                if tool == "clauses" and k != "contract":
                    continue
                for n, row in promises.lines(doc):
                    m = pattern.search(row)
                    if m:
                        refs.append(
                            {"source": k, "line": n, "quote": row[max(0, m.start() - 36) : m.end() + 80]}
                        )
                        break
            if refs:
                rows.append({"topic": topic, "state": "review" if len(refs) > 1 else "single", "refs": refs})
    counts, refs = terms(docs)
    if refs and (tool != "clauses" or len(docs) == 1):
        distinct = {v for values in counts.values() for v in values}
        qualifiers = pay_conditions(docs)
        if (
            qualifiers
            or len(distinct) > 1
            or not any(r["topic"] == "bonus" for r in rows)
            or any(r["topic"] == "bonus" and r["state"] == "absent" for r in rows)
        ):
            ambiguous = bool(qualifiers) or any(len(v) > 1 for v in counts.values())
            for q in qualifiers:
                if not any(
                    r["source"] == q["source"] and r["line"] == q["line"] and UNCERTAIN.search(r["quote"])
                    for r in refs
                ):
                    refs.append(q)
            state = (
                "ambiguous"
                if ambiguous
                else "months"
                if len(distinct) > 1
                else ("absent" if "contract" in docs and "contract" not in counts else "review")
            )
            rows = [r for r in rows if r["topic"] != "bonus"] + [
                {"topic": "bonus", "state": state, "refs": refs}
            ]
    for row in rows:
        verify_refs(docs, row["refs"])
    return rows


def rank(items, focus):
    return sorted(items, key=lambda x: (x["topic"] != focus, PRIORITY.index(x["state"])))


def pay_conditions(docs):
    refs = []
    for k, doc in docs.items():
        if not (MONTH.search(doc) or EXTRA_PAY.search(doc) or TOPICS["bonus"].search(doc)):
            continue
        for n, row in promises.lines(doc):
            match = UNCERTAIN.search(row)
            if match:
                refs.append(
                    {"source": k, "line": n, "quote": row[max(0, match.start() - 40) : match.end() + 70]}
                )
                break
    return refs


def uncertain_months(docs):
    return bool(pay_conditions(docs))


def inputs(docs, region, common_pay=""):
    counts, refs = terms(docs)
    key = "offer" if "offer" in counts else "chat"
    if region not in ("PRC", "HK") or key not in counts or "contract" not in counts:
        return None
    pair = (key, "contract")
    if uncertain_months(docs) or any(
        len(counts[k]) != 1
        or signing.mismatched_currency(docs[k], region)
        for k in pair
    ):
        return None
    rates = [promises.money(docs[k], False) for k in pair]
    citations = [r for r in refs if r["source"] in pair]
    if common_pay and signing.mismatched_currency(common_pay, region):
        return None
    common = shared_rate(common_pay)
    if common and (
        any(r is not None and r != common for r in rates)
        or (region == "HK" and re.search("[￥¥]", common_pay))
    ):
        return None
    if not all(rates):
        # Require explicit confirmation of a common basis, never infer the missing rate.
        if not common or any(
            not r and re.search(r"月薪|底薪|基本工[资資]|monthly|salary", docs[k], re.IGNORECASE)
            for k, r in zip(pair, rates)
        ):
            return None
        citations.append({"source": "statement", "line": 1, "quote": common_pay})
        docs = {**docs, "statement": common_pay}
    for k, amount in zip(pair, rates):
        if amount is None:
            continue
        for n, row in promises.lines(docs[k]):
            if promises.money(row, False) == amount:
                if len(row) > 240:
                    return None
                citations.append({"source": k, "line": n, "quote": row})
                break
        else:
            return None
    verify_refs(docs, citations)
    return key, rates[0] or common, counts[key][0], rates[1] or common, counts["contract"][0], citations


def calculate(basis, region):
    source, a, n, b, m, refs = basis
    return {
        "source": source,
        "currency": "HKD" if region == "HK" else "CNY",
        "monthly": str(a),
        "months": n,
        "base": str(b),
        "contract_months": m,
        "target": str(a * n),
        "fixed": str(b * m),
        "gap": str(a * n - b * m),
        "refs": refs,
    }


def review_math(result, docs, region, common_pay=""):
    # Re-read the documents and recompute independently of the tool result.
    basis = inputs(docs, region, common_pay)
    if not basis:
        return False
    key, a, n, b, m, refs = basis
    target, fixed = Decimal(result["target"]), Decimal(result["fixed"])
    return (
        result["refs"] == refs
        and result["source"] == key
        and result["currency"] == ("HKD" if region == "HK" else "CNY")
        and (Decimal(result["monthly"]), result["months"], Decimal(result["base"]), result["contract_months"])
        == (a, n, b, m)
        and target == a * n
        and fixed == b * m
        and Decimal(result["gap"]) == target - fixed
    )


def lookup(region, topic):
    url = READINGS.get((region, topic))
    return {"region": region, "topic": topic, "url": url} if url else None
