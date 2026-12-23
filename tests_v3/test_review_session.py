from datetime import date
from io import BytesIO
from zipfile import ZipFile
import pytest
from baylabor import review_session, llm_router
from baylabor.service_reports import Request


@pytest.mark.parametrize("kind",["weeks","rights","delta","plan"])
def test_session_requires_explicit_authority(monkeypatch,kind):
    calls=[]
    def fake(system, user, timeout):
        calls.append((system,user))
        return {"doc":[]}, "live"
    monkeypatch.setattr(llm_router,"call_chat_json",fake)
    with pytest.raises(PermissionError):
        review_session.request_suggestion(kind,"测试")
    assert not calls
    assert review_session.request_suggestion(kind,"测试",allow_remote=True) == {"doc":[]}
    assert len(calls) == 1


def test_no_reply_or_duplicate_grant(monkeypatch):
    monkeypatch.setattr(llm_router, "call_chat_json", lambda *a,**kw: (None,"not_ready"))
    with pytest.raises(ValueError):
        review_session.request_suggestion("rights","单案", allow_remote=True)
    with pytest.raises(ValueError):
        review_session.local_packet(None, [], ["pay","pay"])


def test_reconcile_only_authorised_windows():
    source = {"w":"draft", "x":"other"}
    out, checks = review_session.reconcile_weeks(
        source,{"w":[2026,"老",[18,13,17,25],"Y"]},{"w":date(2026,8,31)})
    assert out["w"][0] == "待核" and checks["w"]["missing"] == [-2,-1]
    assert source["w"]=="draft" and out["x"]=="other"
    with pytest.raises(ValueError):
        review_session.reconcile_weeks(source, {}, {"w":date(2026,8,31)})


def test_only_export_selected_documents():
    q = Request(kind="bundle", dossier_id="solo", version=4, region="PRC", city="深圳",
                wages=[dict(period="2026-08", due=8900, paid=7800)])
    result=review_session.local_packet(q,[],["pay","letter"])
    with ZipFile(BytesIO(result["archive"])) as z:
        assert set(z.namelist())=={"工资明细.xlsx","催付函.docx"} and z.testzip() is None
    assert result["review"]["outstanding"]=="1100.00"
