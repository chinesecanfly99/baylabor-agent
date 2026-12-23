"""Server-side adapters for explicit, local-first case reviews.

This module has no automatic background calls. Only request_suggestion invokes
the configured provider. Never accept the grant or date from a model response.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from . import matter_state, planner_guide, rights_review, week_review
from .case_actions import CaseActions, selection


def request_suggestion(kind: str, redacted_text: str, *, allow_remote=False):
    """Optional one-record JSON adapter. Pass instructions or one turn, not a dossier."""
    if allow_remote is not True:
        raise PermissionError("provider consent required")
    if not isinstance(redacted_text, str) or not redacted_text.strip() or len(redacted_text)>12000:
        raise ValueError("invalid input")
    from .llm_router import call_chat_json

    prompts = {"weeks": week_review.extraction_messages, "rights": rights_review.review_messages,
               "delta": matter_state.extraction_messages, "plan": planner_guide.plan_messages}
    if kind not in prompts:
        raise ValueError("unknown review")
    system, user = prompts[kind](redacted_text)
    data, status = call_chat_json(system["content"], user["content"], timeout=120)
    if status != "live" or not isinstance(data, dict):
        raise ValueError("no usable response")
    return data


def reconcile_weeks(draft, extracted, periods, *, texts=None):
    """Use every confirmed weekly record for the covered period, leave other topics untouched."""
    if not all(isinstance(x, dict) for x in (draft,extracted,periods)):
        raise ValueError("records expected")
    revised, checks = deepcopy(draft), {}
    for key, end in periods.items():
        if not isinstance(end, date) or key not in draft:
            raise ValueError("confirm work records")
        if texts is None:
            if key not in extracted:
                raise ValueError("missing work record")
            result = week_review.review_weeks(extracted[key], period_end=end)
        else:
            result = week_review.review_with_fallback(
                extracted.get(key), text=texts.get(key, ""), period_end=end)
        checks[key] = result
        if result["decision"] is not None:
            revised[key] = result["decision"]
    return revised, checks


def local_packet(task, events, kinds):
    """Prepare one local packet from approved facts and document names. No planner or transfer."""
    chosen = selection(kinds, {"pay","evidence","letter","application"})
    case = CaseActions(task, events)
    actions = [["review"]]
    if set(chosen) & {"evidence","application"}:
        actions.append(["check"])
    actions.append(["export",list(chosen)])
    case.run(actions)
    version, files = case.packages[0]
    names = {"pay":"工资明细.xlsx","application":"申请书草稿.docx",
             "letter":"催付函.docx","evidence":"证据目录.docx"}
    data = BytesIO()
    with ZipFile(data, "w", compression=ZIP_DEFLATED) as archive:
        for kind, payload in files.items():
            archive.writestr(names[kind],payload)
    return {"archive":data.getvalue(),"version":version,"review":case.log[0],"trace":case.log}
