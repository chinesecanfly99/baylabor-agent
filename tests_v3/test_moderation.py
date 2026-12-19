"""Synthetic posts only. Do not contact an external inference service."""
import json
import secrets

import pytest
from fastapi.testclient import TestClient

from baylabor.api import app
from baylabor import llm_router, personal_ai

STORIES = "/api/v3/worker/stories"
PUBLIC = "/api/public/community"
ADMIN = "/api/ops/stories"
POLICY = "/api/ops/forum-policy"
EDITORIAL = "0"*23+"1"


def client():
    c = TestClient(app, base_url="https://testserver", headers={"X-BayLabor-Space":"guest"})
    c.get(PUBLIC)
    return c


@pytest.fixture
def space(tmp_path, monkeypatch):
    monkeypatch.setenv("BAYLABOR_OPS_DB", str(tmp_path/"moderation.sqlite3"))
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    admin, viewer = client(), client()
    for role, c in (("admin", admin), ("viewer", viewer)):
        key = secrets.token_hex(20)
        monkeypatch.setenv("BAYLABOR_"+role.upper()+"_PASSWORD", key)
        c.headers["X-BayLabor-Admin"]="1"
        assert c.post("/api/ops/login",json=dict(role=role,password=key)).status_code==200
    return client(), client(), admin, viewer


def reply(c, text, **kw):
    data = dict(parent=EDITORIAL, situation=text, instant=True, consent=True)
    return c.post(STORIES, json={**data, **kw})


def test_job_preferences_and_followups_are_visible_without_a_model(space):
    a, b, admin, _ = space
    for text in ("无脑选国企！", "闭眼国央企", "無腦選央企，圖個穩定", "我更看重双休",
                 "大厂工资高但加班多", "外企吧，年假多", "I prefer job security.", "最后怎么样了？"):
        assert reply(a, text).json()["state"] == "visible", text
    assert len(b.get(PUBLIC).json()["posts"]) == 8
    assert not b.get(STORIES).json()["posts"]
    panel = admin.get(ADMIN).json()
    assert panel["metrics"]["calls"] == 0
    assert panel["ai_state"] == "unconfigured"
    assert all(r["reason"] == "opinion" for r in panel["posts"])


def test_short_opinion_cannot_whitelist_unsafe_or_unseen_text(space):
    a, b, admin, _ = space
    for text in ("你无脑", "无脑的人才选国企", "选央企的都是无脑", "我选外企，私信我",
                 "闭眼选大厂，加群", "无脑选国企！附加未知文字"):
        assert reply(a, text).json()["state"] == "pending", text
    assert reply(a, "选外企 https://example.org").status_code == 422
    assert reply(a, "我还是选国企", instant=False).json()["state"] == "pending"
    assert not b.get(PUBLIC).json()["posts"] and not b.get(STORIES).json()["posts"]
    assert {r["reason"] for r in a.get(STORIES).json()["posts"]} == {"manual", "unclear", "context"}
    assert not admin.get(ADMIN).json()["metrics"]["calls"]


def test_local_filter_and_duplicates(space):
    a,b,admin,viewer=space
    for text in ("我也被拖欠工资。","建議保留考勤記錄。","Thanks for sharing!"):
        assert reply(a,text).json()["state"]=="visible"
    assert reply(a,"我也被拖欠 工资！").status_code==409
    assert reply(a,"公司被举报诈骗，合同怎么办？").json()["state"]=="pending"
    assert reply(a,"有人对我说“你去死”，怎么保留证据？").json()["state"]=="pending"
    assert reply(a,"去死吧").json()["state"]=="hidden"
    assert reply(a,"我的手机号是 １３８​００１３８０００").status_code==422
    assert reply(a,"看这里 h ttps://example.org").status_code==422
    assert reply(a,"保留合同",steps="没有审核的附加内容").status_code==422
    assert reply(a,"谢谢",material="不能直接发"*12,original=True).status_code==422
    published=b.get(PUBLIC).json()["posts"]
    assert len(published)==3 and all("flags" not in p and "reason" not in p for p in published)
    assert b.get(STORIES).json()["posts"]==[]
    assert a.get("/api/v3/worker/community-wallet").json()["bonus"]==2
    data=admin.get(ADMIN).json()
    assert data["stats"]==dict(visible=3,pending=2,hidden=1,reports=0)
    assert viewer.get(ADMIN).status_code==403
    assert viewer.post(POLICY,json=dict(instant=False)).status_code==403
    assert admin.post(POLICY,json=dict(ai=True)).status_code==409
    assert admin.post(POLICY,json=dict(instant=False)).status_code==200
    assert reply(a,"先保留邮件").json()["state"]=="pending"
    assert "先保留邮件" not in str(admin.get("/api/ops/summary").json())


