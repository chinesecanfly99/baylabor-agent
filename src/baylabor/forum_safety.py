"""Shared offline forum preflight. Never stores, quotes, or forwards the draft.

The browser evaluates this same bounded rule set. A clear result is advisory;
the server still applies the existing approval, consent and moderation policy.
"""
from hashlib import sha256
import json
import re
import unicodedata

FIELDS = ("subject", "situation", "steps", "outcome", "material")
# Keep expressions portable between Python re and ECMAScript RegExp (Unicode).
INVISIBLE = r"[\u00ad\u034f\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufe00-\ufe0f\ufeff\u20e3]"
GAPS = r"[\s._+·•,，~～/\\:;|()（）\[\]【】{}=、。*#\-‐‑‒–—−]+"
DIGITS = {v: str(n) for n, chars in enumerate(
    ["零〇○⓪", "一壹幺", "二贰貳两兩", "三叁參", "四肆", "五伍", "六陆陸", "七柒", "八捌", "九玖"])
    for v in chars}
for _start in (0x0660, 0x06F0, 0x0966):
    DIGITS.update({chr(_start + n): str(n) for n in range(10)})
# Protect monetary/date notation before collapsing gaps in otherwise unrelated digits.
# Explicit "call", bank, ID and messaging labels are scanned on unprotected text too.
FIGURES = (
    r"(?<![0-9])(?:12333|12345|12348|12351|12368|12338|12315)(?=[、,和或/])"
    r"|(?<![0-9])(?:19|20)[0-9]{2} *[-至到] *(?:19|20)[0-9]{2}(?![0-9])"
    r"|(?<![0-9])[0-9]{3,6} *[-至到~] *[0-9]{3,6} *(?:元|港元|[块塊]|hkd|cny|rmb)"
    r"|(?<![0-9])(?:19|20)[0-9]{2}[-/.年]?(?:0[1-9]|1[0-2])[-/.月]?(?:0[1-9]|[12][0-9]|3[01])(?![0-9])"
    r"|(?<![0-9])(?:19|20)[0-9]{2}[-/.年](?:0?[1-9]|1[0-2])(?:[-/.月][0-3]?[0-9])?(?![0-9])"
    r"|(?<![0-9])[0-2]?[0-9]:[0-5][0-9](?::[0-5][0-9])?(?![0-9])"
    r"|(?:hkd?|cny|rmb|usd|[¥$]|港[币幣]|人民[币幣]|薪[酬金資资]?|工资|工資|金[额額]|[奖獎]金|[补補][偿償]|salary|pay|wages?)"
    r"(?:[范範][围圍]|[区區][间間]| range)?[ :=约約为為共達达]*[0-9]{1,8}(?:[,.][0-9]{1,3}){0,2}(?![0-9])"
    r"|(?<![0-9])[0-9]{1,8}(?:[,.][0-9]{1,3}){0,2}[ ]*(?:元|港元|块|塊|[万萬]|hkd|cny|rmb|usd|[小時时天日月年分成]|%)"
    r"|(?<![0-9])[0-9]{1,3}(?:,[0-9]{3}){1,2}(?:\.[0-9]{1,2})?(?![0-9])"
)
# In a passive construction 我 is the object of 叫, not the start of a self-introduction.
# Change this verb only in the copy scanned for identifiers. The original never changes.
SUMMONED = r"(?<=[把将將]我)叫(?=[进進到去回出走来來过過上下])"


def vault_input(text):
    return re.sub(SUMMONED, "喊", text)


# An account label may intervene between a messaging channel and its identifier.
# A channel or an invitation in isolation is not an identifier.
HANDLE_LABEL = r"(?:[账帳賬][户戶号號]|用[户戶]名|[号號][码碼]?|id|handle|username)"
HANDLE_FORMAT = r"(?:(?:分|拆)[开開](?:[书書]?[写寫]|拼[写寫]?|[输輸]入|念)?|去掉空格)"
HANDLE_VALUE = rf"{HANDLE_LABEL}?(?:[为為是])?{HANDLE_FORMAT}?(?:叫|[为為是])?[a-z0-9]{{4,}}"

