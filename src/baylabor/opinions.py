"""Recognize entire low-risk career replies. Only use after the privacy and risk checks."""
import re

# Context matters: a colloquial choice modifier can only precede a job or benefit.
_EMPLOYER = (
    r"国央企|央国企|国企|央企|国企和央企|国企或央企|国有企业|外企|外资|外资企业|大厂|小厂|"
    r"民企|私企|私营企业|小公司|大公司|事业单位|银行|初创公司|互联网大厂|编制|[ab](?:岗|公司)?"
)
_BENEFIT = (
    r"双休|稳定性?|工作稳定|离家近|发展空间|职业发展|晋升空间|专业对口|年假|企业年金|年金|"
    r"公积金|社保|五险一金|六险二金|福利待遇|福利|房补|薪资|工资|时薪|待遇|通勤时间|工作强度|"
    r"不加班|少加班|有双休|周末双休|准时下班|正常下班|工作生活平衡|到手工资|年终奖"
)
_REASON = (
    rf"{_BENEFIT}|(?:更|比较|相对|很|挺|太|更有|更看重|看重|有|能|图个|图|想要)(?:{_BENEFIT})|"
    r"(?:年假|福利|工资|薪资|时薪|待遇|加班|出差|公积金|压力|机会|通勤|工作强度|发展空间)"
    r"(?:比较|相对|更|太|没那么|有点)?(?:多|少|高|低|大|小|好|短|长|远|近)(?:一点|些|两千|一千)?|"
    r"(?:不用|经常|很少|不常|不想|天天)(?:加班|出差)|(?:宁愿|哪怕|就算)?少[一二两三四五六七八九]千"
)
_CHOICE = (
    rf"(?:换我|是我|我个人|个人|我的话|我)?(?:也|还是|当然|肯定|更|一定|会|也会|宁愿)?"
    rf"(?:无脑|闭眼|果断|优先|直接|必须|坚决|毫不犹豫)?"
    rf"(?:选|选择|选了|选个|首选|投|去|去个|倾向于|倾向|喜欢|看好|看重|在意|想去|想选|要|考虑|推荐)?"
    rf"(?:{_EMPLOYER}|{_BENEFIT})(?:啊|吧|呀|了|咯|！)?"
)
_CLAUSE = re.compile(
    rf"(?:因为|主要是|毕竟|但是|不过|所以|就是|只要|但|而且|还是|也)?"
    rf"(?:{_CHOICE}|(?:我|{_EMPLOYER})?(?:{_REASON})(?:了|点|啊|吧)?)"
)
_FOLLOW_UP = re.compile(
    r"(?:想问下|请问|楼主|请问楼主|想问一下)?(?:后来|最后|现在|后续|最终|结果|仲裁|面试|入职)"
    r"(?:呢|怎样了|怎么样了|如何了?|有结果了吗|怎么处理的|成功了吗|选了哪个|选了哪家|选了什么|有进展吗)"
)
_EN = re.compile(
    r"(?:(?:i |i'd |i would )?(?:prefer|pick|choose|go (?:with|for)) (?:an? |the )?)?"
    r"(?:soe|state-owned company|foreign company|startup|job security|stability|weekends off|better benefits|"
    r"higher pay|shorter commute|work-life balance|offer [ab])|(?:any updates|how did it go|what happened next)"
)
_TRAD = str.maketrans(dict(zip(
    "無國腦閉選穩廠資單業發雙問麼樣勞這進結來樓後個還會傾歡優應爭職終較遠壓離間時長對邊處請險兩強與圖",
    "无国脑闭选稳厂资单业发双问么样劳这进结来楼后个还会倾欢优应争职终较远压离间时长对边处请险两强与图",
    strict=True)))


def career_reply(text: str) -> bool:
    if not 1 <= len(text) <= 72:
        return False
    clean = text.strip().rstrip("!?.。,~👍🙂😊 ")
    if _EN.fullmatch(" ".join(clean.split())):
        return True
    clean = "".join(clean.split()).translate(_TRAD)
    if _FOLLOW_UP.fullmatch(clean):
        return True
    parts = re.split(r"[,。!、;]|(?<=[^,。!、;])(?=但)", clean)
    return len(parts) <= 3 and all(_CLAUSE.fullmatch(s) for s in parts)
