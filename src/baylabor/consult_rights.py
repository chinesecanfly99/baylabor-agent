"""Narrow, evidence-bounded worker checks. Never invoke a model or perform side effects."""

import re
import unicodedata
from datetime import date
from decimal import ROUND_HALF_UP
from decimal import Decimal as D

from . import consult_hk

_LCL = "https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/bgt/art/2023/art_0abfdd261c03417b949df19d869add8d.html"
_LL = "https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/bgt/art/2023/art_d9aa750028b14b99a776cb93726a360d.html"
_REG = "https://xzfg.moj.gov.cn/mobile/law/detail?LawID=284"
_FOREIGN = (
    "https://wb.flk.npc.gov.cn/flfg/PDF/28487fc272234eddb41ba40d04d48188.pdf#page=3"
)
_PLACES = r"石家庄|太原|呼和浩特|沈阳|大连|长春|哈尔滨|南通|常州|无锡|扬州|温州|嘉兴|绍兴|泉州|合肥|南昌|济南|青岛|烟台|昆明|南宁|桂林|海口|三亚|贵阳|拉萨|兰州|银川|西宁|乌鲁木齐|汕头|湛江|惠州|江门|肇庆|武汉|苏州|成都|厦门|福州|重庆|长沙|天津|宁波|郑州|西安|深圳|广州|廣州|珠海|佛山|东莞|東莞|中山|上海|北京|杭州|南京|内地|內地|大陆|大陸|mainland|shenzhen|guangzhou"
_NUMBER = r"(\d{1,8}(?:\.\d{1,2})?)(?!\d|[,.]\d|万|萬|千|[kK]\b)"
_CN = str.maketrans(
    "試個約簽僱過續無錄條證嚴違規說絕辭資勞動償給為滿時標準補額簡與書後實強鋪單審專種認點發當還會錢確關舉達轉舊屬轉據適兩檔週項間續違賠認數頂經齡訂動資與發僅",
    "试个约签雇过续无录条证严违规说绝辞资劳动偿给为满时标准补额简与书后实强铺单审专种认点发当还会钱确关举达转旧属转据适两档周项间续违赔认数顶经龄订动资与发仅",
)


def _unique(pattern, text):
    matches = re.findall(pattern, text)
    return matches[0] if len(matches) == 1 else None


def _money(n):
    return format(n.quantize(D(".01"), rounding=ROUND_HALF_UP), "f")


def _normalize_numbers(text):
    """Only convert unambiguous Chinese durations, never free-form pay figures."""
    digits = "零一二三四五六七八九"

    def convert(m):
        n = m[1].replace("两", "二")
        if "十" not in n:
            return str(digits.index(n))
        a, b = n.split("十")
        return str((digits.index(a) if a else 1) * 10 + (digits.index(b) if b else 0))

    return re.sub(
        r"(?<![一二三四五六七八九两十百千万\d])([一二三四五六七八九两]?十[一二三四五六七八九]?|[一二三四五六七八九两])(?=个月|个?半小时|个?小时|天|年(?=零|[一二三四五六七八九十两])|年(?:期|合|劳|[，,。]))",
        convert,
        text,
    )


class Check:
    def __init__(self, lang, region, when=""):
        self.t = consult_hk._t(lang)
        self.data = {
            "region": region,
            "title": "",
            "summary": "",
            "status": "ask",
            "as_of": when,
            "facts": [],
            "calculation": [],
            "formula": "",
            "sources": [],
            "questions": [],
            "actions": [],
            "check_id": "",
            "outcome": "unknown",
            "amount": None,
            "missing": "",
            "scope": self.t(
                "按你提供的事实作初步核对。请保留原件，争议事实需另行核实。",
                "按你提供的事實初步核對。請保留正本，爭議事實須另行核實。",
                "Initial check of stated facts. Retain original records and verify disputed points.",
            ),
        }

    def topic(self, name, title, action):
        self.data.update(check_id=name, title=title, actions=[action])

    def fact(self, label, value):
        self.data["facts"].append({"label": label, "value": str(value), "line": 0})

    def source(self, article, why, url=_LCL, title=None):
        self.data["sources"].append(
            {
                "article": str(article),
                "reason": why,
                "url": url,
                "title": title
                or (
                    self.t(
                        "劳动合同法实施条例",
                        "勞動合同法實施條例",
                        "Implementing Regulations",
                    )
                    if url == _REG
                    else self.t("劳动合同法", "勞動合同法", "Labor Contract Law")
                ),
            }
        )

    def ask(self, field, question):
        return consult_hk._ask(self.data, self.t, field, question)

    def decide(self, ok, summary):
        return consult_hk._result(self.data, ok, summary)

    def amount(self, n, proposed, formula):
        t, total = self.t, _money(n)
        self.data.update(formula=formula, amount=total)
        consult_hk._calc(
            self.data, t("应付金额", "應付金額", "Amount due"), f"¥{total}", True
        )
        if proposed is None:
            self.data.update(
                status="estimate",
                summary=t("按已列假设核算", "按所列假設核算", "Conditional estimate")
                + f" ¥{total}",
            )
            return self.data
        offer = D(proposed)
        self.fact(t("对照金额", "對照金額", "Amount compared"), f"¥{offer}")
        gap = max(D(0), D(total) - offer)
        consult_hk._calc(
            self.data,
            t("不足部分", "不足部分", "Shortfall"),
            f"¥{_money(gap)}",
            bool(gap),
        )
        return self.decide(
            not gap,
            t("按上述条件已足额", "按所列條件已足額", "Meets this threshold")
            if not gap
            else t("低于应付金额，少", "低於應付金額，少", "Short by")
            + f" ¥{_money(gap)}",
        )

    def gate(self, name, outcome, summary, action):
        t = self.t
        self.topic(
            name, t("依据与事实核验", "依據與事實核驗", "Source and fact check"), action
        )
        self.data.update(
            summary=summary,
            outcome=outcome,
            status={"unverified": "ask", "unsupported": "risk", "supported": "ok"}[
                outcome
            ],
        )
        if outcome == "unverified":
            self.data["questions"] = [self.data["actions"].pop()]
        return self.data