def test_quick_comments_and_non_rewarded_greetings(space):
    a,b,admin,_=space
    assert b.get(PUBLIC).json()["instant"]
    for text in ("你好！","测试一下评论","我来测试一下","Hello everyone!","謝謝分享"):
        assert reply(a,text).json()["state"]=="visible"
    assert a.get("/api/v3/worker/community-wallet").json()["bonus"]==0
    assert reply(a,"请问劳动合同到期公司不续签怎么办？").json()["state"]=="visible"
    assert reply(a,"你好，请私信我").json()["state"]=="pending"
    assert len(b.get(PUBLIC).json()["posts"])==6
    assert admin.post(POLICY,json=dict(instant=False)).status_code==200
    assert not b.get(PUBLIC).json()["instant"]
    assert reply(a,"大家好").json()["state"]=="pending"


def test_report_mute_appeal_and_restore(space):
    a,b,admin,viewer=space
    uid=reply(a,"建议先保留邮件").json()["id"]
    link=STORIES+"/"+uid
    action=ADMIN+"/"+uid+"/"
    fb=link+"/feedback"
    assert a.post(fb,json={"kind":"spam"}).status_code==404
    assert b.post(fb,json={"kind":"spam"}).status_code==200
    assert b.post(fb,json={"kind":"privacy"}).status_code==409
    assert len(b.get(PUBLIC).json()["posts"])==1
    assert "spam" not in str(a.get(STORIES).json())
    assert viewer.post(action+"hide").status_code==403
    assert admin.post(action+"hide").status_code==200
    assert admin.post(action+"mute").status_code==200
    assert not b.get(PUBLIC).json()["posts"]
    assert reply(a,"建议保留证据").status_code==403
    assert b.post(fb,json={"kind":"appeal"}).status_code==404
    assert a.post(fb,json={"kind":"appeal"}).status_code==200
    assert a.get(STORIES).json()["posts"][0]["appeal"]=="open"
    panel=admin.get(ADMIN).json()
    assert panel["posts"][0]["flags"]=={"appeal":1}
    assert admin.post(action+"publish").status_code==200
    assert len(b.get(PUBLIC).json()["posts"])==1
    assert a.get("/api/v3/worker/community-wallet").json()["bonus"]==2
    assert a.get(STORIES).json()["posts"][0]["appeal"]=="publish"
    mid=panel["mutes"][0]["id"]
    assert admin.post("/api/ops/forum-mutes/"+mid+"/restore").status_code==200
    assert reply(a,"建议保留证据").json()["state"]=="visible"
    assert a.delete(link).status_code==200
    assert reply(a,"建议先保留邮件").status_code==409
    assert admin.get(ADMIN).json()["stats"]["reports"]==0


def test_shelves_and_thread_counts_follow_moderation(space):
    owner,peer,admin,_=space
    def publish(uid):
        assert admin.post(ADMIN+"/"+uid+"/publish").status_code==200
    root=owner.post(STORIES,json=dict(subject="入职沟通",situation="想多了解工作时间",consent=True)).json()["id"]
    def lookup():
        return peer.post(PUBLIC+"/lookup",json={"ids":[root]}).json()
    assert lookup()=={"posts":[], "threads":{}}
    publish(root)
    pending=reply(peer,"我的岗位还有后续安排。",parent=root,instant=False).json()["id"]
    visible=reply(peer,"建议保留工资单。",parent=root).json()["id"]
    assert lookup()["threads"][root]["total"]==1
    assert set(p["id"] for p in owner.get(PUBLIC,params={"thread":root,"focus":pending}).json()["posts"])=={root,visible}
    assert owner.get(STORIES,params={"before":pending}).status_code==404
    assert [p["id"] for p in peer.get(STORIES,params={"before":visible}).json()["posts"]]==[pending]
    publish(pending)
    assert lookup()["threads"][root]["total"]==2
    assert admin.post(ADMIN+"/"+root+"/hide").status_code==200
    assert lookup()=={"posts":[], "threads":{}}
    assert not peer.get(PUBLIC,params={"thread":root,"focus":visible}).json()["posts"]


def test_hidden_thread_and_attachment(space):
    a,b,admin,_=space
    root=a.post(STORIES,json=dict(subject="试用期怎么算",situation="准备签约如何判断试用期",consent=True)).json()["id"]
    assert admin.post(ADMIN+"/"+root+"/publish").status_code==200
    r=reply(b,"分享一份核对清单",parent=root,original=True,material="工作时间和工资核对清单"*6,instant=False).json()
    assert r["state"]=="pending"
    uid=r["id"]
    assert admin.post(ADMIN+"/"+uid+"/publish").status_code==200
    assert len(b.get(PUBLIC).json()["posts"])==2
    assert admin.post(ADMIN+"/"+root+"/hide").status_code==200
    assert not a.get(PUBLIC+"?thread="+root).json()["posts"]
    assert a.get(PUBLIC+"?before="+uid).status_code==404
    assert a.post("/api/v3/worker/material/"+uid).status_code==404
    assert reply(b,"保留合同",parent=root).status_code==404
    assert b.get(STORIES).json()["posts"][0]["thread_hidden"]
    assert admin.post(ADMIN+"/"+root+"/publish").status_code==200
    assert a.post("/api/v3/worker/material/"+uid).status_code==200
    assert admin.post(ADMIN+"/"+root+"/remove").status_code==200
    assert not a.get(PUBLIC).json()["posts"]


