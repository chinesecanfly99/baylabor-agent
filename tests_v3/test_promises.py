"""Synthetic comparisons and consented, moderated local forum exchanges."""
import asyncio
import secrets

import pytest
from fastapi.testclient import TestClient

from baylabor.api import app
from baylabor import coach_dialogue as coach, promises

W = "/api/v3/worker/"
POSTS = W+"stories"
DOCS = dict(listing="深圳 9–15K · 14薪，集团直签，双休",
            chat="入职后轮岗，年终奖按考核发放。",
            offer="深圳月薪1.5万，14薪。\n联系人 test@example.org，双休",
            contract="甲方为第三方人力公司。\n固定工资12000元。年终奖根据考核确定。")


def client():
    c = TestClient(app, base_url="https://testserver", headers={"X-BayLabor-Space":"guest"})
    c.get(W+"session")
    return c


def test_material_comparison():
    report = promises.compare(promises.Compare(docs=DOCS, focus="employer"))
    assert report["items"][0]["topic"]=="employer"
    rows = {x["topic"]:x for x in report["items"]}
    assert rows["salary"]["state"]=="basis" and rows["employer"]["state"]=="party"
    assert rows["overtime"]["state"]=="absent" and rows["bonus"]["state"]=="condition"
    assert rows["salary"]["refs"][-1]["line"]==2 and "test@example" not in str(report)
    assert report["cash"]==dict(currency="CNY", monthly=15000, months=14, base=12000,
                                target=210000, fixed=144000, gap=66000)
    assert promises.compare(promises.Compare(docs=dict(offer="香港月薪港幣20,000，13薪",
          contract="基本工資港幣20000元")))["cash"]["gap"]==20000
    assert promises.compare(promises.Compare(docs=dict(offer="Monthly salary CNY 15,000, 14 months' pay",
          contract="Monthly base pay CNY 12,000")))["cash"]["gap"]==66000


@pytest.mark.parametrize("offer",["月薪1.2-1.5万元，14薪", "月薪9–13K·13薪", "月薪12000，13–14薪",
    "月薪12000，14薪，另有USD500", "月薪12000元", "月薪8000元起，13薪", "税后月薪12000元，14薪",
    "试用期月薪12000元，14薪", "月薪12000，不保证14薪", "月薪12,34，13薪", "月薪"+"1"*100+"，13薪"])
def test_ambiguous_cash(offer):
    assert not promises.cash(dict(offer=offer,contract="固定月薪10000"),"PRC")


def test_conflict_and_duplicates(monkeypatch,tmp_path):
    monkeypatch.setenv("BAYLABOR_OPS_DB",str(tmp_path/"isolation.sqlite"))
    def unexpected(*args):
        pytest.fail("No model call expected")
    monkeypatch.setattr(promises.llm_router,"call_chat_json",unexpected)
    c = client()
    r = c.post(W+"signing/compare",json=dict(docs=DOCS,region="HK",use_live_llm=True))
    assert r.status_code==200 and r.json()["region"]=="conflict" and r.json()["cash"] is None
    for docs in [dict(chat=DOCS["offer"]),dict(DOCS,chat=DOCS["offer"]),dict(DOCS,chat="")]:
        assert c.post(W+"signing/compare",json=dict(docs=docs)).status_code==422


def test_model_quotes_must_match(monkeypatch):
    report = promises.compare(promises.Compare(docs=DOCS))
    obj = dict(topic="employer",early="集团直签",late="第三方人力公司",
               risk="实际签约单位可能不同。",ask="能否邮件确认签约主体？")
    monkeypatch.setattr(promises.llm_router,"call_chat_json",lambda *args:(obj,"live"))
    check = lambda: asyncio.run(promises.investigate(report,"zh-CN"))
    assert check()==obj
    obj["late"]="凭空编造的公司"
    assert not check()
    obj.update(late="第三方人力公司",risk="应该给你5000元")
    assert not check()


def test_distinct_negotiation_attitudes():
    def talk(style,history):
        p=coach.Practice(dossier_id="demo",role="hr",drill=dict(topic="salary",ask="确认月薪",style=style),history=history)
        return coach.rules(p,"请书面确认月薪","",False,False)["question"]
    assert len({talk(s,[]) for s in ("firm","friendly","delay","formal","open")})==5
    assert "何时" in talk("delay",[dict(user="我想确认月薪",coach="明天之前")])
    assert "替代" in talk("delay",[dict(user="明天之前可以吗",coach="如果不能呢")])


def test_thread_choice(monkeypatch,tmp_path):
    monkeypatch.setenv("BAYLABOR_OPS_DB",str(tmp_path/"forum.sqlite"))
    password=secrets.token_hex(19)
    monkeypatch.setenv("BAYLABOR_ADMIN_PASSWORD",password)
    owner,peer,admin=client(),client(),client()
    admin.headers["X-Baylabor-Admin"]="1"
    assert admin.post("/api/ops/login",json={"role":"admin","password":password}).status_code==200
    def approve(uid):
        assert admin.post("/api/ops/stories/"+uid+"/publish").status_code==200
    def send(user, parent="",publish=True):
        payload=dict(situation="入职前想问清轮岗去向。",consent=True,topic="contract",parent=parent)
        if not parent:
            payload.update(subject="怎么问清定岗条件？")
        uid=user.post(POSTS,json=payload).json()["id"]
        if publish:
            approve(uid)
        return uid
    def public():
        return {p["id"]:p for p in peer.get("/api/public/community").json()["posts"]}
    root=send(owner)
    second=send(owner)
    update=send(owner,root)
    other=send(peer,second)
    reply=send(peer,root,False)
    url=POSTS+"/"+root+"/choice/"
    for uid in [update,other,reply]:
        assert owner.post(url+uid).status_code==404
    approve(reply)
    assert peer.post(url+reply).status_code==404
    wallet=peer.get(W+"community-wallet").json()
    assert owner.post(url+reply).status_code==200
    assert public()[reply]["chosen"] and public()[update]["own_update"]
    assert not public()[reply]["own_update"]
    assert owner.post(url+"clear").status_code==200
    assert not public()[reply]["chosen"]
    assert owner.post(url+reply).status_code==200
    assert peer.get(W+"community-wallet").json()["bonus"]==wallet["bonus"]
    assert peer.delete(POSTS+"/"+reply).status_code==200
    assert not any(r["chosen"] for r in public().values())
    assert owner.delete(POSTS+"/"+root).status_code==200
    assert set(public())=={second,other}