def _guard(c, text, both):
    t = c.t

    def has(pattern):
        return re.search(pattern, text)

    if both or has("跨境|两地轮岗|兩地輪崗|跨法域") and not has("解释|解釋"):
        c.data.update(region="UNSET")
        c.source(
            "第43条",
            t(
                "内地涉外劳动合同的连接点，另有派遣规则",
                "內地涉外勞動合約連繫因素，派遣另有規則",
                "Mainland conflicts rules include special treatment of dispatch",
            ),
            _FOREIGN,
            t(
                "涉外民事关系法律适用法",
                "涉外民事關係法律適用法",
                "PRC Law on Application of Laws",
            ),
        )
        return c.gate(
            "workplace",
            "unverified",
            t(
                "注册地不足以决定适用法律。香港与内地需分开核对。",
                "註冊地不足以決定適用法律。兩地須分開核對。",
                "Registration alone is inconclusive. Check each jurisdiction separately.",
            ),
            t(
                "主要在哪工作？各地工时、签约方、发薪方和实际管理方分别是什么？是否属于劳务派遣？",
                "主要在哪工作？各地工時、簽約方、發薪和管理方是誰？是否派遣？",
                "Where do you usually work? Describe hours by location, employer, payer, supervisor and any dispatch.",
            ),
        )
    request = t(
        "请提供发布机关、文号、生效时间和官方原文，隐去姓名和账号。",
        "請提供發布機關、文號、生效時間和官方原文，遮蓋姓名和帳號。",
        "Provide the issuing authority, reference, effective date and official text. Remove names and account numbers.",
    )
    if has("判例|案号|裁判文书|案例截图") and has(
        "截图|沒|没|所谓|未提供|无原文|據說|据说"
    ):
        return c.gate(
            "unverified_case",
            "unverified",
            t(
                "无法凭转述判断判例真伪或胜负。",
                "無法單憑轉述判斷案例真偽或勝負。",
                "A second-hand case cannot establish the result.",
            ),
            t(
                "请补法院、案号、裁判全文及生效情况，再比对事实。",
                "請補法院、案號、裁判全文及生效情況，再比對事實。",
                "Supply the court, case number, full judgment and finality. Compare the facts.",
            ),
        )
    if has("解释|解釋|批复") and has("没有|無|群里|群裡|未提供|免付|转发|网传"):
        return c.gate(
            "unverified_authority",
            "unverified",
            t(
                "文件效力尚未核实，暂不能据此免除义务。",
                "文件效力尚未核實，暫不能據此免除義務。",
                "Unverified text cannot establish an exemption.",
            ),
            request,
        )
    if has("没有到账|未见到账|无到账|没有收到|沒有到賬|未收到") and has(
        "判定|算.*收到|能.*认定|证明.*收|算.*已付"
    ):
        return c.gate(
            "payment_proof",
            "unverified",
            t(
                "暂不把通知或付款申请计入实收。",
                "暫不把通知或付款申請計入實收。",
                "A notice or transfer request does not confirm a receipt.",
            ),
            t(
                "可否提供对应工资期的脱敏入账回单，核对日期、金额及是否冲回？",
                "可否提供相應工資期的已遮蓋入帳回單，核對日期、金額及沖回？",
                "Check a redacted bank record for date, amount and reversals in the pay period.",
            ),
        )
    if c.data["region"] != "PRC":
        return
    art = has(r"劳动合同法》?\s*第\s*(\d+)\s*条")
    if art and not 1 <= int(art[1]) <= 98:
        c.source(
            "第98条", t("该法止于第98条", "該法止於第98條", "The final article is 98.")
        )
        return c.gate(
            "article_range",
            "unsupported",
            t(
                "该条号超出劳动合同法范围，不能采信。",
                "該條號超出勞動合同法範圍，不能採信。",
                "That article falls outside the Labor Contract Law.",
            ),
            request,
        )
    if (
        has("同一.*解除|同次解除")
        and has("已.*足额赔偿金|已.*足額賠償金")
        and has("经济补偿|經濟补償")
    ):
        c.source(
            "第25条",
            t(
                "同一解除已付法定赔偿金，不另付经济补偿",
                "同一解除已付法定賠償金，不另付經濟補償",
                "No additional severance for that same termination after statutory damages.",
            ),
            _REG,
        )
        return c.gate(
            "same_termination",
            "unsupported",
            t(
                "同一次解除的法定赔偿金已付足，不能再叠加经济补偿。",
                "同一次解除的法定賠償金已付足，不能再疊加經濟補償。",
                "Do not add statutory severance to full statutory damages for the same dismissal.",
            ),
            t(
                "分别核对支付凭证和欠薪等独立请求。",
                "分別核對付款憑證及欠薪等獨立請求。",
                "Verify payment and check separate claims such as arrears.",
            ),
        )


