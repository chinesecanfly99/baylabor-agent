"""Only generated dummy values and a local HTTP transport. Never calls a real model."""
import base64
import json
import secrets

import httpx
import pytest
from cryptography.hazmat.primitives.serialization import load_der_public_key
from fastapi.testclient import TestClient

from baylabor import llm_router, operations, personal_ai
from baylabor.api import app

W = "/api/v3/worker/"
P = W+"personal/"
SPACE = {"X-BayLabor-Space": "guest"}


def seal(client, secret, provider="qianwen", model="qwen3.8-flash"):
    meta = client.get(P+"start", headers=SPACE).json()
    public = load_der_public_key(base64.b64decode(meta["public"]))
    raw = json.dumps([meta["challenge"],provider,model,secret]).encode()
    return base64.b64encode(public.encrypt(raw, personal_ai._pad))


def connect(client, payload):
    return client.post(P+"connect", content=payload, headers={**SPACE,"Content-Type":"text/plain"})


def fake_model(payload):
    prompt = payload["messages"][0]["content"]
    if "ready" in prompt[:75]:
        return {"ready":True}
    if "job contract" in prompt:
        return dict(quote="每周加班",risk="加班确认流程尚不清晰。",ask="可以提供加班审批流程吗？")
    if "Rank up to" in prompt:
        return dict(choices=[dict(track="data",exercise="Build a dashboard for a customer team.")])
    if "candidate choosing" in prompt:
        return dict(verdict="先确认轮岗地点。",tradeoff="工作地点可能改变。",question="轮岗最远会去哪里？",evidence=["央企轮岗","外企直签"])
    if "Debrief" in prompt:
        return dict(goal="确认工资安排",gap="没有问清支付时间",strength="主动提出核对",next_step="向人事索取工资明细",
                    plan_b="发邮件跟进",better_phrase="请提供工资明细。")
    if "negotiation" in prompt and "coach an employee" in prompt:
        return dict(say="请确认工资条款。", question="你有什么工资记录？",tip="说清楚想核对的内容。",evidence="书面工资单")
    if "evidence follow-up" in prompt:
        return dict(reason="工资明细可以核对实际工资。",draft="请帮忙提供工资明细。",tool="paycheck")
    raise AssertionError("Unexpected model operation")


