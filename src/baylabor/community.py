"""Private drafts live in the browser. Only explicitly submitted text reaches moderation."""
import os
import hashlib
from pathlib import Path
from html import escape as html_escape
from fastapi.responses import HTMLResponse
import re
import secrets
import time
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from . import operations as ops, accounts
from .privacy_vault import EphemeralPrivacyVault

router = APIRouter()
EDITORIAL_IDS = {f"{i:024x}" for i in range(1,10)}


class Story(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)
    parent: str = Field(default="", pattern="^(?:[a-f0-9]{24})?$")
    subject: str = Field(default="",max_length=70)
    situation: str = Field(min_length=6,max_length=500)
    steps: str = Field(default="",max_length=500)
    outcome: str = Field(default="",max_length=300)
    consent: Literal[True]
    topic: Literal["career","contract","pay","coach","other"] = "other"
    material: str = Field(default="",max_length=12000)
    price: int = Field(default=0,ge=0,le=30,strict=True)
    original: bool = False


def enabled():
    return len(os.getenv("BAYLABOR_ADMIN_PASSWORD","").strip())>=16


def table(db):
    db.execute("""CREATE TABLE IF NOT EXISTS community (
        id TEXT PRIMARY KEY, parent TEXT, owner TEXT, net TEXT, stamp INTEGER, state TEXT,
        subject TEXT, situation TEXT, steps TEXT, outcome TEXT, topic TEXT, material TEXT, price INTEGER)""")
    if "topic" not in {r[1] for r in db.execute("PRAGMA table_info(community)")}:
        db.execute("ALTER TABLE community ADD COLUMN topic TEXT DEFAULT 'other'")
        db.execute("ALTER TABLE community ADD COLUMN material TEXT DEFAULT ''")
        db.execute("ALTER TABLE community ADD COLUMN price INTEGER DEFAULT 0")
    db.execute("""CREATE TABLE IF NOT EXISTS points (
        owner TEXT, key TEXT, stamp INTEGER, bonus INTEGER, credit INTEGER, earned INTEGER,
        PRIMARY KEY(owner,key))""")
    db.execute("""CREATE TABLE IF NOT EXISTS unlocks (
        post TEXT, buyer TEXT, seller TEXT, bonus INTEGER, credit INTEGER, stamp INTEGER,
        PRIMARY KEY(post,buyer))""")
    db.execute("""CREATE TABLE IF NOT EXISTS simulation (
        id TEXT PRIMARY KEY, owner TEXT, amount INTEGER, state TEXT, stamp INTEGER)""")
    db.execute("CREATE TABLE IF NOT EXISTS chosen_replies(thread TEXT PRIMARY KEY, reply TEXT UNIQUE, stamp INTEGER)")
    db.execute("CREATE INDEX IF NOT EXISTS community_parent ON community(parent,state,stamp)")
    db.execute("CREATE INDEX IF NOT EXISTS community_feed ON community(state,stamp)")


def rows(db,where,values=(),limit=150):
    output=[dict(r) for r in db.execute("""SELECT id,parent,stamp,state,subject,situation,steps,outcome,topic,price,
        length(material) AS size,owner AS author,
        EXISTS(SELECT 1 FROM community t WHERE t.id=c.parent AND t.owner=c.owner) AS own_update,
        EXISTS(SELECT 1 FROM chosen_replies s WHERE s.thread=c.parent AND s.reply=c.id) AS chosen
        FROM community c WHERE """+where+" ORDER BY stamp DESC, rowid DESC LIMIT ?",(*values,limit))]
    for post in output:
        # Display the same alias only within a thread.
        key=(post["parent"] or post["id"])+":"+post["author"]
        post["author"]=hashlib.sha256(key.encode()).hexdigest()[:5].upper()
    return output