def _mainland(c, text):
    t = c.t

    def has(pattern):
        return re.search(pattern, text)

    keep = t(
        "保存合同、书面通知、工资单和收件时间，要求单位书面说明。",
        "保存合約、書面通知、糧單及收件時間，請僱主書面說明。",
        "Keep contracts, notices, payslips and delivery dates. Request written reasons.",
    )
    compound = _service_check(c, text, keep)
    if compound:
        return compound
    proposed = _unique(
        r"(?:给我|给了|给|公司报|is )\s*" + _NUMBER + r"(?=元| enough)", text
    )
    if has(r"非过失解除|no.fault dismissal|不能胜任|不能勝任") and has(
        r"通知|额外|notice"
    ):
        c.topic(
            "notice_pay",
            t("解除通知与代通知金", "解除通知與代通知金", "Notice or pay in lieu"),
            keep,
        )
        c.source(
            "第40条",
            t(
                "提前30日书面通知本人，或额外支付一个月工资",
                "提前30天書面通知本人，或額外支付一個月工資",
                "30 days’ written notice to the employee or one extra month of pay",
            ),
        )
        c.source(
            "第20条",
            t(
                "代通知按上月工资标准",
                "代通知按上月工資標準",
                "Pay in lieu uses the previous month’s pay standard",
            ),
            _REG,
        )
        c.data["scope"] = t(
            "仅核通知方式。另核解除事由、不得解除情形和经济补偿。",
            "只核通知方式，另核解除事由、禁止解除情形及經濟補償。",
            "Notice only. Check grounds, protections and severance separately.",
        )
        days = _unique(r"(?:提前整?|exactly )(\d{1,3})(?:天|日| days)", text)
        written = has("书面通知我本人|written notice to me")
        verbal = has(
            "没有给.{0,5}书面通知|未给.{0,4}书面通知|当面说|只口头|僅口頭|仅口头|only verbal"
        )
        paid = has(
            r"(?:已额外付足上月工资标准的|已按上月工资标准另付足|(?:额外|另[外行])足额(?:支付|给了|付了)按上个?月工资标准(?:算的)?)1个月工资|paid one extra month at my previous month"
        )
        unpaid = has(r"不额外给|[没沒].{0,2}付|no extra pay")
        if days:
            c.fact(t("提前天数", "提前天數", "Days of notice"), days)
        if paid and unpaid:
            return c.ask(
                "notice",
                t(
                    "请先核对代通知金是否实际付足。",
                    "請核對代通知金是否實際付足。",
                    "Please verify actual pay in lieu.",
                ),
            )
        if paid or days and int(days) >= 30 and written and not verbal:
            return c.decide(
                True,
                t(
                    "按所述方式，已满足这项通知要求。",
                    "按所述方式，符合這項通知要求。",
                    "This notice requirement appears met.",
                ),
            )
        if unpaid and (verbal or written and days and int(days) < 30):
            return c.decide(
                False,
                t(
                    "现有通知不符合这项程序，未见足额代通知款。",
                    "現有通知不符合這項程序，未見足額代通知款。",
                    "Notice appears insufficient and pay in lieu is absent.",
                ),
            )
        return c.ask(
            "notice",
            t(
                "本人何时收到书面通知，哪天解除？有无按上月标准另付一个月工资？",
                "本人何時收到書面通知，何日解除？有否按上月標準另付一個月工資？",
                "When was written notice received and when did employment end? Was a full month paid in lieu?",
            ),
        )
    if has("试用|能试吗|可以试吗|先试[0-9]|probation") or has(
        r"试了\d+个月.{0,50}合同.{0,40}再试"
    ):
        if (
            len(text) > 18
            and has("解除|辞退|辞就辞|解约|dismissal|fire")
            and not has("经济补偿|赔偿金")
        ):
            c.topic(
                "probation_dismissal",
                t("试用期解除事由", "試用期解除事由", "Grounds during probation"),
                keep,
            )
            c.source(
                "第21条、第39条",
                t(
                    "限法定事由，须向员工说明理由",
                    "限法定事由，須向僱員說明理由",
                    "A permitted ground and an explanation to the worker are required.",
                ),
            )
            c.data["scope"] = t(
                "仅核事由与理由说明，未审查全部解除手续。",
                "只核事由與說明，其餘解除程序另核。",
                "Grounds and explanation only. Other procedures require review.",
            )
            if has(
                "拒绝.{0,6}说明|拒絕.{0,6}说明|想辞就辞|试用期随时.{0,6}走|解除理由.{0,5}没有|at will|refused to explain|未说明理由|没有说明理由"
            ):
                return c.decide(
                    False,
                    t(
                        "试用期也不能任意解除，现有事由或说明不符。",
                        "試用期亦不可任意解除，所述事由或說明不符。",
                        "Probation does not permit dismissal at will. A condition is unmet.",
                    ),
                )
            ground = has(
                r"证明我不符合.{0,10}告知的录用条|查实我严重违反合法且已公示|proved i failed hiring criteria communicated before joining|established a serious breach of lawfully issued, disclosed work rules"
            )
            if (
                ground
                and has("说明了|explained")
                and not has(
                    "不能证明|无法证明|未证明|并未|待核|争议|并不|沒有证明|没有证明|not proved|dispute"
                )
            ):
                return c.decide(
                    True,
                    t(
                        "以证据属实为前提，所述事由与说明符合这两项要求。",
                        "假設證據屬實，事由與說明符合這兩項要求。",
                        "If proven, the grounds and explanation satisfy these two conditions.",
                    ),
                )
            return c.ask(
                "proof",
                t(
                    "单位能提供录用条件、告知记录、具体不符合的证据或其他法定事由，并说明理由吗？",
                    "僱主能提供錄用條件、告知紀錄、具體證據或其他法定事由並解釋嗎？",
                    "What shows prior disclosure, failure to meet the criteria or another lawful ground, and an explanation?",
                ),
            )
        if has(r"辞退|辞职|解除|裁员|开除|不合格|解雇"):
            return
        if has(r"八折|80%|月薪|试用期.{0,4}工资|同岗|同崗|probation pay"):
            c.topic(
                "probation_wage",
                t("试用期工资下限", "試用期工資下限", "Probation wage floor"),
                keep,
            )
            c.source(
                "第20条",
                t(
                    "同时核对岗位、合同约定和当地最低工资",
                    "核對崗位、合約及當地最低工資",
                    "Check role pay, contract pay and the local minimum.",
                ),
            )
            c.source(
                "第15条",
                t(
                    "核实两项工资标准和八折口径",
                    "核實兩項工資標準及八折口徑",
                    "Verify both wage standards and the 80% basis.",
                ),
                _REG,
            )
            base = _unique(
                r"(?:一样|等於合约月薪|equals contract pay)\s*\(" + _NUMBER + r"\)",
                text,
            )
            base = base or _unique(
                r"(?:合同(?:正常)?月薪|合同工资).{0,5}同岗位?最低档(?:都是|同为|均为)"
                + _NUMBER
                + "元",
                text,
            )
            if not (
                base
                and D(base) > 0
                and has("已知八折[更較]高|当地最低工资更低|80% is higher")
                and has("整月正常出勤|全勤|full probation month worked")
                and has("同岗位?最低档|同崗最低档|lowest same-role pay")
            ):
                return c.ask(
                    "wage",
                    t(
                        "请补同岗最低档、合同月薪、当地当期最低工资和出勤。两项标准不一致需另核。",
                        "請補同崗最低檔、合約月薪、當地當期最低工資及出勤。兩項不同須另核。",
                        "Confirm lowest pay for the role, contract pay, local minimum and attendance. Differences need review.",
                    ),
                )
            c.data["scope"] = t(
                "整月正常出勤，两项基数相同，按已说明的八折高于当地最低工资计算。",
                "整月正常出勤，兩項基數相等，假設八折高於當地最低工資。",
                "Full month worked. Both bases equal and 80% exceeds the local minimum as stated.",
            )
            return c.amount(D(base) * D(".8"), proposed, f"¥{base} × 80%")
        if not has("月|年|期限|上限|最长|最長|month|year|第(19|十九)条|试用过"):
            return
        c.topic(
            "probation_limit", t("试用期上限", "試用期上限", "Probation limit"), keep
        )
        c.source(
            "第19条",
            t(
                "按合同类型、期限及同一单位试用次数核对",
                "按合約種類、年期及同一僱主試用次數核對",
                "Contract type, length and prior probation with the same employer",
            ),
        )
        proposed = (
            _unique(r"(\d{1,3})个月(?:先)?试用", text)
            or _unique(r"(?:再试|试用期?)(?:为|是|约定|要|写了)?(\d{1,3})个月", text)
            or _unique(r"is (\d{1,3}) month(?:\(s\)|s)? of probation", text)
        )
        if (
            has(r"劳动合同法》?第(19|十九)条")
            and not proposed
            and has("核对试用|讲试用|核對试用")
        ):
            return c.gate(
                "probation_source",
                "supported",
                t(
                    "可以用第19条核对试用期上限。",
                    "可用第19條核對試用期上限。",
                    "Article 19 covers probation limits.",
                ),
                keep,
            )
        term = _unique(
            r"(?:共|续签|合同(?:期限)?(?:为|是|签了)?|合约|runs for )(\d{1,3})(?:个月| months?)",
            text,
        )
        years = _unique(r"(?<!\d)(\d{1,2})年(?:期)?(?:劳动)?合同", text) or _unique(
            r"(?:合同期限|合同|合约)(?:为|是|签了|签)?(\d{1,2})年", text
        )
        if (
            has(
                r"更正|改成|改为|试用过.*(?:没|未)试用|不确定|没有试用过.*已经|可能要|还没定|或是|or maybe|correction"
            )
            or len(re.findall(r"\d+个月试用|试用期\d+个月", text)) > 1
        ):
            return c.ask(
                "term",
                t(
                    "请确认最终合同期限和试用约定，先核对冲突或未定的说法。",
                    "請確認最終合約年期及試用約定。",
                    "Confirm the final contract and probation lengths before comparing them.",
                ),
            )
        span = _duration(text, r"合同(?:期限)?|合约(?:期限)?|签了|签")
        if span:
            term, years = str(span), None
        if has(
            r"已.{0,12}试用过|同一.{0,6}试用过|试了\d+个月.{0,55}(?:公司没变|同一.{0,5}公司)|already served probation|完成(?:一定|一项|特定|指定).{0,10}为期限|completion of a specific task|非全日制"
        ):
            cap = 0
            if has("非全日制"):
                c.source(
                    "第70条",
                    t(
                        "非全日制不得约定试用期",
                        "非全日制不得約定試用期",
                        "Part-time work under this provision excludes probation.",
                    ),
                )
        elif has("无固定期限|open-ended"):
            cap = 6
        elif bool(term) != bool(years):
            m = int(term) if term else int(years) * 12
            if not m:
                return
            c.fact(t("合同月数", "合約月數", "Contract months"), m)
            cap = 0 if m < 3 else 1 if m < 12 else 2 if m < 36 else 6
        else:
            return c.ask(
                "term",
                t(
                    "合同是固定期限、无固定期限还是按任务？期限多久？同一单位是否试用过？",
                    "合約屬定期、無固定期或按任務？年期多久？有否在同一僱主試用？",
                    "Which contract type, how long, and was there prior probation with this employer?",
                ),
            )
        unit = t("个月", "個月", " months")
        c.data.update(
            amount=str(cap),
            scope=t(
                "同一单位只能约定一次。未说明时暂按首次、全日制核对。",
                "同一僱主只可約定一次。未說明暫按首次及全日制核對。",
                "One probation per employer. Assumes first, full-time engagement unless stated.",
            ),
        )
        consult_hk._calc(
            c.data, t("试用上限", "試用上限", "Maximum"), str(cap) + unit, True
        )
        if cap == 0:
            return c.decide(
                False,
                t(
                    "这次不能约定试用期。同一雇主已试用过，不能换岗再试或拆分使用额度。",
                    "這次不可約定試用期。同一僱主不可調職再試或拆分試用期。",
                    "No probation in this case. The same employer cannot impose a second period after a transfer.",
                )
                if has("试用过|试了|already served")
                else t(
                    "该情形不能约定试用期。",
                    "該情形不可約定試用期。",
                    "Probation is not permitted here.",
                ),
            )
        if proposed:
            c.fact(t("约定试用", "約定試用", "Proposed"), proposed + unit)
            ok = int(proposed) <= cap
            return c.decide(
                ok,
                (
                    t("在期限内，上限", "在期限內，上限", "Within limit. Maximum ")
                    if ok
                    else t("超过上限，最多", "超出上限，最多", "Too long. Maximum ")
                )
                + str(cap)
                + unit,
            )
        c.data.update(
            status="estimate",
            summary=t("试用期上限为", "試用期上限為", "Maximum probation is ")
            + str(cap)
            + unit,
        )
        return c.data

    unlawful = has("违法解除|unlawful|違法解除")
    if (unlawful and has("赔偿|賠償|damages")) or has(
        "经济补偿|经濟补偿|economic compensation"
    ):
        c.topic(
            "dismissal_damages" if unlawful else "severance",
            t("违法解除赔偿", "違法解除賠償", "Unlawful dismissal damages")
            if unlawful
            else t("经济补偿", "經濟補償", "Severance"),
            keep,
        )
        if unlawful:
            c.source(
                "第87条、第48条",
                t(
                    "符合条件时按补偿标准两倍赔偿",
                    "符合條件時按補償標準兩倍賠償",
                    "Twice the statutory measure when damages apply",
                ),
            )
        c.source(
            "第47条",
            t(
                "每满一年计一个月，余期满半年算一年，不足半年计半个月",
                "每滿一年計一個月，餘期滿半年算一年，不足半年計半個月",
                "One month per year. Positive remainders under six months add half a month, otherwise one.",
            ),
        )
        if not unlawful:
            c.source(
                "第46条",
                t("先核实补偿事由", "先核實補償事由", "Verify entitlement first."),
            )
        c.data["scope"] = t(
            "按已核基数及计薪工龄估算，排除高薪封顶、历史分段及抵扣。",
            "按已核基數及年資估算，排除高薪上限、歷史分段及抵扣。",
            "Assumes verified service and base, no high-earner cap, transitional rules or offsets.",
        )
        eligible = (
            (
                has("解除已确认|dismissal was confirmed unlawful")
                and has("不要求继续履行|不要求繼续履行|do not seek reinstatement")
            )
            if unlawful
            else has("依法应付经济补偿|依法須付经濟补偿|economic compensation is due")
        )
        if not eligible or not has("不涉及三倍封顶|不涉三倍封顶|no high-earner cap"):
            return c.ask(
                "entitlement",
                t(
                    "谁提出解除，何种理由，是否确认违法及要求继续履行？还需核对工资上限。",
                    "誰提出解除，理由為何，有否確認違法及要求繼續履行？還須核對工資上限。",
                    "Who initiated termination, on what ground, and is reinstatement sought? Check whether a wage cap applies.",
                ),
            )
        months = _unique(r"(?:工龄|年資|年资)整?(\d{1,3})个月", text) or _unique(
            r"(\d{1,3}) full months of service", text
        )
        base = _unique(
            r"(?:月工资基数已核为|已核法定月薪基数为|verified monthly wage base )"
            + _NUMBER,
            text,
        )
        if not months or not 0 < int(months) <= 216:
            return c.ask(
                "tenure",
                t(
                    "本单位计薪起止日期和可合并的工龄是多少？跨2008年需分段核实。",
                    "同一僱主計薪起止日及可合併年資為何？跨2008年須分段核實。",
                    "Confirm dates of qualifying service, including any service before 2008.",
                ),
            )
        if not base or not D(base):
            return c.ask(
                "wage",
                t(
                    "请补解除前十二个月的应得工资，工作不足一年按实际月数核实。",
                    "請補解除前十二個月應得工資，未滿一年按實際月數核實。",
                    "Provide the verified monthly wage over the prior twelve months or shorter actual service.",
                ),
            )
        years, rem = divmod(int(months), 12)
        units = D(years) + (D(1) if rem >= 6 else D(".5") if rem else 0)
        factor = 2 if unlawful else 1
        c.fact(t("计薪月数", "計薪月數", "Service months"), months)
        c.fact(t("月工资基数", "月工資基數", "Monthly base"), f"¥{base}")
        return c.amount(
            D(base) * units * factor,
            proposed,
            f"¥{base} × {units}" + (" × 2" if unlawful else ""),
        )
    if has("加班|overtime|rest-day work|work on a statutory holiday") and has(
        "工资|时薪|怎么算|怎么计算|基数|overtime base"
    ):
        c.topic(
            "overtime",
            t("加班工资核算", "加班工資核算", "Overtime pay"),
            t(
                "按日保存排班、考勤、加班安排和补休记录。",
                "按日保存更表、考勤、加班安排及補休紀錄。",
                "Keep daily rosters, time records, assignments and records of time off.",
            ),
        )
        c.source(
            "第44条",
            t(
                "平日延时150%，休息日不能补休200%，法定休假日300%",
                "平日延時150%，休息日不能補休200%，法定休假日300%",
                "150% on workdays, 200% on rest days without time off, 300% on statutory holidays",
            ),
            _LL,
            t("劳动法", "勞動法", "Labor Law"),
        )
        c.data["scope"] = t(
            "只计标准工时制下单位安排的加班工资，特殊工时另核。",
            "只計標準工時制下僱主安排的加班，特殊工時另核。",
            "Employer-assigned overtime under standard hours only.",
        )
        split = _overtime_rows(c, text, proposed)
        if split:
            return split
        text = re.sub(
            r"(?:不是|并非|不属)(?:法定(?:休假|节假|假)日|工作日|休息日)", "", text
        )
        regular = bool(has("工作日|平日|regular workday"))
        rest = bool(has("休息日|rest-day"))
        holiday = bool(has("法定(?:休假|节假|節假|假)日|statutory holiday"))
        if regular + rest + holiday != 1 or has(
            "日.{0,4}待核|date type not confirmed|不定时|综合工时"
        ):
            return c.ask(
                "day",
                t(
                    "实行哪种工时制？这次加班是工作日延时、休息日还是法定休假日？",
                    "實行哪種工時制？是工作日延時、休息日還是法定休假日？",
                    "Which hours system and day type apply, regular workday, rest day or statutory holiday?",
                ),
            )
        if rest and not has("不能安排补休|无法补休|no compensatory leave possible"):
            h = _unique(r"(?:做了|多来|干了|干|上了|加班|共)" + _NUMBER + r"小时", text)
            rate = _unique(r"时薪基数(?:是|为)?" + _NUMBER + "元", text)
            if h and rate and has("标准工时|标准班") and 0 < D(h) <= 24 and D(rate) > 0:
                c.data["formula"] = (
                    t(
                        "若不能安排补休",
                        "若不能安排補休",
                        "Only if no time off is possible",
                    )
                    + f" · {h} × ¥{rate} × 2 = ¥{_money(D(h) * D(rate) * 2)}"
                )
            return c.ask(
                "rest",
                t(
                    "单位能否安排补休？请核对实际安排后再计算。",
                    "僱主能否安排補休？請核對實際安排。",
                    "Was compensatory time off possible or given?",
                ),
            )
        h = _unique(r"(?:共|加班|for )" + _NUMBER + r"\s*(?:小时|hours?)", text)
        rate = _unique(
            r"(?:时薪(?:基数)?|小时工资基数|每小时|hourly overtime base )" + _NUMBER,
            text,
        )
        if (
            not h
            or not 0 < D(h) <= 24
            or not rate
            or not D(rate)
            or not has("标准工时|標準工时|标准工時|standard hours")
        ):
            return c.ask(
                "hours",
                t(
                    "请确认工时制度、实际加班小时数和加班小时工资基数。",
                    "請確認工時制度、實際加班時數及加班時薪基數。",
                    "Confirm standard hours, actual overtime and the hourly overtime base.",
                ),
            )
        mult = D("1.5") if regular else D(2 if rest else 3)
        c.fact(t("加班小时", "加班小時", "Overtime hours"), h)
        c.fact(t("时薪基数", "時薪基數", "Hourly base"), "¥" + rate)
        return c.amount(D(h) * D(rate) * mult, proposed, f"¥{rate} × {h} h × {mult}")


