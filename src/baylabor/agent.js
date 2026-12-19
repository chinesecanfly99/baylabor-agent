// State belongs to the active dossier. Only a deliberate save retains signing excerpts.
const bayAgent=(()=>{
 const prefix='bay.agent.1.'+spaceTag+'.';
 const skillsKey='bay.skills.1.'+spaceTag;
 const names=()=>({
  recall:tr('恢复本案进度','恢復個案進度','Resume case'),
  worker:tr('明确目标','釐清目標','Clarify goal'),sign:tr('签约前核对','簽署前核對','Before signing'),
  compare:tr('对照多份材料','對照多份文件','Compare sources'),clauses:tr('筛查合同条款','檢查合約條款','Check clauses'),
  extract:tr('定位关键原句','找出關鍵原文','Locate excerpts'),calculate:tr('计算两种年薪','計算兩種年薪','Compare annual pay'),
  lookup:tr('检索本地官方资料库','搜尋本機官方資料庫','Search local official index'),draft:tr('拟写 HR 询问稿','草擬 HR 查詢','Draft HR message'),
  ask:tr('等待补充','等待補充','Await input'),finish:tr('完成任务','完成任務','Finish'),review:tr('复核执行结果','覆核執行結果','Verify results'),
  departure:tr('离职权益核算','離職權益核算','Exit terms'),paycheck:tr('工资核对','薪金核對','Pay check'),
  offers:tr('比较两个岗位','比較兩個職位','Compare jobs'),resume:tr('匹配求职方向','配對求職方向','Match job skills'),
  rank:tr('选择求职方向和练习','選擇求職方向及練習','Prioritise a career track'),coach:tr('谈判演练','談判演練','Rehearse with HR'),planner:tr('模型规划','模型規劃','Planner'),region:tr('工作地区','工作地區','Region'),
  screen:tr('文档安全检查','文件安全檢查','Screen content'),external:tr('外部操作','外部操作','External action')
 });
 function modes(){return {live:tr('模型规划','模型規劃','Model planned'),rules:tr('规则模式','規則模式','Rules only'),
  mixed:tr('模型规划 · 部分规则接管','模型規劃 · 部分規則接手','Model + rules fallback'),
  fallback:tr('模型未完成规划 · 规则接管','模型未完成規劃 · 規則接手','Planner unavailable · rules fallback')}}
 function trace(a){
  const n=names(),who={guard:tr('程序','程式','Check'),rules:tr('规则','規則','Rule'),model:tr('模型','模型','Model')};
  const status={template:tr('措辞未通过，改用模板','措辭未通過，改用範本','Wording rejected, template used'),conflict:tr('发现冲突','發現衝突','Conflict'),empty:tr('未找到匹配项','未有相符資料','No match'),retry:tr('未通过，重新规划','未通過，重新規劃','Failed, replan'),
   failed:tr('已停止重试','已停止重試','Stopped retrying'),partial:tr('部分未完成','部分未完成','Partial'),blocked:tr('已拦截','已攔截','Blocked'),
   missing:tr('资料不足','資料不足','Missing data'),budget:tr('已到调用上限','已達呼叫上限','Limit reached'),invalid:tr('拒绝无效动作','拒絕無效動作','Rejected invalid action'),unavailable:tr('不可用','無法使用','Unavailable')};
  return '<details class="bayTrace"><summary>'+tr('查看执行记录','查看執行記錄','Activity')+' · '+a.events.length+'</summary><ol>'+a.events.map(e=>
   '<li><small>'+who[e.by]+(e.phase==='review'?tr('复核','覆核',' review'):'')+'</small> '+(e.instead_of?'<s>'+esc(n[e.instead_of])+'</s> → ':'')+esc(n[e.tool])+(status[e.status]?' · '+status[e.status]:'')+
   (e.revised_from?'<div>'+tr('调整计划','調整計劃','Revised plan')+' · <s>'+esc(n[e.revised_from])+'</s> → '+esc(n[e.then[0]])+'</div>':'')+
   (e.then?.length?'<div>'+tr('预计下一步','預計下一步','Plan')+' · '+e.then.map(k=>esc(n[k])).join(' → ')+'</div>':'')+'</li>').join('')+'</ol></details>'
 }
 function gaps(a){
  const sources=(a.state.pending_sources||[]).map(k=>crossNames()[k]).join(' / ');
  const q={
   update:tr('新说法涉及已提交的材料，暂不计算。请点「核对或更正」确认下列原文。','新說法涉及已提交的文件，暫不計算。請點「核對或更正」確認以下原文。','New information affects existing sources. Calculation paused. Use Edit sources to confirm the text. ')+sources,
   sources:tr('能贴出最拿不准的那句承诺或合同原文吗？可直接写“HR 说…”或“合同写…”。','可以貼出最有疑問的承諾或合約原文嗎？可直接寫「HR 話…」或「合約寫…」。','Paste a promise or clause. Start with “HR said…” or “Contract says…”.'),
   contract:tr('请补充对应的合同原文或附件。','請補充相應的合約原文或附件。','Please add the matching contract wording.'),
   wording:tr('未定位到关键条款。请贴出相关原文。','未找到關鍵條款。請貼出相關原文。','No relevant clause found. Paste the exact wording.'),
   UNSET:tr('实际工作地在哪里？确认后再选地区资料和币种。','實際工作地在哪裏？確認後再選地區資料和幣種。','Where will you work? This affects currency and reference sources.'),
   conflict:tr('地区或币种有冲突。请核对材料和地区选择，已暂停金额推算。','地區或幣種有衝突。請核對文件及地區選擇，已暫停金額推算。','Region or currency conflict. Check the sources and region before calculating.'),
   conditions:tr('有条件或不明确的发薪安排，暂不计算。请核实哪些月份固定发放，哪些取决于考核。','有條件或未明確的發薪安排，暫不計算。請確認哪些屬固定薪金、哪些視乎考核。','Calculation paused. Confirm which payments are fixed and which depend on performance or other conditions.'),
   amounts:tr('请确认两边的月薪及固定发薪月数。如基数相同，可回复“两边月薪都是…元”。','請分別補充兩邊明確的月薪及固定發薪月數。範圍或有條件的花紅暫不計入。','Confirm each monthly rate and fixed months. Ranges and conditional bonuses are excluded.'),
   written:tr('请 HR 在签署前书面确认差异，并标出适用条款。','簽署前請 HR 書面確認差異及適用條款。','Ask HR to reconcile the difference in writing before signing.'),
   goal:tr('你想解决的是签约、核薪、离职、选岗，还是和 HR 沟通？','你想處理簽約、核薪、離職、選職，還是與 HR 溝通？','Are you checking terms, pay, departure, jobs or a reply to HR?'),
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
 function render(a,latest){
  const n=names(),msg=a.drafts?.[currentLang],p=a.practice;
  const target={numbers:tr('核算差额','核算差額','Compare amounts'),message:tr('起草询问','草擬查詢','Draft a question'),evidence:tr('核对证据','核對證據','Check evidence')};
  const title=(a.kind==='sign'&&target[a.state.objective])||n[a.kind]||n.worker;
  let output='<section class="bayRun"><header><b>'+title+'</b><span>'+modes()[a.mode]+'</span></header>';
  const path=a.events.filter(e=>e.by!=='guard'&&e.tool!=='planner').map(e=>n[e.tool]);
  if(path.length)output+='<div class="bayRoute">'+path.map(esc).join(' → ')+'</div>';
  if(a.recalled?.length)output+='<small>'+tr('已参考工具记录','已參考工具記錄','Reused tool history')+' · '+a.recalled.map(k=>n[k]).join(' / ')+'</small>';
  output+=trace(a);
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
  if(a.advice?.language===currentLang)output+='<p>'+esc(a.advice.text)+'</p>';
  output+=gaps(a);
  if(msg)output+='<div class="bayDraft"><b>'+tr('给 HR 的草稿 · 未发送','給 HR 的草稿 · 未傳送','Draft to HR · unsent')+'</b><blockquote>'+esc(msg)+'</blockquote>'+
   '<button class="soft" data-bay="copy">'+tr('复制草稿','複製草稿','Copy draft')+'</button><button class="soft" data-bay="practice">'+tr('用这句演练','用這句演練','Practise this')+' →</button></div>';
  if(p)output+='<div class="bayDraft"><b>'+tr('模拟对话','模擬對話','Rehearsal')+'</b><blockquote>'+esc(p.speech)+'</blockquote><p>'+esc(p.content.tip)+'</p><button class="soft" data-bay="practice">'+tr('继续演练','繼續演練','Practise')+' →</button></div>';
  return output+'</section>';
 }
 byId('chatFeed').addEventListener('click',e=>{
  const b=e.target.closest('[data-bay]');if(!b)return;
  if(b.dataset.bay==='jump'){
   b.closest('.bayRun').querySelector('.bayDraft')?.scrollIntoView({block:'nearest'});return;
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
  try{return JSON.parse(localStorage.getItem(skillsKey))||null}catch{return null}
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
   localStorage.setItem(skillsKey,JSON.stringify({focus:state.focus,short:state.short,skills:[...old.skills,...delta].slice(-32)}));
  }catch{storageNotice()}
 }
 byId('bayMemory').onchange=e=>{
  if(!e.target.checked){
   try{localStorage.removeItem(skillsKey)}catch{storageNotice()}
   return;
  }
  if(!confirm(tr('允许本浏览器的新对话参考关注点、简短偏好和最近 32 条工具成败记录？不含原文、金额、身份或密钥。关闭即删除。','允許本機新對話參考關注點、簡短偏好和最近 32 筆工具成敗記錄？不含原文、金額、身分或密鑰。關閉即刪除。','Allow new chats here to reuse your priority, brevity preference and last 32 tool outcomes? Excludes source text, amounts, identity and keys. Uncheck to erase.'))){e.target.checked=false;return}
  try{localStorage.setItem(skillsKey,JSON.stringify({skills:[]}));remember(activePractice())}catch{e.target.checked=false;storageNotice()}
 };
 function paint(d){
  text('bayMemoryLabel',tr('允许跨对话记住偏好与工具成败（本机）','允許跨對話記住偏好及工具成敗（本機）','Remember preferences and tool outcomes across chats on this device'));
  byId('bayMemory').checked=!!preferences();
  text('bayExample',tr('试试核对 14 薪','試試核對 14 薪','Try a pay discrepancy'));
  text('bayMode',d.optIn&&hasProvider?tr('模型已接入','模型已連接','Model connected'):hasProvider?tr('开启模型规划','啟用模型規劃','Enable model'):tr('连接模型 · API Key','連接模型 · API Key','Connect model · API Key'));
  text('baySources',tr('多份材料','多份文件','Add sources'));
  const a=d.mission, show=a?.kind==='sign';
  const bar=byId('bayContinue');bar.hidden=!a||d.busy;
  if(bar.hidden)return;
  bar.innerHTML='<span>'+esc(names()[a.kind]||names().worker)+' · '+tr('续办中','跟進中','In progress')+'</span>'+
   (show?'<button data-task="edit">'+tr('核对或更正','核對或更正','Edit sources')+'</button><button data-task="save">'+(d.baySaved?tr('更新存档','更新存檔','Update saved'):tr('本机保存续办','本機儲存跟進','Save locally'))+'</button>':'')+
   '<button data-task="clear">'+tr('结束并清除','結束並清除','End & clear')+'</button>';
 }
 function forget(d){
  try{if(d.bayKey)localStorage.removeItem(prefix+d.bayKey);d.baySaved=false;return true}catch{storageNotice();return false}
 }
 function load(){
  try{
   for(const key of Object.keys(localStorage).filter(k=>k.startsWith(prefix))){
    try{
     const v=JSON.parse(localStorage.getItem(key));
     if(v.state?.kind!=='sign'||!v.state.docs||!Object.entries(v.state.docs).every(([k,s])=>crossKeys.includes(k)&&typeof s==='string'&&s.length<=12000))continue;
     const d=ensureLocalDossier(freshCaseId());
     d.bayKey=key.slice(prefix.length);d.baySaved=true;d.mission=v.state;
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
   localStorage.setItem(prefix+d.bayKey,JSON.stringify({state:d.mission,stamp:Date.now()}));
   d.baySaved=true;paint(d);showToast(tr('已保存，可从对话列表续办','已儲存，可從對話列表繼續','Saved. Resume from your chats.'));
  }catch{storageNotice()}
 }
 byId('bayContinue').onclick=e=>{
  const d=activePractice(),k=e.target.dataset.task;
  if(k==='edit')edit();
  if(k==='save')save(d);
  if(k==='clear'&&confirm(tr('删除本次对话及本机续办材料？','刪除此對話及本機跟進資料？','Delete this chat and its saved task?')))removeChat(d);
 };
 function edit(files=[]){
  const d=activePractice(),dialog=byId('bayEditor'),state=d.mission?.kind==='sign'?d.mission:{kind:'sign',docs:{}};
  if(d.busy||dialog.open)return;
  const docs={...state.docs},fields={},names=crossNames();
  dialog.innerHTML='<h2>'+tr('同一份工作，多份材料','同一份工作，多份文件','One job, several sources')+'</h2><p>'+tr('粘贴或上传任意一份。请核对识别文字和来源，清空可移除。','貼上或上載任何一份。請核對文字及來源，清空可移除。','Paste or upload any source. Review labels and text. Empty a field to remove it.')+'</p>'+
    '<input type="file" multiple id="bayFiles" accept=".txt,.pdf,.docx,.jpg,.png,.jpeg"><p id="bayRead" role="status"></p>'+
    ['offer','chat','contract','listing'].map(k=>'<label>'+names[k]+'<textarea rows="2" maxlength="12000" id="bay-'+k+'"></textarea></label>').join('')+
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
  byId('bayFiles').onchange=e=>add([...e.target.files]);
  byId('bayCancel').onclick=()=>dialog.close();
  dialog.onclose=()=>dialog.replaceChildren();
  byId('bayApply').onclick=()=>{
   if(!caseIsActive(d)||d.busy)return;
   const updated=Object.fromEntries(crossKeys.filter(k=>fields[k].value.trim()).map(k=>[k,fields[k].value.trim()]));
   if(!Object.keys(updated).length){fields.offer.focus();return}
   const reported=(state.reported||[]).filter(k=>updated[k]&&updated[k]===docs[k]);
   dialog.close();
   const input=byId('chatInput'),message=input.value.trim()||tr('请核对签约材料','請核對簽約資料','Check these terms before signing');
   input.value='';
   sendWorkerConsult({message,agent:{...state,docs:updated,reported,common_pay:'',pending_sources:[]},task_focus:'contract'});
  };
  if(files.length)add(files);
 }
 function model(){
  if(hasProvider){if(byId('preferences').hidden)togglePrefs();byId('useAI').focus();return}
  switchTab('privacy');byId('personalAI').scrollIntoView({block:'center'});
 }
 return {render,paint,load,forget,edit,prompt,model,context,remember};
})();
