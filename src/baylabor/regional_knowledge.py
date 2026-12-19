"""Local issue classifier and vetted evidence prompts. No network or case storage."""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
CITIES = {"北京": "beijing", "上海": "shanghai", "广州": "guangzhou", "深圳": "shenzhen", "杭州": "hangzhou"}
HOSTS = {
    "PRC": {
        "www.court.gov.cn": "",
        "www.samr.gov.cn": "",
        "www.gov.cn": "",
        "hrss.sz.gov.cn": "深圳",
        "rsj.gz.gov.cn": "广州",
        "rsj.sh.gov.cn": "上海",
        "www.hshfy.sh.cn": "上海",
        "sfj.gz.gov.cn": "广州",
        "www.pazjw.gov.cn": "杭州",
        "rsj.beijing.gov.cn": "北京",
        "www.zjwx.gov.cn": "杭州",
        "www.hangzhou.gov.cn": "杭州",
    },
    "HK": {
        "www.op.labour.gov.hk": "",
        "www.labour.gov.hk": "",
        "www.info.gov.hk": "",
        "www.judiciary.hk": "",
    },
}
TRAD = str.maketrans(
    dict(
        zip(
            "廣內陸勞動雙糧賠離職僱員長務連續資過時齡強積對沖約懷產終酬單發遲簽辭應結無與關係競業補償經濟獎轉崗調證書違單給費規畫習刪減開獲實際議頭裏獨確屬",
            "广内陆劳动双粮赔离职雇员长务连续资过时龄强积对冲约怀产终酬单发迟签辞应结无与关系竞业补偿经济奖转岗调证书违单给费规画习删减开获实际议头里独确属",
            strict=True,
        )
    )
)
LANG = {"zh-CN": 0, "zh-HK": 1, "en": 2}


def today():
    return datetime.now(timezone(timedelta(hours=8))).date()


def places(text, region="UNSET", city=""):
    """Only geography, not pay currency, writing system or legal vocabulary, selects a bank."""
    s = text.translate(TRAD).lower()
    cities = {c for c, en in CITIES.items() if c in s or re.search(r"\b" + en + r"\b", s)}
    if city in CITIES:
        cities.add(city)
    cn = bool(cities or region == "PRC" or re.search(r"内地|大陆|\b(?:prc|mainland china)\b", s))
    hk = bool(region == "HK" or re.search(r"香港|\b(?:hong ?kong|hk)\b", s))
    if (cn and hk) or len(cities) > 1:
        return "conflict", ""
    return ("HK", "") if hk else ("PRC", next(iter(cities), "")) if cn else ("UNSET", "")


def normalize(text):
    s = unicodedata.normalize("NFKC", text).translate(TRAD).lower()
    for c, en in CITIES.items():
        s = s.replace(c, " ").replace(en, " ")
    s = re.sub(
        r"香港|内地|大陆|hong ?kong|mainland china|\bhk\b|我想问|请问|怎么办|公司|雇主|\b(?:employer|what|can|my|the|please|how|should|about)\b",
        " ",
        s,
    )
    return re.sub(r"[^a-z0-9\u3400-\u9fff]+", " ", s).strip()


def features(text):
    result = set(re.findall(r"(?<![a-z\d])(?:468|418|n2|2n)(?![a-z\d])", normalize(text[:2500])))
    for part in re.findall("[a-z]+|[\u3400-\u9fff]+", normalize(text[:2500])):
        if part.isascii():
            if len(part) >= 2:
                result.add(part[:6])
        else:
            for n in (2, 3):
                result.update(part[i : i + n] for i in range(len(part) - n + 1))
    return result - {
        "工作",
        "公司",
        "老板",
        "职工",
        "员工",
        "单位",
        "提出",
        "个月",
        "请问",
        "怎么",
        "我在",
        "给我",
        "自己",
        "今年",
        "and",
        "after",
        "for",
        "with",
        "from",
        "will",
        "when",
        "need",
        "want",
        "pay",
        "of",
        "in",
        "to",
        "or",
        "you",
        "was",
    }