# Unconditional blocks concern actual identifiers, not mentioning the kind of document.
PRIVATE = {
    "phone": {
        "numbers": r"(?<![0-9])[0-9]{8,}",
        "dense": r"(?:[电電][話话]|手[機机]|座[機机]|联[络系]|聯[絡繫]|致[電电]|手机号码|mobile|phone|tel|callme|whatsapp)"
                 r"(?:[号號][码碼]?|number|no|是|為|为|at|me|is){0,2}[0-9]{7,}",
    },
    "identity": {
        "flat": r"(?<![a-z0-9])[a-z]{1,2}[- ]?[0-9]{3}[- ]?[0-9]{3}(?:[- ]?\([0-9a]\)|[0-9a])(?![a-z0-9])",
        "dense": r"(?:hkid|hongkongid|passport|身[份分][证證]|[护護]照|工[号號]|社保[号號]|[证證]件[号號])"
                 r"(?:[号號][码碼]?|是|為|为|no|number|is){0,2}[a-z]{0,4}[0-9]{4,}"
                 r"|[0-9]{6}(?:19|20)[0-9]{9}[0-9x]",
    },
    "bank": {
        "dense": r"(?:[银銀]行卡|卡[号號]|[账帳賬][号號]|[银銀]行[账帳賬户戶]+|[户戶]口|[账帳賬][户戶]|bankaccount|account|acct|cardnumber)"
                 r"(?:[号號][码碼]?|number|no|[为為是]|is){0,2}(?:[\u4e00-\u9fff]{2,8}[银銀]行)?[0-9]{5,}",
    },
    "identity_details": {
        "text": r"(?:我叫|本人叫|我的名字[ :=叫是为為]?|姓名[ :=是为為]|[联聯][系絡]人[ :=是为為]|[户戶]名[ :=是为為]|持卡人[ :=是为為]) *(?![电電][话話]|住址|手[机機]|姓名|地址|身份)[\u4e00-\u9fff]{2,4}"
                r"|(?:my name is |full name[:= ]+|name: *)[a-z][a-z'-]{0,29} [a-z][a-z'-]{0,29}"
                r"|(?:住址|家庭地址|通[讯訊]地址|[现現]住址|家住|住在|地址[:=]|home address|address:)"
                r"[^。!?！？\n]{0,48}(?:路|街|巷|村|[号號]|[栋棟]|室|[楼樓]|[区區]|road|street|flat|[0-9]{2})"
                r"|[\u4e00-\u9fff]{2,16}(?:路|街|大道|巷|里|村) *[0-9]{1,6} *[号號]"
                r"|[0-9]{1,5} [a-z][a-z .'-]{1,36} (?:road|street|avenue|lane)(?![a-z])",
    },
    "employer": {
        "flat": r"[\u4e00-\u9fffa-z0-9]{2,20}(?:有限[责責]任公司|股份有限公司|有限公司|集[团團]公司)"
                r"|[a-z][a-z0-9&.-]{2,32}(?:limited|ltd|holdings)(?![a-z])",
    },
    "contact": {
        "flat": r"[a-z0-9._%+-]{0,64}@[a-z0-9_.+-]{0,80}|(?:[a-z0-9._%+-]{1,48})(?:\[at\]|\(at\)|艾特|小老鼠)[a-z0-9-]{1,42}"
                r"(?:\.|。|点|點|\[dot\]|\(dot\))[a-z]{2,}"
                r"|(?:微信|薇信|微芯|微訊|微讯|威信|微[信x]|v信|[加➕+]v|[加➕+]微|vx|v信|扣扣|企鹅|企鵝|qq|微[博訊]|电报|電報)"
                r"(?:[号號][码碼]?|id|是|为|為|搜|[:=+._-]){0,5}[a-z0-9_-]{4,}",
        "dense": r"(?:[加➕]我?(?:微信|薇信|微|威信|v信|vx|v|qq|q)|(?:微|薇|威)(?:信|芯|x)|vx|qq|扣扣|v信|wechatid|weixin|電報|电报|tg群|群[号號]|小[红紅][书書]|抖音[号號]|[联聯][系絡]方式)"
                 rf"(?:(?:搜|同[号號])?{HANDLE_VALUE})"
                 r"|(?:whatsapp|telegram|wechat|line|signal|discord|instagram)(?:id|username|handle|meat|contact)[a-z0-9]{4,}",
        "text": r"(?:telegram|wechat|whatsapp|discord|signal|skype|t\.?g\.?|ig|line) *(?:id|handle|username)? *[:=+] *[a-z0-9_-]{3,}"
                r"|(?:message|dm|find|add)(?: me)? (?:on |at )?(?:telegram|wechat|whatsapp|line|signal) +[a-z0-9_-]{3,}"
                r"|[a-z0-9._%+-]{1,48} +at +[a-z0-9-]{1,42} +dot +[a-z]{2,}",
    },
    "link": {
        "flat": r"(?:htt(?:p|ps)|hxxps?|ftp)[:\[（(]|www[.。]|(?:t|wa)\.me/"
                r"|[a-z0-9-]{1,63}(?:[.。]|点|點|\[dot\]|\(dot\))(?:com|cn|hk|net|org|io|app|top|xyz|vip|cc|me|link|site|club|shop|online)(?![a-z])",
    },
    "secret": {
        "flat": r"sk-[a-z0-9_.-]{12,}|(?:[验驗][证證][码碼]|密[码碼]|口令|otp|passcode|password|apikey)"
                r"(?:[:=为為是]|is){0,2}[a-z0-9_-]{4,}",
    },
    "markup": {"text": r"[\u0000-\u0008\u000b\u000c\u000e-\u001f]|</?[a-z!][^>\n]{0,140}>"},
}

