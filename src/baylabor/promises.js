// Per-conversation material stays in memory. Optional persistence is limited to a priority enum.
const crossKeys=['listing','chat','offer','contract'];
const crossPrefKey=()=>'bay.sign-focus.v1.'+spaceTag;
function crossNames(){return {listing:tr('招聘页','招聘頁','Job ad'),chat:tr('HR 聊天','HR 對話','HR chat'),offer:'Offer',contract:tr('合同','合約','Contract')}}
function crossTopics(){
 return {...signingCopy(),
  employer:[tr('跟谁签约','跟誰簽約','Who hires you'),
    tr('工作单位和发薪签约单位可能不同。别只看品牌或国企标签。','工作及發薪簽約單位可能不同。別只看品牌。','The workplace brand and your legal employer can differ.'),
    tr('能否写明签约公司、用工形式，以及由谁发工资和缴社保？','可否列明簽約公司、聘用形式，以及由誰發薪和供款？','Could you confirm the employer, hiring arrangement and who pays salary and contributions in writing?')],
  growth:[tr('培养与定岗','培訓與定崗','Training and placement'),
    tr('有机会定岗与已经确定去向有区别。先核实轮岗结束后能否选择城市和岗位。','培訓機會不等於已確定職位，請確認輪調後可否選擇職位及城市。','A possible placement is conditional. Check who chooses your next role and city.'),
    tr('轮岗结束后按什么标准定岗？如果没有目标岗位，有什么安排？','輪調後按甚麼標準定崗？如沒有目標職位，會如何安排？','How is placement decided after rotations, and what happens if my preferred role is unavailable?')],
  salary:[tr('固定工资和浮动部分','固定薪金及浮動部分','Fixed and variable pay'),
    tr('招聘区间可能包括绩效、提成或补贴。先问考核没达标时每月固定发多少。','薪金範圍可能包含獎金、佣金或津貼。先問考核未達標時的固定月薪。','A range may include incentives or allowances. Check what you receive if targets are missed.'),
    tr('能否在录用通知里分开写明固定月薪、浮动部分和考核办法？','可否在聘書列明固定月薪、浮動部分及考核方法？','Could the offer separate base pay, variable pay and the assessment rules?')]
 };
}
function focusChoices(){const t=crossTopics();return {auto:tr('先看差异','先看差異','Differences first'),salary:t.salary[0],overtime:tr('工作强度','工作強度','Workload'),employer:t.employer[0],mobility:tr('工作地点','工作地點','Location'),growth:t.growth[0],insurance:tr('福利保障','福利保障','Benefits')}}
function savedFocus(){try{const f=localStorage.getItem(crossPrefKey());return Object.hasOwn(focusChoices(),f)?f:''}catch{return ''}}
function clearCrossPreference(){try{localStorage.removeItem(crossPrefKey())}catch{storageNotice()}}
function crossState(d){
 return d.cross??={docs:{},notes:{},key:'listing',focus:savedFocus()||'auto',checks:{},sample:false};
}
function crossEntry(d){
 const btn=document.createElement('button');btn.className='crossEntry';
 btn.innerHTML='<span><b>'+tr('招聘时说的，合同里都有吗？','招聘時說的，合約都有嗎？','Did the offer make it into the contract?')+'</b><small>'+tr('对照招聘、HR 聊天、Offer 和合同','核對招聘、HR 對話、聘書和合約','Compare the ad, messages, offer and contract')+'</small></span><span aria-hidden="true">→</span>';
 btn.onclick=openCross;return btn;
}
function openCross(){
 const d=activePractice(),b=crossState(d),origin=d.signing?.original;
 d.crossOpen=true;
 if(origin&&!b.docs.contract&&!b.sample&&!b.report&&!b.busy){
  if(typeof origin==='string'){b.docs.contract=origin;b.key='offer'}
  else {b.key='contract';extractCross([origin]);return}
 }
 paintSigning(d);window.scrollTo(0,0);
}
function leaveCross(){
 const d=activePractice();d.crossOpen=false;paintSigning(d);window.scrollTo(0,0);
}
function deleteCross(){
 const d=activePractice();if(d.cross?.busy)return;
 if(d.cross&&!d.cross.sample&&Object.values(d.cross.docs).some(Boolean)&&!confirm(tr('清除本次对照的材料和结果？','清除此對照的資料及結果？','Clear these comparison materials and results?')))return;
 if(d.drill?.cross){if(d.coachBusy||d.reviewBusy)return;exitDrill(d)}
 d.cross=null;paintCross(d);window.scrollTo(0,0);
}
function crossSample(){
 const d=activePractice(),b=crossState(d);
 if(b.busy||(!b.sample&&Object.values(b.docs).some(Boolean)))return;
 b.docs={listing:tr('深圳，12–18K · 14薪，国企直签，周末双休。','深圳，12–18K · 14薪，國企直簽，週末雙休。','Shenzhen. 12–18K, 14 months salary. Direct hire. Weekends off.'),
 chat:tr('HR 说工作地点固定在深圳，年终奖一般发两个月。','HR 說工作地點固定在深圳，年終獎一般發兩個月。','HR said the workplace is Shenzhen and a bonus is typical.'),
 offer:tr('月薪 15000 元，14薪。工作地点为深圳。','月薪 15000 元，14薪。工作地點為深圳。','Monthly salary CNY 15000, 14 months pay. Workplace Shenzhen.'),
 contract:tr('甲方为第三方派遣单位。基本工资 12000 元，绩效 3000 元视考核发放。年终奖由公司酌情决定。工作地点可根据需要调整至全国各地。','甲方為第三方派遣單位。基本工資 12000 元，績效 3000 元視考核發放。年終獎由公司酌情決定。工作地點可根據需要調整至全國各地。','The employer is a third-party agency. Monthly base salary CNY 12000, variable pay CNY 3000. Annual bonus at company discretion. The workplace may change to any location.')};
 b.sample=true;b.focus='auto';b.notes={};b.key='offer';runCross();
}
function crossStatus(b){
 const count=Object.values(b.docs).filter(v=>v?.trim().length>=4).length;
 byId('crossRun').disabled=count<2||!!b.busy;
 byId('crossCount').textContent=b.error||b.busy||tr('已添加 '+count+' 份 · 至少两份','已加入 '+count+' 份 · 至少兩份',count+' added · minimum 2');
 byId('crossCount').classList.toggle('crossError',!!b.error);
 byId('crossSample').hidden=Object.values(b.docs).some(Boolean);
 for(const t of byId('crossTabs').children)t.classList.toggle('filled',!!b.docs[t.dataset.src]?.trim());
}
async function extractCross(files){
 const d=activePractice(),b=crossState(d);
 if(b.busy||!files.length)return;
 b.error='';
 const free=[b.key,...crossKeys.filter(k=>k!==b.key)].filter(k=>!b.docs[k]?.trim());
 if(files.length>free.length||files.some(f=>!f.size||f.size>5242880)){
  b.error=tr('请用空白来源，每份最多 5 MB。替换前请先清空。','請選空白來源，每份最多 5 MB。更換前請先清空。','Use an empty source, up to 5 MB each. Clear existing text before replacing.');paintCross(d);return
 }
 b.busy=tr('正在读取，请稍候…','正在讀取，請稍候…','Reading documents…');paintCross(d);
 try{
  for(const f of files){
   if(d.cross!==b||localDossiers[d.dossier_id]!==d)return;
   const form=new FormData();form.append('file',f,'source.'+f.name.split('.').pop().toLowerCase());form.append('lang',currentLang);
   const res=await workerFetch('/api/v3/worker/signing/extract',{method:'POST',body:form});
   if(!res.ok)throw Error();
   const x=await res.json();
   const guess=[['contract',/合同|合約|contract/i],['offer',/录用|聘書|offer/i],['chat',/微信|聊天|chat/i],['listing',/招聘|招募|job|jd/i]].find(([key,re])=>free.includes(key)&&re.test(f.name));
   const key=files.length===1&&free.includes(b.key)?b.key:guess?.[0]||free[0];
   free.splice(free.indexOf(key),1);b.key=key;b.docs[key]=x.text;b.notes[key]={ocr:x.kind==='ocr',partial:x.partial,assigned:files.length>1};
  }
 }catch{b.error=tr('有文件未能读取。已保留读到的内容，可直接粘贴其余原文。','部分檔案未能讀取，已保留讀到的內容，可貼上其餘原文。','Could not read a file. Earlier text is kept. Paste the remaining words.')}
 finally{b.busy='';if(d.cross===b&&caseIsActive(d))paintCross(d)}
}
async function runCross(){
 const d=activePractice(),b=crossState(d);if(b.busy)return;
 b.busy=tr('在核对原文…','正在核對原文…','Comparing sources…');b.error='';b.checks={};
 const seq=b.seq=(b.seq||0)+1;
 const valid=()=>localDossiers[d.dossier_id]===d&&d.cross===b&&b.seq===seq;
 const docs=Object.fromEntries(Object.entries(b.docs).filter(([,v])=>v.trim()));
 const body={docs,focus:b.focus==='auto'?null:b.focus,region:b.sample?'PRC':d.jurisdiction||'UNSET',lang:currentLang,progressive:true,use_live_llm:!!(hasProvider&&d.optIn&&!d.isSampleDemo&&!b.sample)};
 paintCross(d);
 try{
  const response=await workerFetch('/api/v3/worker/signing/compare',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(!response.ok)throw Error();
  await readReports(response,x=>{
   if(!valid())return;
   const first=!b.report;b.report=x;b.busy='';
   if(!b.sample&&!d.messages.length&&!d.title){d.title=tr('入职承诺核对','入職承諾核對','Offer verification');delete d.vacant;renderDossierList()}
   if(caseIsActive(d)&&d.crossOpen){paintCross(d);if(first&&byId('view-paycheck').classList.contains('show'))window.scrollTo(0,0)}
  });
 }catch{b.error=tr('请检查网络，并提供两份不同的材料，每份至少四个字符。','請檢查網絡，並提供兩份不同的材料，每份至少四個字元。','Check your connection. Provide two different sources with at least four characters each.')}
 finally{if(valid()){b.busy='';if(b.report?.engine==='pending')b.report.engine='fallback';if(caseIsActive(d)&&d.crossOpen)paintCross(d)}}
}
function paintCross(d){
 if(!caseIsActive(d))return;
 const host=byId('promisePanel');host.hidden=!d.crossOpen;
 byId('crossInvite').replaceChildren(crossEntry(d));
 if(!d.crossOpen){host.replaceChildren();return}
 byId('payRecords').hidden=true;
 const b=crossState(d),names=crossNames(),freeze=b.busy?'disabled':'';
 const nav=`<div class="crossNav"><button onclick="leaveCross()">← ${tr('查合同','查合約','Contract')}</button><button onclick="deleteCross()" ${freeze}>${b.sample?tr('用我的材料','使用我的文件','Use my documents'):tr('清除材料','清除資料','Clear sources')}</button></div>`;
 if(b.report){renderCross(d,b,host,nav);return}
 const hint=tr('选同一份工作的任意两项，粘贴原话或上传文件。','同一份工作任選兩項，貼上原文或上載檔案。','Choose any two sources for the same job. Paste text or add files.');
 const notes=Object.entries(b.notes).map(([k,n])=>names[k]+(n.ocr?' · OCR':'')+(n.partial?tr(' · 只读前 12000 字',' · 只讀首 12000 字',' · first 12,000 characters'):''));
 host.innerHTML=nav+`<div class="crossHeader"><small>${tr('签字前 · 核对承诺','簽署前 · 核對承諾','Before signing')}</small><h1 id="promiseTitle">${tr('说好的，都写进去了吗？','談好的，都寫進去了嗎？','Did they put it in writing?')}</h1><p>${hint}</p></div>
 <div class="crossEditor"><div id="crossTabs">${crossKeys.map(k=>`<button data-src="${k}" aria-pressed="${b.key===k}" ${freeze}>${names[k]}</button>`).join('')}</div>
 <textarea id="crossText" aria-label="${names[b.key]}" maxlength="12000" rows="5" ${freeze} placeholder="${tr('在这里粘贴','在此貼上','Paste here · ')+names[b.key]}"></textarea>
 <input id="crossFiles" hidden type="file" multiple accept=".jpg,.jpeg,.png,.txt,.docx,.pdf">
 <div class="crossButtons"><button id="crossUpload" ${freeze}>＋ ${tr('添加文件','加入檔案','Add files')}</button><select id="crossMove" ${freeze} aria-label="${tr('调整来源','調整來源','Change source')}"><option value="">${tr('调整来源','調整來源','Move to')}</option>${crossKeys.filter(k=>k!==b.key).map(k=>`<option value="${k}">${names[k]}</option>`).join('')}</select>
 <button id="crossRemove" ${freeze}>${tr('清空这份','清除此份','Clear this')}</button></div></div>
 <div id="crossCount" role="status"></div>
 ${notes.length?'<p class="crossNotice">'+esc(notes.join(' / '))+tr('。请核对每份原文和来源，上传多份时可用“调整来源”互换。','。請核對每份原文及來源，可用「調整來源」互換。','. Check text and labels. Use Move to swap sources.')+'</p>':''}
 <div class="crossFocus"><label>${tr('最看重','最重視','Priority')} <select id="crossFocus" ${freeze}>${Object.entries(focusChoices()).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select></label>
 <label><input type="checkbox" id="crossKeep" ${freeze}>${tr('本机记住偏好','此裝置記住偏好','Remember on device')}</label></div>
 <button class="jade" id="crossRun" onclick="runCross()">${tr('对照原文','核對原文','Compare sources')} →</button>
 <div class="minorActions"><button id="crossSample" onclick="crossSample()" ${freeze}>${tr('用示例试一试','以例子試試','Try an example')}</button>
 <button id="crossAI" ${freeze}>${d.optIn&&hasProvider?tr('AI 解读已开','AI 解讀已開','AI review on'):tr('开启 AI 解读','開啟 AI 解讀','Enable AI review')}</button></div>
 <p class="scope">${tr('先遮住身份信息。每份 5 MB 内，支持截图、文字 PDF、DOCX、TXT。材料只在本次页面对话中保留。记住偏好只保存所选优先项，取消勾选即删除。','請遮蓋個人資料。每份 5 MB 內，支援截圖、文字 PDF、DOCX、TXT。文件只留在本頁對話。偏好只保留優先項，取消勾選即刪除。','Redact identifiers. Screenshots, text PDFs, DOCX or TXT up to 5 MB each. Sources stay in this page session. Only your priority is remembered on this device. Uncheck to forget.')}</p>`;
 const input=byId('crossText');input.value=b.docs[b.key]||'';
 input.oninput=()=>{b.docs[b.key]=input.value;b.error='';crossStatus(b)};
 for(const t of byId('crossTabs').children)t.onclick=()=>{b.key=t.dataset.src;paintCross(d)};
 byId('crossRemove').onclick=()=>{delete b.docs[b.key];delete b.notes[b.key];b.error='';paintCross(d)};
 byId('crossMove').onchange=e=>{
  const k=e.target.value;if(!k)return;
  for(const data of [b.docs,b.notes]){const old=data[k];if(data[b.key])data[k]=data[b.key];else delete data[k];if(old)data[b.key]=old;else delete data[b.key]}
  b.key=k;paintCross(d)
 };
 byId('crossUpload').onclick=()=>byId('crossFiles').click();
 byId('crossFiles').onchange=e=>extractCross([...e.target.files]);
 const select=byId('crossFocus'),keep=byId('crossKeep');select.value=b.focus;keep.checked=savedFocus()===b.focus;
 const remember=()=>{try{localStorage.setItem(crossPrefKey(),b.focus)}catch{keep.checked=false;storageNotice()}};
 keep.onchange=()=>keep.checked?remember():clearCrossPreference();
 select.onchange=()=>{b.focus=select.value;if(keep.checked)remember()};
 byId('crossAI').onclick=()=>{if(!hasProvider){openSettingsPage('model');return}helpWithAI();paintCross(d)};
 crossStatus(b);
}
function crossPoint(b,item){
 const [title,note,question]=crossTopics()[item.topic];
 const ai=b.report.insight?.topic===item.topic?b.report.insight:null;
 return {title,note:ai?.risk||note,question:ai?.ask||question,ai};
}
function crossStateNames(){return {
 basis:tr('月薪口径不同','月薪口徑不同','Different pay bases'),
 party:tr('核实签约主体','核實簽約方','Check employer'),
 range:tr('区间不是定薪','範圍並非定薪','Range, not fixed pay'),
 condition:tr('有附加条件','有附加條件','Conditional'),
 absent:tr('合同片段中未找到','合約節錄中未見','Not found in contract excerpt'),
 review:tr('对照原句','核對原句','Compare wording'),single:tr('仅见一处','只見一處','One source'),
 same:tr('所选片段相同','所選節錄相同','Identical excerpts')
}}
function crossCash(c){
 if(!c)return '';
 const f=n=>n.toLocaleString('en-US',{maximumFractionDigits:2});
 return `<section class="crossCash"><small>${tr('一年收入推演','全年收入推算','Annual pay scenario')} · ${c.currency}</small>
 <h2>${tr('如果只拿到固定部分','如果只有固定部分','If only base pay is paid')}</h2>
 <div><span>${tr('按 Offer 月数','按聘書月數','Offer scenario')}<small>${f(c.monthly)} × ${c.months}</small></span><strong>${f(c.target)}</strong></div>
 <div><span>${tr('合同基本工资','合約基本薪金','Contract base')}<small>${f(c.base)} × 12</small></span><strong>${f(c.fixed)}</strong></div>
 <div><span>${tr('两种口径相差','兩種口徑相差','Difference')}</span><strong>${f(Math.abs(c.gap))}</strong></div>
 <p>${tr('假设工作满全年，每一薪等于所列月薪。未计浮动收入及税费，差额不等于损失或欠薪。','假設全年在職，每一薪等於所列月薪。未計浮動收入及稅費，差額不等於損失或欠薪。','Assumes a full year and extra months at the quoted monthly rate. Excludes other variable pay and tax. The difference is not a loss or unpaid wages.')}</p></section>`;
}
function crossSummary(b){
 const r=b.report,parts=r.items.filter(x=>!b.checks[x.topic]).map(x=>crossPoint(b,x).question);
 return parts.length?tr('您好，签约前想请您书面确认以下问题，谢谢！','您好，簽署前煩請書面確認以下問題，謝謝！','Could you confirm these points in writing before I sign?')+'\n'+parts.map((q,i)=>(i+1)+'. '+q).join('\n'):'';
}
function crossDiscussion(){
 const b=activePractice().cross;
 if(!b?.report||b.sample)return;
 const names=b.report.items.map(i=>crossPoint(b,i).title).slice(0,3).join('、');
 openStory('',[tr('签约前该怎么确认','簽署前如何確認','Clarifying terms before signing')+' · '+names,
 tr('我在核对入职材料，想了解大家会怎样确认','我在核對入職資料，想知道大家如何確認','I am comparing hiring documents. How would you check ')+names+'？',
 tr('我已经整理了需要向 HR 核实的问题。','我已整理要向人事部核實的問題。','I have a list of questions for HR.'),''],'contract');
}
function renderCross(d,b,host,nav){
 const r=b.report,names=crossNames(),states=crossStateNames(),pending=r.items.filter(x=>!b.checks[x.topic]);
 const action=tr('去演练','去演練','Practise');
 const tag=b.sample?tr('虚构示例 · ','虛構例子 · ','Illustration · '):'';
 const title=pending.length?tr('先问清','先問清','Check first · ')+crossPoint(b,pending[0]).title:r.items.length?tr('已标完这份清单','已完成標記','Checklist reviewed'):tr('没找到可对照的条款','未找到可對照的條款','No comparable clauses found');
 const info=tr('标记仅供自己跟进。未找到不代表没有约定，案例不预测个人结果。','標記只供自己跟進。未見不表示沒有約定，個案不預測個人結果。','Marks are personal notes. An omitted detail may exist elsewhere. Cases do not predict outcomes.');
 const active=new Set(Array.from(host.querySelectorAll('details[open]')).map(n=>n.closest('article')?.dataset.key));
 host.innerHTML=nav+`<div class="crossHeader"><small>${tag}${r.sources.map(k=>names[k]).join(' · ')}</small><h1 id="promiseTitle">${esc(title)}</h1>
 <p>${info}</p></div>${r.region==='conflict'?'<p class="crossNotice">'+tr('地区线索冲突。先核对工作地与币种，已暂停金额推演、AI 和案例匹配。','地區線索有衝突，請先核對工作地及貨幣。暫停推算、AI 和案例配對。','Conflicting regions. Check location and currency before pay, AI or case analysis.')+'</p>':''}
 ${Object.values(b.notes).some(n=>n.ocr||n.partial)?'<p class="crossNotice">'+tr('含图片识别或截取内容，请对照原件确认数字和缺漏。','含相片辨識或截取結果，請核對原件。','OCR or partial text. Check all figures against the originals.')+'</p>':''}
 ${crossCash(r.cash)}
 <div class="crossNav"><button onclick="editCross()">← ${tr('补充或改正','補充或修正','Edit sources')}</button><span>${pending.length} ${tr('项待确认','項待確認','to check')}</span></div>
 <p class="scope" role="status">${r.engine==='pending'?tr('原文已就绪，AI 正在核对差异…','原文已備妥，AI 正在核對…','Excerpts ready. AI review in progress…'):r.engine==='fallback'?tr('AI 没有给出可核实的依据，保留原文核对。','AI 未提供可核實依據，保留原文核對。','No verified AI result. Showing original excerpts.'):''}</p>
 ${r.items.map((item,i)=>{
  const p=crossPoint(b,item),done=!!b.checks[item.topic];
  return `<article class="crossItem" data-key="${item.topic}" data-done="${done}"><div class="crossNav"><span>${states[item.state]}</span><label><input type="checkbox" data-checked="${i}" ${done?'checked':''}>${tr('我已核实','我已核實','I checked this')}</label></div>
  <h2>${p.title}</h2>
  <dl>${item.refs.map(x=>`<div><dt>${names[x.source]} <small>· L${x.line}</small></dt><dd>${esc(x.quote)}</dd></div>`).join('')}</dl>
  <p>${p.ai?'<b>'+tr('AI 对照 · ','AI 核對 · ','AI review · ')+'</b>':''}${esc(p.note)}</p>
  <div class="askLine">${esc(p.question)}</div>
  <div class="minorActions"><button data-copyq="${i}">${tr('复制问法','複製問法','Copy')}</button><button class="jade" data-drill="${i}">${action} →</button></div>
  ${caseNote(r.region,item.topic,item.refs.map(x=>x.quote).join(' '))}</article>`;
 }).join('')}
 <div class="crossEnd"><button class="jade" id="crossCopy" ${pending.length?'':'disabled'}>${tr('复制待确认问题给 HR','複製待確認問題給 HR','Copy open questions for HR')}</button>
 ${!b.sample&&r.items.length?'<button onclick="crossDiscussion()">'+tr('整理匿名讨论草稿','整理匿名討論草稿','Draft a discussion')+'</button>':''}
 ${forumLink('contract',tr('看大家怎么问','看大家怎樣問','See discussions'))}</div>`;
 for(const x of host.querySelectorAll('details'))if(active.has(x.closest('article')?.dataset.key))x.open=true;
 byId('crossCopy').onclick=()=>copyPlainText(crossSummary(b));
 host.querySelectorAll('[data-copyq]').forEach(el=>el.onclick=()=>copyPlainText(crossPoint(b,r.items[el.dataset.copyq]).question));
 host.querySelectorAll('[data-drill]').forEach(el=>el.onclick=()=>beginDrill(r.items[el.dataset.drill],b));
 host.querySelectorAll('[data-checked]').forEach(el=>el.onchange=()=>{const i=r.items[el.dataset.checked];b.checks[i.topic]=el.checked;paintCross(d);host.querySelector('[data-checked="'+el.dataset.checked+'"]').focus({preventScroll:true})});
}
function editCross(){
 const d=activePractice(),b=d.cross;
 b.seq++;b.report=null;paintCross(d);window.scrollTo(0,0);
}
function drillStyles(){return {open:tr('愿意协商','願意協商','Collaborative'),firm:tr('强势施压','強硬施壓','Firm'),friendly:tr('温和劝签','溫和勸簽','Reassuring'),delay:tr('拖延回避','拖延迴避','Evasive'),formal:tr('重视条款','注重條款','Formal')}}
function beginDrill(item,b=null,ask=''){
 const d=activePractice(),input=byId('coachInput');
 if(d.coachBusy||d.reviewBusy)return showToast(tr('请等本轮结束','請等本輪結束','Finish the current turn first'));
 if((input.value||d.coachFile)&&!confirm(tr('替换当前演练草稿？','取代目前演練草稿？','Replace this practice draft?')))return;
 const question=ask||(b?crossPoint(b,item).question:crossTopics()[item.topic][2]);
 const sample=item.job?item.sample:b?b.sample:d.signing?.sample;
 d.drill={agent:!!b?.agent,cross:!!b,job:!!item.job,sample:!!sample,payload:{topic:item.topic,ask:question,style:b?.agent?b.style:'open',
    excerpts:item.job?item.excerpts:b?item.refs.slice(0,4).map(x=>x.source+' · '+x.quote):[item.quote]}};
 d.drillFrom=d.coachTurns.length;d.review=null;d.practiceRun=(d.practiceRun||0)+1;d.coachFile=null;d.failedLine=null;
 input.value=question;switchTab('tools');selectStudio(false);chooseRole('hr');renderCoachFeed(d);
 byId('practiceBrief').scrollIntoView({block:'start'});
}
function exitDrill(d=activePractice()){
 if(d.coachBusy||d.reviewBusy)return;
 if(byId('coachInput').value===d.drill?.payload.ask)byId('coachInput').value='';
 d.drill=null;d.drillFrom=d.coachTurns.length;d.review=null;chooseRole('coach');renderCoachFeed(d)
}
function paintDrill(d){
 const el=byId('practiceBrief'),x=d.drill;el.hidden=!x;
 if(!x){el.replaceChildren();return}
 const styles=drillStyles(),busy=d.coachBusy||d.reviewBusy;
 el.innerHTML=`<div class="crossNav"><strong>${tr('模拟 HR','模擬 HR','Simulated HR')} · ${crossTopics()[x.payload.topic][0]}</strong>
 <button class="soft" id="leaveDrill" ${busy?'disabled':''}>${tr('结束专项','結束專項','Leave drill')}</button></div>
 <label>${tr('对方风格','對方風格','HR style')} <select id="hrStyle" ${busy?'disabled':''}>${Object.entries(styles).map(([k,v])=>'<option value="'+k+'">'+v+'</option>').join('')}</select></label>
 <details><summary>${tr('这次要确认的事','今次要核實的事','What to confirm')}</summary><p>${esc(x.payload.ask)}</p>${x.payload.excerpts.map(q=>'<p>'+esc(q)+'</p>').join('')}</details>
 <small>${tr('开场白已放入输入框，可修改再发送。模拟答复不代表公司承诺。','開場白已放入輸入框，可修改再發送。模擬回覆不代表公司承諾。','Edit the opening before sending. Simulated answers are not employer commitments.')}</small>`;
 byId('hrStyle').value=x.payload.style;byId('hrStyle').onchange=e=>{x.payload.style=e.target.value};
 byId('leaveDrill').onclick=()=>exitDrill();
}
function drillRecap(d,r){
 const words=d.coachTurns.slice(d.drillFrom).slice(-12).map(x=>x.user).join('\n');
 const checks=[[tr('要求书面确认','要求書面確認','Requested written terms'),/书面|書面|邮件|電郵|写明|列明|附件|in writing|written|email|annex/i],
 [tr('提到答复时间','提到回覆時間','Mentioned response time'),/何时|何時|什么时候|幾時|回复时间|答复时间|周[一二三四五]|明天|之前|when|by tomorrow|deadline/i],
 [tr('提出备选方案','提出替代方案','Proposed a fallback'),/如果|不行的话|否则|否則|替代|备选|備選|若|instead|if |alternative/i]];
 return `<div class="drillRecap"><b>${tr('从你的发言中识别到','從你的發言中辨識到','In your own words')}</b>${checks.map(([title,re])=>'<p>'+(re.test(words)?'✓ ':'○ ')+title+'</p>').join('')}
 <button class="soft" id="repeatGap" onclick="retryDrill()">${tr('针对不足再练','針對不足再練','Retry the gap')}</button>
 <button class="soft" onclick="${d.drill.agent?"switchTab('advisor')":d.drill.job?"openJobs('offer')":"switchTab('paycheck')"}">${tr('回到原文核实','回到原文核實','Check the sources')}</button></div>`;
}
function retryDrill(){
 const d=activePractice();if(!d.drill||!d.review)return;
 const q=d.review.content.better_phrase;
 d.drillFrom=d.coachTurns.length;d.review=null;byId('coachInput').value=q;renderCoachFeed(d);continuePractice();
}
