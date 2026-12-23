"""Offline wage handoff between separate sessions on trusted devices.

The key belongs to the caller, separately from the opaque archive. Only confirmed
whole-unit facts are imported. No contacts, grants, balance or draft decisions.
The caller must provide its trusted case identifier and current revision.
"""
from __future__ import annotations
from cryptography.fernet import Fernet, InvalidToken
import json
import re
from .matter_state import MatterState, _parse

_SCHEMA="baylabor-wage-journal/1"


def from_register(register):
    if type(register) is not dict or set(register)!={"cases","receipts"}:
        raise ValueError("invalid register")
    if not all(type(x) is list and len(x)<=2000 for x in register.values()):
        raise ValueError("invalid row count")
    updates=[]
    for row in register["cases"]:
        if type(row) is not list or len(row)!=4:
            raise ValueError("invalid case")
        k,c,g,status=row
        if status not in ("open","pending","withdrawn"):
            raise ValueError("invalid opening state")
        updates.append({"op":"create","id":k,"currency":c,"amount":g})
        if status!="open":
            updates.append({"op":"pending" if status=="pending" else "withdraw","id":k})
    seen=set()
    for row in register["receipts"]:
        if type(row) is not list or len(row)!=3:
            raise ValueError("invalid receipt")
        ref,k,value=row
        if not isinstance(ref,str) or ref in seen:
            raise ValueError("duplicate or invalid reference")
        seen.add(ref)
        updates.append({"op":"pay","id":k,"ref":ref,"amount":value})
    state=MatterState()
    state.apply_delta({"updates":updates})
    return state


def _context(group,revision):
    if (type(group) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",group)
            or type(revision) is not int or not 1 <= revision < 2**53):
        raise ValueError("expected a trusted group and revision")
    return {"group":group,"revision":revision,"schema":_SCHEMA}


def rebuild(register,turns):
    state=from_register(register)
    if not isinstance(turns,list) or len(turns)>200:
        raise ValueError("invalid history")
    for t in turns:
        if not isinstance(t,dict) or not isinstance(t.get("updates"),list) or len(t["updates"])>2000:
            raise ValueError("invalid change set")
        state.apply_delta(t)
    return state


def seal(key, *, group, revision, register, turns):
    data={**_context(group,revision),"register":register,"turns":turns}
    encoded=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
    if len(encoded)>1000000:
        raise ValueError("archive too large")
    rebuild(register,turns)
    return Fernet(key).encrypt(encoded)


def reopen(key,token,*,group,revision):
    expected=_context(group,revision)
    if not isinstance(token,bytes) or len(token)>1400000:
        raise ValueError("invalid archive size")
    try:
        data=_parse(Fernet(key).decrypt(token).decode())
    except (InvalidToken,UnicodeError,ValueError) as exc:
        raise ValueError("could not open the archive") from exc
    if set(data)!=set(expected)|{"register","turns"} or any(data[k]!=v for k,v in expected.items()):
        raise ValueError("case or revision mismatch")
    return rebuild(data["register"],data["turns"])


def receipt_report(state):
    # This local view intentionally includes reference identifiers. Never send as a grant.
    refs={k:[] for k in state._matters}
    for ref,item in state._payments.items():
        if item.active:
            refs[item.matter].append(ref)
    return {r["id"]:[r["currency"],r["balance"],r["status"],sorted(refs[r["id"]])]
            for r in state.preview()["cases"]}