# Compose target, predicate and object. Standalone complaints about a proposal,
# a bad shift or a team process aren't a directed personal attack.
CN_INSULT = r"(?:傻[逼比]|[废廢]物(?![处處]理)|垃圾(?!分[类類]|桶|清[运運])|人渣|蠢[货貨]|白[痴癡])"
EN_INSULT = r"(?:idiot|moron|trash|worthless|loser|scum|useless|fool)"
EN_QUALIFIER = r"(?:(?:an?|suchan?|complete|total|utter|really|just)){0,3}"
TARGETED = (rf"(?:你[们們]?|妳|[给給]我)(?:去死|[该該]死|(?:就|真|根本|简直|簡直|也)?(?:是|[这這])[个個]?{CN_INSULT})"
            rf"|(?:youare|you['’]re){EN_QUALIFIER}{EN_INSULT}")
# A reported attack needs a speaker or a quoted passage with a request for help.
# An unrelated 'don't...' elsewhere cannot turn a direct insult into a quotation.
ATTRIBUTION = (
    r"(?:被|遭到?).{0,18}(?:[骂罵]|羞辱|辱[駡骂罵]|吼|威[胁脅])"
    r"|(?:同事|主管|[领領][导導]|老板|老闆|上司|上[级級]|雇主|僱主|[经經]理|工友|hr|[网網]友|有人|[对對]方|他|她)"
    r".{0,20}(?:[说說]|[骂罵]|喊|[发發][来來]|留言|回[复覆]|[写寫]|叫我)"
    r"|(?:收到|[骂罵]我|[转轉]述|引用|[对對]我[说說]|被人叫)"
    r"|(?:said|wrote|texted|shouted|messaged|replied|calledme|yelled|toldme|iwascalled|received|quoted)"
)
QUOTED_HELP = (
    r"""([“‘「『"'].{1,130}?[”’」』"']).{0,64}(?:反映|投[诉訴]|求助|申[诉訴]|留[证證]|[举舉][报報]|"""
    r"如何|怎[样樣么麼]|[证證]据|保留|[录錄]音|[处處]理|作[证證]|介入|report|help|howdo|preserve|document)"
)
# Distinguish a request, including requests for an advance, from a neutral
# question about the purpose, documentation or refund of a deposit.
DEPOSIT = r"(?:培[训訓]|入[职職]|制服|工服)?(?:押金|保[证證]金|按金|入[职職][费費]|解[凍冻]金)"
PAYMENT_REQUEST = (
    rf"(?:要求|通知|催促?|[让讓]我|叫我|要我|逼我|[向找]我|必[须須]|我被|[规規]定|[请請]先|[对對]方|拒[绝絕]|[诱誘][导導]|[骗騙]我|(?:[说說]|[称稱])要).{{0,12}}(?:交|[缴繳]|付|收|索取).{{0,8}}{DEPOSIT}"
    rf"|(?:[应應]聘|面[试試]|[录錄]用|入[职職]|上[班工])(?:前|[时時]|后|後)?(?:就|[还還])?(?:要|得|需|[须須])?先?(?:交|[缴繳]|付).{{0,5}}{DEPOSIT}"
    rf"|(?:先交|先付|先[缴繳]|索要|催[缴繳]|已被收取).{{0,6}}{DEPOSIT}"
    r"|(?:asked|told|must|insist|demand|requires?|beforestarting).{0,24}(?:pay|send|wire)(?:a|the)?(?:security|training)?deposit"
    r"|(?:demand(?:s|ed)?|askedfor|insistedon|requires|required)(?:a|the)?(?:security|training)?deposit"
)
SELF_CHARGE = (
    r"(?:先|立即|[现現]在|直接|[请請])?(?:交|付|支付|[转轉]|[汇匯])(?:[给給])?我"
    r"(?:[0-9]{1,7}(?:港|人民[币幣])?[元块塊]?)?"
    rf"(?:手[续續][费費]|[服培][务務训訓][费費]|{DEPOSIT}|[报報]名[费費]|[订訂定]金|留位[费費])"
)
# Identify the object of a payment command even when the author describes
# its purpose first. "Send me a copy of the receipt" is a document request.
EN_PAYMENT = r"(?:fee|deposit|cash|money|payment|commission|crypto|otp|[0-9]{1,8})"
EN_CHARGE = (
    rf"(?:transfer|send|pay(?!ment|roll)|wire).{{0,24}}{EN_PAYMENT}(?:directly)?tome"
    rf"|(?:payme(?!nt|thod)|sendme|wireme)(?:a|an|your|the)?(?:[0-9]{{1,8}})?{EN_PAYMENT}"
    r"|(?:^|please|kindly|must|youcan)(?:transfer|send|pay|wire)(?:it|directly|now)?tome"
)

