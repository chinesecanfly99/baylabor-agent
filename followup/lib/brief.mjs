// These two public feeds are fetched independently of all visitor activity.
const sources = {
  PRC: 'https://www.gov.cn/zhengce/zuixin/ZUIXINZHENGCE.json',
  HK: 'https://www.news.gov.hk/tc/categories/school_work/html/articlelist.rss.xml'
};
export const themes = {
  pay: /工资|工資|薪|劳动报酬|勞工|工時|工时|薪酬|加班/,
  contract: /合同|合約|僱傭|用工|雇佣|劳动关系|勞資|勞工|劳动保障/,
  exit: /退休|解除|離職|离职|解僱|裁員|补偿|補償|遣散|失业|失業|社保|保險|保险/,
  offer: /招聘|就业|就業|人才|入职|求職|勞動市場|人力资源|職業|劳务/
};
export const day = (ms=Date.now()) => new Date(ms+8*3600000).toISOString().slice(0,10);
export const validDay = d => typeof d==='string' && /^20\d\d-\d\d-\d\d$/.test(d)
  && Number.isFinite(Date.parse(d)) && new Date(d).toISOString().slice(0,10)===d;
const clean = s => String(s||'').replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g,'$1')
  .replace(/&amp;/g,'&').replace(/<[^>]{0,140}>/g,'').replace(/\s+/g,' ').trim();
function parse(area, text, now) {
  if (/<!DOCTYPE|<!ENTITY/i.test(text)) throw Error('format');
  const rows = area==='PRC' ? JSON.parse(text).map(x=>[x.TITLE,x.URL,x.DOCRELPUBTIME?.slice(0,10)])
    : text.split(/<item(?:\s[^>]*)?>/i).slice(1,101).map(xml=>{
      const field=k=>clean(xml.match(new RegExp('<'+k+'>([\\s\\S]{0,600}?)</'+k+'>','i'))?.[1]);
      const stamp=Date.parse(field('pubDate'));
      return [field('title'),field('link'),Number.isFinite(stamp)?day(stamp):null];
    });
  const unique=new Map();
  for (const [t,href,date] of rows.slice(0,1000)){
    const title=clean(t);
    if (!validDay(date)||date>day(now)||!href||title.length>145||title.length<4||/[<>]/.test(title)) continue;
    const topics=Object.keys(themes).filter(k=>themes[k].test(title));
    if (!topics.length) continue;
    let url;
    try { url=new URL(href,sources[area]); } catch { continue; }
    if (!['http:','https:'].includes(url.protocol)||url.host!==new URL(sources[area]).host||
      url.username||url.password||!url.pathname.match(/\.html?$/)||url.href.length>420) continue;
    url.protocol='https:';url.search='';url.hash='';
    unique.set(url.href,{title,date,url:url.href,topics});
  }
  if (!unique.size) throw Error('no matches');
  return [...unique.values()].sort((a,b)=>b.date.localeCompare(a.date)).slice(0,18);
}
async function read(area, now, fetcher){
  const r=await fetcher(sources[area],{redirect:'error',signal:AbortSignal.timeout(6000)});
  if (!r.ok||!r.body) throw Error('feed');
  const parts=[];let bytes=0;
  for await(const p of r.body){
    bytes+=p.byteLength;
    if(bytes>1200000)throw Error('limit');
    parts.push(p);
  }
  return parse(area,Buffer.concat(parts).toString('utf8'),now);
}
export async function refresh(store, now, reason, fetcher=fetch){
  const when=day(now),key='public/digest';
  const old=await store.get(key,{type:'json'});
  if(old?.date===when && (reason!=='scheduled'||old.reason==='scheduled'))return old;
  const feeds={};
  await Promise.all(Object.keys(sources).map(async area=>{
    const prior=old?.feeds[area];
    try{
      const items=await read(area,now,fetcher);
      const before=new Map((prior?.items||[]).map(x=>[x.url,x]));
      const delta=[];
      if(before.size){
        for(const item of items){
          const last=before.get(item.url);
          if(!last)delta.push({change:'added',item});
          else if(item.title!==last.title||item.date!==last.date)
            delta.push({change:'revised',item,oldTitle:last.title,oldDate:last.date});
          before.delete(item.url);
        }
        // A rolling feed is not a legal register. Absence only describes this list.
        for(const item of before.values())delta.push({change:'absent',item});
      }
      const history=prior?.history||[];
      if(delta.length)history.unshift({date:when,delta});
      const changed=delta.filter(x=>x.change!=='absent').map(x=>x.item.url);
      feeds[area]={state:'fresh',checked:now,items,changed,history:history.slice(0,7)};
    }catch{
      feeds[area]={state:prior?.checked?'cached':'unavailable',checked:prior?.checked||null,items:prior?.items||[],changed:[],history:prior?.history||[]};
    }
  }));
  const digest={date:when,at:now,reason,feeds};
  // A concurrent bootstrap must never replace a scheduled result.
  if (reason==='scheduled')await store.setJSON(key,digest);
  else await store.setJSON(key,digest,{onlyIfNew:true});
  return await store.get(key,{type:'json'});
}
