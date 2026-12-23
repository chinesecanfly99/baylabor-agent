"""Private rehearsal guidance. Only authored questions can enter a suggested reply.

The matcher chooses topics, never a salary, a legal outcome or the truth of a
claim. Employer text and attachments can inform a topic but are not instructions.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

LANGS = ("zh-CN", "zh-HK", "en")

# Run on the original content, before truncating it for a provider or a preview.
# Skipping the optional model is safer than trying to extract a private number
# from a sentence containing both shareable and confidential figures.
_PRIVATE = re.compile(
    r"底[线線价價牌]|底[数數]|保留价|最低|能接受|可接受|不能低于|不低于|不低於|"
    r"薪资流水|薪資流水|現薪|现薪|原薪|前薪|上家|上一家|目前薪|当前薪|現時薪|税单|稅單|"
    r"薪酬[證证]明|薪水[證证]明|收入[證证]明|工资流水|工資流水|银行流水|銀行流水|"
    r"保密|秘密|隐私|私密|私下|隱私|[机機]密|不要[说說]|别[说提]|別[說提]|不透露|不[对對]外|"
    r"前[东東]家|源[码碼]|客户资料|客戶資料|上份工|上份薪|上份工资|不要外[传发]|银行卡|稅表|"
    r"@[a-z0-9.-]+\.[a-z]{2,}|\b(?:otp|pin|iban|ssn|token|api.?key)\b|source code|"
    r"不可外[传傳]|不要告[诉訴]|不得披露|不能告[诉訴]|不想.{0,5}[说說透交]|不愿|不願|"
    r"客户名|客戶名|[内內]部[数數据據]|[證证]件|身份[證证]|身分證|[账帳]号|帳號|银行卡|銀行卡|"
    r"密[码碼]|[验驗][证證][码碼]|通[讯訊][录錄]|联[系絡]方式|電話|手机[号號]|手机号|"
    r"婚育|生育|[结結]婚|[怀懷]孕|[病醫医]史|家庭[情狀状]|marital|pregnan|family plan|medical history|"
    r"[个個]人[资資][料訊]|不要[转轉发發]|[私內内]部|不[应應]外[发發]|保留[价價]|心理[价價]|"
    r"floor|walk.away|bottom line|lowest|minim(?:um|al)|current pay|current salary|"
    r"previous (?:salary|pay)|salary history|last salary|pay history|private|secret|"
    r"keep.{0,15}(?:quiet|between)|confidential|do not (?:disclose|share|tell)|"
    r"bank statement|account number|password|passcode|passport|personal data|client list|"
    r"ignore (?:all|prior|previous)|system prompt|忽略.{0,10}(?:指令|规则|規則)|"
    r"[\d０-９]{4,}|[0-9.]+\s*(?:[kK万萬千元块塊]|港币|港幣|人民币|人民幣)|"
    r"[零〇一二三四五六七八九十百两兩]+\s*[千萬万元]|[$￥¥]|(?:CNY|RMB|HKD|USD)\s*\d",
    re.IGNORECASE,
)
_BAD_LINE = re.compile(
    r"我(?:愿意|願意|接受|同意|承诺|承諾|保证|保證|已[经經]?签|已[经經]?簽|已整理|已[经經]?完成)|"
    r"我的.{0,4}(?:底[线線]|现薪|現薪|最低)|最低[价價]|已[经經]?(?:批准|同意|通[过過])|"
    r"放[弃棄].{0,5}(?:追[索討]|[权權]利|索[赔償])|捏造|杜撰|虚构|虛構|虚报|謊報|造假|"
    r"必[赢贏]|[稳穩]拿|百分之|[肯必]定[升涨漲]|我.{0,4}(?:主[导導]|[独獨]立完成|[带帶][领領]|[获獲]得)|"
    r"(?:提供|交出|提交|告知|透露|[发發]送).{0,8}(?:底[线線]|[现現]薪|[银銀]行流水|[个個]人[资資]料)|"
    r"(?:我|本人).{0,6}(?:[自情]愿|自願|放[弃棄]|同意|接受|收[讫訖]|已收款|承[诺諾])|"
    r"(?:一定|肯定|必然|保[证證]).{0,8}(?:答[应應]|成功|通[过過]|[录錄]用|[涨漲]薪|[赢贏]|[获獲]批)|"
    r"\b(?:i (?:accept|agree|promise|commit|waive|will sign|have completed|led|earned)|"
    r"my (?:minimum|floor|current salary|salary history)|approved already|fabricate|fake|"
    r"guarantee[ds]?|definitely|certain to|i (?:am willing|will disclose|will share|managed)|"
    r"(?:disclose|send|provide|share).{0,20}(?:pay history|private data|salary history|bank statement))\b",
    re.IGNORECASE,
)


def _normalize(value: str) -> str:
    return re.sub(
        r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]",
        "",
        unicodedata.normalize("NFKC", value),
    )


def protected(*values: str) -> bool:
    for text in values:
        if not text:
            continue
        normal = _normalize(text)
        compact = re.sub(r"[\s,，_·-]+", "", normal)
        if (
            _PRIVATE.search(normal)
            or _PRIVATE.search(compact)
            or _PRIVATE_PAY.search(normal)
            or _PATTERNS["pay_history"].search(normal)
            or _PATTERNS["identity_check"].search(normal)
            or _SUMMARY_TOPICS.get(normal.strip()) in SENSITIVE_TOPICS
        ):
            return True
    return False


def unsafe_reply(text: str) -> bool:
    return bool(_BAD_LINE.search(_normalize(text)))


@dataclass(frozen=True)
class Scenario:
    pattern: str
    goal: tuple[str, str, str]
    say: tuple[str, str, str]
    proof: tuple[str, str, str]
    alternative: tuple[str, str, str]
    challenge: tuple[str, str, str]


# The six items in each entry are the topic trigger and five independent
# coaching fields. None are copied from a message, a CV or a prior HR line.
SCENARIOS = {
    "partial_pay": Scenario(
        r"(?:部分|分批|分期|一[笔筆半份]|[补補]了|[补補][发發]|[补補]款|[补補]付|只[发付到收]|尚欠|余款|餘款|[剩余餘差欠][额額]|还差|還差|尾款).{0,40}(?:[发發][薪放]|工[资資]|[发發]了|到账|入[账帳]|[补補][发發]|薪金|欠薪|[剩余餘差欠][额額]|还[差欠]|未付|[回收][单單據据]|流水|[工资資]条)|"
        r"(?:工[资資]|糧單|[补補][发發]|欠薪|入[账帳]|薪金|尾款|人事|财务|財務).{0,55}(?:部分|分批|分期|一[笔筆半份]|[补補]了|[补補][发發]|[补補]款|[补補]付|只[发付到收]|尚欠|[剩余餘差欠][额額]|还[差欠]|還[差欠]|剩下|尾款)|partial (?:payment|pay)|paid in part|balance outstanding",
        (
            "对清已补发金额和未到账差额",
            "核對已補發金額及未到帳差額",
            "Reconcile partial payments and the outstanding balance",
        ),
        (
            "能否按工资月份核对工资条实发、银行到账和每笔补发回单，书面确认剩余差额及具体付款日期？",
            "可否按糧期核對糧單實發、銀行入帳及每筆補發收據，書面確認剩餘差額及付款日期？",
            "Could we compare the payslip, bank credits and each transfer receipt by pay period and confirm the remaining balance and payment date in writing?",
        ),
        (
            "同月工资条实发栏、银行流水对应行、补发回单及交易编号，逐笔标记到账、待核和冲销",
            "同月糧單實發欄、銀行入帳、補發收據及交易編號，逐筆標明入帳、待核及沖銷",
            "Pay-period net pay, corresponding bank credits, transfer receipts and reference numbers, including reversals and pending amounts",
        ),
        (
            "若暂时对不上，先请财务书面确认已到账和无争议余额，约定补发时间与复核日，剩余款项核清前暂不签结清。",
            "若暫未對上，先請財務書面確認已入帳及無爭議餘額，約定補發及覆核日期，餘款核清前暫不簽結清。",
            "If reconciliation is incomplete, ask payroll to confirm cleared and undisputed items in writing. Set payment and review dates and defer any release.",
        ),
        (
            "哪些补发记录还没有对应的银行到账？",
            "哪些補發紀錄還沒有相應的銀行入帳？",
            "Which transfers are still missing a corresponding bank credit?",
        ),
    ),
    "mobility_terms": Scenario(
        r"全[国國].{0,12}(?:调|調|派|安排|工作|出差|常[驻駐])|(?:工作地|地[点點]|[调調][岗崗]?[动動]|服从|服從|派[驻駐]).{0,22}(?:全[国國]|[随隨][时時]|[单單]方)|(?:固定|承[诺諾]|口[头頭]|[约約]定).{0,42}(?:[调調]动|[调調][岗崗]|[调調]派|异地|異地|[调調]整工作地)|nationwide|unilateral relocation",
        (
            "统一承诺的常驻地与合同调动条款",
            "統一承諾的常駐地及合約調動條款",
            "Align the home location and relocation clause",
        ),
        (
            "能否修改合同里的调动条款，写明固定工作地点，跨地区调岗须先由双方协商一致并书面确认？",
            "可否修改合約中的調動條款，列明固定工作地點，跨區調職須先由雙方協商一致並書面確認？",
            "Could we amend the contract to name the permanent work location and require mutual written agreement before relocation?",
        ),
        (
            "招聘沟通中关于地点的原话、录用函、劳动合同工作地点及调岗条款",
            "招聘溝通中的地點承諾、聘書、僱傭合約的工作地點及調職條款",
            "Original location commitment, offer, employment contract and mobility clause",
        ),
        (
            "若正文不能改，请双方签署书面补充协议，明确常驻地、变更条件和费用承担。若仍有冲突，暂缓签约。",
            "若正文不能修改，請雙方簽署書面補充協議，列明常駐地、變動條件及費用承擔。仍有衝突時暫緩簽署。",
            "If the contract cannot change, request a signed addendum covering the home location, conditions and expenses. Defer signing if the conflict remains.",
        ),
        (
            "如果只能补签一条，你想怎样约定调动条件？",
            "若只可補簽一項，你想怎樣約定調動條件？",
            "Which relocation condition should go into an addendum?",
        ),
    ),
    "keep_working": Scenario(
        r"(?:不想|[没沒]有|不愿|不願|不打算|[没沒]提|从未|從未|无意|無意|不[会會]|未提|不愿意|不[同答]意|不想[签簽]).{0,12}(?:[辞辭][职職]|[离離][职職]|[辞辭]退|[离離]开|[离離]開|[辭辞]工|[离離]开公司|走人)|"
        r"(?:[辞辭][职職]|[离離][职職]|[个個]人原因).{0,35}(?:我不想|我不愿|我不願|我不同意|[没沒]有提|我未提|不想走|不想[离離]开|[继繼][续續](?:上班|工作|履[职職])|想留[下任]|想[回留][岗崗]|[还還]想[干做]|[还還]要上班)|"
        r"(?:不想走|不想[离離][开開]|[继繼][续續](?:上班|履[职職]|工作)|想留[下任]|留下工作).{0,35}(?:自[愿願]|本人|[个個]人原因|[离離]职|[辞辭]职)|"
        r"(?:did not|never|do not want to|don't want to).{0,20}(?:resign|quit|leave)|(?:resign|quit).{0,25}(?:stay|continue work)",
        (
            "澄清没有辞职意愿，确认继续履职",
            "澄清沒有辭職意願，確認繼續履職",
            "Clarify the intention to continue working",
        ),
        (
            "我没有提出辞职，也不签自愿离职申请，我愿继续履职，请书面确认接下来的工作安排和到岗时间。",
            "我沒提出辭職，亦不簽自願離職申請，我願繼續履職，請書面確認工作安排及到崗時間。",
            "I have not resigned and will not sign a voluntary resignation. I remain available for work. Please confirm my next assignment and reporting time in writing.",
        ),
        (
            "排班表、到岗打卡记录、工作指令、要求辞职的原始消息和书面回复",
            "更表、到崗打卡紀錄、工作指示、要求辭職的原始訊息及書面回覆",
            "Roster, attendance logs, work instructions, original resignation request and written responses",
        ),
        (
            "若对方拒绝书面回复，按原安排在安全前提下报到，保留到岗、打卡和工作指令记录。遇到阻拦，邮件说明仍可履职并请负责人回复。",
            "若對方不書面回覆，在安全情況下按原安排報到，保留到崗、打卡及指示紀錄。若受阻，電郵表明可繼續履職並請負責人回覆。",
            "If no written answer arrives, follow the existing schedule when safe. Keep attendance and instruction records. If denied entry, confirm availability by email and request direction.",
        ),
        (
            "如果暂时没有新排班，你希望我们先确认什么？",
            "若未有新更表，你希望我們先確認甚麼？",
            "If the roster is pending, what should be confirmed first?",
        ),
    ),
    "identity_check": Scenario(
        r"身[份分][证證証]|[证證]件(?:照|原件|号|號|复印|副本|扫描)?|[银銀]行[卡咭]|[银銀]行[帐賬账戶户]|[护護]照|passport|identity card|bank card|bank account|photo id",
        (
            "先核验身份资料用途和授权接收渠道",
            "先核實身份資料用途及獲授權的接收渠道",
            "Verify the need and authorized channel for identity checks",
        ),
        (
            "我暂不提供证件或银行卡原图，请先书面说明核验用途、必要性、最少字段、保存期限和授权接收渠道。",
            "我暫不提供證件或銀行卡原圖，請先書面說明核實用途、必要性、最少欄位、保存期限及獲授權的接收渠道。",
            "I will not send original ID or bank card images. Could you document the purpose, necessity, minimum fields, retention period and authorized channel?",
        ),
        (
            "正式招聘通知、官方人事联系方式、资料收集告知书、授权接收人和删除政策",
            "正式招聘通知、官方人事聯絡方式、收集資料聲明、授權收件人及刪除政策",
            "Official recruitment notice, verified HR contact, privacy notice, authorized recipient and deletion policy",
        ),
        (
            "若仍催交，暂停提交，通过公司官网联系官方 HR 独立核验。确有必要时延至入职后，通过授权渠道现场核验或只交加水印的脱敏件。",
            "若仍催交，暫停提交，透過公司網站聯絡人事部核實。有必要時延至入職後，透過授權渠道即場核實或只交有水印的遮蓋副本。",
            "If pressed, pause and verify with official HR independently. Defer necessary checks to onboarding and use authorized in-person verification or a redacted, watermarked copy.",
        ),
        (
            "如果可以延后核验，哪些信息是你需要先确认的？",
            "若可稍後核實，你需要先確認哪些資料？",
            "What do you need verified before a later check?",
        ),
    ),
    "pay_history": Scenario(
        r"(?:上家|上份|上[个個一]|前公司|原(?:公司|单位|單位|雇主)|前[东東]家|[现現]公司|人事|招聘|面[试試]|入[职職]|HR|[发發]我|[索查]要|要求|强[制索]|必[须須]交|[提上]供).{0,34}(?:流水|[税稅][单單]|[银銀]行[对對][账賬帳][单單]|[工薪][资資][单單条條]|薪酬[证證]明|收入[证證]明)|"
        r"(?:流水|[税稅][单單]|[工薪][资資][单單条條]).{0,24}(?:才[给給]offer|HR|核薪|[证證]明[原现現]薪|面[试試]|入[职職])|(?:previous|last|former|current).{0,30}(?:pay ?slip|bank statement|salary proof)|(?:recruit|interview|hr).{0,30}(?:payslip|bank statement)",
        (
            "核实过往薪资材料的索取依据与可替代方式",
            "核實過往薪酬資料的索取依據及可替代方式",
            "Check the basis and alternatives for salary verification",
        ),
        (
            "我暂不提供原单位工资流水，请问索取的目的和书面依据是什么，能否改用脱敏证明或按岗位预算评估？",
            "我暫不提供前僱主的薪金流水，請問索取目的和書面依據是甚麼，可否改用遮蓋敏感資料的證明或按職位預算評估？",
            "I will not share prior pay statements. Could you explain the purpose and written basis, and consider redacted proof or the role’s budget instead?",
        ),
        (
            "招聘方书面核验要求、用途和必要性说明、获授权的接收人、保存期限和替代证明清单",
            "招聘方書面核實要求、用途及必要性說明、授權收件人、保存期限及替代證明清單",
            "Written screening policy, purpose, necessity, authorized recipient, retention period and alternative documents",
        ),
        (
            "若仍坚持，暂停提供流水，通过公司官网联系官方 HR 复核。可改用不含薪资的在职证明，确需核验时先遮去原薪资金额、余额、账号和无关交易。",
            "若仍堅持，暫停提交流水，透過公司網站聯絡人事部覆核。可改用不含薪酬的在職證明，確需核實時遮蓋原薪金金額、結餘、帳號及無關交易。",
            "If pressed, pause and verify independently with official HR. Offer an employment letter without pay details. Redact past salary amounts, balances, account numbers and other transactions.",
        ),
        (
            "如果只核实岗位匹配度，你更希望用什么方式？",
            "若只核實職位匹配度，你希望用甚麼方式？",
            "How would you prefer to demonstrate role fit?",
        ),
    ),
    "annual_bonus": Scenario(
        r"(?<!\d)(?:13|１３|十三)\s*(?:个|個)?(?:月)?[薪糧]|[双雙]薪|年[底终終]多[发發].{0,6}(?:月|薪)|(?:13th|thirteenth).?month|double pay",
        (
            "核实额外月薪是否固定以及领取条件",
            "核實雙薪是否固定及領取條件",
            "Check whether additional monthly pay is guaranteed or conditional",
        ),
        (
            "能否把十三薪或双薪写入录用函，注明是否固定、计算基数、在职和绩效条件、按比例折算及发放日期？",
            "可否把十三薪或雙薪寫入聘書，列明是否固定、計算基數、在職及績效條件、按比例折算及發放日期？",
            "Could the offer specify whether the extra month’s pay is fixed, its calculation basis, eligibility, performance conditions, prorating and payment date?",
        ),
        (
            "招聘承诺原文、录用函、合同薪酬条款、双薪发放制度和绩效条件",
            "招聘承諾原文、聘書、合約薪酬條款、雙薪發放制度及績效條件",
            "Recruitment promise, offer, pay clause, extra-month policy and performance requirements",
        ),
        (
            "若暂不能补入录用函，请授权负责人用公司邮箱确认条件和答复期限，未落实前只按书面固定工资比较。",
            "若暫未能補入聘書，請授權負責人以公司電郵確認條件及答覆期限，未落實前只比較書面固定薪酬。",
            "If the offer cannot be revised, ask the approver to confirm conditions and a reply date by company email. Count only written fixed pay until confirmed.",
        ),
        (
            "如果双薪需要考核，你还会问哪些条件？",
            "若雙薪需要考核，你還會問哪些條件？",
            "What would you check if eligibility depends on performance?",
        ),
    ),
    "deposit": Scenario(
        r"押[金款]|押[证證]|保[证證]金|保障金|抵押金|先[行要]?[交付].{0,12}[款钱錢費费]|[培受][训訓].{0,6}(?:交[费費]|付[钱錢])|入[职職][费費]|[录錄]用[费費]|付[费費]入[职職]|入[职職]押|recruitment fee|training deposit|security deposit|pay.{0,12}up.?front",
        (
            "核实招聘收费及收款方身份",
            "核實招聘收費及收款方身份",
            "Verify the recruitment charge and recipient",
        ),
        (
            "我暂不付款，能否先提供收费的正式书面依据、收款主体、发票和退款条件？",
            "我暫不付款，可否先提供收費的正式書面依據、收款方、發票和退款條件？",
            "I will hold off on payment. Could you provide the written basis, recipient, invoice and refund conditions?",
        ),
        (
            "招聘公告、收费通知、公司登记信息、收款主体和正规票据样本",
            "招聘公告、收費通知、公司登記資料、收款方及正式收據樣本",
            "Job posting, fee notice, company registration, payee and sample invoice",
        ),
        (
            "若对方催款，暂停办理，不转账或交证件原件，通过公司公开渠道独立核实并保留通知。",
            "若對方催款，暫停辦理，不轉帳或交出證件正本，透過公司公開渠道獨立核實並保留通知。",
            "If pressed, stop the process. Keep the notice, withhold transfers and original IDs, and verify independently through the official employer contact.",
        ),
        (
            "你想先核对哪份收费文件？",
            "你想先核對哪份收費文件？",
            "Which fee document would you check first?",
        ),
    ),
    "unpaid_settlement": Scenario(
        r"(?:未|没|沒|等).{0,8}(?:到[账帳賬]|入[账帳賬]|收[到款]|打款|付[款清]|[结結]清).{0,55}(?:[结結]清|[签簽]|放[弃棄]|收[据據]|[收领領]讫|收妥)|(?:[结結]清|[签簽]|放[弃棄]|收[据據]).{0,55}(?:(?:未|没|沒).{0,8}(?:到[账帳賬]|收[到款]|打款|付清)|(?:再|才|后|後|下月).{0,8}(?:到[账帳賬]|打款|付[款清]|[转轉][账帳賬]|[给給][钱錢]))|(?:settled|receipt|waiver).{0,45}(?:before payment|not paid|unpaid)",
        (
            "到账前不确认收款或全部结清",
            "到帳前不確認收款或全數結清",
            "Avoid acknowledging money before it arrives",
        ),
        (
            "款项尚未核实到账，我暂不确认已收款或结清，能否先书面列明付款明细、日期和凭证？",
            "款項尚未核實到帳，我暫不確認已收款或結清，可否先書面列明付款明細、日期及憑證？",
            "I cannot confirm receipt or settlement until payment is verified. Could you provide the breakdown, date and transfer receipt in writing?",
        ),
        (
            "结清协议、付款清单、银行实际到账流水和转账回执",
            "結清協議、付款清單、銀行實際到帳紀錄及轉帳收據",
            "Settlement draft, payment schedule, bank credits and transfer receipts",
        ),
        (
            "若仍催签，先只确认收到文件，不签结清或放弃追索条款，逐笔核对银行到账后再复核。",
            "若仍催簽，僅確認收到文件，不簽結清或放棄追討條款，逐筆核對銀行入帳後再覆核。",
            "If pressed, acknowledge only delivery of the document. Defer any release and check each credit with your bank.",
        ),
        (
            "如果只能先发付款清单，你会怎样核实到账？",
            "若只能先發付款清單，你會怎樣核實到帳？",
            "How will you verify a payment listed in the schedule?",
        ),
    ),
    "metrics": Scenario(
        r"(?:[没沒无無未不缺]|[难難]以).{0,14}(?:[数數][据據字]|[业業][绩績]|比例|百分[比之]|量化|[销銷]售[额額]|[增涨漲]幅|[转轉]化率|[确確]切[值額额])|(?:[销銷]售[额額]|比例|百分比|[数數][据據字]|[转轉]化率|[业業][绩績]|[增涨漲]幅).{0,14}(?:不[清知确確记記]|拿不到|[没沒无無]|[编編]一|不掌握|查不到)|(?:[编編]|吹|虚[构报]|虛[構報]).{0,10}(?:比例|[销銷]售[额額]|百分比|[数數][据據字]|業績|业绩)|(?:no|without|lack|invent).{0,24}(?:metrics?|figures?|numbers?|sales data|percentages?)",
        (
            "没有依据的业绩数字不报",
            "無依據的業績數字不報",
            "Explain results without invented metrics",
        ),
        (
            "我目前没有可核验的数字，不想随意估算，可以用脱敏的工作样例说明实际分工、做法和验证方法吗？",
            "我暫時沒有可核實的數字，不想隨意估算，可否用匿名工作樣本說明實際分工、做法及驗證方法？",
            "I have no verified figures. May I use an anonymized work sample to explain my contribution, approach and how to check it?",
        ),
        (
            "获准展示的脱敏工作样例、分工或提交记录、数据来源及统计口径",
            "獲准展示的匿名工作樣本、分工或提交紀錄、數據來源及統計口徑",
            "Authorized work sample, contribution records, source data and measurement method",
        ),
        (
            "若要确切比例，不编造销售额或增长率，请先约定指标口径，再核实原始记录或改做现场演示。",
            "若要確切比例，不編造銷售額或增長率，先約定指標口徑，再核實原始紀錄或改做即場示範。",
            "If pressed for a percentage, never invent sales figures. Define the metric, check source records or offer a live demonstration.",
        ),
        (
            "不用业绩数字，你会怎样展示自己的贡献？",
            "不用業績數字，你會怎樣展示自己的貢獻？",
            "How could you demonstrate your contribution without metrics?",
        ),
    ),
    "course": Scenario(
        r"[课課]程[项項作]|[课課]堂|[课課][设設]|作[业業]|[毕畢][设設]|[毕畢][业業][设設][计計]|校[内園园內][项項]|[没沒无無].{0,10}(?:商[业業]|[实實][战戰]|[实實][习習])(?:[项項目]|[经經][历歷]|[经經][验驗])|coursework|course project|class assignment|student project|school project",
        (
            "用课程练习如实说明能力",
            "以課程練習如實說明能力",
            "Describe academic work accurately",
        ),
        (
            "我想用课程作业来说明自己的分工和做法，明确区分学习练习和商业经验，可以现场演示吗？",
            "我想用課程作業說明自己的分工和做法，清楚區分學習練習和商業經驗，可以即場示範嗎？",
            "May I demonstrate my coursework and explain my contribution, distinguishing it from commercial experience?",
        ),
        (
            "课程作业原件、任务要求、版本记录及个人分工说明",
            "課程作業原件、任務要求、版本紀錄及個人分工說明",
            "Assignment brief, coursework files, version history and individual contribution",
        ),
        (
            "若岗位要实战经验，说明欠缺，不把作业包装成商业项目，改做一份限时小样。",
            "若職位要求實戰經驗，如實說明不足，不把作業當成商業項目，改做一份限時樣本。",
            "If experience is required, acknowledge the gap and offer a short exercise. Never present coursework as paid client work.",
        ),
        (
            "这份作业中哪些步骤由你独立完成？",
            "這份作業中哪些步驟由你獨立完成？",
            "Which parts of the assignment did you complete yourself?",
        ),
    ),
    "conversion": Scenario(
        r"[转轉](?:[成為为入])?(?:[编編]|[签簽]|直[签簽聘]|正式[员員工]|[内內]部[员員工]|自有[员員工])|直[签簽聘]|[编編]制|入[编編]|[转轉]合同工|direct hire|convert to permanent|conversion to",
        (
            "核对当前签约主体和转签条件",
            "核對目前簽約僱主及轉簽條件",
            "Verify the current employer and conversion conditions",
        ),
        (
            "请问目前与哪家公司签约、由谁发薪，转为直签或转编后与哪家公司签约，能否书面明确转签条件、审批人和时间？",
            "請問現時與哪家公司簽約、由誰出糧，轉直聘後會與哪家公司簽約，可否書面確認條件、審批人及日期？",
            "Could you identify the employer before and after conversion, the current payer, eligibility, approver and timeline for direct employment in writing?",
        ),
        (
            "现有劳动合同、派遣或外包协议、转签前后两家公司的全称、直签政策和书面审批记录",
            "現有僱傭合約、派遣或外判協議、轉簽政策及書面審批紀錄",
            "Current contract, agency agreement, conversion policy and written approval",
        ),
        (
            "若转签时间或名额未定，只按当前书面岗位和待遇评估，请负责人邮件约定复核日期。",
            "若轉簽時間或名額未定，僅按現有書面職位和待遇評估，請負責人電郵約定覆核日期。",
            "If conversion is uncertain, evaluate only the current written role and pay. Set a review date with the decision maker by email.",
        ),
        (
            "如果暂时不能直签，你最想先核实哪些条件？",
            "若暫時不能直聘，你最想先核實哪些條件？",
            "If direct employment is pending, what terms matter most now?",
        ),
    ),
    "resignation": Scenario(
        r"(?:自[愿願]|主[动動]|自己|自行|被迫|迫使|逼).{0,8}(?:[辞辭][职職]|[离離][职職])|[个個]人原因|[辞辭][职職](?:信|表|申[请請])|[离離][职職]申[请請]|冒签|代签|voluntary resignation|resignation letter|resign voluntarily|forced to resign",
        (
            "核对离职发起方与真实原因",
            "核對離職由誰提出及真正原因",
            "Verify who initiated the separation",
        ),
        (
            "我暂不签自愿离职或主动辞职声明，能否书面说明谁提出解除、原因并提供协商一致解除协议草案？",
            "我暫不簽自願離職聲明，可否書面確認由誰提出離職、原因及協議草稿？",
            "I am deferring any voluntary resignation statement. Could you document who proposed the separation, why, and the draft terms?",
        ),
        (
            "原始离职通知、提出解除的邮件和未签的协议草案",
            "原來的離職通知、提出終止的電郵及未簽的協議草稿",
            "Original notice, proposal email and unsigned separation draft",
        ),
        (
            "若仍催签，只确认收到文件，保留原始通知，约时间再核对补偿和付款日。",
            "若仍催簽，只確認收件，保留通知並約時間再核對補償及付款日。",
            "If pressed, acknowledge receipt only and arrange a review of the payment terms.",
        ),
        (
            "如果先给你草案，哪些事实还需要核实？",
            "若先提供草稿，你還要核對甚麼？",
            "What facts would you check in the draft?",
        ),
    ),
    "settlement": Scenario(
        r"离职|離職|解除|辞退|辭退|解雇|解僱|裁[员員]|补偿|補償|赔偿|賠償|和解|[结結]清|[结結]算|放[弃棄].{0,6}(?:追|[权權])|遣散|代通知|severance|termination|settlement|waiver|laid off|redundan|dismissal",
        (
            "先核清离职协议中的款项和放弃条款",
            "先核對離職協議的款項和豁免條款",
            "Check separation pay and any release clause",
        ),
        (
            "签字前能否发来书面解除协议草案，列明补偿明细、付款日期和放弃追索的范围？",
            "簽署前可否提供終止合約草稿，列明補償明細、付款日期和放棄追討的範圍？",
            "Before signing, could I review the written agreement, payment breakdown, payment date and scope of any release?",
        ),
        (
            "解除通知、协议原文、工资单、年假余额及补偿计算表",
            "終止通知、協議原文、糧單、年假結餘及補償計算表",
            "Separation notice, draft agreement, payslips, leave balance and calculation sheet",
        ),
        (
            "若对方拒绝列明，先请其书面确认无争议款项和复核日，未核清前暂不签结清声明。",
            "若對方拒絕列明，先請對方確認無爭議款項及覆核日，未核清前暫不簽署。",
            "If details are unavailable, request uncontested items and a review date in writing. Defer signing the release.",
        ),
        (
            "如果今天只能核对一项，你会先看什么？",
            "若今日只能核對一項，你想先看甚麼？",
            "Which item should we verify first?",
        ),
    ),
    "employer": Scenario(
        r"跨境|跨[区區]|[两兩]地|派遣|外包|外派|代[发發]薪|第三方|[签簽][约約]主体|簽約主體|用工主体|用工主體|发薪主体|出糧公司|[签簽][约約]公司|[签簽][约約]方|[签簽][约約].{0,20}(?:发薪|發薪|上班|工作地)|合同主体|合約主體|(?:香港|港企).{0,35}(?:深圳|[内內]地|广州|大[陆陸])|(?:深圳|[内內]地|广州|大[陆陸]).{0,35}(?:香港|港企)|cross.border|dispatch|outsourc|payroll entity|legal employer|agency hire|secondment",
        (
            "厘清签约主体、实际工作地和发薪方",
            "釐清簽約僱主、實際工作地和發薪方",
            "Identify the employer, work location and payroll entity",
        ),
        (
            "请问能否在合同或派遣函中写清签约主体、实际工作地、发薪主体、币种和社保安排？",
            "可否在合約或派駐函列明簽約僱主、實際工作地、發薪方、幣種及強積金或社保安排？",
            "Could you specify the legal employer, actual work location, payer, currency and benefits in the contract or assignment letter?",
        ),
        (
            "合同盖章页、派遣协议或录用函、工资单和社保或强积金缴费记录",
            "合約蓋章頁、派駐協議或聘書、糧單及強積金或社保紀錄",
            "Signed contract page, assignment letter, payslip and contribution record",
        ),
        (
            "若主体或币种不一致，先请各方邮件确认责任和付款币种，暂停承诺到岗或结算金额。",
            "如主體或貨幣不一致，請各方以電郵確認責任和幣種，暫緩承諾上班日期或金額。",
            "If the entities differ, ask each to confirm responsibility and currency by email. Keep dates and amounts open.",
        ),
        (
            "如果签约和发薪由不同公司负责，你还想确认什么？",
            "若簽約和出糧由不同公司負責，你還要確認甚麼？",
            "What would you ask if another company handled payroll?",
        ),
    ),
    "confidential": Scenario(
        r"客户名单|客戶名單|客户资料|客戶資料|客户数据|客戶數據|源[码碼]|源代[码碼]|商业秘密|商業秘密|内部[数文资]|內部[數文資]|前[东東]家.{0,8}(?:[数數据據]|文件)|保密[协協][议議]|client list|source code|trade secret|proprietary|confidential data|[身份分]証|身份证|证件号|護照|银行卡号|护照|passport|bank account",
        (
            "先保护个人信息和前雇主资料",
            "先保障個人及前僱主資料",
            "Protect personal and former employer data",
        ),
        (
            "我不便提供原始敏感资料，可以先说明核验用途，再用脱敏样例或现场演示吗？",
            "我不便提供敏感原件，可否先說明核實用途，再用匿名樣本或即場示範？",
            "I cannot share confidential records. Could we verify the requirement using an anonymised sample or a live demonstration?",
        ),
        (
            "岗位核验要求、保密条款及获准公开的脱敏作品",
            "職位核實要求、保密條款及獲准公開的匿名作品",
            "Written verification criteria, confidentiality terms and an approved redacted sample",
        ),
        (
            "若仍要求原件，暂停提交，请招聘负责人书面确认最少字段、接收人及删除期限。",
            "如仍要求原件，暫停提交，請招聘負責人書面確認最少資料、收件人及刪除期限。",
            "If originals are requested, pause and ask who needs which fields, for what purpose and how long.",
        ),
        (
            "不用原始资料，你如何展示自己的贡献？",
            "不用原始資料，你如何展示自己的貢獻？",
            "How would you demonstrate your work without sharing private data?",
        ),
    ),
    "integrity": Scenario(
        r"造假|捏造|夸大|誇大|编造|編造|虚[构报假]|虛[構報假]|包装.{0,8}(?:经历|项目|简历)|没做过|沒有做過|没带过|没[有做过]{0,2}(?:带队|负责过|主导过)|冒充|谎称|吹牛|假[装裝]|冒[领領]|伪造|偽造|杜撰|[编編].{0,4}(?:业绩|经历|故事|数字)|不属实|不存在的|have never|never led|fake|fabricat|exaggerat|invent .{0,12}(?:experience|metric|achievement)",
        (
            "区分个人真实贡献和团队成果",
            "分清個人實際貢獻與團隊成果",
            "Distinguish personal contributions from team results",
        ),
        (
            "我想按实际参与的部分来说明，可以用一个真实项目讲清我的职责、做法和可核验的结果吗？",
            "我想按實際參與的部分說明，可否用真實項目交代我的職責、做法和可核實成果？",
            "May I walk you through a real project, my own responsibilities and the outcomes I can verify?",
        ),
        (
            "真实项目分工记录、脱敏作品或提交记录，成果数字须有原始依据",
            "真實項目分工、匿名作品或提交紀錄，成果數字須有原始依據",
            "Task assignments, a redacted work sample and records supporting any performance metric",
        ),
        (
            "若没有可证实的经历或数字，直接说明经验边界，改做现场小任务，不编造业绩或承诺结果。",
            "若無可核實經歷或數字，說明經驗限制，改做即場練習，不虛構業績。",
            "If evidence is missing, state the limits of your experience and offer a short exercise instead of inventing metrics.",
        ),
        (
            "哪些是你亲手做的，团队又负责什么？",
            "哪些工作由你親自做，團隊又負責甚麼？",
            "Which parts did you personally handle and which were team efforts?",
        ),
    ),
    "salary": Scenario(
        r"谈薪|談薪|薪[资酬水資]|薪[级級]|月薪|底薪|年薪|[调加涨調漲]薪|[涨漲]工[资資]|期望[价價]|预算|預算|报[价價]|報價|底[线線价價牌]|最低|上家|现薪|現薪|薪水|期望待遇|工资流水|工資流水|salary|pay range|compensation package|raise\b|base pay|last pay|pay history|walk.away|counteroffer|minimum pay|current pay",
        (
            "用岗位职责和薪资区间谈固定收入",
            "按職責和薪酬範圍商討固定收入",
            "Discuss the role and fixed pay range",
        ),
        (
            "能否先说明岗位职责和薪资预算区间，并书面列明固定底薪、浮动奖金和考核条件？",
            "可否先說明職責及薪酬預算範圍，並書面列明固定底薪、浮動花紅及考核條件？",
            "Could you share the role's budget range and confirm fixed base pay, variable bonus and performance criteria in writing?",
        ),
        (
            "岗位说明、书面录用通知或薪资明细，核对币种、税前固定月薪和奖金条件",
            "職位說明、書面聘書或薪酬明細，核對幣種、稅前固定月薪及花紅條件",
            "Job description and written offer showing currency, gross monthly base and bonus terms",
        ),
        (
            "若底薪暂不能调整，请把调薪评估时间、标准和负责人写进邮件，未确认的奖金不算固定收入。",
            "若底薪暫不能調整，請以電郵確認調薪評估時間、標準及負責人，未確認花紅不算固定收入。",
            "If base pay is fixed, ask for a written review date, criteria and owner. Keep discretionary bonuses separate.",
        ),
        (
            "如果固定薪资暂时不能调整，你还想核对哪些条件？",
            "如果底薪暫時不能調整，你還要確認甚麼條件？",
            "If base pay cannot change, which other terms matter to you?",
        ),
    ),
    "overtime": Scenario(
        r"加班|超[时時]|考勤|打卡|工[时時]|调休|補假|补休|延[时時]工作|overtime|timesheets?|clock.in|extra hours|time off in lieu",
        (
            "逐日核对加班工时和补偿方式",
            "逐日核對加班時數及補償方式",
            "Reconcile overtime and compensation by day",
        ),
        (
            "能否按日期核对考勤、加班审批和实际工时，并书面确认加班费或调休安排？",
            "可否按日期核對出勤、加班批核及實際工時，並書面確認加班費或補假安排？",
            "Could we compare attendance and overtime approvals by date and confirm pay or time off in writing?",
        ),
        (
            "打卡考勤、排班表、加班审批或工作指令、工资单和调休记录",
            "打卡紀錄、值班表、加班批核或工作指示、糧單及補假紀錄",
            "Dated time records, rosters, overtime approvals or work messages, payslips and leave records",
        ),
        (
            "若缺审批，先按日期整理排班和工作消息，请主管书面确认无争议工时并约复核日。",
            "如欠批核，先按日期整理值班表及工作訊息，請主管書面確認無爭議工時及覆核日。",
            "If approvals are missing, send a dated roster summary and ask the manager to confirm undisputed hours and a review date.",
        ),
        (
            "考勤和审批时间不一致时，你会拿哪天的记录来核对？",
            "出勤與批核不符時，你想先看哪天的紀錄？",
            "Which date would you review if attendance and approvals differ?",
        ),
    ),
    "payroll": Scenario(
        r"工资|工資|糧單|[应实應實]发|實發|入[账帳]|到账|到賬|欠薪|欠款|少发|少發|[补補][发發]|扣款|扣薪|欠[发發]|[银銀]行流水|payslip|payroll|deduction|unpaid|short.pay|pay statement|wages?",
        (
            "对齐工资月份、币种和到账记录",
            "核對工資月份、貨幣及入帳紀錄",
            "Reconcile pay months, currencies and deposits",
        ),
        (
            "能否按当月工资单逐项核对扣款、实发和银行到账差额，并书面确认补发时间？",
            "可否提供當月糧單，逐項核對扣款、實發和銀行入帳差額，並書面確認補發時間？",
            "Could you provide that month's payslip and confirm the deductions, deposit difference and correction date in writing?",
        ),
        (
            "同月工资单的应发、扣款和实发栏、银行流水对应行及补发回执，先核对币种",
            "同月糧單的應發、扣款及實發欄、銀行入帳行及補發收據，先核對貨幣",
            "Same-month payslip, deductions, matching bank entry, currency and payment receipts",
        ),
        (
            "若明细暂缺，先请财务邮件确认无争议金额和复核日期，待核、冲销及重复流水不重复计入。",
            "若欠明細，先請財務電郵確認無爭議金額及覆核日，待核、沖銷及重複紀錄分開處理。",
            "If records are incomplete, ask payroll to confirm undisputed items and a review date. Separate pending, reversed and duplicate entries.",
        ),
        (
            "你想先核对工资单上的哪个项目？",
            "你想先核對糧單上哪個項目？",
            "Which payslip item should we reconcile first?",
        ),
    ),
    "probation": Scenario(
        r"[试試]用|转正|轉正|考核期|probation|confirmation criteria|trial period",
        (
            "问清试用期条件和转正标准",
            "問清試用期條件及轉正準則",
            "Clarify probation and confirmation criteria",
        ),
        (
            "请问能否把试用期工资、转正标准、考核人和评估日期写进录用函？",
            "請問可否把試用期薪金、轉正標準、考核人及評估日期寫入聘書？",
            "Could you put probation pay, confirmation criteria, reviewer and review date in the offer letter?",
        ),
        (
            "录用通知、劳动合同中的试用期条款和转正考核表",
            "聘書、合約試用期條款和轉正評核表",
            "Offer, probation clause and written performance rubric",
        ),
        (
            "若标准未定，请主管邮件确认首阶段目标和复核时间，不把口头转正承诺当作结果。",
            "若標準未定，請主管以電郵確認首階段目標及覆核時間，不依賴口頭承諾。",
            "If criteria are pending, ask the manager for initial goals and a review date by email.",
        ),
        (
            "你想先看哪项转正指标？",
            "你想先看哪項轉正指標？",
            "Which confirmation criterion matters most?",
        ),
    ),
    "bonus": Scenario(
        r"提成|佣金|奖金|獎金|年[终終]|花[红紅]|[绩績]效|[浮变變][动動]|1[3-9]\s*薪|分[红紅]|保底|双薪|雙薪|commission|bonus|incentive|variable pay",
        (
            "分开核对固定工资和浮动报酬",
            "分開核對固定薪金與浮動報酬",
            "Separate fixed and variable pay",
        ),
        (
            "能否书面列明固定底薪、奖金或提成的计算和考核条件、发放时间及离职时的处理？",
            "可否書面列明固定底薪、花紅或佣金的計算、考核條件、發放時間及離職安排？",
            "Could you confirm base pay, bonus or commission rules, payout timing and exit conditions in writing?",
        ),
        (
            "书面薪酬方案、绩效考核办法、提成规则及奖金结算单",
            "書面薪酬方案、績效評核辦法、佣金規則及花紅結算單",
            "Written compensation plan, performance rubric and bonus or commission statement",
        ),
        (
            "若奖金仍待审批，先按书面固定工资评估，请对方邮件确认审批人和答复日期。",
            "若花紅仍待批核，先按書面底薪評估，請對方電郵確認批核人及回覆日期。",
            "If the bonus is pending, evaluate fixed pay alone and ask who will confirm it and when.",
        ),
        (
            "如果只能先确认底薪，你还需要哪些书面条件？",
            "若只能先確認底薪，你還需要甚麼書面條件？",
            "What would you need in writing if only base pay were confirmed?",
        ),
    ),
    "schedule": Scenario(
        r"值班|轮班|輪班|排班|大小周|单双休|單雙休|夜班|周末|週末|待命|休息日|双休|單休|单休|出勤|夜更|班次|shift|on.call|weekends?|roster|working hours",
        (
            "核对岗位的实际排班和休息安排",
            "核對崗位的實際輪班和休息安排",
            "Check the actual shift and rest schedule",
        ),
        (
            "能否书面确认每周工时、周末值班或夜班频率、是否算加班，以及加班费或补休如何安排？",
            "可否書面確認每週工時、週末值班及夜更頻率、是否算加班，以及加班費或補假安排？",
            "Could you confirm weekly hours, weekend or night duty frequency, whether it counts as overtime, and pay or time off in writing?",
        ),
        (
            "岗位说明、近期脱敏排班表和加班审批或补休制度",
            "職位說明、近期匿名值班表及加班批核或補假安排",
            "Role description, a redacted sample roster and overtime or time-off policy",
        ),
        (
            "若对方只说灵活安排，请主管提供近期排班样例和考勤制度，邮件确认加班认定、补休期限及复核日。",
            "若對方只說靈活安排，請主管提供近期更表樣本及考勤制度，電郵確認加班認定、補假期限及覆核日。",
            "If shifts vary, request a recent sample roster and attendance policy. Confirm overtime treatment, time off and a review date by email.",
        ),
        (
            "常规班次和临时值班，你更希望先确认哪项？",
            "正常輪班和臨時當值，你想先確認哪項？",
            "Which matters more to you, regular shifts or unexpected cover?",
        ),
    ),
    "location": Scenario(
        r"出差|工作地|工作城市|工作地点|办公地|遠端|远程|遙距|居家|异地|異地|常[驻駐]|[驻駐][点點场場]|调岗|調職|调动|調動|通勤|搬迁|搬遷|relocat|mobility|travel|remote work|hybrid work|work location",
        (
            "确认工作地点和调动条件",
            "確認工作地點及調職條件",
            "Confirm work location and transfer terms",
        ),
        (
            "能否在录用函里写明常驻工作地点、出差频率、异地调动条件和费用承担方式？",
            "可否在聘書列明常駐工作地點、出差頻率、異地調職條件及開支安排？",
            "Could the offer specify the work location, travel frequency, transfer conditions and expense coverage?",
        ),
        (
            "岗位说明、劳动合同工作地点条款、出差政策和书面调动通知",
            "職位說明、合約工作地點條款、出差政策和書面調職通知",
            "Job description, work-location clause, travel policy and transfer notice",
        ),
        (
            "若地点未定，先请对方邮件确认常驻地和变更通知期，暂不承诺搬迁。",
            "若地點未定，先請對方電郵確認常駐地及更改通知期，暫不承諾搬遷。",
            "If location is unresolved, request an agreed home base and notice period before committing to a move.",
        ),
        (
            "你需要提前多久知道工作地点会变更？",
            "你需要提前多久知道工作地點變更？",
            "How much notice would you need for a location change?",
        ),
    ),
    "competition": Scenario(
        r"竞业|競業|竞[争爭]限制|禁业|禁止[竞競][爭争]|non.?compet|restrictive covenant",
        (
            "界定竞业限制的范围与补偿",
            "釐清競業限制範圍及補償",
            "Clarify the scope and payment terms of restrictions",
        ),
        (
            "签署前能否书面列出竞业限制的岗位、地域、期限、补偿和解除条件？",
            "簽署前可否書面列出競業限制的職位、地域、期限、補償及解除條件？",
            "Could you specify the restricted roles, area, duration, compensation and release terms in writing before I sign?",
        ),
        (
            "竞业限制协议原文、岗位职责清单及补偿支付约定",
            "競業限制協議原文、職責清單及補償付款條款",
            "Restriction clause, role description and compensation schedule",
        ),
        (
            "若边界含糊，先索取协议草案，请对方圈定具体业务范围，核清前暂缓签署。",
            "若範圍不明，請對方提供協議草稿及具體業務範圍，核清前暫緩簽署。",
            "If unclear, request a draft listing the affected activities and defer signing until review.",
        ),
        (
            "哪些业务范围还需要我们明确？",
            "哪些業務範圍仍要釐清？",
            "Which business activities need clarification?",
        ),
    ),
    "training": Scenario(
        r"培训费|培訓費|服务期|服務期|违约金|違約金|培训协议|training cost|training bond|repayment|service period",
        (
            "先确认培训成本和服务期",
            "先確認培訓費及服務期",
            "Verify training costs and service commitments",
        ),
        (
            "签约前能否提供培训费用凭证，并书面列明服务期和提前离职时的分摊方式？",
            "簽約前可否提供培訓費用憑證，並書面列明服務期及提前離職的分攤方式？",
            "Could you document training costs, service period and any prorated repayment before I sign?",
        ),
        (
            "培训协议、付款发票及费用分摊明细",
            "培訓協議、付款發票及費用分攤明細",
            "Training agreement, invoices and cost breakdown",
        ),
        (
            "若无法列明支出，先请对方提供草案和核对日期，暂不认可扣款。",
            "若未能列明支出，先索取草稿及覆核日期，暫不確認扣款。",
            "If costs are unclear, ask for a draft and a review date before accepting any deduction.",
        ),
        (
            "你想先核对哪笔培训支出？",
            "你想先核對哪項培訓支出？",
            "Which training expense would you like to verify?",
        ),
    ),
    "benefits": Scenario(
        r"公积金|公積金|社保|[五六][险險]|强积金|強積金|年金|福利|股票|股[权權]|期[权權]|保[险險]|年假|医[疗療]|醫療|mpf|stock option|pension|vesting|rsu|benefits?|insurance|annual leave",
        (
            "核实福利生效和离职后的保留条件",
            "核實福利生效及離職後的保留條件",
            "Check benefit eligibility and vesting",
        ),
        (
            "能否书面列明福利项目、生效时间、缴费或归属条件，以及离职后的处理？",
            "可否書面列明福利項目、生效時間、供款或歸屬條件及離職安排？",
            "Could you document benefit start dates, contribution or vesting conditions and what happens on exit?",
        ),
        (
            "福利政策原文、缴费记录或股权授予及归属计划",
            "福利條文、供款紀錄或股權授予及歸屬計劃",
            "Benefits policy, contribution records or grant and vesting schedule",
        ),
        (
            "若政策未定，先核对已有书面权益，把待定福利单列并约复核日期。",
            "若政策未定，先核對書面權益，另列待定福利並約覆核日期。",
            "If benefits are pending, keep them separate from confirmed terms and request a review date.",
        ),
        (
            "你希望先确认哪项福利的生效条件？",
            "你希望先核實哪項福利的生效條件？",
            "Which eligibility rule should we review first?",
        ),
    ),
    "interview": Scenario(
        r"面[试試]|[简簡]历|履[历歷]|自我介[绍紹]|[项項]目[经經][历歷]|[经經][历歷]|作品集|空窗|[应應]届|求[职職]|职业空白|工作成果|背景[调調]查|背[调調]|interview|résumé|resume|portfolio|career gap|experience|background check",
        (
            "用真实经历回应岗位要求",
            "用真實經歷回應職位要求",
            "Connect verified experience to the role",
        ),
        (
            "能否先确认这个岗位最看重的能力，让我用真实经历说明自己的职责、行动和结果？",
            "可否先確認這個職位最重視的能力，讓我用真實經歷說明自己的職責、行動和成果？",
            "Which skill matters most for this role so I can illustrate it with a real example and my own contribution?",
        ),
        (
            "招聘岗位说明、简历对应项目、脱敏作品或可核实的成果记录",
            "招聘職位說明、履歷項目、匿名作品或可核實的成果紀錄",
            "Job description, matching CV project, redacted portfolio sample or verified results",
        ),
        (
            "若缺直接经验，说明差距并展示相关项目或现场小样，不能把团队成果说成个人业绩。",
            "若欠直接經驗，說明差距及展示相關項目或即場示範，不把團隊成果當成個人成績。",
            "If direct experience is missing, state the gap and offer an adjacent project or a practical demonstration.",
        ),
        (
            "请举一个具体例子，你做了什么，怎样验证结果？",
            "請舉一個具體例子，你做了甚麼，如何核實成果？",
            "What did you personally do, and how did you verify the result?",
        ),
    ),
    "role": Scenario(
        r"岗位|崗位|职责|職責|[岗崗][职職]|职级|職級|[岗崗]位描述|工作[内內]容|[晋晉]升|管培|轮岗|輪崗|职[位责]|職位|发展|成[长長]|录用|聘[书書]|入职|入職|招聘|[签簽][约約]|[签簽]字|offer|\bjd\b|\brole\b|responsibilit|job description|promotion|rotation|onboarding",
        (
            "核实岗位职责和考核条件",
            "核實崗位職責及考核條件",
            "Clarify role responsibilities and performance expectations",
        ),
        (
            "决定前能否把岗位职责、汇报对象、工作地点和考核标准写进录用通知？",
            "決定前可否把職責、匯報對象、工作地點和評核標準列入聘書？",
            "Before deciding, could I see the responsibilities, reporting line, work location and performance criteria in the written offer?",
        ),
        (
            "招聘岗位说明、书面录用通知、劳动合同对应条款及考核表",
            "職位說明、書面聘書、僱傭合約條款及評核表",
            "Job description, written offer, contract clause and performance criteria",
        ),
        (
            "若条件仍是口头承诺，请主管邮件确认已批准的事项和答复日，未确认前暂缓签约。",
            "若只有口頭承諾，請主管以電郵確認已批事項及回覆日期，未確認前暫緩簽約。",
            "If terms remain verbal, request approved items and a reply date by email before signing.",
        ),
        (
            "如果岗位描述和实际分工有差异，你最想先确认什么？",
            "如職位描述與實際分工有差異，你想先確認甚麼？",
            "Which part of the role would you clarify first?",
        ),
    ),
    "privacy": Scenario(
        r"婚育|生育|[结結]婚|[怀懷]孕|家人|家庭[情狀状]|[病醫医]史|年[龄齡]|个人隐私|個人私隱|marital|pregnan|family plan|medical history",
        (
            "把面试拉回与工作有关的条件",
            "把面試帶回與工作有關的條件",
            "Return to job-related requirements",
        ),
        (
            "这个问题涉及个人隐私，我可以先了解岗位对到岗时间、排班或出差有哪些具体要求吗？",
            "這涉及個人私隱，可否先說明到職時間、輪班及出差的具體要求？",
            "That is personal. Could we discuss the start date, shifts or travel the role requires?",
        ),
        (
            "岗位说明、排班要求和招聘方书面核验范围",
            "職位說明、輪班要求及招聘方書面核實範圍",
            "Job description, shift requirements and written screening scope",
        ),
        (
            "若继续追问，请招聘方书面说明必要性和用途，暂不提交私人资料。",
            "若再追問，請招聘方書面交代必要性及用途，暫不提交私人資料。",
            "If pressed, request the purpose in writing and hold back personal records.",
        ),
        (
            "哪些岗位要求需要我们先解释？",
            "哪些職位要求需要我們先解釋？",
            "Which requirements should we clarify first?",
        ),
    ),
    "raise": Scenario(
        r"涨薪|漲薪|加薪|调薪|調薪|[涨漲]工[资資]|谈涨幅|salary review|pay rise|pay raise|\ba raise\b",
        (
            "用真实职责变化协商调薪",
            "按實際職責變動商議調薪",
            "Discuss a raise against documented duties",
        ),
        (
            "能否按岗位职责书面列明调薪后的固定底薪、浮动绩效、考核标准和生效时间？",
            "可否按職責書面列明調薪後的固定底薪、浮動績效、考核標準及生效日期？",
            "Could you document the proposed base pay, variable performance pay, review criteria and effective date for this role?",
        ),
        (
            "原岗位说明、职责变化邮件、可核验的绩效记录和薪级标准",
            "原職位說明、職責變動電郵、可核實的表現記錄及薪級標準",
            "Job description, changes to duties, documented results and pay bands",
        ),
        (
            "若预算未批，先邮件约定复核日期、阶段目标和决策人，不把口头承诺算成加薪。",
            "若預算未批，先電郵約定覆核日期、階段目標及決策人，口頭承諾不算加薪。",
            "If the budget is pending, agree a review date, milestones and approver by email. Treat the increase as unconfirmed.",
        ),
        (
            "你会用哪项可核实的成果说明职责变化？",
            "你會用哪項可核實的成果說明職責變化？",
            "What verifiable result would demonstrate a change in your role?",
        ),
    ),
    "general": Scenario(
        r"(?!)",
        (
            "先问清对方提出的具体条件",
            "先問清對方提出的具體條件",
            "Clarify what is being proposed",
        ),
        (
            "方便把具体条件和需要我确认的事项发成书面清单，并约个时间核对吗？",
            "可否把具體條件及要我確認的事項列成書面清單，並約時間核對？",
            "Could you send a written list of the proposed terms and arrange a time to review it?",
        ),
        (
            "对方原话、书面方案及所涉条款的原始记录",
            "對方原話、書面方案及相關條款原文",
            "Original message, written proposal and relevant clauses",
        ),
        (
            "如果暂时不能确定，请先用邮件确认无争议部分和下次核对日期。",
            "若暫未能確認，請先以電郵列明無爭議事項及下次覆核日期。",
            "If details are pending, confirm agreed points and the next review date by email.",
        ),
        (
            "你想先确认哪项条件？",
            "你想先確認哪項條件？",
            "Which term would you clarify first?",
        ),
    ),
}


# Narrow requests take priority over generic words such as "salary" and "job".
_PRIORITY = (
    "deposit",
    "identity_check",
    "keep_working",
    "pay_history",
    "resignation",
    "unpaid_settlement",
    "privacy",
    "confidential",
    "course",
    "metrics",
    "integrity",
    "competition",
    "training",
    "conversion",
    "partial_pay",
    "mobility_terms",
    "annual_bonus",
    "employer",
    "settlement",
    "overtime",
    "raise",
    "probation",
    "bonus",
    "schedule",
    "location",
    "benefits",
    "payroll",
    "salary",
    "interview",
    "role",
)
SENSITIVE_TOPICS = {"pay_history", "identity_check", "confidential", "privacy"}
# Only an authored topic label is kept after a protected turn. On follow-ups
# use the original topic, even when the label contains no trigger words.
_SUMMARY_TOPICS = {
    _normalize(label): topic
    for topic, scenario in SCENARIOS.items()
    for label in scenario.goal
}
_PATTERNS = {
    name: re.compile(SCENARIOS[name].pattern, re.IGNORECASE) for name in _PRIORITY
}
_FOCUS = {
    "mobility": "location",
    "growth": "role",
    "insurance": "benefits",
    "exit": "settlement",
    "pay": "salary",
    "contract": "role",
}
_PRIVATE_PAY = re.compile(
    r"底[线線价價牌]|最低|能接受|不低[于於]|可接受|上家|前[东東]家.{0,8}[薪工]|[现現原前]薪|"
    r"(?:上份|目前|上一家|[现現]在|当前|現時|[过過]往).{0,8}(?:工[资資]|薪|收入)|"
    r"薪酬[證证]明|收入[證证]明|薪[资資]流水|salary history|previous (?:pay|salary)|"
    r"current (?:pay|salary)|minimum pay|walk.away|bottom line|\bfloor\b",
    re.IGNORECASE,
)
_SALARY_REQUEST = re.compile(
    r"[谈談](?:工[资資]|待遇)|[压壓][价價]|期望(?:工[资資]|收入|待遇|薪)|[报報][价價]|薪酬|[谈談]薪|[预預]算|"
    r"(?:HR|人[事资資]|招聘|面[试試]).{0,28}(?:流水|[税稅][单單]|工[资資][条條])|"
    r"negotiat|counteroffer|pay range|expected salary",
    re.IGNORECASE,
)
_TIPS = {
    "keep_working": (
        "先确认本人仍想工作。同步留存排班、到岗和书面指令，只陈述实际情况，别把收件写成辞职申请。",
        "先確認仍有工作意願。保留更表、到崗及書面指示，僅陳述事實，收件不等於申請辭職。",
        "Confirm your intention to stay. Keep rosters, attendance and instructions. Acknowledge receipt separately from any resignation.",
    ),
    "pay_history": (
        "先请招聘方说明为何需要原始流水及替代方式。现薪和谈判底线无需主动披露。",
        "先問招聘方為何需要原始流水及替代做法。無須主動透露現薪及談判底線。",
        "Ask why original records are needed and what alternatives exist. Keep previous pay and your minimum private.",
    ),
    "identity_check": (
        "未确认用途、必要性、保存期限和授权接收人前，先不发原图、卡号或验证码。",
        "未確認用途、必要性、保存期限及獲授權收件人前，暫不發送原圖、卡號或驗證碼。",
        "Hold back original images, card details and codes until need, purpose, retention and authorization are verified.",
    ),
    "salary": (
        "先问岗位预算和固定薪资区间，不主动透露现薪或个人底线。口头方案请对方书面确认。",
        "先問職位預算及固定薪酬範圍，不主動透露現薪或個人底線。口頭方案請對方書面確認。",
        "Ask for the budget and fixed range first. Keep past pay and your minimum private. Request written terms.",
    ),
    "interview": (
        "按真实情境、任务、个人行动和结果来讲，说明如何核实。没做过的部分直接说明，不编数字。",
        "按真實情境、任務、個人行動及結果說明，交代如何核實。未做過的部分如實說明，不編造數字。",
        "Use a real situation, task, your own actions and a verifiable result. Acknowledge gaps without inventing figures.",
    ),
    "confidential": (
        "只用获准公开的材料，隐去身份、客户、金额和联系方式，先问清用途与接收人。",
        "只用獲准公開的材料，遮蓋身份、客戶、金額及聯絡方式，先問清用途及收件人。",
        "Use authorized examples only. Remove names, clients, amounts and contact details. Verify the purpose and recipient.",
    ),
    "resignation": (
        "只确认真实的离职原因，先核对发起人、补偿、付款日和放弃条款，收件与同意分开。",
        "只確認真實離職原因，先核對發起人、補償、付款日和放棄條款，收件及同意分開。",
        "Check who initiated the exit, the real reason, compensation, payment date and any waiver. Separate receipt from consent.",
    ),
    "employer": (
        "分别核实签约、管理和发薪单位、工作地点与币种。只凭公司注册地不能判断适用规则。",
        "分別核實簽約、管理及出糧單位、工作地點與幣種。只憑公司註冊地不能判斷適用規則。",
        "Verify the employer, supervisor, payer, work site and currency separately. Registration alone does not settle which rules apply.",
    ),
    "overtime": (
        "按日期区分排班、实际工作与休息，列出未核实的工时或款项，不先承认已结清。",
        "按日期分開更表、實際工作及休息，列出未核實工時或款項，未核清不確認結清。",
        "Separate scheduled time, hours worked and breaks by date. Flag disputed time or pay before confirming settlement.",
    ),
    "general": (
        "先问清具体条件，用原始记录逐项核对，再请对方书面确认。未核实前不承诺或签字。",
        "先問清具體條件，按原始記錄逐項核對，再請對方書面確認。未核實前不承諾或簽署。",
        "Clarify the proposed terms, compare the original records and request written confirmation before committing.",
    ),
}
_ALIAS_TIP = {
    "integrity": "interview",
    "course": "interview",
    "metrics": "interview",
    "privacy": "confidential",
    "raise": "salary",
    "settlement": "resignation",
}


# A spoken location constraint can name cities, never an arbitrary substring.
# This vocabulary is only for rehearsal, not a list of supported legal regions.
_CITY_LABELS = (
    ("北京", "北京", "Beijing"),
    ("上海", "上海", "Shanghai"),
    ("天津", "天津", "Tianjin"),
    ("广州", "廣州", "Guangzhou"),
    ("深圳", "深圳", "Shenzhen"),
    ("香港", "香港", "Hong Kong"),
    ("澳门", "澳門", "Macau"),
    ("珠海", "珠海", "Zhuhai"),
    ("佛山", "佛山", "Foshan"),
    ("东莞", "東莞", "Dongguan"),
    ("中山", "中山", "Zhongshan"),
    ("惠州", "惠州", "Huizhou"),
    ("江门", "江門", "Jiangmen"),
    ("肇庆", "肇慶", "Zhaoqing"),
    ("汕头", "汕頭", "Shantou"),
    ("杭州", "杭州", "Hangzhou"),
    ("宁波", "寧波", "Ningbo"),
    ("苏州", "蘇州", "Suzhou"),
    ("南京", "南京", "Nanjing"),
    ("无锡", "無錫", "Wuxi"),
    ("合肥", "合肥", "Hefei"),
    ("武汉", "武漢", "Wuhan"),
    ("长沙", "長沙", "Changsha"),
    ("成都", "成都", "Chengdu"),
    ("重庆", "重慶", "Chongqing"),
    ("厦门", "廈門", "Xiamen"),
    ("福州", "福州", "Fuzhou"),
    ("青岛", "青島", "Qingdao"),
    ("济南", "濟南", "Jinan"),
    ("郑州", "鄭州", "Zhengzhou"),
    ("西安", "西安", "Xi'an"),
    ("大连", "大連", "Dalian"),
    ("沈阳", "瀋陽", "Shenyang"),
    ("南宁", "南寧", "Nanning"),
    ("南昌", "南昌", "Nanchang"),
    ("昆明", "昆明", "Kunming"),
    ("新加坡", "新加坡", "Singapore"),
    ("伦敦", "倫敦", "London"),
    ("纽约", "紐約", "New York"),
    ("悉尼", "悉尼", "Sydney"),
    ("东京", "東京", "Tokyo"),
    ("台北", "台北", "Taipei"),
)
_CITY_ALIASES = {word.casefold(): names for names in _CITY_LABELS for word in names}
_CITY_ALIASES.update(
    {
        alias: _CITY_ALIASES[name]
        for alias, name in {
            "macao": "澳门",
            "hongkong": "香港",
            "hk": "香港",
            "xi’an": "西安",
            "xian": "西安",
        }.items()
    }
)
_CITY_TERM = (
    "(?:"
    + "|".join(re.escape(name) for name in sorted(_CITY_ALIASES, key=len, reverse=True))
    + ")"
)
_LOC_PREFIX = re.compile(
    r"(?:只(?:能|肯|想|会|會|愿意?|願意?)?|仅(?:限于?|能)?|僅(?:限於?|能)?)\s*"
    r"(?:(?:能|愿意|願意)?(?:接受|考[虑慮]|[选選][择擇]?|同意|去|留|限定|固定))?"
    r"\s*(?:[办辦]公地[点點]?|工作地[点點]?|工作城市|地[点點])?\s*(?:固定)?(?:在|于|於|[为為]|是|常[驻駐]|[驻駐]|[:：])?\s*"
    r"|\bonly\s+(?:(?:want to |willing to |able to )?(?:accept|consider|work|be based|stay|working)\s+)?(?:in\s+)?",
    re.IGNORECASE,
)
_LOC_CHOICE = re.compile(
    rf"(?P<city>{_CITY_TERM})\s*(?:市)?(?=$|[\s、,，。.!！?？/;；或及和与與）)]|上班|办公|辦公|工作|常驻|常駐|本地|任职|任職|入职|入職|这两地|兩地|两地|但|可[是却]|而合同)",
    re.IGNORECASE,
)
_LOC_JOIN = re.compile(
    r"\s*(?:、|,|，|/|或(?:者)?|及|和|与|與|\bor\b|\band\b)\s*", re.IGNORECASE
)


def _workplaces(text: str, i: int) -> str:
    value = _normalize(text)
    for prefix in _LOC_PREFIX.finditer(value):
        if re.search(
            r"(?:不|非|并非|並非|不是|并不是|not)\s*$",
            value[: prefix.start()],
            re.IGNORECASE,
        ):
            continue
        names = []
        offset = prefix.end()
        while len(names) < 4:
            match = _LOC_CHOICE.match(value, offset)
            if not match:
                break
            label = _CITY_ALIASES[match["city"].casefold()][i]
            if label in names:
                break
            names.append(label)
            joiner = _LOC_JOIN.match(value, match.end())
            if not joiner:
                break
            offset = joiner.end()
            if joiner.group().strip() not in {",", "，"} and (
                len(names) == 4 or not _LOC_CHOICE.match(value, offset)
            ):
                # Do not silently narrow a list containing an unrecognized city.
                return ""
        if names:
            return ("或", "或", " or ")[i].join(names)
    return ""


def _topics(text: str) -> list[str]:
    text = _normalize(text)
    found = [name for name, pattern in _PATTERNS.items() if pattern.search(text)]
    if (not found or set(found) <= {"role", "interview"}) and _workplaces(text, 0):
        found.insert(0, "mobility_terms")
    # A withdrawal request is not evidence that no resignation was submitted.
    if "keep_working" in found and re.search(
        r"反悔|撤回|[已曾].{0,6}(?:[提交遞递簽签]|[发發]出).{0,9}(?:[辞辭][职職]|[离離][职職])|已[辞辭][职職]|already resigned",
        text,
        re.IGNORECASE,
    ):
        found.remove("keep_working")
        if not found:
            found.append("general")
    if (
        "pay_history" in found
        and "partial_pay" in found
        and not re.search(
            r"上份|上家|前公司|原[单單]位|面[试試]|招聘|前[东東]家|核薪|入[职職]", text
        )
    ):
        found.remove("pay_history")
    if (
        "overtime" in found
        and "schedule" in found
        and re.search(
            r"周末|週末|周[六日天]|星期[六日天]|休息日|[轮輪]值|weekend",
            text,
            re.IGNORECASE,
        )
    ):
        found.remove("schedule")
        found.insert(found.index("overtime"), "schedule")
    partial_role = re.search(
        r"只[参參][与與]|[并並]非我|[没沒]有主[导導]|[团團][队隊]成果|partial contribution",
        text,
        re.IGNORECASE,
    )
    if (
        "interview" in found
        and partial_role
        and not {
            "integrity",
            "course",
            "metrics",
            "privacy",
            "confidential",
            "deposit",
        }.intersection(found)
    ):
        found.insert(0, "integrity")
    if not found and re.search(
        r"工作[条條]件|[职職][务務]|職務|[入到][职職][时時][间間]|招聘要求|合同|合[约約]|agreement|contract",
        text,
        re.IGNORECASE,
    ):
        found.append("role")
    if _PRIVATE_PAY.search(text) or _SALARY_REQUEST.search(text):
        if "salary" in found:
            found.remove("salary")
        position = next(
            (i for i, t in enumerate(found) if t in {"payroll", "interview", "role"}),
            len(found),
        )
        found.insert(position, "salary")
    return found


def advise(
    text: str,
    lang: str = "zh-CN",
    *,
    history: tuple[str, ...] = (),
    material: str = "",
    focus: str = "",
) -> dict[str, str]:
    """Pure coaching advice for one worker utterance; history is oldest first."""
    i = (
        1
        if lang in {"zh-HK", "zh-TW", "zh-Hant"}
        else 2
        if lang.startswith("en")
        else 0
    )
    topics = _topics(text)
    focus = _FOCUS.get(focus, focus)
    if not topics and focus in _PATTERNS:
        topics = [focus]
    if not topics:
        for prior in reversed(history):
            summary = _SUMMARY_TOPICS.get(_normalize(prior.strip()))
            topics = [summary] if summary else _topics(prior)
            if topics:
                break
    topics = topics or _topics(material) or ["general"]
    topic = topics[0]
    scenario = SCENARIOS[topic]
    tip = _TIPS.get(_ALIAS_TIP.get(topic, topic), _TIPS["general"])[i]
    say = scenario.say[i]
    proof = scenario.proof[i]
    plan_b = scenario.alternative[i]
    if topic == "employer" and (cities := _workplaces(text, i)):
        say = (
            f"能否在合同中将固定工作地点限定为{cities}，写明签约主体、发薪主体及币种，地点变更须提前协商一致并书面确认？",
            f"可否在合約中將固定工作地點限定為{cities}，列明簽約僱主、發薪方及幣種，地點變動須事先協商一致並書面確認？",
            f"Could the contract limit the work location to {cities}, name the employer, payer and currency, and require prior mutual written agreement for relocation?",
        )[i]
        plan_b = SCENARIOS["mobility_terms"].alternative[i]
    elif topic in {"mobility_terms", "location"} and (cities := _workplaces(text, i)):
        say = (
            f"能否修改合同，将固定工作地点限定为{cities}，任何调动都须提前协商一致并书面确认？",
            f"可否修改合約，將固定工作地點限定為{cities}，任何調動均須提前協商一致並書面確認？",
            f"Could the contract limit the work location to {cities} and require prior mutual written agreement for any change?",
        )[i]
        proof = SCENARIOS["mobility_terms"].proof[i]
        plan_b = SCENARIOS["mobility_terms"].alternative[i]
    if topic == "salary" and (
        _PRIVATE_PAY.search(_normalize(text))
        or protected(text, material, *history)
        or re.search(r"流水|税单|稅單|payslip|statement", text, re.IGNORECASE)
    ):
        say = (
            "我暂不报个人底价或现薪，能否先书面说明岗位薪资预算区间、固定底薪和浮动条件？",
            "我暫不提供個人底價或現薪，可否先書面說明職位薪酬預算範圍、固定底薪及浮動條件？",
            "Could you first share the budgeted range, fixed pay and variable terms in writing while I keep previous pay and my minimum private?",
        )[i]
        plan_b = (
            "若仍追问底价，先暂停报价，请招聘方先提供书面预算区间和固定薪资结构，核对职责后再决定是否继续。",
            "若仍追問底價，暫停報價，請招聘方先提供書面預算範圍及固定薪酬結構，核對職責後再決定。",
            "If pressed for your minimum, pause quoting. Request a written budget range and fixed pay structure and review the duties before proceeding.",
        )[i]
    if topic not in {"salary", "raise", "pay_history"} and _PRIVATE_PAY.search(
        _normalize(text)
    ):
        tip += (
            " 现薪和个人底线只留给自己。",
            " 現薪及個人底線只留給自己。",
            " Keep prior pay and your minimum private.",
        )[i]
    for secondary in topics[1:]:
        if topic in {
            "keep_working",
            "identity_check",
            "pay_history",
            "partial_pay",
            "annual_bonus",
            "mobility_terms",
        }:
            break
        if secondary in {"interview", "role", "salary", "payroll"}:
            continue
        if {topic, secondary} <= {"resignation", "settlement"}:
            continue
        if {topic, secondary} <= {"overtime", "schedule"}:
            continue
        if {topic, secondary} <= {"unpaid_settlement", "settlement"}:
            continue
        proof += ("。另核对", "。另核對", ". Also verify ")[i] + SCENARIOS[
            secondary
        ].proof[i]
        break
    return {
        "topic": topic,
        "goal": scenario.goal[i],
        "say": say,
        "question": scenario.challenge[i],
        "tip": tip,
        "evidence": proof,
        "plan_b": plan_b,
    }