def test_semantic_is_opt_in_platform_only_and_bounded(space,monkeypatch):
    a,b,admin,_=space
    monkeypatch.setenv("DEEPSEEK_API_KEY","synthetic-test-only")
    models=[]
    def transport(cfg,payload,timeout):
        assert cfg["api_key"]=="synthetic-test-only" and personal_ai.current.get() is None
        assert not cfg.get("personal") and timeout<=2
        models.append(cfg["model"])
        result="uncertain" if len(models)==1 else "allow"
        return {"choices":[{"message":{"content":json.dumps({"verdict":result})}}],
                "usage":{"prompt_tokens":150,"completion_tokens":8}},"ok"
    monkeypatch.setattr(llm_router,"_personal_post",transport)
    assert admin.post(POLICY,json=dict(ai=True,budget=2)).status_code==200
    assert a.get(PUBLIC).json()["semantic"]
    assert reply(a,"我觉得这个岗位要核实轮岗安排").json()["state"]=="pending"
    assert reply(a,"听说有诈骗",semantic=True).json()["state"]=="pending"
    assert reply(a,"建议留好合同",semantic=True).json()["state"]=="visible"
    assert reply(a,"先确认岗位职责",semantic=True,instant=False).json()["state"]=="pending"
    assert not models
    assert reply(a,"谈薪时我会问奖金比例",semantic=True).json()["state"]=="visible"
    assert models==["deepseek-flash","deepseek-v4-pro"]
    assert not a.get(PUBLIC).json()["semantic"]
    assert admin.get(ADMIN).json()["ai_state"] == "limit"
    assert reply(a,"我会先问清楚是否需要出差",semantic=True).json()["state"]=="pending"
    assert len(models)==2
    metrics=admin.get(ADMIN).json()["metrics"]
    assert metrics["calls"]==metrics["priced"]==2 and metrics["cost"]>0
    assert "谈薪时" not in str(admin.get("/api/ops/summary").json())


@pytest.mark.parametrize("answer", [None,{},{"verdict":"allow","more":"text"},{"verdict":"other"}])
def test_ambiguous_output_goes_to_human(space,monkeypatch,answer):
    a,_,admin,_=space
    monkeypatch.setenv("DEEPSEEK_API_KEY","test-only")
    monkeypatch.setattr(llm_router,"call_chat_json",lambda *a,**kw:(answer,"live" if answer else "timeout"))
    assert admin.post(POLICY,json=dict(ai=True)).status_code==200
    assert reply(a,"问问本部门转正率如何",semantic=True).json()["state"]=="pending"


def test_encrypted_transfer_to_empty_forum_only(space,monkeypatch,tmp_path):
    a,b,admin,viewer=space
    export="/api/ops/forum-export"
    restore="/api/ops/forum-import"
    monkeypatch.delenv("BAYLABOR_FORUM_BACKUP_KEY",raising=False)
    assert admin.post(export).status_code==409
    secret=secrets.token_hex(32)
    monkeypatch.setenv("BAYLABOR_FORUM_BACKUP_KEY",secret)
    uid=reply(a,"建议保留考勤记录").json()["id"]
    assert b.post(STORIES+"/"+uid+"/feedback",json=dict(kind="misleading")).status_code==200
    assert admin.post(POLICY,json=dict(instant=False)).status_code==200
    assert viewer.post(export).status_code==403
    backup=admin.post(export).json()
    assert secret not in str(backup) and "建议" not in str(backup)
    assert admin.post(restore,json=backup).status_code==409
    monkeypatch.setenv("BAYLABOR_OPS_DB",str(tmp_path/"fresh.sqlite"))
    assert viewer.post(restore,json=backup).status_code==403
    assert admin.post(restore,json=dict(archive="AAAA"+backup["archive"][4:])).status_code==422
    monkeypatch.setenv("BAYLABOR_FORUM_BACKUP_KEY",secrets.token_hex(32))
    assert admin.post(restore,json=backup).status_code==422
    assert not b.get(PUBLIC).json()["posts"]
    monkeypatch.setenv("BAYLABOR_FORUM_BACKUP_KEY",secret)
    assert admin.post(restore,json=backup).json()=={"posts":1}
    assert a.get(STORIES).json()["posts"][0]["id"]==uid
    assert a.get("/api/v3/worker/community-wallet").json()["bonus"]==2
    panel=admin.get(ADMIN).json()
    assert panel["stats"]["reports"]==1 and not panel["policy"]["instant"]
    assert admin.post(restore,json=backup).status_code==409


def test_concurrent_policy_change_cancels_auto_publish(space,monkeypatch):
    a,b,admin,_=space
    monkeypatch.setenv("DEEPSEEK_API_KEY","test-only")
    assert admin.post(POLICY,json=dict(ai=True)).status_code==200
    def pause(*args,**kwargs):
        assert admin.post(POLICY,json=dict(instant=False)).status_code==200
        return {"verdict":"allow"},"live"
    monkeypatch.setattr(llm_router,"call_chat_json",pause)
    assert reply(a,"我的部门每两周有一天出差",semantic=True).json()["state"]=="pending"
    assert not b.get(PUBLIC).json()["posts"]