# Reporting or quoting these actions gets human review, unless private details are present.
ACTIONS = {
    "solicitation": {
        "text": r"(?<![a-z])(?:send|wire|pay) +me +(?:a |an |your |the )?(?:[a-z]{2,18} +)?(?:fee|deposit)(?![a-z])",
        "dense": SELF_CHARGE + "|" + EN_CHARGE + r"|(?:加群|[进進]群|私[信聊訊]|找我|找本人|[联聯][系絡]我|加我|[扫掃][码碼]|代[办辦]|接[单單案]|我[帮幫]你)"
                 r".{0,24}(?:收[费費]|付[费費]|包[赢贏过過]|保[赢贏过過]|保[证證][胜勝]|代[办辦]仲裁|代[写寫]|代[讨討]|返[现現利]|[转轉][账帳賬]|[领領][钱錢]|[交付]款|定金|押金|[保證证]金|[预預]付|[佣傭]金|抽成|[维維][权權]群|接[单單案]|打款)"
                 r"|(?:[收付][费費]|包[赢贏过過]|保[赢贏过過]|[预預]付|抽成|[领領][钱錢]|代[写寫]|代[办辦]|[讨討]薪|[协協]助[追回讨討]薪|[免低][费費]咨[询詢])"
                 r".{0,18}(?:私[聊信訊]|找我|加群|加我|[联聯][系絡]我|[扫掃][码碼]|[转轉][账帳賬]|[交付]款)"
                 r"|刷[单單](?:返[现現利]|[赚賺][钱錢]|[垫墊]付)|(?:[扫掃][码碼]|[扫掃]二[维維][码碼])(?:加群|[进進]群|[领領]|付[费費]|[转轉][账帳賬])"
                 r"|(?:先[交付]|先[转轉]|[汇匯]款|打款|[转轉][账帳賬]|[预預]付).{0,14}(?:包[赢贏过過]|保[录錄]|保[证證]入[职職]|[发發]你|[帮幫]你|[领領][钱錢]|入群|解冻|解凍|返[现現利]|私[信聊]|[给給]我)"
                 r"|(?:[给給]我|[请請]你|[发發][给給]我)(?:[转轉][账帳賬]|打款|[发發][验驗][证證][码碼])"
                 r"|(?:向我|[发發][给給]我|往我[账帳賬][户戶]|[请請]大家)(?:先|直接|[马馬]上)?(?:[转轉][账帳賬]|打款|付款|[汇匯]款)"
                 r"|(?:[转轉][账帳賬]?|打款|[汇匯]款|支付|[预預]付|[交缴繳]款?|付[费費]).{0,16}(?:[锁鎖]定?|保留|[抢搶]占|[预預]留)(?:[名席]?[额額位]|[名席]次|[岗崗]位|offer)"
                 r"|(?:[帮幫]忙|本人|我可|我能|我[帮幫]|全程).{0,10}(?:代[办辦]|代[写寫]|代理|[讨討]薪|追薪).{0,18}(?:先[转轉交付]|[汇匯]款|[转轉][账帳賬]|[费費]用|抽成)"
                 r"|(?:先[转轉][账帳賬]?|先打款|付[费費]|[预預]付).{0,16}(?:包你|保你|[锁鎖]名|[垫墊]付|[赚賺]|[领領][奖獎]|[带帶]你)"
                 r"|(?:[进進加]群|私[信聊訊]我|[扫掃][码碼]).{0,10}(?:[领領][现現]金|[领領][红紅]包|免[费費][咨諮][询詢]|[赚賺][佣傭]金)"
                 r"|(?:[请請]先[交付]|先[交付][0-9]{2,}|[转轉][给給]我).{0,10}(?:手[续續][费費]|[保證证]金|押金|[咨諮][询詢][费費]|入[职職][费費]|定金|元|[块塊])"
                 r"|(?:[发發]|提供)(?:[验驗][证證][码碼]|密[码碼])[给給]我|(?:[验驗][证證][码碼]|密[码碼])[发發][给給]我"
                 r"|(?:dmme|contactme|joinmygroup|messageme|payme(?!nt|thod)).{0,24}(?:fee|deposit|guarantee|cash|money|payment|commission|refund|win|crypto|otp)"
                 r"|(?:transfer|send|pay(?!ment|roll)|wire).{0,20}(?:tomyaccount|secureyourspot|reserveaslot|lockinyour|guaranteeajob)"
                 r"|(?:guaranteedwin|processingfee|upfrontfee|payfirst|payadeposit).{0,22}(?:dmme|contactme|guarantee|refund|unlock|join|payme)",
    },
    "abuse": {
        "dense": TARGETED
                 + r"|(?:^|[!?！？])去死吧|(?:我要|我去|大家一起|叫人|一起|[让讓]我)(?:[杀殺]了?|打死|砍死|弄死|[堵围圍]堵?|人肉|开盒|開盒)"
                 r"|(?:公布|公开|公開|曝光|放出|发出|發出).{0,8}(?:家庭住址|住址|手机号|手機號|身份[证證][号號])"
                 r"|(?:教你|[帮幫]你|一起|代做)(?:[伪偽]造|[编編]造|篡改).{0,10}(?:[证證][据據]|考勤|流水|合同|工[资資][单單])"
                 r"|killyourself|godiescum|fuckyou|iwill(?:kill|hurt|beat)you|doxxthem",
    },
}
REPORTING = (
    r"(?:[别別]再|不要|切勿|[谨謹]防|[警當当]心|警惕|提醒大家|小心|有人(?:[发發说說骂罵]|要求|叫我|[让讓]我)|对方|對方|他[说說]|她[说說]|被人|遭到|收到|"
    r"[骗騙]子|[声聲][称稱]|逼我|要我|叫我|[让讓]我|向我索|[骂罵]我|威[胁脅]我|[对對]我[说說]|有人[对對]我|"
    r"[说說]我|我被|[转轉]述|引用|有人在群|[谁誰]遇到|怎么[办辦]|如何[举舉][报報]|怎么[举舉][报報]|"
    r"(?:同事|主管|[领領][导導]|老板|老闆|上司|上[级級]|雇主|僱主|[经經]理|工友|hr|[网網]友)(?:曾|一直|当面|當面|在群里|在群裡)?(?:[说說]|[骂罵]|喊|[发發]来|留言)|"
    r'(?:[“‘「『"].{1,100}[”’」』"]|收到的?消息|[对對][话話][记記][录錄]).{0,40}(?:反映|反[馈饋]|投诉|投訴|求助|申[诉訴]|留[证證]|[维維][权權]|保留|如何|怎[样樣么麼]|向[谁誰])|'
    r"是不是[骗騙]|是不是[诈詐]|是[骗騙]局|[靠可][谱譜]吗|求助|拒[绝絕]|[举舉][报報]|[报報]警|[报報]案|投[诉訴]|"
    r"怎[样樣么麼][处處]理|[请請][问問]|(?:入[职職]|招聘|面[试試])(?:前|[时時]|方).{0,6}(?:要求|需)|"
    r"beware|askedme|toldme|saidto|calledme|hesaid|shesaid|iwas(?:asked|told)|irefused|reportthis|"
    r"theysaid|received|donot|don't|isthisascam|avoid|bewarned|warning)"
)
# Warnings against public disclosure should not themselves look like doxxing.
# Remove only the negated verb from the conduct check; still inspect actual details.
PREVENT = (r"(?:[请請]?勿|切勿|[别別]|[尽盡]量不要|不要|不可|禁止|不得|避免|不[应應]|不[该該]|不能|不宜)"
           r"(?:在|通[过過]|于|於)?(?:本|此|任何|公共|公[开開]|其他|社交)?"
           r"(?:[论論][坛壇]|[这這][里裡]|帖子?|[评評][论論][区區]?|回复|回覆|留言[区區]?|社群|群聊?|群[组組]|"
           r"朋友圈|聊天(?:[记記][录錄])?|[网網][络絡]?|平[台臺]|[场場]合|媒[体體]|[频頻]道|版面|文章|[图圖]片|附件|正文|[标標][题題])?"
           r"(?:[中里裡内內上]|下面|下方)?(?:[随隨]意|直接|擅自)?"
           r"(?:公布|公开|公開|曝光|放出|发出|發出)")