@router.get("/api/public/community")
def listing(response: Response, thread:str=Query("",pattern="^(?:[a-f0-9]{24})?$"),
            before:str=Query("",pattern="^(?:[a-f0-9]{24})?$")):
    response.headers["Cache-Control"]="no-store"
    with ops.ledger() as db:
        table(db)
        where,values = "state='visible'",[]
        if thread:
            where+=" AND (parent=? OR (id=? AND parent=''))"
            values.extend((thread,thread))
        if before:
            cursor=db.execute("SELECT stamp,rowid FROM community WHERE id=? AND state='visible'",(before,)).fetchone()
            if not cursor:
                raise HTTPException(404,"stale_cursor")
            where+=" AND (stamp,rowid)<(?,?)"
            values.extend(tuple(cursor))
        data=rows(db,where,values,151)
        more=data[149]["id"] if len(data)>150 else ""
        data=data[:150]
        # Replies can be much newer than the original post. Preserve the context of each page.
        roots={p["parent"] or p["id"] for p in data}
        if roots:
            slots=",".join("?" for _ in roots)
            context=rows(db,f"""state='visible' AND (
                (parent='' AND id IN ({slots})) OR
                id IN (SELECT reply FROM chosen_replies WHERE thread IN ({slots})) OR
                id IN (SELECT (SELECT u.id FROM community u WHERE u.parent=t.id AND u.owner=t.owner
                       AND u.state='visible' ORDER BY u.stamp DESC,u.rowid DESC LIMIT 1)
                       FROM community t WHERE t.id IN ({slots})))""",list(roots)*3,450)
            present={p["id"] for p in data}
            data.extend(p for p in context if p["id"] not in present)
        return {"posts":data,"enabled":enabled(),"before":more}


@router.get("/api/v3/worker/stories")
def mine(response: Response):
    response.headers["Cache-Control"]="no-store"
    with ops.ledger() as db:
        table(db)
        return {"posts":rows(db,"owner=?",(ops.owner.get(),))}


@router.post("/api/v3/worker/stories")
def submit(req: Request, story: Story):
    if not enabled():
        raise HTTPException(503,"moderation_unavailable")
    if not req.headers.get("x-baylabor-space"):
        raise HTTPException(403,"private")
    if (story.material and (len(story.material)<30 or not story.original)) or (story.price and not story.material):
        raise HTTPException(422,"original")
    if not story.parent and len(story.subject)<3:
        raise HTTPException(422,"incomplete")
    text="\n".join([story.subject,story.situation,story.steps,story.outcome,story.material])
    vault=EphemeralPrivacyVault()
    vault.sanitize_and_mask(text)
    if any(vault.counters.values()) or any(ord(c)<32 and c not in "\n\r\t" for c in text) or re.search(
        r"https?://|www\.|@|[<>]|(?:\d[ \-]*){7}|有限公司|身份证|身份證|微信号|電話號碼|加微信|wechat id|address:",text,re.I):
        raise HTTPException(422,"private")
    with ops.ledger(True) as db:
        table(db)
        if story.parent and story.parent not in EDITORIAL_IDS and not db.execute("SELECT 1 FROM community WHERE id=? AND parent='' AND state='visible'",(story.parent,)).fetchone():
            raise HTTPException(404,"missing")
        if db.execute("SELECT COUNT(*) FROM community WHERE (owner=? OR net=?) AND stamp>?",
                      (ops.owner.get(),ops.network.get(),ops.midnight())).fetchone()[0]>=8:
            raise HTTPException(429,"limit")
        uid=secrets.token_hex(12)
        db.execute("INSERT INTO community VALUES(?,?,?,?,?,'pending',?,?,?,?,?,?,?)",
                   (uid,story.parent,ops.owner.get(),ops.network.get(),int(time.time()),
                    story.subject,story.situation,story.steps,story.outcome,story.topic,story.material,story.price))
        ops._event(db,"visitor","story_submit","pending",uid)
    return {"id":uid,"state":"pending"}


@router.post("/api/v3/worker/stories/{uid}/choice/{reply}")
def choose_reply(uid:str, reply:str, req:Request):
    """Only a thread owner can highlight a published reply. No point rewards."""
    if not enabled() or not req.headers.get("x-baylabor-space"):
        raise HTTPException(403,"private")
    with ops.ledger(True) as db:
        table(db)
        who = ops.owner.get()
        if not db.execute("SELECT 1 FROM community WHERE id=? AND parent='' AND state='visible' AND owner=?",
                          (uid,who)).fetchone():
            raise HTTPException(404,"missing")
        if reply == "clear":
            db.execute("DELETE FROM chosen_replies WHERE thread=?", (uid,))
        else:
            if not db.execute("SELECT 1 FROM community WHERE id=? AND parent=? AND owner<>? AND state='visible'",
                              (reply,uid,who)).fetchone():
                raise HTTPException(404,"missing")
            db.execute("INSERT OR REPLACE INTO chosen_replies VALUES(?,?,?)",(uid,reply,int(time.time())))
        ops._event(db,"visitor","story_choice","cleared" if reply=="clear" else "selected",uid)
    return {"ok":True}


