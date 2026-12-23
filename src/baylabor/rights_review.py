"""Local source cards for cross-border labour triage. This is a bounded catalogue."""
from __future__ import annotations

from .privacy_vault import EphemeralPrivacyVault

CARDS = (
    ("中华人民共和国涉外民事关系法律适用法", "4", "https://www.hengqin.gov.cn/lab/flfg/fl/content/post_3509542.html",
     "我国法律对涉外民事关系有强制性规定时直接适用该强制性规定。不能仅靠当事人约定排除。"),
    ("中华人民共和国劳动法", "36", "https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/bgt/art/2023/art_d9aa750028b14b99a776cb93726a360d.html",
     "原文规定每日不超过8小时，平均每周不超过44小时。区分该法原文上限和国务院行政法规的具体标准。"),
    ("中华人民共和国涉外民事关系法律适用法", "43", "https://www.jinan.gov.cn/col22236/art/2023/art_22236_4944612.html",
     "在内地冲突规则适用前提下，劳动合同以实际工作地为连接点。已查明工作地难确定才回退到用人单位主营业地。劳务派遣另可选择劳务派出地法。签约、发薪、注册或出差不自动等同于工作地、主营业地或法律上的派遣。"),
    ("中华人民共和国劳动法", "41", "https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/bgt/art/2023/art_d9aa750028b14b99a776cb93726a360d.html",
     "一般延长工时须具备法定协商等条件，通常每天至多1小时，特殊原因且保障健康时每天至多3小时，每月上限36小时。需单独审查法定例外。"),
    ("中华人民共和国劳动法", "44", "https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/bgt/art/2023/art_d9aa750028b14b99a776cb93726a360d.html",
     "标准工时下，延长工作时间、休息日工作且无法安排补休、法定休假日工作的工资最低比例依次为150%、200%、300%。"),
    ("中华人民共和国劳动合同法", "58", "https://www.shanghai.gov.cn/rcjygj/20250606/658d064be68c46fc892530a8cde92258.html",
     "劳务派遣关系中的用人单位是劳务派遣单位。"),
    ("中华人民共和国劳动合同法", "62", "https://www.shanghai.gov.cn/rcjygj/20250606/658d064be68c46fc892530a8cde92258.html",
     "实际用工单位承担法定用工义务，包括支付加班费、绩效奖金等。"),
    ("国务院关于职工工作时间的规定", "3", "https://xzfg.moj.gov.cn/front/law/detail?LawID=1106",
     "1994年3月1日施行的原规定为每日8小时，平均每周44小时。"),
    ("国务院关于职工工作时间的规定", "3", "https://www.beijing.gov.cn/zhengce/zhengcefagui/qtwj/201710/t20171009_780941.html",
     "1995年5月1日起修订为每日8小时、每周40小时。"),
    ("国务院关于职工工作时间的规定", "9", "https://www.beijing.gov.cn/zhengce/zhengcefagui/qtwj/201710/t20171009_780941.html",
     "1995年5月1日实施有困难，事业单位最迟1996年1月1日，企业最迟1997年5月1日。"),
    ("雇佣条例", "附表1", "https://www.labour.gov.hk/chs/labour/Continuous_Contract_EduTool.htm",
     "同一雇主连续受雇满四周，逐周判断。2026年1月18日前每周至少18小时。此后每周至少17小时，若不足，可与紧接此前三周合计至少68小时。新入职头三周各自均须达到17小时，不得向后借时。最近四周前段有低工时但未给更早记录时先追问。"),
    ("最低工资条例", "附表3", "https://www.labour.gov.hk/eng/erb/smw_cal/smw_cal.html",
     "最低时薪按工作日分段计算。2023年5月1日起为40港元，2025年5月1日起42.1港元，2026年5月1日起43.1港元。不能用到账日或发薪日代替工作日期。"),
)


def source_records(title: str, number: str, at=None):
    """Catalog matches are review candidates. No match does not prove nonexistence."""
    def clean(s):
        return s.replace("中华人民共和国", "").strip("《》 ")
    from datetime import date

    hits = [dict(title=t, number=n, url=url, note=note) for t, n, url, note in CARDS
            if clean(t) == clean(title) and str(number) == n]
    if at is not None and clean(title) == "国务院关于职工工作时间的规定":
        if not isinstance(at, date):
            raise TypeError("expected a work date")
        if at < date(1994, 3, 1):
            return []
        if at < date(1995, 5, 1):
            return [r for r in hits if "LawID=1106" in r["url"]]
        return [r for r in hits if "LawID=1106" not in r["url"]]
    return hits


def review_messages(text: str):
    """Assemble official rule summaries separately from potentially false claims."""
    if not text.strip() or len(text) > 60000:
        raise ValueError("invalid review document")
    sources = "\n".join(f"《{t}》{n if n.startswith('附表') else '第'+n+'条'}　{note}" for t, n, _, note in CARDS)
    guide = ("你是工合通复核员。按事实、时间与法域选择法源。只需返回题目要求的 JSON。"
             "先查证适用条件。休息日工作但补休情况未知时，不能先定加班工资；过渡期内须询问企业何时执行新工时制度。"
             "事实不清时，向当事人提出有明确主语的直接疑问句，末尾用问号，不给含糊的补材料请求。"
             "审查断言及其所引条号，不能顺着题中假引文作答。缺资料请向当事人具体追问，"
             "已经明确无法确定与仍缺证据必须区分。不能把第一到第三周的低工时用后续周补足。"
             "以下为公开法规的本地摘要，覆盖有限。没有依据时说明不确定，不得编造。"
             "\n" + sources)
    return [dict(role="system", content=guide),
            dict(role="user", content=EphemeralPrivacyVault().sanitize_and_mask(text))]