def vector(text, idf):
    vec = {k: idf[k] for k in sorted(features(text)) if k in idf}
    norm = math.sqrt(sum(w * w for w in vec.values())) or 1
    return {k: w / norm for k, w in vec.items()}


def rank(vec, weights):
    return sorted(
        ((sum(v * w.get(k, 0) for k, v in vec.items()), topic) for topic, w in weights.items()), reverse=True
    )


def predict(model, text):
    vec = vector(text, model["idf"])
    scores = rank(vec, model["weights"])
    score, topic = scores[0]
    gap = score - scores[1][0]
    reason = "weak" if score < model["floor"] else "ambiguous" if gap < model["margin"] else "hit"
    return {
        "topic": topic if reason == "hit" else "",
        "score": round(score, 4),
        "gap": round(gap, 4),
        "reason": reason,
    }


def digest(value):
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def valid_card(card, region):
    u = urlsplit(card["url"])
    return (
        region == card["region"]
        and u.scheme == "https"
        and not (u.query or u.fragment or "\\" in u.path)
        and u.netloc in HOSTS[region]
        and HOSTS[region][u.netloc] == card["city"]
        and card["kind"] in ("case", "guide", "law", "news", "award")
        and len(card["checks"]) == 3
        and all(isinstance(s, str) and 4 <= len(s) <= 220 for s in card["checks"])
        and date.fromisoformat(card["checked"]) < date.fromisoformat(card["review_by"])
    )


@lru_cache(maxsize=6)
def _read(path, mtime):
    model = json.loads(path.read_text(encoding="utf8"))
    if model["version"] != digest({k: v for k, v in model.items() if k != "version"})[:16]:
        raise ValueError("invalid version")
    if model["region"] != path.stem or not all(valid_card(c, path.stem) for c in model["cards"]):
        raise ValueError("invalid bank")
    return model


def active(region):
    if region not in HOSTS:
        raise ValueError("unknown bank")
    path = ROOT / "data" / "knowledge" / (region + ".json")
    return _read(path, path.stat().st_mtime_ns)


def related_case(model, text, topic, region, city):
    """Match only editorial questions, never a user's dossier or a held-out item."""
    terms = features(text)
    best = None
    for item in model.get("examples", []):
        if item["topic"] != topic or item["region"] != region or item["city"] not in ("", city):
            continue
        target = urlsplit(item["url"])
        if target.scheme != "https" or HOSTS[region].get(target.netloc) != item["city"]:
            continue
        other = features(item["issue"])
        overlap = len(terms & other)
        if overlap < 4:
            continue
        score = overlap / math.sqrt(len(terms) * len(other))
        if score >= 0.37 and (not best or score > best[0]):
            best = score, item
    return best[1] if best else None


def lookup(model, text, region, city="", as_of=None):
    if region != model["region"] or places(text, region, city) != (region, city):
        return {"reason": "region"}
    result = predict(model, text)
    result.update(version=model["version"], region=region, city=city)
    if not result["topic"]:
        return result
    now = today()
    when = date.fromisoformat(as_of) if as_of else now
    cards = [
        c
        for c in model["cards"]
        if c["region"] == region
        and c["topic"] == result["topic"]
        and (not c["city"] or city == c["city"])
        and valid_card(c, region)
        and date.fromisoformat(c["checked"]) <= now < date.fromisoformat(c["review_by"])
        and date.fromisoformat(c["checked"]) <= when < date.fromisoformat(c["review_by"])
        and (not c.get("pattern") or any(t.lower() in text.lower() for t in c["pattern"]))
    ]
    if not cards:
        return {**result, "reason": "no_source"}
    card = max(cards, key=lambda c: (bool(c["city"]), bool(c.get("pattern")), c["checked"]))
    case = related_case(model, text, result["topic"], region, city)
    if case:
        result["related_case"] = case
    return dict(
        **result,
        source={k: card[k] for k in ("id", "kind", "title", "url", "city", "checked", "review_by")},
        checks=card["checks"],
    )


