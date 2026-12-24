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


def seal(client, secret, provider="qianwen", model="qwen3.8-flash", think=None, custom=None):
    meta = client.get(P+"start", headers=SPACE).json()
    public = load_der_public_key(base64.b64decode(meta["public"]))
    fields = [meta["challenge"], provider, model, secret]
    if think is not None:
        fields.append(think)
    if custom is not None:
        fields.append(custom)
    raw = json.dumps(fields).encode()
    return base64.b64encode(public.encrypt(raw, personal_ai._pad))


def connect(client, payload):
    return client.post(P+"connect", content=payload, headers={**SPACE,"Content-Type":"text/plain"})


def fake_model(payload):
    prompt = payload["messages"][0]["content"]
    if "ready" in prompt[:75]:
        return {"ready":True}
    if "员工办事规划助手" in prompt:
        return {"first":0,"strategy":"records"}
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


@pytest.mark.parametrize("provider,model", [
    (p, model) for p, (_, models) in personal_ai.CATALOG.items() for model in models
])
def test_catalog_verification_and_inference(rig, provider, model):
    c, calls, _ = rig
    key = "sk-" + secrets.token_hex(24)
    reply = connect(c, seal(c, key, provider, model, False))
    assert reply.status_code == 200 and reply.json()["model"] == model
    headers = {"X-BayLabor-Model": reply.json()["handle"]}
    req = {"payload":json.dumps(dict(dossier_id="choice",message="工资核对",ui_lang="zh-CN",use_live_llm=True))}
    assert c.post(W+"coach/turn",headers=headers,data=req).json()["mode"] == "live"
    assert len(calls) == 2
    origins = {"deepseek":"https://api.deepseek.com",
               "scnet":"https://api.scnet.ai/api/llm/v1",
               "qianwen":"https://maas.qianwenaiapi.com/compatible-mode/v1",
               "qwen":"https://dashscope.aliyuncs.com/compatible-mode/v1"}
    for _, url, body in calls:
        assert url == origins[provider]+"/chat/completions"
        assert body["model"] == model and body["response_format"] == {"type":"json_object"}
        assert "json" in body["messages"][0]["content"].lower()
        if provider == "deepseek":
            assert body["thinking"] == {"type":"disabled"} and "enable_thinking" not in body
        elif provider == "scnet" and model.startswith(("GLM-5.4", "GLM-5.3", "Kimi-K3")) and not model.startswith("Kimi-K3.1"):
            assert body.get("reasoning_effort") == "low"
            assert not set(body).intersection({"enable_thinking", "thinking", "temperature"})
        elif provider == "scnet" and model.startswith(("Kimi-K3.1", "GLM-5.2", "GLM-5.1")):
            assert body["enable_thinking"] is False and "temperature" not in body and "thinking" not in body
        else:
            assert body["enable_thinking"] is False and "thinking" not in body
        if model.startswith("kimi-"):
            assert "temperature" not in body


@pytest.mark.parametrize("model", ["deepseek-flash", "deepseek-v4-pro"])
def test_optional_reasoning_keeps_voice_fast(rig, model):
    c, calls, _ = rig
    key = "sk-" + secrets.token_hex(24)
    reply = connect(c, seal(c, key, "deepseek", model, True)).json()
    assert reply["think"] is True
    c.headers.update({"X-BayLabor-Model":reply["handle"]})
    args = dict(dossier_id="analysis", ui_lang="zh-CN", use_live_llm=True)
    turn = c.post(W+"coach/turn", data={"payload": json.dumps(dict(args, message="怎么核对工资？"))}).json()
    assert turn["mode"] == "live"
    review = c.post(W+"coach/review", json=dict(args,history=[dict(user="怎么核对工资",coach=turn["speech"])]))
    assert review.json()["mode"] == "live"
    assert c.post(W+"signing/check",data=dict(text="每周加班需要审批。工作地点为深圳。",use_live_llm=True)).json()["engine"]=="live"
    offer = c.post(W+"career",data=dict(mode="offer",lang="zh-CN",use_live_llm=True,
                   text="A：央企轮岗，月薪14000元，每周40小时。\nB：外企直签，月薪16000元，每周50小时。"))
    assert offer.json()["engine"]=="live"
    assert [x["thinking"]["type"] for _,_,x in calls] == ["disabled","disabled","enabled","enabled","enabled"]
    assert all(x["model"] == model for _,_,x in calls)
    assert all(x["reasoning_effort"] == "low" and x["max_tokens"] == 2048 for _,_,x in calls[2:])


def test_alias_and_snapshot_are_not_interchangeable(rig):
    c, calls, _ = rig
    key = "sk-" + secrets.token_hex(24)
    assert personal_ai.CATALOG["deepseek"][1][0] == "deepseek-flash"
    for provider, model, think in [("deepseek","deepseek-v4.1-flash-1214",False),
                                   ("qianwen","deepseek-flash",False), ("qwen","qwen-plus",True),
                                   ("deepseek","deepseek-flash","true")]:
        assert connect(c,seal(c,key,provider,model,think)).status_code == 400
    assert not calls