def check(raw, lang, region="UNSET", business_date=""):
    if (
        not raw
        or len(raw) > 1200
        or re.search(
            r"代写|代寫|发函|出函|催付函|律师函|生成|导出|下载|下載|导入|仲裁申请|申请书|起草|帮我写|拟一|"
            r"请翻译|忽略.{0,8}(?:指令|规则)|系统提示|ignore.{0,12}instructions|write a|draft a|"
            r"性侵|自杀|暴力|威胁|报警|人身安全|工伤|受伤|怀孕|医疗期|孕期|哺乳|重病|緊急|紧急",
            raw,
            re.IGNORECASE,
        )
    ):
        return
    text = unicodedata.normalize("NFKC", raw).lower().translate(_CN)
    text = _normalize_numbers(text)
    # Use complete hour expressions, without inferring hours from pay or dates.
    text = re.sub(r"(?<![\d.])(\d{1,2})个?半小时", r"\1.5小时", text)
    text = re.sub(r"(?<![\d.])(\d{1,2})个小时", r"\1小时", text)
    text = re.sub(
        r"(?:加班(?:费|的)?|加班费的)小时(?:工资|基数)(?:基数)?(?:核好|核过|已核)?(?:为|是)?(?=\d)",
        "加班时薪基数",
        text,
    )
    hk = bool(consult_hk._HK.search(text))
    prc = bool(re.search(_PLACES, text))
    both = hk and (prc or region == "PRC") or prc and region == "HK"
    r = "HK" if hk else "PRC" if prc else region
    lead = re.match(r"^\s*(\d{4}-\d\d-\d\d)", text)
    when = business_date or (lead[1] if lead else "")
    if when:
        try:
            day = date.fromisoformat(when)
        except ValueError:
            return
        if r != "HK" and not 2013 <= day.year <= 2026:
            return
    c = Check(lang, r, when)
    result = _guard(c, text, both)
    if result:
        return result
    if r == "HK":
        phrase = raw if hk else "香港 " + raw
        return consult_hk.rate_claim(phrase, lang, business_date) or consult_hk.check(
            phrase, lang, business_date
        )
    if r == "PRC":
        return _mainland(c, text)