def test_large_forum_preserves_thread(monkeypatch,tmp_path):
    from baylabor import community as board
    monkeypatch.setenv("BAYLABOR_OPS_DB",str(tmp_path/"pages.db"))
    with board.ops.ledger(True) as db:
        board.table(db)
        for i in range(160):
            uid=f"{i+20:024x}"
            if not i:
                root=uid
            db.execute("INSERT INTO community VALUES(?,?,?,?,?,'visible',?,?,?,?,?,?,?)",
                       (uid,root if i else "","author" if i<2 else "peer","mock",100+i//2,
                        "example","Test data","","","other","",0))
        db.execute("INSERT INTO chosen_replies VALUES(?,?,?)",(root,f"{22:024x}",1))
    c=client()
    uri="/api/public/community"
    first=c.get(uri).json()
    assert first["before"] and root in {p["id"] for p in first["posts"]}
    assert sum(p["chosen"] for p in first["posts"])==1
    assert sum(p["own_update"] for p in first["posts"])==1
    second=c.get(uri,params={"before":first["before"]}).json()
    assert not second["before"] and len({p["id"] for p in first["posts"]+second["posts"]})==160
    assert not c.get(uri,params={"thread":f"{110:024x}"}).json()["posts"]
    assert c.get(uri,params={"thread":root}).json()["before"]
    assert first["threads"][root]["total"]==159
    assert first["threads"][root]["answered"] and first["threads"][root]["chosen"]
    assert first["threads"][root]["updated"]
    focus=f"{23:024x}"
    assert focus not in {p["id"] for p in first["posts"]}
    focused=c.get(uri,params={"thread":root,"focus":focus}).json()
    assert [p["id"] for p in focused["posts"]].count(focus)==1
    assert focused["before"]==first["before"]
    lookup=c.post(uri+"/lookup",json={"ids":[root,root,focus]}).json()
    assert [p["id"] for p in lookup["posts"]]==[root]
    assert lookup["threads"]==first["threads"]
    assert c.post(uri+"/lookup",json={"ids":[root]*61}).status_code==422


def test_scenario_evidence_and_unreliable_pay():
    from baylabor import careers
    for s in ["月薪9000–13000元", "月薪1.2万起", "月薪8000元起", "最高月薪18000元", "月薪港幣12000元加人民币1000补贴"]:
        assert careers.numbers(s+"，每周40小时")["rate"] is None
    assert not careers.numbers("monthly salary CNY 15000, 40–50 hours per week")["rate"]
    rows=careers.extract_offer("央企子公司，第一年外包，未来可能转编。无出差，企业年金，轮岗。")
    assert rows["scenarios"]==dict(employer="第一年外包",insurance="企业年金",growth="轮岗")
    assert not careers.extract_offer("非外包，不用值班。No business travel.")["scenarios"]
    assert careers.extract_offer("績效花紅，需外派")["scenarios"]["bonus"]=="績效花紅"


def test_progressive_result_and_fallback(monkeypatch,tmp_path):
    import json
    monkeypatch.setenv("BAYLABOR_OPS_DB",str(tmp_path/"frames.db"))
    calls=[]
    def offline(*args):
        calls.append(args)
        raise TimeoutError()
    monkeypatch.setattr(promises.llm_router,"call_chat_json",offline)
    r=client().post(W+"signing/compare",json=dict(docs=DOCS,use_live_llm=True,progressive=True))
    first,final=map(json.loads,r.iter_lines())
    assert first["engine"]=="pending" and final["engine"]=="fallback"
    assert first["cash"]==final["cash"] and first["items"]==final["items"]
    assert len(calls)==1 and "test@example.org" not in calls[0][1]


def test_drill_review_uses_worker_words():
    def review(line):
        d=coach.Practice(dossier_id="demo",role="hr",drill=dict(topic="growth",ask="确认去向"),
            history=[dict(user=line,coach="如果需要，明天发邮件。")])
        return coach.rules(d,"","",False,True)
    assert "书面" in review("希望核实这个条件")["gap"]
    assert "答复时间" in review("请邮件确认")["gap"]
    assert "暂时不能改" in review("请明天邮件确认")["better_phrase"]
    assert "轮岗" in review("如果可以，明天邮件确认")["goal"]


def test_cad_technical_skill_and_currency():
    from baylabor import careers
    text="央企子公司，月薪 14000 元，每周 40 小时，有企业年金和员工宿舍，轮岗，机械设计和 CAD 制图。"
    item=careers.extract_offer(text)
    assert item["currency"]=="CNY" and float(item["rate"])==80.77
    assert "mechanical" in item["skills"]
    assert promises.cash(dict(offer=text+"14薪",contract="基本工资12000元"),"PRC")["gap"]==52000
    for note in ("另有补贴 CAD 500","另有津贴500 CAD","币种：CAD"):
        assert careers.numbers(text+note)["rate"] is None
        assert promises.cash(dict(offer=text+"14薪"+note,contract="基本工资12000元"),"PRC") is None
