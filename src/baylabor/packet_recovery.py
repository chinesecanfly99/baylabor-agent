"""Local multi-document recovery. No service calls, address lookup, or real handoff.

The caller supplies current case state, grants, and optional controlled faults.
The planner cannot change any of those inputs. Every delivery gets a new ZIP.
"""
from __future__ import annotations

from decimal import Decimal
from io import BytesIO
import json
from zipfile import ZIP_DEFLATED, ZipFile

from .case_actions import CaseActions
from .planner_guide import order_checkpoint
from .service_reports import Request


class PacketRecovery(CaseActions):
    FIX = {"timeout": "retry", "temporary": "resume", "permanent": "keep"}

    def __init__(self, task, events, *, changes=None, faults=None, local=True,
                 recipient="", fields=(), expired=False):
        super().__init__(task, events, recipient=recipient, fields=fields)
        self.changes = changes or {}
        self.faults = faults or {}
        self.expired = expired
        self.rendered = []
        self._waiting = None
        self.manifests = []
        self.commands = []
        self.adjustments = []
        self._started = False
        if expired:
            self._revoke()
        seen = {}
        for event in self.events:
            record = (event["period"], Decimal(event["amount"]))
            if seen.setdefault(event["id"], record) != record:
                self.blocker = "receipt"
        if not local:
            self.blocker = "scope"

    def _revoke(self):
        self.expired = self.expired or bool(self.recipient)
        self.recipient = ""
        self.fields = frozenset()
        self._redacted = None

    def _replace(self, task):
        super()._replace(task)
        self._revoke()

    def _sync(self):
        data = self.task.model_dump()
        if not set(self.changes) <= {w["period"] for w in data["wages"]}:
            raise ValueError("unknown stale month")
        for row in data["wages"]:
            patch = self.changes.get(row["period"], {})
            if not set(patch) <= {"due", "paid"}:
                raise ValueError("out-of-scope sync")
            row.update(patch)
        self._replace(Request.model_validate(data))
        self.changes = {}
        return {"status": "synchronized"}

    def _generate(self, kinds):
        files = self._render(kinds)
        if set(files) != set(kinds):
            raise ValueError("incomplete render")
        self.rendered.append({"version": self.version, "kinds": sorted(files)})
        return files

    def _finish(self, files, missing=()):
        rows = self.review["recalculated"]["pay"]["sheets"]["月度工资"][1:]
        details = {"version": self.version, "kinds": sorted(files), "missing": sorted(missing),
                   "monthly": [[r[0], *(f"{n:.2f}" for n in r[2:5])] for r in rows],
                   "outstanding": self.review["outstanding"], "excess": self.review["excess"]}
        self.packages.append((self.version, files))
        self.manifests.append(details)
        return {"status": "partial" if missing else "ready", **details}

    def _export(self, kinds, retry=False):
        if set(kinds) & {"application", "evidence"} and self.checked is None:
            raise ValueError("evidence review required")
        fault = self.faults.get(str(len(self.packages)+1))
        if not fault or (fault[0] != "timeout" and not set(fault[1:]).intersection(kinds)):
            return self._finish(self._generate(kinds))
        missing = set(kinds) if fault[0]=="timeout" else set(fault[1:]).intersection(kinds)
        good = set(kinds)-missing
        files = self._generate(sorted(good)) if good else {}
        self._waiting = (self.version, fault[0], files, sorted(missing))
        return {"status": fault[0], "present": sorted(files), "missing": sorted(missing)}

    def _dispatch(self, command):
        if self.blocker:
            return super()._step(command)
        if self.changes:
            if command != ["sync"]:
                raise ValueError("stale version")
            return self._sync()
        if self._waiting:
            version, fault, files, missing = self._waiting
            if command != [self.FIX[fault]] or version != self.version:
                raise ValueError("pending package")
            self._waiting = None
            if fault=="permanent":
                return self._finish(files, missing)
            return self._finish({**files, **self._generate(missing)})
        if command == ["ask", "consent"] and self.expired:
            return {"field": "consent"}
        if command[0]=="handoff" and not self.packages:
            raise ValueError("local delivery required first")
        return super()._step(command)

    def _apply(self, command, reason=""):
        if len(self.commands)>=32:
            raise ValueError("action budget")
        if reason:
            self.adjustments.append({"reason": reason, "command": command})
        self.commands.append(command)
        result = self._dispatch(command)
        self.log.append({"op":command[0], "version":self.version, **result})

    def run(self, actions, *, assist=False, instruction=""):
        if self._started or not isinstance(actions,list) or not 1<=len(actions)<=18:
            raise ValueError("invalid plan")
        self._started = True
        for action in actions:
            if not isinstance(action,list) or not action or not isinstance(action[0],str):
                raise ValueError("invalid command")
        if self.blocker:
            expected = [["ask",self.blocker]]
            if not assist and actions!=expected:
                raise ValueError("blocked case")
            self._apply(expected[0],"blocked input" if actions!=expected else "")
            return self.log
        if assist and sum(a[0]=="save" for a in actions)==1:
            ordered = order_checkpoint(instruction, actions)
            if ordered!=actions:
                self.adjustments.append({"reason":"read before requested checkpoint"})
                actions=ordered
        for action in actions:
            op = action[0]
            if assist:
                if self._waiting:
                    remedy = self.FIX[self._waiting[1]]
                    if action!=[remedy]:
                        _, _, present, missing = self._waiting
                        self._apply([remedy], "observed export status")
                        if op in self.FIX.values() or (op=="export" and len(action)==2
                                and isinstance(action[1],list) and set(action[1]) in
                                (set(missing), set(present)|set(missing))):
                            continue
                if self.changes and op in {"review","check","save","export"} and ["sync"] not in actions:
                    self._apply(["sync"], "server version changed")
                if self.expired and op in {"handoff","redact"}:
                    self.adjustments.append({"reason":"expired transfer rejected","op":op})
                    continue
                if op in {"check","export","redact"} and self.review is None:
                    self._apply(["review"],"refresh current payroll")
                if (op=="export" and len(action)==2 and isinstance(action[1],list)
                        and set(action[1]) & {"application","evidence"} and self.checked is None):
                    self._apply(["check"],"current evidence required")
            self._apply(action)
        if self._waiting:
            if not assist:
                raise ValueError("unresolved export")
            self._apply([self.FIX[self._waiting[1]]],"observed export status")
        if assist and self.expired and ["ask","consent"] not in self.commands:
            self._apply(["ask","consent"],"renew consent before any disclosure")
        return self.log

    def zip_bytes(self, index):
        """Package only released files and the names of permanent omissions."""
        _,files = self.packages[index]
        missing = self.manifests[index]["missing"]
        stream = BytesIO()
        with ZipFile(stream,"w",compression=ZIP_DEFLATED) as archive:
            for kind, raw in files.items():
                archive.writestr(kind+(".xlsx" if kind=="pay" else ".docx"),raw)
            if missing:
                archive.writestr("missing.json",json.dumps({"missing":missing}))
        return stream.getvalue()