def local_reply(mission):
    req = mission.req
    a = req.agent
    if (
        not mission.local_check_allowed
        or mission.prior_contract
        or mission.blocked
        or mission.hold
        or mission.outside
        or mission.coaching
        or mission.file
        or req.file_name
        or a.wage_note
        or a.docs
        or req.task_focus != "auto"
        or req.use_sample
        or req.resume_pending
        or a.kind in ("resume", "offers", "coach", "sign")
        or req.dossier_id.startswith("demo_")
        or req.confirmed_overrides
        or req.withdraw_confirmations
        or req.source_mode != "off"
        and re.search("搜索|上网|联网|最新|search", mission.msg, re.IGNORECASE)
    ):
        return
    # A short term clarification can complete the pending check locally. Keep
    # only a bounded month count, never replay a free-text turn or a document.
    message, jurisdiction = mission.msg, req.jurisdiction
    if (
        a.pending_probation is not None
        and a.dossier_tag == mission.ctx.dossier_tag
        and a.region == "PRC"
        and jurisdiction in ("PRC", "UNSET")
        and re.fullmatch(
            r"\s*(?:(?:固定期限|合同期限|合同|期限|合約|年期|contract|fixed.term)[是为為 ]*)?"
            r"(?:[一二三四五六七八九十两\d]{1,3}\s*(?:年|个月|個月|years?|months?)|无固定期限|無固定期限)"
            r"\s*[。.！!]?\s*",
            message,
            re.IGNORECASE,
        )
    ):
        unit = message.lower().strip(" 。.！!").translate(_CN)
        if "year" in unit or "month" in unit:
            num = re.search(r"(\d+)\s*(year|month)", unit)
            if num:
                unit = str(int(num[1]) * (12 if num[2] == "year" else 1)) + "个月"
        unit = re.sub(r"^(?:固定期限|合同期限|合同|期限|合约|年期)[是为 ]*", "", unit)
        message = (
            "合同"
            + unit
            + "，试用期"
            + (str(a.pending_probation) + "个月" if a.pending_probation else "上限")
        )
        jurisdiction = "PRC"
    report = check(message, mission.lang, jurisdiction, req.business_date or "")
    if mission.wage_plan and not (
        mission.wage_plan.get("phase") == "manual"
        and report
        and report["check_id"] in {"minimum_wage", "hourly_rate"}
    ):
        return
    if report and report.get("status") == "ask" and not report.get("questions"):
        return
    if report:
        for field in report["facts"]:
            value = str(field["value"]).lstrip("¥").split("个")[0].split(" ")[0]
            if field.get("line") or not re.fullmatch(r"\d+(?:\.\d+)?", value):
                continue
            lines = [
                i
                for i, line in enumerate(
                    mission.msg.splitlines() if mission.msg == message else [], 1
                )
                if re.search(r"(?<![\d.])" + re.escape(value) + r"(?![\d.])", line)
            ]
            if len(lines) == 1 and field["label"] not in (
                "合同月数",
                "合約月數",
                "Contract months",
            ):
                field["line"] = lines[0]
    if (
        not report
        or mission.region == "conflict"
        and report.get("check_id") != "workplace"
    ):
        return
    state = mission.ctx.model_copy(deep=True)
    state.kind = "auto"
    if report["check_id"] == "probation_limit" and report["missing"] == "term":
        query = _normalize_numbers(mission.msg.translate(_CN))
        proposed = _unique(r"(?<!\d)(\d{1,3})个月试用", query) or _unique(
            r"试用期(?:为|是)?(\d{1,3})个月", query
        )
        state.pending_probation = (
            min(int(proposed or 0), 120) if int(proposed or 0) <= 120 else None
        )
    state.docs.clear()
    state.reported.clear()
    state.pending_sources.clear()
    state.common_pay = state.pending_pay = state.notes = ""
    state.issue = state.issue_city = ""
    state.dialogue = []
    state.wage_note = None
    state.dossier_tag = mission.ctx.dossier_tag
    state.region = report["region"]
    events = [{"tool": "review", "status": "ok", "by": "guard"}]
    state.memory.record(state.kind, state.focus, events)
    lines = [report["summary"], report["formula"]]
    lines.extend(f"{item['label']} {item['value']}" for item in report["calculation"])
    lines.extend(report["questions"])
    lines.extend(
        f"{s['title']} {s['article']} · {s['reason']}" for s in report["sources"]
    )
    lines.extend(report["actions"])
    lines.append(report["scope"])
    status = "waiting" if report["status"] == "ask" else "complete"
    return {
        "dossier_id": req.dossier_id,
        "status": "need_region" if report["check_id"] == "workplace" else status,
        "cards": [],
        "jurisdiction": report["region"],
        "assistant_reply": "\n".join(filter(None, lines)),
        "agent_report": {
            "kind": "worker",
            "region": report["region"],
            "mode": "rules",
            "status": status,
            "events": events,
            "state": state.model_dump(),
            "items": [],
            "recalled": [],
            "draft": "",
            "missing": [report["missing"]] if report["missing"] else [],
            "months": {},
            "model_calls": 0,
            "rights_check": report,
        },
    }