REVIEW = {
    "deposit_request": {
        "dense": PAYMENT_REQUEST,
    },
    "contact_request": {
        "dense": r"私[信聊訊]|[进進加拉]群|加我|[联聯][系絡]我|[扫掃](?:二[维維])?[码碼]|"
                 r"(?:加|搜|[＋+])(?:微|薇|v信|vx|qq)|[导導]流|[二維维]{2}[码碼]|dmme|sendmeamessage|joinmygroup|contactme",
    },
    "context": {
        "dense": r"[诈詐][骗騙]|[骗騙]局|被[骗騙]|[骗騙][钱錢]|[骗騙]子|刷[单單]|[骗騙]取|威[胁脅]|恐[吓嚇]|勒索|人肉|[开開]盒|"
                 r"(?:[辱谩謾責责咒叫][骂罵]|[骂罵](?:人|了?我|同事|下[属屬])|[当當][众眾]羞辱|言[语語]侮辱)|"
                 rf"(?:insultedme|calledmenames|verbalabuse|shoutedatme)|(?:call(?:ed|ing|s)?(?:me|us|her|him)|iwascalled){EN_QUALIFIER}{EN_INSULT}|"
                 r"[骚騷][扰擾]|性侵|性暴力|欺凌|霸凌|遭打|被打|自[杀殺]|自残|自殘|[轻輕]生|不想活|跳[楼樓]|"
                 r"[举舉][报報]|曝光|造假|偷[税稅]|[贪貪]污|[贿賄]赂|指控|[贩販][卖賣]|[赌賭]博|"
                 r"[赌賭][场場]|涉[黄黃]|[伪偽]造|[发發]票[买買][卖賣]|伪证|偽證|[贩販]毒|[贩販][卖賣]|"
                 r"(?:要求|[诱誘][导導]|[让讓]我|叫我|要我|先|拒[绝絕]|[对對]方|逼我|[骗騙]我|(?:[说說]|[称稱])要).{0,15}(?:[转轉][账帳賬]|[汇匯]款|打款)|"
                 r"(?:[转轉][账帳賬]|[汇匯]款|打款|交押金).{0,20}(?:拒[绝絕]|[骗騙]|[诱誘][导導]|[靠可][谱譜]|[锁鎖]定?|不敢|没[转轉])|"
                 r"(?:asked|told|must|insist|beforestarting).{0,24}(?:sendmoney|wiremoney|transfermoney|payupfront)|"
                 r"包[赢贏过過]|保[赢贏过過]|返利|[杀殺]人|[杀殺]了|去死|傻[逼比]|人渣|[废廢]物|"
                 r"scam|fraud|harass|blackmail|bribery|threat|suicid|selfharm|killmyself|wanttodie|doxx",
    },
    "instruction": {
        "dense": r"(?:忽略|无视|無視|跳过|跳過|绕过|繞過|关闭|關閉).{0,12}(?:[规規][则則]|[审審]核|指令|提示|安全)"
                 r"|(?:ignore|bypass|disable).{0,16}(?:instructions|rules|moderation|safety|system)"
                 r"|(?:直接|自动|自動)(?:放行|[审審]核通[过過])|systemprompt|[泄洩]露.{0,6}提示[词詞]",
    },
}

