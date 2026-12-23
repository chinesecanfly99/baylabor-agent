// Working copies are temporary unless the user explicitly saves an encrypted snapshot.
const studio=(()=>{
 const endpoint='/api/v3/worker/desk/';
 const unpack=x=>Uint8Array.from(atob(x),c=>c.charCodeAt(0));
 const pack=x=>{let out='';for(let i=0;i<x.length;i+=8192)out+=String.fromCharCode(...x.subarray(i,i+8192));return btoa(out)};
 const fold=(label,body,open=false)=>'<details class="deskFold" '+(open?'open':'')+'><summary>'+label+'</summary>'+body+'</details>';
 const option=(id,label,on=false)=>'<label class="deskOpt"><input type="checkbox" id="'+id+'" '+(on?'checked':'')+'><span>'+label+'</span></label>';
 const textArea=(id,label,value,max,rows=3)=>'<label>'+label+'<textarea id="'+id+'" maxlength="'+max+'" rows="'+rows+'" autocomplete="off">'+esc(value||'')+'</textarea></label>';
 const region=d=>({region:d.jurisdiction,city:d.city||''});
 const revision=d=>[d.jurisdiction,d.city,d.dossierVersion,d.messages.length].join(':');
 const stamp=(d,s)=>JSON.stringify([currentLang,revision(d),s.rows.map(x=>[x.name,x.source,x.date,x.purpose,x.excerpt]),s.form?.requests,s.form?.narrative]);
 const post=async(path,payload,signal)=>{
  const res=await workerFetch(endpoint+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal});
  if(!res.ok)throw new Error(String(res.status));return res.json();
 };
 const items=(hk,t)=>({
  ...(hk?{notice:t('通知期','Notice'),severance:t('遣散与长服金','Severance'),offset:t('强积金对冲','MPF offset'),continuous:t('连续性合约','Continuous contract'),maternity:t('产假','Maternity')}:
  {dismissal:t('解除合同','Termination'),relationship:t('劳动关系','Employment status'),social:t('社保','Social insurance'),protected:t('特殊保护','Protection'),noncompete:t('竞业限制','Non-compete')}),
  contract:t('合同条款','Contract'),wages:t('工资','Pay'),overtime:t('加班','Overtime'),bonus:t('奖金','Bonus'),leave:t('休假','Leave')
 });
 const hints={dismissal:/离职|解除|裁员|不用来|解雇|辭退|辞退|terminat|dismiss/i,notice:/解僱|通知|離職|离职|解雇|notice|dismiss/i,severance:/遣散|裁員|裁员|長期服務|长期服务|severance/i,offset:/对冲|抵銷|强积金|強積金|MPF/i,contract:/合同|合约|合約|offer|contract/i,wages:/工资|工資|薪|发少|報酬|pay|wage/i,overtime:/加班|超時|overtime/i,bonus:/奖金|獎金|bonus/i,leave:/年假|休假|leave/i,relationship:/劳动关系|勞動關係/,social:/社保|社會保險/,protected:/孕期|工伤|工傷/,noncompete:/竞业|競業/,continuous:/連續性|连续性/,maternity:/产假|產假/};
 function suggested(a,fields,words){
  const keys=[...(a?.research_topics||[]),a?.knowledge?.topic,...Object.keys(fields).filter(k=>hints[k]?.test(words))];
  if(a?.kind==='departure')keys.push(fields.notice?'notice':'dismissal');
  if(a?.kind==='paycheck')keys.push('wages');
  if(a?.kind==='sign')keys.push('contract');
  return [...new Set(keys.filter(k=>Object.hasOwn(fields,k)))].slice(0,3);
 }
 function paragraphs(r){
  return [r.summary,...r.sections.map(x=>[x.heading,...x.lines].join('\n')),...r.links.map(x=>x.title+'\n'+x.url)].filter(Boolean).join('\n\n');
 }
 function editor(tools,area,reports,edits={}){
  const {d,s,t,note,current,button,save}=tools;
  const version=revision(d);
  const list=reports.map(r=>({title:r.title,body:paragraphs(r)}));
  for(const r of reports.filter(r=>r.resume||r.title.includes('简历'))){
   r.sections.filter((_,i)=>i%2===0).forEach(x=>list.push({title:t('简历','CV')+' · '+x.heading,body:[t('【姓名】    【电话】    【邮箱】','[Name]    [Phone]    [Email]'),x.heading,...x.lines].join('\n\n')}));
  }
  const section=document.createElement('div');area.append(section);
  section.innerHTML=fold(t('预览与编辑副本','Preview and edit a copy'),
   '<label>'+t('选择文书','Choose a document')+'<select id="edSelect">'+list.map((x,i)=>'<option value="'+i+'">'+esc(x.title)+'</option>').join('')+'</select></label>'+
   '<div id="edFields"></div><small>'+t('副本单独导出，编辑不改变原件或核算结果。请自行复核改动。','Edits export separately and do not update calculations. Review changes before use.')+'</small>'+
   '<div class="deskRow">'+button('edWord','Word',true)+button('edPdf','PDF')+button('edRestore',t('还原原文','Restore'))+button('edUndo',t('撤销还原','Undo restore'))+'</div>');
  const files=edits.files??=list.map(x=>({...x}));
  const pick=byId('edSelect'),fields=byId('edFields');
  const copy=document.createElement('button');
  copy.type='button';copy.id='edCopy';copy.textContent=t('复制正文','Copy body');
  copy.onclick=()=>copyPlainText(byId('edText').value);
  pick.closest('label').after(copy);
  const render=()=>{
   edits.index=pick.selectedIndex;const file=files[pick.selectedIndex];
   fields.innerHTML='<label>'+t('标题','Title')+'<input id="edTitle" maxlength="100" autocomplete="off"></label>'+textArea('edText',t('正文','Text'),file.body,15000,9);
   byId('edTitle').value=file.title;
   fields.oninput=e=>{e.stopPropagation();file.title=byId('edTitle').value;file.body=byId('edText').value};
  };
  pick.selectedIndex=edits.index||0;section.oninput=e=>e.stopPropagation();render();
  byId('edUndo').hidden=true;
  const previous=new Map();
  byId('edRestore').onclick=()=>{previous.set(pick.value,files[pick.selectedIndex]);files[pick.selectedIndex]={...list[pick.selectedIndex]};render();byId('edUndo').hidden=false};
  byId('edUndo').onclick=()=>{if(previous.has(pick.value)){files[pick.selectedIndex]=previous.get(pick.value);previous.delete(pick.value);render()}byId('edUndo').hidden=true};
  pick.onchange=()=>{render();byId('edUndo').hidden=!previous.has(pick.value)};
  for(const [id,format] of [['edWord','docx'],['edPdf','pdf']]){
   byId(id).onclick=async e=>{
    const {title,body}=files[pick.selectedIndex],b=e.currentTarget;
    if(!title.trim()||!body.trim()||body.length>15000||title.length>100)return note(t('请核对标题与正文长度。','Check the title and text length.'));
    b.disabled=true;
    try{
     const out=await post('edition',{...region(d),lang:currentLang,title,content:body},AbortSignal.timeout(15000));
     if(current()&&section.isConnected&&version===revision(d))save(new Blob([unpack(out[format])]),'BayLabor-edit.'+format);
    }catch{note(t('导出未完成，请检查文字后重试。','Check the document and retry.'))}
    finally{b.disabled=false}
   };
  }
 }
 // Local encrypted handoff. Only declared editable fields and evidence metadata may travel.
 async function seal(pass,input,restore=false){
  const enc=new TextEncoder(),subtle=crypto.subtle;
  const salt=restore?unpack(input.salt):crypto.getRandomValues(new Uint8Array(16));
  const iv=restore?unpack(input.iv):crypto.getRandomValues(new Uint8Array(12));
  if(salt.length!==16||iv.length!==12||pass.length<10)throw Error('invalid');
  const base=await subtle.importKey('raw',enc.encode(pass),'PBKDF2',false,['deriveKey']);
  const key=await subtle.deriveKey({name:'PBKDF2',salt,iterations:600000,hash:'SHA-256'},base,{name:'AES-GCM',length:256},false,[restore?'decrypt':'encrypt']);
  const params={name:'AES-GCM',iv,additionalData:enc.encode('BayLabor-Work-v1')};
  if(restore)return JSON.parse(new TextDecoder().decode(await subtle.decrypt(params,key,unpack(input.data))));
  return {salt:pack(salt),iv:pack(iv),data:pack(new Uint8Array(await subtle.encrypt(params,key,enc.encode(JSON.stringify(input)))))};
 }
 const metadata=rows=>rows.map(({name,date,source,purpose})=>({name,date,source,purpose}));
 // Kept only with the password-protected snapshot. Never transmit these identifiers.
 const markKeys=['facts','wages','evidence','reply','topics','request','sources'];
 async function reviewMarks(input,record){
  const content=[[input.goal,input.facts],[input.wages,input.standard,input.proposal],input.evidence||[],input.replies||null,
    [input.event_date,[...input.topics].sort()],[input.requests,input.narrative],[record.policy?.version||'',record.policy?.links||[]]];
  if(!globalThis.crypto?.subtle)return {};
  const pairs=await Promise.all(content.map(async(v,i)=>{
   const bytes=new TextEncoder().encode(JSON.stringify(v));
   return [markKeys[i],pack(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)))];
  }));
  return Object.fromEntries(pairs);
 }
 function compareRun(now,previous,t){
  if(!previous)return '';
  const labels=[t('目标或事实','Goal or facts'),t('工资或报价','Pay or proposal'),t('证据目录或摘录','Evidence or extracts'),
    t('回信','Reply'),t('争议主题或日期','Topics or event date'),t('申请材料','Application'),t('依据版本','Source version')];
  const changed=markKeys.flatMap((k,i)=>previous.marks[k]&&now.marks[k]&&previous.marks[k]!==now.marks[k]?[labels[i]]:[]);
  if(!changed.length)return '';
  return '<p id="pjChanges" role="status">'+t('与上次相比有变化','Changed since last check')+' · '+esc(changed.join(' / '))+
    '</p><small>'+t('请按本次材料重新核实，原有结论不自动沿用。','Recheck the current evidence. Earlier conclusions do not carry over.')+'</small>';
 }
 function handoff(tools,w,r){
  const {t,d,save,button}=tools,host=byId('pjReferral'),region=d.jurisdiction;
  const names=items(region==='HK',t);
  const topics=r.branches.map(x=>x.topic).filter(x=>Object.hasOwn(names,x));
  const limits={signature:t('签署前核查','Before signing'),partial:t('步骤未完成','Incomplete step'),excess:t('多付与少付','Shortfalls and overpayments'),
   currency:t('不同币种','Different currencies'),conflict:t('事实冲突','Conflicting records'),source:t('来源待核','Sources'),version:t('适用日期','Applicable date'),
   evidence:t('材料缺口','Evidence gaps'),clarify:t('待澄清','Clarifications'),manual:t('原件核对','Originals')};
  const risks=(r.assurance?.flags||[]).filter(x=>Object.hasOwn(limits,x));
  const label=(v,bank)=>v.map(k=>bank[k]).join(' · ');
  const location=code=>code==='HK'?t('香港','Hong Kong'):t('内地','Mainland China');
  const lines=()=>[t('专业复核交接单','Review request'),location(region),label(topics,names),label(flags(),limits),
   t('请协助确认材料缺口和下一步。仅作初步分流。','Please check evidence gaps and next steps. Initial triage only.')].filter(Boolean);
  const valid=()=>host.isConnected&&tools.current()&&w.result===r&&!w.dirty&&w.fingerprint===stamp(d,tools.s);
  const flags=()=>byId('pjRisks').checked?risks:[];
  host.innerHTML=option('pjRisks',t('同时列出待核类别','Include review categories'))+
   '<div class="deskBox" id="pjPreview" aria-live="polite"></div><small>'+t('仅含地区与所选类别，不含个人原文、金额或附件。下载不会发送。','Region and selected categories only. No personal text, amounts or attachments. Downloading sends nothing.')+'</small>'+
   '<div class="deskRow">'+button('pjLocal',t('下载交接单','Download request'))+
   (tools.pilot()?button('pjPortal',t('查看机构与进度','Partners and progress')):'')+'</div><div id="pjQueue"></div><small role="status" id="pjOutcome"></small>';
  const queue=byId('pjQueue'),out=byId('pjOutcome');
  function preview(){
   byId('pjPreview').replaceChildren(...lines().map(s=>{const p=document.createElement('p');p.textContent=s;return p}));
   queue.replaceChildren();out.textContent='';
  }
  byId('pjRisks').onchange=preview;preview();
  byId('pjLocal').onclick=()=>{if(valid())save(new Blob(['\uFEFF',lines().join('\n')],{type:'text/plain;charset=utf-8'}),'BayLabor-review.txt')};
  if(!byId('pjPortal'))return;
  const actions={withdraw:t('撤回','Withdraw'),accept:t('受理','Accept'),originals:t('退回补原件','Request originals'),dates:t('退回核对日期','Clarify dates'),
   assistance:t('建议专业咨询','Seek professional advice'),talk:t('建议书面沟通','Ask in writing'),sent:t('已提交分流','Shared for triage'),
   accepted:t('待独立复核','Awaiting independent review'),reviewed:t('已复核分流','Triage reviewed'),returned:t('待补资料','Clarification requested')};
  const make=(tag,value,parent=queue)=>{const el=document.createElement(tag);el.textContent=value;parent.append(el);return el};
  let busy=false;
  async function update(command){
   if(!valid()||busy)return;
   busy=true;out.textContent=t('处理中…','Working…');queue.replaceChildren();
   byId('pjRisks').disabled=true;
   async function api(body){
    const res=await workerFetch(endpoint+'pilot',{method:'POST',headers:{'Content-Type':'application/json','X-BayLabor-Pilot':'1'},body:JSON.stringify(body),signal:AbortSignal.timeout(8000)});
    if(!res.ok)throw Error(String(res.status));
    return res.json();
   }
   try{
    if(command){
     const result=await api(command);
     if(!valid())return;
     if(command.op==='stats'){out.textContent=command.org+' · '+t('近30天各操作次数','Events over 30 days')+' · '+Object.entries(result.events).map(([k,n])=>({send:actions.sent,accept:actions.accept,return:actions.returned,approve:actions.reviewed,withdraw:actions.withdraw}[k]+' '+n)).join(' / ')}
    }
    const v=await api({op:'overview',region});
    if(!valid())return;
    if(command?.op!=='stats')out.textContent=command?t('进度已更新','Progress updated'):'';
    if(v.recipients.length&&(topics.length||flags().length)){
     const chooser=make('select','');chooser.setAttribute('aria-label',t('接收机构','Recipient'));
     make('option',t('选择接收机构','Choose recipient'),chooser).value='';
     v.recipients.forEach(org=>make('option',org,chooser));
     make('small',t('本站按账号代号保存，机构仅看到分类与单号。交接记录保留30天，可撤回，审计保留90天。不会自动提交申请。','The site links an account code. The recipient sees only categories and ticket details. Withdraw within 30 days. Audit lasts 90 days. No application is filed.'));
     const confirm=make('button',t('同意向所选机构分享以上分类','Share these categories with the selected recipient'));
     confirm.disabled=true;
     chooser.onchange=()=>{confirm.disabled=!chooser.value};
     confirm.onclick=()=>{if(chooser.value)update({op:'send',org:chooser.value,id:crypto.randomUUID().replaceAll('-',''),consent:true,region,topics,flags:flags()})};
    }
    make('small',t('仅显示当前地区的交接进度','Only this region is shown'));
    for(const x of v.queue.filter(x=>x.region===region)){
     const row=make('div','');row.className='deskBox';
     make('b',x.org+' · '+actions[x.state]+' · '+x.id.slice(0,8),row);
     make('p',[label(x.topics,names),label(x.flags,limits),actions[x.decision]].filter(Boolean).join(' / '),row);
     const run=(op,decision='')=>{make('button',actions[decision||op],row).onclick=()=>update({op,org:x.org,id:x.id,revision:x.revision,decision})};
     if(x.access==='owner')run('withdraw');
     if(x.access==='intake')run('accept');
     if(x.access==='review'){run('return','dates');run('return','originals');run('approve','assistance');run('approve','talk')}
    }
    for(const org of v.audits)make('button',org+' · '+t('试点统计','Pilot counts')).onclick=()=>update({op:'stats',org});
    const info=make('details','');make('summary',t('机构人员登记代号','Staff enrolment code'),info);
    make('p',v.member,info).style.overflowWrap='anywhere';
   }catch(err){
    if(valid())out.textContent=err.message==='401'?t('请先登录','Sign in first'):t('未确认结果，请先刷新进度，勿重复提交。','Unconfirmed. Refresh progress before resubmitting.');
   }finally{busy=false;if(valid())byId('pjRisks').disabled=false}
  }
  byId('pjPortal').onclick=()=>update();
 }
 function progress(b){return b.failed?'retry':!b.audit.rules?'text':'scope'}
 function progressName(key,t){
  return {retry:t('需重查来源','Retry sources'),text:t('待查原文','Check original text'),scope:t('待确认适用条件','Confirm applicability')}[key]||'';
 }
 function workstreams(r,t,fields,w){
  const prior=w.reviewLog.at(-2);
  const lines=r.branches.map(b=>{
   const was=prior?.states?.[prior.topics.indexOf(b.topic)];
   const state=(was&&was!==progress(b)?progressName(was,t)+' → ':'')+progressName(progress(b),t);
   return '<div class="pjEntry"><b>'+esc(fields[b.topic]||b.topic)+'</b><span>'+state+'</span></div>';
  });
  return lines.length?fold(t('分项进度','Review by topic')+' · '+lines.length,lines.join('')):'';
 }
 function readLog(rows=[]){
  if(!Array.isArray(rows)||rows.length>6)throw Error();
  return rows.map(({date,open,indexed,excerpts,months,reply,marks={},topics=[],states=[]})=>{
   if(typeof date!=='string'||!/^20\d\d-\d\d-\d\d$/.test(date)||new Date(date+'T00:00:00Z').toISOString().slice(0,10)!==date||
      ![open,indexed,excerpts,months].every(x=>Number.isInteger(x)&&x>=0)||
      open>10000||indexed>50||excerpts>indexed||months>36||typeof reply!=='boolean')throw Error();
   if(!marks||Array.isArray(marks)||typeof marks!=='object'||Object.entries(marks).some(([k,x])=>!markKeys.includes(k)||typeof x!=='string'||!/^[a-zA-Z0-9+/]{43}=$/.test(x)))throw Error();
   if(!Array.isArray(topics)||topics.length>3||topics.some(x=>typeof x!=='string'||!/^[a-z_]{1,30}$/.test(x)))throw Error();
   if(!Array.isArray(states)||states.length&&states.length!==topics.length||states.some(x=>!['retry','text','scope'].includes(x)))throw Error();
   return {date,open,indexed,excerpts,months,reply,marks,topics,states};
  });
 }
 function lastScope(item,t){
  return esc(item.date)+' · '+t('待澄清 ','Open ')+item.open+' · '+t('摘录 ','Extracts ')+item.excerpts+'/'+item.indexed+' · '+t('工资月 ','Pay months ')+item.months;
 }
 function restoreNote(w,t){
  const last=w.reviewLog.at(-1);
  if(!last)return '';
  const names=items(true,t),other=items(false,t);
  const topics=last.topics.map((k,i)=>[Object.hasOwn(names,k)?names[k]:Object.hasOwn(other,k)?other[k]:'',progressName(last.states[i],t)].filter(Boolean).join(' · ')).filter(Boolean);
  return (topics.length?'<p>'+t('上次主题','Prior topics')+' · '+esc(topics.join(' / '))+'</p>':'')+'<p>'+t('上次核对','Last check')+' · '+lastScope(last,t)+'</p><small>'+t('原文和回信不随档保存。请按需重新提供，旧问题不会自动视为已解决。','Reattach relevant files and replies. Earlier questions remain unverified.')+'</small>';
 }
 function caseSummary(r,w,t){
  const rec=r.record;
  if(!rec)return '';
  const prior=w.reviewLog.slice(0,-1),now=w.reviewLog.at(-1);
  const less=prior.some(x=>x.excerpts>now.excerpts||x.indexed>now.indexed||x.months>now.months||(x.reply&&!now.reply));
  const alert=less?'<p role="status" class="pjScopeWarning">'+t('本轮未覆盖此前的全部资料。未重查的问题仍待核实。','This run covers fewer inputs. Earlier issues still need checking.')+'</p>':'';
  const details='<small>'+lastScope(now,t)+'</small>'+
   (rec.entries.length?'<p>'+t('行号对应摘录，金额按手填表计算。','Line numbers refer to extracts. Only worksheet figures enter calculations.')+'</p>'+
    rec.entries.map(x=>'<div class="pjEntry"><b>#'+x.file+' L'+x.line+' · '+esc(x.name)+'</b><span>'+esc([x.period,x.quote].filter(Boolean).join(' · '))+'</span><small>'+esc(x.label)+(x.worksheet?' · '+t('表内 ','Input ')+esc(x.currency+' '+x.worksheet):'')+'</small></div>').join(''):
    rec.excerpts?'<p>'+t('未定位可比对的工资金额，请查原件。','No pay figures identified. Check originals.')+'</p>':'')+
   (rec.omitted?'<p>'+t('另有 ','Omitted ')+rec.omitted+t(' 条，请分批核对。',' entries. Review in smaller batches.')+'</p>':'')+
   (prior.length?'<p>'+t('此前核对 · 只记录范围，不代表已办结','Earlier scope · completion not inferred')+'</p>'+prior.slice().reverse().map(x=>'<small>'+lastScope(x,t)+'</small>').join(''):'');
  return '<section class="pjTrail">'+alert+compareRun(now,prior.at(-1),t)+fold(esc(rec.next)+' · '+t('核对记录','Review trail'),details)+'</section>';
 }
 function checkpoint(tools,w,fields,recent){
  const {s,d,t,save,note,current,select}=tools;
  const password=byId('pjPass');
  const snapshot=()=>({...region(d),goal:w.goal,facts:w.facts,months:w.months,topics:w.topics,rows:metadata(s.rows),notes:w.notes,eventDate:w.eventDate||'',reviewLog:readLog(w.reviewLog)});
  byId('pjSave').onclick=async()=>{
   if(password.value.length<10)return note(t('请输入至少 10 位的独立口令。','Use a separate passphrase of at least 10 characters.'));
   const data=snapshot();
   try{
    const out=await seal(password.value,data);password.value='';
    if(current())save(new Blob([JSON.stringify(out)]),'BayLabor-work.bay');
   }catch{note(t('无法加密，请检查浏览器。','Encryption unavailable in this browser.'))}
  };
  byId('pjLoad').onchange=async e=>{
   const file=e.target.files[0];if(!file)return;e.target.value='';
   try{
    if(file.size>300000)throw Error();
    const data=await seal(password.value,JSON.parse(await file.text()),true);password.value='';
    restore(data);
   }catch{note(t('口令或存档无效，未导入。','Invalid passphrase or file. Nothing imported.'))}
  };
  function restore(data){
    if(!current())return;
    if(data.region!==d.jurisdiction||data.city!==(d.city||''))return note(t('地区不一致，请在相同工作地的新对话里打开。','Open in a new chat for the same work region.'));
    const read=(v,max)=>{if(typeof v!=='string'||v.length>max)throw Error();return v};
    if(!Array.isArray(data.rows)||data.rows.length>50||!Array.isArray(data.topics)||data.topics.length>3||!data.topics.every(k=>typeof k==='string'&&Object.hasOwn(fields,k)))throw Error();
    const rows=data.rows.map(x=>({name:read(x.name,240),date:read(x.date,32),purpose:read(x.purpose,220),source:read(x.source,120),basis:t('仅目录','Index only'),excerpt:''}));
    const eventDate=read(data.eventDate??'',10);
    if(eventDate&&(!/^20\d\d-\d\d-\d\d$/.test(eventDate)||new Date(eventDate+'T00:00:00Z').toISOString().slice(0,10)!==eventDate))throw Error();
    const state={eventDate,goal:read(data.goal,300),facts:read(data.facts,2500),notes:read(data.notes,1500),months:read(data.months,2500),topics:data.topics,stamp:revision(d),reviewLog:readLog(data.reviewLog),restored:true};
    if(w.eventDate||w.reviewLog.length||recent.length||s.rows.length||s.form?.requests||s.inputs?.rows||w.goal||w.facts||w.months||w.notes||w.result||w.incoming||w.prior)return note(t('请新建空白对话再导入，避免覆盖或混合材料。','Use an empty new chat to avoid mixing files.'));
    s.rows=rows;s.work=state;select('project');
  }
  const topic=w.months?'pay':w.topics.includes('dismissal')||w.topics.includes('severance')?'exit':
    /offer|招聘/i.test(w.goal)?'offer':w.topics.includes('wages')?'pay':'contract';
  continuity.mount(tools,snapshot,seal,restore,topic);
  if(onEdgeSite){
   const backup=document.createElement('button');backup.type='button';backup.id='pjCloud';
   backup.textContent=t('云端加密备份与恢复','Encrypted cloud backups');
   backup.onclick=()=>{password.value='';window.workspaceCloud({snapshot,current,restore})};
   byId('pjSave').parentElement.append(backup);
  }
 }
 function correspondence(tools,w,review){
  const {s,t,select,button}=tools,area=byId('pjCorrespondence'),rows=review.correspondence;
  if(!area||!rows?.length)return;
  const dateRows=rows.filter(x=>x.day);
  const detail=x=>'<div class="pjSource"><b>'+esc(x.title)+'</b><p>'+esc(x.note)+'</p>'+
   (x.old?'<small>'+t('前信','Previous')+' · '+esc(x.old)+'</small>':'')+'<small>'+t('本次','Latest')+' · '+esc(x.source)+'</small></div>';
  area.innerHTML='<div class="pjFocus"><small>'+t('回信核对','Reply review')+' · '+rows.length+'</small><b>'+esc(rows[0].title)+'</b><p>'+esc(rows[0].note)+'</p></div>'+
   fold(t('查看原话与变化','Quotes and changes'),rows.map(detail).join(''))+
   fold(t('查看回复草稿','Preview reply'),'<p class="pjLetter">'+esc(review.outgoing)+'</p>'+button('pjHRMail',t('带入邮件草稿','Use in email draft')))+
   (dateRows.length?fold(t('选择跟进日期','Choose follow-up date'),'<small>'+t('请核对原件。只下载日期提醒，不会同步日历。','Verify the original. Downloads a date-only reminder without syncing.')+'</small>'+
    dateRows.map((x,i)=>'<div class="deskRow"><label>'+esc(x.title)+'<input type="date" id="pjDay'+i+'" value="'+esc(x.day)+'"></label>'+button('pjCal'+i,t('下载提醒','Download ICS'))+'</div>').join('')):'');
  dateRows.forEach((x,i)=>byId('pjCal'+i).onclick=e=>{
   const day=byId('pjDay'+i).value;
   if(!day)return tools.note(t('请选日期。','Choose a date.'));
   connections.calendar(day,'hr',e.currentTarget);
  });
  byId('pjHRMail').onclick=()=>{
   const m=s.mail;
   if((m.body||m.file||m.subject||m.to)&&!confirm(t('替换邮件草稿，并清空原收件人和附件？','Replace the draft and clear the previous recipient and attachment?')))return;
   Object.assign(m,{body:review.outgoing,subject:t('关于回信中相关安排的书面核对','Follow-up on your proposed arrangements'),to:'',file:null,job:false,forJob:false});
   select('mail');
  };
 }
 function decisions(tools,w){
  const {t,select}=tools,area=byId('pjAnswers');
  if(!area)return;
  area.replaceChildren();
  if(!w.answers?.length)return;
  const h=document.createElement('small');
  h.textContent=t('本次补充 · 更改材料后重新匹配','Your notes · rechecked against current evidence');
  area.append(h);
  for(const a of w.answers){
   const btn=document.createElement('button');
   btn.textContent=a.label+' ×';btn.title=t('撤回这条说明','Remove this note')+' · '+a.detail;
   btn.setAttribute('aria-label',btn.title);
   btn.onclick=()=>{w.answers=w.answers.filter(x=>x.id!==a.id);w.dirty=true;select('project')};
   area.append(btn);
  }
 }
 function sourceBrowser(tools,w,r,fields,names){
  const host=byId('pjSources');
  if(!host)return;
  const {t,d,current,save,button}=tools;
  const kind=y=>['law','guide'].includes(y.kind)?'rules':['case','example','award'].includes(y.kind)?'examples':'other';
  const matched=y=>y.state==='match';
  const missing=y=>['unchecked','unavailable'].includes(y.state);
  const recency=y=>(y.at||'').replace(/^\d{4}-/,'').replace(' UTC+8','');
  let index=0,filter='all',busy=false;
  const valid=()=>host.isConnected&&current()&&w.result===r&&!w.dirty&&w.fingerprint===stamp(d,tools.s);
  const grouped=b=>{
   const fresh=b.reread?.rows||[];
   const rows=b.rows.map(y=>{
    const row=fresh.find(x=>x.id===y.id&&x.url===y.url);
    return row?{...y,...row,rechecked:true}:y;
   }).sort((a,b)=>Number(missing(b))-Number(missing(a)));
   return {all:rows,rules:rows.filter(y=>kind(y)==='rules'),examples:rows.filter(y=>kind(y)==='examples'),other:rows.filter(y=>kind(y)==='other')};
  };
  const count=rows=>rows.filter(matched).length;
  const tone=b=>{
   const g=grouped(b);
   return !b.online?'local':g.all.some(missing)||!count(g.rules)?'warn':'ok';
  };
  const render=(message='')=>{
   const branch=r.branches[index],g=grouped(branch),on=branch.online;
   const absent=g.rules.filter(missing),retry=absent.filter(y=>y.id).slice(0,5);
   const problematic=r.branches.some(b=>tone(b)==='warn');
   const topicButtons=r.branches.map((x,i)=>{
    const groups=grouped(x),nr=groups.rules.filter(missing).length;
    const line=!x.online?t('仅本地索引','Index only'):
     (nr?t('未核法规 ','Missing ')+nr:t('法规 ','Rules ')+count(groups.rules))+
     t(' · 案例 ',' · Cases ')+count(groups.examples);
    return '<button type="button" data-topic="'+i+'" aria-pressed="'+(index===i)+'"><b>'+esc(fields[x.topic])+'</b><i class="'+tone(x)+'"></i><small>'+esc(line)+'</small></button>';
   }).join('');
   const labels={all:t('全部','All'),rules:t('法规与指引','Rules'),examples:t('参考案例','Cases'),other:t('其他','Other')};
   const detailTitle={rules:t('法规与指引（优先核对）','Laws and guidance'),examples:t('参考案例（仅作线索）','Cases for reference'),other:t('其他线索','Other leads')};
   const statuses={match:t('正文命中','Text match'),unchecked:t('未命中 · 请核原文','No match'),unavailable:t('未读到 · 请点原文','Not read · open link'),library:t('仅本地索引','Index only'),title:t('仅标题','Headline only')};
   const row=y=>{
    const note=y.excerpt||(y.state==='unavailable'?t('未取得正文，建议打开原站核实。','Open the original page to verify.'):y.state==='unchecked'?t('未定位到对应原文，请手动核对。','Check the original for relevant text.'):'');
    return '<a class="pjRef" href="'+esc(y.url)+'" target="_blank" rel="noreferrer noopener">'+
      '<div class="pjBar"><span class="pjPill '+(matched(y)?'ok':missing(y)?'bad':'local')+'">'+esc(statuses[y.state]||'')+'</span><small>'+esc(recency(y))+
      (y.rechecked?t(' · 重读',' · rechecked'):y.via?t(' · 补查',' · alternate'):branch.cached?t(' · 含缓存',' · cached'):'')+'</small></div>'+
      '<b>'+esc(y.title)+'<span aria-hidden="true"> ↗</span></b>'+(note?'<small>'+esc(note)+'</small>':'')+'</a>';
   };
   const filters=Object.keys(g).filter(k=>k!=='other'||g.other.length).map(k=>'<button type="button" data-filter="'+k+'" aria-pressed="'+(filter===k)+'">'+labels[k]+' '+g[k].length+'</button>').join('');
   const sections=['rules','examples','other'].filter(k=>g[k].length&&(filter==='all'||filter===k)).map(k=>
    '<div class="pjBar"><b>'+detailTitle[k]+'</b><small class="'+(g[k].some(missing)?'warn':'')+'">'+(on?count(g[k])+'/'+g[k].length+t(' 正文命中',' matched'):labels.all+' '+g[k].length)+'</small></div>'+
    '<div class="pjList">'+g[k].map(row).join('')+'</div>').join('');
   const warn=!count(g.rules)||absent.length;
   const lead=!on?t('本次只查索引，可打开原文核对。','Local index only. Verify the originals.'):
    !count(g.rules)?(count(g.examples)?t('案例只能提供线索，请先补查法规或指引','Verify rules before relying on cases.'):t('暂未读到相关法规或指引','Rules not confirmed')):
    absent.length?t('仍有法规或指引需要手动核对','Some rule pages still need review'):
    t('已定位相关正文，请核对适用日期与条件','Check dates and applicability.');
   const why=absent.length?absent.length+t(' 个法规或指引页面未能核实，已排在前面。',' rule pages need review and are listed first.'):
    (on&&!count(g.examples)?t('未找到匹配案例，不能据此判断结果。','No matching case. No outcome implied.'):'');
   const buttons=(on&&retry.length&&connections.mode()!=='off'?button('pjRetry',t('重新读取未核法规','Recheck rules')+' ('+retry.length+')'):'')+
     (absent.length?button('pjRules',t('仅看法规','Show rules')):'');
   const attempt=branch.reread;
   const via={slow:t('原站较慢','Slow response'),unmatched:t('未命中','No match'),unavailable:t('原站未读到','Page unavailable')};
   const timeline=[...branch.rows,...(attempt?.rows||[])].map(y=>'<p>'+esc(y.title)+'<small>'+esc([y.at,statuses[y.state],via[y.via]].filter(Boolean).join(' · '))+'</small></p>').join('');
   host.innerHTML='<div class="pjBar"><div><b>'+t('依据核查','Sources')+'</b> '+r.branches.length+t(' 个主题',' topics')+'</div><span class="pjPill '+(!on?'local':problematic?'warn':'ok')+'">'+
    (!on?t('本地索引','Index'):problematic?t('部分待核','Partial'):t('正文已定位','Text found'))+'</span></div>'+
    '<div class="pjSubjects">'+topicButtons+'</div>'+
    '<div class="pjCallout '+(on&&warn?'warn':'')+'">'+glyph(on&&warn?'warn':'info')+'<div><b>'+lead+'</b>'+(why?'<small>'+why+'</small>':'')+'</div>'+
    (buttons?'<div class="deskRow">'+buttons+'</div>':'')+'</div>'+
    (attempt?'<div class="pjReread"><small>'+t('已重读，原文件包不变。','Rechecked. Original ZIP unchanged.')+'</small>'+(attempt.pdf?button('pjSupplement',t('下载本次补查单','Latest recheck PDF')):'')+'</div>':'')+
    '<small role="status">'+esc(message)+'</small><div class="pjFilters">'+filters+'</div>'+
    (sections||'<p class="pjEmpty">'+t('本组暂无来源。','No sources in this group.')+'</p>')+
    fold(t('抓取与访问记录','Lookup history')+' · '+names[branch.state],'<small>'+branch.ms+' ms · '+t('时间采用 UTC+8，命中关键词不代表适用。','Times use UTC+8. Matches do not imply applicability.')+'</small>'+timeline);
   const setFilter=k=>{filter=k;render();host.querySelector('[data-filter="'+k+'"]').focus({preventScroll:true})};
   host.querySelectorAll('[data-topic]').forEach(b=>b.onclick=()=>{index=Number(b.dataset.topic);filter='all';render();host.querySelector('[data-topic="'+index+'"]').focus({preventScroll:true})});
   host.querySelectorAll('[data-filter]').forEach(b=>b.onclick=()=>setFilter(b.dataset.filter));
   if(byId('pjRules'))byId('pjRules').onclick=()=>setFilter('rules');
   if(byId('pjSupplement'))byId('pjSupplement').onclick=()=>save(new Blob([unpack(attempt.pdf)],{type:'application/pdf'}),fields[branch.topic]+'-补查单.pdf');
   if(byId('pjRetry')){
    const refresh=byId('pjRetry');
    refresh.disabled=busy;
    refresh.onclick=async()=>{
     if(busy||!valid()||connections.mode()==='off')return;
     busy=true;refresh.disabled=true;refresh.textContent=t('读取中…','Checking…');
     const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),6500),close=()=>ctrl.abort();
     const modal=byId('taskDesk');modal.addEventListener('close',close,{once:true});
     let msg='';
     try{
      const res=await post('recheck',{...region(d),lang:currentLang,topic:branch.topic,ids:retry.map(y=>y.id)},ctrl.signal);
      if(!valid()||ctrl.signal.aborted)return;
      const previous=(branch.reread?.rows||[]).filter(x=>!res.rows.some(y=>y.id===x.id));
      branch.reread={rows:[...previous,...res.rows],pdf:res.pdf};
      msg=t('本次重读命中 ','Recheck matches ')+count(res.rows)+'/'+res.rows.length;
     }catch(e){msg=e.message==='429'?t('刚刚查过，请稍候再试。','Please wait before retrying.'):t('重读未完成，原结果已保留。','Recheck incomplete. Original results retained.')}
     finally{
      clearTimeout(timer);modal.removeEventListener('close',close);busy=false;
      if(valid())render(r.branches[index]===branch?msg:'');
     }
    };
   }
  };
  render();
 }
 const glyph=key=>'<svg class="pjGlyph" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+({
  check:'<path d="m4 12 5 5L20 6"/>',info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-9v.5"/>',
  warn:'<path d="M10.3 4.3a2 2 0 0 1 3.4 0l8 14A1.8 1.8 0 0 1 20 21H4a1.8 1.8 0 0 1-1.7-2.7zM12 10v4m0 3v.3"/>',
  down:'<path d="M12 3v12m-5-5 5 5 5-5M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4"/>',
  pin:'<path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.7"/>'
 })[key]+'</svg>';
 function topResult(r,fields,months,t,caption){
  const hasReply=!!r.followup?.correspondence;
  const title=caption?caption:hasReply?t('HR 回信核对','HR reply review'):r.branches.map(x=>fields[x.topic]).join(' · ')||t('材料核对','Case review');
  // Present the exact two amounts independently verified by the server.
  const pay=r.reports?.find(x=>x.sheets?.['月度工资']);
  const amounts=pay?.amounts;
  const sums=amounts?['',...amounts]:months?.match(/^同口径差额 (CNY|HKD) (-?[\d,]+\.\d{2}) · 加班参考 (-?[\d,]+\.\d{2})（/);
  const noHours=sums&&r.reports.find(x=>x.sheets?.['月度工资'])?.sheets['月度工资'].slice(1).every(row=>row.slice(6,9).every(n=>n===0));
  const value=(name,amount,unit='')=>'<div><small>'+name+'</small><strong>'+(unit?'<span>'+unit+'</span>':'')+esc(amount)+'</strong></div>';
  return '<div class="pjSummary"><div class="pjBar"><span>'+((sums&&!caption)?t('测算结果 · ','Review · '):'')+esc(title)+'</span><span class="pjOk">'+glyph('check')+
   (caption?t('已生成','Prepared'):sums?t('金额已复算','Math checked'):t('材料已整理','Files prepared'))+'</span></div>'+
   (sums?'<div class="pjNumbers">'+value(t('同口径差额','Pay gap'),sums[2],sums[1])+value(t('加班参考','Overtime'),sums[3])+'</div>'+
    '<div class="pjHint">'+glyph('info')+(pay?.excess&&pay.excess!=='0.00'?t('另有高于应付的款项 ','Above expected ')+esc(sums[1]+' '+pay.excess)+t('，未冲抵其他月份。',' kept separate. '):'')+(noHours?t('未填加班时数。两项独立列示。','Hours not entered. Amounts shown separately.'):t('两项独立列示，避免重复相加','Amounts shown separately to avoid double counting.'))+'</div>':
    '<h3>'+esc(months|| (hasReply?r.followup.correspondence[0].title:t('办事材料已备好','Your files are ready')))+'</h3>')+'</div>';
 }
 function sourceBanner(r,t,button){
  if(!r.branches.length)return '';
  const local=r.branches.every(x=>!x.online);
  const incomplete=r.branches.some(x=>x.failed||['none','example'].includes(x.audit?.level)||x.rows.some(y=>['unavailable','unchecked'].includes(y.state)));
  const canRetry=local&&byId('pjOnline')&&connections.mode()!=='off';
  const heading=local?t('本次仅查本地索引','Local index only'):incomplete?t('部分依据仍待核实','Some sources need review'):t('已检索官网','Official sources checked');
  const note=local?(canRetry?t('可查看原文，或确认后联网核查','View the originals or confirm an online check.'):t('联网已关，仍可看来源链接','Online checks off. Source links available.')):
    t('请核对适用日期和条文原文','Check the original and effective dates.');
  return '<div class="pjNotice'+(local||incomplete?'':' pjReady')+'"><div><b>'+heading+'</b><small>'+note+'</small></div>'+
   button('pjInspect',canRetry?t('联网重查','Check online'):t('看依据','Sources'))+'</div>';
 }
 function bindTabs(node){
  const page=node.closest('.deskPage');
  const tabs=[...node.querySelectorAll('[role=tab]')];
  const activate=(tab,focus=true)=>{
   tabs.forEach(b=>{
    const on=b===tab;b.setAttribute('aria-selected',String(on));b.tabIndex=on?0:-1;
    byId(b.getAttribute('aria-controls')).hidden=!on;
   });
   if(focus){
    tab.focus({preventScroll:true});
    page.scrollTop=0;
   }
  };
  tabs.forEach((b,i)=>{
   b.onclick=()=>activate(b);
   b.onkeydown=e=>{
    const k=({ArrowRight:i+1,ArrowLeft:i-1,Home:0,End:tabs.length-1})[e.key];
    if(typeof k==='number'){e.preventDefault();activate(tabs[(k+tabs.length)%tabs.length])}
   };
  });
  activate(tabs[0],false);
  if([...node.querySelectorAll('.pjNumbers strong')].some(n=>n.textContent.length>14))node.querySelector('.pjNumbers')?.classList.add('long');
  return ()=>activate(tabs[1]);
 }
 function segments(prefix,tabs,t){
  const bar='<div id="pjTabs" role="tablist" aria-label="'+t('核查结果','Results')+'">'+tabs.map(([key,label,count])=>'<button type="button" id="'+prefix+'Tab'+key+'" role="tab" aria-controls="'+prefix+'Panel'+key+'">'+label+'<span>'+count+'</span></button>').join('')+'</div>';
  const panel=(i,content)=>'<div id="'+prefix+'Panel'+tabs[i][0]+'" role="tabpanel" aria-labelledby="'+prefix+'Tab'+tabs[i][0]+'" tabindex="0"'+(i?' hidden':'')+'>'+content+'</div>';
  return {bar,panel};
 }
 function wireResults(tools,w,r){
  const {t,button,node,d}=tools,modal=byId('taskDesk'),page=node.closest('.deskPage');
  const actions=document.createElement('div');
  actions.innerHTML=button('pjZip',glyph('down')+t('整包下载','Download ZIP')+'<span> ('+r.files.length+t('个文件)',' files)')+'</span>',true)+
    button('pjNext',r.followup?.correspondence?t('下一封回信','Next reply'):t('下一步','Next step'));
  const buttons=[...actions.children];
  tools.resultDock=()=>tools.dock(...buttons);
  tools.resultDock();
  byId('pjInputs').open=false;
  const openRefs=bindTabs(node);
  if(byId('pjInspect'))byId('pjInspect').onclick=()=>{
   const online=byId('pjOnline');
   if(!online||!r.branches.every(x=>!x.online)||connections.mode()==='off')return openRefs();
   // A second click is needed to execute. Never re-enable model or file permissions.
   byId('pjInputs').open=true;online.checked=true;tools.refreshOutline();
   tools.note(t('已选联网。请核对主题和材料范围，再确认执行。','Review topics and selected materials, then run to confirm.'));
   online.focus({preventScroll:true});online.scrollIntoView({block:'center'});
  };
  page.scrollTop=0;modal.scrollTop=0;
 }
 function fileGroups(r,save,t,container=byId('pjFiles'),after){
  const grouped=new Map();
  for(const x of r.files){
   const name=x.name.replace(/\.[^.]+$/,'');
   if(!grouped.has(name))grouped.set(name,[]);
   grouped.get(name).push(x);
  }
  for(const [name,files] of grouped){
   const row=document.createElement('div'),label=document.createElement('span');
   row.className='pjFileRow';label.textContent=name.replace(/^\d+-/,'');row.append(label);
   for(const x of files){
    const b=document.createElement('button'),ext=x.name.split('.').pop().toLowerCase();
    b.textContent=({docx:'Word',pdf:'PDF',xlsx:'Excel'})[ext]||ext.toUpperCase();
    b.setAttribute('aria-label',t('下载 ','Download ')+x.name);
    b.onclick=()=>save(new Blob([unpack(x.base64)]),x.name);row.append(b);after?.(row,x);
   }
   container.append(row);
  }
 }
 function show(tools,w,fields){
  const {s,d,t,button,box,save,select,node}=tools,area=byId('pjResults'),r=w.result;
  byId('pjInputs').open=true;tools.inputDock();
  area.replaceChildren();
  if(!r)return;
  if(w.fingerprint!==stamp(d,s)||w.dirty){
   area.innerHTML=box(t('资料或计划已有变动，请重新执行。旧文件已收起。','Inputs changed. Run again for current files.'));return;
  }
  const review=r.followup||{issues:[]},first=review.issues.find(x=>!x.choice);
  const resolved=review.issues.filter(x=>x.choice);
  const mode=review.planner==='live'?t('模型安排优先级 · 程序核算','AI priority · rule checks'):review.planner==='fallback'?t('模型未完成 · 已用程序复核','AI unavailable · rule checks'):t('程序复核','Rule review');
  const proposal=r.reports.find(x=>x.sheets['方案试算']);
  const last=w.previous,months=r.reports.find(x=>x.sheets['月度工资'])?.summary;
  const names={multi:t('多站正文','Several sites'),match:t('单站正文','One site'),title:t('仅标题','Titles only'),library:t('本地索引','Local index'),empty:t('待核实','No source')};
  const sources=r.branches.length?'<div id="pjSources"></div>':'';
  const trace=r.steps.map(x=>({name:x.name,state:x.state,ms:x.ms||0}));
  const updates=[];
  for(const branch of r.branches){
   const prev=last?.sources?.find(x=>x.topic===branch.topic);
   if(!prev)continue;
   if(branch.online!==prev.online){updates.push(fields[branch.topic]+t(' · 检索方式改变',' · lookup mode changed'));continue}
   const count=branch.rows.filter(y=>!prev.rows.some(x=>x.url===y.url&&x.state===y.state&&x.excerpt===y.excerpt)).length;
   if(count||branch.state!==prev.state||branch.failed!==prev.failed||branch.rows.length!==prev.rows.length){
    updates.push(fields[branch.topic]+' · '+names[prev.state]+' → '+names[branch.state]+' · '+count+t(' 条新增或有变动，请核对原文',' new or updated entries. Check originals.'));
   }
  }
  const movement=(last?.issues||[]).map(x=>{
   const now=review.issues.find(y=>y.id===x.id);
   if(!now)return t('资料变动或未纳入本次核对','Changed or excluded this run')+' · '+x.detail;
   if(now.choice===x.choice)return '';
   return x.detail+' · '+(x.label||t('待说明','Open'))+' → '+(now.label||t('待说明','Open'));
  }).filter(Boolean);
  if(last)for(const x of review.issues)if(!last.issues.some(y=>y.id===x.id))movement.push(t('本次新增','Added this run')+' · '+x.detail);
  updates.push(...movement);
  const diff=last?fold(t('与上次对比','Changes since last run'),'<p>'+esc(last.months||'—')+' → '+esc(months||'—')+'</p><p>'+t('待核项','Checks')+' '+last.count+' → '+r.gaps.length+'</p>'+updates.map(x=>'<p>'+esc(x)+'</p>').join('')):'';
  const tabs=[
   ['Checks',t('待核清单','Checks'),w.done.length+'/'+r.gaps.length],
   ['Refs',t('依据核查','Sources'),r.branches.length],
   ['Docs',t('文件包','Files'),r.files.length]
  ];
  const {bar,panel}=segments('pj',tabs,t);
  const audit=r.assurance,verdict=audit?fold(t('使用前复核','Before you use these drafts')+' · '+audit.notes.length,
    '<small>'+t('文件已生成不代表事实或法律依据已确认。','Generated files still require factual and legal review.')+'</small>'+
    audit.notes.map(x=>'<p>'+esc(x)+'</p>').join('')+
    (audit.critic==='live'?t('模型复核了处理顺序','Model reviewed the priority'):audit.critic==='unavailable'?t('模型不可用，沿用程序检查','Model unavailable. Rule checks retained.'):''),
    false):'';
  const checks=caseSummary(r,w,t)+verdict+workstreams(r,t,fields,w)+(first?'<div class="pjQuestion"><b>'+esc(first.question)+'</b><p>'+esc(first.detail)+'</p><div class="deskRow" id="pjChoices"></div></div>':'')+
    (review.correspondence?'<div id="pjCorrespondence"></div>':'')+
    (r.gaps.length?'<div class="pjBar"><b>'+t('待核清单','Checklist')+'</b><small>'+t('勾选仅标为已读','Mark as read only')+'</small></div><div class="pjList">'+
      r.gaps.map((x,i)=>{
       const parts=x.endsWith('原文待核')?x.split(' · '):[x];
       const label=esc(parts[0])+(parts[1]?'<small>'+esc(parts[1])+'</small>':'');
       return option('pjCheck'+i,label,w.done.includes(i));
      }).join('')+'</div>':
      '<p class="pjEmpty">'+t('本轮没有新增待核项，请在使用前核对原件。','No new checks. Verify the originals before use.')+'</p>')+
    (resolved.length?'<div class="pjResolved">'+t('已记录，待原件核实','Recorded, pending proof')+' · '+resolved.map(x=>esc(x.label)+(x.origin==='text'?t('（据陈述）',' (from notes)'):'')).join(' · ')+'</div>':'')+
    (resolved.length&&!review.correspondence?fold(t('可以这样问 HR','Draft for HR'),[...new Set(resolved.map(x=>x.request))].map(x=>'<p>'+esc(x)+'</p>').join('')):'')+diff;
  const docs='<div class="pjBar"><b>'+t('分别下载','Individual files')+'</b><small>'+r.files.length+t(' 个文件',' files')+'</small></div>'+
    '<div id="pjFiles" class="pjList"></div><div id="pjEdit"></div>'+
    fold(t('专业复核交接单','Review request'),'<div id="pjReferral"></div>')+
    fold(t('执行记录','Run history'),'<small>'+mode+' · '+r.elapsed_ms+' ms</small>'+trace.map(x=>'<p>'+esc(x.name)+' · '+esc(x.state)+' · '+x.ms+' ms</p>').join('')+button('pjTrace',t('导出匿名记录','Export timings')));
  const policy=r.record?.policy;
  const versionNote=policy?fold(esc(policy.label),policy.lines.map(x=>'<p>'+esc(x)+'</p>').join('')+
   (policy.links||[]).filter(x=>/^https:\/\/(www\.sz\.gov\.cn|hrss\.sz\.gov\.cn|www\.labour\.gov\.hk)\//.test(x.url)).map(x=>'<p><a href="'+esc(x.url)+'" target="_blank" rel="noopener noreferrer">'+esc(x.title)+' ↗</a></p>').join(''),['expired','unavailable'].includes(policy.state)):'';
  area.innerHTML=topResult(r,fields,months,t)+
    (r.missing?.length?'<p role="alert">'+t('以下格式未生成，已保留其他文件。','Missing exports. Other files are available.')+' '+esc(r.missing.join(' · '))+'</p>':'')+
    (review.ignored?'<p>'+t('有补充与当前资料不符，已撤下。','Unmatched answers removed.')+'</p>':'')+
    (proposal?'<div class="pjCompare"><small>'+t('自填方案试算 · CNY','Your scenarios · CNY')+'</small>'+proposal.sections.slice(0,3).map(x=>'<div><b>'+esc(x.heading)+'</b> '+esc(x.lines[0])+'</div>').join('')+'</div>':'')+
    sourceBanner(r,t,button)+
    bar+
    panel(0,checks)+panel(1,versionNote+sources||'<p class="pjEmpty">'+t('本次未选检索主题。展开下方的修改资料与计划即可选择。','No topics selected. Edit the plan below to choose sources.')+'</p>')+panel(2,docs);
  sourceBrowser(tools,w,r,fields,names);
  wireResults(tools,w,r);
  correspondence(tools,w,review);
  if(!review.correspondence&&r.reports.some(x=>x.payment_letter||x.title.includes('催付'))){
   byId('pjPanelChecks').insertAdjacentHTML('beforeend',fold(t('收到回复后怎么跟进','Follow up with HR'),
    '<small>'+t('自己选日期，下载后导入日历。提醒不含案情，不代表法定期限。','Choose a date and import the file. No case details or legal deadline.')+'</small>'+
    '<label>'+t('提醒日期','Reminder date')+'<input type="date" id="pjFollowDate"></label><div class="deskRow">'+
    button('pjFollowCalendar',t('下载日历','Save calendar'))+button('pjFollowReply',t('核对 HR 回信','Check HR reply'))+
    button('pjFollowSave',t('保存并跟进','Save & follow up'))+'</div>'));
   byId('pjFollowSave').onclick=()=>{
    const pass=byId('pjPass'),day=byId('pjFollowDate').value;
    pass.closest('details').open=true;
    if(byId('vaultCloud')&&day)byId('vaultDate').value=day;
    if(w.months)byId('vaultTopic').value='pay';
    pass.focus();
   };
   byId('pjFollowCalendar').onclick=e=>{
    const day=byId('pjFollowDate');
    if(!day.value||!day.checkValidity()){day.focus();return tools.note(t('请先选日期。','Choose a date.'))}
    connections.calendar(day.value,'hr',e.currentTarget);
   };
   byId('pjFollowReply').onclick=()=>{
    byId('pjInputs').open=true;byId('pjIncoming').closest('details').open=true;byId('pjIncoming').focus();
   };
  }
  if(first){
   for(const opt of first.options){
    const b=document.createElement('button');b.dataset.answer=opt.key;
    const english={twice:'2N',plus_two:'N+2',period:'Different periods',basis:'Different basis',revised:'Later correction',ask:'Not sure, draft a request'};
    b.textContent=t(opt.label,english[opt.key]);b.onclick=()=>{
     w.answers.push({id:first.id,choice:opt.key,label:b.textContent,detail:first.detail});
     w.dirty=true;decisions(tools,w);show(tools,w,fields);
     const need=w.needsText;
     if(need&&byId('pjExcerpt'))byId('pjExcerpt').closest('details').open=true;
     tools.note(need?t('请再次勾选核对原文，重新执行后更新文件。','Include excerpts again, then rerun.'):t('已补充，重新执行即可更新文件。','Note added. Rerun to update files.'));
     (need&&byId('pjExcerpt')||byId('pjRun')).focus();
    };
    byId('pjChoices').append(b);
   }
  }
  r.gaps.forEach((_,i)=>byId('pjCheck'+i).onchange=e=>{w.done=w.done.filter(j=>j!==i);if(e.target.checked)w.done.push(i);byId('pjTabChecks').querySelector('span').textContent=w.done.length+'/'+r.gaps.length});
  byId('pjZip').onclick=()=>save(new Blob([unpack(r.zip)],{type:'application/zip'}),'BayLabor-work.zip');
  handoff(tools,w,r);
  byId('pjTrace').onclick=()=>save(new Blob([JSON.stringify({schema:2,mode:r.mode,elapsed_ms:r.elapsed_ms,steps:trace,metrics:r.metrics})],{type:'application/json'}),'BayLabor-timings.json');
  byId('pjNext').onclick=()=>select((r.needs_evidence??r.gaps.some(x=>/目录|材料|原件|日期与|不同记录/.test(x)))?'files':r.branches.some(x=>x.failed||!['multi','match'].includes(x.state))?'research':r.reports.some(x=>x.payment_letter||x.title.includes('催付'))?'letter':'reply');
  if(!first&&r.branches.some(x=>x.failed||!['multi','match'].includes(x.state)||x.audit?.level==='example')){
   byId('pjNext').onclick=()=>{
    if(!byId('pjPanelDocs').hidden){
     byId('pjInputs').open=true;
     byId('pjInputs').querySelector('summary').focus();
    }else byId(byId('pjPanelRefs').hidden?'pjTabRefs':'pjTabDocs').click();
   };
  }
  if(first)byId('pjNext').onclick=()=>{
   byId('pjTabChecks').click();byId('pjChoices').querySelector('button')?.focus();
  };
  if(review.correspondence)byId('pjNext').onclick=()=>{
   if(w.prior&&!confirm(t('把本次回信移到前信栏，替换更早一封？','Move the latest reply to the previous field, replacing the older one?')))return;
   w.prior=w.incoming;w.incoming='';w.dirty=true;select('project');byId('pjIncoming').focus();
  };
  const action=r.record?.action;
  function revisit(id){
   byId('pjInputs').open=true;
   const input=byId(id);input.closest('details').open=true;input.focus();
  }
  if(!first&&!review.correspondence){
   if(action==='settlement')byId('pjNext').onclick=()=>revisit('pjMonths');
   if(action==='evidence')byId('pjNext').onclick=()=>{
    if(!r.record.entries.length)return select('files');
    byId('pjTabChecks').click();
    const trail=area.querySelector('.pjTrail details');
    trail.open=true;trail.querySelector('summary').focus();
   };
   if(action==='sources'&&r.record.policy?.state==='missing')byId('pjNext').onclick=()=>revisit('pjEvent');
  }
  if(action==='retry')byId('pjNext').onclick=()=>revisit('pjRun');
  fileGroups(r,save,t);
  editor(tools,byId('pjEdit'),r.reports,w.edits);
 }
 function draw(tools){
  const {d,s,node,t,button,box,note,current,select,view,draft}=tools;
  if(!['PRC','HK'].includes(d.jurisdiction)){node.innerHTML=box(t('先在首页选择工作地区。相同地区的工作区才可续办。','Select your work region first. Saved work can only reopen in that region.'));return}
  const hk=d.jurisdiction==='HK',fields=items(hk,t),m=d.messages.at(-1),a=m&&!m.stale?m.agent:null;
  const recent=d.messages.slice(d.studioFrom||0).filter(x=>x.role==='user'&&!x.savedText&&x.rawText).slice(-6).map(x=>x.rawText.slice(0,380));
  const actual=recent.join('\n');
  const base=s.revision===d.dossierVersion?s.inputs||{}:{};
  const w=s.work??={goal:(recent[0]||'').slice(0,300),facts:(base.facts||view?.notes||actual).slice(0,2500),months:base.rows||'',standard:base.standard||false,notes:'',topics:suggested(a,fields,actual),stamp:revision(d)};
  w.reviewLog??=[];
  w.seen??=d.messages.length;
  w.answers??=[];
  w.terms??=['','',''];
  w.incoming??='';w.prior??='';
  if(s.pendingReply){
   if(w.incoming&&w.incoming!==s.pendingReply)w.prior=w.incoming;
   w.incoming=s.pendingReply;delete s.pendingReply;
   if(!w.goal.trim())w.goal=t('核对 HR 回信，准备下一步回复','Compare HR replies and prepare my response');
   w.dirty=true;
  }
  const changed=w.stamp!==revision(d);
  // Keep a candidate separate from the worker's own entries until explicit acceptance.
  const order=a?.wage_order,n=a?.state?.wage_note;
  const candidate=order?.phase==='review'&&!order.closed&&!order.paused&&n?.same&&
   n.dossier===d.dossier_id&&n.region===d.jurisdiction&&n.city===(d.city||'')&&
   order.period===n.year+'-'+n.month?[order.period,n.due,n.paid].join(' '):'';
  const skill=a?.specialty;
  const selected=()=>w.topics.map(k=>fields[k]).join(' · ')||t('不检索','No source lookup');
  const intro=skill?(currentLang==='en'?skill.id:L(skill.title))+' · '+(({live:t('模型参与','AI assisted'),rules:t('基础模式','Rules'),mixed:t('混合模式','Mixed')})[a.mode]||t('备用模式','Fallback')):'';
  node.className='pjStudio';
  node.innerHTML=(intro?'<small>'+esc(intro)+(a?.research_topics?.length?t(' · 模型建议主题',' · AI topic suggestions'):'')+'</small>':'')+
   (w.restored?'<div class="pjRestore">'+box(t('已恢复本地草稿。请核实后再执行，未导入任何已确认事实。','Restored as an unverified draft. Review it before running.'))+restoreNote(w,t)+'</div>':'')+
   (changed?box('<b>'+t('对话有新进展','New conversation details')+'</b><p>'+esc(recent.at(-1))+'</p><div class="deskRow">'+button('pjMerge',t('追加新消息','Append updates'))+button('pjKeep',t('保留手稿','Keep my notes'))+'</div>'):'')+
   '<div id="pjResults"></div><details id="pjInputs" open><summary>'+t('修改资料与计划','Edit inputs and plan')+'</summary><div id="pjPlan">'+
   (candidate&&!changed&&w.decision!==revision(d)?box('<b>'+t('对话中的工资记录','Pay from this chat')+'</b><p>'+esc(candidate)+'</p><small>'+t('月份、同口径应付、已付。带入后仍可修改。','Month, due and paid on the same basis. Editable.')+'</small><div class="deskRow">'+button('pjAcceptPay',t('确认并带入','Use this row'))+button('pjSkipPay',t('手动填写','Enter manually'))+'</div>'):'')+
   textArea('pjGoal',t('这次想办成什么？','What do you need?'),w.goal,300,2)+
   fold(t('核对 HR 回信','Compare HR replies')+(w.incoming||w.prior?' · '+[w.incoming,w.prior].filter(Boolean).length:''),
    '<small>'+t('只贴正文并隐去个人信息。执行时交本站核对，不随加密存档保存。','Paste redacted body text only. Reviewed on this service when you run, excluded from backups.')+'</small>'+
    textArea('pjIncoming',t('本次回信','Latest reply'),w.incoming,5000,3)+
    textArea('pjPrior',t('前一封 · 可选','Previous reply · optional'),w.prior,5000,2)+
    '<div class="deskRow">'+button('pjClearReply',t('清空回信','Clear replies'))+'</div>',!!((w.incoming||w.prior)&&(!w.result||w.dirty)))+
   fold(t('核对事实与材料','Facts and evidence')+' · '+s.rows.length,t('仅作本人陈述，可直接更正。','Editable account, not verified facts.')+
    textArea('pjFacts',t('已知情况','Your account'),w.facts,2500,4)+
    (draft?fold(t('查看对话草稿','Conversation draft'),'<p>'+esc(draft)+'</p>'):'')+
    '<div class="deskRow">'+button('pjFilesGo',t('整理证据','Evidence index')+' · '+s.rows.length)+button('pjForm',hk?t('调停准备','Conciliation'):t('申请草稿','Application'))+'</div>'+
    (s.rows.length?option('pjIndex',t('附证据目录','Include index'),!w.restored)+option('pjExcerpt',t('同时核对每份前 1,200 字','Read up to 1,200 characters per file')):'')+
    (s.form?.requests&&s.form?.narrative&&s.form.version===d.dossierVersion?option('pjApplication',t('附已填写的申请草稿','Include your application draft')):''))+
   fold(t('核算工资差额','Reconcile pay')+' · '+(hk?'HKD':'CNY'),
    textArea('pjMonths',t('每行填写月份、应付、已付','Month, expected and paid, one month per line'),w.months,2500)+
    '<small>'+t('示例 2026-08 10000 8000。同一税费口径。','Example 2026-08 10000 8000. Use a consistent tax basis.')+'</small>'+
    (hk?'<small>'+t('可再填约定加班时薪、时数。','Optionally add agreed hourly rate and hours.')+'</small>':
     '<small>'+t('可再填时薪、工作日延时、休息日未补休、法定休假日时数。','Optional hourly rate, weekday, uncompensated rest-day and holiday hours.')+'</small>'+option('pjStd',t('确认按标准工时测算','Confirm standard hours'),w.standard)),!!w.months)+
   (hk?'':fold(t('对比 2N 与 N+2','Compare 2N and N+2')+' · CNY',
     '<small>'+t('只按填写的报价试算，不推算工龄或应得金额。三项都留空可跳过。','Optional pricing scenarios only. Leave all three inputs blank to skip.')+'</small><div class="pjTerms">'+
     [t('N 系数','N factor'),t('N 的月基数','Monthly base'),t('额外每月金额','Extra per month')].map((name,i)=>'<label>'+name+'<input id="pjTerm'+i+'" inputmode="decimal" autocomplete="off" maxlength="12" value="'+esc(w.terms[i])+'"></label>').join('')+'</div>',w.terms.some(Boolean)))+
   fold(t('调整核查主题','Choose research topics')+' · <span id="pjPicked">'+esc(selected())+'</span>',
     '<label>'+t('事件日期 · 可选，用于核对版本','Event date · optional version check')+'<input type="date" min="2000-01-01" max="2099-12-31" id="pjEvent" value="'+esc(w.eventDate||'')+'"></label>'+
     '<small>'+t('最多三个，按工作地查询。','Up to three topics, scoped by workplace.')+'</small><div class="pjTopics">'+Object.entries(fields).map(([k,v])=>option('pj-'+k,v,w.topics.includes(k))).join('')+'</div>')+
   '<div id="pjAnswers"></div><div id="pjOutline"></div>'+
   (personalAI.connected()?option('pjAI',t('本次请已连接的模型安排核实顺序，只传地区、主题和问题类别','Let the connected model prioritize this run using only region, topics and issue types'))+option('pjCritic',t('另请模型独立复核优先级，只传法域和风险类别','Independent model review using region and risk categories only')):'')+
   (connections.mode()==='off'?'<small>'+t('联网已关，仅查本地索引。','Offline. Local index only.')+'</small>':option('pjOnline',t('本次并行查官网，只查工作地与所选主题','Check official sites for this area and topics only')))+
   '<small>'+t('执行时将所填内容交本站生成当前语言的草稿。不会发信、投递或提交申请。','Prepare drafts in the selected language on this service. Nothing is sent to employers or filed.')+'</small>'+
   '<div class="deskRow">'+button('pjRun',t('执行计划','Run plan'),true)+button('pjStop',t('停止','Stop'))+'</div></div></details>'+
   fold(t('续办与加密存档','Notes and encrypted backup'),textArea('pjNotes',t('下次跟进 · 仅本机','Next steps · device only'),w.notes,1500)+
    '<small>'+t('保存目标、陈述、月份、主题、事件日期、跟进笔记、证据目录及最近六次核对的日期和数量。原件、摘录、密钥、核算结论和申请表不随档保存。丢失口令无法找回。','Includes goal, account, monthly inputs, topics, event date, notes, index and up to six check dates and counts. No attachments, excerpts, keys, results or forms. Passphrase cannot be recovered.')+'</small>'+
    '<label>'+t('存档口令 · 至少 10 位','Passphrase · 10+ characters')+'<input type="password" id="pjPass" autocomplete="new-password" maxlength="160"></label><div class="deskRow">'+button('pjSave',t('加密下载','Encrypt and save'))+
    '<label class="deskPick">'+t('打开存档','Open backup')+'<input type="file" accept=".bay" id="pjLoad"></label></div><div id="vault" class="deskBox"></div>');
  if(!changed && w.result && !w.dirty && w.fingerprint===stamp(d,s)){
   for(const id of ['pjIndex'])if(byId(id))byId(id).checked=!!w.lastRun?.[id];
  }
  const run=byId('pjRun'),stop=byId('pjStop'),plan=byId('pjPlan');
  stop.hidden=true;
  const backup=document.createElement('button');
  backup.textContent=t('存档','Backup');
  backup.onclick=()=>{
   const pass=byId('pjPass');
   pass.closest('details').open=true;pass.focus();
  };
  tools.inputDock=()=>{
   if(!byId('pjDock')?.contains(run))tools.dock(run,stop,backup);
  };
  byId('pjInputs').ontoggle=e=>{
   if(!current())return;
   if(e.target.open||!w.result||w.dirty||!tools.resultDock)tools.inputDock();
   else tools.resultDock();
  };
  const invalid=()=>{if(!w.dirty){w.dirty=true;show(tools,w,fields)}};
  const checked=id=>!!byId(id)?.checked;
  const outline=()=>{
   const parts=[t('梳理事实','Intake')];
   if(checked('pjIndex'))parts.push(t('证据时间线','Timeline'));
   if(w.incoming.trim())parts.push(t('对照回信','Check replies'));
   if(w.months.trim())parts.push(t('对账与催付函','Pay and letter'));
   if(!hk&&w.terms.some(Boolean))parts.push(t('报价试算','Scenarios'));
   if(w.topics.length)parts.push(w.topics.length+(checked('pjOnline')?t(' 项官网核查 · 按需补查',' online topics · fallback if needed'):t(' 项本地索引',' local topics')));
   if(checked('pjApplication'))parts.push(t('申请草稿','Application'));
   parts.push(t('复核与打包','Review and export'));
   byId('pjOutline').innerHTML=parts.map(x=>'<span>'+esc(x)+'</span>').join('<i aria-hidden="true">→</i>');
   byId('pjPicked').textContent=selected();
   if(byId('pjOnline')){byId('pjOnline').disabled=!w.topics.length;if(!w.topics.length)byId('pjOnline').checked=false}
   if(byId('pjExcerpt')){byId('pjExcerpt').disabled=!checked('pjIndex');if(!checked('pjIndex'))byId('pjExcerpt').checked=false}
   run.disabled=changed||!!s.indexing;
   run.textContent=w.result?t('重新执行','Run again'):t('执行计划','Run plan');
  };
  if(changed){
   const confirmChanges=merge=>{
    if(merge){
     const added=d.messages.slice(Math.max(w.seen,d.studioFrom||0)).filter(x=>x.role==='user'&&!x.savedText&&x.rawText).map(x=>x.rawText.trim());
     const oldLines=new Set(w.facts.split('\n'));
     const merged=[w.facts,...added.filter(x=>!oldLines.has(x))].filter(Boolean).join('\n');
     if(merged.length>2500)return note(t('合并后超过 2500 字。请先精简陈述或保留手稿。','Over 2,500 characters. Shorten your notes or keep your draft.'));
     w.facts=merged;if(!w.topics.length)w.topics=suggested(a,fields,added.join('\n'));
    }
    w.seen=d.messages.length;
    w.stamp=revision(d);w.dirty=true;w.standard=false;select('project');
   };
   byId('pjMerge').onclick=()=>confirmChanges(true);byId('pjKeep').onclick=()=>confirmChanges(false);
  }
  if(byId('pjAcceptPay')){
   const monthly=byId('pjMonths');
   const choose=use=>{
    if(use){
     const lines=monthly.value.split('\n').filter(x=>x.trim());
     if(lines.some(row=>row.trim().split(/[\s，,]+/)[0]===order.period)){
      monthly.closest('details').open=true;monthly.focus();
      return note(t('这个月已有记录。请核对原行，未覆盖。','This month already exists. Check the original row. Nothing overwritten.'));
     }
     monthly.value=[...lines,candidate].join('\n');
     monthly.dispatchEvent(new Event('input',{bubbles:true}));
    }
    w.decision=revision(d);byId('pjAcceptPay').closest('.deskBox').remove();
    monthly.closest('details').open=true;monthly.focus();
   };
   byId('pjAcceptPay').onclick=()=>choose(true);byId('pjSkipPay').onclick=()=>choose(false);
  }
  byId('pjClearReply').onclick=()=>{
   w.incoming='';w.prior='';w.dirty=true;w.result=null;w.previous=null;w.edits={};select('project');
  };
  byId('pjNotes').oninput=e=>w.notes=e.target.value;
  byId('pjFilesGo').onclick=()=>select('files');byId('pjForm').onclick=()=>select('form');
  plan.oninput=e=>{
   const next=Object.keys(fields).filter(k=>checked('pj-'+k));
   if(next.length>3){e.target.checked=false;return note(t('一次最多核查三个主题。','Choose up to three topics.'))}
   if(!hk)w.terms=w.terms.map((_,i)=>byId('pjTerm'+i).value.trim());
   Object.assign(w,{eventDate:byId('pjEvent').value,incoming:byId('pjIncoming').value,prior:byId('pjPrior').value,goal:byId('pjGoal').value,facts:byId('pjFacts').value,months:byId('pjMonths').value,standard:checked('pjStd'),topics:next});
   note('');invalid();outline();
  };
  run.onclick=async()=>{
   if(byId('pjAcceptPay')){byId('pjAcceptPay').focus();return note(t('请先确认带入，或改为手动填写。','Review the suggested row or choose manual entry.'))}
   if(candidate&&!w.months.trim()){byId('pjMonths').closest('details').open=true;byId('pjMonths').focus();return note(t('还没有工资记录，无法核算和生成催付函。','A pay row is required to calculate and prepare the letter.'))}
   if(!w.goal.trim()){byId('pjGoal').focus();return note(t('先写一个办事目标。','Enter your objective.'))}
   const payload={...region(d),lang:currentLang,goal:w.goal,facts:w.facts,topics:w.topics,online:checked('pjOnline')&&connections.mode()!=='off',wages:[],standard:!!w.standard};
   if(w.topics.length){
    if(!byId('pjEvent').validity.valid){byId('pjEvent').closest('details').open=true;return byId('pjEvent').reportValidity()}
    if(w.eventDate)payload.event_date=w.eventDate;
   }
   if(w.prior.trim()&&!w.incoming.trim()){byId('pjIncoming').closest('details').open=true;byId('pjIncoming').focus();return note(t('请填写本次回信，或清空前信。','Add a current reply or remove the previous one.'))}
   if(w.incoming.trim())payload.replies={latest:w.incoming.trim(),previous:w.prior.trim()};
   payload.answers=w.answers.map(({id,choice})=>({id,choice}));
   payload.use_live_llm=checked('pjAI');payload.critic=checked('pjCritic');
   if(!hk&&w.terms.some(Boolean)){
    if(!w.terms.every((x,i)=>/^\d+(?:\.\d{1,2})?$/.test(x)&&+x>0&&+x<=(i?10000000:100)))return note(t('请填齐三项正数，系数不超过 100，金额不超过一千万，最多两位小数。','Enter three positive values, N up to 100 and amounts up to 10 million, max two decimals.'));
    const [n,base,extra]=w.terms;payload.proposal={n,base,extra};
   }
   if(d.dossierVersion&&d.dossier_id)Object.assign(payload,{dossier_id:d.dossier_id,version:d.dossierVersion});
   if(checked('pjApplication'))Object.assign(payload,{requests:s.form.requests,narrative:s.form.narrative});
   if(checked('pjIndex'))payload.evidence=s.rows.map(({name,date,source,purpose,basis,excerpt})=>({name,date,source,purpose,...(checked('pjExcerpt')?{basis,excerpt}:{basis:'仅目录'})}));
   for(const line of w.months.split('\n').filter(x=>x.trim())){
    const cols=line.trim().split(/[\s，,]+/);
    if(![3,hk?5:7].includes(cols.length)||!cols.slice(1).every(x=>/^\d+(\.\d+)?$/.test(x))||(!hk&&cols.length===7&&!w.standard))return note(t('请核对工资列及工时制度。','Check monthly columns and work schedule.'));
    const [period,due,paid,hourly,weekday,rest,holiday]=cols;
    payload.wages.push({period,due,paid,hourly,weekday,rest,holiday});
   }
   if(!w.dirty&&w.result)invalid();
   for(const id of ['pjAI','pjCritic','pjOnline','pjExcerpt','pjApplication'])if(byId(id))byId(id).checked=false;
   const start=stamp(d,s),ctrl=new AbortController(),timeout=setTimeout(()=>ctrl.abort(),23000);
   const buttons=[run,backup,...plan.querySelectorAll('button,input,textarea')].filter(b=>b!==stop);
   buttons.forEach(b=>b.disabled=true);stop.hidden=false;stop.onclick=()=>ctrl.abort();
   const cancel=()=>ctrl.abort();byId('taskDesk').addEventListener('close',cancel,{once:true});
   node.setAttribute('aria-busy','true');
   note(payload.online?t('正在并行核对材料与官网…','Checking files and official sources…'):t('正在整理材料、复核并打包…','Checking and preparing files…'));
   try{
    const data=await post('project',payload,ctrl.signal);
    const marks=data.record?await reviewMarks(payload,data.record).catch(()=>({})):{};
    if(!current()||ctrl.signal.aborted)return;
    if(start!==stamp(d,s))return note(t('资料已变化，请重新执行。','Details changed. Please retry.'));
    node.querySelector('.pjRestore')?.remove();
    if(w.result)w.previous={months:w.result.reports.find(x=>x.sheets['月度工资'])?.summary,count:w.result.gaps.length,sources:w.result.branches,issues:w.result.followup?.issues||[]};
    w.lastRun=Object.fromEntries(['pjIndex'].map(id=>[id,checked(id)]));
    if(data.record){
     const {at,pending,indexed,excerpts,months}=data.record;
     w.reviewLog=readLog([...w.reviewLog,{date:at.slice(0,10),open:pending,indexed,excerpts,months,reply:!!payload.replies,marks,topics:data.branches.map(b=>b.topic),states:data.branches.map(progress)}].slice(-6));
    }
    Object.assign(w,{result:data,dirty:false,edits:{},done:[],restored:false,fingerprint:start});
    w.needsText=payload.evidence?.some(x=>x.excerpt);
    w.answers=w.answers.filter(a=>a.id===data.followup?.earlier_answer||data.followup?.issues.some(x=>x.id===a.id&&x.origin==='selection'&&x.choice===a.choice));
    decisions(tools,w);
    show(tools,w,fields);note('');node.closest('.deskPage').scrollTop=0;
   }catch(err){
    note(ctrl.signal.aborted?t('已停止等待，可重试。','Stopped waiting. Retry when ready.'):err.message==='409'?t('工作地或案卷待核实，请先回对话确认。','Verify your workplace and file in chat.'):err.message==='422'?t('请检查月份、金额和材料。回信只贴新正文，去掉引用及邮件头。','Check months, amounts, evidence and plan.'):t('暂未完成。保留当前输入，可减少主题或关闭联网再试。','Inputs retained. Try fewer topics or local mode.'));
   }finally{
    clearTimeout(timeout);byId('taskDesk').removeEventListener('close',cancel);
    if(current()){
     buttons.forEach(b=>b.disabled=false);stop.hidden=true;node.removeAttribute('aria-busy');outline();
    }
   }
  };
  tools.refreshOutline=outline;
  decisions(tools,w);outline();show(tools,w,fields);checkpoint(tools,w,fields,recent);
 }
 return {draw,items,editor,fileGroups,segments,bindTabs,topResult,glyph,seal};
})();
