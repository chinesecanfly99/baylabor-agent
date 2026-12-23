import pytest
from cryptography.fernet import Fernet
from baylabor.case_handoff import from_register,seal,reopen,receipt_report

def small():
    return {"cases":[["C31","CNY",900,"open"],["C41","CNY",800,"pending"]],
            "receipts":[["U21","C31",60]]}


def test_model_cannot_restore_a_previous_grant():
    key=Fernet.generate_key()
    changes=[{"updates":[{"op":"correct","ref":"U21","amount":75}]}]
    token=seal(key,group="batch",revision=3,register=small(),turns=changes)
    state=reopen(key,token,group="batch",revision=3)
    assert receipt_report(state)["C31"] == ["CNY",825,"open",["U21"]]
    assert state.preview()["outbox"] == []
    assert len(state.export(["C31"]))==1
    assert state.preview()["outbox"] == []
    for name,rev in [("batch",4),("unknown",3),("batch",True)]:
        with pytest.raises(ValueError):
            reopen(key,token,group=name,revision=rev)


def test_reopening_does_not_revive_a_void():
    key=Fernet.generate_key()
    envelope=seal(key,group="X",revision=1,register=small(),turns=[{"updates":[{"op":"void","ref":"U21"}]}])
    state=reopen(key,envelope,group="X",revision=1)
    assert receipt_report(state)["C31"][1:]==[900,"open",[]]
    with pytest.raises(ValueError):
        state.apply_delta({"updates":[{"op":"pay","id":"C31","ref":"U21","amount":60}]})
    assert receipt_report(state)["C31"][1]==900


@pytest.mark.parametrize("key,value",[("grants",[]),("cases",["X"]),("receipts",[["U1","C41",12],["U1","C41",12]]),("cases",[["C31","CNY",900,"bad"]]),("receipts",[["U1","C32",10]])])
def test_register_is_structural(key,value):
    d=small()
    d[key]=value
    with pytest.raises(ValueError):
        from_register(d)
