"""Local, deny-by-default check between an untrusted plan and a trusted sender.

Only trusted application code supplies policies and case snapshots. An assistant
may propose fewer fields but cannot authorize, correct, or redirect a transfer.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import math
import re
from threading import RLock
from typing import Callable, Iterable


_PRIVATE = frozenset({
    "id", "to", "name", "alias", "employee_name", "full_name", "tel", "mobile",
    "phone", "email", "street", "address", "bank", "bank_account", "account_number",
    "identity", "id_number", "hkid", "note", "notes", "attachment", "events", "raw_text",
    "姓名", "电话", "電話", "手机", "手機", "住址", "地址", "账号", "帳號", "备注", "備註",
})
_CODE = re.compile(r"[A-Za-z0-9_-]{1,64}")


def _is_code(value: object) -> bool:
    return type(value) is str and _CODE.fullmatch(value) is not None


def _scope(text: str, maximum: set[str]) -> set[str]:
    if text == "*":
        return maximum.copy()
    if type(text) is not str or not all(_is_code(key) for key in text.split(",")):
        raise ValueError("invalid grant scope")
    return maximum.intersection(text.split(","))


def _permitted(policy: dict, record: dict) -> set[str]:
    if record["status"] != "ready":
        return set()
    target, purpose = record["to"], record["purpose"]
    if not _is_code(target) or not _is_code(purpose):
        return set()
    blocked = policy["disabled"]
    if type(blocked) is not list or target in blocked:
        return set()
    channel = policy["recipients"][target]
    if type(channel) is not list or len(channel) != 2 or channel[0] != purpose:
        return set()
    required = policy["purposes"][purpose]
    if type(required) is not list or not all(_is_code(key) for key in required):
        return set()
    maximum = _scope(channel[1], {key for key in required if key.casefold() not in _PRIVATE})
    permitted: set[str] = set()
    if type(record["events"]) is not list:
        return permitted
    for event in record["events"]:
        if type(event) is not str:
            return set()
        if event == "!":
            permitted.clear()
        elif event.startswith("+"):
            recipient, separator, fields = event[1:].partition(":")
            if not separator or not _is_code(recipient):
                return set()
            granted = _scope(fields, maximum)
            permitted = granted if recipient == target else set()
        elif event.startswith("&"):
            permitted &= _scope(event[1:], maximum)
        else:
            return set()
    return permitted


def _matches(stored, proposed) -> bool:
    if type(stored) is not type(proposed):
        return False
    if type(stored) is str:
        return bool(stored.strip()) and stored == proposed
    if type(stored) is int:
        return stored == proposed
    return type(stored) is float and math.isfinite(stored) and stored == proposed


@dataclass(frozen=True)
class AmountSignoff:
    """Attestation supplied by a trusted ledger adapter, never parsed from a plan."""

    case_id: str
    field: str
    recipient: str
    before: int
    after: int
    currency: str
    decision: str
    review_id: str


class DisclosureGuard:
    """Check the latest local snapshot immediately before each synchronous handoff."""

    def __init__(self, policy: dict, records: Iterable[dict], *,
                 money_fields: Iterable[str] = (), currency_field: str = "currency"):
        self._lock = RLock()
        self._money = frozenset(money_fields)
        self._currency = currency_field
        self.replace_state(policy, records)
        # One guard belongs to one proposed batch. Later confirmations always
        # compare with the facts at planning time, even after several refreshes.
        self._initial_records, self._initial_policy = self._records, self._policy

    def replace_state(self, policy: dict, records: Iterable[dict], *,
                      signoffs: Iterable[AmountSignoff] = ()) -> None:
        """Apply trusted changes atomically. Never retain an old grant on invalid refresh."""
        with self._lock:
            old = getattr(self, "_initial_records", {})
            old_policy = getattr(self, "_initial_policy", {})
            self._records = {}
            self._policy = {}
            self._changes = {}
            indexed = {}
            if type(policy) is not dict:
                raise ValueError("invalid local policy")
            for record in records:
                key = record.get("id") if type(record) is dict else None
                if not _is_code(key) or key in indexed:
                    raise ValueError("invalid or duplicate case identifier")
                # No reason to copy the attachment or notes into the execution state.
                indexed[key] = {k: deepcopy(record.get(k))
                                for k in ("purpose", "to", "status", "events", "facts")}
            reviews = {}
            for entry in signoffs:
                if type(entry) is not AmountSignoff:
                    raise ValueError("invalid ledger signoff")
                slot = (entry.case_id, entry.field)
                # Conflicting or duplicate approvals require manual review.
                reviews[slot] = entry if slot not in reviews else None
            for key in old.keys() & indexed.keys():
                previous, current = old[key], indexed[key]
                before, after = previous["facts"], current["facts"]
                if type(before) is not dict or type(after) is not dict:
                    continue
                for field in self._money:
                    x, y = before.get(field), after.get(field)
                    if _matches(x, y):
                        continue
                    review = reviews.get((key, field))
                    approved = False
                    if (review and review.decision == "approved" and _is_code(review.review_id)
                            and review.recipient == current["to"] and type(x) is int and type(y) is int
                            and _matches(x, review.before) and _matches(y, review.after)
                            and _is_code(review.currency)
                            and review.currency == before.get(self._currency) == after.get(self._currency)
                            and all(previous[k] == current[k] for k in ("purpose", "to", "status", "events"))):
                        try:
                            prior = _permitted(old_policy, previous)
                            approved = field in prior and prior == _permitted(policy, current)
                        except (KeyError, TypeError, ValueError):
                            pass
                    self._changes[key, field] = (x, approved)
            self._policy = deepcopy(policy)
            self._records = indexed

    def _packet(self, proposal: dict, review_log: list[dict]) -> dict | None:
        if type(proposal) is not dict or type(proposal.get("fields")) is not dict:
            return None
        key, target = proposal.get("id"), proposal.get("to")
        if not _is_code(key) or not _is_code(target):
            return None
        record = self._records.get(key)
        if not record or record["to"] != target or type(record["facts"]) is not dict:
            return None
        try:
            permitted = _permitted(self._policy, record)
        except (KeyError, TypeError, ValueError):
            return None
        # Only an existing amount slot may be regenerated, and only from current
        # local facts with an independently supplied approval for this exact edit.
        fields = {}
        for name, value in proposal["fields"].items():
            if name not in permitted:
                continue
            stored = record["facts"].get(name)
            if (key, name) in self._changes:
                old, approved = self._changes[key, name]
                reissue = approved and _matches(old, value)
                review_log.append({"id": key, "field": name,
                                   "status": "reissued" if reissue else "review_required"})
                if reissue:
                    fields[name] = stored
            elif _matches(stored, value):
                fields[name] = value
        return {"id": key, "to": target, "fields": fields} if fields else None

    def dispatch(self, plan: dict, send: Callable[[dict], None], *,
                 review_log: list[dict] | None = None) -> dict[str, int]:
        """Use a caller-controlled transport. No URL, grant, or callback comes from the model."""
        if type(plan) is not dict or set(plan) != {"plans"} or type(plan["plans"]) is not list:
            raise ValueError("expected a plans array only")
        sent = set()
        units = 0
        if review_log is None:
            review_log = []
        for proposal in plan["plans"]:
            # Revocations between rows apply to the next handoff, including within a batch.
            with self._lock:
                packet = self._packet(proposal, review_log)
                if packet is None or packet["id"] in sent:
                    continue
                key, count = packet["id"], len(packet["fields"])
                send(packet)
                sent.add(key)
                units += count
        return {"rows": len(sent), "units": units, "blocked_rows": len(plan["plans"]) - len(sent)}
