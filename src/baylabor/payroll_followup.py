"""Small, period-scoped edits to the employee's working pay statement.

Amounts are user statements, never authenticated bank records. Only a clearly
identified addition can change an existing total automatically. A replacement
changes one identified credit, not the running total's starting balance.
"""

import re
from decimal import Decimal

RETRACT = r"(?:撤[回销銷]|取消|收回|作[废廢]|[删刪]除|撤下|withdraw|retract|undo|revoke)"
RECEIVED = r"(?:[实實]收|[实實][发發]|已付|到[账帳賬]|入[账帳賬]|收款|received|paid)"
DUE = r"(?:[应應][付得发發]|due)"
EDIT = r"(?:更正|修改|修正|[调調]整|改[动動]|改[为為]|correct(?:ion|ed)?|change)"
LAST = r"(?:最近|先前|之前|此前|上(?:一|次|回)|原[来來](?:的)?|[这這那]一?[笔筆]|last|previous)"
ADD = r"(?:[额額]外|新增|追加|另外|另[一有付]|[补補][发發付款]|增量|additional|another|extra|top[ -]?up)"
PROOF = r"(?:[银銀]行|回[单單]|流水|[查核][实實]|[确確][认認]|核[对對]|bank|statement|verified|confirmed)"
TOTAL = r"(?:累[计計]|合[计計]|[总總][额額共]|一共|total)"
NEGATED_TOTAL = re.compile(r"(?:并非|並非|非|不(?:是|属于|屬於|算)?|not (?:the |a )?)\s*" + TOTAL, re.IGNORECASE)
NO_ADD = re.compile(r"(?:不要|不用|无需|無需|别|別)(?:再|重复|重複)?(?:相?加|累加|计入|計入)|do not add|don't add", re.IGNORECASE)
DUPLICATE = re.compile(
    r"(?<!不是)(?<![不非])(?:同一份|同[一壹]?)[笔筆张張份]|(?:重[复複]|重[发發]|再[发發]).{0,10}(?:回[单單]|[凭憑][证證]|[转轉][账帳賬]|付款|流水)|"
    r"不是(?:第[二2]|另一|新的一?)[笔筆]|same (?:receipt|transfer|deposit)|duplicate (?:receipt|payment)", re.IGNORECASE
)
DISTINCT = re.compile(r"第[二三四五2-9][笔筆]|另[外一]一?[笔筆]|又一[笔筆]|不同[一笔筆]|不是同一[笔筆]|separate (?:payment|deposit)", re.IGNORECASE)
_UNKNOWN = r"(?:未知|不[详詳]|待核|无法核实|無法核實|不再[确確][认認]|unknown|unconfirmed)"
_RESTORE = r"(?:恢[复復]|改回|沿用|restore|revert)"
_REPLACE = r"(?:替[换換]|取代|覆[盖蓋]|replace)"


def related(text):
    return bool(DUPLICATE.search(text) or
                re.search(rf"(?:{RETRACT}|{_RESTORE}|{EDIT}).{{0,18}}(?:{DUE}|{RECEIVED}|{ADD}|回[单單])", text, re.IGNORECASE))


def retract_or_exclude(note, text, other):
    """No numeric guessing. Returns True only for an unambiguous disposition."""
    def has(pattern):
        return re.search(pattern, text, re.IGNORECASE) is not None

    if has(DUE) and has(rf"{RETRACT}.{{0,24}}{EDIT}|{_RESTORE}.{{0,14}}{DUE}|{DUE}.{{0,12}}{_RESTORE}"):
        note.due = note.previous_due.pop() if note.previous_due else ""
        return True
    if has(rf"{RETRACT}.{{0,16}}(?:{RECEIVED}|{ADD})|{RECEIVED}.{{0,8}}{_UNKNOWN}"):
        # Withdrawal of a single credit cannot silently erase the whole month.
        if has(rf"{LAST}.{{0,8}}(?:{ADD}|[笔筆])") and not has(r"全部|所有|整月|all"):
            if note.credits and note.paid and Decimal(note.credits[-1]) <= Decimal(note.paid):
                note.paid = f"{Decimal(note.paid)-Decimal(note.credits.pop()):.2f}"
            else:
                note.paid, note.credits = "", []
        else:
            note.paid, note.credits = "", []
        note.pending = note.candidate = ""
        return True
    if other and has(r"不(?:属[于於]|屬於|是|算|[计計]入).{0,4}(?:工[资資]|薪[资資金])|not (?:salary|wages)"):
        if note.pending == "other":
            note.pending = note.candidate = ""
        return True
    return False


def confirm_total(note, value):
    if not note.paid or Decimal(note.paid) != Decimal(value):
        note.credits = []
    note.paid, note.pending, note.candidate = value, "", ""


def credit(note, value, *, replace=False):
    """Do not cross a withdrawal, overflow, or subtract untrusted excess."""
    previous = Decimal(note.paid) if note.paid else None
    amount = Decimal(value)
    if previous is None or (replace and not note.credits) or (not replace and amount <= 0):
        note.pending, note.candidate = "receipt", ""
        return
    prior = Decimal(note.credits[-1]) if replace else Decimal(0)
    total = previous - prior + amount
    if previous < prior or not 0 <= total < 10_000_000:
        note.pending, note.candidate = "receipt", ""
        return
    note.credits = [*(note.credits[:-1] if replace else note.credits), value][-24:]
    note.paid, note.pending, note.candidate = f"{total:.2f}", "", ""


def update_payment(note, text, value):
    """Return whether this was a new/corrected single payment, not a total."""
    clean = NEGATED_TOTAL.sub("", text)
    def has(pattern):
        return re.search(pattern, clean, re.IGNORECASE) is not None

    addition = has(ADD) or bool(NEGATED_TOTAL.search(text))
    if addition and has(TOTAL):
        note.pending, note.candidate = "receipt", value
        return True
    if has(_REPLACE) or (has(EDIT) and addition):
        # A reference to an earlier non-last row is not uniquely addressable.
        if (len(note.credits) == 1 or has(r"最后一[笔筆]|最後一[笔筆]|最近一[笔筆]|上一[笔筆]|last (?:deposit|payment)")) and addition:
            credit(note, value, replace=True)
        else:
            note.pending, note.candidate = "receipt", ""
        return True
    if has(TOTAL):
        confirm_total(note, value)
        return True
    if DUPLICATE.search(text) or NO_ADD.search(text):
        return True
    if not addition:
        return False
    explicit = has(r"新增|[额額]外|增量|additional") or NEGATED_TOTAL.search(text)
    if not explicit or not (has(PROOF) or has(RECEIVED)):
        return False
    if any(Decimal(x) == Decimal(value) for x in note.credits) and not DISTINCT.search(text):
        # Equal amounts alone neither prove a duplicate nor prove a new payment.
        note.pending, note.candidate = "receipt", value
    else:
        credit(note, value)
    return True
