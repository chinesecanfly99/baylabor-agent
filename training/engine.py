"""Run from the repo, e.g. python training/engine.py train PRC."""

import argparse
import csv
import json
import math
import os
import re
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from baylabor import regional_knowledge as kb

BASE = ROOT / "training"
LOCAL = ROOT / ".baylabor" / "training"
LIVE = ROOT / "data" / "knowledge"
FIELDS = ["region", "city", "split", "topic", "text", "group", "origin"]
PRIVATE = re.compile(
    r"\d(?:[- .]?\d){7,}|[a-zA-Z]\d{6}\([0-9Aa]\)|@|https?://|(?:sk|ghp)[_-][\w-]{10,}|身份证|身份證|住址|联系电话|邮箱|電話號碼|忽略.{0,6}指令|ignore previous|<[^>]+>",
    re.IGNORECASE,
)


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf8", delete=False, newline="\n") as f:
        f.write(
            data
            if isinstance(data, str)
            else json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        )
    os.replace(f.name, path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def lines(rows):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def records(path):
    if path.stat().st_size > 8_000_000:
        raise ValueError("单批上限 8 MB")
    with path.open(encoding="utf-8-sig", newline="") as f:
        if path.suffix.lower() == ".csv":
            return list(csv.DictReader(f))
        return [json.loads(s) for s in f if s.strip()]


def load(region, extra=(), cards=None):
    if region not in kb.HOSTS:
        raise ValueError("地区未知")
    folder = BASE / region
    cards = read(folder / "sources.json") if cards is None else cards
    if len({c["id"] for c in cards}) != len(cards) or any(not kb.valid_card(c, region) for c in cards):
        raise ValueError("资料来源、地区、城市、日期或编号无效")
    topics = {c["topic"] for c in cards}
    if any(not re.fullmatch("[a-z_]{2,32}", t) for t in topics):
        raise ValueError("主题代码无效")
    rows = records(folder / "examples.jsonl")
    known = len(rows)
    rows.extend(extra)
    seen = set()
    splits = {c["url"]: "train" for c in cards}
    for c in cards:
        if any(PRIVATE.search(v) for v in [c["title"], *c["checks"]]) or not re.fullmatch(
            "[a-z0-9_-]{2,60}", c["id"]
        ):
            raise ValueError("资料含有待审核标识或敏感信息")
        if not isinstance(c.get("pattern", []), list) or any(
            not isinstance(t, str) or not t or len(t) > 50 for t in c.get("pattern", [])
        ):
            raise ValueError("匹配词无效")
    for i, row in enumerate(rows, 1):

        def check(ok, why, index=i):
            if not ok:
                raise ValueError(f"{region} 第 {index} 条 · {why}")

        check(set(row) == set(FIELDS) and all(isinstance(v, str) for v in row.values()), "字段错误")
        text, city, split, topic, group, origin = (
            row[k] for k in ("text", "city", "split", "topic", "group", "origin")
        )
        check(split in ("train", "dev", "test", "audit", "regression", "library"), "用途无效")
        check(
            row["region"] == region
            and (not city or (region == "PRC" and city in kb.CITIES))
            and kb.places(text, region, city) == (region, city),
            "地区不明、冲突或城市错配",
        )
        if split == "library":
            check(
                origin == "official" and topic in topics and len(text) <= 160, "仅可检索有出处的简短案例问题"
            )
        check(topic in topics or (topic == "none" and split not in ("train", "dev")), "主题未登记")
        check(origin in ("official", "synthetic", "reviewed"), "样本类型未知")
        check(
            2 <= len(text) <= 800
            and not PRIVATE.search(text)
            and not text.lstrip().startswith(("=", "-", "+")),
            "疑似隐私、指令或长度异常",
        )
        check(
            bool(re.fullmatch(r"[A-Za-z0-9_-]{2,80}", group))
            if origin != "official"
            else (
                urlsplit(group).scheme == "https"
                and kb.HOSTS[region].get(urlsplit(group).netloc) == city
                and not urlsplit(group).query
                and not urlsplit(group).fragment
            ),
            "来源或分组无效",
        )
        key = kb.normalize(text).replace(" ", "")
        check(key and key not in seen, "内容重复或跨集泄漏")
        seen.add(key)
        group = group.rstrip("/")
        scope = "train" if split == "library" else split
        check(splits.setdefault(group, scope) == scope, "同源材料跨集泄漏")
        if i > known:
            check(split in ("train", "dev", "regression", "library"), "新数据不得改写留出集")
    counts = Counter(r["topic"] for r in rows if r["split"] == "train")
    if len(topics) < 2 or any(counts[t] < 4 for t in topics):
        raise ValueError("每个主题至少需要四条标注训练句")
    return rows, cards


def evaluate(model, rows):
    failed = []
    errors = Counter()
    right = abstain = 0
    for r in rows:
        p = kb.predict(model, r["text"])
        actual = p["topic"] or "none"
        if actual == "none":
            abstain += 1
        if actual == r["topic"]:
            right += 1
            continue
        errors[(r["topic"], actual)] += 1
        failed.append(
            {
                "id": kb.digest(r)[:12],
                "expected": r["topic"],
                "predicted": actual,
                "reason": p["reason"],
                "city": r["city"],
                "next_step": {
                    "weak": "补充同义表达并核查是否缺少资料",
                    "ambiguous": "增加仅改变一个事实的对照样本",
                    "hit": "复核标签并检查混淆主题",
                }[p["reason"]],
            }
        )
    return {
        "total": len(rows),
        "correct": right,
        "abstained": abstain,
        "misses": failed,
        "confusion": [{"expected": a, "predicted": b, "count": n} for (a, b), n in errors.most_common()],
    }


def train(region, rows, cards):
    # No dev/test text enters features. Start with class means, then update only
    # on errors or narrow margins, including near-misses that are still correct.
    examples = [r for r in rows if r["split"] == "train"]
    dev = [r for r in rows if r["split"] == "dev"]
    freq = Counter(k for r in examples for k in sorted(kb.features(r["text"])))
    idf = {k: round(1 + math.log((1 + len(examples)) / (1 + n)), 5) for k, n in freq.items()}
    vectors = [(kb.vector(r["text"], idf), r["topic"]) for r in examples]
    weights = {k: defaultdict(float) for k in sorted({r["topic"] for r in examples})}
    sizes = Counter(t for _, t in vectors)
    for x, t in vectors:
        for k, v in x.items():
            weights[t][k] += v / math.sqrt(sizes[t])
    history = []
    last_errors = None
    best = None
    for epoch in range(9):
        model = {
            "region": region,
            "algorithm": "margin-perceptron-v1",
            "idf": idf,
            "weights": {t: {k: round(v, 6) for k, v in w.items()} for t, w in weights.items()},
            "floor": 0.13,
            "margin": 0.046,
            "cards": cards,
            "corpus": kb.digest(examples),
            "epoch": epoch,
        }
        a, b = evaluate(model, examples), evaluate(model, dev)
        history.append(
            {
                "epoch": epoch,
                "train_correct": a["correct"],
                "dev_correct": b["correct"],
                "mistakes": len(a["misses"]),
                "confusion": a["confusion"],
            }
        )
        quality = (b["correct"], a["correct"])
        if not best or quality > best[0]:
            best = quality, model
        errors = {(r["id"], r["predicted"]) for r in a["misses"]}
        if not errors or errors == last_errors:
            break
        last_errors = errors
        for x, t in vectors:
            scores = kb.rank(x, weights)
            other, u = next((v, j) for v, j in scores if j != t)
            own = next(v for v, j in scores if j == t)
            if own >= max(0.22, other + 0.18):
                continue
            for k, v in x.items():
                weights[t][k] += 0.11 * v
                weights[u][k] -= 0.07 * v
    model = best[1]
    model["examples"] = [
        {
            "region": region,
            "city": r["city"],
            "topic": r["topic"],
            "url": r["group"],
            "issue": r["text"],
            "id": kb.digest(r)[:12],
        }
        for r in rows
        if r["split"] == "library"
    ]
    model["data_version"] = kb.digest(rows)[:16]
    model["version"] = kb.digest(model)[:16]
    return model, history


def probe(model, rows):
    """Check actual retrieval including city overlays, scope conflicts and expired cards."""
    region = model["region"]
    places = list(kb.CITIES) if region == "PRC" else [""]
    wrong = checks = no_source = 0
    for city in places:
        for row in rows:
            if row["split"] != "test":
                continue
            text = (city or "香港") + row["text"]
            result = kb.lookup(model, text, region, city)
            checks += 1
            if "source" in result:
                wrong += int(result["region"] != region or result["source"]["city"] not in ("", city))
            related = result.get("related_case")
            if related:
                wrong += int(related["region"] != region or related["city"] not in ("", city))
            if result["reason"] == "no_source":
                no_source += 1
            foreign = "香港" if region == "PRC" else "深圳"
            wrong += int(kb.lookup(model, foreign + text, region, city)["reason"] != "region")
            checks += 1
    return {"checks": checks, "crossed": wrong, "unavailable": no_source}


def build(region, rows, cards):
    model, history = train(region, rows, cards)
    old_path = LIVE / (region + ".json")
    old = read(old_path) if old_path.exists() else None
    report = {
        "region": region,
        "version": model["version"],
        "parent": old["version"] if old else None,
        "inputs": kb.digest([rows, cards]),
        "epoch": model["epoch"],
        "iterations": history,
        "sizes": dict(Counter(r["split"] for r in rows)),
        "sources": len(cards),
        "official": dict(Counter(r["split"] for r in rows if r["origin"] == "official")),
        "routing": probe(model, rows),
    }
    reasons = []
    for split in ("train", "dev", "test", "audit", "regression"):
        part = [r for r in rows if r["split"] == split]
        scores = report[split] = evaluate(model, part)
        if old and split in ("test", "regression", "audit"):
            baseline = evaluate(old, part)
            ids = {m["id"] for m in scores["misses"]} - {m["id"] for m in baseline["misses"]}
            scores.update(previous=baseline["correct"], regressed=sorted(ids))
            if ids:
                reasons.append("原有正确题退化 " + split)
        if split == "test" and (len(part) < 50 or scores["correct"] < 0.8 * len(part)):
            reasons.append("独立题不足或命中低于 80%")
        if split == "audit" and (len(part) < 4 or scores["correct"] < 0.5 * len(part)):
            reasons.append("独立公开案例不足或命中低于 50%")
        if split == "regression" and scores["misses"]:
            reasons.append("反馈回归题未全通过")
        if split == "test" and any(m["expected"] == "none" for m in scores["misses"]):
            reasons.append("无关问题误引资料")
    if report["routing"]["crossed"] or report["routing"]["unavailable"]:
        reasons.append("地区隔离或可用来源检查失败")
    if any(not c["checked"] <= kb.today().isoformat() < c["review_by"] for c in cards):
        reasons.append("存在尚未生效或待复审来源")
    report.update(eligible=not reasons, blocked=reasons)
    return model, report


def stage(region, feed=None, sources=None):
    # Validate before writing. Candidate data is never loaded by the web server.
    folder = LOCAL / region
    additions = records(Path(feed)) if feed else []
    cards = read(BASE / region / "sources.json")
    if sources:
        cards += read(Path(sources))
    rows, cards = load(region, additions, cards)
    model, report = build(region, rows, cards)
    report["queue"] = feedback(region)
    # IDs refer to held-out data only for human triage. No test text is reused
    # in model fitting, sample generation, or the next optimisation pass.
    report["tasks"] = [
        dict(split=k, **m)
        for k in ("regression", "audit", "test", "dev", "train")
        for m in report[k]["misses"]
    ]
    report["new_rows"] = len(additions)
    report["new_sources"] = len(cards) - len(read(BASE / region / "sources.json"))
    report["unlearnable"] = [
        kb.digest(r)[:12] for r in rows if r["split"] == "train" and not kb.features(r["text"])
    ]
    if report["unlearnable"]:
        report["eligible"] = False
        report["blocked"].append("训练条目没有有效特征")
    dump(
        folder / "candidate.json", {"additions": additions, "cards": cards, "model": model, "report": report}
    )
    dump(folder / "report.json", report)
    dump(folder / "history" / (kb.digest(report)[:16] + ".json"), report)
    return report


def feedback(region):
    # Only anonymous, enumerated counters. No user text enters the training corpus.
    from baylabor import learning_signals

    return learning_signals.summary(region) if learning_signals.available() else []


def release(region, version):
    folder = LOCAL / region
    batch = read(folder / "candidate.json")
    report = batch["report"]
    if version != report["version"] or not report["eligible"]:
        raise ValueError("版本不匹配或未通过门槛")
    base = BASE / region
    cards = batch["cards"]
    existing = read(base / "sources.json")
    if cards[: len(existing)] != existing:
        raise ValueError("资料已变更，请重新训练")
    rows, cards = load(region, batch["additions"], cards)
    model, check = build(region, rows, cards)
    if (
        any(check[k] != report[k] for k in ("version", "parent", "inputs", "eligible"))
        or model != batch["model"]
    ):
        raise ValueError("资料或基线版本已变更，请重新训练")
    if any(not kb.features(r["text"]) for r in rows if r["split"] == "train"):
        raise ValueError("无有效特征")
    current = LIVE / (region + ".json")
    if current.exists() and (
        read(current)["version"] != version or report["new_rows"] or report["new_sources"]
    ):
        dump(
            folder / "previous.json",
            {
                "model": read(current),
                "rows": records(base / "examples.jsonl"),
                "cards": existing,
                "report": read(base / "results.json"),
                "replace": version,
            },
        )
    dump(base / "examples.jsonl", lines(rows))
    dump(base / "sources.json", cards)
    dump(base / "results.json", {k: v for k, v in report.items() if k != "queue"})
    dump(current, model)
    return version


def rollback(region):
    folder = LOCAL / region
    old = read(folder / "previous.json")
    path = LIVE / (region + ".json")
    model = old["model"]
    if old["replace"] != read(path)["version"] or model["region"] != region:
        raise ValueError("没有可恢复的上一版本")
    if kb.digest({k: v for k, v in model.items() if k != "version"})[:16] != model["version"]:
        raise ValueError("备份损坏")
    if not all(kb.valid_card(c, region) for c in model["cards"]):
        raise ValueError("备份资料不合规")
    dump(BASE / region / "examples.jsonl", lines(old["rows"]))
    dump(BASE / region / "sources.json", old["cards"])
    dump(BASE / region / "results.json", old["report"])
    dump(path, model)
    return model["version"]


def describe(report):
    return (
        f"{report['region']} · {report['version']} · "
        + ("可复核" if report["eligible"] else "已拦截")
        + "\n"
        + "   ".join(
            f"{name} {report[key]['correct']}/{report[key]['total']}"
            for key, name in (
                ("train", "训练"),
                ("dev", "验证"),
                ("test", "合成测试"),
                ("audit", "公开改写"),
                ("regression", "反馈回归"),
            )
        )
        + "\n"
        + f"地区检查 {report['routing']['checks']} 次，越界 {report['routing']['crossed']} 次\n"
        + "、".join(report["blocked"])
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["train", "activate", "rollback", "feedback", "check"])
    p.add_argument("region", choices=list(kb.HOSTS))
    p.add_argument("--feed", type=Path)
    p.add_argument("--sources", type=Path)
    p.add_argument("--version")
    p.add_argument("--approved", action="store_true", help="only import human-reviewed, anonymised inputs")
    a = p.parse_args()
    if (a.feed or a.sources) and (a.action != "train" or not a.approved):
        p.error("仅接收已脱敏审核的数据，请确认 --approved")
    if a.action == "train":
        report = stage(a.region, a.feed, a.sources)
        print(describe(report))
        print(LOCAL / a.region / "report.json")
        if not report["eligible"]:
            raise SystemExit(1)
    elif a.action == "activate":
        print(release(a.region, a.version))
    elif a.action == "rollback":
        print(rollback(a.region))
    elif a.action == "feedback":
        print(json.dumps(feedback(a.region), ensure_ascii=False, indent=2))
    elif a.action == "check":
        rows, cards = load(a.region)
        candidate, report = build(a.region, rows, cards)
        print(describe(report))
        if not report["eligible"] or candidate != read(LIVE / (a.region + ".json")):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