@router.delete("/api/v3/worker/stories/{uid}")
def withdraw(uid:str,req:Request):
    with ops.ledger(True) as db:
        table(db)
        if not req.headers.get("x-baylabor-space") or not db.execute(
                "SELECT 1 FROM community WHERE id=? AND owner=?",(uid,ops.owner.get())).fetchone():
            raise HTTPException(404,"missing")
        remove_post(db,uid)
        ops._event(db,"visitor","story_withdraw","ok",uid)
    return {"ok":True}


@router.get("/api/ops/stories")
def queue(req:Request):
    if req.state.role!="admin":
        raise HTTPException(403,"admin")
    with ops.ledger() as db:
        table(db)
        posts=rows(db,"state='pending'")+rows(db,"state='visible'")
        for post in posts:
            if post['size']:
                post["material"]=db.execute("SELECT material FROM community WHERE id=?",(post['id'],)).fetchone()[0]
        return {"posts":posts,"requests":[dict(r) for r in db.execute(
            "SELECT id,amount,stamp FROM simulation WHERE state='pending' ORDER BY stamp LIMIT 150")]}


@router.post("/api/ops/stories/{uid}/{action}")
def decide(uid:str,action:Literal["publish","remove"],req:Request):
    if req.state.role!="admin":
        raise HTTPException(403,"admin")
    with ops.ledger(True) as db:
        table(db)
        if not db.execute("SELECT 1 FROM community WHERE id=?",(uid,)).fetchone():
            raise HTTPException(404,"missing")
        if action=="publish":
            post=db.execute("SELECT * FROM community WHERE id=?",(uid,)).fetchone()
            if post["parent"] and post["state"]=="pending":
                author=db.execute("SELECT owner FROM community WHERE id=?",(post["parent"],)).fetchone()
                if post["parent"] in EDITORIAL_IDS or (author and author[0]!=post["owner"]):
                    # Beijing posting date, credited only after review. Unique per member and day.
                    day=(post["stamp"]+28800)//86400
                    award(db,post["owner"],"reply-"+str(day),bonus=2)
            db.execute("UPDATE community SET state='visible' WHERE id=?",(uid,))
        else:
            remove_post(db,uid)
        ops._event(db,"admin","story_"+action,"ok",uid)
    return {"ok":True}


def award(db,owner,key,bonus=0,credit=0,earned=0):
    return db.execute("INSERT OR IGNORE INTO points VALUES(?,?,?,?,?,?)",
                      (owner,key,int(time.time()),bonus,credit,earned)).rowcount


def balance(db,owner):
    b,c,e=db.execute("SELECT total(bonus),total(credit),total(earned) FROM points WHERE owner=?",
                     (owner,)).fetchone()
    return dict(bonus=int(b),credit=int(c),earned=int(e))


def remove_post(db,uid):
    # This is a non-cash sandbox. De-listing cancels access and reverses every associated entry.
    for post, in db.execute("SELECT id FROM community WHERE id=? OR parent=?",(uid,uid)).fetchall():
        db.execute("DELETE FROM chosen_replies WHERE thread=? OR reply=?", (post,post))
        for sale in db.execute("SELECT * FROM unlocks WHERE post=?",(post,)).fetchall():
            award(db,sale["buyer"],"refund-"+post,bonus=sale["bonus"],credit=sale["credit"])
            if sale["credit"]:
                award(db,sale["seller"],"reverse-"+post+sale["buyer"],earned=-sale["credit"])
        db.execute("DELETE FROM unlocks WHERE post=?",(post,))
        db.execute("DELETE FROM community WHERE id=?",(post,))


