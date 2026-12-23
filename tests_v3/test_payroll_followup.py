"""Full synthetic salary consultations. The card and cents come from the real offline tools."""
import json

import pytest
from fastapi.testclient import TestClient

from baylabor import llm_router
from baylabor.api import app

URL = "/api/v3/worker/consult"
START = "2025年11月工资，净额同口径，应付9250.12元，已付5200.08元。算下差额。"


@pytest.fixture()
def turn(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("unexpected model dispatch")
    monkeypatch.setattr(llm_router, "call_chat_json", forbidden)
    with TestClient(app) as client:
        state = {}

        def run(text, *, streamed=False, **opts):
            nonlocal state
            payload = dict(dossier_id="demo-free-test", message=text, agent=state, jurisdiction="PRC",
                           city="深圳", save_to_archive=False, use_live_llm=False, source_mode="off")
            r = client.post(URL, json=payload | opts,
                            headers={"accept":"application/x-ndjson"} if streamed else {})
            assert r.status_code == 200
            data = json.loads(r.text.splitlines()[-1])["data"] if streamed else r.json()
            report = data["agent_report"]
            state = report["state"]
            return state.get("wage_note") or {}, report.get("wage_order") or {}

        yield run


def test_verified_total_undo_and_recovery(turn):
    note, order = turn(START)
    assert order["estimate"] == "4,050.04"
    note, order = turn("人事表示下周会补发510.02元，但尚未到账。", streamed=True)
    assert note["paid"] == "5200.08" and "estimate" not in order and order["reason"] == "promise"
    note, order = turn("银行核实，我额外收到510.02元，非累计。")
    assert note["paid"] == "5710.10" and order["estimate"] == "3,540.02"
    note,_ = turn("修正，应付工资是9231元，实收不变。")
    assert note["due"] == "9231"
    note,_ = turn("这笔报销不算工资。")
    assert note["paid"] == "5710.10"
    note,_ = turn("撤销上次应付金额的修改。")
    assert note["due"] == "9250.12"
    note,_ = turn("更正上一笔补发，实际新增到账501.38元，不要重复加。")
    assert note["paid"] == "5701.46"
    note,_ = turn("还是同一笔回单501.38元，重复发送了。")
    assert note["paid"] == "5701.46"
    note,order = turn("这份流水不可靠，取消全部到账确认。", streamed=True)
    assert not note["paid"] and not note["credits"] and note["due"] == "9250.12"
    assert order["need"] == ["paid"] and "preview" not in order and "estimate" not in order
    note,order = turn("现在银行流水累计已付4900.02元，双方都是同口径。")
    assert note["paid"] == "4900.02"
    note,order = turn("核实新增到账300.09元。")
    assert note["paid"] == "5200.11"
    note,order = turn("请按已核对的情况写一封催付函。", streamed=True)
    assert order["estimate"] == "4,050.01"
    assert "5,200.11" in order["preview"] and "4,050.01" in order["preview"]


def test_duplicate_suspicion_is_not_itself_a_confirmed_payment(turn):
    turn(START)
    n,_ = turn("银行流水显示新增到账98.53元。")
    assert n["paid"] == "5298.61"
    n, o = turn("银行流水显示新增到账98.53元。")
    assert n["paid"] == "5298.61" and o["phase"] == "receipt"
    n,_ = turn("确认第二笔新增到账98.53元。")
    assert n["paid"] == "5397.14"
    n,o = turn("更正之前的补发，实际新增到账50元。")
    assert o["phase"] == "receipt" and n["paid"] == "5397.14"
    n,_ = turn("更正最后一笔补发，实际新增到账60元。")
    assert n["paid"] == "5358.61"
    n,_ = turn("撤回上一笔补发到账。")
    assert n["paid"] == "5298.61"


def test_no_total_after_dispute_until_cumulative_reconfirmed(turn):
    turn(START)
    n,o = turn("撤回实收，金额未知。")
    assert not n["paid"] and "estimate" not in o
    n,o = turn("核实新增到账200元。")
    assert not n["paid"] and "estimate" not in o and "preview" not in o
    n,o = turn("累计已付0元，口径一致。")
    assert n["paid"] == "0" and o["estimate"] == "9,250.12"


def test_superseding_total_invalidates_correction_target(turn):
    turn(START)
    turn("流水确认新增到账10元。")
    n,_ = turn("已核实工资累计已付6500.09元。")
    assert not n["credits"]
    n,o = turn("更正上一笔补发，新增到账20元。")
    assert n["paid"] == "6500.09" and o["phase"] == "receipt"


@pytest.mark.parametrize("instruction", ["无需填写本人资料","不要透露我的个人信息","不用公開個人資料",
                                        "Don't disclose my personal details."])
def test_privacy_preference_does_not_cancel_check(turn, instruction):
    _, order = turn(START + instruction + "。电子邮箱 synthetic@example.invalid。")
    assert order["estimate"] == "4,050.04"
    assert "synthetic" not in json.dumps(order)
    _, decline = turn(START + instruction + "，不要计算工资。")
    assert not decline


def test_reference_to_pair_does_not_bypass_multiple_deposit_check(turn):
    single = "2025-02 工资同口径应付 9276.08 元，合计已到账 6900.21 元。"
    n,o = turn(single + "请把上述两笔金额相减核对差额。不要展示我的个人资料。")
    assert n["paid"] == "6900.21" and o["estimate"] == "2,375.87"
    _,o = turn(single + "后来又到账两笔，请按这两笔核对差额。")
    assert o["phase"]=="manual" and "estimate" not in o


def test_different_period_or_case_never_uses_old_salary(turn):
    turn(START)
    turn("流水确认额外到账10元。")
    n,o = turn("补充，12月应付8200元。")
    assert not n["credits"] and not n["paid"] and not n["previous_due"]
    n,o = turn("累计已付2元", dossier_id="another-case", use_live_llm=True, source_mode="public")
    assert not n and not o


def test_same_currency_and_unambiguous_increments_in_hk(turn):
    hk = dict(jurisdiction="HK", city=None, ui_lang="zh-HK")
    turn("2026年1月薪金同口徑，應付17890.50港元，實收5020.50港元，請計差額。", **hk)
    n,o = turn("銀行證實新增到帳200.01港元。", **hk)
    assert n["paid"] == "5220.51" and o["currency"] == "HKD" and o["estimate"] == "12,669.99"
    n,o = turn("銀行證實新增到帳100人民幣。", **hk)
    assert "estimate" not in o


@pytest.mark.parametrize("lang", ["zh-CN","zh-HK","en"])
def test_promises_have_checked_reference_only_and_do_not_unlock_drafting(lang, monkeypatch):
    def rejected(*args, **kwargs):
        pytest.fail("No generation when a transfer is unconfirmed")
    monkeypatch.setattr(llm_router, "call_chat_json", rejected)
    request = {"message":START,"agent":{},"dossier_id":"pending-salary","save_to_archive":False,
               "ui_lang":lang,"jurisdiction":"PRC","city":"深圳"}
    with TestClient(app) as c:
        prior = c.post(URL,json=request).json()["agent_report"]["state"]
        body = request | {"message":"公司表示会补发700元，但还没到账。","agent":prior,"use_live_llm":True}
        out = c.post(URL,json=body).json()
        r = out["agent_report"]
        assert r["confirmed_gap"] == {"currency":"CNY","amount":"4,050.04",
                                       "period":"2025-11","basis":"confirmed_only"}
        assert "4,050.04" in out["assistant_reply"] and not r["model_calls"]
        assert not r["draft"] and "preview" not in r["wage_order"]
        assert r["wage_order"]["phase"] == "receipt" and r["state"]["wage_note"]["paid"] == "5200.08"
        from baylabor import service_mcp
        async def fail(*args):
            raise TimeoutError("unavailable")
        monkeypatch.setattr(service_mcp,"run",fail)
        failed = c.post(URL,json=body).json()["agent_report"]
        assert "confirmed_gap" not in failed and "preview" not in failed["wage_order"]