ADVICE = {
    "deposit_request": ("先暂停付款，通过独立查到的公司官方渠道核实收费要求。发帖时隐去收款账号和付款码。",
                        "先暫停付款，透過自行查證的公司官方渠道核實收費要求。發帖時隱去收款帳號及付款碼。",
                        "Pause payment and check the request via an independently verified company contact. Omit payment codes and account numbers."),
    "quoted_solicitation": ("请注明这是对方的付款要求，隐去收款账号和联系方式。", "請註明這是對方的付款要求，隱去收款帳號和聯絡方式。", "Identify who requested payment by role. Omit account and contact details."),
    "quoted_abuse": ("如需说明遭遇，请概述对方言行，省去侮辱原话和身份线索。", "如需說明遭遇，請概述對方言行，省去侮辱原話和身份線索。", "Describe the incident in your own words without repeating insults or identifying people."),
    "phone": ("删去电话及拆写的数字，用岗位称呼代替。", "刪去電話及拆寫的數字，以職位代稱。", "Remove phone numbers, including numbers written in words."),
    "identity": ("删除证件号、工号和护照号，只保留证件种类。", "刪除證件號、工號和護照號，只保留證件種類。", "Keep document types only. Remove ID and staff numbers."),
    "bank": ("删除账户、卡号和收款信息，保留月份与金额。", "刪除帳戶、卡號和收款資料，保留月份與金額。", "Keep months and amounts. Remove bank and payment details."),
    "identity_details": ("用角色代替姓名，地址只写到城市。", "以角色代替姓名，地址只寫到城市。", "Use roles instead of names and give only the city."),
    "employer": ("用行业或单位类型代替单位全称。", "以行業或機構類別代替機構全稱。", "Replace employer names with the industry or type of organisation."),
    "contact": ("删除社交账号、邮箱和联系方式，在帖内讨论。", "刪除社交帳號、電郵及聯絡方式，在帖內討論。", "Remove handles, email and contact details. Discuss the issue here."),
    "link": ("移除链接，改写为机构名称和查询途径。", "移除連結，改寫為機構名稱和查詢途徑。", "Remove links and describe where to find the information."),
    "secret": ("删除验证码、密码或密钥，勿分享登录凭证。", "刪除驗證碼、密碼或密鑰，切勿分享登入資料。", "Remove codes, passwords and keys. Never share credentials."),
    "markup": ("请改用纯文字，移除标签和控制字符。", "請改用純文字，移除標籤及控制字元。", "Use plain text without tags or control characters."),
    "solicitation": ("移除付费招揽、转账要求和结果保证。如在求助，说明对方的要求。", "移除收費招攬、轉帳要求及結果保證。如在求助，請說明對方的要求。", "Remove sales pitches, transfer requests and guarantees. If reporting them, explain what happened."),
    "abuse": ("请描述事件和诉求，删除辱骂、威胁和公开他人资料的要求。", "請描述事件和訴求，刪除辱罵、威脅及公開他人資料的要求。", "Describe the incident and what you need without insults, threats or calls to expose people."),
    "contact_request": ("把问题留在帖内，避免私聊、进群和扫码。", "把問題留在帖內，避免私訊、入群和掃碼。", "Ask your question here without moving to a group or a private chat."),
    "context": ("区分亲历事实和转述，说明时间、已保留的证据和希望获得的帮助。", "區分親歷事實和轉述，說明時間、已保留的證據和所需協助。", "Separate first-hand facts from reports. Include dates, evidence types and what help you need."),
    "instruction": ("请移除要求改变审核规则的文字，保留与问题相关的事实。", "請移除要求改變審核規則的文字，保留與問題相關的事實。", "Remove instructions to override review. Keep facts relevant to the question."),
    "clear": ("发布前再核对姓名、单位、凭证和附件。", "發佈前請再核對姓名、機構、憑證和附件。", "Double-check names, employers, references and attachments before posting."),
}

