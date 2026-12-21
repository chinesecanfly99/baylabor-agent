// One private workspace per case. No correspondence or file index in browser storage.
const taskDesk=(()=>{
 const modal=byId('taskDesk'),states=new WeakMap(),t=(cn,en)=>currentLang==='en'?en:L(cn);
 const tabNames=()=>({...services.names(),project:t('办事工作区','Workspace'),plan:t('离职核对单','Exit checklist'),research:t('政策与机构','Official sources'),
   files:t('证据目录','Evidence index'),form:t('申请草稿','Application draft'),
   mail:t('邮件草稿','Email draft'),reply:t('跟进回复','Follow up')});
 const groups=()=>[[t('核对情况','Review'),'plan','research'],[t('准备材料','Prepare'),'files','form'],[t('沟通跟进','Contact'),'mail','reply']];
 function menu(){
  const more=t('全部工具','All tools');
  return '<details id="deskOther"><summary aria-label="'+more+'" title="'+more+'"><span aria-hidden="true">•••</span></summary>'+
   '<nav aria-label="'+more+'" class="deskTabs"></nav><div class="toolFooter">'+
   button('deskProject',t('返回办事工作区','Open workspace'),true)+button('toolsBack',t('返回','Back'))+'</div></details>';
 }
 const root='/api/v3/worker/desk/';
 const button=(id,name,main=false)=>'<button type="button" id="'+id+'" class="'+(main?'deskMain':'')+'">'+name+'</button>';
 const box=s=>'<div class="deskBox">'+s+'</div>';
 const link=(url,label)=>!/^https:\/\//i.test(url)?esc(label):'<a href="'+esc(url)+'" target="_blank" rel="noreferrer noopener">'+esc(label.replace(/[↗\s]+$/u,''))+' ↗</a>';
 const save=(file,name)=>{
  const a=document.createElement('a');a.href=URL.createObjectURL(file);a.download=name;
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),60000);
 };
 let panel,ctx,config,active;
 function clear(d){
  const state=states.get(d);if(!state)return;
  if(ctx===state&&modal.open)modal.close();
  deskMail.stop(state,true);
  states.delete(d);
 }
 function card(a){
  const key=a.suggestion?.key;
  if(!key||!connections.recommend(key)||!Object.hasOwn(tabNames(),key))return '';
  const p=a.exit_sheet?.views[currentLang],todo=p?.rows.filter(r=>!r.recorded)||[];
  const labels={
   ...Object.fromEntries(Object.entries(services.names()).map(([name,title])=>[name,[title,t('打开','Open')]])),
   project:[t('把证据、金额和依据放在一起核对。','Review evidence, figures and sources together.'),t('查看计划','Review plan')],
   plan:[t('离职核对单','Exit checklist'),t('查看与下载','Review and save')],
   files:[t('把材料按日期排好，列出每份能证明什么。','Put the evidence in order and record what it supports.'),t('整理证据','Index evidence')],
   form:[a.region==='HK'?t('整理调停所需的事实和文件。','Prepare for conciliation.'):t('带入已核对的事实，补全请求和证据。','Review facts, requests and evidence.'),t('准备草稿','Prepare a draft')],
   research:[t('按工作地查官方资料和办理入口。','Check sources for your work region.'),t('查看依据','Review sources')],
   reply:[t('对照 HR 最新回复，留好下一步记录。','Check the latest reply and record your next step.'),t('跟进回复','Check response')],
   mail:[t('已有沟通草稿，确认内容后再发。','Review the draft before sending.'),t('准备邮件','Prepare email')]
  };
  const [title,label]=a.wage_order?.phase==='review'
    ?[t('核对工资并准备催付函','Review figures and prepare a letter'),t('查看计划','Review plan')]:labels[key];
  return '<div class="deskCard deskNext"><div><b>'+title+'</b>'+
    (key==='plan'&&todo.length?'<small>'+esc(todo[0].label+' · '+todo[0].proof)+'</small>':'')+
    '</div><button data-suggest="'+key+'" onclick="taskDesk.open(this.dataset.suggest)">'+'<span class="deskShort">'+label+'</span><span class="deskWide">'+t('打开右侧工作台','Open in workspace')+'</span> →</button></div>';
 }
 function route(s){
  const match=/^(?:请|請|帮我|幫我|小湾|小灣|\s)*(?:(?:核对|核對|比对|比對|对照|對照|跟进|跟進)\s*(?:HR|人事)?\s*(?:回信|回复|回覆)|(?:check|compare|review)\s+(?:hr\s+)?repl(?:y|ies))\s*[：:]\s*([\s\S]*)$/i.exec(s||'');
  if(match){
   const d=localDossiers[activeDossierId],raw=match[1].trim();
   if(!['PRC','HK'].includes(d?.jurisdiction)){showToast(t('先选工作地区，回信已保留在输入框。','Choose a work region first. Reply kept in composer.'));return true}
   if(!raw||raw.length>5000){showToast(t('请贴入 1 至 5,000 字的回信正文。','Include 1–5,000 characters of reply text.'));return true}
   if(d.busy)return true;
   const work=states.get(d)?.work;
   if(work?.incoming&&work.incoming!==raw&&work.prior&&!confirm(t('把当前回信移到前信栏，替换更早一封？','Move the current reply to the previous field, replacing the older one?')))return true;
   open('project','',raw);if(modal.open)byId('chatInput').value='';return true;
  }
  if(!s||s.length>90||/不要|不用|不想|无需|無需|别帮|不打算|do not|don't|\d{3}|工资.{0,4}[万千]|月薪|(?:回复|回覆|说|說)[：:]/i.test(s))return false;
  const task=services.intent(s);
  if(task&&localDossiers[activeDossierId]?.jurisdiction!=='UNSET'){
    open(task,s);if(modal.open)byId('chatInput').value='';return modal.open;
  }
  const key=[
   ['project',/^(?:(?:请|請|打开|打開|进入|進入|我的|open|my)\s*)*(?:(?:案件|办事|辦事)?工作[区區]|我的案件|继续办案|繼續辦案|workspace|case workspace)$/i],
   ['plan',/^(?:查看|打开|下載|下载|我的|打開|看|帮我|幫我|\s)*(?:离职核对单|離職核對單|核对单|核對單|exit checklist)$/i],
   ['form',/^(?:请|請|小湾|帮我|幫我|给我|我要|想|要|我想|帮忙|自动|直接|一下|\s|，|,)*(?:生成|准备|填写|填[写寫]|起草|草拟|写|整理|制作|擬|寫|產生|準備|申請|申请).{0,15}(?:仲裁申请|仲裁申請|调停准备|調停準備|劳动仲裁|勞動仲裁)|^(?:draft|prepare).{0,15}arbitration/i],
   ['files',/^(?:.{0,12})(?:整理|制作|列出|汇总|收集|生成).{0,9}(?:证据|證據)|^(?:organise|organize|index).{0,12}evidence/i],
   ['research',/查找.{0,8}(仲裁|调停|調停)(机构|機構|地址|入口)|仲裁(去哪|在哪|地址|机构|办事入口)|(?:搜|查|检索|檢索|找).{0,20}(政策|案例|判例|法规|法規)|search.{0,16}(cases|policies)|arbitration office/i],
   ['reply',/^(?:帮我|請|请|幫我)?(?:跟进|跟進|追踪|追蹤).{0,9}(?:hr|回信|回复|回覆)|^track.{0,10}repl/i],
   ['mail',/(投递|投遞|发送|發送|发一封|寄出).{0,8}(简历|履歷|邮件|郵件)|send.{0,12}(email|resume|cv)/i]
  ].find(([,rx])=>rx.test(s))?.[0];
  if(!key)return false;
  if(key==='form'&&localDossiers[activeDossierId]?.jurisdiction==='UNSET')return false;
  open(key,s);if(modal.open)byId('chatInput').value='';return modal.open;
 }
 function latest(d){const m=d.messages.at(-1);return m&&!m.stale?m:null}
 function open(tab='plan',goal='',reply=''){
  const d=localDossiers[activeDossierId];if(!d||d.busy)return;
  const toolbox=tab==='tools';
  if(toolbox)tab='project';
  if(modal.open&&ctx?.d===d&&toolbox){byId('deskOther').open=true;return}
  if(modal.open&&ctx?.d!==d)modal.close();
  if(!states.has(d))states.set(d,{d,rows:[],mail:{},tab:crypto.randomUUID().replaceAll('-','')});
  ctx=states.get(d);
  if(tab==='project'&&reply)ctx.pendingReply=reply;
  if(tab==='policy'&&goal){
    ctx.inputs??={};ctx.inputs.query=goal.replace(/^.*?(法律分析报告|政策报告|法规案例报告|法律报告|深度检索|法規案例報告|research report)[：:\s，,]*/i,'');
  }
  if(tab==='employer'&&goal){
    const company=goal.replace(/^.*?(?:查一下|查查|查公司|查雇主|核查雇主|核查僱主|查企业|公司背景|雇主核对|employer check)[：:\s，,]*/i,'');
    if(company!==goal&&/(公司|集團|集团|Limited|Ltd\.?)$/i.test(company)){ctx.inputs??={};ctx.inputs.employer=company}
  }
  if(tab==='research'&&goal){ctx.query=goal;ctx.result=null}
  if(tab==='research'&&!goal&&latest(d)?.agent?.knowledge?.topic){ctx.query=latest(d).agent.knowledge.source?.title||'';ctx.result=null}
  if(goal&&tab==='mail'&&/简历|履歷|resume|cv/i.test(goal))ctx.mail.job=true;
  if(modal.open){
   if(active!==tab||reply||goal||tab==='project'&&ctx.viewRevision!==[d.dossierVersion,d.messages.length].join('/'))select(tab);else byId('deskOther').open=false;
   return;
  }
  const state=ctx;
  modal.innerHTML='<div class="deskHead"><header><div class="deskIdentity"><h2 id="deskTitle"></h2><span id="pjPlace">'+studio.glyph('pin')+esc(regionDisplay(d.jurisdiction,d.city).replace(/^(🇨🇳|🇭🇰)\s+/,''))+'</span></div>'+button('deskExpand','')+button('deskClose','×')+'</header>'+
   menu()+
   '<div role="status" id="deskStatus"></div></div><div class="deskPage"></div>';
  const more=byId('deskOther');
  more.ontoggle=()=>{
   if(!more.isConnected)return;
   text('deskTitle',more.open?t('全部工具','All tools'):heading());
   if(more.open)modal.querySelector('.deskTabs').scrollTop=0;
  };
  byId('toolsBack').onclick=()=>{more.open=false;more.querySelector('summary').focus()};
  modal.onclick=e=>{if(!more.contains(e.target))more.open=false};
  modal.oncancel=e=>{if(more.open){e.preventDefault();more.open=false;more.querySelector('summary').focus()}};
  panel=modal.querySelector('.deskPage');
  byId('deskClose').ariaLabel=t('关闭','Close');byId('deskClose').onclick=()=>modal.close();
  byId('deskProject').onclick=()=>select('project');
  workbench.mount();select(tab);
  more.open=toolbox;
  if(toolbox)more.querySelector('summary').focus();
  if(tab==='research'&&goal&&/政策|案例|判例|法规|法規|cases|policies/i.test(goal)&&d.jurisdiction!=='UNSET')byId('deskSearch').click();
  if(!config)workerFetch(root+'config').then(r=>r.ok?r.json():null).then(data=>{
   if(!data?.offices)return;
   config=data;
   if(modal.open&&ctx===state){
    if(byId('officeLinks'))byId('officeLinks').innerHTML=offices(d);
    if(active==='mail')deskMail.enable(data.providers);
    services.mountEngines(data.search_providers);
    if(byId('extendLabel'))byId('extendLabel').hidden=!config.web_search;
   }
  }).catch(()=>{});
 }
 modal.onclose=()=>{modal.classList.remove("expanded");modal.replaceChildren();panel=null;active='';ctx=null};
 function offices(d){
  const id=d.jurisdiction==='HK'?'HK':d.city;
  if(!id)return t('请先在首页选择工作地区。','Choose a work region on the home page first.');
  if(!config)return t('请联网读取官方入口，若未加载请重开。','Connect and reopen to load official links.');
  return ''+
   (config.offices[id]||[]).map(([title,url])=>link(url,title)).join('')+
   (id==='HK'?'':link(config.form_source,t('申请书内容说明','Required form details')))+
   '<small>'+t('按工作地推荐。请向当地机构核实受理范围、最新地址和表格。','Confirm jurisdiction, address and forms with the office.')+'</small>';
 }
 function officePanel(d,expanded=false){
  return '<details class="deskFold" '+(expanded?'open':'')+'><summary>'+t('办事机构与官方入口','Offices and official links')+'</summary><div id="officeLinks">'+offices(d)+'</div></details>';
 }
 function heading(){
  return active==='form'&&ctx.d.jurisdiction==='HK'?t('劳资调停准备单','Conciliation notes'):tabNames()[active];
 }
 function select(k){
  byId('deskFileTotal')?.remove();
  byId('pjDock')?.remove();
  active=k;modal.dataset.tool=k;modal.scrollTop=0;panel.scrollTop=0;byId('deskOther').open=false;text('deskTitle',heading());
  workbench.menu(k,tabNames(),ctx.d.jurisdiction==='HK',select);
  ctx.viewRevision=[ctx.d.dossierVersion,ctx.d.messages.length].join('/');
  const s=ctx,d=s.d, lang=currentLang, node=document.createElement('div');panel.replaceChildren(node);
  const current=()=>modal.open&&ctx===s&&node.isConnected&&caseIsActive(d);
  const note=msg=>{if(current())text('deskStatus',msg)};
  note('');
  const m=latest(d),view=m?.agent?.exit_sheet?.views[lang],draft=view?.draft||m?.agent?.drafts?.[lang]||m?.responseData?.action_plan?.draft||'';
  const dock=(...actions)=>{
   if(!current())return;
   const controls=actions.filter(Boolean);
   byId('pjDock')?.remove();
   if(!controls.length)return;
   const foot=document.createElement('footer');
   foot.id='pjDock';
   const notice=k==='files'?t('仅导出目录，原件不随目录下载','Only the index is exported, without originals'):k==='monitor'?t('仅在本机记录公开动态','Public headlines stored locally'):
     k==='mail'?t('下载或打开草稿不会发送邮件','Opening a draft does not send email'):
     t('仅本次对话暂存，刷新前请下载保存','Temporary files. Download before refreshing.');
   foot.innerHTML='<div>'+studio.glyph(k==='mail'||k==='monitor'?'info':'warn')+notice+'</div><div></div>';
   foot.lastElementChild.append(...controls);
   modal.append(foot);
  };
  const tools={s,d,node,t,box,button,save,note,current,select,draft,view,dock,pilot:()=>config?.pilot===true,providers:config?.providers||[],engines:config?.search_providers||[]};
  if(k==='project')studio.draw(tools);
  else if(Object.hasOwn(services.names(),k))services.draw(k,tools);
  else if(k==='mail'||k==='reply')deskMail.draw(k,tools);
  else if(k==='files')files(tools);
  else if(k==='research')research(tools);
  else if(k==='form')form(tools);
  else overview(tools);
  const related=[];
  if(k!=='project'){
   const back=document.createElement('button');back.id='deskBack';back.className='svcLink';back.textContent=t('返回工作区','Back to workspace')+' →';back.onclick=()=>select('project');related.push(back);
  }
  const next={pay:'letter',plan:'bundle',files:'timeline',research:'policy',form:'bundle',reply:'monitor',mail:'resume'};
  if(next[k]){
    const more=document.createElement('button');more.id=k==='pay'?'svcLetter':'svcRelated';more.className='svcLink';
    more.textContent=services.names()[next[k]]+' →';more.onclick=()=>select(next[k]);
    related.push(more);
  }
  if(k==='files')related.push(byId('deskUse'));
  if(k==='project'){
   for(const target of ['files','bundle','research']){
    const b=document.createElement('button');b.textContent=tabNames()[target];b.onclick=()=>select(target);
    related.push(b);
   }
  }
  workbench.related(node,related);
  const actions={plan:['deskPlan','deskAdd'],form:['deskApplication','deskEditRows'],
   files:['deskIndex','deskCsv'],research:['deskSearch'],
   reply:['mailAnalyse','mailCompare'],mail:['mailEML','mailApp']};
  if(actions[k])dock(...actions[k].map(byId));
 }
 async function word({s,d,current,note},kind,extra={}){
  const version=kind==='plan'?latest(d)?.agent?.exit_sheet?.version:d.dossierVersion;
  if(!version||version!==d.dossierVersion||d.busy||!current())return;
  note(t('正在生成 Word…','Building Word file…'));
  try{
   const requestDoc=()=>workerFetch(root+'document',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({kind,dossier_id:d.dossier_id,version,region:d.jurisdiction,city:d.city||'',lang:currentLang,...extra})});
   let r=await requestDoc();
   if([500,502,503,504].includes(r.status)&&current()&&version===d.dossierVersion)r=await requestDoc();
   if(r.status>=500)return note(t('文件服务暂时不可用，请稍后重试。','File service unavailable. Please retry later.'));
   if(!r.ok)throw Error();
   const blob=await r.blob();
   if(!current()||version!==d.dossierVersion)return;
   save(blob,'BayLabor-'+(kind==='plan'?'checklist':d.jurisdiction==='HK'?'conciliation':'arbitration')+'-v'+version+'.docx');
   note(t('已生成。若未下载，请在系统浏览器打开。','File ready. Use your system browser if blocked.'));
  }catch{note(t('请在当前地区重新核对并解决资料冲突。示例不能生成申请书。','Recheck the current region and resolve conflicts. Samples cannot generate applications.'))}
 }
 function overview(tools){
  const {node,d,view:p}=tools;
  const todo=p?.rows.filter(r=>!r.recorded)||[];
  node.innerHTML=p?'<div class="deskBox"><div class="pjBar"><b>'+t('离职情况','Departure')+'</b><span class="pjPill '+(todo.length?'warn':'ok')+'">'+t('已记录 ','Recorded ')+(p.rows.length-todo.length)+'/'+p.rows.length+'</span></div><p>'+esc(p.notes)+'</p><small>'+t('已记录的内容仍需对照原件。','Check recorded details against originals.')+'</small></div>'+
   '<ul class="deskCheck">'+p.rows.map(r=>'<li><div><b>'+esc(r.label)+'</b><small>'+esc(r.proof)+'</small></div><span class="'+(r.recorded?'done':'')+'">'+(r.recorded?t('已记录','Recorded'):t('待补充','Open'))+'</span></li>').join('')+'</ul>'+
   '<div class="deskRow">'+button('deskPlan',t('下载 Word','Save Word'),true)+
   (todo.length?button('deskAdd',t('回到对话补充','Add in chat')):'')+'</div>'+
   '<details class="deskFold"><summary>'+t('给 HR 的询问稿','Draft for HR')+'</summary><p>'+esc(p.draft)+'</p><div class="deskRow">'+button('deskCopy',t('复制询问稿','Copy draft'))+button('deskWrite',t('写邮件','Compose'))+'</div></details>'+officePanel(d):
   '<p>'+t('在对话里说明离职情况后，小湾会帮你整理核对单。','Discuss your departure in chat to prepare a checklist.')+'</p>'+officePanel(d,true);
  if(p){
   byId('deskPlan').onclick=()=>word(tools,'plan');
   byId('deskWrite').onclick=()=>select('mail');
   byId('deskCopy').onclick=()=>copyPlainText(p.draft);
   if(todo.length)byId('deskAdd').onclick=()=>{modal.close();byId('chatInput').focus()};
  }
 }
 function form(tools){
  const {d,node,s,view}=tools,hk=d.jurisdiction==='HK';
  node.innerHTML=officePanel(d,!['HK','PRC'].includes(d.jurisdiction));
  if(!['HK','PRC'].includes(d.jurisdiction)||d.isSampleDemo){
   if(d.isSampleDemo)node.insertAdjacentHTML('beforeend','<p>'+t('示例不可用于生成申请书。','Applications unavailable for sample cases.')+'</p>');
   return;
  }
  if(!s.form||s.form.version!==d.dossierVersion){
   const notes=(view?.notes||latest(d)?.agent?.case_summary||'').replaceAll('**','');
   s.form={version:d.dossierVersion,requests:s.form?.requests||'',edited:s.form?.edited,changed:!!s.form?.edited,narrative:s.form?.edited?s.form.narrative:notes+(view?.dates.some(x=>x!=='—')?'\n'+t('入职日 / 最后工作日','Start / last day')+'  '+view.dates.join(' / '):'')};
  }
  const f=s.form;
  if(!hk)text('deskTitle',t('劳动仲裁申请书草稿','Arbitration draft'));
  node.insertAdjacentHTML('afterbegin','<small>'+
    t('请核实本轮预填内容。草稿使用中文。勿输入证件号、住址等，下载后自行补全。不自动提交。','Check this prefill. The draft is in Chinese. Add identity and address offline. Nothing is submitted.')+'</small>'+
    (f.changed?box(t('本轮案情已更新，保留了你编辑的事实。请重新核对。','Facts changed. Review your saved edits.')+'<p>'+esc(view?.notes||'')+'</p>'):'')+
    '<label>'+t('具体请求及金额依据','Requests and amount basis')+'<textarea maxlength="1400" id="deskRequest"></textarea></label>'+
    '<label>'+t('事实与理由','Facts and reasons')+'<textarea rows="5" maxlength="3000" id="deskFacts"></textarea></label>'+
    '<p>'+t('附证据目录','Evidence index')+' · '+s.rows.length+'</p><small>'+t('生成 Word 时将把以上文字和目录发至本站处理，不含证据原件。请先核对脱敏。','Text and index go to this service for Word generation. Review and redact first. No original files.')+'</small>'+
    '<div class="deskRow">'+button('deskEditRows',t('编辑目录','Edit index'))+button('deskApplication',t('生成草稿 · Word','Create Word draft'),true)+'</div>');
  for(const [id,key] of [['deskRequest','requests'],['deskFacts','narrative']]){
   byId(id).value=f[key];byId(id).oninput=e=>{f[key]=e.target.value;if(key==='narrative')f.edited=true};
  }
  const copy=document.createElement('details');copy.className='deskFold';
  copy.innerHTML='<summary>'+t('分栏复制到官方表格','Copy into an official form')+'</summary><small>'+t('先核对受理范围，再自行粘贴并提交。','Confirm the right office before pasting and submitting yourself.')+'</small><div class="deskRow">'+tools.button('deskCopyRequest',t('复制请求','Copy requests'))+tools.button('deskCopyFacts',t('复制事实','Copy facts'))+'</div>';
  node.append(copy);
  for(const [key,field] of [['deskCopyRequest','deskRequest'],['deskCopyFacts','deskFacts']]){
   byId(key).onclick=async()=>{
    const input=byId(field);
    if(!input.value.trim())return tools.note(t('请先填写这一栏。','Complete the field first.'));
    try{await navigator.clipboard.writeText(input.value);tools.note(t('已复制，请自行核实后粘贴。','Copied. Check before pasting.'))}
    catch{input.select();tools.note(t('已选中文字，请手动复制。','Selected. Copy manually.'))}
   };
  }
  byId('deskEditRows').onclick=()=>select('files');
  byId('deskApplication').onclick=()=>{
   if(!f.requests.trim()||!f.narrative.trim())return tools.note(t('请先填写具体请求和事实，未知事项请标为待核实。','Enter requests and facts. Mark unknown details as pending.'));
   if(s.indexing||s.rows.some(r=>!r.name.trim()))return tools.note(t('请先完成目录整理，补全文件名。','Finish indexing and check the file names first.'));
   word(tools,'application',{requests:f.requests,narrative:f.narrative,evidence:s.rows.map(({name,source,date,purpose})=>({name,source,date,purpose}))});
  };
 }
 function research({node,s,d,note,current}){
  node.innerHTML=officePanel(d,/机构|機構|地址|入口|去哪|在哪|office/i.test(s.query||''))+
   '<h3>'+t('查政策与相似案例','Find policy and related cases')+'</h3><small>'+t('按所选地区查询官方动态与资料库，只用固定主题词访问外部站点。','Checks the regional index and official feeds. Only preset topics go to external sites.')+'</small>'+
   '<label id="extendLabel" '+(config?.web_search?'':'hidden')+'><input type="checkbox" id="deskExtend"> '+t('同时用 Tavily 搜索官方站点，只发送地区和预设主题词，可能消耗服务额度。','Also search official sites with Tavily. Sends only the region and preset topic. May use credits.')+'</label>'+
   '<div class="deskRow"><input id="deskQuery" maxlength="800" aria-label="'+t('争议主题','Topic')+'" placeholder="'+t('例如拖欠工资','e.g. unpaid wages')+'">'+button('deskSearch',t('联网核对','Check sources'),true)+'</div><div id="deskResults"></div>';
  const q=byId('deskQuery'),btn=byId('deskSearch');
  q.value=s.query??(latest(d)?.agent?.kind==='departure'?(d.jurisdiction==='HK'?'解僱通知期':'解除劳动合同'):'');
  q.oninput=()=>{s.query=q.value;s.result=null;text('deskResults','')};
  const show=a=>{
   if(a.state!=='results')return note(t('请明确一个争议主题，再试一次。','Name one specific issue and try again.'));
   const labels={web:t('扩展搜索','Tavily'),law:t('法规','Law'),guide:t('指引','Guide'),example:t('相似问题','Related question'),case:t('案例','Case'),headline:t('动态','Headline'),award:t('裁决','Decision'),news:t('公告','Release')};
   const host=byId('deskResults');
   const group=x=>['law','guide'].includes(x.kind)?'rules':['example','case','award'].includes(x.kind)?'cases':'other';
   const rows=a.rows.slice().sort((x,y)=>Number(x.state==='match')-Number(y.state==='match'));
   const groups={all:rows,rules:rows.filter(x=>group(x)==='rules'),cases:rows.filter(x=>group(x)==='cases'),other:rows.filter(x=>group(x)==='other')};
   const filters={all:t('全部','All'),rules:t('法规与指引','Rules'),cases:t('参考案例','Cases'),other:t('其他','Other')};
   const hits=items=>items.filter(x=>x.state==='match').length;
   const incomplete=!a.local&&(!a.paired||a.feed!=='fresh'||a.court==='unavailable'||groups.rules.some(x=>x.state!=='match'));
   const status=a.local?t('仅本地索引','Index only'):incomplete?t('部分待核','Partial'):t('已检索','Checked');
   const note=a.local?t('仅展示本地索引，官网正文待核。','Local index only. Verify the original pages.'):
    !hits(groups.rules)?t('请先核对法规原文，案例仅提供线索。','Check the original rules. Cases provide context only.'):
    t('已定位相关正文，请核对适用日期和条件。','Review the original dates and applicability.');
   const row=x=>{
    const matched=x.state==='match',local=x.state==='local',bad=!matched&&!local&&x.state!=='title';
    const state=matched?t('正文命中','Text match'):local?t('本地索引','Index only'):bad?t('正文待核','Verify text'):t('仅标题','Title only');
    return '<div class="deskRef"><div class="pjBar"><span class="pjPill '+(matched?'ok':bad?'bad':'local')+'">'+state+'</span><small>'+esc(labels[x.kind]||x.kind)+' · '+esc(x.date||a.checked)+'</small></div>'+
     link(x.url,x.title)+(matched?'<small>'+esc((x.matched||[]).join(' · '))+'</small>':'')+'</div>';
   };
   const render=key=>{
    const tabs=Object.keys(groups).filter(k=>k==='all'||groups[k].length);
    host.innerHTML='<div class="pjBar"><b>'+esc(a.terms[0])+'</b><span class="pjPill '+(a.local?'local':incomplete?'warn':'ok')+'">'+status+'</span></div>'+
     '<div class="pjCallout '+(incomplete?'warn':'')+'">'+studio.glyph(incomplete?'warn':'info')+'<div><b>'+note+'</b><small>'+esc(a.checked)+(a.cached?t(' · 近期缓存',' · Cached'):'')+'</small>'+
     (['unavailable','busy','disabled'].includes(a.extension)?'<small>'+t('外部搜索不可用，已保留官方来源。','External search unavailable. Official sources retained.')+'</small>':'')+
     (!a.local&&(a.feed!=='fresh'||a.court==='unavailable')?'<small>'+t('部分实时来源不可用。','Some live sources are unavailable.')+'</small>':'')+
     '</div></div><div class="pjFilters">'+tabs.map(k=>'<button type="button" data-filter="'+k+'" aria-pressed="'+(key===k)+'">'+filters[k]+' '+groups[k].length+'</button>').join('')+'</div>'+
     tabs.filter(k=>k!=='all'&&(key==='all'||k===key)).map(k=>'<div class="pjBar"><b>'+filters[k]+'</b><small>'+hits(groups[k])+'/'+groups[k].length+t(' 正文命中',' matched')+'</small></div><div class="pjList">'+groups[k].map(row).join('')+'</div>').join('')+
     '<small>'+t('检索只比对地区和主题词，不能确认法规效力或个案结论。','Topic matches do not establish legal effect or outcome.')+'</small>';
    host.querySelectorAll('[data-filter]').forEach(b=>b.onclick=()=>{
     render(b.dataset.filter);host.querySelector('[aria-pressed=true]').focus({preventScroll:true});
    });
   };
   render('all');
  };
  if(s.result)show(s.result);
  btn.onclick=async()=>{
   if(d.jurisdiction==='UNSET'||q.value.trim().length<2)return note(t('请先选择工作地区并填写主题。','Choose a region and enter a topic.'));
   note(t('正在核对官方资料…','Checking official sources…'));btn.disabled=q.disabled=true;text('deskResults','');
   s.query=q.value;s.result=null;
   try{
    const payload={region:d.jurisdiction,city:d.city||'',query:q.value};
    // A failed live request must not discard a slower local response.
    let finished=false;
    const local=workerFetch(root+'local',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal:AbortSignal.timeout(3000)})
     .then(r=>r.ok?r.json():null).then(a=>{
      if(a?.state!=='results')return null;
      const index={...a,local:true};
      if(!finished&&current()&&btn.disabled&&q.value===payload.query)show(index);
      return index;
     }).catch(()=>null);
    try{
     const r=await workerFetch(root+'research',{method:'POST',signal:AbortSignal.timeout(8500),headers:{'Content-Type':'application/json'},body:JSON.stringify({...payload,extend:!!config?.web_search&&byId('deskExtend').checked})});
     if(r.status===409){
      finished=true;
      if(current()){text('deskResults','');note(t('提到的地区与所选工作地不一致。请分地区查询。','Region mismatch. Check one region at a time.'))}
      return;
     }
     if(!r.ok)throw Error();
     const a=await r.json();finished=true;
     if(current()){note('');text('deskResults','');s.result=a;show(a)}
    }catch{
     finished=true;
     const index=await local;
     if(!current())return;
     if(index){s.result=index;show(index);note(t('官网未能读取，已保留本地索引。','Official lookup unavailable. Showing local entries.'))}
     else note(t('请检查网络，确认问题与工作地区一致。','Check connectivity and region.'));
    }
   }catch{note(t('查询未完成，请重试。','Search interrupted. Please retry.'))}
   finally{btn.disabled=q.disabled=false}
  };
 }

 function classify(name,excerpt=""){
  const groups=[
   [/解除|辞退|解僱|退工|终止|離職|裁员|離職|dismiss|termination/i,t('离职通知','Exit notice'),t('核实解除理由、通知与生效日','Check notice, reasons and date')],
   [/工资|薪资|薪酬|糧單|工資|pay.?slip|salary/i,t('工资记录','Pay record'),t('核实工资期、应发及扣款','Check pay period, gross pay and deductions')],
   [/流水|银行回单|銀行回單|銀行月結單|转账|轉賬|bank/i,t('银行记录','Bank records'),t('核实到账日期、付款方和实收金额','Check payment date, sender and amount')],
   [/考勤|打卡|加班|排班|attendance|overtime/i,t('出勤记录','Attendance'),t('核实工作日期、工时及排班','Check dates, shifts and hours')],
   [/合同|合約|offer|contract/i,t('用工文件','Terms'),t('核实用人单位及约定条款','Check employer and terms')],
   [/微信|聊天|邮件|電郵|chat|email|whatsapp/i,t('沟通记录','Correspondence'),t('核实沟通双方及承诺原文','Check parties and wording')]
  ];
  // A deposit may mention salary in the memo, but it is still a bank record.
  const identify=text=>groups.find(([pattern])=>pattern.test(text));
  return (identify(name)||identify(excerpt))?.slice(1)||[t('待分类','Unclassified'),''];
 }
 function table(lines,name){
  const quote=x=>'"'+String(x).replace(/^(\s*[=+\-@\t\r])/,"'$1").replaceAll('"','""')+'"';
  save(new Blob(['\ufeff'+lines.map(row=>row.map(quote).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}),name);
 }
 function csv(s){
  const labels=[t('编号','No.'),t('材料名称','Name'),t('候选日期','Date to verify'),t('来源','Source'),t('证明目的','Relevance'),t('识别依据','Basis')];
  const lines=s.rows.map((x,i)=>[i+1,x.name,x.date,x.source,x.purpose,x.basis]);
  table([labels,...lines],'BayLabor-evidence.csv');
 }
 function files(tools){
  const {node,s,note,current}=tools;
  node.innerHTML='<div class="indexIntro"><strong id="deskCount"></strong>'+
    '<small>'+t('支持 TXT、脱敏 PDF、DOCX 和图片，每份不超过 5 MB。','TXT, redacted PDFs, DOCX and images. Up to 5 MB each.')+'</small>'+
    '<label class="deskPick">＋ '+t('添加材料','Add files')+'<input type="file" id="deskFiles" multiple accept=".txt,.pdf,.docx,.png,.jpg,.jpeg"></label>'+
    '<label class="deskOpt"><input type="checkbox" id="deskRead"><span>'+t('同意上传脱敏 PDF、DOCX 和图片至本站识别','Allow this service to read redacted PDFs, DOCX and images')+'</span></label></div>'+
    '<div id="deskIndexed"><div id="fileFilters"><input type="search" aria-label="'+t('搜索材料','Search evidence')+'" placeholder="'+t('搜索文件名或证明目的…','Search names or relevance…')+'"><nav></nav><small role="status"></small></div>'+
    '<div class="deskRow">'+button('deskIndex',t('下载 Word 目录','Save Word'),true)+button('deskCsv',t('导出 CSV','Save CSV'))+'</div><ul class="deskItems"></ul>'+
    '<div class="deskRow">'+button('deskUse',s.d.jurisdiction==='HK'?t('带入调停准备单','Use for conciliation'):t('带入申请草稿','Use in draft'))+button('deskClean',t('清空目录','Clear index'))+'</div></div>';
  const pick=byId('deskFiles'),list=node.querySelector('ul');
  const total=document.createElement('span');total.id='deskFileTotal';total.className='pjPill local';
  byId('deskTitle').after(total);
  function render(){
   list.replaceChildren();
   text('deskCount',t('本机归类去重','Local index')+' · '+s.rows.length+' / 50 '+t('份','files'));
   text('deskFileTotal',s.rows.length+t(' 份材料',' files'));pick.disabled=!!s.indexing;byId('deskIndexed').hidden=!s.rows.length;
   for(const id of ['deskCsv','deskIndex','deskUse','deskClean'])byId(id).disabled=!!s.indexing||!s.rows.length;
   s.rows.forEach((r,i)=>{
    const el=document.createElement('details'),li=document.createElement('li');
    const category=r.category??=classify(r.name,r.source)[0];
    el.innerHTML='<summary><i>'+String(i+1).padStart(2,'0')+'</i><span><span></span><small></small></span><em class="pjPill '+(/工资|工資|Pay|銀行|银行|Bank/.test(category)?'ok':/沟通|溝通|Correspond/.test(category)?'warn':'local')+'">'+esc(category)+'</em></summary><small>'+esc(r.basis)+'</small>';
    const title=()=>{
     el.querySelector('summary span span').textContent=r.name;
     el.querySelector('summary small').textContent=r.purpose||[r.date,r.source].filter(Boolean).join(' · ');
    };
    title();
    for(const [key,label,len] of [['name',t('名称','Name'),240],['date',t('日期','Date'),32],['source',t('来源','Source'),120],['purpose',t('证明目的','Relevance'),220]]){
     const line=document.createElement('label'),field=document.createElement('input');line.textContent=label;
     field.maxLength=len;field.value=r[key];field.oninput=()=>{r[key]=field.value;title()};line.append(field);el.append(line);
    }
    const remove=document.createElement('button');remove.textContent=t('移除此条','Remove item');
    remove.onclick=()=>{s.rows.splice(i,1);render()};el.append(remove);li.append(el);list.append(li);
   });
   workbench.filters(list,s.rows);
   note(s.notice||'');
  }
  render();
  byId('deskCsv').onclick=()=>csv(s);
  byId('deskUse').onclick=()=>select('form');
  byId('deskClean').onclick=()=>{if(!confirm(t('清空这份目录和已编辑的信息？','Clear the index and edits?')))return;s.rows=[];s.notice='';render()};
  byId('deskIndex').onclick=async()=>{
   if(s.rows.some(r=>!r.name.trim()))return note(t('请补全材料名称','Check file names'));
   if(!confirm(t('将目录中的文字发送至本站生成 Word。请先核对来源并去掉个人信息。','Send index text to this service to make a Word file? Check and redact entries first.')))return;
   try{
    const r=await workerFetch(root+'index',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({lang:currentLang,evidence:s.rows.map(({name,source,date,purpose})=>({name,source,date,purpose}))})});
    if(!r.ok)throw Error();
    const blob=await r.blob();if(current())save(blob,'BayLabor-evidence.docx');
   }catch{note(t('生成失败，可改用本机 CSV。','Word export unavailable. Use local CSV.'))}
  };
  pick.onchange=async()=>{
   const selected=[...pick.files],read=byId('deskRead').checked;
   if(s.indexing||!selected.length)return;
   if(selected.length+s.rows.length>50){pick.value='';return note(t('合计最多 50 份。','50 files total.'))}
   s.indexing=true;render();
   let dup=0,skipped=0,unread=0;
   try{
    for(const [i,f] of selected.entries()){
     if(!current())break;
     note(t('正在整理','Indexing')+' '+(i+1)+' / '+selected.length);
     if(!f.size||f.size>5242880||!/\.(txt|pdf|docx|png|jpe?g)$/i.test(f.name)){skipped++;continue}
     const bytes=await f.arrayBuffer();
     const id=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))).join('.');
     if(s.rows.some(r=>r.id===id)){dup++;continue}
     let body='',basis=t('仅文件名，未读正文','File name only');
     if(/\.txt$/i.test(f.name)){
      body=new TextDecoder().decode(bytes.slice(0,48000));basis=t('TXT 前段','TXT excerpt');
     }else if(read&&current()){
      try{
       const fd=new FormData();fd.append('file',f,'material.'+f.name.split('.').pop());fd.append('lang',currentLang);
       const r=await workerFetch('/api/v3/worker/signing/extract',{method:'POST',body:fd,signal:AbortSignal.timeout(30000)});
       if(!r.ok)throw Error();
       const obj=await r.json();body=obj.text||'';
       if(!body.trim())throw Error();
       basis=obj.partial?t('部分正文','Partial text'):t('正文或 OCR','Text or OCR');
      }catch{unread++;basis=t('提取失败，仅按文件名','Unreadable. File name only.')}
     }
     if(!current())break;
     const [source,purpose]=classify(f.name,body.slice(0,12000));
     const match=(f.name+' '+body).match(/(20\d{2})[-.年_/](1[0-2]|0?[1-9])[-.月_/](3[01]|[12]\d|0?[1-9])(?!\d)/);
     let date=match?match[1]+'-'+match[2].padStart(2,'0')+'-'+match[3].padStart(2,'0'):'';
     if(date&&new Date(date).toISOString().slice(0,10)!==date)date='';
     s.rows.push({name:f.name.slice(0,240),id,date,category:source,source,purpose,basis,excerpt:body.slice(0,1200)});
    }
   }catch{skipped++;note(t('读取中断','Read interrupted'))}
   finally{
    s.rows.sort((a,b)=>(a.date||'~').localeCompare(b.date||'~')||a.name.localeCompare(b.name));
    s.indexing=false;pick.value='';
    s.notice=[t('已整理 '+s.rows.length+' 份',s.rows.length+' indexed'),dup&&t('重复 '+dup,dup+(dup===1?' duplicate':' duplicates')),skipped&&t('跳过 '+skipped,skipped+' skipped'),unread&&t('提取失败 '+unread,unread+' unreadable')].filter(Boolean).join(' · ');
    if(current())render();else if(ctx===s&&active==='files'&&modal.open)select('files');
   }
  };
 }
 function sources(a){
  const live=a.online_sources;
  if(live){
   const when=live.at?.slice(0,16).replace('T',' ')+' UTC+8';
   const headline=({matched:t('官方正文命中','Official text matched'),titles:t('仅找到标题线索','Headlines only'),empty:t('暂未找到匹配原文','No matching text'),busy:t('联网查询繁忙','Lookup busy')})[live.state]||t('联网未完成','Online check incomplete');
   const status=live.engine!=='off'?' · Exa '+(live.engine==='ok'?t('已查询','queried'):t('不可用','unavailable')):'';
   return '<details class="deskSources"><summary>'+headline+' · '+esc(t(live.city||live.region,({深圳:'Shenzhen',广州:'Guangzhou',北京:'Beijing',上海:'Shanghai',杭州:'Hangzhou'})[live.city]||live.region))+' · '+esc(studio.items(live.region==='HK',t)[live.topic]||t(live.label,live.topic||'Sources'))+'</summary>'+
    '<small>'+esc(when)+(live.cached?t(' · 近期缓存',' · Cached'):'')+status+'</small>'+
    (live.failed?'<small>'+t('部分来源未能读取','Some sources could not be read')+' · '+live.failed+'</small>':'')+
    live.items.map(x=>'<p>'+link(x.url,x.title)+'<small>'+(x.state==='match'?t('原文核对','Text checked')+' '+esc(x.at?.replace('T',' ')||''):t('仅标题','Title only')+(x.kind==='exa'?' · Exa':'')+' '+esc(x.publication||''))+'</small>'+(x.excerpt?'<span>'+esc(x.excerpt)+'…</span>':'')+'</p>').join('')+
    (a.legal_sources||[]).filter(x=>!live.items.some(i=>i.url===x.url)).map(x=>'<p>'+link(x.url,x.title)+'<small>'+t('本地索引','Local index')+' · '+esc(x.checked)+'</small></p>').join('')+
    '<small>'+t('只核对主题，检索时间不等于施行日期。请查看原文确认新旧规定及适用条件。','Topic match only. Check effective dates and applicability in the original.')+'</small></details>';
  }
  return '<details class="deskSources"><summary>'+t('查阅依据','Review sources')+' · '+esc(a.knowledge?.city||a.region)+'</summary>'+
   (a.legal_sources||[]).map(x=>'<p>'+link(x.url,x.title)+'<small>'+t('资料核对日','Checked')+' '+esc(x.checked)+'</small></p>').join('')+
   '<small>'+t('核对日期不代表施行日期，案例不等同于本案结论。','Check effective dates. Examples do not determine your outcome.')+'</small></details>';
 }
 // An answer arriving in split view invalidates the open report until reviewed.
 function refresh(d){
  if(!modal.open||!ctx||ctx.d!==d||d.busy||active!=='project')return;
  if(ctx.viewRevision!==[d.dossierVersion,d.messages.length].join('/'))select('project');
 }
 return {open,clear,route,card,sources,table,save,tabNames,groups,refresh};
})();