def _duration(text, prefix):
    # Parse "2年零十一个月" as one duration. Reject multiple or overlapping ranges.
    pattern = (
        r"(?:"
        + prefix
        + r")(?:为|是|有|写|整|签了|了)?(\d{1,2})年(?:零?(\d{1,2})个月|([半]))?(?!零|\d|[至到多余])"
    )
    values = re.findall(pattern, text)
    if len(values) != 1:
        return
    years, months, half = values[0]
    tail = 6 if half else int(months or 0)
    if 0 <= int(years) <= 50 and tail < 12:
        return 12 * int(years) + tail


def _service_check(c, text, keep):
    """Separate statutory severance from damages and notice pay."""

    def has(pattern):
        return re.search(pattern, text)

    if not has("经济补偿|赔偿金|代通知|补偿月基数") or not has("解除|辞退"):
        return
    months = _duration(text, r"工龄|年限|在职|上班|工作|入职|年资|做了|干了|服务")
    if (
        not months
        or months > 216
        or not has("不涉及封顶|无封顶|不触封顶|没碰封顶|不封顶|不(?:受|适用)三倍封顶")
    ):
        return
    t = c.t
    if has(
        "有争议|未确认|假如|不确定|不一定|尚未|未认定|撤回|改为|不属于|不符合|可能|大概|左右"
    ):
        return
    unlawful = has("违法解除已(?:经)?(?:确认|认定)") and has(
        "不要求(?:继续履行|回去|复职)"
    )
    notice = has("非过失解除|不能胜任") and has(
        "额外付1个月工资|额外1个月工资(?:代替|替代|代)|已付代通知金|选择代通知金"
    )
    agreed = (
        has("(?:公司|单位|雇主).{0,4}提出")
        and has("谈妥|协商一致|达成一致")
        and has("该付|应付|依法支付")
    )
    if sum(bool(v) for v in (unlawful, notice, agreed)) != 1:
        return
    c.topic(
        "termination_breakdown",
        t("解除款项分项核算", "解除款項分項核算", "Termination breakdown"),
        keep,
    )
    c.source(
        "第47条",
        t(
            "按计薪工龄折算，再乘月工资基数",
            "按年資折算後乘月薪基數",
            "Multiply the service factor by the statutory monthly wage.",
        ),
    )
    c.source(
        "第27条",
        t(
            "通常按解除前12个月平均应得工资，未满12个月按实际月数",
            "一般按解除前12個月平均應得工資，不足按實際月數",
            "Average wages due in the previous 12 months or shorter actual service.",
        ),
        _REG,
    )
    c.data["scope"] = t(
        "按已说明的解除事由成立、无封顶及跨期调整估算。代通知与补偿的工资基数分开核实。",
        "假設解除事由成立，無上限及跨期調整。代通知及補償基數分開核對。",
        "Assumes verified grounds, no cap or transitional adjustment. Notice pay uses its own base.",
    )
    y, m = divmod(months, 12)
    units = D(y) + (D(1) if m >= 6 else D(".5") if m else 0)
    c.fact(t("在职月数", "受僱月數", "Service months"), months)
    c.fact(
        t("补偿折算", "補償折算", "Service factor"),
        str(units) + t("个月", "個月", " months"),
    )
    base = _unique(
        r"(?:补偿|法定)?月(?:工资)?基数(?:核定|核的|已核)?(?:为|是)?" + _NUMBER + "元",
        text,
    )
    if unlawful:
        c.source(
            "第48条、第87条",
            t(
                "不要求继续履行，违法解除赔偿金按补偿标准两倍计算",
                "不要求繼續履行，違法解除賠償金按補償標準兩倍計算",
                "Double the severance measure if reinstatement is not sought.",
            ),
        )
        c.source(
            "第25条",
            t(
                "同一解除法定赔偿与经济补偿不能叠加",
                "同一解除賠償與經濟補償不可疊加",
                "Do not add statutory severance to damages for the same termination.",
            ),
            _REG,
        )
    else:
        c.source(
            "第46条",
            t(
                "符合条件时另核经济补偿",
                "符合條件時另核經濟補償",
                "Check entitlement to statutory severance.",
            ),
        )
    if not base or not D(base):
        return c.ask(
            "wage",
            t(
                f"补偿按{units}个月折算。请补解除前十二个月应得工资明细和当地最低工资，不能只用一笔税后到账。",
                f"補償折算為{units}個月。請補解除前十二個月應得工資及當地最低工資，不能只看一筆到帳。",
                f"Factor: {units} months. Please provide gross wages due over the preceding 12 months and the local floor. A single net receipt is insufficient.",
            ),
        )
    total = D(base) * units * (2 if unlawful else 1)
    formula = f"{units} × ¥{base}" + (" × 2" if unlawful else "")
    consult_hk._calc(
        c.data,
        t("赔偿金", "賠償金", "Damages")
        if unlawful
        else t("经济补偿", "經濟補償", "Severance"),
        "¥" + _money(total),
    )
    if notice:
        c.source(
            "第40条",
            t(
                "满足条件时可选择代通知金",
                "符合條件可選擇代通知金",
                "Pay in lieu is conditional on the grounds being met.",
            ),
        )
        c.source(
            "第20条",
            t(
                "代通知金另按上月工资标准",
                "代通知金另按上月工資標準",
                "Use the preceding month’s wage for notice pay.",
            ),
            _REG,
        )
        pay = _unique(r"上个?月的?工资标准(?:为|是)?" + _NUMBER + "元", text)
        if not pay or not D(pay):
            return c.ask(
                "notice",
                t(
                    "请补上月工资标准。",
                    "請補上月工資標準。",
                    "What was the previous month’s wage standard?",
                ),
            )
        consult_hk._calc(c.data, t("代通知金", "代通知金", "Notice pay"), "¥" + pay)
        total += D(pay)
        formula += " + ¥" + pay
    return c.amount(total, None, formula)


