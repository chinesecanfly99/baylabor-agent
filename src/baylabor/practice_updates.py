"""Conservative carry-forward for corrections in the worker's own rehearsal.

Only allowlisted public labels can become new statements. The model's reply and
the uploaded material are never sources for a preference or an agreed number.
"""
import re
import unicodedata

from .career_guidance import _workplaces

_UPDATE = re.compile(r"更正|重新确[认認]|改[成为為]|[调調]整[成至为為]|修正|说[错錯]|說錯|最新|改口|其[实實]|[实實][际際]|以.+[为為][准準]|最后[确確][认認]")
_FOLLOW = re.compile(r"对方|[他她]们|他[说說]|[坚堅]持|还在|[催拒]|[谈談]不|怎么[回說说谈]|如何[回说說]|[备備][选選]|怎[樣样麼]回|[繼继][續续]|之后再定|提升百分|[证證][据據]|回[复覆]|重写|下一步|[说說]法|怎样|怎么[办辦]|[回答]HR|只[能肯]|[回答]复",re.I)
_RESET = re.compile(r"换个|換個|另一|另外|新[话話][题題]|先不[谈談]|不再|撤[销銷回]|作[废廢]|忽略|别再|不能[说說]|不要[说說提]|暂不|先别|[变變]了|不[对對]|[记記][错錯]|改[成为為]|[换換]到|取消")
_PRIVATE = re.compile(r"不[想能愿要]|不[对對]外|勿|不公开|不公開|私下|拒绝|收到|他们|HR[说說]|[对對]方|[现現]薪|保密|上家|底[线線价價]|不想|不要|不可|不能|不准|不[说說报報]|[别別]提|暂时|未定|面议|大[约約]|左右|[税稅]后|[税稅]後|预算|[隐隱]私|[费費]用|上限|下限|以内|以上|起步|[范範][围圍]|不低于|原来")
_PUBLIC = re.compile(r"(?:对外|對外|公开|公開|告[诉訴]HR|可以[说說]|可以[报報]|明确[报報])[^\n。；;，,]{0,13}?(?:固定[月薪工資资]+|月薪|底薪|[报報][价價])(?:[调調]整|改|[定设設])?(?:[为為是到至成]|[:：])?(?:人民币|人民幣)?\s*([1-9]\d{3,5})(?:\.00)?\s*(?:元|[块塊])(?=[，,。！？!；;、\s]|$)")
_LABELS = {
    "schedule": r"(?:周|星期|週)[一二三四五六日天]|工作日|双休日|周末",
    "portfolio": r"课程作业|課程作業|毕业设计|畢業設計|志愿活动|志願活動|校内比赛|校內比賽|个人练习|個人練習|课程设计|校园实践|课程项目|社团活动|课堂作业|在校项目|校园项目|开源项目|个人项目|实训项目|模拟项目|公益项目|课程报告|比赛作品",
    "fee": r"(?:入职|入職|设备|設備|服装|培训|工服|门禁卡|工牌|制服|住宿|资料|岗前)?(?:押金|保证金|保證金|按金)|培训费|培訓費|入职费|入職費|中介费|服装费|报名费|工本费|服务费|介绍费|材料费|资料费|体检费|手续费|招聘费",
    "document": r"身份[证證](?:原件|原本|照片|复印件|正反面)?|[银銀]行卡(?:照片|原件|复印件|正反面)?|(?:工资|薪资|薪金|银行|銀行|收入|工資|薪資)流水|[银銀]行[账賬][单單]|户口本|毕业证原件|护照原件|社保记录|工资条|工资单",
}
_TW = str.maketrans("请将为办写调动须协商确认备变更地点条款周数间记录对账单资补证据还查验费付过开转账应获隐私传复审联络劳动报销义务权个签约发放全职时钱绩奖险实业际后绝拒执续询买择辞经历从来连续实习项这领责围准凭态最适创达标讲变","請將為辦寫調動須協商確認備變更地點條款週數間記錄對賬單資補證據還查驗費付過開轉賬應獲隱私傳復審聯絡勞動報銷義務權個簽約發放全職時錢績獎險實業際後絕拒執續詢買擇辭經歷從來連續實習項這領責圍準憑態最適創達標講變")
_SCRIPTS = {
    "location": ("能否将固定工作地点限定为{}并写入合同，日后调动须提前协商一致并书面确认？", "招聘沟通中的地点承诺、录用函及合同调动条款", "正文暂不能改时，提出签署地点补充协议。未达成一致前先不签。", "如果只在邮件中确认，你还要核实哪些条件？"),
    "schedule": ("能否书面确认{}的值班时段、工时记录，以及补休日期或加班费安排？", "最新版排班表、值班通知、考勤及补休记录", "先通过邮件确认已安排的时段并保留考勤，向排班负责人约定书面回复日期。", "如果暂时不能排补休，你想先核对哪份记录？"),
    "portfolio": ("我可以展示{}，介绍自己的具体分工和可复核的成果，没有可核验的数据就不报增幅。", "本人作品、过程稿和能证明个人分工的版本记录", "提议现场演示或完成简短模拟任务，以可观察的结果代替未经核实的业绩。", "能介绍你亲自完成的一个步骤吗？"),
    "fee": ("我不会先支付{}，请提供书面收费依据和无需预付的入职流程。", "招聘公告、收费通知、聊天记录及对方提供的付款要求", "停止付款，通过自行查到的公司官网核验。仍要求先交钱就暂停应聘，向招聘平台反馈。", "如果要求今天转账才能保留名额，你如何核实？"),
    "document": ("我不会把{}交给私人账号，能否书面说明用途，改走公司授权渠道并接受脱敏证明？", "招聘方的材料清单、核验目的、接收权限和保存期限", "暂停提供，通过公司官方渠道独立核实，改为现场核验或不含原薪金额和账号的证明。", "对方能否提供有授权的核验渠道？"),
    "pay": ("我的期望固定月薪是{}元，能否书面分列固定工资、绩效和奖金的计算条件？", "岗位预算说明、录用函和薪酬结构明细", "若只给综合数字，请提供固定部分和浮动规则的书面示例，比较保底收入后再决定。", "若固定部分无法调整，你希望进一步核实什么？"),
}
def _extract(s, lang):
    s = unicodedata.normalize("NFKC", s)
    if not _UPDATE.search(s) or re.search(r"不想公开|不想透露|取消|不要提|不方便说|撤回|取消|不确定|不要[说說提]|待定|[还還]没确定|别写|别报",s):
        return None
    fresh = _UPDATE.split(s)[-1]
    if not fresh.strip():
        return None
    m = _PUBLIC.search(s)
    if m and not _PRIVATE.search(s) and not re.search(r"到[0-9]|[0-9]元(?:[至到]|[-~])|美元|英镑|日元|[美欧港]币|[港美歐]幣|HKD|USD", s, re.I) and len(re.findall(r"\d{3,}", s)) == 1:
        return "pay", m[1]
    city = _workplaces(fresh, 1 if lang == "zh-HK" else 0)
    if city and re.search(r"工作|[办辦]公|上班|常驻|调动|调岗|地[点點]", s):
        return "location", city
    for kind, pat in _LABELS.items():
        if kind == 'schedule' and not re.search(r"上班|值班|[轮輪]班|加班|排班|出勤|值守",s):
            continue
        if kind == 'portfolio' and not re.search(r"只有|能展|做[过過]|[参參][与與]|本人|我的",s):
            continue
        if kind == 'document' and not re.search(r"要|交|提供|索取|[传傳]",s):
            continue
        if kind == 'fee' and not re.search(r"付|交|收|[缴繳]|[转轉][账賬]",s):
            continue
        matches = list(re.finditer(pat,fresh))
        if len(matches) == 1 and not re.search(r"不(?:是|收|用|交|要|再)|非|没有|并未|无需",fresh[:matches[0].start()]):
            return kind, matches[0][0]
    return None