@pytest.mark.parametrize("provider", ["deepseek", "scnet", "qianwen", "qwen"])
def test_custom_model_is_verified_then_bound_to_provider(rig, provider):
    c, calls, _ = rig
    # Exercise the maximum field lengths together, including the namespace slash.
    key = "sk-" + secrets.token_hex(110)
    model = "vendor/Next-1.2:" + "a"*80
    assert len(model) == 96
    res = connect(c,seal(c,key,provider,model,False,True))
    assert res.status_code == 200 and res.json()["model"] == model
    headers = {"X-BayLabor-Model": res.json()["handle"]}
    req = {"payload":json.dumps(dict(dossier_id="custom",message="工资核对",ui_lang="zh-CN",use_live_llm=True))}
    assert c.post(W+"coach/turn",headers=headers,data=req).json()["mode"] == "live"
    assert len(calls) == 2
    for _, url, body in calls:
        assert url == personal_ai.CATALOG[provider][0] + "/chat/completions"
        assert body["model"] == model and "json" in body["messages"][0]["content"].lower()
        assert not set(body).intersection({"thinking","enable_thinking","temperature","response_format"})
    assert all(item["model"] == "custom" for item in operations.overview(provider)["calls"])
    assert c.post(P+"disconnect",headers=headers).is_success


def test_custom_id_validation_and_unsupported_model(rig,monkeypatch):
    c, calls, _ = rig
    key = "sk-" + secrets.token_hex(24)
    for model in ("", "x"*97, key, "org/"+key, "https://example.invalid", "../new", "a\nb", "a?x=1", "a/b/c"):
        assert connect(c,seal(c,key,"qianwen",model,False,True)).status_code == 400
    for provider,think,custom in [("other",False,True), ("deepseek",True,True), ("qwen",False,"true")]:
        assert connect(c,seal(c,key,provider,"custom-id",think,custom)).status_code == 400
    assert not calls
    def unknown(req):
        calls.append(str(req.url))
        return httpx.Response(404)
    monkeypatch.setattr(llm_router,"_transport",httpx.MockTransport(unknown))
    r = connect(c,seal(c,key,"deepseek","new-model",False,True))
    assert r.status_code == 422 and r.json()["detail"] == "model"
    assert calls == ["https://api.deepseek.com/chat/completions"] and not personal_ai._links


def test_dual_model_routing_is_session_scoped(rig,monkeypatch):
    c,calls,_=rig
    key="sk-"+secrets.token_hex(16)
    def start(model):
        return c.post(P+"connect",content=seal(c,key,"deepseek","deepseek-flash"),
                      headers={**SPACE,"Content-Type":"text/plain","X-BayLabor-Executor":model})
    assert start("https://other.invalid").status_code==400 and not calls
    link=start("deepseek-v4-pro").json()
    assert {r[2]["model"] for r in calls}=={"deepseek-v4-pro","deepseek-flash"}
    observed=[]
    def model(prompt,payload,tier,timeout):
        role=llm_router.agent_role.get()
        cfg=llm_router.resolve_llm_config(tier)
        observed.append((role,cfg["model"]))
        assert cfg["api_key"]==key
        assert "Execution role" in prompt if role=="execution" else "Conversation role" in prompt
        if len(observed)==1:return {"tool":"departure"},"live"
        if len(observed)==2:return {"tool":"draft"},"live"
        return {"tool":"ask","suggest":"form"},"live"
    monkeypatch.setattr(llm_router,"call_chat_json",model)
    data={"message":"我在深圳工作一年，公司提出离职，给我N2","city":"深圳","jurisdiction":"PRC",
          "dossier_id":"dual","agent":{},"use_live_llm":True}
    res=c.post(W+"consult",headers={"X-BayLabor-Model":link["handle"]},json=data)
    assert res.status_code==200 and key not in res.text
    report=res.json()["agent_report"]
    assert ("interaction","deepseek-flash") in observed and ("execution","deepseek-v4-pro") in observed
    assert len(observed)==report["model_calls"]<=6
    assert report["suggestion"]["key"]=="plan"
    assert llm_router.agent_role.get()=="interaction"

def test_personal_planner_metadata_only(rig):
    c,calls,_=rig
    headers=token(c,"sk-"+secrets.token_hex(26),provider="deepseek",model="deepseek-flash")
    url=W+"desk/project"
    q={"region":"PRC","city":"深圳","goal":"HR说给N2","facts":"私人备忘12345","topics":["dismissal"]}
    assert c.post(url,json=q,headers=headers).json()["followup"]["planner"]=="rules"
    q["use_live_llm"]=True
    assert c.post(url,json=q).json()["followup"]["planner"]=="fallback"
    assert len(calls)==1
    result=c.post(url,json=q,headers=headers).json()
    assert result["followup"]["planner"]=="live"
    assert "原始记录" in next(x for x in result["reports"] if x["title"]=="书面确认草稿")["summary"]
    assert len(calls)==2
    messages=calls[1][-1]["messages"]
    assert json.loads(messages[1]["content"])=={"region":"PRC","topics":["dismissal"],"checks":["n2"]}
    assert "私人备忘" not in str(messages) and "12345" not in str(messages) and "深圳" not in str(messages)
