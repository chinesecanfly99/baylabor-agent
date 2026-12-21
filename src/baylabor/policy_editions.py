"""Small reviewed edition index. Never infer a legal change from a news feed."""

# Coverage is deliberately closed. Extending it requires checking primary sources.
CHECKED = "2026-12-21"
PAY = (
    (
        "2022-01-01",
        "2025-02-28",
        2360,
        "22.2",
        "https://www.sz.gov.cn/zfgb/2021/gb1221/content/post_9439379.html",
    ),
    (
        "2025-03-01",
        "2026-08-31",
        2520,
        "23.7",
        "https://www.sz.gov.cn/cn/xxgk/zfxxgj/tzgg/content/post_12014798.html",
    ),
    (
        "2026-09-01",
        CHECKED,
        2700,
        "25.4",
        "https://www.sz.gov.cn/cn/xxgk/zfxxgj/zwdt/content/post_12936470.html",
    ),
)
HK_SOURCE = "https://www.labour.gov.hk/tc/news/EAO2025.htm"


def compare(p, today, tr):
    lines = []
    refs = []
    end = min(today.isoformat(), CHECKED)
    event = p.event_date or ""
    if p.region == "PRC" and p.city == "深圳" and "wages" in p.topics:
        # A date entered for termination must never set the version for all pay months.
        days = sorted({x.period + "-01" for x in p.wages}) or ([event] if event else [])
        if not days:
            return lines, refs
        lines.append(
            tr(
                "深圳最低工资参考 · 全日制每月 / 非全日制每小时，须核实工时和工资构成。未计入差额。",
                "深圳最低工資參考 · 全日制每月 / 非全日制每小時，須核實工時及工資構成。未計入差額。",
                "Shenzhen minimum pay reference · full-time monthly / part-time hourly. Verify hours and pay components. Excluded from calculations.",
            )
        )
        previous = None
        for start, stop, monthly, hourly, url in PAY:
            if start > end:
                break
            applicable = [d for d in days if start <= d <= min(stop, end)]
            value = f"CNY {monthly} / {hourly}"
            name = {
                "2022-01-01": tr(
                    "深圳市政府公报", "深圳市政府公報", "Shenzhen Government Gazette"
                ),
                "2025-03-01": tr(
                    "深圳市政府网站 · 人社局通知",
                    "深圳市政府網站 · 人社局通知",
                    "City portal · HRSS notice",
                ),
                "2026-09-01": tr(
                    "深圳市政府网站 · 转载报道",
                    "深圳市政府網站 · 轉載報道",
                    "City portal · Reprinted news",
                ),
            }[start]
            ref = {"title": name + " · " + start, "url": url}
            if applicable:
                dates = ", ".join(d[:7] if p.wages else d for d in applicable)
                delta = (previous[0] + " → " if previous else "") + value
                lines.append(
                    dates
                    + " · "
                    + tr("生效日", "生效日", "Effective")
                    + " "
                    + start
                    + " · "
                    + delta
                )
                if previous and previous[1] not in refs:
                    refs.append(previous[1])
                refs.append(ref)
                if start == "2026-09-01":
                    refs.append(
                        {
                            "title": tr(
                                "深圳人社局原通知 · 访问可能不稳定",
                                "深圳人社局原通知 · 連線可能不穩定",
                                "Original HRSS notice · Access may vary",
                            ),
                            "url": "https://hrss.sz.gov.cn/gkmlpt/content/12/12954/post_12954870.html",
                        }
                    )
            previous = (value, ref)
        if any(d < PAY[0][0] or d > end for d in days):
            lines.append(
                tr(
                    "有日期超出已核对范围，请查原文。",
                    "有日期超出已核對範圍，請查原文。",
                    "Some dates are outside the verified range. Consult the original.",
                )
            )
    elif p.region == "HK" and "continuous" in p.topics and event:
        # 2025-01-01 is our coverage floor, not the commencement of the old rule.
        if not "2025-01-01" <= event <= end:
            return [
                tr(
                    "日期超出本地条款对照范围。",
                    "日期超出本地條款對照範圍。",
                    "Date outside local clause coverage.",
                )
            ], refs
        lines.append(
            tr(
                "香港连续性合约 · 同一雇主连续受雇至少四周。跨调整日请分段核查，具体权益另有条件。",
                "香港連續性合約 · 同一僱主連續受僱至少四星期。跨修訂日請分段核查，個別權益另有條件。",
                "Hong Kong continuous contract · at least four consecutive weeks with one employer. Check periods separately across the change. Benefits have additional conditions.",
            )
        )
        if event < "2026-01-18":
            lines.append(
                tr(
                    "2026-01-18 前 · 每周至少 18 小时。",
                    "2026-01-18 前 · 每星期至少 18 小時。",
                    "Before 2026-01-18 · at least 18 hours each week.",
                )
            )
        else:
            lines.append(
                tr(
                    "2026-01-18 起 · 每周门槛 18 → 17 小时。某周不足 17 小时时，核查该周和紧接此前三周是否合计至少 68 小时。",
                    "2026-01-18 起 · 每星期門檻 18 → 17 小時。某星期不足 17 小時時，核查該星期與緊接前三星期是否合計至少 68 小時。",
                    "From 2026-01-18 · weekly threshold 18 → 17 hours. For a week below 17, check whether that week and the preceding three total at least 68 hours.",
                )
            )
        refs.append(
            {
                "title": tr(
                    "香港劳工处 · 连续性合约",
                    "香港勞工處 · 連續性合約",
                    "Hong Kong Labour Department · Continuous contracts",
                ),
                "url": HK_SOURCE,
            }
        )
    if lines:
        lines.append(
            tr("条款索引核对至", "條款索引核對至", "Edition index checked through")
            + " "
            + end
        )
    return lines, refs
