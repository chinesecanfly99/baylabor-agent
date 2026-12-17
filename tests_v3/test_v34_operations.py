"""Simulated providers only. No external traffic, live tokens or billable operations."""
import json
import secrets
import zipfile
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from baylabor.api import app
from baylabor import accounts, operations as ops, llm_router


@pytest.fixture
def client(monkeypatch):
    with TestClient(app, base_url="https://testserver") as c:
        yield c


def login(c, monkeypatch, role="admin"):
    password = secrets.token_hex(22)
    monkeypatch.setenv("BAYLABOR_"+role.upper()+"_PASSWORD", password)
    c.headers["X-Baylabor-Admin"] = "1"
    assert c.post("/api/ops/login", json={"role":role, "password":password}).status_code == 200
    return password


def test_roles_and_logging(client, monkeypatch):
    c = client
    assert c.get("/api/ops/summary").status_code == 401
    assert c.get("/api/v2/settings").status_code == 401
    assert c.post("/api/ops/login", json={}).status_code == 403
    c.headers["x-baylabor-admin"] = "1"
    assert c.post("/api/ops/login", json={"role":"admin","password":"unconfigured"}).status_code == 503
    login(c, monkeypatch, "viewer")
    assert c.get("/api/ops/summary").json()["role"] == "viewer"
    assert c.get("/api/v2/admin/feedback").status_code == 403
    assert c.put("/api/ops/policy",json={"enabled":False}).status_code == 403
    password = login(c, monkeypatch)
    assert c.put("/api/ops/policy",json={"fast":"test-model","daily":25,"sponsor":False}).status_code == 200
    assert c.get("/api/public/guide").json() == {"sponsor":False}
    assert not c.post("/api/public/interest/ad_click").json()["recorded"]
    assert c.put("/api/ops/policy",json={"api_key":"never-store"}).status_code == 422
    data = c.get("/api/ops/summary")
    assert password not in data.text and 'never-store' not in data.text
    assert data.json()["policy"]["daily"] == 25
    assert "update_limits_models" in data.text and "permission_denied" in data.text
    assert c.post("/api/ops/logout").status_code == 200
    assert c.get("/api/ops/summary").status_code == 401


def test_login_attempts_bounded(client, monkeypatch):
    monkeypatch.setenv("BAYLABOR_ADMIN_PASSWORD",secrets.token_hex(24))
    client.headers["x-baylabor-admin"] = "1"
    for i in range(7):
        r = client.post("/api/ops/login",json={"role":"admin","password":"wrong"})
        assert r.status_code == (401 if i < 6 else 429)


def test_case_scope_and_clear(client):
    c = client
    path="/api/v3/worker/dossiers"
    c.post(path+"/region", json={"dossier_id":"same","jurisdiction":"HK"})
    with TestClient(app) as other:
        assert not other.get(path).json()["dossiers"]
        other.post(path+"/region",json={"dossier_id":"same","jurisdiction":"PRC","city":"深圳"})
        assert other.get(path+"/same").json()["dossier"]["jurisdiction"]=="PRC"
        other.delete(path)
    assert c.get(path+"/same").json()["dossier"]["jurisdiction"]=="HK"


@pytest.fixture
def model(monkeypatch):
    key = secrets.token_hex(20)
    monkeypatch.setenv("DEEPSEEK_API_KEY",key)
    monkeypatch.setenv("BAYLABOR_FAST_MODEL","wrong-provider")
    monkeypatch.setenv("BAYLABOR_FLAGSHIP_MODEL","wrong-provider")
    transactions = []
    suggestion = {"reason":"工资明细可以帮助核对结算方案中的工资项目。","draft":"请提供工资明细，方便我核对离职结算项目。"}
    def fake(req,timeout):
        assert req.full_url=="https://api.deepseek.com/chat/completions"
        transactions.append(json.loads(req.data))
        if suggestion.get("fail"):
            raise TimeoutError()
        payload={"choices":[{"message":{"content":json.dumps(suggestion)}}],
                 "usage":{"prompt_tokens":500,"completion_tokens":60}}
        return BytesIO(json.dumps(payload).encode())
    monkeypatch.setattr(llm_router.urllib.request,"urlopen",fake)
    return transactions,suggestion,key


def consult(c, **kw):
    params = dict(dossier_id="test-case",message="我在深圳工作三年，月薪一万，公司给我三万让我离职。",jurisdiction="PRC",city="深圳",ui_lang="zh-CN",save_to_archive=False)
    r=c.post("/api/v3/worker/consult",json={**params,**kw})
    assert r.status_code==200
    return r.json()


