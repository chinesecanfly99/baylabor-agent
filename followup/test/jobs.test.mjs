import test from 'node:test';
import assert from 'node:assert/strict';
import { api,daily } from '../lib/jobs.mjs';
import { day,refresh } from '../lib/brief.mjs';

const start=Date.parse('2026-05-01T01:00Z'), DAY=86400000;
class Memory{
  rows=new Map(); rev=0;
  async get(k){return structuredClone(this.rows.get(k)?.data??null)}
  async getWithMetadata(k){return structuredClone(this.rows.get(k)??null)}
  async setJSON(k,data,options={}){
    if((options.onlyIfNew&&this.rows.has(k))||(options.onlyIfMatch&&options.onlyIfMatch!==this.rows.get(k)?.etag))return {modified:false};
    this.rows.set(k,{data:structuredClone(data),etag:String(++this.rev)});
    return {modified:true};
  }
}
const cn='https://www.gov.cn/zhengce/content/202605/job.htm';
const feed=async url=>url.includes('news.gov.hk')?
 new Response('<rss><channel><item><title>勞工工資安排</title><link>https://www.news.gov.hk/chi/a.html</link><pubDate>Fri, 01 May 2026 08:30:00 +0800</pubDate></item></channel></rss>'):
 Response.json([{TITLE:'工资支付情况通报',URL:cn,DOCRELPUBTIME:'2026-05-01'},
  {TITLE:'工资支付假冒内容',URL:'https://bad.example/xx.htm',DOCRELPUBTIME:'2026-05-01'}]);
const token='c'.repeat(64),create={op:'start',area:'PRC',due:'2026-05-02',theme:'pay',token};
const request=(v,origin='https://baylabor-agent.netlify.app')=>new Request(origin+'/.netlify/functions/follow',{method:'POST',headers:{origin,'Content-Type':'application/json'},body:JSON.stringify(v)});
async function call(store,v,now=start){const r=await api(request(v),store,now,feed);assert.equal(r.status,200);return r.json()}
test('clock UTC+8 and schedule survives a closed browser',async()=>{
 const s=new Memory();
 assert.equal(day(Date.parse('2026-05-01T16:10Z')),'2026-05-02');
 assert.equal((await call(s,create)).state,'queued');
 assert.ok(!JSON.stringify([...s.rows]).includes(token));
 // Execute with a new worker, without any status request from the enrolled client.
 const next=new Memory();next.rev=s.rev;next.rows=structuredClone(s.rows);
 assert.equal((await daily(next,start+DAY,feed)).done,1);
 assert.equal((await daily(next,start+DAY,feed)).done,0);
 const result=await call(next,{op:'check',token},start+DAY);
 assert.equal(result.runBy,'scheduled');assert.equal(result.state,'checked');
 assert.deepEqual(result.actions,['source','deposit','slip','request']);
 assert.deepEqual(result.news.map(v=>v.url),[cn]);
 assert.equal((await call(next,{op:'check',token:'b'.repeat(64)},start+DAY)).state,'missing');
 assert.equal((await daily(next,start+32*DAY,feed)).expired,1);
});
test('manual recovery, cancellation and no resurrection',async()=>{
 const s=new Memory();await call(s,create);
 const result=await call(s,{op:'check',token},start+DAY);
 assert.equal(result.runBy,'return');assert.equal(result.state,'partial');
 await call(s,{op:'stop',token});await daily(s,start+DAY,feed);
 assert.equal((await call(s,{op:'check',token},start+DAY)).state,'missing');
});
test('invalid dates, private fields, foreign origins, URLs and tokens rejected',async()=>{
 const s=new Memory();
 for(const x of [{due:'2026-05-32'},{due:'2026-04-30'},{due:'2027-06-01'},{region:'深圳'},{token:'x'},{area:'test'},{theme:'toString'},{salary:5000},{url:'https://x.org/'}]){
  assert.equal((await api(request({...create,...x}),s,start,feed)).status,400);
 }
 assert.equal((await api(request(create,'https://x.org'),s,start,feed)).status,403);
 assert.equal(s.rows.size,0);
});
test('authoritative host allowlist, no stale success or mixing jurisdictions',async()=>{
 const s=new Memory();const first=await refresh(s,start,'scheduled',feed);
 assert.equal(first.feeds.PRC.items.length,1);assert.equal(first.feeds.HK.items.length,1);
 const next=await refresh(s,start+DAY,'scheduled',async()=>new Response('<!DOCTYPE a>'));
 assert.equal(next.feeds.HK.state,'cached');assert.equal(next.feeds.HK.checked,start);
 assert.equal(next.feeds.PRC.state,'cached');assert.deepEqual(next.feeds.PRC.changed,[]);
});
test('concurrent enqueue and same-token duplicate are idempotent',async()=>{
 const s=new Memory();await refresh(s,start,'scheduled',feed);
 await Promise.all([create,{...create,token:'b'.repeat(64)},create].map(v=>call(s,v)));
 assert.equal(Object.keys(await s.get('jobs/v1')).length,2);
});
test('detect new date-stamped headlines without promoting links to law',async()=>{
 const s=new Memory();await refresh(s,start,'scheduled',feed);
 const fresh=await refresh(s,start+DAY,'scheduled',async u=>u.includes('gov.hk')?feed(u):
  Response.json([{TITLE:'劳动合同政策说明',URL:cn,DOCRELPUBTIME:'2026-05-02'}]));
 assert.deepEqual(fresh.feeds.PRC.changed,[cn]);assert.deepEqual(fresh.feeds.HK.changed,[]);
});

