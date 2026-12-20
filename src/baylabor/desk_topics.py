"""Closed vocabulary. Do not interpolate case text into public searches."""

TERMS = {
    "dismissal": (
        "解除劳动合同",
        "解除",
        "辞退",
        "裁员",
        "离职",
        "终止",
        "dismissal",
        "dismissed",
        "termination",
    ),
    "notice": (
        "通知期",
        "代通知金",
        "终止合约",
        "解雇",
        "notice period",
        "payment in lieu",
    ),
    "severance": ("遣散费", "长期服务金", "裁员", "severance", "long service"),
    "offset": ("强积金", "对冲", "抵销"),
    "maternity": ("产假", "怀孕"),
    "continuous": ("连续性合约", "工时", "468"),
    "leave": ("年假", "年休假", "假日", "annual leave"),
    "contract": ("劳动合同", "雇佣合约", "雇佣合同", "合约", "试用期"),
    "relationship": ("劳动关系", "用工关系"),
    "social": ("社会保险", "社保"),
    "protected": ("女职工", "孕期", "工伤", "产假"),
    "noncompete": ("竞业限制", "竞业"),
    "wages": ("工资", "欠薪", "报酬", "薪金", "unpaid wages", "unpaid salary"),
    "bonus": ("年终奖", "奖金", "年终酬金", "双薪"),
    "overtime": ("加班", "超時工作", "工作时间", "overtime"),
}

SHARED = {"leave", "contract", "wages", "bonus", "overtime"}
TOPICS = {
    "PRC": SHARED | {"dismissal", "relationship", "social", "protected", "noncompete"},
    "HK": SHARED | {"notice", "severance", "offset", "continuous", "maternity"},
}