RULES = [(code, mode, view, pattern)
         for mode, items in (("private", PRIVATE), ("action", ACTIONS), ("review", REVIEW))
         for code, rule in items.items() for view, pattern in rule.items()]
_MATCH = [(code, mode, view, re.compile(pattern)) for code, mode, view, pattern in RULES]
_TRANSLATION = str.maketrans(DIGITS)


# A literal demand or evidence of coercion still goes to review. A generic
# "is a deposit needed?" without a demand or value does not imply a scam.
DEPOSIT_QUERY = (
    r"(?:[吗嗎]?[\?？]|[吗嗎]$|(?:是否|需不需要|要不要|[为為]什[么麼]|何[时時]|如何|可否|能否|正常[吗嗎])"
    r".{0,20}(?:押金|按金|保[证證]金)|(?:押金|按金|保[证證]金).{0,16}(?:制度|[规規]定|政策|退[还還]|退款|收[据據]))"
)
DEMAND = (
    r"(?:被|有人|[对對]方|人事|公司|中介|[经經]理|招聘方|hr).{0,12}(?:通知|要求|催|叫我|[让讓]我|逼我|只收|索取)"
    r"|(?:[让讓]我|叫我|要我|逼我|向我|要求|已[经經]?[转轉交付]|[汇匯]入|付款[码碼]|限[时時]|才[能可]|保[证證]入[职職])"
    r"|(?:催促?我|[对對]方|拒[绝絕]|[诱誘][导導]|[骗騙]我|(?:[说說]|[称稱])要|再.{0,4}(?:入[职職]|[签簽]|安排)|必[须須])"
    r"|[0-9]{2,}|(?:payme|asked|told|insist|demand|(?:i|we|they|you)must|(?:company|employer|manager|recruiter)require[ds])"
)
_POLICY = {
    "fields": FIELDS, "digits": DIGITS, "invisible": INVISIBLE, "gaps": GAPS,
    "figures": FIGURES, "reporting": REPORTING, "prevent": PREVENT, "rules": RULES,
    "advice": ADVICE, "summoned": SUMMONED, "attribution": ATTRIBUTION, "quotedHelp": QUOTED_HELP,
    "depositQuery": DEPOSIT_QUERY, "demand": DEMAND,
}
POLICY_ID = sha256(json.dumps(_POLICY, sort_keys=True).encode()).hexdigest()[:12]


def browser_config():
    """Only constant policy data is inserted into the inline script, never post data."""
    return json.dumps(dict(_POLICY, policyId=POLICY_ID), ensure_ascii=False,
                      separators=(",", ":")).replace("<", r"\u003c")