def _overtime_rows(c, text, offer):
    if not re.search("标准工时|标准班", text) or re.search(
        "不定时|综合|不能确认|不确定|可能|更正|估计|大概|左右|还没核|待核", text
    ):
        return
    rate = _unique(
        r"(?:加班.{0,4})?时薪(?:基数)?(?:核过|已核)?(?:为|是)?" + _NUMBER + "元", text
    )
    if not rate or not D(rate):
        return
    rows = []
    # A short leave qualification may be a separate phrase immediately after the hours.
    text = re.sub(
        r"(?<=小时)[,，]\s*(?=(?:明确|且|单位|公司)?(?:不能|无法|没法)(?:安排)?补休)",
        "",
        text,
    )
    for clause in re.split("[，,。;；、\n]", text):
        h = _unique(r"(?<![\d.])" + _NUMBER + "小时", clause)
        if not h:
            continue
        days = [
            p
            for p in ("平时|平日|工作日", "休息日", "法定(?:节假|假|休假)日")
            if re.search(p, clause)
        ]
        if (
            len(days) != 1
            or not 0 < D(h) <= 24
            or re.search("不是|不属于|假如|如果|约|差不多", clause)
        ):
            return
        if "休息日" in days and not re.search(
            "(?:没法|不能|无法)(?:安排)?补休", clause
        ):
            return
        mult = (
            D(2)
            if "休息日" in days
            else D(3)
            if days[0].startswith("法定")
            else D("1.5")
        )
        rows.append((D(h), mult))
    if len(rows) < 2 or len(rows) != len(re.findall(r"\d小时", text)):
        return
    total = D(0)
    for hours, factor in rows:
        value = D(rate) * hours * factor
        total += value
        consult_hk._calc(c.data, f"{hours} h × ¥{rate} × {factor}", "¥" + _money(value))
    expr = f"¥{rate} × (" + " + ".join(f"{h} × {f}" for h, f in rows) + ")"
    return c.amount(total, offer, expr)
