// Each note is a possible dispute and a question, not a prediction or finding of illegality.
function signingCopy(){
 return {
 mobility:[tr('调岗和工作地点','調職與工作地點','Transfers'),tr('如果调动范围没有边界，入职后可能遇到跨城通勤、岗位变化或调薪。','調職範圍不清，可能涉及跨區通勤、換職位或調薪。','An open-ended transfer clause may mean a longer commute or a change in duties or pay.'),tr('能否写明常驻地点、可调动范围，以及跨城或降薪是否需双方书面同意？','可否寫明工作地點、調職範圍，以及跨區或減薪是否要雙方書面同意？','Can we specify the usual workplace and whether a move or pay cut needs written agreement?')],
 bonus:[tr('奖金兑现条件','花紅發放條件','Bonus eligibility'),tr('完成全年目标后，如果发放日已离职，双方可能对是否发放、按什么比例发放有分歧。','完成全年目標後，若在派發花紅前離職，可能對資格或比例有爭議。','Leaving after hitting a target but before payout can lead to disputes about eligibility.'),tr('能否写明考核标准、发放日期，以及发放前离职时如何结算？','可否寫明考核標準、發放日期及離職時如何結算？','Could you confirm the targets, payout date and how leaving before that date affects payment?')],
 competition:[tr('离职后的择业限制','離職後的擇業限制','Non-compete scope'),tr('换工作时，新岗位是否属于竞争业务、你接触过哪些保密信息，都可能成为争议焦点。','轉工時，新職位是否屬競爭業務、你接觸過甚麼機密資料，都可能有爭議。','A future role could be disputed. The actual confidential information you had access to may matter.'),tr('请列明限制的业务、地域、期限、补偿和解除方式，能否只限于实际接触的保密业务？','請列明業務範圍、地域、期限、補償和解除方式，可否只限實際接觸的保密業務？','Could we list the restricted activities, locations, period, compensation and release terms?')],
 overtime:[tr('加班怎么算','加班如何計算','Overtime'),tr('遇到临时加班时，口头安排、审批记录和包薪范围可能对不上。','臨時加班時，口頭安排、批核紀錄和包薪範圍可能有出入。','Verbal requests and approval records may not match the hours covered by an inclusive rate.'),tr('哪些工时已计入工资？临时加班由谁确认、如何记录和结算？','哪些工時已計入薪金？臨時加班由誰確認、如何記錄和結算？','Which hours are included and how are extra hours approved, recorded and compensated?')],
 probation:[tr('试用期怎么过','試用期安排','Probation'),tr('录用条件或评分方式不明确，转正时可能临时增加考核要求。','錄用條件不清，轉正時可能臨時增加考核要求。','Unclear criteria can lead to moving targets near the end of probation.'),tr('请把试用期起止日、工资、录用条件和考核方式写进附件，可以吗？','可否把試用期起止日、薪金、錄用條件和考核方式寫入附件？','Can we attach the dates, pay, assessment criteria and review process?')],
 insurance:[tr('参保与供款','參保與供款','Contributions'),tr('入职后才发现办理时间或供款基数与预期不同，可能出现记录空档。','入職後才發現辦理日期或供款基數不同，紀錄可能有空檔。','A later enrolment date or unexpected contribution basis may leave gaps in your records.'),tr('能否写清参保安排、开始时间、计算基数，以及在哪里查看记录？','可否列明登記安排、開始日期、供款基數和查閱紀錄的方法？','Can we confirm the start date, contribution basis and where to check the records?')],
 training:[tr('离职时要还多少钱','離職時的還款條件','Repayment terms'),tr('提前离职时，哪些费用算培训费、是否随任职时间递减，可能说不清。','提早離職時，哪些費用算培訓費、是否按任職時間遞減，可能有爭議。','An early departure may trigger a dispute over actual costs and the amount still owed.'),tr('请列明触发条件、费用凭证、金额上限和逐月递减办法。','請列明觸發條件、費用憑證、金額上限和按月遞減方法。','Please specify the trigger, receipts, cap and monthly reduction schedule.')],
 salary:[tr('固定收入与浮动部分','固定與浮動收入','Variable pay'),tr('口头承诺的月薪可能包含浮动部分，考核变化会影响实发。','口頭承諾的月薪可能包含浮動部分，考核改動會影響實收。','The stated package may include a variable portion affected by changes in targets.'),tr('每月固定部分是多少？能否附上绩效或提成公式和结算示例？','每月固定部分是多少？可否附上績效或佣金公式和例子？','What is guaranteed each month? Can you attach the formula and a worked example?')],
 exit:[tr('谁能提前终止合同','提早終止合約','Termination'),tr('离职原因、通知日期和最后工作日可能各有说法，影响交接和尾薪。','離職原因、通知日期和最後工作日可能各有說法，影響交接和尾薪。','Different interpretations of the notice date can affect handover and final pay.'),tr('请明确双方终止条件、通知方式、最后工作日和尾薪结算安排。','請列明雙方終止條件、通知方式、最後工作日和尾薪結算安排。','Please specify termination grounds, notice, last working day and final settlement.')],
 policy:[tr('合同外的规则','合約以外的規則','Policies outside the contract'),tr('没拿到引用的制度或附件，就难确认签字时同意的是哪个版本。','沒有相關制度或附件，難以確認簽署時同意的是哪個版本。','Without the referenced attachment you may not know which version you agreed to.'),tr('能否先给我带日期的完整附件，并写明以后修改如何通知和确认？','可否先給我有日期的完整附件，寫明日後如何通知及確認改動？','May I review the dated attachments and the change notification process first?')],
 blank:[tr('关键信息留白','關鍵資料留白','Blank fields'),tr('空白处之后填入的内容可能与口头约定不同。','空白位置日後填入的內容可能不同。','Later additions might differ from the verbal offer.'),tr('请先填齐这些空白，确认双方留存的版本一致后再签好吗？','請先填妥空白，確認雙方版本一致後再簽好嗎？','Could we complete the blanks and check both copies before signing?')]
 };
}
function practiceText(value){
 if(activePractice().drill)exitDrill();
 const el=byId('coachInput');
 if(el.value&&!confirm(tr('替换当前演练草稿？','取代現有演練草稿？','Replace the practice draft?')))return;
 el.value=value;switchTab('tools');selectStudio(false);el.focus({preventScroll:true});el.scrollIntoView({block:'center'});
}
function openPayRecords(){
 switchTab('paycheck');const el=byId('payRecords');el.hidden=false;el.open=true;
 requestAnimationFrame(()=>el.scrollIntoView({block:'start'}));
}
function paintSigning(d){
 const report=byId('signReport'),x=d.signing,busy=!!d.signBusy;
 const edition=editionState(d),panel=byId('signEditions');
 byId('editionInvite').replaceChildren(editionEntry(d));
 panel.hidden=!edition.open;
 if(edition.open){
  for(const id of ['signStart','signReport','signMessage','promisePanel','payRecords'])byId(id).hidden=true;
  paintEditions(d,edition);return
 }
 panel.replaceChildren();
 byId('signStart').hidden=!!x||!!d.crossOpen;report.hidden=!x||!!d.crossOpen;
 paintCross(d);
 byId('payRecords').hidden=!(x?.pay||d.lastPaycheckObj||Object.keys(d.paychecks||{}).length||byId('payRecords').open);
 text('payEntry',tr('已有工资单？展开核对和月度记录','已有糧單？展開核對及每月紀錄','Have a payslip? Check pay and monthly records'));
 text('signTitle',tr('签字前，先看看这份合同','簽署前，先看看這份合約','Before you sign'));
 text('signHint',tr('我会圈出值得追问的原话，帮你想好怎么问 HR。','我會標出值得追問的原句，幫你想好怎樣問人事部。','Find unclear wording and get questions to ask HR.'));
 text('signFormats',tr('照片、截图、文字版 PDF、DOCX 或 TXT · 5 MB 内','相片、截圖、文字版 PDF、DOCX 或 TXT · 5 MB 內','JPG, PNG, text PDF, DOCX or TXT · Up to 5 MB'));
 text('signPrivacy',tr('请先遮住姓名、证件号和签名。文件仅用于本次检查。检索法院时只发送争议关键词。','請先遮蓋姓名、證件號碼和簽名。檔案只用於今次檢查。搜尋法院時只發送爭議關鍵詞。','Cover names, IDs and signatures first. Files are processed for this check only. Court searches use generic keywords.'));
 byId('signUpload').innerHTML=glyph('attach')+tr('拍照或上传合同','拍照或上載合約','Choose a photo or contract');
 byId('contractText').placeholder=tr('也可以只粘贴你拿不准的那一条…','也可只貼上你有疑問的條款…','Or paste the clause you’re unsure about…');
 text('checkTerms',tr('检查','檢查','Check'));text('sampleTerms',tr('没有合同？看一份示例','沒有合約？看一份例子','Try an example'));
 text('signAI',d.optIn?tr('AI 解读已开','AI 解讀已開','AI review on'):tr('启用 AI 解读','啟用 AI 解讀','Enable AI review'));byId('signAI').hidden=!hasProvider||!!d.isSampleDemo;
 for(const id of ['signUpload','sampleTerms','contractText','checkTerms','signAI'])byId(id).disabled=busy;
 const msg=byId('signMessage');msg.hidden=!busy&&!d.signError;
 msg.textContent=busy?tr('正在逐条阅读…','正在逐條閱讀…','Reading your terms…'):d.signError||'';
 if(!x){report.replaceChildren();return}
 const dict=signingCopy(),fields={pay:tr('固定工资','固定薪金','fixed pay'),place:tr('工作地点','工作地點','workplace'),hours:tr('工时','工時','hours')};
 const copy=tr('复制问法','複製問法','Copy'),ask=tr('去演练','去演練','Practice');
 const items=x.items.map(({line,topic,quote,priority},i)=>{
 const [title,note,hr]=dict[topic];
 return `<article class="termPoint"><small>${priority?tr('优先确认','優先確認','Check first'):tr('核对细节','核對細節','Details')} · ${tr('提取文本第 '+line+' 行','擷取文字第 '+line+' 行','Extracted line '+line)}</small><h3>${title}</h3>
 <blockquote>${esc(quote)}</blockquote><p>${note}</p><div class="askLine">${hr}</div>
 <div class="minorActions"><button onclick="copyPlainText(signingCopy().${topic}[2])">${copy}</button><button onclick="beginDrill(activePractice().signing.items[${i}])">${ask} →</button></div>
 <div id="caseFor${i}" class="caseFor"></div></article>`;
 }).join('');
 const title=x.items.length?tr('签前建议问清 '+x.items.length+' 件事','簽前建議問清 '+x.items.length+' 件事',x.items.length+' points to clarify'):tr('这段文字没匹配到重点条款','這段文字未配對到重點條款','No matching terms in this text');
 report.innerHTML=`<div class="minorActions"><button onclick="clearSigning()">← ${tr('换一份合同','換一份合約','Another contract')}</button><button onclick="copyTerms()" ${items?'':'hidden'}>${tr('复制全部问题','複製全部問題','Copy questions')}</button></div>
 <h2>${title}</h2><p class="scope">${x.sample?tr('示例 · ','例子 · ','Example · '):''}${tr('只检查读到的文字，未标出不代表安全。案例不预示结果。','只檢查讀到的文字，未標出不代表安全。案例不預示結果。','Only extracted text was checked. Unflagged terms may still pose risks. Outcomes vary.')}</p>
 ${x.partial||x.kind==='ocr'?'<p class="alertLine">'+tr('请对照原件核实识别结果。只检查已提取的前 12,000 字。','請對照原件核實辨識結果。只檢查首 12,000 字。','Check the extraction against the original. Only the first 12,000 characters were reviewed.')+'</p>':''}
 <div id="termInsight" aria-live="polite"></div><div id="scopeNote"></div>${items}
 ${x.missing.length?'<p class="scope">'+tr('在这段文字中还没看到这些内容，请对照完整文件核实。','在這段文字中未見以下內容，請對照完整合約。','Not detected here. Check the complete document for these details.')+' '+x.missing.map(f=>fields[f]).join(' · ')+'</p>':''}
 ${forumLink('contract',tr('看看大家怎么处理','看看大家怎樣處理','Discuss contract terms'))}
 <button class="soft" onclick="openStory()">${tr('整理为私密经历草稿','整理為私人經歷草稿','Draft a private story')}</button>`;
 report.prepend(editionEntry(d),crossEntry(d));displayCases(d);paintInsight(x);
 if(x.follow_up?.length)byId('scopeNote').after(editionFollowUp(x.follow_up))
}
function paintInsight(x){
 const box=byId('termInsight');if(!box||activePractice().signing!==x)return;
 box.hidden=!x.engine;
 if(!x.engine)return;
 if(!x.brief){
  box.textContent=x.engine==='pending'?tr('条款已列出，AI 正在解读…','條款已列出，AI 解讀中…','Terms ready. AI is reviewing…'):tr('AI 暂未给出可核实的建议，以下是基础核对。','AI 暫未提供可核實建議，以下為基本核對。','AI unavailable. Showing basic checks.');
  return
 }
 const b=x.brief;
 box.innerHTML='<strong>'+tr('小湾 · AI 提醒','小灣 · AI 提醒','AI review')+'</strong><blockquote>'+esc(b.quote)+'</blockquote><p>'+esc(b.risk)+'</p><p>'+esc(b.ask)+'</p><button class="soft">'+tr('带着这句去演练','帶這句去演練','Practise this question')+' →</button>';
 box.querySelector('button').onclick=()=>{const item=x.items.find(a=>a.quote.includes(b.quote));if(item)beginDrill(item,null,b.ask);else practiceText(b.ask)};
}
function clearSigning(){
 const d=activePractice();editionDrafts.get(d)?.controller?.abort();editionDrafts.delete(d);
 d.signJob=(d.signJob||0)+1;d.signing=null;d.signError='';byId('contractText').value='';byId('payRecords').open=false;paintSigning(d);if(byId('view-paycheck').classList.contains('show'))window.scrollTo(0,0);
}
function copyTerms(){copyPlainText(activePractice().signing.items.map(({topic},i)=>(i+1)+'. '+signingCopy()[topic][2]).join('\n'))}
function sampleSigning(){
 checkSigning(null,tr('工作地点为深圳。公司有权按业务需要在全国范围调岗。\n年终奖由公司酌情决定，发放时须在职。\n月薪已包含全部加班费。\n员工离职后不得从事任何同业竞争业务，受竞业限制。','工作地點為香港。僱員需服從公司任何調職安排。\n花紅由公司酌情決定，發放當日須在職。\n月薪已包括加班費。','Workplace: Shenzhen. The employer can relocate you to any location.\nThe annual bonus is at its sole discretion.\nSalary includes all overtime.'))
}
async function checkSigning(file=null,example=''){
 const d=activePractice(),input=byId('contractText'),value=example||input.value;
 if(d.signBusy)return;
 if(!file&&!value.trim()){input.focus();return}
 const id=d.signJob=(d.signJob||0)+1;
 if(file&&file.size>5242880){d.signError=byId('signFormats').textContent;paintSigning(d);return}
 const data=new FormData();data.append('lang',currentLang);data.append('region',example?'UNSET':d.jurisdiction||'UNSET');
 if(file)data.append('file',file,'terms.'+file.name.split('.').pop().toLowerCase());else data.append('text',value);
 data.append('progressive','true');data.append('use_live_llm',!!(d.optIn&&hasProvider&&!d.isSampleDemo&&!example));
 d.signBusy=true;d.signError='';paintSigning(d);
 try{
  const r=await workerFetch('/api/v3/worker/signing/check',{method:'POST',body:data});
  if(!r.ok)throw Error();
  let x;
  await readReports(r,report=>{
   if(d.signJob!==id||localDossiers[d.dossier_id]!==d)return;
   if(x){x.engine=report.engine;x.brief=report.brief;paintInsight(x);return}
   x=report;x.sample=!!example;x.refs={};x.pending=new Set();d.signing=x;
   if(!example)x.original=file||value;
   if(!example&&!file&&caseIsActive(d))input.value='';
   if(!example&&!d.messages.length&&!d.title){d.title=tr('签约前查合同','簽約前查合約','Contract check');renderDossierList()}
   d.signBusy=false;
   if(caseIsActive(d)){paintSigning(d);if(byId('view-paycheck').classList.contains('show'))window.scrollTo(0,0)}
   if(['PRC','HK'].includes(x.region))lookupCases(x.region,d);
  });
  if(x?.engine==='pending'){x.engine='fallback';paintInsight(x)}
  if(x)return;
 }catch(e){if(id===d.signJob&&d.signing?.engine==='pending'){d.signing.engine='fallback';paintInsight(d.signing);return}if(id===d.signJob)d.signError=tr('暂时没读到内容，请检查网络、换一张清晰照片或粘贴文字。','暫時未讀到內容，請檢查連線、換一張清晰相片或貼上文字。','Could not read this. Check your connection, try a clearer image or paste text.')}
 finally{if(id===d.signJob&&d.signBusy){d.signBusy=false;if(caseIsActive(d)){paintSigning(d);if(byId('view-paycheck').classList.contains('show'))window.scrollTo(0,0)}}}
}
async function lookupCases(region,d=activePractice(),only=''){
 const x=d.signing;if(!x)return;
 const keys=x.items.filter(a=>a.topic!=='blank'&&(!only||a.topic===only)).slice(0,3);
 if(!keys.length)return;
 x.scope=region;keys.forEach(a=>x.pending.add(a.topic));
 if(caseIsActive(d))displayCases(d);
 const use_live_llm=!!(d.optIn&&hasProvider&&!d.isSampleDemo&&!x.sample&&(!x.engine||only)&&region==='PRC');
 const issues=keys.map(a=>({topic:a.topic,quote:use_live_llm?a.quote:''}));
 try{
  const r=await workerFetch('/api/v3/worker/signing/cases',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({region,issues,use_live_llm})});
  if(!r.ok)throw Error();
  const out=await r.json();
  for(const res of out.results)x.refs[res.topic]={...res,model:out.mode==='model'};
 }catch{for(const a of keys)x.refs[a.topic]={state:'unavailable',cases:[]}}
 finally{keys.forEach(a=>x.pending.delete(a.topic));if(x===d.signing&&caseIsActive(d))displayCases(d)}
}
function displayCases(d){
 const x=d.signing,box=byId('scopeNote');if(!box||!x)return;
 const region=x.scope;
 if(!x.items.some(a=>a.topic!=='blank'))return;
 if(x.region==='conflict'){box.textContent=tr('出现跨地区线索，先核实签约主体与实际工作地，暂不匹配案例。','有跨區線索，請先核實簽約主體與工作地，暫不配對案例。','Conflicting regional cues. Verify the employer and workplace before comparing cases.');return}
 if(!region){box.innerHTML=tr('想看相关案例？选工作地区','想看相關判例？選工作地區','Compare cases by workplace')+' <button onclick="lookupCases(\'PRC\')">'+tr('内地','內地','Mainland China')+'</button><button onclick="lookupCases(\'HK\')">'+tr('香港','香港','Hong Kong')+'</button>';return}
 box.textContent=(x.region_inferred?tr('按文中线索 · ','按文中線索 · ','From text · '):'')+(region==='HK'?tr('香港公开案例选编，未联网搜索','香港公開個案選編，未連線搜尋','Hong Kong selected references only'):tr('内地 · 最高人民法院公开资料','內地 · 最高人民法院公開資料','Mainland China · Supreme People’s Court'));
 x.items.forEach(({topic},i)=>{
  const host=byId('caseFor'+i),item=x.refs[topic];if(!host||topic==='blank')return;
  if(x.pending.has(topic)){host.innerHTML=caseNote(region,topic, x.items[i].quote)+tr('正在找相关案例…','正在搜尋相關案例…','Looking for cases…');return}
  const go='<button onclick="lookupCases(\''+region+'\',activePractice(),\''+topic+'\')">'+tr('查相关案例','查相關案例','Look up cases')+'</button>';
  if(!item){host.innerHTML=caseNote(region,topic,x.items[i].quote)+go;return}
  const how=item.model?tr('AI 选词','AI 選詞','AI term'):tr('关键词','關鍵詞','Keyword');
  const state={unavailable:tr('本次联网查询未完成','今次未能連線搜尋','Search unavailable'),reference:'',live:tr('已检索','已搜尋','Searched'),cached:tr('近期检索缓存','近期搜尋快取','Cached search')}[item.state];
  host.innerHTML='<small>'+[item.keyword?how+' · '+esc(item.keyword):'',state,item.checked?new Date(item.checked).toLocaleTimeString():'' ].filter(Boolean).join(' · ')+'</small>'+
   item.cases.map(c=>`<a target="_blank" rel="noopener noreferrer" href="${esc(c.url)}"><small>${c.source==='reference'?tr('选编案例','選編個案','Selected reference'):tr('检索结果','搜尋結果','Search result')} · ${esc(c.date)}</small>${esc(c.title)} ↗</a>`).join('')+
   (item.cases.length?'':'<div>'+tr('暂无可核验的相关案例。','暫無可核實的相關個案。','No verified match available.')+'</div>')+(item.state==='unavailable'?go:'');
  host.insertAdjacentHTML('afterbegin',caseNote(region,topic,x.items[i].quote));
 });
}
byId('signFile').onchange=e=>{const file=e.target.files[0];e.target.value='';if(file)checkSigning(file)};