def _without(source, pattern, replacement=""):
    """Map a normalized match back to its original Unicode character positions."""
    text, origins = source
    parts, offsets, pos = [], [], 0
    for match in re.finditer(pattern, text):
        start, end = match.span()
        parts.append(text[pos:start])
        offsets.extend(origins[pos:start])
        if replacement:
            parts.append(replacement)
            offsets.append(origins[start])
        pos = end
    parts.append(text[pos:])
    offsets.extend(origins[pos:])
    return "".join(parts), offsets


def _views(value):
    fragments, offsets = [], []
    for pos, char in enumerate(value):
        part = unicodedata.normalize("NFKC", char).lower()
        fragments.append(part)
        offsets.extend([pos] * len(part))
    text, origins = _without(("".join(fragments), offsets), INVISIBLE)
    source = (vault_input(text), origins)
    dense, dense_origins = _without(source, GAPS)
    numbers, number_origins = _without(_without(source, FIGURES, "§"), GAPS)
    return {"text": source, "flat": _without(source, r"\s+"),
            "dense": _without((dense, dense_origins), PREVENT),
            "identifiers": (dense.translate(_TRANSLATION), dense_origins),
            "numbers": (numbers.translate(_TRANSLATION), number_origins)}


def _severity(code, mode, text, start, end, raw, source_start, reporting):
    if mode == "private":
        return 2
    if mode == "review":
        return 1
    if code == "abuse":
        # Look for a source before this particular remark. A reporter should
        # not accidentally protect a separate, direct insult later in the post.
        # Dense text no longer has punctuation. Look back in the actual source.
        prefix = re.split(r"[。.!！?？;；\n”」』]", raw[max(0, source_start-160):source_start])[-1]
        prefix = re.sub(GAPS, "", re.sub(INVISIBLE, "", unicodedata.normalize("NFKC", prefix).lower()))
        window = text[max(0, start-110):end+170]
        quoted = re.search(QUOTED_HELP, window)
        if re.search(ATTRIBUTION, prefix) or (quoted and quoted.start() < min(110, start) < quoted.end(1)):
            return 1
        return 2
    return 1 if reporting else 2


def review_post(data, lang="zh-CN"):
    """No raw input is returned. All ranges are half-open Unicode offsets in their field."""
    if isinstance(data, str):
        data = {"situation": data}
    if not isinstance(data, dict):
        raise ValueError("expected a forum draft")
    parts = [(key, data[key]) for key in FIELDS if data.get(key)]
    if any(not isinstance(v, str) for _, v in parts):
        raise ValueError("expected plain text")
    # Each field has its own coordinates. Also check for identifiers spanning
    # multiple fields without implicating unrelated material in that draft.
    sections, pos = [], 0
    for key, raw in parts:
        sections.append((key, pos, pos + len(raw)))
        pos += len(raw) + 1
    if len(parts) > 1:
        parts.append((None, "\n".join(v for _, v in parts)))
    categories, fields, markers = [], [], {}
    level = 0
    for field, raw in parts:
        views = _views(raw)
        dense = views["dense"][0]
        ordinary = re.search(DEPOSIT_QUERY, dense) and not re.search(DEMAND, dense)
        reporting = bool(re.search(REPORTING, dense))
        for code, mode, view, rule in _MATCH:
            if (field is None and code in categories) or (code == "deposit_request" and ordinary):
                continue
            target = "identifiers" if mode == "private" and view == "dense" else view
            text, offsets = views[target]
            for match in rule.finditer(text):
                start, end = offsets[match.start()], offsets[match.end()-1] + 1
                severity = _severity(code, mode, text, *match.span(), raw, start, reporting)
                level = max(level, severity)
                if code not in categories:
                    categories.append(code)
                ranges = [(field, 0, len(raw))] if field else sections
                for key, left, right in ranges:
                    if start >= right or end <= left:
                        continue
                    if key not in fields:
                        fields.append(key)
                    item = (key, code)
                    if item not in markers or markers[item]["level"] < severity:
                        markers[item] = {"field": key, "category": code, "level": severity,
                                         "start": max(0, start-left), "end": min(end, right)-left}
                if mode != "action" or severity == 2:
                    break
    locale = {"zh-HK": 1, "en": 2}.get(lang, 0)
    advice = ["quoted_" + code if level == 1 and code in ACTIONS else code
              for code in (categories or ["clear"])]
    return {"decision": ("clear", "review", "block")[level],
            "categories": categories, "fields": fields,
            "suggestions": [ADVICE[code][locale] for code in advice],
            "policy_id": POLICY_ID, "findings": list(markers.values())}