def test_advice_deferred_and_ledger(client,model,monkeypatch):
    calls,suggestion,key=model
    login(client,monkeypatch)
    result=consult(client,defer_guidance=True,use_live_llm=True)
    token=result["follow_up"]
    assert result["action_plan"]["mode"]=="rules" and not calls
    path="/api/v3/worker/follow-up"
    with TestClient(app) as other:
        assert other.post(path,json={"token":token}).json()["action_plan"] is None
    plan=client.post(path,json={"token":token}).json()["action_plan"]
    assert plan["mode"]=="live"
    assert client.post(path,json={"token":token}).json()["action_plan"] is None
    assert len(calls)==1 and calls[0]["model"]=="deepseek-flash"
    assert calls[0]["thinking"]=={"type":"disabled"}
    stats=client.get("/api/ops/summary")
    assert key not in stats.text and "月薪一万" not in stats.text
    assert stats.json()["totals"]["cost"]>0 and stats.json()["calls"][0]["feature"]=="consult"
    client.put("/api/ops/policy",json={"per_user":1})
    assert consult(client,use_live_llm=True)["action_plan"]["mode"]=="fallback"
    assert len(calls)==1


def test_fallback_same_math_and_routing(client,model,monkeypatch):
    calls,suggestion,_=model
    login(client,monkeypatch)
    original=consult(client)
    assert not calls
    suggestion["draft"]="请按工资 90000 元计算。"
    r=consult(client,use_live_llm=True)
    assert r["action_plan"]["mode"]=="fallback"
    assert "90000" not in str(r["action_plan"])
    assert r["cards"][0]["data"]["total_estimated_or_verified"]==original["cards"][0]["data"]["total_estimated_or_verified"]
    suggestion["fail"]=True
    result=consult(client,use_live_llm=True,message="我在深圳收到离职赔偿方案，准备仲裁。")
    assert result["action_plan"]["mode"]=="fallback" and calls[-1]["model"]=="deepseek-v4-pro"
    assert "timeout" in client.get("/api/ops/summary").text
    client.put("/api/ops/policy",json={"enabled":False})
    consult(client,use_live_llm=True)
    assert len(calls)==2


def test_atomic_quota(model):
    calls,_,_=model
    ops.configure(ops.Limits(daily=3,per_user=2),"deepseek","admin")
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _:llm_router.call_chat_json("test","test","fast"),range(12)))
    assert len(calls)==2
    owner=ops.owner.set("second")
    try:
        llm_router.call_chat_json("test","test")
        llm_router.call_chat_json("test","test")
        assert len(calls)==3
    finally:
        ops.owner.reset(owner)


def test_paycheck_and_kit(client,model):
    calls,suggestion,_=model
    path="/api/v3/worker/"
    for month,net in [("2026-09",7134),("2026-10",7000)]:
        r=client.post(path+"paycheck-check",json={"dossier_id":"pay","wage_period":month,"jurisdiction":"PRC",
                      "city":"深圳","gross_pay":8000,"net_pay":net,"use_live_llm":True})
        assert r.status_code==200 and r.json()["action_plan"]["topic"]=="deduction"
    assert len(calls)==2 and "7134" not in str(calls)
    kit=client.post(path+"vip-preview.zip",json={"dossier_id":"pay","ui_lang":"en"})
    assert kit.status_code==200
    with zipfile.ZipFile(BytesIO(kit.content)) as archive:
        assert len(archive.namelist())==3
        assert "-134" in archive.read("03-monthly-pay.csv").decode()
    with TestClient(app) as guest:
        assert guest.post(path+"vip-preview.zip",json={"dossier_id":"pay"}).status_code==404


def test_broker_optional_and_verified(client,monkeypatch):
    assert client.get("/account/start/phone").status_code==503
    for k,v in dict(AUTH_CLIENT="worker",AUTH_URL="https://identity.invalid",
                    PUBLIC_URL="https://testserver",AUTH_SECRET=secrets.token_hex(24)).items():
        monkeypatch.setenv("BAYLABOR_"+k,v)
    async def verified(cfg,code,verifier):
        assert code=="example" and len(verifier)>=43
        return "synthetic-subject"
    monkeypatch.setattr(accounts,"verified_subject",verified)
    for method in ("phone","wechat"):
        res=client.get("/account/start/"+method,follow_redirects=False)
        assert res.status_code==303
        query=parse_qs(urlsplit(res.headers["location"]).query)
        assert query["method"]==[method]
        state=query["state"][0]
        assert client.post("/account/finish",data={"code":"example","state":state},follow_redirects=False).status_code==303
        assert client.post("/account/finish",data={"code":"example","state":state}).status_code==400
        assert client.get("/api/ops/summary").status_code==401
        if method=="phone":
            consult(client)
        else:
            assert client.get("/api/v3/worker/dossiers").json()["dossiers"]
        client.post("/account/logout",headers={"x-baylabor-signout":"1"})
        assert not client.get("/api/v3/worker/dossiers").json()["dossiers"]
