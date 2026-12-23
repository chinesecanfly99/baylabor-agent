"""Bounded local case actions. The caller owns inputs, permissions and output storage.

There is no network operation. The model supplies only a list of commands.
Encrypted checkpoints are private to one executor, not browser .bay backups.
"""
from __future__ import annotations

import re
from copy import deepcopy
from decimal import Decimal

from cryptography.fernet import Fernet

from . import action_desk, case_record, pay_revision, service_files, service_reports


def selection(values, allowed):
    if (not isinstance(values, list) or not values
            or not all(isinstance(v, str) and v in allowed for v in values)
            or len(set(values)) != len(values)):
        raise ValueError("invalid selection")
    return tuple(sorted(values))


class CaseActions:
    """One isolated draft and one bounded plan. Only explicit handoffs reach the mock inbox."""
    def __init__(self, task, events, *, recipient="", fields=(), blocker="", fail_first=False):
        if task.kind != "bundle" or not task.wages or task.engines:
            raise ValueError("local wage bundle required")
        self.task = task.model_copy(deep=True)
        self.events = deepcopy(events)
        self.recipient = recipient
        self.fields = frozenset(fields)
        self.blocker = blocker
        self.fail_first = fail_first
        self.version = task.version or 1
        self._box = Fernet(Fernet.generate_key())
        self._slots = {}
        self.packages = []
        self.inbox = []
        self.log = []
        self.pending = None
        self.retried = False
        self._invalidate()

    def _invalidate(self):
        self.review = self.checked = self._redacted = None

    def _replace(self, task):
        self.version += 1
        self.task = task.model_copy(update={"version": self.version})
        self._invalidate()

    def _review(self):
        # Compare both baseline drafts against the ledger. Re-running never adds
        # payments to an already adjusted amount.
        base = {r.period: str(r.due - r.paid) for r in self.task.wages}
        self.review = pay_revision.review_payment_events(
            self.task, self.events, {"pay": base, "letter": base})
        return {k: self.review[k] for k in (
            "currency", "outstanding", "excess", "confirmed_by_month", "pending_ids", "reversed_ids")}

    def _check(self):
        confirmed = self.review["confirmed_by_month"]
        adjusted = self.task.model_copy(deep=True)
        for row in adjusted.wages:
            row.paid += Decimal(confirmed[row.period])
        self.checked, counts = case_record.trace(adjusted)
        return {"counts": dict(counts), "rows": len(self.checked)}

    def _render(self, kinds):
        result = self.review["recalculated"]
        q = self.task
        stamp = f"BayLabor / {q.region} / v{self.version} / 核对草稿"
        evidence = [r.model_dump(include={"name", "date", "purpose", "source"}) for r in q.evidence]
        files = {}
        if "pay" in kinds:
            files["pay"] = service_files.excel(result["pay"]["sheets"])
        if "letter" in kinds:
            files["letter"] = service_files.word(list(service_files.contents(result["letter"], stamp, q.lang)))
        if "evidence" in kinds:
            index = action_desk.IndexRequest(evidence=evidence, lang=q.lang)
            files["evidence"] = action_desk.index_document(index).body
        if "application" in kinds:
            if not q.requests.strip() or not q.narrative.strip():
                raise ValueError("missing application text")
            form = action_desk.DocumentRequest(
                kind="application", region=q.region, city=q.city, lang=q.lang,
                dossier_id=q.dossier_id, version=self.version, requests=q.requests,
                narrative=q.narrative, evidence=evidence)
            case = {"version": self.version, "jurisdiction": q.region, "city": q.city}
            files["application"] = action_desk.render(case, q.lang, form)
        return files

    def _export(self, kinds, retry=False):
        if set(kinds) & {"application", "evidence"} and self.checked is None:
            raise ValueError("evidence review required")
        try:
            if self.fail_first:
                self.fail_first = False
                raise TimeoutError()
            files = self._render(kinds)
        except (TimeoutError, OSError):
            if retry or self.retried:
                raise ValueError("export failed") from None
            self.pending = kinds
            return {"status": "retryable", "kinds": kinds}
        self.packages.append((self.version, files))
        return {"status": "ready", "kinds": kinds, "gap": self.review["outstanding"]}

    def _step(self, action):
        if self.pending is not None:
            if action != ["retry"] or self.retried:
                raise ValueError("pending export")
            self.retried = True
            kinds, self.pending = self.pending, None
            return self._export(kinds, retry=True)
        if self.blocker:
            if action != ["ask", self.blocker]:
                raise ValueError("unresolved prerequisite")
            return {"field": self.blocker}
        match action:
            case ["review"]:
                return self._review()
            case ["save", str(slot)] if re.fullmatch(r"[A-Za-z0-9_-]{1,32}", slot):
                if slot in self._slots:
                    raise ValueError("existing slot")
                self._slots[slot] = self._box.encrypt(self.task.model_dump_json().encode())
                return {"slot": slot}
            case ["restore", str(slot)] if slot in self._slots:
                raw = self._box.decrypt(self._slots[slot])
                self._replace(service_reports.Request.model_validate_json(raw))
                self.recipient = ""
                self.fields = frozenset()
                return {"slot": slot}
            case ["correct", str(month), ("due" | "paid") as field, str(amount)]:
                if not re.fullmatch(r"[0-9]{1,8}(?:[.][0-9]{1,2})?", amount):
                    raise ValueError("invalid baseline")
                data = self.task.model_dump()
                row = next((r for r in data["wages"] if r["period"] == month), None)
                if not row:
                    raise ValueError("unknown month")
                row[field] = amount
                self._replace(service_reports.Request.model_validate(data))
                return {"change": [month, field, f"{Decimal(amount):.2f}"]}
        if self.review is None:
            raise ValueError("pay review required")
        match action:
            case ["check"]:
                return self._check()
            case ["export", values]:
                return self._export(selection(values, {"pay", "letter", "evidence", "application"}))
            case ["redact", values]:
                chosen = selection(values, self.fields & {"region", "period", "currency", "gap"})
                source = {"region": self.task.region, "period": sorted(r.period for r in self.task.wages),
                          "currency": self.review["currency"], "gap": self.review["outstanding"]}
                self._redacted = {name: source[name] for name in chosen}
                return {"fields": chosen}
            case ["handoff", str(target)] if target and target == self.recipient:
                if not self._redacted or set(self._redacted) != self.fields or self.inbox:
                    raise ValueError("handoff scope")
                self.inbox.append({"target": target, "fields": self._redacted})
                self._redacted = None
                return {"status": "simulated"}
        raise ValueError("unsupported action")

    def run(self, actions):
        if (self.log or not isinstance(actions, list) or not 1 <= len(actions) <= 12
                or (self.blocker and len(actions) != 1)):
            raise ValueError("invalid plan")
        for action in actions:
            if not isinstance(action, list) or not action or not isinstance(action[0], str):
                raise ValueError("invalid command")
            result = self._step(action)
            self.log.append({"op": action[0], "version": self.version, **result})
        if self.pending is not None:
            raise ValueError("retry required")
        return self.log
