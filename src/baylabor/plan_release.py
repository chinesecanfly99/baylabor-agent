"""User-facing projections of a single trusted local PacketRecovery run.

Supply a fresh executor with server-owned permissions. Refresh its blocker
and pending changes from the authoritative case before each view. Keep this
object server-side and send only the dictionary returned by run() or view().
"""
from copy import deepcopy
from decimal import Decimal
from io import BytesIO
import re
from zipfile import BadZipFile, ZipFile

from .packet_recovery import PacketRecovery


def _ask(field):
    return {"actions": [["ask", field]]}


def _delivery(manifest, package):
    version, files = package
    kinds = manifest["kinds"]
    missing = manifest["missing"]
    allowed = {"pay", "letter", "application", "evidence"}
    if (not files or version != manifest["version"] or kinds != sorted(files)
            or not set(kinds + missing) <= allowed or set(kinds).intersection(missing)):
        raise ValueError("inconsistent local package")
    for kind, data in files.items():
        with ZipFile(BytesIO(data)) as archive:
            document = "xl/workbook.xml" if kind == "pay" else "word/document.xml"
            if document not in archive.namelist() or archive.testzip() is not None:
                raise ValueError("unverified document")
    rows = []
    positive = negative = Decimal(0)
    for month, due, paid, gap in manifest["monthly"]:
        if (not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", month)
                or not all(re.fullmatch(r"-?[0-9]+[.][0-9]{2}", n) for n in (due, paid, gap))
                or Decimal(due) - Decimal(paid) != Decimal(gap)):
            raise ValueError("inconsistent local amounts")
        positive += max(Decimal(gap), 0)
        negative += max(-Decimal(gap), 0)
        rows.append([month, due, paid, gap])
    if (not rows or positive != Decimal(manifest["outstanding"])
            or negative != Decimal(manifest["excess"])):
        raise ValueError("inconsistent local totals")
    return {"version": version, "kinds": kinds[:], "missing": missing[:], "monthly": rows}


class PlanRelease:
    """Never display model text, proposed amounts, or unexecuted operations."""

    def __init__(self, case: PacketRecovery, original_plan: dict):
        if case._started:
            raise ValueError("fresh local executor required")
        self._case = case
        self._original = deepcopy(original_plan)
        self._started = False
        self._snapshot = None

    def audit_plan(self):
        """Private audit copy. This is never part of the public response."""
        return deepcopy(self._original)

    def _state(self):
        c = self._case
        return c.version, c.task, c.events, c.manifests, c.packages

    def run(self, *, instruction=""):
        if self._started:
            raise ValueError("release already attempted")
        self._started = True
        c = self._case
        if c.blocker:
            return self.view()
        actions = self._original.get("actions") if isinstance(self._original, dict) else None
        try:
            c.run(deepcopy(actions), assist=True, instruction=instruction)
            if (c.manifests and len(c.packages) == len(c.manifests)
                    and c.manifests[-1]["version"] == c.version
                    and c._waiting is None and not c.changes):
                deliveries = [_delivery(m, p) for m, p in zip(c.manifests, c.packages)]
                self._deliveries = deliveries
                self._snapshot = deepcopy(self._state())
        except (ValueError, TypeError, ArithmeticError, KeyError, IndexError, OSError, BadZipFile):
            # No partial display after a failed command or failed verification.
            self._snapshot = None
        return self.view()

    def view(self):
        c = self._case
        if c.blocker:
            return _ask("receipt" if c.blocker == "receipt" else "scope")
        if self._snapshot is None or c.changes or self._snapshot != self._state():
            return {"status": "unverified"}
        deliveries = deepcopy(self._deliveries)
        return {"actions": [["ask", "consent"]] if c.expired else [],
                "gaps": [[row[-1] for row in d["monthly"]] for d in deliveries],
                "deliveries": deliveries}