@pytest.fixture()
def rig(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setenv("BAYLABOR_OPS_DB",str(tmp_path/"usage.sqlite"))
    monkeypatch.setattr(personal_ai,"_challenges",{})
    monkeypatch.setattr(personal_ai,"_links",{})
    monkeypatch.setattr(llm_router,"get_runtime_llm_credentials",lambda **k: None)

    def handle(req):
        data = json.loads(req.read())
        calls.append((req.headers["authorization"],str(req.url),data))
        assert req.headers["authorization"].split()[-1] not in str(data)
        reply = fake_model(data)
        return httpx.Response(200,json={"choices":[{"message":{"content":json.dumps(reply)}}]})

    monkeypatch.setattr(llm_router,"_transport",httpx.MockTransport(handle))
    with TestClient(app,headers=SPACE) as c:
        yield c,calls,tmp_path


def token(c,key,provider="qianwen",model="qwen3.8-flash"):
    response = connect(c,seal(c,key,provider,model))
    assert response.status_code==200, response.text
    assert key not in response.text
    return {"X-BayLabor-Model": response.json()["handle"]}


def test_every_personal_workflow(rig):
    c,calls,folder=rig
    key="sk-"+secrets.token_hex(26)
    headers=token(c,key)
    c.headers.update(headers)
    assert len(calls)==1
    for i,msg in enumerate(["公司拖欠工资，我该怎么办？","我在深圳工作三年，公司提出离职。"]):
        data=c.post(W+"consult",json=dict(message=msg,dossier_id="case"+str(i),use_live_llm=True,defer_guidance=True)).json()
        assert "follow_up" in data and len(calls)==i+1
        plan=c.post(W+"follow-up",json={"token":data["follow_up"]}).json()["action_plan"]
        assert plan["tool"]=="paycheck" and plan["mode"]=="live"
    pay=c.post(W+"paycheck-check",json=dict(dossier_id="pay",wage_period="2026-09",jurisdiction="PRC",
                                            city="深圳",gross_pay=8000,net_pay=7134,use_live_llm=True))
    assert pay.json()["action_plan"]["mode"]=="live"
    for route,form in [
        ("signing/check",{"text":"每周加班需要审批。工作地点为深圳。"}),
        ("career",{"mode":"offer","text":"A：央企轮岗，月薪14000元，每周40小时。\nB：外企直签，月薪16000元，每周50小时。"}),
        ("career",{"mode":"resume","lang":"en","text":"I used SQL and Python to analyse data and build dashboards."})]:
        r=c.post(W+route,data=dict(form,progressive=True,use_live_llm=True))
        first,last=map(json.loads,r.text.strip().splitlines())
        assert first["engine"]=="pending" and last["engine"]=="live",route
        if form.get("mode")=="offer":
            assert first["items"][0]["rate"]==last["items"][0]["rate"]==80.77
    practice=dict(dossier_id="personal-chat",ui_lang="zh-CN",use_live_llm=True)
    body=json.dumps(dict(practice,message="我想核对工资。"))
    reply=c.post(W+"coach/turn",data={"payload":body}).json()
    assert reply["mode"]=="live" and reply["ticket"]
    review=c.post(W+"coach/review",json=dict(practice,history=[dict(user="怎么核对工资",coach=reply["speech"])]))
    assert review.json()["mode"]=="live"
    assert len(calls)==9
    assert all(auth=="Bearer "+key and url=="https://maas.qianwenaiapi.com/compatible-mode/v1/chat/completions"
               and data["model"]=="qwen3.8-flash" for auth,url,data in calls)
    assert key not in str(operations.overview("qianwen"))
    assert all(key.encode() not in f.read_bytes() for f in folder.glob("usage.sqlite*"))
    assert key not in c.get("/health").text


def test_session_isolation_and_disconnect(rig):
    c,calls,_=rig
    a="sk-"+secrets.token_hex(24)
    b="sk-"+secrets.token_hex(24)
    headers=token(c,a,"qwen","qwen-plus")
    with TestClient(app,headers=SPACE) as other:
        alternate=token(other,b,"deepseek","deepseek-flash")
        def ask(who,tag,enable=True):
            return who.post(W+"coach/turn",headers=tag,data={"payload":json.dumps(dict(
                dossier_id="isolation",message="我想核对工资。",ui_lang="zh-CN",use_live_llm=enable))}).json()["mode"]
        assert ask(c,headers,False)=="rules"
        assert ask(other,headers)=="fallback" and len(calls)==2
        assert ask(other,alternate)=="live" and calls[-1][0]=="Bearer "+b
        assert ask(c,headers)=="live" and calls[-1][0]=="Bearer "+a
        assert c.post(P+"disconnect",headers=headers).is_success
        assert ask(c,headers)=="fallback" and len(calls)==4
        assert ask(other,alternate)=="live"
        assert ask(c,{})=="fallback"
        assert len(calls)==5


def test_no_secret_readback_and_no_redirects(rig,monkeypatch):
    c,calls,_=rig
    key="sk-"+secrets.token_hex(32)
    assert connect(c,seal(c,key,"unknown","unknown")).status_code==400
    assert connect(c,seal(c,key,model="invalid")).status_code==400
    packet=seal(c,key)
    attempts=[]
    def redir(req):
        attempts.append(req.url.host)
        return httpx.Response(307,headers={"Location":"https://invalid.invalid/"},text=key)
    monkeypatch.setattr(llm_router,"_transport",httpx.MockTransport(redir))
    r=connect(c,packet)
    assert r.status_code==422 and key not in r.text
    assert connect(c,packet).status_code==403
    assert attempts==["maas.qianwenaiapi.com"] and not personal_ai._links
    assert not calls



def test_voice_timeout_and_session_expiry(rig,monkeypatch):
    import time
    from dataclasses import replace
    c,calls,_=rig
    tag=token(c,"sk-"+secrets.token_hex(24))
    attempts=[]
    def slow(req):
        attempts.append(req.extensions["timeout"]["read"])
        time.sleep(3.8)
        return httpx.Response(503)
    monkeypatch.setattr(llm_router,"_transport",httpx.MockTransport(slow))
    form={"payload":json.dumps(dict(dossier_id="slow",message="工资核对",ui_lang="zh-CN",use_live_llm=True))}
    start=time.monotonic()
    out=c.post(W+"coach/turn",headers=tag,data=form).json()
    assert time.monotonic()-start < 3.7 and out["mode"]=="fallback" and out["speech"]
    assert attempts==[3]
    # A stale session must never silently use a site's billed key.
    identity=next(iter(personal_ai._links))
    personal_ai._links[identity]=replace(personal_ai._links[identity],expires=time.monotonic()-1)
    monkeypatch.setattr(llm_router,"get_runtime_llm_credentials",lambda **k:pytest.fail("wrong billing route"))
    r=c.post(W+"coach/turn",headers=tag,data=form)
    assert r.headers["X-BayLabor-AI"]=="expired" and r.json()["mode"]=="fallback"
    assert attempts==[3]


def test_personal_model_is_not_overridden_or_logged(rig):
    c,calls,_=rig
    operations.configure(operations.Limits(fast="different-admin-choice",per_user=1),"qianwen","admin")
    headers=token(c,"sk-"+secrets.token_hex(24))
    assert calls[0][2]["model"]=="qwen3.8-flash"
    req={"payload":json.dumps(dict(dossier_id="limit",message="工资核对",ui_lang="zh-CN",use_live_llm=True))}
    res=c.post(W+"coach/turn",headers=headers,data=req)
    assert res.headers["X-BayLabor-AI"]=="user_limit"
    assert len(calls)==1 and res.json()["mode"]=="fallback"
