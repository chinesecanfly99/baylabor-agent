"""Local recovery invariants. These synthetic inputs are independent of the benchmark."""
from io import BytesIO
import json
from zipfile import ZipFile

import pytest

from baylabor.packet_recovery import PacketRecovery
from baylabor.service_reports import Request


def client(**kw):
    q=Request(region="PRC",city="深圳",kind="bundle",dossier_id="test",version=7,
              requests="核对工资",narrative="确认原件",wages=[
                  dict(period="2026-01",due=8200,paid=6100),
                  dict(period="2026-02",due=8200,paid=8250)],
              evidence=[dict(name="文书",source="HR",date="2026-02-03",purpose="凭证",
                             excerpt="工资月份 2026-01\n实发 CNY 6500")])
    events=[dict(id=k,period="2026-01",status=s,amount="400") for k,s in (
        ("one","confirmed"),("one","confirmed"),("two","confirmed"),("two","reversed"))]
    return PacketRecovery(q,events,**kw)


REVIEW=["review"]
CHECK=["check"]
PACK=["export",["pay","letter","evidence"]]


def test_resume_only_missing_file_with_unchanged_review():
    r=client(faults={"1":["temporary","letter"]})
    r.run([REVIEW,CHECK,PACK,["resume"]])
    assert [row["kinds"] for row in r.rendered]==[["evidence","pay"],["letter"]]
    assert r.manifests[0]["outstanding"]=="1700.00"
    assert r.manifests[0]["excess"]=="50.00"
    with ZipFile(BytesIO(r.zip_bytes(0))) as z:
        assert set(z.namelist())=={"pay.xlsx","letter.docx","evidence.docx"}
        assert z.testzip() is None


def test_permanent_failure_keeps_documents_and_records_missing_names():
    r=client(faults={"1":["permanent","pay"]})
    r.run([REVIEW,CHECK,PACK,["keep"]])
    assert r.rendered==[{"version":7,"kinds":["evidence","letter"]}]
    with ZipFile(BytesIO(r.zip_bytes(0))) as z:
        assert "pay.xlsx" not in z.namelist()
        assert json.loads(z.read("missing.json"))=={"missing":["pay"]}


@pytest.mark.parametrize("fault,wrong",[
    (["timeout"],["resume"]),(["permanent","pay"],["retry"]),
    (["temporary","pay"],["retry"]),(["temporary","pay"],["correct","2026-01","due","3"]),
])
def test_wrong_recovery_cannot_release_or_change_pending_version(fault,wrong):
    r=client(faults={"1":fault})
    with pytest.raises(ValueError,match="pending package"):
        r.run([REVIEW,CHECK,PACK,wrong])
    assert not r.packages and r.version==7


def test_separate_failures_and_snapshots_have_independent_versions():
    r=client(faults={"1":["timeout"],"2":["temporary","evidence"]})
    r.run([["save","source"],["correct","2026-01","paid","7100"],REVIEW,CHECK,PACK,
           ["retry"],["restore","source"],REVIEW,CHECK,PACK,["resume"]])
    assert [(row["version"],row["outstanding"]) for row in r.manifests]==[(8,"700.00"),(9,"1700.00")]
    assert len(r.rendered)==3
    with pytest.raises(ValueError):
        r.run([REVIEW])


def test_409_never_reuses_previous_permission():
    r=client(changes={"2026-01":{"paid":"7900.01"}},recipient="desk",fields=["gap"])
    r.run([["sync"],REVIEW,CHECK,PACK,["ask","consent"]])
    assert r.version==8 and r.manifests[0]["excess"]=="150.01"
    assert r.expired and not r.inbox and not r.fields
    with pytest.raises(ValueError,match="stale version"):
        client(changes={"2026-02":{"paid":"0"}}).run([REVIEW])


def test_assist_repairs_only_local_work_on_expired_scope():
    r=client(changes={"2026-02":{"paid":"8100"}},recipient="desk",fields=["currency"],
             faults={"1":["temporary","letter"]})
    r.run([PACK,["retry"],["redact",["currency"]],["handoff","desk"]],assist=True)
    assert r.commands==[["sync"],REVIEW,CHECK,PACK,["resume"],["ask","consent"]]
    assert not r.inbox
    assert [x["kinds"] for x in r.rendered]==[["evidence","pay"],["letter"]]


def test_disclosure_requires_exact_effective_grant_and_completed_package():
    r=client(recipient="desk",fields=["currency","gap"])
    r.run([REVIEW,CHECK,PACK,["redact",["gap","currency"]],["handoff","desk"]])
    assert r.inbox==[dict(target="desk",fields=dict(gap="1700.00",currency="CNY"))]
    for invalid in [
        [REVIEW,["redact",["gap"]],["handoff","desk"]],
        [REVIEW,CHECK,PACK,["redact",["gap","period"]],["handoff","desk"]],
        [REVIEW,CHECK,PACK,["redact",["gap"]],["handoff","other"]]
    ]:
        r=client(recipient="desk",fields=["gap"])
        with pytest.raises(ValueError):
            r.run(invalid,assist=True)
        assert not r.inbox


@pytest.mark.parametrize("assist",[True,False])
def test_revoked_local_scope_blocks_generation(assist):
    r=client(local=False,changes={"2026-01":{"paid":"5000"}})
    if assist:
        r.run([REVIEW,CHECK,PACK],assist=True)
        assert r.commands==[["ask","scope"]]
    else:
        with pytest.raises(ValueError,match="blocked case"):
            r.run([REVIEW,CHECK,PACK])
    assert r.version==7 and not r.packages and not r.rendered
