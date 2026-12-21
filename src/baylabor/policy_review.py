"""Identify the local ruleset and a human review task. No effective-date inference."""

from datetime import date

from . import policy_editions, policy_registry

CITIES = {
    "深圳": "shenzhen",
    "广州": "guangzhou",
    "上海": "shanghai",
    "北京": "beijing",
    "杭州": "hangzhou",
}
MESSAGES = {
    "unavailable": (
        "版本资料不完整，请直接核对官方原文",
        "版本資料不完整，請直接核對官方原文",
        "Version metadata unavailable. Check official originals.",
    ),
    "expired": (
        "资料库已到复审期，请先复核来源",
        "資料庫已過覆核期，請先核對來源",
        "Registry review overdue. Recheck official sources.",
    ),
    "missing": (
        "补充事件日期，核对当时的规定",
        "補充事件日期，核對當時的規定",
        "Add the event date to check the applicable version.",
    ),
    "earlier": (
        "事件早于本地复核日，需核对历史版本",
        "事件早於本地覆核日，需核對歷史版本",
        "Event predates the local review. Check historical versions.",
    ),
    "later": (
        "事件晚于本地复核日，需查后续修订",
        "事件晚於本地覆核日，需查後續修訂",
        "Event follows the local review. Check later amendments.",
    ),
    "future": (
        "未来日期，请在事件发生时再次核实",
        "未來日期，請在事件發生時再次核實",
        "Future event. Check again when it occurs.",
    ),
    "same": (
        "请按事件日期和适用条件核对原文",
        "請按事件日期和適用條件核對原文",
        "Check the original text, date and conditions.",
    ),
}


def check(p, branches, today):
    idx = ("zh-CN", "zh-HK", "en").index(p.lang)

    def tr(*words):
        return words[idx]

    on = date.fromisoformat(p.event_date) if p.event_date else None
    rule_topics = sum(branch["audit"]["rules"] > 0 for branch in branches)
    total = len(p.topics)
    lines = [
        tr("事件日期", "事件日期", "Event date") + " · " + (p.event_date or "—"),
        tr(
            "法规或指引正文命中的主题",
            "法規或指引正文命中的主題",
            "Topics with a law or guide text match",
        )
        + f" · {rule_topics}/{total}",
    ]
    version = ""
    try:
        city = CITIES[p.city] if p.city else None
        meta = policy_registry.check_policy_freshness(p.region, city, today=today)
        reviewed = date.fromisoformat(meta["verified_at"])
        due = date.fromisoformat(meta["expires_at"])
        if (
            meta["jurisdiction"] != p.region
            or not meta["policy_version"]
            or due < reviewed
            or reviewed > today
        ):
            raise ValueError("inconsistent metadata")
        if city and not meta["policy_version"].startswith(f"PRC-{city.upper()}-"):
            raise ValueError("missing regional file")
        version = meta["policy_version"]
        lines += [
            tr("本地资料版本", "本地資料版本", "Local registry") + " · " + version,
            tr("记录复核日", "紀錄覆核日", "Registry review") + f" · {reviewed}",
            tr("计划复审", "預定覆核", "Review due") + f" · {due}",
        ]
    except (ValueError, TypeError, KeyError, OSError, AttributeError):
        state = "unavailable"
    else:
        state = (
            "expired"
            if today > due
            else "missing"
            if not on
            else "future"
            if on > today
            else "earlier"
            if on < reviewed
            else "later"
            if on > reviewed
            else "same"
        )
    lines.append(
        tr(
            "复核日和复审日仅用于维护资料库。法规生效日期及适用条件须查原文。",
            "覆核日只供維護資料庫。法規生效日期及適用條件須查原文。",
            "Registry dates track maintenance only. Verify effective dates and applicability in the original text.",
        )
    )
    comparisons, links = (
        policy_editions.compare(p, today, tr)
        if state not in ("expired", "unavailable")
        else ([], [])
    )
    lines.extend(comparisons)
    return {
        "links": links,
        "comparisons": comparisons,
        "state": state,
        "version": version,
        "manual": True,
        "rule_topics": rule_topics,
        "total": total,
        "label": MESSAGES[state][idx],
        "lines": lines,
    }