def describe(result, lang):
    i = LANG[lang]
    label = (
        result["city"]
        or (
            ("香港", "香港", "Hong Kong") if result["region"] == "HK" else ("内地", "內地", "Mainland China")
        )[i]
    )
    if lang == "en":
        label = CITIES.get(label, label).title()
    if lang == "zh-HK":
        label = label.replace("广州", "廣州")
    title = ("资料核对", "資料核對", "Evidence check")[i]
    note = f"{label} · {title}　{result['checks'][i]} 〔{result['source']['title']}〕"
    item = result.get("related_case")
    if item and (
        lang == "zh-CN" and result["region"] == "PRC" or lang == "zh-HK" and result["region"] == "HK"
    ):
        label = "公开案例中的相似问题" if lang == "zh-CN" else "公開個案中的相似問題"
        note += f"　{label}「{item['issue']}」"
    return note


QUESTIONS = {
    "change": (
        "先把原岗位、薪酬和拟调整的条件放在一起核对。公司提出了哪些具体变化，有书面通知吗？",
        "先對照原職位、薪酬及擬調整的條件。公司提出了哪些改動，有書面通知嗎？",
        "Compare the original duties and pay with the proposed terms. What would change, and was it put in writing?",
    ),
    "wages": (
        "哪几个发薪期还没结清，已收到多少？",
        "邊幾個糧期未清，已經收到幾多？",
        "Which pay periods are outstanding and how much have you received?",
    ),
    "overtime": (
        "最近一次加班是什么时间，谁安排的？",
        "最近一次加班在何時，由誰安排？",
        "When was the last extra shift and who requested it?",
    ),
    "relationship": (
        "谁决定你的工作时间和接单价格，可以拒绝派单吗？",
        "誰決定工時和接單價格，可以拒絕派單嗎？",
        "Who sets your hours and rates, and can you refuse assignments?",
    ),
    "contract": (
        "哪天开始上班，实际签过哪些文件？",
        "幾時開始返工，實際簽過哪些文件？",
        "When did work start and what documents did you sign?",
    ),
    "bonus": (
        "关于发放条件，合同或公司制度的原话是什么？",
        "合約或公司規章怎樣列明發放條件？",
        "What do the contract or company rules say about payment conditions?",
    ),
    "noncompete": (
        "限制条款具体写了哪些业务，你实际负责什么？",
        "限制條款涵蓋哪些業務，你實際負責甚麼？",
        "Which activities does the restriction cover and what did you actually do?",
    ),
    "social": (
        "哪些月份的参保记录与工资单对不上？",
        "哪些月份的參保紀錄與工資單不符？",
        "Which months differ between contribution and payroll records?",
    ),
    "protected": (
        "你最想核实的是岗位变化、休假还是这段时间的收入？",
        "你想先核對職位變化、休假還是期間的收入？",
        "Is your concern a change of role, leave or pay during this period?",
    ),
    "maternity": (
        "目前想先确认产假安排、薪酬还是雇主的去留通知？",
        "想先確認產假安排、薪酬還是僱主的去留通知？",
        "Is your priority maternity leave, pay or a termination notice?",
    ),
    "continuous": (
        "涉及哪段时间，每星期实际工作了几小时？",
        "涉及哪段日子，每星期實際返咗幾多個鐘？",
        "Which weeks are involved and how many hours did you work in each?",
    ),
    "leave": (
        "哪一个假期年度，还有多少天没休？",
        "哪一個假期年度，仲有幾多日未放？",
        "Which leave year and how many days remain?",
    ),
    "offset": (
        "什么时候开始受雇，预计或实际何时离职？",
        "幾時開始受僱，預計或實際幾時離職？",
        "When did employment start, and when did it or will it end?",
    ),
}


def intake(hit, lang):
    return QUESTIONS[hit["topic"]][LANG[lang]]