@router.get("/api/v3/worker/community-wallet")
def wallet(response:Response):
    response.headers["Cache-Control"]="no-store"
    with ops.ledger() as db:
        table(db)
        who=ops.owner.get()
        today=str((ops.midnight()+28800)//86400)
        flags=[r[0] for r in db.execute("SELECT key FROM points WHERE owner=? AND key IN (?,?,?)",
               (who,"login-"+today,"reply-"+today,"trial-"+today))]
        purchases=[r[0] for r in db.execute("SELECT post FROM unlocks WHERE buyer=?",(who,))]
        requests=[dict(r) for r in db.execute("SELECT amount,state,stamp FROM simulation WHERE owner=? ORDER BY stamp DESC LIMIT 5",(who,))]
        return dict(**balance(db,who),checked="login-"+today in flags,trial="trial-"+today in flags,
                    replied="reply-"+today in flags,unlocked=purchases,requests=requests,sandbox=True)


@router.post("/api/v3/worker/community-wallet/{kind}")
def point_action(kind:Literal["checkin","trial","payout"],req:Request):
    if not req.headers.get("x-baylabor-space"):
        raise HTTPException(403,"private")
    with ops.ledger(True) as db:
        table(db)
        who=ops.owner.get()
        today=str((ops.midnight()+28800)//86400)
        if kind=="payout":
            amount=balance(db,who)["earned"]
            if amount<=0:
                raise HTTPException(409,"insufficient")
            uid=secrets.token_hex(12)
            db.execute("INSERT INTO simulation VALUES(?,?,?,'pending',?)",(uid,who,amount,int(time.time())))
            award(db,who,"hold-"+uid,earned=-amount)
            ops._event(db,"visitor","simulated_payout","pending",uid)
        elif kind=="trial":
            award(db,who,"trial-"+today,credit=10)
        else:
            award(db,who,"login-"+today,bonus=1)
        return dict(**balance(db,who),sandbox=True)


@router.post("/api/ops/payout-simulation/{uid}/{action}")
def simulate(uid:str,action:Literal["accept","reject"],req:Request):
    if req.state.role!="admin":
        raise HTTPException(403,"admin")
    with ops.ledger(True) as db:
        table(db)
        row=db.execute("SELECT * FROM simulation WHERE id=? AND state='pending'",(uid,)).fetchone()
        if not row:
            raise HTTPException(409,"closed")
        if action=="accept" and balance(db,row["owner"])["earned"]<0:
            raise HTTPException(409,"资料已撤回，请退回模拟申请")
        if action=="reject":
            award(db,row["owner"],"release-"+uid,earned=row["amount"])
        db.execute("UPDATE simulation SET state=? WHERE id=?",(action,uid))
        ops._event(db,"admin","simulated_payout",action,uid)
    return {"sandbox":True}


@router.post("/api/v3/worker/material/{uid}")
def material(uid:str,req:Request,response:Response):
    if not req.headers.get("x-baylabor-space"):
        raise HTTPException(403,"private")
    response.headers["Cache-Control"]="no-store"
    with ops.ledger(True) as db:
        table(db)
        who=ops.owner.get()
        post=db.execute("SELECT * FROM community WHERE id=? AND state='visible' AND material<>''",(uid,)).fetchone()
        if not post:
            raise HTTPException(404,"missing")
        price=post["price"]
        if price and post["owner"]!=who and not db.execute(
                "SELECT 1 FROM unlocks WHERE post=? AND buyer=?",(uid,who)).fetchone():
            wallet=balance(db,who)
            bonus=min(price,wallet["bonus"])
            paid=price-bonus
            if paid>wallet["credit"]:
                raise HTTPException(409,"insufficient")
            db.execute("INSERT INTO unlocks VALUES(?,?,?,?,?,?)",
                       (uid,who,post["owner"],bonus,paid,int(time.time())))
            award(db,who,"unlock-"+uid,bonus=-bonus,credit=-paid)
            if paid:
                award(db,post["owner"],"sale-"+uid+who,earned=paid)
        return {"text":post["material"],"sandbox":True}


@router.get("/community",include_in_schema=False)
def community_page(req:Request):
    def asset(name):
        return Path(__file__).with_name(name).read_text(encoding="utf-8")
    page=asset("community.html").replace("__LIBRARY__",asset("library.js")).replace("__FORUM__",asset("discussion.js")+"\n"+asset("forum.js"))
    space=(accounts.account(req) or "guest")[:16]
    page=page.replace("<body>",'<body data-space="'+html_escape(space,quote=True)+'">',1)
    return HTMLResponse(page,headers={"Referrer-Policy":"no-referrer","Cache-Control":"no-store",
         "Content-Security-Policy":"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})
