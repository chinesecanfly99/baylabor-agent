// Private working copies never leave the browser. A task token can only read/cancel a generic checklist.
const continuity=(()=>{
 const t=(cn,en)=>currentLang==='en'?en:L(cn);
 const online=location.origin==='https://baylabor-agent.netlify.app';
 const prefix=()=>'bay.private.1.'+spaceTag+'.';
 const today=(add=0)=>new Date(Date.now()+28800000+add*86400000).toISOString().slice(0,10);
 const topics=()=>({pay:t('工资催付','Pay'),contract:t('合同','Contract'),exit:t('离职','Exit'),offer:'Offer'});
 const words=()=>({
  source:t('发现相关标题，请打开官方原文核实日期和适用条件。','Check dates and scope in the linked official updates.'),
  manual:t('自动读取未完成，请在依据核查里手动重查。','Automatic check incomplete. Retry in Sources.'),
  deposit:t('核对到账记录和付款回执。','Compare deposits with transfer receipts.'),
  slip:t('按月对照应付、实付和扣款。','Check each month’s pay and deductions.'),
  request:t('仍有差额时更新催付函草稿。','Update the draft if a balance remains.'),
  versions:t('核对最终版条款与双方签署日期。','Compare final clauses and signature dates.'),
  signer:t('对照签约单位和实际用工方。','Compare the signer and employer.'),
  writing:t('未写明的承诺请对方书面确认。','Request written confirmation of missing promises.'),
  notice:t('保留通知原件、送达日和具体理由。','Keep the original notice, receipt date and grounds.'),
  settlement:t('逐项核实工资、假期及交接清单。','Review pay, leave and handover.'),
  help:t('有争议时向当地专业机构核实期限。','Check disputed deadlines with local professionals.'),
  benefit:t('对照岗位、薪资与福利的书面版本。','Compare written role, salary and benefits.')
 });
 const entries=()=>{
  try{return Object.keys(localStorage).filter(k=>k.startsWith(prefix())).map(key=>{
   try{const r=JSON.parse(localStorage.getItem(key));
    if(r?.box&&['PRC','HK'].includes(r.area)&&typeof r.city==='string'&&Object.hasOwn(topics(),r.topic)&&
      (!r.token||/^[a-f0-9]{64}$/.test(r.token))&&(!r.due||/^20\d\d-\d\d-\d\d$/.test(r.due)))return {...r,key};
   }catch{}return null;
  }).filter(Boolean).sort((a,b)=>b.at-a.at)}catch{return []}
 };
 const due=()=>entries().filter(x=>x.due&&x.due<=today()&&!x.read);
 const el=(tag,txt,cls='')=>{const b=document.createElement(tag);b.textContent=txt;b.className=cls;if(tag==='button')b.type='button';return b};
 const label=r=>[r.area==='HK'?t('香港','Hong Kong'):r.city||t('内地','Mainland'),topics()[r.topic],r.due||new Date(r.at).toLocaleDateString()].join(' · ');
 async function api(data){
  if(!online)throw Error();
  const res=await fetch('/.netlify/functions/follow',{method:'POST',credentials:'omit',cache:'no-store',redirect:'error',
   headers:{'Content-Type':'application/json'},body:JSON.stringify(data),signal:AbortSignal.timeout(11000)});
  if(!res.ok)throw Error();return res.json();
 }
 function refs(host,area,items,changes=[]){
  for(const i of items.slice(0,6)){
   const origin=area==='HK'?'https://www.news.gov.hk/':'https://www.gov.cn/';
   if(typeof i.url!=='string'||!i.url.startsWith(origin))continue;
   const a=el('a',(changes.includes(i.url)?t('更新 · ','Updated · '):'')+i.date+' · '+i.title+' ↗');
   a.href=i.url;a.target='_blank';a.rel='noopener noreferrer';host.append(a);
  }
 }
 function daily(node,area){
  if(!online)return;
  const block=el('details','','deskFold followNews'),body=el('div','');
  block.append(el('summary',t('每日官方动态 · 关页后更新','Daily official updates')),body);node.append(block);
  block.ontoggle=async()=>{
   if(!block.open)return;
   body.textContent=t('正在读取…','Loading…');
   try{
    const v=await api({op:'brief',area});
    body.replaceChildren(el('small',t('北京时间每天 09:00 查公开标题，仅作线索。最近成功读取','Daily 09:00 UTC+8. Headlines only. Last read')+' · '+(v.checked?new Date(v.checked).toLocaleString():'—')));
    if(v.state!=='fresh'||v.batch!==today())body.append(el('small',t('本次未取得新快照。以下可能为旧记录。','Latest snapshot unavailable. Entries may be old.')));
    if(v.items?.[0]?.date)body.append(el('small',t('本批匹配标题中最近的发布日期','Most recent matched headline')+' · '+v.items[0].date));
    refs(body,area,v.items,v.changed);
    if(v.history?.length){
     body.append(el('small',t('标题和日期变化仅为线索，移出列表不表示法规废止。','Headline changes only. Leaving this list does not mean repeal.')));
     const names={added:t('新增','Added'),revised:t('有修订','Revised'),absent:t('本期未列','No longer listed')};
     for(const batch of v.history.slice(0,7)){
      const row=el('details','');
      row.append(el('summary',batch.date+' · '+t('变动','Changes')+' '+batch.delta.length));
      for(const entry of batch.delta){
       row.append(el('small',names[entry.change]+(entry.oldTitle?' · '+entry.oldDate+' '+entry.oldTitle+' →':'')));
       refs(row,area,[entry.item]);
      }
      body.append(row);
     }
    }
   }catch{body.textContent=t('读取失败，可重新展开。','Reopen to retry.')}
  };
 }
 function alerts(box){
  for(const r of entries()){
   const row=el('div',''),b=el('button',label(r));
   b.append(el('small',r.due?(r.read?t('已查看','Reviewed'):r.due<=today()?t('跟进到期 · 查看','Due · open'):t('查看跟进','View follow-up')):t('本机加密案卷','Device vault')));
   b.onclick=()=>{
    const d=activePractice();
    if(d.jurisdiction!==r.area||(d.city||'')!==r.city)return showToast(t('请先切换到对应工作地区。','Select the matching work region first.'));
    closePersonal();setDrawer(false);taskDesk.open('project');open(r.key);
   };row.append(b);box.append(row);
  }
 }
 function open(key){
  const x=byId('vaultList');if(!x)return;
  x.closest('details').open=true;
  const item=[...x.children].find(v=>v.recordKey===key);
  if(item){item.open=true;item.scrollIntoView({block:'nearest'})}
 }
 function mount({d,current,t,note},snapshot,encrypt,restore,defaultTopic){
  const root=byId('vault'),pass=byId('pjPass'),scope=prefix();
  const list=el('div','');list.id='vaultList';
  const theme=el('select','');theme.id='vaultTopic';theme.setAttribute('aria-label',t('事项','Matter'));
  for(const [key,val] of Object.entries(topics()))theme.add(new Option(val,key));
  theme.value=defaultTopic;
  const date=el('input','');date.id='vaultDate';date.type='date';date.min=today();date.max=today(180);
  const consent=el('input','');consent.type='checkbox';consent.id='vaultCloud';
  const checkbox=el('label','','deskOpt');checkbox.append(consent,el('span',t('另开匿名跟进 · 每天 09:00（北京时间）','Anonymous daily follow-up · 09:00 UTC+8')));
  const schedule=el('div','');schedule.hidden=true;
  const dateLabel=el('label',t('跟进日期 · 180 天内','Follow-up within 180 days'));
  dateLabel.append(date);
  schedule.append(dateLabel,el('small',t('仅传随机凭证、日期、事项类别与内地或香港。云端复查公开来源，回站点铃铛查看。到期后保留 30 天，不代发或提交。','Only a random token, date, category and region are shared. Check the bell when you return. Removed 30 days after the date. No sending or filing.')));
  consent.onchange=()=>{schedule.hidden=!consent.checked};
  const add=el('button',t('加密保存到本机','Save encrypted copy'),'deskMain');add.id='vaultSave';
  const msg=el('small','');msg.id='vaultState';msg.setAttribute('role','status');
  root.append(el('b',t('本机案卷与跟进','Device vault & follow-up')),el('small',t('用上方口令保存当前手稿。类别、地区和提醒时间可见。清除浏览器数据会丢失副本，请另下载备份。','Use the passphrase above. Category, region and dates remain visible. Clearing browser data deletes copies. Download a backup.')),theme);
  if(online)root.append(checkbox,schedule);
  root.append(add,msg,list);
  const active=()=>current()&&root.isConnected&&scope===prefix();
  const change=(r,updates)=>{
    const latest=JSON.parse(localStorage.getItem(r.key));if(!latest||latest.at!==r.at)return false;
    localStorage.setItem(r.key,JSON.stringify({...latest,...updates}));return true;
  };
  const fail=()=>{msg.textContent=t('操作未完成，请检查口令、网络或存储空间。','Check the passphrase, connection or storage.')};
  function draw(){
   list.replaceChildren();
   for(const r of entries().filter(x=>x.area===d.jurisdiction&&x.city===(d.city||''))){
    const card=el('details','','deskFold'),body=el('div','','followNews');card.recordKey=r.key;
    const name=el('summary',label(r)+' · '+new Date(r.at).toLocaleTimeString());
    const load=el('button',t('用口令恢复','Unlock'),'vaultLoad'),del=el('button',t('删除副本','Delete copy'),'vaultDelete');
    const actions=el('div','','deskRow');actions.append(load,del);
    card.append(name,body,actions);list.append(card);
    load.onclick=async()=>{
     try{
      if(!pass.value){pass.focus();return}
      const data=await encrypt(pass.value,r.box,true);pass.value='';
      if(active()&&localStorage.getItem(r.key))restore(data);
     }catch{pass.value='';fail()}
    };
    del.onclick=async()=>{
     if(!confirm(t('删除本机副本并取消对应匿名跟进？','Delete this copy and cancel its anonymous follow-up?')))return;
     del.disabled=true;
     try{
      if(r.token&&r.registered)await api({op:'stop',token:r.token});
      localStorage.removeItem(r.key);refreshAlerts();if(active())draw();
     }catch{del.disabled=false;fail()}
    };
    if(!r.token)continue;
    card.ontoggle=async()=>{
     if(!card.open)return;
     body.textContent=t('核对进度…','Checking…');
     try{
      if(!r.registered)throw Error();
      const state=await api({op:'check',token:r.token});
      if(!active()||!card.isConnected||!card.open)return;
      if(state.state==='missing'){body.textContent=t('任务已过期或被取消。本机副本仍可恢复。','Task expired or removed. Your copy remains available.');return}
      if(state.area!==r.area||state.due!==r.due||state.theme!==r.topic)throw Error();
      body.replaceChildren(el('small',state.ran?(state.runBy==='scheduled'?t('后台已整理','Prepared in background'):t('已在回站时补办','Prepared on return'))+' · '+new Date(state.ran).toLocaleString():t('等待跟进日','Scheduled')));
      for(const k of state.actions)if(Object.hasOwn(words(),k))body.append(el('p',words()[k]));
      if(state.lastCheck)body.append(el('small',t('官方来源最近读取','Official feed last read')+' · '+new Date(state.lastCheck).toLocaleString()));
      if(state.feed!=='fresh'||state.state==='partial')body.append(el('small',t('来源未完整更新，请手动核实。','Incomplete source check. Verify manually.')));
      if(state.attempts?.length>1){
       const trail=el('details','');
       trail.append(el('summary',t('最近核查记录','Recent checks')+' · '+state.attempts.length));
       for(const x of state.attempts)trail.append(el('small',new Date(x.at).toLocaleString()+' · '+
         (x.fresh?t('已读取','Read'):t('未取到新快照','No fresh snapshot'))));
       body.append(trail);
      }
      if(state.original?.length){
       body.append(el('small',t('任务执行时的标题','Headlines at execution')));
       refs(body,r.area,state.original);
      }
      const latest=state.news?.filter(x=>!state.original?.some(y=>x.url===y.url&&x.title===y.title&&x.date===y.date));
      if(latest?.length){
       body.append(el('small',t('当前列表的其他线索','Other current leads')));
       refs(body,r.area,latest);
      }else if(!state.original?.length)body.append(el('small',t('暂无相关新标题，不代表政策没有变化。','No matching new headlines. Changes are still possible.')));
      if(state.state==='partial')body.append(el('small',t('提醒保留，下次后台更新后再核对。','Reminder retained. Check again after the next background run.')));
      if(state.state==='checked'&&change(r,{read:true}))refreshAlerts();
     }catch{body.textContent=t('任务状态未确认。请稍后重开或重新保存。','Task unconfirmed. Retry or save again.')}
    };
    const cancel=el('button',t('取消跟进','Stop follow-up'),'vaultStop');
    cancel.onclick=async()=>{
     cancel.disabled=true;
     try{await api({op:'stop',token:r.token});change(r,{token:null,due:null,registered:false});refreshAlerts();if(active())draw()}
     catch{cancel.disabled=false;fail()}
    };
    actions.append(cancel);
   }
  }
  add.onclick=async()=>{
   if(pass.value.length<10){pass.focus();msg.textContent=t('请先设置至少 10 位口令。','Use at least 10 characters.');return}
   const cloud=online&&consent.checked,topic=theme.value,due=cloud?date.value:null;
   if(cloud&&(!due||!date.checkValidity())){date.focus();msg.textContent=t('请核对跟进日期。','Check the follow-up date.');return}
   if(entries().length>=12){msg.textContent=t('本机最多 12 个副本，请先清理。','Limit of 12 copies. Delete an old copy first.');return}
   const data=snapshot();
   if(![data.goal,data.facts,data.notes,data.months].some(x=>x.trim())&&!data.rows.length)return note(t('请先填写办事目标或跟进笔记。','Add a goal or note first.'));
   if(/sk-[a-z0-9_-]{12,}/i.test(JSON.stringify(data))){msg.textContent=t('请先移除密钥。','Remove keys first.');return}
   add.disabled=true;msg.textContent=t('加密中…','Encrypting…');
   try{
    const box=await encrypt(pass.value,data);pass.value='';
    if(!active())return;
    const key=scope+crypto.randomUUID();
    const token=cloud?[...crypto.getRandomValues(new Uint8Array(32))].map(n=>n.toString(16).padStart(2,'0')).join(''):null;
    const r={area:data.region,city:data.city,topic,at:Date.now(),due,token,box};
    localStorage.setItem(key,JSON.stringify(r));
    if(cloud){
     try{
      const result=await api({op:'start',token,due,theme:topic,area:r.area});
      if(!['queued','checked','partial'].includes(result.state)||!change({...r,key},{registered:true}))throw Error();
     }catch{
      api({op:'stop',token}).catch(()=>{});
      change({...r,key},{token:null,due:null});
      msg.textContent=t('本机已保存，云端跟进未确认。','Saved locally. Cloud task unconfirmed.');
      return;
     }
    }
    msg.textContent=cloud?t('已加密保存，跟进可在铃铛查看。','Saved. Check the bell for follow-ups.'):t('已在此浏览器加密保存。','Encrypted on this browser.');
   }catch{fail()}finally{if(active()){add.disabled=false;draw();refreshAlerts()}}
  };
  draw();
 }
 async function clear(){
  const jobs=entries();
  const results=await Promise.allSettled(jobs.map(async r=>{
   localStorage.removeItem(r.key);
   if(r.token)await api({op:'stop',token:r.token});
  }));
  return results.every(x=>x.status==='fulfilled');
 }
 function boot(){
  if(due().length)showToast(t('有到期跟进，请点提醒铃铛查看。','Follow-up due. Open the bell.'));
 }
 return {mount,clear,boot,daily,alerts,due,open};
})();