test('an early return must not suppress the scheduled recovery later the same day',async()=>{
 const s=new Memory();
 await call(s,create);
 const before=await call(s,{op:'check',token},start+DAY-3600000);
 assert.equal(before.state,'partial');
 assert.equal(before.feed,'cached');
 assert.equal((await daily(s,start+DAY,feed)).done,1);
 const recovered=await call(s,{op:'check',token},start+DAY);
 assert.equal(recovered.state,'checked');
 assert.equal(recovered.runBy,'scheduled');
 assert.equal(recovered.ran,start+DAY);
 assert.ok(!recovered.actions.includes('manual'));
 assert.equal((await daily(s,start+DAY+1000,feed)).done,0);
});
test('failed daily check remains partial until a new successful digest',async()=>{
 const s=new Memory();
 await call(s,create);
 await daily(s,start+DAY,async()=>new Response('',{status:503}));
 const before=await call(s,{op:'check',token},start+DAY);
 assert.equal(before.state,'partial');
 await daily(s,start+DAY*2,feed);
 const result=await call(s,{op:'check',token},start+DAY*2);
 assert.equal(result.state,'checked');
 assert.equal(result.ran,start+DAY*2);
});
test('duplicate start cannot replace a different scope or return the existing job',async()=>{
 const s=new Memory();
 await call(s,create);
 for(const change of [{area:'HK'},{theme:'exit'},{due:'2026-05-03'}]){
   const resp=await api(request({...create,...change}),s,start,feed);
   assert.equal(resp.status,409);
   assert.deepEqual(await resp.json(),{error:'unavailable'});
 }
 assert.equal((await call(s,create)).area,'PRC');
});
test('unpublished deploys and alternate hosts cannot access the site store',async()=>{
 const {default:follow}=await import('../functions/follow.mjs');
 const {default:tick}=await import('../functions/daily.mjs');
 for(const context of [{},{deploy:{published:false}},{deploy:{published:'true'}}]){
   assert.equal((await follow(request(create),context)).status,403);
   await tick(null,context);
 }
 assert.equal((await follow(request(create,'https://preview.example'),{deploy:{published:true}})).status,403);
});

test('per-region revision trail survives errors and keeps only seven change sets',async()=>{
 const s=new Memory();await refresh(s,start,'scheduled',feed);
 const change=(title,url=cn)=>u=>u.includes('gov.hk')?feed(u):
    Response.json([{TITLE:title,URL:url,DOCRELPUBTIME:'2026-05-02'}]);
 const v=await refresh(s,start+DAY,'scheduled',change('劳动合同政策说明'));
 assert.equal(v.feeds.PRC.history[0].delta[0].oldTitle,'工资支付情况通报');
 assert.deepEqual(v.feeds.HK.history,[]);
 const next=await refresh(s,start+2*DAY,'scheduled',change('工资支付细则',cn.replace('job','new')));
 assert.deepEqual(next.feeds.PRC.history[0].delta.map(d=>d.change),['added','absent']);
 const failed=await refresh(s,start+3*DAY,'scheduled',async()=>{throw Error()});
 assert.deepEqual(failed.feeds.PRC.history,next.feeds.PRC.history);
 for(let i=4;i<15;i++)await refresh(s,start+i*DAY,'scheduled',change('劳动合同政策说明'+i));
 assert.equal((await call(s,{op:'brief',area:'PRC'})).history.length,7);
});

test('a later bulletin never replaces a recovered result and retries stay bounded',async()=>{
 const s=new Memory();await call(s,create);
 for(let i=1;i<=6;i++)await daily(s,start+i*DAY,async()=>{throw Error()});
 const incomplete=await call(s,{op:'check',token},start+6*DAY);
 assert.equal(incomplete.state,'partial');assert.equal(incomplete.attempts.length,5);
 await daily(s,start+7*DAY,feed);
 const next=await daily(s,start+8*DAY,u=>u.includes('gov.hk')?feed(u):
   Response.json([{TITLE:'工资支付修订公示',URL:cn,DOCRELPUBTIME:'2026-05-09'}]));
 assert.equal(next.done,0);
 const result=await call(s,{op:'check',token},start+8*DAY);
 assert.equal(result.attempts.length,5);assert.equal(result.attempts.at(-1).fresh,true);
 assert.equal(result.original[0].title,'工资支付情况通报');
 assert.equal(result.news[0].title,'工资支付修订公示');
 assert.equal(result.ran,start+7*DAY);
 await call(s,{op:'stop',token},start+8*DAY);
 assert.deepEqual(await s.get('jobs/v1'),{});
});
