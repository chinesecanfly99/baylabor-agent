"""Synthetic fixtures only. Does not contact any model or publish outside the test DB."""
import json
import secrets

from fastapi.testclient import TestClient
from baylabor.api import app
from baylabor import careers, community, signing, work_news, llm_router, platform_settings, coach_dialogue

W="/api/v3/worker/"
def client():
    c=TestClient(app,base_url="https://testserver",headers={"X-BayLabor-Space":"guest"})
    c.get(W+"session")
    return c


def test_source_and_retrieval(monkeypatch):
    c=client()
    response=c.post(W+"signing/check",data={"text":"深圳劳动合同\n公司可随时调岗。\n员工自愿放弃加班费。"})
    assert response.status_code==200
    x=response.json()
    assert x["region"]=="PRC" and x["items"][0]["line"]==2
    assert x["items"][1]["topic"]=="overtime"
    assert signing.scan("香港与深圳跨境工作，奖金另外协商。","PRC")["region"]=="conflict"
    calls=[]
    async def search(q):
        calls.append(q)
        return dict(state="live",checked="test",cases=[])
    monkeypatch.setattr(signing,"search_court",search)
    monkeypatch.setattr(llm_router,"call_chat_json",lambda *a:({"overtime":"unapproved"},"live"))
    res=c.post(W+"signing/cases",json={"issues":[{"topic":"overtime","quote":"private content"}],
                                       "region":"PRC","use_live_llm":True}).json()
    assert res["mode"]=="rules" and calls==["加班费"]
    assert res["results"][0]["cases"][0]["url"].endswith("319151.html")
    page='<a href="/zixun/xiangqing/123.html">指导案例 01 竞业限制纠纷案</a><i class="date">2021-08-26</i>'
    assert signing.parse_cases(page,"竞业限制")[0]["url"]==signing.COURT+"/zixun/xiangqing/123.html"
    assert not signing.parse_cases(page,"加班费")
    assert not signing.parse_cases(page.replace('href="/','href="https://invalid.local/'),"竞业限制")


def test_comparison_and_provider(monkeypatch):
    c=client()
    calls=[]
    def model(system,payload,tier,timeout):
        calls.append((system,tier))
        return {"verdict":"优先确认轮岗范围。","tradeoff":"工作地点可能变化。","question":"轮岗城市能提前确认吗？",
                "evidence":["央企轮岗","外企直签"]},"live"
    monkeypatch.setattr(llm_router,"call_chat_json",model)
    data=dict(text="A：央企轮岗，月薪14000元，每周40小时，企业年金。\nB：外企直签，月薪16000元，每周50小时，补充医疗。",mode="offer")
    x=c.post(W+"career",data=data).json()
    assert not calls and x["engine"]=="rules"
    assert x["refs"] and x["items"][0]["rate"]==80.77 and x["items"][1]["rate"]==73.85
    data["use_live_llm"]="true"
    x=c.post(W+"career",data=data).json()
    assert calls[0][1]=="flagship" and x["engine"]=="live"
    data["text"]="A：月薪10000至15000。\nB：月薪10000元，每周40小时。"
    x=c.post(W+"career",data=data).json()
    assert x["engine"]=="fallback" and x["items"][0]["rate"] is None and x["items"][0]["base"] is None
    assert careers.numbers("月薪15000元，周末值班")["rate"] is None
    assert careers.numbers("月薪1.5万，每周50小时")["base"]==15000
    assert careers.numbers("月薪15k，每周50小时")["base"]==15000


def test_cv_grounded(monkeypatch):
    c=client()
    monkeypatch.setattr(llm_router,"call_chat_json",lambda *x:({"choices":[
        {"track":"data","exercise":"Build a working dashboard."},
        {"track":"finance","exercise":"Invent credentials."}]},"live"))
    res=c.post(W+"career",data={"use_live_llm":True,"lang":"en"},files=[("files",("cv.txt",b"SQL data analysis and dashboard skills"))]).json()
    assert res["engine"]=="live" and [x["track"] for x in res["choices"]]==["data"]
    assert not careers.match_signals("只有姓名，没有项目经历。")


