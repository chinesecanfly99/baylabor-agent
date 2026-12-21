// One review surface. Private fields live in the current case, never in a connection URL.
const services=(()=>{
 const t=(cn,en)=>currentLang==='en'?en:L(cn);
 const names=()=>({bundle:t('咨询材料包','Case pack'),pay:t('工资与加班','Pay review'),timeline:t('证据时间线','Timeline'),letter:t('催付函','Payment letter'),employer:t('核查雇主','Employer check'),jobs:t('岗位与薪资','Vacancies'),resume:t('定制简历','Tailor CV'),monitor:t('政策跟踪','Policy alerts'),policy:t('法规案例报告','Research report')});
 const groups=()=>[[t('核对与整理','Review'),'pay','bundle'],[t('求职准备','Job search'),'employer','jobs'],[t('定制与跟踪','Prepare and track'),'resume','monitor']];
 function intent(s){
  if(!s||s.length>88||/不要|不用|无需|無需|不想|别|別|暂不|暫不|do not|don't|如何|怎么|为何|為何|[?？]|(?:说|說|回覆|回复)[：:]|\d{4}/i.test(s))return '';
  const cmd=s.trim().replace(/^(?:(?:请|請|帮我|幫我|給我|给我|小湾|小灣|我想|我要|生成|制作|製作|打开|打開|查找|查看|整理|写一份|出一份|导出|下載|下载|一份|一套|帮忙|直接|準備|准备|[，,\s]))+/,'');
  return Object.entries({
    bundle:/^(律师咨询|律師諮詢|咨询材料包|整套材料|法律咨询包|办事材料包|case pack)/i,
    timeline:/^(证据时间线|證據時間線|材料时间线|evidence timeline)/i,
    pay:/^(工资差额表|工资与加班|加班费明细|工资核对表|补偿测算表|工資差額表|加班費明細|pay review)/i,
    letter:/^(催薪函|催付函|工资催收函|工资催付函|工資催付函|payment letter)/i,
    employer:/^(查(?:一下|查)?(?:这家|這家|该|該)?(?:公司|企业|雇主|僱主)|查公司|查企业|查雇主|核查雇主|企业调查|入职背调|企业风险|公司背景|核查僱主|雇主核对|公司风险|employer check)/i,
    jobs:/^(找岗位|找工作|岗位推荐|岗位与薪资|薪资行情|招聘职位|找職位|職位推薦|vacancies|job search)/i,
    resume:/^(定制简历|优化简历|定制履历|定制履歷|求职简历|简历优化|訂製履歷|tailor (cv|resume))/i,
    policy:/^(法律分析报告|政策报告|法规案例报告|法律报告|深度检索|法規案例報告|research report)/i,
    monitor:/^(政策跟踪|政策监测|政策提醒|跟踪政策|監測政策|政策跟蹤|policy alerts)/i
  }).find(([,rx])=>rx.test(cmd))?.[0]||'';
 }
 const bytes=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
 const toggle=(id,label)=>'<label class="deskOpt"><input type="checkbox" id="'+id+'"><span>'+label+'</span></label>';
 function mountEngines(list){
  const wrap=byId('svcEngine');if(!wrap)return;
  wrap.innerHTML=(list||[]).filter(k=>['exa','tavily','brave','deepseek'].includes(k)).map(k=>toggle('engine-'+k,({exa:'Exa MCP',deepseek:'DeepSeek Search',tavily:'Tavily MCP',brave:'Brave Search'})[k])).join('');
  if(!wrap.innerHTML)wrap.textContent=t('暂未配置外部服务，仍可使用本地核对和官方来源。','No external provider. Local review and official sources remain available.');
 }
 const stateName=s=>({ok:t('完成','Ready'),unavailable:t('暂不可用','Unavailable'),fallback:t('本地备用','Local fallback'),busy:t('繁忙','Busy')})[s]||t('未完成','Incomplete');
 function result(tools,data,k){
  const {node,save,s,select}=tools,area=node.querySelector('#svcResult');
  const first=data.reports[0];
  const getButton=(where,label,fn,main=false)=>{
    const b=document.createElement('button');b.type='button';b.textContent=label;b.onclick=fn;
    if(main)b.className='deskMain';where.append(b);return b;
  };
  const {bar,panel}=studio.segments('svc',[
   ['Results',t('结果','Results'),data.reports.length],
   ['Files',t('文件包','Files'),data.files.length],
   ['Log',t('执行记录','Activity'),data.steps.length]
  ],t);
  const pay=data.reports.find(r=>r.sheets?.['月度工资']);
  const details=data.reports.map((r,i)=>'<details class="deskFold" '+(i?'':'open')+'><summary>'+esc(r.title)+'</summary>'+
    (r.summary&&r!==pay&&(pay||r!==first||r.summary.length>100)?'<p>'+esc(r.summary)+'</p>':'')+
    r.sections.map(x=>'<div class="deskRef"><b>'+esc(x.heading)+'</b>'+x.lines.map(l=>'<p>'+esc(l)+'</p>').join('')+'</div>').join('')+
    r.links.map(x=>x.url.startsWith('https://')?'<a href="'+esc(x.url)+'" target="_blank" rel="noopener noreferrer">'+esc(x.title)+' ↗</a>':'').join('')+'</details>').join('');
  const activity={build_timeline:t('证据排序','Timeline'),reconcile_pay:t('核对工资','Pay review'),tailor_resume:t('匹配岗位要求','Tailor CV'),compare_vacancies:t('对比岗位','Compare roles'),check_employer:t('核对雇主信息','Employer review'),prepare_consultation:t('整理咨询材料','Prepare consultation'),payment_letter:t('生成催付函','Prepare letter'),regional_policy:t('核查地区依据','Official sources'),office_directory:t('办事机构','Offices')};
  const trace=data.steps.map(x=>'<div class="deskRef"><div class="pjBar"><b>'+esc(activity[x.name]||x.name)+'</b><span class="pjPill '+(x.state==='ok'?'ok':'warn')+'">'+stateName(x.state)+'</span></div><small>'+
    [x.ms==null?'':x.ms+' ms',x.count==null?'':x.count+t(' 项',' items'),x.cached?t('缓存','cache'):''].filter(Boolean).join(' · ')+'</small></div>').join('');
  const partial=data.steps.some(x=>x.state!=='ok');
  const summary=first.summary&&first.summary.length<=100?first.summary:first.title;
  const head=pay?studio.topResult(data,{},pay.summary,t,names()[k]):
   '<div class="pjSummary"><div class="pjBar"><span>'+t('生成结果','Output')+'</span><span class="pjPill '+(partial?'warn':'ok')+'">'+
    (partial?t('部分待核','Partial'):t('已生成','Prepared'))+'</span></div><h3>'+esc(summary)+'</h3></div>';
  area.innerHTML=head+bar+
    panel(0,'<div id="svcDownloads" class="deskRow"></div>'+details)+
    panel(1,'<div id="svcAll" class="pjList"></div><div id="svcEdit"></div>')+
    panel(2,'<div id="svcTrace" class="pjList">'+trace+'</div>');
  const downloads=byId('svcDownloads');
  const zip=getButton(downloads,'',()=>save(new Blob([bytes(data.zip)],{type:'application/zip'}),'BayLabor-'+k+'.zip'),true);
  zip.id='svcZip';
  zip.innerHTML=studio.glyph('down')+t('整包下载','Download ZIP')+' ('+data.files.length+')';
  const adjust=getButton(downloads,t('修改资料','Edit inputs'),()=>tools.inputs(true));
  adjust.id='svcAdjust';
  studio.fileGroups(data,save,t,byId('svcAll'),(line,f)=>{
    if(/^CV-\d+\.pdf$/.test(f.name)){
     getButton(line,t('带到邮件','Attach to draft'),()=>{
      if(!confirm(t('这是一份待核对的简历。放入邮件草稿并替换已有附件？不会发送。','Attach this CV draft and replace any attachment? No email is sent.')))return;
      s.mail.forJob=true;s.mail.job=!s.mail.body;select('mail');
      const file=new File([bytes(f.base64)],f.name,{type:'application/pdf'}),transfer=new DataTransfer();transfer.items.add(file);
      byId('mailFile').files=transfer.files;byId('mailFile').dispatchEvent(new Event('change'));s.mail.unfinished=s.mail.file;
     });
    }
  });
  if(k==='letter'||data.reports.some(x=>x.payment_letter||x.title==='工资核对与催付函')){
    getButton(downloads,t('转为邮件草稿','Prepare email'),()=>{
      const r=data.reports.find(x=>x.payment_letter||x.title==='工资核对与催付函');
      if(s.mail.body&&!confirm(t('替换当前邮件正文并移除附件？','Replace your draft and remove its attachment?')))return;
      Object.assign(s.mail,{subject:r.title,body:[r.summary,...r.sections.flatMap(x=>[x.heading,...x.lines])].join('\n'),file:null,forJob:false,job:false});select('mail');
    });
  }
  if(k==='jobs')getButton(downloads,names().resume,()=>select('resume'));
  if(k==='timeline')getButton(downloads,names().bundle,()=>select('bundle'));
  studio.editor(tools,byId('svcEdit'),data.reports);
  studio.bindTabs(area);
  tools.results=()=>{
   byId('svcForm').hidden=true;area.hidden=false;
   tools.dock(zip,adjust);
   if(downloads.childElementCount){
    const links=node.querySelector('.relatedTools');
    if(links){
     for(const item of [...downloads.children]){
      item.dataset.outputLink='';links.append(item);
     }
    }
   }
   node.querySelectorAll('[data-output-link]').forEach(b=>b.hidden=false);
   node.closest('.deskPage').scrollTop=0;
   byId('svcTabResults').focus({preventScroll:true});
  };
  tools.results();
 }
 function draw(k,tools){
  const {node,button,current,d,s,note,select,view}=tools,hk=d.jurisdiction==='HK';
  if(!['PRC','HK'].includes(d.jurisdiction)){node.textContent=t('请先在首页选择工作地区。','Choose a work region on the home page first.');return}
  if(k==='monitor'){watch(tools);return}
  s.inputs??={};
  const values=s.inputs;
  if(s.revision!==d.dossierVersion){s.revision=d.dossierVersion;values.facts=view?.notes||'';values.rows='';values.standard=false}
  const field=(key,label,hint='',rows=0,limit=3000)=>'<label>'+label+(rows?'<textarea rows="'+rows+'"':'<input type="text"')+' id="svc-'+key+'" data-svc="'+key+'" maxlength="'+limit+'" placeholder="'+esc(hint)+'" autocomplete="off">'+(rows?'</textarea>':'')+'</label>';
  const fold=(name,body)=>'<details class="deskFold"><summary>'+name+'</summary>'+body+'</details>';
  const wages=field('rows',t('每行一个月份，用空格隔开','One month per line, space separated'),hk?'2026-10 10000 7000 90 3':'2026-10 10000 7000 60 3 2 1',3,2500)+
    '<small>'+t('月份、同口径应付、已付。仅核对差额可只填这三项。','Month, expected, paid on the same basis. These three fields suffice.')+' '+(hk?t('再选填约定加班时薪、时数。金额为港元。','Optional agreed overtime rate and hours in HKD.'):t('可再填时薪、工作日延时、休息日未补休时数、法定休假日时数。金额为人民币。','Optional hourly base, weekday, uncompensated rest-day and statutory holiday hours in CNY.'))+'</small>'+
    (hk?'':toggle('svcStd',t('使用标准工时情景测算加班费','Apply standard-hours overtime assumptions')));
  const evidence='<div class="deskRow">'+button('svcEvidence',t('整理证据','Organise evidence')+' · '+s.rows.length)+'</div>'+
   (s.rows.length?toggle('svcExcerpt',t('同时将每份已识别正文的前 1200 字发至本站查找差异。请先脱敏。','Include the first 1,200 recognised characters per item for discrepancy checks on this site. Redact first.')):'');
  const query=field(k==='bundle'?'bundleQuery':'query',t('争议主题','Topic'),t('例如拖欠工资、违法解除','For example, unpaid salary'),0,400);
  const cv=field('cv',t('本人经历（请先脱敏）','Your experience (redacted)'),t('一行一段真实经历','One real experience per line'),5,12000);
  let html='';
  if(k==='employer'){
    html=field('employer',t('单位登记全称','Registered company name'),t('请填完整公司名称','Use a full legal name'),0,80)+field('signer',t('签约主体（选填）','Contracting party (optional)'),' ',0,80)+
     fold(t('我遇到的情况','Concerns'),[['advance',t('要求先交费','Upfront fee')],['personal',t('个人收款','Personal account')],['identity',t('扣留证件','ID held')],['vague',t('待遇只有口头承诺','Verbal pay terms')]].map(([id,l])=>toggle('flag-'+id,l)).join(''));
  }else if(k==='jobs'){
    const tracks=['tech','operations','sales','finance','design','education','medical','engineering'],trackLabels=currentLang==='en'?['Software','Operations','Sales','Finance','Design','Education','Healthcare','Engineering']:L('软件开发 运营行政 销售 财务 设计 教育 医疗 工程').split(' ');
    html='<small>'+(hk?t('查询香港政府职位，按职位名称和经历匹配。','Search HK government vacancies using role and experience.'):t('内地支持对比自填职位，展开外部检索可找官方招聘线索。','Compare supplied jobs or opt in to search for official hiring notices.'))+'</small><label>'+t('求职方向','Job family')+'<select id="svc-track" data-svc="track">'+tracks.map((v,i)=>'<option value="'+v+'">'+trackLabels[i]+'</option>').join('')+'</select></label>'+field('listings',t('已有职位（选填，每行一份）','Optional listings, one per line'),t('岗位 | 单位 | 月薪 | 截止日期','Role | Employer | Monthly pay | Deadline'),3,6000)+fold(t('按经历匹配','Match experience'),cv);
  }else if(k==='resume'){
    html=field('targets',t('目标岗位和要求，最多三行','Up to three role descriptions'),t('每行一个岗位，例如 Python 开发，自动化测试','One role per line'),3)+cv+
     '<small>'+t('按岗位重新排列你的原文。仅保留相关经历，下载后补齐姓名和联系方式。','Reorders your supplied lines for each role. Add contact details offline.')+'</small>';
  }else if(k==='timeline')html=evidence;
  else if(k==='pay')html=wages;
  else if(k==='policy')html=query;
  else html=field('facts',t('经过和诉求','Facts and objective'),t('核对本轮带入的事实，补充需要解决的问题','Review current facts and describe your objective'),4)+
    (k==='bundle'?evidence+fold(t('同时核对法规与案例','Check official sources'),query):'')+fold(t('同时核对工资差额','Reconcile pay'),wages);
  if(k==='bundle'&&s.form?.version===d.dossierVersion&&s.form.requests?.trim()&&s.form.narrative?.trim()&&!d.isSampleDemo){
    html+=toggle('svcApply',hk?t('同时附上已填写的调停准备单','Include the completed conciliation notes'):t('同时附上已填写的仲裁申请书草稿','Include the completed arbitration draft'))+fold(t('复核申请内容','Review draft'),'<p>'+esc(s.form.requests)+'</p><p>'+esc(s.form.narrative)+'</p>');
  }
  if(['policy','employer','jobs'].includes(k)){
   html+=fold(t('外部检索（选填）','Optional external search'),'<small>'+t('勾选后仅发送','Share only ')+(k==='employer'?t('单位登记全称和地区','the registered name and area'):t('地区和预设主题词','region and preset terms'))+t('，可能消耗服务额度。仅采纳官方域名的标题链接。',' with selected providers. Usage may count. Only official links are shown.')+'</small><div id="svcEngine"></div>');
  }
  node.innerHTML='<div id="svcForm">'+html+'<small class="svcNote">'+t('生成时提交以上内容至本站。文书为中文草稿，请核对后使用。','Submit these details to this service to prepare drafts in Chinese. Check before use.')+'</small><div class="deskRow">'+button('svcRun',t('生成并预览','Generate preview'),true)+
   '</div></div><div id="svcResult" hidden></div>';
  const run=byId('svcRun'),form=byId('svcForm'),area=byId('svcResult');
  const back=document.createElement('button');
  back.type='button';back.id='svcResume';back.textContent=t('返回结果','View results');
  back.onclick=()=>tools.results?.();
  tools.inputs=canReturn=>{
   form.hidden=false;area.hidden=true;
   node.querySelectorAll('[data-output-link]').forEach(b=>b.hidden=true);
   tools.dock(run,canReturn?back:null);
   node.closest('.deskPage').scrollTop=0;
   if(canReturn)form.querySelector('[data-svc],button')?.focus({preventScroll:true});
  };
  tools.inputs(false);
  if(byId('svcEngine'))mountEngines(tools.engines);
  if(byId('svcEvidence'))byId('svcEvidence').onclick=()=>select('files');

  if(byId('svcStd'))byId('svcStd').checked=!!values.standard;
  node.querySelectorAll('[data-svc]').forEach(el=>{
   if(Object.hasOwn(values,el.dataset.svc))el.value=values[el.dataset.svc];
   else if(el.dataset.svc==='query'&&k==='policy')el.value=s.query||'';
   else if(el.dataset.svc==='cv'&&!d.jobResume?.example)el.value=d.jobDrafts?.resume||'';
  });
  if(byId('svc-rows')?.value&&k!=='pay')byId('svc-rows').closest('details').open=true;
  if(byId('svc-bundleQuery')?.value)byId('svc-bundleQuery').closest('details').open=true;
  const sync=()=>{
   node.querySelectorAll('[data-svc]').forEach(el=>values[el.dataset.svc]=el.value);
   if(byId('svcStd'))values.standard=byId('svcStd').checked;
   if(tools.results){
    tools.results=null;area.replaceChildren();back.remove();
    node.querySelectorAll('[data-output-link]').forEach(b=>b.remove());
    tools.dock(run);
   }
  };
  if(k==='pay')monthlyPay(byId('svc-rows'),hk,t);
  form.oninput=sync;
  byId('svcRun').onclick=async e=>{
   sync();
   if(s.indexing)return note(t('请等待目录整理完毕。','Wait for indexing.'));
   const payload={region:d.jurisdiction,city:d.city||'',kind:k,lang:currentLang};
   if(['pay','letter','bundle'].includes(k)){
    if(d.dossier_id&&d.dossierVersion){payload.dossier_id=d.dossier_id;payload.version=d.dossierVersion}
    if(k==='pay'&&byId('svc-rows').value.includes('—'))return note(t('请补全月份、金额并检查数字格式。','Complete the month and check your figures.'));
    payload.standard=!!values.standard;
    if(k!=='pay')payload.summary=values.facts||'';
    payload.wages=[];
    for(const line of (values.rows||'').split('\n').filter(x=>x.trim())){
     const a=line.trim().split(/[\s，,]+/);
     if(![3,hk?5:7].includes(a.length)||!a.slice(1).every(v=>/^\d+(\.\d+)?$/.test(v)))return note(t('请按提示填写每月金额及完整加班列。','Check the columns and amounts.'));
     if(!hk&&a.length===7&&!payload.standard)return note(t('请确认标准工时适用，或仅填前三项。','Confirm standard hours or fill only three columns.'));
     const [period,due,paid,hourly,weekday,rest,holiday]=a;
     payload.wages.push({period,due,paid,hourly,weekday,rest,holiday});
    }
   }
   if(['bundle','timeline'].includes(k)){
    const read=byId('svcExcerpt')?.checked;
    payload.evidence=s.rows.map(({name,source,date,purpose,basis,excerpt})=>({name,source,date,purpose,basis:read?basis:t('仅目录','Index only'),excerpt:read?excerpt:''}));
   }
   if(k==='employer')Object.assign(payload,{employer:values.employer.trim(),signer:values.signer,flags:['advance','personal','identity','vague'].filter(v=>byId('flag-'+v).checked)});
   if(k==='jobs')Object.assign(payload,{track:values.track,cv:values.cv,listings:values.listings});
   if(k==='resume')Object.assign(payload,{targets:values.targets,cv:values.cv});
   if(k==='policy')payload.query=values.query.trim();
   if(k==='bundle'){
    payload.query=values.bundleQuery.trim();
    if(byId('svcApply')?.checked)Object.assign(payload,{requests:s.form.requests,narrative:s.form.narrative});
   }
   const engines=Array.from(node.querySelectorAll('#svcEngine input:checked'),x=>x.id.slice(7));
   if(engines.length){
    if(!confirm(t('允许以下服务进行本次公开查询？','Allow this public search?')+'\n'+engines.join(' · ')+'\n'+(payload.employer||payload.city||payload.region)+' · '+(payload.track||t('仅预设关键词','Preset terms only'))))return;
    payload.engines=engines;payload.consent=true;
   }
   const version=d.dossierVersion,fields=[run,...node.querySelectorAll('button,input,textarea,select')];fields.forEach(x=>x.disabled=true);
   note(t('正在调用工具并核对结果…','Preparing and reviewing…'));
   try{
     const r=await workerFetch('/api/v3/worker/desk/run',{method:'POST',headers:{'Content-Type':'application/json'},signal:AbortSignal.timeout(25000),body:JSON.stringify(payload)});
     const data=await r.json();
     if(!current())return;if(version!==d.dossierVersion)return note(t('案卷已更新，请重新核对。','Case changed. Review again.'));
     if(!r.ok){
       const labels={company:t('请填写单位登记全称。','Enter a complete registered name.'),resume:t('请补充目标岗位和本人经历。','Add target roles and experience.'),evidence:t('请先整理至少一份证据。','Index at least one item.'),pay:t('请提供月度数字，或在对话里完成离职核算。','Add pay records or finish the exit check in chat.'),topic:t('请明确争议主题。','Specify one issue.')};
       return note(r.status===409?t('地区或案卷状态有变化，请先回对话核实。','Check case and region in chat.'):labels[data.detail]||t('请核实输入、金额、月份和工作地区后再试。','Check the values, month and region.'));
     }
     note('');result(tools,data,k);
   }catch{note(t('处理未完成，可稍后重试或分项办理。','Retry or run each task separately.'))}
   finally{fields.forEach(x=>x.disabled=false)}
  };
 }

 // Only public area and URLs are retained with explicit consent. No case text or server subscription.
 const watchKey=d=>['bay.watch.1',spaceTag,d.jurisdiction,d.city||''].join('.');
 const readWatch=d=>{try{return JSON.parse(localStorage.getItem(watchKey(d))||'null')}catch{return null}};
 const pending=new Set();
 async function check(d,force=false){
  const w=readWatch(d),key=watchKey(d);
  if(!w||pending.has(key)||document.hidden||!caseIsActive(d)||(!force&&Date.now()-w.ts<900000))return;
  pending.add(key);
  try{
   const r=await workerFetch('/api/public/news',{signal:AbortSignal.timeout(10000)});
   const a=(await r.json())[d.jurisdiction==='HK'?'hk':'cn'];
   if(!caseIsActive(d)||watchKey(d)!==key||readWatch(d)?.id!==w.id)return;
   if(!r.ok||a?.state!=='fresh')throw Error();
   const allowed=d.jurisdiction==='HK'?'www.news.gov.hk':'www.gov.cn';
   const list=a.items.filter(x=>x.url.startsWith('https://'+allowed+'/')).slice(0,15);
   const recent=w.ts?list.filter(x=>!w.urls.includes(x.url)):[];
   const updated={...w,ts:Date.now(),urls:list.map(x=>x.url),list,news:recent.length?recent.map(x=>x.url):w.news,error:false};
   localStorage.setItem(key,JSON.stringify(updated));
   if(recent.length)showToast(t('工作地区有新动态。输入“政策跟踪”查看。','New headlines. Type “policy alerts” to review.'));
  }catch{
   if(watchKey(d)===key&&readWatch(d)?.id===w.id)try{localStorage.setItem(key,JSON.stringify({...w,ts:Date.now(),error:true}))}catch{}
  }finally{pending.delete(key)}
 }
 function watch({d,node,current,button,note,dock}){
   const draw=()=>{
     if(!current())return;
     dock();
     const w=readWatch(d);
     node.innerHTML='<div class="deskBox"><div class="pjBar"><b>'+t('跟踪','Watch ')+(d.jurisdiction==='HK'?t('香港政府劳工动态','Hong Kong government employment news'):t('内地国家级就业与劳动政策','national Mainland employment policy'))+'</b><span class="pjPill '+(w?'ok':'local')+'">'+(w?t('已开启','Active'):t('未开启','Off'))+'</span></div>'+
      '<small>'+t('开启后只在本机保存地区和公开标题链接。页面前台每 15 分钟检查一次，重新打开时补查。仅提示新标题，法规效力请核实原文。','Store public headlines locally. Check every 15 minutes in the foreground and on return. Verify effective dates.')+'</small></div>'+
      '<div class="deskRow">'+button('svcWatch',w?t('停止并清除','Stop and clear'):t('开启跟踪','Start monitoring'),!w)+(w?button('svcRefresh',t('立即检查','Refresh')):'')+'</div>'+
      (w?.error?'<p>'+t('动态源暂不可用，已保留上次结果。','Feed unavailable. Previous results retained.')+'</p>':'')+
      (w?.ts?'<small>'+t('上次检查','Last check')+' · '+esc(new Date(w.ts).toLocaleString())+'</small>':'')+
      (w?.list||[]).filter(x=>/^https:\/\/(?:www\.news\.gov\.hk|www\.gov\.cn)\//.test(x.url)).map(x=>'<div class="deskRef"><small>'+esc(x.date)+' '+(w.news?.includes(x.url)?t('新','New'):'')+'</small><a target="_blank" rel="noopener noreferrer" href="'+esc(x.url)+'">'+esc(x.title)+' ↗</a></div>').join('');
     continuity.daily(node,d.jurisdiction);
     const sync=async()=>{note(t('核对官方动态…','Checking headlines…'));await check(d,true);note('');draw()};
     if(w)byId('svcRefresh').onclick=sync;
     if(w)byId('svcRefresh').className='deskMain';
     dock(byId('svcRefresh'),byId('svcWatch'));
     byId('svcWatch').onclick=async()=>{
      try{
       if(w){localStorage.removeItem(watchKey(d));draw();return}
       localStorage.setItem(watchKey(d),JSON.stringify({id:crypto.randomUUID(),ts:0,urls:[],list:[],news:[]}));
       await sync();
      }catch{note(t('本机存储不可用。','Storage unavailable.'))}
     };
   };
   draw();
 }
 function poll(){if(document.hidden)return;const d=localDossiers[activeDossierId];if(d&&d.jurisdiction!=='UNSET')check(d)}
 setInterval(poll,60000);
 document.addEventListener('visibilitychange',poll);
 window.addEventListener('pageshow',poll);
 return {names,groups,intent,draw,mountEngines};
})();
