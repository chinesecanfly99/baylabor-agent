// State belongs to the active dossier. Only a deliberate save retains signing excerpts.
const bayAgent=(()=>{
 const prefix=()=>'bay.agent.1.'+spaceTag+'.';
 const skillsKey=()=>'bay.skills.1.'+spaceTag;
 const names=()=>({
  term_diff:tr('对照版本与条款','比較版本與條款','Compare versions and terms'),
  exit_sheet:tr('生成离职核对单','整理離職核對單','Build exit checklist'),
  brief:tr('准备签前面谈','準備簽署前面談','Prepare for HR'),rewrite:tr('重写询问稿','重寫查詢稿','Rebuild draft'),
  recall:tr('恢复本案进度','恢復個案進度','Resume case'),
  worker:tr('明确目标','釐清目標','Clarify goal'),sign:tr('签约前核对','簽署前核對','Before signing'),
  compare:tr('对照多份材料','對照多份文件','Compare sources'),clauses:tr('筛查合同条款','檢查合約條款','Check clauses'),
  extract:tr('定位关键原句','找出關鍵原文','Locate excerpts'),calculate:tr('计算两种年薪','計算兩種年薪','Compare annual pay'),
  lookup:tr('检索本地官方资料库','搜尋本機官方資料庫','Search local official index'),draft:tr('拟写 HR 询问稿','草擬 HR 查詢','Draft HR message'),
  ask:tr('等待补充','等待補充','Await input'),finish:tr('完成任务','完成任務','Finish'),review:tr('复核执行结果','覆核執行結果','Verify results'),
  pay_pack:tr('整理咨询清单','整理諮詢清單','Prepare consultation checklist'),
  departure:tr('离职权益核算','離職權益核算','Exit terms'),paycheck:tr('工资核对','薪金核對','Pay check'),
  offers:tr('比较两个岗位','比較兩個職位','Compare jobs'),resume:tr('匹配求职方向','配對求職方向','Match job skills'),
  rank:tr('选择求职方向和练习','選擇求職方向及練習','Prioritise a career track'),coach:tr('谈判演练','談判演練','Rehearse with HR'),planner:tr('模型规划','模型規劃','Planner'),region:tr('工作地区','工作地區','Region'),
  screen:tr('文档安全检查','文件安全檢查','Screen content'),external:tr('外部操作','外部操作','External action')
 });
 function modes(){return {live:tr('模型规划','模型規劃','Model planned'),rules:tr('规则模式','規則模式','Rules only'),
  mixed:tr('模型规划 · 部分规则接管','模型規劃 · 部分規則接手','Model + rules fallback'),
  fallback:tr('模型未完成规划 · 规则接管','模型未完成規劃 · 規則接手','Planner unavailable · rules fallback')}}
 // Only the terminal result can enter the case. Never replay an interrupted POST.
 async function consume(response,d,epoch){
  if(!response.headers.get('content-type')?.includes('ndjson'))return response.json();
  const progress={events:[],current:null};
  let result;
  await readReports(response,f=>{
   if(result||f.type==='error')throw Error('Invalid agent stream');
   if(f.type==='result'){
    personalAI.settled(response,f.ai_status);
    if(!f.data?.agent_report||f.data.dossier_id!==d.dossier_id)throw Error('Unexpected result');
    result=f.data;return;
   }
   if(epoch!==d.agentEpoch||localDossiers[d.dossier_id]!==d)return;
   if(f.type==='step')progress.events.push(f.event);
   else if(!['start','planning','running'].includes(f.type))throw Error('Unknown frame');
   progress.current=f;d.progress=progress;
   if(caseIsActive(d))paintProgress(d);
  });
  if(!result)throw Error('Incomplete agent stream');
  return result;
 }
 function paintProgress(d){
  if(!d.progress||!d.busy)return;
  const target=byId('working'),n=names(),{events,current:f}=d.progress,e=f.event,last=events.at(-1);
  const heading=f.type==='planning'?(f.phase==='review'?tr('模型复核','模型覆核','Model review'):n.planner):
   e?n[e.tool]:tr('梳理任务','整理任務','Reading the task');
  const line=document.createElement('strong'),detail=document.createElement('small');
  const owner={model:tr('模型','模型','Model'),guard:tr('程序','程式','Check'),rules:tr('规则','規則','Rules')}[e?.by];
  line.textContent=(owner?owner+' · ':'')+heading+(f.type==='step'?'':'…');
  const list=[];
  if(events.length)list.push(tr('已执行','已執行','Activity')+' · '+events.slice(-3).map(x=>n[x.tool]).join(' → '));
  const prev=e?.instead_of||e?.revised_from;
  if(prev)list.push(tr('调整计划','調整計劃','Revised')+' · '+n[prev]+' → '+n[e.instead_of?e.tool:e.then[0]]);
  else if(last?.status==='retry'||last?.status==='failed')list.push(tr('工具未通过，调整计划','工具未通過，調整計劃','Tool failed, replanning'));
  else if(last?.then?.length&&f.type!=='running')list.push(tr('预计下一步','預計下一步','Next')+' · '+n[last.then[0]]);
  detail.textContent=list.join('　');
  target.replaceChildren(line,detail);
 }
 function trace(a){
  const f=a.workflow;
  const detail=f?'<div class="workflow">'+[
   [tr('感知交互','感知互動','Input'),f.intake==='file'?tr('已提取材料','已提取資料','Extracted text'):tr('文字','文字','Text')],
   [tr('推理规划','推理規劃','Planning'),f.plans?tr('采纳模型动作','採用模型動作','Model actions')+' × '+f.plans:tr('程序规则','程式規則','Rules')],
   [tr('记忆','記憶','Memory'),tr('前文轮次','之前回合','Prior turns')+' '+f.prior_turns+' · '+tr('偏好工具记录','偏好工具記錄','Tool history')+' '+f.preference_records],
   [tr('工具调度','工具調度','Dispatch'),f.operations+tr(' 次操作',' 次操作',' actions')+' · '+tr('本轮处理','本輪處理','Turn')+' '+f.elapsed_ms+' ms']
  ].map(([k,v])=>'<small><b>'+k+'</b>　'+esc(v)+'</small>').join('')+'</div>':'';
  const n=names(),who={guard:tr('程序','程式','Check'),rules:tr('规则','規則','Rule'),model:tr('模型','模型','Model')};
  const status={unclear:tr('补足待确认条件','補充待確認條件','Clarify open terms'),wrong_priority:tr('恢复首要问题','恢復首要問題','Restore priority'),unsupported:tr('去除无依据内容','移除無依據內容','Remove unsupported text'),template:tr('措辞未通过，改用模板','措辭未通過，改用範本','Wording rejected, template used'),conflict:tr('发现冲突','發現衝突','Conflict'),empty:tr('未找到匹配项','未有相符資料','No match'),retry:tr('未通过，重新规划','未通過，重新規劃','Failed, replan'),
   failed:tr('已停止重试','已停止重試','Stopped retrying'),partial:tr('部分未完成','部分未完成','Partial'),blocked:tr('已拦截','已攔截','Blocked'),
   missing:tr('资料不足','資料不足','Missing data'),budget:tr('已到调用上限','已達呼叫上限','Limit reached'),invalid:tr('拒绝无效动作','拒絕無效動作','Rejected invalid action'),unavailable:tr('不可用','無法使用','Unavailable')};
  const roles=(a.model_steps||[]).map(step=>'<small>'+esc(step.role==='execution'?tr('执行','執行','Execution'):tr('交互','互動','Conversation'))+' · '+esc(step.model||'—')+' · '+step.ms+' ms'+(step.status==='accepted'?'':tr(' · 未采用',' · 未採用',' · Not used'))+'</small>').join('<br>');
  return '<details class="bayTrace"><summary>'+tr('查看执行记录','查看執行記錄','Activity')+' · '+a.events.length+'</summary>'+detail+roles+'<ol>'+a.events.map(e=>
   '<li><small>'+who[e.by]+(e.requested_by==='model'?tr(' · 模型要求修订',' · 模型要求修訂',' · Model requested edit'):'')+(e.phase==='review'?tr('复核','覆核',' review'):'')+'</small> '+(e.instead_of?'<s>'+esc(n[e.instead_of])+'</s> → ':'')+esc(n[e.tool])+(status[e.status]?' · '+status[e.status]:'')+
   (e.revised_from?'<div>'+tr('调整计划','調整計劃','Revised plan')+' · <s>'+esc(n[e.revised_from])+'</s> → '+esc(n[e.then[0]])+'</div>':'')+
   (e.then?.length?'<div>'+tr('预计下一步','預計下一步','Plan')+' · '+e.then.map(k=>esc(n[k])).join(' → ')+'</div>':'')+'</li>').join('')+'</ol></details>'
 }
 function gaps(a){
  const sources=(a.state.pending_sources||[]).map(k=>crossNames()[k]).join(' / ');
  const q={
   pay_source:tr('这条补充可能改变金额。请注明是 HR、Offer 还是合同中的说法，例如“HR 说额外两薪按绩效发放”。','這項資料可能改變金額。請註明是 HR、聘書還是合約中的說法，例如「HR 話額外兩薪按績效發放」。','This may change the estimate. Label the source, for example “HR says extra pay depends on performance”.'),
   update:tr('新说法涉及已提交的材料，暂不计算。请点「核对或更正」确认下列原文。','新說法涉及已提交的文件，暫不計算。請點「核對或更正」確認以下原文。','New information affects existing sources. Calculation paused. Use Edit sources to confirm the text. ')+sources,
   sources:tr('能贴出最拿不准的那句承诺或合同原文吗？可直接写“HR 说…”或“合同写…”。','可以貼出最有疑問的承諾或合約原文嗎？可直接寫「HR 話…」或「合約寫…」。','Paste a promise or clause. Start with “HR said…” or “Contract says…”.'),
   contract:tr('请补充对应的合同原文或附件。','請補充相應的合約原文或附件。','Please add the matching contract wording.'),
   wording:tr('未定位到关键条款。请贴出相关原文。','未找到關鍵條款。請貼出相關原文。','No relevant clause found. Paste the exact wording.'),
   UNSET:tr('实际工作地在哪里？确认后再选地区资料和币种。','實際工作地在哪裏？確認後再選地區資料和幣種。','Where will you work? This affects currency and reference sources.'),
   conflict:tr('地区或币种有冲突。请核对材料和地区选择，已暂停金额推算。','地區或幣種有衝突。請核對文件及地區選擇，已暫停金額推算。','Region or currency conflict. Check the sources and region before calculating.'),
   conditions:tr('有条件或不明确的发薪安排，暂不计算。请核实哪些月份固定发放，哪些取决于考核。','有條件或未明確的發薪安排，暫不計算。請確認哪些屬固定薪金、哪些視乎考核。','Calculation paused. Confirm which payments are fixed and which depend on performance or other conditions.'),
   amounts:tr('请确认两边的月薪及固定发薪月数。如基数相同，可回复“两边月薪都是…元”。','請分別補充兩邊明確的月薪及固定發薪月數。範圍或有條件的花紅暫不計入。','Confirm each monthly rate and fixed months. Ranges and conditional bonuses are excluded.'),
   written:tr('请 HR 在签署前书面确认差异，并标出适用条款。','簽署前請 HR 書面確認差異及適用條款。','Ask HR to reconcile the difference in writing before signing.'),
   goal:tr('我能帮你处理求职和工作中的事。最近发生了什么？说说对方的原话，或者你最想争取的结果。','我可以陪你處理求職和工作上的事。最近發生了甚麼？可以說說對方的原話，或你最想爭取的結果。','I can help with a job search or a situation at work. What happened, or what outcome would you like?'),
   skills:tr('能补充用过的工具和一项具体项目吗？','可以補充用過的工具和一個項目嗎？','Which tools did you use on a recent project?'),
   offers:tr('请用 A 和 B 分别标出两份工作条件。','請用 A 和 B 分別列出兩份工作條件。','Label the two jobs A and B.'),
   retry:tr('有工具未完成，请核对材料后重试。','有工具未完成，請核對文件再試。','A tool failed. Check the sources and retry.'),
   blocked:tr('已停止执行。不会发送、发帖或付款。请移除材料中的指令，或只要求起草。','已停止執行。不會傳送、發帖或付款。請移除文件內的指令，或只要求草擬。','Stopped. Nothing was sent, posted or paid. Remove embedded commands or ask for a draft only.')
  };
  return a.missing.filter(k=>q[k]).map(k=>'<p class="bayGap">'+q[k]+'</p>').join('')
 }
 function quote(a,r){
  const name=r.source==='statement'?tr('共同基数','共同基數','Shared rate'):crossNames()[r.source],via=(r.source==='statement'||a.state.reported.includes(r.source))?tr('转述','轉述','Reported'):tr('原文','原文','Text');
  return '<div class="bayQuote"><small>'+via+' · '+name+' · L'+r.line+'</small><q>'+esc(r.quote)+'</q></div>'
 }
 function finding(a,r,i){
  const [title,risk]=crossTopics()[r.topic];
  const label={...crossStateNames(),priority:tr('需确认','需確認','Check'),months:tr('发薪月数不一致','發薪月數不一致','Pay months differ'),ambiguous:tr('薪数或条件待核实','薪數或條件待核實','Check pay conditions')};
  const note=r.state==='months'?tr('额外几个月的工资是否固定发放，材料说法不一。先确认条件和发放日期。','額外月份是否固定發放仍有分歧。先核對條件及發放日。','Confirm which extra months are guaranteed and when they are paid.'):risk;
  return '<details class="bayFinding" '+(!i?'open':'')+'><summary>'+label[r.state]+' · '+title+'</summary><p>'+note+'</p>'+r.refs.map(x=>quote(a,x)).join('')+'</details>'
 }
 function amounts(a){
  const c=a.cash;if(!c)return '';
  const fmt=x=>Number(x).toLocaleString('en-US',{maximumFractionDigits:2});
  return '<div class="bayMath"><strong>'+tr('全年情景差额','全年情景差額','Annual scenario difference')+' · '+c.currency+' '+fmt(c.gap)+'</strong>'+
   '<div>'+crossNames()[c.source]+'　'+fmt(c.monthly)+' × '+c.months+' = '+fmt(c.target)+'</div><div>'+crossNames().contract+'　'+fmt(c.base)+' × '+c.contract_months+' = '+fmt(c.fixed)+'</div>'+
   '<small>'+tr('按全年、每薪等于所列月薪估算。差额不代表欠薪。','按全年、每薪等於所列月薪估算。差額不代表欠薪。','Full year, one monthly rate per payment. This is a scenario, not unpaid wages.')+'</small>'+
   '<details><summary>'+tr('核对计算依据','核對計算依據','Calculation evidence')+'</summary>'+c.refs.map(x=>quote(a,x)).join('')+'</details></div>'
 }
 function expireDrill(d){
  if(!d.drill?.agent)return;
  const line=d.drill.payload.ask;
  if(caseIsActive(d)){
   if(byId('coachInput').value===line)byId('coachInput').value='';
   stopCall();
  }else if(d.draft?.fields?.coachInput===line)d.draft.fields.coachInput='';
  d.drill=null;d.drillFrom=d.coachTurns.length;d.review=null;d.failedLine=null;
  d.practiceRun=(d.practiceRun||0)+1;d.pendingCoach=null;d.reviewBusy=d.coachBusy=d.readingFile=d.endAfter=false;
  if(caseIsActive(d))renderCoachFeed(d);
 }
 function compareTurns(d,a){
  if(a.kind==='sign')expireDrill(d);
  if(a.kind!=='sign'||a.missing.includes('blocked')||d.mission?.kind!=='sign')return;
  const prev=d.messages.slice().reverse().find(m=>!m.stale&&m.agent?.kind==='sign')?.agent;
  if(!prev||prev.missing.includes('blocked'))return;
  const before=prev.state,after=a.state;
  const sources=crossKeys.filter(k=>before.docs[k]!==after.docs[k]||before.reported.includes(k)!==after.reported.includes(k));
  const changes={sources,rate:before.common_pay!==after.common_pay};
  if(!after.no_money&&['numbers','review','meeting'].includes(after.objective)&&prev.cash){
   if(!a.cash)changes.withdrawn=true;
   else if(prev.cash.currency===a.cash.currency&&prev.cash.source===a.cash.source&&prev.cash.gap!==a.cash.gap)changes.prior=prev.cash.gap;
  }
  if(sources.length||changes.rate||changes.withdrawn||changes.prior)a.changes=changes;
 }
 function revision(a){
  if(!a.changes)return '';
  const {sources,rate,prior,withdrawn}=a.changes,parts=sources.map(k=>crossNames()[k]);
  if(rate)parts.push(tr('共同基数','共同基數','Shared rate'));
  let note=tr('本轮复核','本輪覆核','Rechecked')+(parts.length?' · '+parts.join(' / '):'');
  if(prior){
   const fmt=x=>Number(x).toLocaleString('en-US',{maximumFractionDigits:2});
   note+='\n'+tr('全年情景差额','全年情景差額','Annual difference')+' · '+a.cash.currency+' '+fmt(prior)+' → '+fmt(a.cash.gap);
  }
  if(withdrawn)note+='\n'+tr('已撤回上次估算。请先核实下方待确认项。','上次估算已撤回。請先核對下方待確認項目。','Previous estimate withdrawn. Check the open questions below.');
  return '<div class="bayRevision">'+esc(note)+'</div>';
 }
 function briefing(a){
  if(!a.brief)return '';
  const title=crossTopics()[a.brief.topic][0];
  return '<section class="bayBrief"><h3>'+tr('签前面谈提纲','簽署前面談提綱','HR meeting brief')+'</h3>'+
   '<p>'+tr('优先确认','優先確認','Priority')+' · '+esc(title)+'</p><small>'+
   tr('以下为模拟回应，未联系 HR。','以下為模擬回應，未聯絡 HR。','Practice scenarios only. HR has not been contacted.')+'</small>'+
   a.brief.scenarios.map(({style,lines},i)=>{
    const x=lines[currentLang];
    return '<article><strong>'+esc(drillStyles()[style])+'</strong><p>HR　'+esc(x.objection)+'</p><p>'+
     tr('我','我','Me')+'　'+esc(x.reply)+'</p><button class="soft" data-bay="scenario" data-item="'+i+'">'+
     tr('带原句演练','帶原文演練','Practise with excerpts')+' →</button></article>';
   }).join('')+
   '<button class="bayJump" data-bay="export">'+tr('下载提纲和引用原句 · TXT','下載提綱及引用原文 · TXT','Save brief with excerpts · TXT')+'</button></section>'
 }
 function downloadBrief(section,a){
  const content=[section.querySelector('header b').textContent,modes()[a.mode]];
  for(const node of section.querySelectorAll('.bayFinding,.bayMath')){
   content.push('');
   for(const x of node.querySelectorAll(':scope>summary,:scope>p,:scope>strong,:scope>div,:scope>small')){
    if(!x.classList.contains('bayQuote'))content.push(x.textContent);
   }
   for(const x of node.querySelectorAll('.bayQuote'))content.push(x.firstElementChild.textContent+'  '+x.lastElementChild.textContent);
  }
  for(const x of section.querySelectorAll('.bayComparison summary,.bayComparison p,.bayComparison small'))content.push('',x.textContent);
  if(a.reference)content.push('',a.reference.url);
  for(const x of section.querySelectorAll('.bayGap,.bayDraft b,.bayDraft blockquote,.bayBrief h3,.bayBrief p,.bayBrief small,.bayBrief strong'))content.push('',x.textContent);
  savePrivateText(content,a.brief?'BayLabor-HR.txt':'BayLabor-signing.txt');
 }
 function savePrivateText(content,filename){
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob(['\ufeff'+content.join('\r\n')],{type:'text/plain;charset=utf-8'}));
  link.download=filename;link.click();setTimeout(()=>URL.revokeObjectURL(link.href),30000);
 }
 function comparison(diff){
  const t=(cn,en)=>currentLang==='en'?en:L(cn);
  const isOffer=diff.kind==='offer',head=isOffer?t('招聘信息与 Offer','Listing and offer'):t('合同版本对照','Contract changes');
  const labels=isOffer?[t('招聘信息','Job ad'),'Offer']:[t('旧版','Previous'),t('新版','Current')];
  const fields={party:t('签约主体','Employer'),role:t('岗位','Role'),pay:t('工资','Pay'),hours:t('工时','Hours'),location:t('地点','Location'),benefit:t('福利','Benefits'),limits:t('违约与竞业','Restrictions'),probation:t('试用期','Probation')};
  const line=(side,label)=>'<p><b>'+label+(side?' · L'+side.start+(side.end!==side.start?'–'+side.end:''):'')+'</b><br>'+
    (side?esc(side.text)+(side.partial?'…':''):t('未定位到对应原文','No corresponding text located'))+'</p>';
  const topics=new Map();
  if(isOffer)for(const row of diff.changes){
   const key=row.fields[0];
   if(!topics.has(key))topics.set(key,{before:[],after:[]});
   for(const side of ['before','after'])if(row[side])topics.get(key)[side].push(row[side]);
  }
  const byTopic=Array.from(topics,([key,refs],i)=>{
   const side=(k,label)=>refs[k].length?refs[k].map(ref=>line(ref,label)).join(''):line(null,label);
   return '<details class="bayPair"'+(i===0?' open':'')+'><summary>'+esc(fields[key])+' · '+
    esc(labels[0])+' '+refs.before.length+' / Offer '+refs.after.length+'</summary>'+
    side('before',labels[0])+side('after',labels[1])+'</details>';
  }).join('');
  const changes=isOffer?byTopic:diff.changes.map(r=>'<div class="bayPair"><strong>'+esc(r.fields.map(k=>fields[k]).join(' · ')||t('其他文字','Other wording'))+'</strong>'+
    line(r.before,labels[0])+line(r.after,labels[1])+'</div>').join('');
  const note=diff.failed?t('本次对照未完成，请重新选择两份原文。','Comparison failed. Select both texts again.'):
    diff.absent?t('请在多份材料里分别放入旧版和新版合同。','Provide both versions in the document editor.'):
    diff.partial?t('仅展示部分差异，长段落或超过 40 处的变化请核对原件。','Partial view. Check long passages and any changes beyond 40 against the originals.'):
    isOffer?t('按主题查看两份材料中的相关原文。请让 HR 书面确认差异，未定位到的内容仍需查原件。','Review matching lines by topic. Check omissions against the originals and ask HR to confirm differences in writing.'):
    changes?t('按脱敏文本行号对照，请确认变更和生效日。','Compare the redacted lines. Confirm changes and effective dates.'):
    t('脱敏后的文本行一致，仍需核对公司原名、签章和附件。','Redacted lines match. Check original names, signatures and attachments.');
  return '<details class="bayComparison" open><summary>'+head+' · '+(isOffer?topics.size:diff.changes.length)+(diff.partial?'+':'')+'</summary><small>'+note+'</small>'+changes+'</details>';
 }
 function concurrentReview(keys){
  const t=(cn,en)=>currentLang==='en'?en:L(cn);
  const lines={
   protected:t('如涉及孕期、产期或哺乳期，先核实解除依据和通知日期。第 42 条第 4 项限制依据第 40、41 条解除，具体情况请尽快向当地法律援助机构核实。','For pregnancy, childbirth or nursing, check grounds and dates promptly with legal aid. Article 42(4) concerns dismissal under articles 40 and 41.'),
   wages:t('欠薪按月份分开，留好工资条、考勤与银行到账记录。','Keep payslips, attendance and bank credits by month.'),
   social:t('社保另查参保主体和断缴月份，保存个人缴费明细。','Check the contributing employer and missing months against your insurance records.')
  };
  const law=keys.includes('protected')?'<a href="https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/bgt/art/2023/art_0abfdd261c03417b949df19d869add8d.html" target="_blank" rel="noopener noreferrer">'+t('内地 · 劳动合同法第 42 条 · 2012 修订版自 2013-07-01 施行','Mainland · Labor Contract Law art. 42 · amended version effective 2013-07-01')+' ↗</a>':'';
  return '<div class="bayPair">'+keys.map(k=>'<p>'+esc(lines[k])+'</p>').join('')+law+'</div>';
 }
 function phaseRetry(order,goal){
  if(order.phase==='review'){
   if(goal==='letter')return tr('请重新起草催付函','請重新起草催付函','Draft the demand letter again');
   if(goal==='bundle')return tr('请重新准备证据清单','請重新準備證據清單','Prepare the evidence list again');
  }
  return tr('继续追薪','繼續追薪','Retry pay check');
 }
 function wageCard(a,latest){
  const t=(cn,en)=>currentLang==='en'?en:L(cn);
  const order=a.wage_order,n=a.state.wage_note,phase=order.phase;
  if(order.closed)return '<small>'+t('已取消本次工资试算。','Pay check cancelled.')+'</small>';
  const missing={year:t('年份','year'),month:t('月份','month'),due:t('应付金额','amount due'),paid:t('已付金额','amount paid'),same:t('两笔金额是否同一税费口径','whether both figures use the same tax basis')};
  const prompt={
   manual:t('有多笔、币种或金额需要核实。请按月份分行填写，暂不合计。','Check months, currencies and amounts separately. No total yet.'),
   collect:t('还需要你确认','Please confirm')+' '+(order.plan?.gap?[order.plan.gap]:order.need).map(k=>missing[k]).join(' · '),
   receipt:order.reason==='promise'?tr('先按实际到账核对。对方说会付或已付，不能当作你已收到。','先按實際到賬核對。對方說會付或已付，不能當作你已收到。','A promised or reported transfer is not a confirmed deposit.'):
    order.reason==='other'?tr('这笔款可能不是工资，暂不计入。','這筆款可能不是工資，暫不計入。','This may be a non-wage payment. It has been left out.'):
    tr('这笔是新到账，还是这个月的累计实收？','這筆是新到賬，還是這個月的累計實收？','Is this an additional deposit or the total received for the month?'),
   retry:t('复算没通过，已暂停生成。可以重试或手动核对。','Cross-check unavailable. Retry or check manually.'),
   check:t('按这两笔金额没有正差额，先核对月份、补发和扣款。','No positive balance. Check month, back pay and deductions.'),
   review:order.preview?tr('已复算。确认月份和税费口径后，可下载下方草稿。','已覆算。確認月份和稅費口徑後，可下載下方草稿。','Cross-checked. Review the month and tax basis before downloading the draft.'):
    t('已复算。确认月份和税费口径后，可在工作区生成差额表。','Cross-checked. Review the month and tax basis before preparing a table.')
  };
  const known=n?[n.year,n.month&&t(n.month+' 月','month '+n.month),n.due&&t('应付 ','Due ')+n.due,n.paid&&t('已付 ','Paid ')+n.paid].filter(Boolean).join(' · '):'';
  const heading=order.estimate?t('试算差额 ','Provisional gap ')+order.currency+' '+order.estimate:t('核对工资差额','Reconcile pay');
  let html='<section class="bayRun"><header><b>'+esc(heading)+'</b><span>'+modes()[a.mode]+'</span></header>'+
    (known?'<small>'+esc(known)+'</small>':'')+'<p>'+esc(prompt[phase])+'</p>'+
    (phase==='receipt'?'':'<small>'+t('可用工资条核对应付、流水核对到账。争议涉及工时再补考勤和审批。金额以你提供的情况为准。','Check payslips against deposits. Add attendance and approvals for disputed hours. Based on your account.')+'</small>');
  if(phase==='receipt'){
   const gap=a.confirmed_gap;
   if(gap?.basis==='confirmed_only'&&order.reason==='promise'){
    html+='<p><b>'+tr('按已确认实收计算的暂估差额','按已確認實收計算的暫估差額','Provisional gap based on confirmed receipts only')+' · '+esc(gap.currency+' '+gap.amount)+'</b></p>';
   }
   html+='<p>'+tr('请核对该月工资，回复“累计已付”加金额。确认前暂停出函。','請核對該月工資，回覆「累計已付」加金額。確認前暫停出函。','Check that month’s pay. Reply with “Total paid” and the amount. Drafting is paused.')+'</p>';
   if(latest&&!order.paused){
    html+='<div class="bayPayChoices">';
    const choice=(key,label,amount)=>'<button type="button" data-bay="'+key+'"><span>'+esc(label)+'</span><b>'+esc(order.currency+' '+amount)+'</b></button>';
    if(order.proposed_total)html+=choice('payExtra',tr('新增后累计','新增後累計','Total with deposit'),order.proposed_total);
    if(order.reason==='receipt'&&n?.candidate)html+=choice('payTotal',tr('更正累计实收','更正累計實收','Correct total to'),n.candidate);
    if(n?.paid)html+=choice('payKeep',tr('实收不变','實收不變','Keep previous total'),n.paid);
    html+='</div>';
   }
  }
  if(order.planning_failed)html+='<small>'+t('暂时无法规划后续步骤，可在工作区手动继续。','Planning unavailable. Continue in the workspace.')+'</small>';
  if(order.plan){
   const first={bank:t('先对照银行入账与付款凭证。','Compare bank credits and transfer receipts first.'),hours:t('先留好排班、打卡和加班审批记录。','Keep rosters, clock records and overtime approvals first.'),deduction:t('先索取扣款明细和依据。','Request an itemised deduction statement first.'),payroll:t('先核对工资条和约定的工资构成。','Compare payslips with agreed pay first.')};
   html+='<p>'+esc(first[order.plan.evidence]||'')+'</p>';
   if(order.preview){
    const isLetter=(order.delivered||order.plan.tool)==='letter',preview=order.previews?.[currentLang]||order.preview;
    const label=isLetter?tr('催付函草稿 · 未发送','催付函草稿 · 未發送','Payment request · unsent draft'):tr('咨询准备单','諮詢準備單','Consultation checklist');
    if(order.recovery)html+='<p>'+t(isLetter?'准备单未通过检查，已改为生成催付函草稿。':'催付函未通过检查，已改为生成咨询准备单。',isLetter?'Checklist unavailable. Prepared a payment draft instead.':'Draft unavailable. Prepared a checklist instead.')+'</p>';
    html+='<details class="bayPayPreview"><summary>'+esc(label)+'</summary><p style="white-space:pre-line">'+esc(preview)+'</p>'+
      (latest&&!order.paused?'<button type="button" class="bayJump" data-bay="payText">'+tr('下载文本','下載文字','Save text')+' · TXT</button>':'')+'</details>';
   }
   if(order.preview_failed)html+='<small>'+t('附加草稿未生成，可在工作区重试。','Preview unavailable. Retry in workspace.')+'</small>';
  }
  if(a.online_sources||a.legal_sources?.length)html+=taskDesk.sources(a);
  html+=trace(a);
  if(latest){
   if(!order.paused&&phase==='review'&&(order.preview_failed||order.recovery||order.planning_failed))
    html+='<button type="button" class="bayJump" data-bay="retryPay">'+tr('按原要求重试','按原要求重試','Retry original request')+'</button>';
   if(phase==='retry')html+='<button class="bayJump" data-bay="retryPay">'+t('重新复算','Retry')+'</button>';
   if(order.paused)html+='<button class="bayJump" data-bay="resumePay">'+t('继续核对','Resume')+'</button>';
   else html+=(phase==='receipt'?'':taskDesk.card(a))+'<button class="bayJump" data-bay="pausePay">'+t('稍后继续','Pause')+'</button>';
   html+='<button class="bayJump" data-bay="cancelPay">'+t('取消试算','Cancel check')+'</button>';
  }
  return html+'</section>';
 }
 // Rights reports are immutable, turn-local views. Never look up a quote in another dossier.
 function officialURL(value){
  if(typeof value!=='string'||!/^https:\/\//i.test(value)||/[\s\\\x00-\x1f]/.test(value))return '';
  try{
   const url=new URL(value);
   if(url.username||url.password||url.port||url.protocol!=='https:')return '';
   return /^(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+gov\.(?:cn|hk)$/i.test(url.hostname)?url.href:'';
  }catch{return ''}
 }
 function rights(a,user,prior,latest){
  const r=a?.rights_check;
  if(!r||a.status==='blocked'||a.missing?.includes('blocked')||!['ok','ask','estimate','risk'].includes(r.status))return '';
  const str=v=>typeof v==='string'?v.trim():'';
  const items=v=>Array.isArray(v)?v:[];
  const unique=v=>[...new Set(items(v).map(str).filter(Boolean))];
  const title=str(r.title),summary=str(r.summary),scope=str(r.scope),ask=r.status==='ask';
  if(!title||!summary)return '';
  const status={
   risk:tr('风险提示','風險提示','Potential risk'),
   ok:tr('未见明显异常','未見明顯異常','No issue flagged'),
   ask:tr('信息不足，暂不判断','資料不足，暫不判斷','More details needed'),
   estimate:tr('条件估算','附條件估算','Conditional estimate')
  }[r.status];
  const region=r.region==='HK'?tr('香港','香港','Hong Kong'):r.region==='PRC'?tr('内地','內地','Mainland China'):tr('地区待确认','地區待確認','Region unconfirmed');
  const date=/^\d{4}-\d\d-\d\d$/.test(r.as_of||'')?tr('截至 ','截至 ','As of ')+r.as_of:'';
  const original=user?.role==='user'&&!user.fileName&&!user.autoAction&&typeof user.rawText==='string'?user.rawText:'';
  const lines=original.split(/\r\n|\r|\n/);
  const previous=prior?.agent?.rights_check;
  const revised=original&&/(?:更正|改为|改為|说错|說錯|改成|修正|纠正|糾正|\b(?:correction|actually|corrected)\b)/i.test(original)
    &&previous&&!prior.stale&&previous.title===title&&previous.region===r.region;
  const changed=(field,x)=>{
   if(!revised)return '';
   const before=items(previous[field]).filter(v=>v&&v.label===x.label);
   if(before.length!==1||!str(before[0].value)||before[0].value===x.value)return '';
   return '<small class="rcPrior">'+tr('上轮 ','上輪 ','Previous ')+esc(before[0].value)+'</small>';
  };
  const rows=v=>items(v).filter(x=>str(x?.label)&&str(x?.value));
  const facts=rows(r.facts),calc=ask?[]:rows(r.calculation);
  const questions=unique(r.questions),actions=unique(r.actions);
  const heading=txt=>'<h4>'+txt+'</h4>';
  let out='<section class="rcCheck rc-'+r.status+'" aria-label="'+esc(title)+'">'+
   '<div class="rcMeta"><strong>'+status+'</strong><span>'+region+'</span>'+(date?'<span>'+esc(date)+'</span>':'')+'</div>'+
   '<h3>'+esc(title)+'</h3><p class="rcLead">'+esc(summary)+'</p>';
  if(calc.length)out+='<dl class="rcNumbers">'+calc.map(x=>'<div'+(x.emphasis===true?' class="rcKey"':'')+'><dt>'+esc(x.label)+'</dt><dd>'+esc(x.value)+changed('calculation',x)+'</dd></div>').join('')+'</dl>';
  if(!ask&&str(r.formula))out+='<p class="rcFormula">'+esc(r.formula)+'</p>';
  const prompts=questions.length?'<div class="rcQuestions">'+heading(tr('还需确认','還需確認','What to confirm'))+'<ul>'+questions.map(q=>'<li>'+esc(q)+'</li>').join('')+'</ul></div>':'';
  if(ask)out+=prompts;
  if(facts.length){
   out+='<div class="rcFacts">'+heading(tr('核对依据','核對依據','Evidence'))+facts.map(x=>{
    const n=Number.isSafeInteger(x.line)&&x.line>0?x.line:0;
    const line=n?tr('第 '+n+' 行','第 '+n+' 行','Line '+n):'';
    const text='<span class="rcFactName">'+esc(x.label)+'</span><strong>'+esc(x.value)+'</strong>'+changed('facts',x);
    const source=n?str(lines[n-1]):'';
    if(!source)return '<div class="rcFact">'+text+(line?'<span class="rcLine">'+line+'</span>':'')+'</div>';
    return '<details><summary class="rcFact">'+text+'<span class="rcLine">'+line+'<span class="rcMore"> '+tr('原文','原文','source')+'</span></span></summary><blockquote>'+esc(source)+'</blockquote></details>';
   }).join('')+'</div>';
  }
  if(!ask)out+=prompts;
  if(actions.length)out+='<div class="rcSteps">'+heading(tr('下一步与材料','下一步與資料','Next steps and records'))+'<ol>'+actions.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ol></div>';
  const sources=items(r.sources).filter(x=>str(x?.title)||str(x?.article));
  if(sources.length)out+='<div class="rcSources">'+heading(tr('查阅条文','查閱條文','Check the text'))+sources.map(x=>{
   const url=officialURL(x.url),label=[str(x.title),str(x.article)].filter(Boolean).map(esc).join(' ');
   return '<div>'+(url?'<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">'+label+' <span aria-hidden="true">↗</span></a>':'<strong>'+label+'</strong>')+
    (str(x.reason)?'<small>'+esc(x.reason)+'</small>':'')+'</div>';
  }).join('')+'</div>';
  if(scope)out+='<p class="rcScope">'+esc(scope)+'</p>';
  out+='</section>';
  return latest?out:'<details class="rcHistory"><summary>'+tr('此前核对','此前核對','Earlier check')+' · '+esc(title)+'</summary>'+out+'</details>';
 }
 function render(a,latest){
  if(a.wage_order)return wageCard(a,latest);
  if(a.conversation)return '<div class="bayTalk"><p>'+esc(a.conversation.text)+'</p><small>'+esc(a.conversation.by==='model'?tr('小湾 · 模型对话','小灣 · 模型對話','Xiaowan · AI'):tr('小湾 · 基础模式','小灣 · 基礎模式','Xiaowan · Basic'))+'</small>'+(a.online_sources?taskDesk.sources(a):'')+'</div>';
  const n=names(),msg=a.drafts?.[currentLang],p=a.practice;
  const target={meeting:n.brief,numbers:tr('核算差额','核算差額','Compare amounts'),message:tr('起草询问','草擬查詢','Draft a question'),evidence:tr('核对证据','核對證據','Check evidence')};
  const title=(a.kind==='sign'&&target[a.state.objective])||n[a.kind]||n.worker;
  let output='<section class="bayRun"><header><b>'+title+'</b><span>'+modes()[a.mode]+'</span></header>';
  const path=a.events.filter(e=>e.by!=='guard'&&e.tool!=='planner').map(e=>n[e.tool]);
  if(path.length&&path.join(' → ')!==title)output+='<div class="bayRoute">'+path.map(esc).join(' → ')+'</div>';
  if(a.recalled?.length)output+='<small>'+tr('已参考工具记录','已參考工具記錄','Reused tool history')+' · '+a.recalled.map(k=>n[k]).join(' / ')+'</small>';
  output+=trace(a)+revision(a);
  if(a.joint_review)output+=concurrentReview(a.joint_review);
  if(a.term_diff)output+=comparison(a.term_diff);
  if(msg)output+='<button class="bayJump" data-bay="jump">'+tr('查看 HR 草稿','查看 HR 草稿','Go to HR draft')+' ↓</button>';
  if(a.kind==='sign'&&a.region!=='UNSET'&&a.region!=='conflict')output+='<small>'+(a.region==='HK'?tr('香港','香港','Hong Kong'):tr('内地','內地','Mainland China'))+'</small>';
  if(a.items.length)output+=a.items.slice(0,4).map((r,i)=>finding(a,r,i)).join('')+amounts(a);
  if(a.items.length>4)output+='<details><summary>'+tr('更多条款','更多條款','More clauses')+'</summary>'+a.items.slice(4).map(r=>finding(a,r,1)).join('')+'</details>';
  if(a.reference)output+=caseNote(a.reference.region,a.reference.topic,a.items.find(x=>x.topic===a.reference.topic)?.refs[0]?.quote);
  else if(a.events.some(x=>x.tool==='lookup'))output+='<small>'+tr('本地资料库未找到可用的对应来源。','本機資料庫未找到合適來源。','No matching source in the local index.')+'</small>';
  if(a.career?.kind==='resume')output+=resumeInsights(a.career);
  if(a.career?.kind==='offer'){
   output+=a.career.items.map((x,i)=>'<p><b>'+('AB'[i])+'</b> · '+esc([x.base?x.currency+' '+x.base:'',x.hours?x.hours+' h/w':'',x.rate?x.rate+' / h':'',...x.work,...x.benefits].filter(Boolean).join(' · ')||tr('资料不足','資料不足','Incomplete'))+'</p>').join('');
   if(latest)output+='<button class="soft" onclick="openJobs(\'offer\')">'+tr('看完整对比','查看完整比較','Full comparison')+' →</button>';
  }
  if(a.online_sources||a.legal_sources?.length)output+=taskDesk.sources(a);
  if(!a.opening&&a.advice?.language===currentLang)output+='<p>'+esc(a.advice.text)+'</p>';
  if(!a.opening)output+=gaps(a);
  if(latest&&a.missing.includes('pay_source')&&a.state.pending_pay&&a.state.pending_pay!=='…'){
   output+='<div class="bayAssign"><q>'+esc(a.state.pending_pay)+'</q><div>'+
    crossKeys.map(k=>'<button class="soft" data-bay="assign" data-key="'+k+'">'+esc(crossNames()[k])+'</button>').join('')+'</div></div>';
  }
  if(msg)output+='<div class="bayDraft"><b>'+tr('给 HR 的草稿 · 未发送','給 HR 的草稿 · 未傳送','Draft to HR · unsent')+'</b><blockquote>'+esc(msg)+'</blockquote>'+
   '<button class="soft" data-bay="copy">'+tr('复制草稿','複製草稿','Copy draft')+'</button><button class="soft" data-bay="practice">'+tr('用这句演练','用這句演練','Practise this')+' →</button></div>';
  if(latest&&a.kind==='sign'&&msg&&!a.brief&&a.items.length){
   output+='<button class="bayJump" data-bay="prepare">'+tr('准备和 HR 面谈','準備與 HR 面談','Prepare for a meeting with HR')+' →</button>';
  }
  if(latest&&a.kind==='sign'&&(a.items.length||a.term_diff)&&!a.brief&&!a.missing.includes('blocked'))
   output+='<button class="bayJump" data-bay="export">'+tr('下载签约核对单 · TXT','下載簽約核對單 · TXT','Save signing checklist · TXT')+'</button>';
  if(latest)output+=briefing(a)+taskDesk.card(a);
  if(p)output+='<div class="bayDraft"><b>'+tr('模拟对话','模擬對話','Rehearsal')+'</b><blockquote>'+esc(p.speech)+'</blockquote><p>'+esc(p.content.tip)+'</p><button class="soft" data-bay="practice">'+tr('继续演练','繼續演練','Practise')+' →</button></div>';
  return output+'</section>';
 }
 byId('chatFeed').addEventListener('click',e=>{
  const b=e.target.closest('[data-bay]');if(!b)return;
  if(['cancelPay','pausePay','resumePay','retryPay','payText','payTotal','payExtra','payKeep'].includes(b.dataset.bay)){
   const d=activePractice(),last=d.messages.at(-1),order=last?.agent?.wage_order;
   if(!order||last.stale||d.busy||order.closed)return;
   if(b.dataset.bay==='payText'){
    if(!order.preview||order.paused||order.phase!=='review')return;
    const content=order.previews?.[currentLang]||order.preview;
    savePrivateText(content.split('\n'),'BayLabor-'+(order.delivered==='letter'?'draft':'checklist')+'-'+order.period+'.txt');return;
   }
   if(['payTotal','payExtra','payKeep'].includes(b.dataset.bay)){
    if(order.phase!=='receipt'||order.paused)return;
    const n=last.agent.state.wage_note;
    const amount={payExtra:order.proposed_total,payTotal:n?.candidate,payKeep:n?.paid}[b.dataset.bay];
    if(!amount||!/^\d{1,7}(?:\.\d{1,2})?$/.test(amount))return;
    sendWorkerConsult({message:tr('累计已付','累計已付','Total paid ')+amount,agent:d.mission});return;
   }
   if(b.dataset.bay==='retryPay'){
    if(order.paused)return;
    const goal=last.agent.state.wage_note?.requested;
    const message=phaseRetry(order,goal);
    sendWorkerConsult({message,agent:d.mission});return;
   }
   if(b.dataset.bay==='cancelPay'){
    order.closed=true;delete last.agent.state.wage_note;
    if(d.mission){delete d.mission.wage_note;if(d.mission.kind==='paycheck')d.mission.kind='auto'}
   }else order.paused=b.dataset.bay==='pausePay';
   renderChatFeed(d);return;
  }
  if(b.dataset.bay==='jump'){
   b.closest('.bayRun').querySelector('.bayDraft')?.scrollIntoView({block:'nearest'});return;
  }
  if(['scenario','prepare','export','assign'].includes(b.dataset.bay)){
   const d=activePractice(),m=d.messages.at(-1),a=m?.agent;
   if(d.busy||!a||m.stale||a.kind!=='sign')return;
   if(b.dataset.bay==='assign'&&a.state.pending_pay&&crossKeys.includes(b.dataset.key)){
    const label={offer:'Offer',chat:'HR',contract:tr('合同','合約','Contract'),listing:tr('招聘页','招聘頁','Job ad')};
    sendWorkerConsult({message:label[b.dataset.key],task_focus:'contract',agent:d.mission});return;
   }
   if(b.dataset.bay==='prepare'){
    sendWorkerConsult({message:tr('按这份核对结果准备签前面谈','按這份核對結果準備簽前面談','Prepare a meeting brief using these findings'),task_focus:'contract',agent:d.mission});
    return;
   }
   if(b.dataset.bay==='export'){downloadBrief(b.closest('.bayRun'),a);return}
   if(!a.brief)return;
   const issue=a.items.find(x=>x.topic===a.brief.topic),scenario=a.brief.scenarios[Number(b.dataset.item)];
   beginDrill(issue,{agent:true,style:scenario.style},a.drafts[currentLang].slice(0,240));
   return;
  }
  const line=b.closest('.bayDraft').querySelector('blockquote').textContent;
  if(b.dataset.bay==='copy')copyPlainText(line);else practiceText(line);
 });
 function prompt(){
  const field=byId('chatInput');
  if(!field.value)field.value=tr('深圳，Offer 月薪 15000 元、14 薪，HR 说 14 薪，合同却写月薪 15000 元、12 薪。签字前怎么办？','香港，Offer 月薪 HKD 15000、14 薪，HR 話 14 薪，合約卻寫月薪 HKD 15000、12 薪。簽之前點算？','In Shenzhen, my offer says monthly salary CNY 15000, 14 months pay. HR says 14 months pay. The contract says monthly salary CNY 15000, 12 months pay. What should I check before signing?');
  field.focus();
 }
 function preferences(){
  try{return JSON.parse(localStorage.getItem(skillsKey()))||null}catch{return null}
 }
 function context(d,manual){
  const state=manual||d.mission||{},pref=preferences();
  if(!pref)return state;
  return {focus:pref.focus,short:pref.short,...state,memory:{...state.memory,skills:pref.skills}};
 }
 function remember(d){
  const state=d.mission;
  if(!state||!byId('bayMemory').checked||!caseIsActive(d))return;
  const old=preferences();if(!old)return;
  const history=state.memory?.recent||[];
  const delta=history.slice(-(d.lastToolCount||history.length));
  try{
   localStorage.setItem(skillsKey(),JSON.stringify({focus:state.focus,short:state.short,skills:[...old.skills,...delta].slice(-32)}));
  }catch{storageNotice()}
 }
 byId('bayMemory').onchange=e=>{
  if(!e.target.checked){
   try{localStorage.removeItem(skillsKey())}catch{storageNotice()}
   return;
  }
  if(!confirm(tr('允许本浏览器的新对话参考关注点、简短偏好和最近 32 条工具成败记录？不含原文、金额、身份或密钥。关闭即删除。','允許本機新對話參考關注點、簡短偏好和最近 32 筆工具成敗記錄？不含原文、金額、身分或密鑰。關閉即刪除。','Allow new chats here to reuse your priority, brevity preference and last 32 tool outcomes? Excludes source text, amounts, identity and keys. Uncheck to erase.'))){e.target.checked=false;return}
  try{localStorage.setItem(skillsKey(),JSON.stringify({skills:[]}));remember(activePractice())}catch{e.target.checked=false;storageNotice()}
 };

 // Review files are deliberately separate from the model, transcript and saved dossier.
 const matchButton=document.createElement('button');
 matchButton.type='button';matchButton.id='bayPayMatch';
 byId('baySources').after(matchButton);
 let checkDialog=null;
 matchButton.onclick=()=>{
  const d=activePractice();
  if(!d||checkDialog)return;
  const dialog=document.createElement('dialog'),ctrl=new AbortController();
  const labels={
   contract:tr('合同','合約','Contract'),slip:tr('工资单','糧單','Payslip'),
   bank:tr('银行工资流水','銀行薪金紀錄','Bank credits'),chat:tr('人事聊天','人事對話','HR chat')
  };
  const keys=Object.keys(labels);
  const hold=tr('待核','待核','Check');
  const close=()=>{ctrl.abort();dialog.remove();if(checkDialog?.dialog===dialog)checkDialog=null};
  const alive=()=>dialog.open&&dialog.isConnected&&caseIsActive(d);
  dialog.id='payCross';dialog.setAttribute('aria-labelledby','payCrossTitle');
  dialog.innerHTML='<header><h2 id="payCrossTitle">'+tr('工资到账核对','薪金入賬核對','Check pay receipts')+'</h2><button class="soft" id="pcClose">'+tr('关闭','關閉','Close')+'</button></header>'+
   '<p>'+tr('粘贴或选择同一工资期、同一币种的材料。先遮盖身份及账号，保留交易流水号。选择文件后即上传到本服务识别，每份 5 MB 内，不调用模型，关闭即清空。','貼上或選擇同一糧期和貨幣的文件。先遮蓋身份和帳戶，保留交易編號。選檔即上載至本服務識別，每份上限 5 MB，不經模型，關閉即清空。','Use one pay period and currency. Mask identity and account numbers, keep transaction references. Selecting a file uploads it to this service (5 MB each). No model. Closing clears the form.')+'</p>'+
   '<details><summary>'+tr('怎样整理流水？','如何整理交易？','Format the statement')+'</summary><p>'+
   tr('仅放工资进账，每行写「流水号 A23 800.00 元 已到账」。从早到晚排列，保留待处理和已冲销记录。','只列薪金，每行寫「流水號 A23 800.00 元 已入賬」。由早至晚排列，保留待處理及已沖銷紀錄。','Include payroll credits only. Use one row per entry, e.g. “Ref A23 800.00 paid”. Oldest first. Include pending and reversed entries.')+'</p></details>'+
   '<div class="pcFields">'+keys.map(k=>'<div><div class="pcHead"><label for="pc-'+k+'">'+labels[k]+'</label><button class="soft" data-pick="'+k+'">'+tr('选文件','選檔','File')+'</button></div><input type="file" hidden accept=".pdf,.txt,.docx,.jpeg,.jpg,.png" id="pc-file-'+k+'"><textarea id="pc-'+k+'" rows="3" autocomplete="off" spellcheck="false" maxlength="12000"></textarea></div>').join('')+'</div>'+
   '<p id="pcHint" role="status"></p><button id="pcRun" class="jade">'+tr('已校对原文，核算差额','已校對原文，計算差額','Text verified · compare')+'</button><section tabindex="-1" id="pcResult"></section>';
  document.body.append(dialog);dialog.onclose=close;checkDialog={dialog,d,close};
  const fields=Object.fromEntries(keys.map(k=>[k,byId('pc-'+k)]));
  const hint=byId('pcHint'),out=byId('pcResult'),run=byId('pcRun');
  const note=tr('请对照原件，检查金额、小数点和流水号。','請對照原件，檢查金額、小數點及交易編號。','Verify amounts, decimal points and references against the originals.');
  hint.textContent=note;
  byId('pcClose').onclick=()=>dialog.close();
  const busy=b=>{
   run.disabled=b;
   dialog.querySelectorAll('[data-pick]').forEach(n=>n.disabled=b);
   Object.values(fields).forEach(n=>n.readOnly=b);
  };
  const failures=new Set();
  keys.forEach(k=>{
   const field=fields[k],file=byId('pc-file-'+k);
   dialog.querySelector('[data-pick="'+k+'"]').onclick=()=>file.click();
   field.oninput=()=>{out.replaceChildren();failures.delete(k);hint.textContent=note};
   file.onchange=async()=>{
    const f=file.files[0];file.value='';
    if(!f||!alive()||run.disabled)return;
    out.replaceChildren();busy(true);
    hint.textContent=tr('正在提取','正在擷取','Reading')+' · '+labels[k];
    try{
     if(!f.size||f.size>5242880||!/\.(txt|pdf|docx|png|jpe?g)$/i.test(f.name))throw Error();
     const fd=new FormData();
     fd.append('file',f,'material.'+f.name.split('.').pop());fd.append('lang',currentLang);
     const row=await workerResult('review/material'+(k==='bank'?'?layout=statement':''),{method:'POST',body:fd},45000,ctrl);
     if(!alive())return;
     if(row.clipped||!row.text)throw Error();
     field.value=row.text;failures.delete(k);hint.textContent=note;
    }catch{
     failures.add(k);
     hint.textContent=labels[k]+' · '+tr('未完整识别，原栏未替换。请重选或手动编辑。','未能完整識別，原欄未替換。請重選或手動編輯。','Incomplete read. Existing text unchanged. Re-select or edit manually.');
    }finally{if(alive())busy(false)}
   };
  });
  const titles={
   fixed:tr('合同固定月薪','合約固定月薪','Fixed salary'),net:tr('工资单实发','糧單實發','Net pay'),
   received:tr('有效到账','有效入賬','Credits'),gap:tr('实发减到账','實發減入賬','Net less credits'),
   claim:tr('人事称已补发','人事稱已補發','Claimed top-up'),ref:tr('补发流水号','補發交易編號','Top-up reference'),
   bank:labels.bank,month:tr('工资月份不一致','薪金月份不一致','Pay periods differ'),currency:tr('币种不一致','貨幣不一致','Currencies differ')
  };
  run.onclick=async()=>{
   if(!alive()||run.disabled)return;
   if(failures.size){hint.textContent=labels[[...failures][0]]+' · '+tr('请重选或手动编辑','請重選或手動編輯','Select again or edit');return}
   const docs=Object.fromEntries(keys.map(k=>[k,fields[k].value]));
   if(!Object.values(docs).some(v=>v.trim())){hint.textContent=tr('请先提供材料','請先提供文件','Add documents first');return}
   busy(true);out.replaceChildren();
   try{
    const r=await workerResult('review/crosscheck',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(docs)},16000,ctrl);
    if(!alive())return;
    const link=(k,i)=>i?'<button class="pcJump" data-field="'+k+'" data-row="'+i+'">'+labels[k]+' · '+tr('第 '+i+' 行','第 '+i+' 行','line '+i)+'</button>':'';
    const source={fixed:'contract',net:'slip',claim:'chat'};
    const state={paid:tr('到账','入賬','Paid'),pending:tr('待处理','待處理','Pending'),reversed:tr('冲销','沖銷','Reversed')};
    out.innerHTML='<h3>'+tr('按材料核对','按文件核對','Evidence check')+'</h3>'+
     ['fixed','net','received','gap','claim'].map(k=>'<div class="pcLine'+(k==='gap'?' pcGap':'')+'"><span>'+titles[k]+'</span><b>'+esc(r[k]??hold)+'</b>'+link(source[k],r.lines[k])+'</div>').join('')+
     '<p><b>'+tr('同号同额到账记录','同號同額入賬紀錄','Matching credit')+' · '+(r.supported===null?hold:r.supported?tr('找到','找到','Found'):tr('未找到','未找到','Not found'))+'</b> '+link('chat',r.lines.ref)+'</p>'+
     (r.review.length?'<p>'+hold+' · '+r.review.map(k=>titles[k]).join(' / ')+'</p>':'')+
     r.invalid_rows.map(i=>link('bank',i)).join(' ')+
     r.records.map(entry=>'<div class="pcLine">'+link('bank',entry.line)+'<b>'+esc(entry.amount)+'</b><span>'+state[entry.status]+' · '+(r.received===null?hold:entry.counted?tr('计入','計入','Counted'):tr('不计','不計','Excluded'))+'</span></div>').join('')+
     '<p>'+tr('同号仅计最后的到账状态。差额是账面差异，需对照完整流水和工资项目再确认。','同號只計最後入賬狀態。差額是帳面差異，請對照完整交易與薪金項目再確認。','Only the final credited status counts for each reference. Check any difference against the complete statement and pay items.')+'</p>';
    out.focus({preventScroll:true});out.scrollIntoView({block:'start'});
   }catch{hint.textContent=tr('核对未完成，请重试。','核對未完成，請重試。','Check incomplete. Try again.')}
   finally{if(alive())busy(false)}
  };
  out.onclick=e=>{
   const b=e.target.closest('[data-field]');if(!b)return;
   const field=fields[b.dataset.field],rows=field.value.split('\n'),i=Number(b.dataset.row)-1;
   const start=i?rows.slice(0,i).join('\n').length+1:0;
   field.focus();field.setSelectionRange(start,start+rows[i].length);
   field.scrollIntoView({block:'center'});
  };
  dialog.showModal();
 };
 function paint(d){
  if(checkDialog&&checkDialog.d!==d)checkDialog.close();
  matchButton.textContent=tr('核对工资到账','核對薪金入賬','Check pay receipts');
  matchButton.disabled=!!d.busy;
  taskDesk.refresh(d);
  paintProgress(d);
  text('bayMemoryLabel',tr('允许跨对话记住偏好与工具成败（本机）','允許跨對話記住偏好及工具成敗（本機）','Remember preferences and tool outcomes across chats on this device'));
  byId('privacyMemory').checked=byId('bayMemory').checked=!!preferences();
  text('bayExample',tr('试试核对 14 薪','試試核對 14 薪','Try a pay discrepancy'));
  text('bayMode',d.optIn&&hasProvider?tr('模型已接入','模型已連接','Model connected'):hasProvider?tr('开启模型规划','啟用模型規劃','Enable model'):tr('连接模型 · API Key','連接模型 · API Key','Connect model · API Key'));
  text('baySources',tr('多份材料','多份文件','Add sources'));
  text('bayDesk',tr('工作区','工作區','Workspace'));
  byId('bayDesk').hidden=!!d.mission;
  const a=d.mission, show=a?.kind==='sign';
  const bar=byId('bayContinue');bar.hidden=!a||d.busy;
  if(bar.hidden)return;
  bar.innerHTML='<span>'+(a.kind==='departure'?'':esc(names()[a.kind]||names().worker)+' · ')+tr('续办中','跟進中','In progress')+'</span>'+
   (show?'<button data-task="edit">'+tr('核对或更正','核對或更正','Edit sources')+'</button><button data-task="save">'+(d.baySaved?tr('更新存档','更新存檔','Update saved'):tr('本机保存续办','本機儲存跟進','Save locally'))+'</button>':'')+
   '<button data-task="project">'+tr('工作区','工作區','Workspace')+'</button>'+
   '<button data-task="clear">'+tr('结束并清除','結束並清除','End & clear')+'</button>';
 }
 function clearSaved(){
  for(const key of Object.keys(localStorage)){
   if(key.startsWith(prefix())||key===skillsKey())localStorage.removeItem(key);
  }
  byId('bayMemory').checked=false;
 }
 function forget(d){
  try{if(d.bayKey)localStorage.removeItem(prefix()+d.bayKey);d.baySaved=false;return true}catch{storageNotice();return false}
 }
 function load(){
  try{
   for(const key of Object.keys(localStorage).filter(k=>k.startsWith(prefix()))){
    try{
     const v=JSON.parse(localStorage.getItem(key));
     if(v.state?.kind!=='sign'||!v.state.docs||!Object.entries(v.state.docs).every(([k,s])=>crossKeys.includes(k)&&typeof s==='string'&&s.length<=12000))continue;
     const d=ensureLocalDossier(freshCaseId());
     d.bayKey=key.slice(prefix().length);d.baySaved=true;d.mission=v.state;
     d.lastVisit=Number(v.stamp)||0;d.title=names().sign+' · '+new Date(d.lastVisit).toLocaleDateString();
     d.messages=[{role:'assistant',isSystemMsg:true,rawText:tr('已恢复签约材料。请先核对或更正，再补充问题继续。','已恢復簽約資料。請核對或更正後繼續。','Signing sources restored. Check or edit them, then ask a follow-up.')}];
    }catch{}
   }
  }catch{}
 }
 function save(d){
  if(!confirm(tr('仅在本浏览器明文保存本次核对所用的脱敏材料文字、地区和偏好，直到手动清除。请先核对内容，共用设备请勿保存。继续吗？','只在本機明文儲存遮蔽後的文件文字、地區及偏好，直至手動清除。共用裝置請勿儲存。繼續嗎？','Save masked source text, region and preferences in plain text in this browser until cleared? Check first and avoid shared devices.')))return;
  try{
   d.bayKey??=freshCaseId();
   localStorage.setItem(prefix()+d.bayKey,JSON.stringify({state:d.mission,stamp:Date.now()}));
   d.baySaved=true;paint(d);showToast(tr('已保存，可从对话列表续办','已儲存，可從對話列表繼續','Saved. Resume from your chats.'));
  }catch{storageNotice()}
 }
 byId('bayContinue').onclick=e=>{
  const d=activePractice(),k=e.target.dataset.task;
  if(k==='project')taskDesk.open('project');
  if(k==='edit')edit();
  if(k==='save')save(d);
  if(k==='clear'&&confirm(tr('删除本次对话及本机续办材料？','刪除此對話及本機跟進資料？','Delete this chat and its saved task?')))removeChat(d);
 };
 function edit(files=[]){
  const d=activePractice(),dialog=byId('bayEditor'),state=d.mission?.kind==='sign'?d.mission:{kind:'sign',docs:{}};
  if(d.busy||dialog.open)return;
  const docs={...state.docs},fields={},names=crossNames();
  dialog.innerHTML='<h2>'+tr('同一份工作，多份材料','同一份工作，多份文件','One job, several sources')+'</h2><p>'+tr('粘贴或上传任意一份。请核对识别文字和来源，清空可移除。','貼上或上載任何一份。請核對文字及來源，清空可移除。','Paste or upload any source. Review labels and text. Empty a field to remove it.')+'</p>'+
    '<button type="button" id="bayChoose" class="soft">'+tr('上传材料','上載文件','Upload files')+'</button><input hidden type="file" multiple id="bayFiles" accept=".txt,.pdf,.docx,.jpg,.png,.jpeg"><p id="bayRead" role="status"></p>'+
    ['offer','chat','contract','listing'].map(k=>'<label>'+names[k]+'<textarea rows="2" maxlength="12000" id="bay-'+k+'"></textarea></label>').join('')+
    '<details id="bayVersions"><summary>'+tr('对比旧版合同','比較舊版合約','Compare a previous contract')+'</summary><label>'+tr('旧版原文 · 新版放在上方合同栏','舊版原文 · 新版放在上方合約欄','Previous text · put the new version above')+'<textarea rows="3" maxlength="12000" id="bay-prior" autocomplete="off"></textarea></label><button type="button" id="bayPriorChoose" class="soft">'+tr('上传旧版','上載舊版','Upload previous version')+'</button><input hidden type="file" id="bayPriorFile" accept=".txt,.pdf,.docx,.jpg,.png,.jpeg" aria-label="'+tr('上传旧版','上載舊版','Upload previous version')+'"></details>'+
    '<div class="minorActions"><button id="bayCancel">'+tr('取消','取消','Cancel')+'</button><button id="bayApply" class="jade">'+tr('交给小湾核对','交給小灣核對','Run check')+'</button></div>';
  for(const k of crossKeys){fields[k]=byId('bay-'+k);fields[k].value=docs[k]||''}
  dialog.showModal();
  const add=async batch=>{
   const free=['offer','chat','contract','listing'].filter(k=>!fields[k].value.trim());
   const apply=byId('bayApply'),picker=byId('bayFiles'),note=byId('bayRead');
   const warn=tr('请检查原文，手动粘贴未读到的部分。每份限 5 MB，替换前先清空。','請核對原文並貼上未讀取的部分。每份限 5 MB，替換前請清空。','Check text and paste missing lines. Max 5 MB each. Clear a field before replacing.');
   if(batch.length>free.length||batch.some(f=>f.size>5242880)){note.textContent=warn;return}
   picker.disabled=apply.disabled=true;note.textContent=tr('正在提取文字…','正在擷取文字…','Reading…');
   let partial=false;
   try{
    for(const f of batch){
     if(!dialog.open||!picker.isConnected||!caseIsActive(d))return;
     const fd=new FormData();fd.append('file',f,'input.'+f.name.split('.').pop());fd.append('lang',currentLang);
     const row=await workerResult('signing/extract',{method:'POST',body:fd},22000);
     const k=free.find(x=>({offer:/offer|聘書|录用/i,chat:/hr|聊天|微信|chat/i,contract:/合同|合約|contract/i,listing:/招聘|job|listing/i})[x].test(f.name))||free[0];
     if(fields[k].value.trim())throw Error();
     fields[k].value=row.text;free.splice(free.indexOf(k),1);partial||=row.partial;
    }
    note.textContent=partial?warn:tr('请核对金额、来源和识别结果后再提交。','請核對金額、來源及識別結果再提交。','Verify amounts, labels and extracted text before submitting.');
   }catch{note.textContent=warn}finally{picker.disabled=apply.disabled=false;picker.value=''}
  };
  byId('bayChoose').onclick=()=>byId('bayFiles').click();
  byId('bayPriorChoose').onclick=()=>byId('bayPriorFile').click();
  byId('bayFiles').onchange=e=>add([...e.target.files]);
  const prior=byId('bay-prior'),priorFile=byId('bayPriorFile');
  priorFile.onchange=async()=>{
   const file=priorFile.files[0],apply=byId('bayApply'),picker=byId('bayFiles'),read=byId('bayRead');
   if(!file)return;
   priorFile.value='';
   if(file.size>5242880||prior.value.trim()||apply.disabled){
    read.textContent=tr('旧版限 5 MB，替换前请先清空。','舊版限 5 MB，替換前請先清空。','Max 5 MB. Clear previous text before replacing.');return;
   }
   priorFile.disabled=prior.disabled=apply.disabled=picker.disabled=true;
   read.textContent=tr('正在读取旧版…','正在讀取舊版…','Reading previous version…');
   try{
    const fd=new FormData();fd.append('file',file,'prior.'+file.name.split('.').pop());fd.append('lang',currentLang);
    const row=await workerResult('signing/extract',{method:'POST',body:fd},22000);
    if(!dialog.open||!prior.isConnected||!caseIsActive(d))return;
    if(row.partial||!row.text||row.text.length>12000)throw Error();
    prior.value=row.text;read.textContent=tr('请核对新旧版本顺序和文字。','請核對新舊版本和文字。','Verify version order and extracted text.');
   }catch{read.textContent=tr('旧版未能完整读取，请粘贴核对段落。','舊版未能完整讀取，請貼上核對段落。','Incomplete text. Paste the relevant clauses.')}
   finally{priorFile.disabled=prior.disabled=apply.disabled=picker.disabled=false}
  };
  byId('bayCancel').onclick=()=>dialog.close();
  dialog.onclose=()=>dialog.replaceChildren();
  byId('bayApply').onclick=()=>{
   if(!caseIsActive(d)||d.busy)return;
   const updated=Object.fromEntries(crossKeys.filter(k=>fields[k].value.trim()).map(k=>[k,fields[k].value.trim()]));
   if(prior.value.trim()&&!updated.contract){fields.contract.focus();byId('bayRead').textContent=tr('请补上新版合同。','請補上新版合約。','Add the current version.');return}
   if(!Object.keys(updated).length){fields.offer.focus();return}
   const reported=(state.reported||[]).filter(k=>updated[k]&&updated[k]===docs[k]);
   dialog.close();
   const input=byId('chatInput'),message=input.value.trim()||tr('请核对签约材料','請核對簽約資料','Check these terms before signing');
   input.value='';
   sendWorkerConsult({message,agent:{...state,prior_contract:prior.value.trim(),docs:updated,reported,common_pay:'',pending_sources:[],pending_pay:''},task_focus:'contract'});
  };
  if(files.length)add(files);
 }
 function model(){
  if(hasProvider){if(byId('preferences').hidden)togglePrefs();byId('useAI').focus();return}
  openSettingsPage('model');byId('personalAI').scrollIntoView({block:'center'});
 }
 return {render,rights,paint,consume,compareTurns,expireDrill,load,forget,clearSaved,edit,prompt,model,context,remember};
})();
