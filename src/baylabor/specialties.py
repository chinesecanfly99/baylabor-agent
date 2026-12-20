"""Small trusted playbooks. Only the router selects a repository-owned skill."""

import re
from functools import lru_cache
from pathlib import Path

NAMES = frozenset(
    {
        "prc-exit",
        "hk-exit",
        "prc-pay",
        "hk-pay",
        "career-fit",
        "offer-review",
        "negotiation",
        "source-review",
        "evidence-map",
        "career-intake",
    }
)


@lru_cache(maxsize=len(NAMES))
def load(name):
    if name not in NAMES:
        raise ValueError("unknown specialty")
    text = (Path(__file__).parent / "skills" / name / "SKILL.md").read_text(
        encoding="utf8"
    )
    heading, body = text.split("\n# ", 1)[1].split("\n", 1)
    if f"\nname: {name}\n" not in text or not 20 < len(body) < 720:
        raise ValueError("invalid playbook")
    return heading.strip(), body.strip()


def choose(m):
    known = m.region in ("PRC", "HK") and m.knowledge.get("reason") != "region"
    kind = m.kind if m.kind != "worker" else m.intent
    topic = m.knowledge.get("topic")
    if kind in ("resume", "offers"):
        return "career-fit"
    if kind == "coach":
        return "negotiation"
    if kind == "sign":
        return "offer-review"
    if known:
        prefix = m.region.lower()
        if kind == "departure" or topic in (
            "dismissal",
            "notice",
            "offset",
            "severance",
        ):
            return prefix + "-exit"
        if kind == "paycheck" or topic in ("overtime", "wages", "bonus"):
            return prefix + "-pay"
    if re.search("证据|證據|仲裁|调停|調停|evidence|chronology", m.msg, re.IGNORECASE):
        return "evidence-map"
    if known and topic:
        return "source-review"
    return "career-intake"


def brief(m):
    name = choose(m)
    title, _ = load(name)
    return {"id": name, "title": title, "version": 1}


def instruction(m):
    key = choose(m)
    return (
        f"\nFocus ({key}), only within permitted actions and the selected jurisdiction: "
        + load(key)[1]
        + "\n"
    )