def test_signed_speech_and_review(monkeypatch):
    c=client()
    payload={"dossier_id":"test-v37","ui_lang":"en"}
    reply=c.post(W+"coach/turn",data={"payload":json.dumps(payload)},
                 files={"file":("terms.txt",b"Employment contract and salary terms")}).json()
    assert reply["mode"]=="rules" and reply["speech"] and "contract" in reply["preview"]
    audio=dict(ticket=reply["ticket"],line=reply["speech"],lang="en")
    monkeypatch.setattr(coach_dialogue,"_wav",lambda x:b"RIFF")
    assert c.post(W+"coach/audio",json=audio).content==b"RIFF"
    assert client().post(W+"coach/audio",json=audio).status_code==403
    history=[{"user":"Could we put the salary in writing?","coach":reply["speech"]}]
    recap=c.post(W+"coach/review",json=dict(payload,history=history)).json()
    assert set(recap["content"])=={"goal","gap","strength","next_step","plan_b","better_phrase"}


def test_public_guides_filter():
    raw=[dict(TITLE="劳动就业支持政策",URL="https://www.gov.cn/item.htm",DOCRELPUBTIME="2025-07-01")]
    assert len(work_news.parse("cn",json.dumps(raw)))==1
    raw[0]["URL"]="https://invalid.local/story.htm"
    assert not work_news.parse("cn",json.dumps(raw))


def test_provider_routing(monkeypatch):
    monkeypatch.setenv("QIANWEN_API_KEY","test-value")
    monkeypatch.setenv("SCNET_BASE_URL","https://invalid.local")
    assert platform_settings.get_runtime_llm_credentials("fast")["base_url"]=="https://maas.qianwenaiapi.com/compatible-mode/v1"
    assert platform_settings.get_runtime_llm_credentials()["model"]=="qwen4-max"
    assert platform_settings.get_runtime_llm_credentials("fast")["model"]=="qwen3.8-flash"


def test_exchange(monkeypatch,tmp_path):
    monkeypatch.setenv("BAYLABOR_OPS_DB",str(tmp_path/"ledger.sqlite"))
    password=secrets.token_hex(19)
    monkeypatch.setenv("BAYLABOR_ADMIN_PASSWORD",password)
    a,b,admin=client(),client(),client()
    admin.headers["X-Baylabor-Admin"]="1"
    assert admin.post("/api/ops/login",json={"role":"admin","password":password}).status_code==200
    example={"subject":"试用期如何沟通","situation":"想问清楚试用期转正的条件。","consent":True,"topic":"contract"}
    assert a.post(W+"stories",json=dict(example,consent=False)).status_code==422
    assert a.post(W+"stories",json=dict(example,situation="请联系我 hello@example.com")).status_code==422
    data=dict(example,material="练习清单：请对方提供考核要求、评价方法、复核流程和最终反馈时间。",price=5,original=True)
    res=a.post(W+"stories",json=data)
    assert res.status_code==200,res.text
    uid=res.json()["id"]
    public="/api/public/community"
    assert not b.get(public).json()["posts"]
    assert b.post(W+"material/"+uid).status_code==404
    assert b.get("/api/ops/stories").status_code==401
    review="/api/ops/stories/"
    assert admin.post(review+uid+"/publish").status_code==200
    assert "material" not in b.get(public).json()["posts"][0]
    assert b.delete(W+"stories/"+uid).status_code==404
    wallet=W+"community-wallet"
    for _ in range(2):
        b.post(wallet+"/checkin")
        reply=b.post(W+"stories",json={"situation":"先核实录用条件和考核方式。","parent":uid,"consent":True}).json()["id"]
        assert admin.post(review+reply+"/publish").status_code==200
    assert b.get(wallet).json()["bonus"]==3
    assert b.post(W+"material/"+uid).status_code==409
    assert b.post(wallet+"/trial").json()["credit"]==10
    for _ in range(2):
        assert b.post(W+"material/"+uid).json()["text"]==data["material"]
    assert b.get(wallet).json()["credit"]==8
    assert a.get(wallet).json()["earned"]==2
    assert a.post(wallet+"/payout").json()["earned"]==0
    assert a.post(wallet+"/payout").status_code==409
    rid=admin.get("/api/ops/stories").json()["requests"][0]["id"]
    assert admin.post("/api/ops/payout-simulation/"+rid+"/reject").status_code==200
    assert a.get(wallet).json()["earned"]==2
    assert a.delete(W+"stories/"+uid).status_code==200
    assert b.get(wallet).json()["credit"]==10 and b.get(wallet).json()["bonus"]==3
    assert a.get(wallet).json()["earned"]==0
    assert not b.get(public).json()["posts"]
