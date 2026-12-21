import { createHash } from 'node:crypto';
import { day, refresh, themes, validDay } from './brief.mjs';

const key='jobs/v1', DAY=86400000;
const hash=token=>createHash('sha256').update(token).digest('hex');
const codes={
  pay:['deposit','slip','request'],contract:['versions','signer','writing'],
  exit:['notice','settlement','help'],offer:['signer','benefit','writing']
};
async function update(store, fn){
  for(let i=0;i<5;i++){
    const old=await store.getWithMetadata(key,{type:'json'});
    const jobs=old?.data||{};
    const result=fn(jobs);
    if(!result.changed)return result.value;
    const res=await store.setJSON(key,jobs,old?{onlyIfMatch:old.etag}:{onlyIfNew:true});
    if(res.modified)return result.value;
  }
  throw Error('busy');
}
function settle(job,digest,now,source){
  if(job.due>day(now))return false;
  const feed=digest?.feeds[job.area];
  const fresh=feed?.state==='fresh'&&digest.date===day(now)&&day(feed.checked)===day(now);
  if(job.ran){
    // A visitor can check before the morning batch. Permit that batch to finish
    // a partial result immediately. Repeated visits never restart completed jobs.
    if(job.state!=='partial'||job.ran>now)return false;
    if(!fresh&&(source!=='scheduled'||day(job.ran)===day(now)))return false;
  }
  const ids=(feed?.items||[]).filter(x=>x.topics.includes(job.theme)&&x.date>=job.created).slice(0,3);
  job.attempts=[...(job.attempts||[]),{at:now,by:source,fresh:!!fresh}].slice(-5);
  // Only a bounded snapshot of public headlines, never visitor-provided text.
  job.original=ids.map(({title,date,url})=>({title,date,url}));
  job.ran=now;
  job.runBy=source;
  job.state=fresh?'checked':'partial';
  job.checked=feed?.checked||null;
  job.actions=[...codes[job.theme]];
  if(ids.length)job.actions.unshift('source');
  if(job.state==='partial')job.actions.push('manual');
  return true;
}
function present(job,digest,now){
  if(!job)return {state:'missing'};
  const {area,due,theme,state,ran,runBy,checked}=job;
  const feed=digest?.feeds[area];
  const news=feed?.items.filter(x=>x.topics.includes(theme)&&x.date>=job.created).slice(0,3)||[];
  return {area,due,theme,state,ran,runBy,checked,actions:job.actions||[],
    original:job.original,attempts:job.attempts||[],news,feed:feed?.state==='fresh'&&digest.date!==day(now)?'cached':feed?.state||'unavailable',lastCheck:feed?.checked||null};
}
export async function daily(store,now=Date.now(),fetcher=fetch){
  let digest;
  try{digest=await refresh(store,now,'scheduled',fetcher)}catch{digest=null}
  return update(store,jobs=>{
    let done=0,expired=0;
    for(const [id,j] of Object.entries(jobs)){
      if(j.due<day(now-30*DAY)){delete jobs[id];expired++;continue}
      if(settle(j,digest,now,'scheduled'))done++;
    }
    return {changed:done+expired>0,value:{done,expired}};
  });
}
const bad=(status=400)=>Response.json({error:'unavailable'},{status,headers:{'Cache-Control':'no-store'}});
export async function api(req,store,now=Date.now(),fetcher=fetch){
  const host='https://baylabor-agent.netlify.app';
  if(req.method!=='POST'||req.headers.get('origin')!==host||
     !/^application\/json(?:;|$)/i.test(req.headers.get('content-type')||''))return bad(403);
  if(Number(req.headers.get('content-length'))>512)return bad(413);
  let v;
  try{
    const body=await req.text();if(body.length>512)return bad(413);
    v=JSON.parse(body);
  }catch{return bad()}
  if(!v||typeof v.op!=='string'||!['start','check','stop','brief'].includes(v.op))return bad();
  const {op,area,due,token,theme}=v;
  const allowed=op==='brief'?['op','area']:op==='start'?['op','area','due','theme','token']:['op','token'];
  if(Object.keys(v).some(k=>!allowed.includes(k)))return bad();
  if(allowed.includes('area')&&!['PRC','HK'].includes(area))return bad();
  if(op==='start'&&(!validDay(due)||due<day(now)||due>day(now+180*DAY)||
    typeof theme!=='string'||!Object.hasOwn(themes,theme)))return bad();
  if(op!=='brief'&&(typeof token!=='string'||!/^[0-9a-f]{64}$/.test(token)))return bad();
  const send=x=>Response.json(x,{headers:{'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'}});
  try{
    const id=token&&hash(token);
    if(op==='stop'){
      await update(store,jobs=>{const changed=!!jobs[id];delete jobs[id];return {changed}});
      return send({state:'stopped'});
    }
    let digest=await store.get('public/digest',{type:'json'});
    if(!digest&&(op==='start'||op==='brief'))digest=await refresh(store,now,'bootstrap',fetcher);
    if(op==='brief')return send({...digest.feeds[area],batch:digest.date,reason:digest.reason});
    const result=await update(store,jobs=>{
      let job=jobs[id],changed=false;
      if(job&&op==='start'&&(job.due!==due||job.theme!==theme||job.area!==area))return {value:{state:'conflict'}};
      if(!job&&op==='start'){
        if(Object.keys(jobs).length>=2000)return {value:null};
        jobs[id]=job={due,area,theme,created:day(now),state:'queued'};
        changed=true;
      }
      if(job&&job.due<day(now-30*DAY)){delete jobs[id];job=null;changed=true}
      if(job&&op==='check'&&settle(job,digest,now,'return'))changed=true;
      return {changed,value:present(job,digest,now)};
    });
    if(result?.state==='conflict')return bad(409);
    return result?send(result):bad(429);
  }catch{return bad(503)}
}