byId('signStart').ondragover=e=>e.preventDefault();
byId('signStart').ondrop=e=>{e.preventDefault();if(e.dataTransfer.files[0])checkSigning(e.dataTransfer.files[0])};
byId('contractText').onpaste=e=>{if(e.clipboardData.files[0]){e.preventDefault();checkSigning(e.clipboardData.files[0])}};

// Per-dossier memory only. Never include raw drafts in archive state or model requests.
const editionDrafts=new WeakMap();
function editionState(d){
 if(!editionDrafts.has(d))editionDrafts.set(d,{kind:'offer',before:'',after:'',notes:{},open:false});
 return editionDrafts.get(d);
}
function editionElement(tag,txt='',cls=''){
 const e=document.createElement(tag);e.textContent=txt;if(cls)e.className=cls;return e
}
function editionButton(label,fn,cls=''){
 const e=editionElement('button',label,cls);e.type='button';e.onclick=fn;return e
}
function editionFollowUp(items){
 const pane=editionElement('details','','termPoint editionFollowUp');
 pane.append(editionElement('summary',tr('还有 '+items.length+' 项信息待补充或核实','另有 '+items.length+' 項資料待補充或核實',items.length+' further details to confirm')));
 pane.append(editionElement('p',tr('片段中未见完整表述。可先对照全文和附件。','節錄中未見完整表述。請先核對全文與附件。','Check the full text and attachments for these details.'),'scope'));
 for(const item of items){
  pane.append(editionElement('strong',item.title),editionElement('p',item.action),editionElement('p',item.question,'askLine'))
 }
 pane.append(editionButton(tr('复制补充问题','複製補充問題','Copy follow-up questions'),()=>copyPlainText(items.map(item=>item.question).join('\n'))));
 return pane
}
function editionEntry(d){
 const e=editionButton('',()=>{
  const b=editionState(d);b.open=true;d.crossOpen=false;
  const origin=d.signing?.original;
  if(!b.after&&!b.result)b.after=typeof origin==='string'?origin:byId('contractText').value;
  paintSigning(d);byId('editionTitle').focus();
  if(origin instanceof File&&!b.after&&!b.result)editionUpload(d,b,'after',origin)
 },'editionEntry');
 e.disabled=!!d.signBusy;
 const wrap=editionElement('span');
 wrap.append(editionElement('strong',tr('逐条对比两份合同','逐條對照兩份合約','Compare two contract versions')),
             editionElement('small',tr('也可对照招聘承诺，按行核对变更','也可核對招聘承諾，逐行查看改動','Or compare a promise with the draft, line by line')));
 const arrow=editionElement('span','→');arrow.setAttribute('aria-hidden','true');e.append(wrap,arrow);return e
}
function editionCurrent(d,b){
 return caseIsActive(d)&&editionDrafts.get(d)===b&&b.open
}
function editionStatus(d,b,message){
 if(editionCurrent(d,b))byId('editionStatus').textContent=message
}
async function editionUpload(d,b,key,file){
 if(!file||b.busy||!editionCurrent(d,b))return;
 if(!file.size||file.size>5242880){editionStatus(d,b,tr('请选择 5 MB 内的文件。','請選擇 5 MB 內的檔案。','Please select a file up to 5 MB.'));return}
 if(b[key]&&!confirm(tr('用文件内容替换此栏？','以文件內容取代此欄？','Replace this text with the file?')))return;
 const fd=new FormData();fd.append('file',file,'draft.'+file.name.split('.').pop().toLowerCase());fd.append('lang',currentLang);
 const controller=b.controller=new AbortController();b.busy=true;b.result=null;b.error='';
 paintEditions(d,b);
 try{
  const result=await workerResult('review/material',{method:'POST',body:fd},45000,controller);
  if(!editionCurrent(d,b)||b.controller!==controller)return;
  if(!result.text||result.text.length>12000)throw Error();
  b[key]=result.text;b.notes[key]=result.clipped?'clip':result.kind==='text'?'':'ocr';
 }catch{b.error=tr('文件读取失败，请检查格式或粘贴文字。','讀取失敗，請檢查格式或貼上文字。','Unable to read this file. Check its format or paste text.')}
 finally{if(b.controller===controller){b.busy=false;b.controller=null;if(editionCurrent(d,b))paintEditions(d,b)}}
}
async function runEditions(d,b){
 if(!editionCurrent(d,b)||b.busy)return;
 if(!b.before.trim()||!b.after.trim()){editionStatus(d,b,tr('请提供两个版本的文字。','請提供兩個版本的文字。','Please add both texts.'));return}
 const controller=b.controller=new AbortController(),lang=currentLang;
 const payload={before:b.before,after:b.after,kind:b.kind,region:d.jurisdiction||'UNSET',lang};
 b.busy=true;b.result=null;b.error='';paintEditions(d,b);
 try{
  const report=await workerResult('signing/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)},18000,controller);
  if(!editionCurrent(d,b)||b.controller!==controller||lang!==currentLang)return;
  b.result=report;b.lang=lang
 }catch{b.error=tr('暂时无法核对，请检查输入和连接后重试。','暫時無法核對，請檢查輸入及連線後再試。','Unable to compare. Check both texts and try again.')}
 finally{if(b.controller===controller){b.busy=false;b.controller=null;if(editionCurrent(d,b)){paintEditions(d,b);byId('editionResultTitle')?.focus()}}}
}
function paintEditions(d,b){
 const host=byId('signEditions');host.replaceChildren();
 if(b.result&&b.lang!==currentLang)b.result=null;
 const back=editionButton(tr('← 查合同','← 查合約','← Contract check'),()=>{
  b.controller?.abort();b.controller=null;b.busy=false;b.open=false;paintSigning(d);
  byId('signing').querySelector('#signStart:not([hidden]) .editionEntry,#signReport:not([hidden]) .editionEntry')?.focus()
 });
 const clear=editionButton(tr('清除本次对比','清除此對照','Clear comparison'),()=>{
  if((b.before||b.after)&&!confirm(tr('清空此次对比的两份材料和结果？','清空兩份對照文件與結果？','Clear both texts and the comparison?')))return;
  b.controller?.abort();editionDrafts.delete(d);const fresh=editionState(d);fresh.open=true;paintSigning(d)
 });
 const nav=editionElement('div','','minorActions');nav.append(back,clear);host.append(nav);
 const title=editionElement('h2',tr('签约条款对比','簽約條款對照','Compare the terms'));title.id='editionTitle';title.tabIndex=-1;
 const intro=editionElement('p',tr('粘贴同一岗位的两份材料。仅在本服务核对，不存档、不调用外部模型。','貼上同一職位的兩份資料。僅在本服務核對，不存檔、不調用外部模型。','Use documents for the same job. This service compares them without saving them or calling an external model.'),'scope');
 host.append(title,intro);
 const choices=editionElement('div','','editionModes');choices.setAttribute('role','group');choices.setAttribute('aria-label',title.textContent);
 const modes={offer:tr('招聘承诺','招聘承諾','Offer or promise'),contract:tr('旧版合同','舊版合約','Previous contract')};
 for(const [kind,label] of Object.entries(modes)){
  const choice=editionButton(label,()=>{if(b.kind!==kind){b.kind=kind;b.result=null;b.error='';paintEditions(d,b);byId('editionMode'+kind).focus()}});
  choice.id='editionMode'+kind;choice.setAttribute('aria-pressed',String(b.kind===kind));choice.disabled=b.busy;choices.append(choice)
 }
 const labels={before:modes[b.kind],after:tr('待签合同','待簽合約','Draft to sign')};
 const status=editionElement('p',b.busy?tr('正在核对…','正在核對…','Checking…'):b.error||'','scope');status.id='editionStatus';status.setAttribute('role','status');
 const warn=editionElement('p','','alertLine');
 const note=()=>{
  warn.hidden=!Object.values(b.notes).some(Boolean);
  warn.textContent=Object.values(b.notes).includes('clip')?tr('仅提取了前 12,000 字。请核对原件，分段比较。','僅擷取首 12,000 字。請核對原件並分段比較。','Only the first 12,000 characters were read. Check the original and compare shorter excerpts.'):tr('已识别扫描文字，请对照原件检查数字和空位。','已辨識掃描文字，請核對原件的數字及空位。','Check the extracted numbers and blanks against the scan.')
 };
 note();
 if(b.result){
  const edit=editionButton(tr('编辑原文','編輯原文','Edit texts'),()=>{b.result=null;paintEditions(d,b);byId('editionAfter').focus()});
  host.append(edit,warn,status);showEditionResult(host,b.result,labels,!Object.values(b.notes).some(Boolean));return
 }
 const grid=editionElement('div','','editionInputs');
 const compare=editionButton(tr('对比条款','對照條款','Compare terms'),()=>runEditions(d,b),'jade');
 compare.id='editionRun';compare.disabled=b.busy;
 for(const key of ['before','after']){
  const col=editionElement('div','','editionBox'),bar=editionElement('div','','editionBar');
  const field=editionElement('textarea');field.rows=7;field.maxLength=12000;field.value=b[key];field.disabled=b.busy;field.autocomplete='off';field.spellcheck=false;
  field.id=key==='before'?'editionBefore':'editionAfter';field.placeholder=tr('粘贴原文，保留换行','貼上原文，保留換行','Paste text with line breaks');
  field.oninput=()=>{b[key]=field.value;delete b.notes[key];note();b.error='';status.textContent=''};
  field.onpaste=e=>{
   const value=e.clipboardData?.getData('text/plain')||'';
   if(value.length+field.value.length-(field.selectionEnd-field.selectionStart)>12000){
    e.preventDefault();status.textContent=tr('每栏最多 12,000 字，请分段粘贴。','每欄最多 12,000 字，請分段貼上。','Paste up to 12,000 characters per text.')
   }
  };
  const file=editionElement('input');file.type='file';file.hidden=true;file.accept='.pdf,.docx,.txt,.jpg,.jpeg,.png';
  file.onchange=()=>{const current=file.files[0];file.value='';editionUpload(d,b,key,current)};
  const label=editionElement('label',labels[key]);label.htmlFor=field.id;
  const upload=editionButton(tr('上传','上載','Upload'),()=>file.click());upload.disabled=b.busy;
  upload.setAttribute('aria-label',upload.textContent+' '+label.textContent);
  bar.append(label,upload);col.append(bar,field,file);grid.append(col)
 }
 host.append(choices,grid,editionElement('p',tr('每份最多 12,000 字 · PDF、DOCX、TXT 或图片，5 MB 内','每份最多 12,000 字 · PDF、DOCX、TXT 或圖片，5 MB 內','12,000 characters per text · PDF, DOCX, TXT or image, up to 5 MB'),'scope'),warn,compare,status)
}
function editionChanges(report,labels){
 const strip=editionElement('div','','editionChanges');
 strip.setAttribute('role','group');
 strip.setAttribute('aria-label',tr('待签合同与前稿的差额','待簽合約與前稿的差額','Changes from the earlier terms'));
 const format=new Intl.NumberFormat(currentLang,{maximumFractionDigits:2,useGrouping:true});
 for(const topic of ['salary','hours']){
  const row=report.items.find(item=>item.topic===topic),delta=row?.delta;
  if(!delta||!['hour','CNY','HKD'].includes(delta.unit))continue;
  const a=Number(delta.before),b=Number(delta.after),diff=Number(delta.change);
  if(![a,b,diff].every(Number.isFinite))continue;
  const amount=delta.unit!=='hour';
  const unit=amount?(delta.unit==='CNY'?tr('元','元人民幣','CNY'):tr('港元','港元','HKD')):tr('小时','小時','hours');
  const name=amount?tr('固定月薪','固定月薪','Fixed monthly pay'):tr('每周工时','每週工時','Weekly hours');
  const label=diff===0?tr('不变','不變','Unchanged'):(diff>0?'+':'−')+format.format(Math.abs(diff))+' '+unit;
  const change=editionButton('',()=>{
   const target=byId('editionPoint-'+topic);if(!target)return;
   target.focus({preventScroll:true});
   target.scrollIntoView({behavior:lowMotion()?'instant':'smooth',block:'start'});
  },'editionDelta');
  change.setAttribute('aria-controls','editionPoint-'+topic);
  const direction=diff===0?'flat':(amount?diff<0:diff>0)?'attention':'other';
  change.dataset.direction=direction;
  const arrow=editionElement('span','↘','editionDeltaArrow');arrow.setAttribute('aria-hidden','true');
  const lead=editionElement('span','','editionDeltaHead');lead.append(editionElement('span',name),arrow);
  const values=editionElement('span',format.format(a)+' → '+format.format(b)+' '+unit,'editionDeltaValues');
  const links=editionElement('span',tr('看原文','查看原文','View text')+' · '+tr('第 '+row.before_lines[0]+' 行 → 第 '+row.after_lines[0]+' 行','第 '+row.before_lines[0]+' 行 → 第 '+row.after_lines[0]+' 行','Line '+row.before_lines[0]+' → '+row.after_lines[0]),'editionDeltaLink');
  change.setAttribute('aria-label',name+' '+label+' · '+labels.before+' '+format.format(a)+' · '+labels.after+' '+format.format(b)+' '+unit+' · '+links.textContent);
  change.append(lead,editionElement('strong',label),values,links);
  strip.append(change);
 }
 return strip.childElementCount?strip:null
}
function showEditionResult(host,report,labels,verifiedText=true){
 const states={
  changed:tr('有变更','有改動','Changed'),same:tr('核对值一致','核對值一致','Matching term'),
  absent:tr('待签版未见','待簽版未見','Missing in draft'),added:tr('待签版新增','待簽版新增','Added in draft'),
  unclear:tr('表述待核','表述待核','Unclear'),conflict:tr('信息冲突','資料矛盾','Conflicting details'),
  present:tr('已提及','已提及','Mentioned')};
 const ask=report.items.filter(row=>row.priority||row.state!=='same');
 const top=editionElement('div','','editionSummary'),heading=editionElement('h3',
  report.items.length?tr('有 '+ask.length+' 项需要追问','有 '+ask.length+' 項需要跟進',ask.length+' points to clarify'):tr('未识别出可对照的条款','未辨識可對照條款','No comparable clauses identified'));
 heading.tabIndex=-1;heading.id='editionResultTitle';top.append(heading);
 if(ask.length)top.append(editionButton(tr('复制追问清单','複製提問清單','Copy questions'),()=>copyPlainText(ask.map((r,i)=>(i+1)+'. '+r.question).join('\n'))));
 host.append(top);
 const deltas=verifiedText&&report.region!=='conflict'&&!report.partial?editionChanges(report,labels):null;
 if(deltas)host.append(deltas);
 host.append(editionElement('p',tr('行号按输入文字计。仅比较识别到的表述，不判断条款效力。','行號按輸入文字計算。僅對照辨識到的字句，不判斷條款效力。','Lines refer to the supplied text. This checks identifiable wording without deciding enforceability.'),'scope'));
 if(report.partial)host.append(editionElement('p',tr('部分摘录已缩短，请查看完整原件。','部分摘錄已縮短，請核對完整原件。','Some excerpts were shortened. Check the full documents.'),'alertLine'));
 if(report.region==='conflict')host.append(editionElement('p',tr('存在不同地区线索，请核实签约和实际工作地点。','發現不同地區線索，請核實簽約及工作地點。','Multiple regions appear. Confirm the contracting entity and workplace.'),'alertLine'));
 if(report.follow_up?.length)host.append(editionFollowUp(report.follow_up));
 for(const item of report.items){
  const card=editionElement('article','','termPoint editionPoint');
  card.id='editionPoint-'+item.topic;card.tabIndex=-1;card.setAttribute('aria-label',item.title);
  const bar=editionElement('div','','editionBar');
  bar.append(editionElement('h3',item.title),editionElement('span',states[item.state],item.priority?'editionFlag':'editionPlain'));
  const refs=editionElement('div','','editionInputs');
  for(const key of ['before','after']){
   const col=editionElement('div');col.append(editionElement('strong',labels[key]));
   if(!item[key].length)col.append(editionElement('p',tr('这份材料中未见','此份資料未見','Not located here'),'scope'));
   for(const ref of item[key])col.append(editionElement('small',tr('第 '+ref.line+' 行','第 '+ref.line+' 行','Line '+ref.line)),editionElement('blockquote',ref.quote));
   refs.append(col)
  }
  const copy=editionButton(tr('复制问题','複製問題','Copy question'),()=>copyPlainText(item.question));
  card.append(bar,refs,editionElement('p',item.action),editionElement('div',item.question,'askLine'),copy);
  host.append(card)
 }
}