def update(history, message, lang):
    """Rehearsal only. At most the last two follow-ups can inherit an explicit amendment."""
    if lang not in ("zh-CN","zh-HK") or not history or len(message)>800:
        return None
    current = _extract(message, lang)
    distance = 0
    if not current and not _UPDATE.search(message) and not _RESET.search(message) and _FOLLOW.search(message):
        for distance, prev in enumerate(reversed(history[-2:]),1):
            current = _extract(prev.user,lang)
            if current or _UPDATE.search(prev.user) or _RESET.search(prev.user):break
            if not _FOLLOW.search(prev.user):break
    if not current:
        return None
    kind,value=current
    if kind == "pay":
        # Never turn a private number from a previous message into an offer.
        for old in history:
            if _PRIVATE.search(old.user) and value in re.sub(r"[\s,，]", "", old.user):
                return None
    if distance:
        if re.search(r"\d{2,}|面试另|接下来问|改到|换到|部门|竞业|工伤|离职|辞职|年假|裁员|赔偿|解雇|社保|续签",message):
            return None
        if kind=='pay' and re.search(r"不提|不要|不[再想愿]|取消|不报|保密|底[价线]|隐私|改[下了]|暂缓|别|拒绝|不便",message):
            return None
        if any(re.search(pat,message) for pat in _LABELS.values()):
            return None
    say,proof,alternative,question=_SCRIPTS[kind]
    if kind == "portfolio":
        if re.search("活[动動]|志[愿願]|公益", value):
            proof = "活动签到或服务记录、任务分配通知、负责人可核验的参与证明"
            alternative = "可请组织方确认参与范围，或现场演示相关任务，不提供没有依据的业务指标。"
        elif re.search("比[赛賽]|竞赛", value):
            proof = "报名回执、参赛提交记录和团队分工清单"
        elif re.search("课程|課程|课堂|毕业|畢業", value):
            proof = "作业要求、本人提交稿、课程反馈及小组分工记录"
    # Preserve only the safe category, or a worker-authorised outward quote.
    context = {
        "location": "更正工作地点，只在{}办公",
        "schedule": "更正为{}值班",
        "portfolio": "更正，我能展示的只有{}",
        "document": "更正，对方要求提供{}，仅核实材料类别",
        "fee": "更正，对方要求先交{}",
        "pay": "对外报价改为固定月薪{}元",
    }[kind].format(value)
    turn = len(history) + 1 - distance
    tag = (f"依据第 {turn} 轮更正" if len(history) < 12 else "依据最近更正")
    res = dict(say=say.format(value), evidence=proof, plan_b=alternative, question=question,
               tip="只按最新说明表达。发送前请核对具体条件及可公开的内容。")
    if lang=="zh-HK":
        res={k:v.translate(_TW) for k,v in res.items()}
        tag = f"依據第 {turn} 輪修訂" if len(history) < 12 else "依據最近修訂"
    return res,context,tag
