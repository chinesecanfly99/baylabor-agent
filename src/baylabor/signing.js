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
 report.prepend(crossEntry(d));displayCases(d);paintInsight(x);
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
 const d=activePractice();d.signJob=(d.signJob||0)+1;d.signing=null;d.signError='';byId('contractText').value='';byId('payRecords').open=false;paintSigning(d);if(byId('view-paycheck').classList.contains('show'))window.scrollTo(0,0);
}
function copyTerms(){copyPlainText(activePractice().signing.items.map(({topic},i)=>(i+1)+'. '+signingCopy()[topic][2]).join('\n'))}
function sampleSigning(){
 checkSigning(null,tr('工作地点为深圳。公司有权按业务需要在全国范围调岗。\n年终奖由公司酌情决定，发放时须在职。\n月薪已包含全部加班费。\n员工离职后不得从事任何同业竞争业务，受竞业限制。','工作地點為香港。僱員需服從公司任何調職安排。\n花紅由公司酌情決定，發放當日須在職。\n月薪已包括加班費。','Workplace: Shenzhen. The employer can relocate you to any location.\nThe annual bonus is at its sole discretion.\nSalary includes all overtime.'))
}
async function checkSigning(file=null,example=''){
 const d=activePractice(),input=byId('contractText'),value=example||input.value.trim();
 if(d.signBusy)return;
 if(!file&&!value){input.focus();return}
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
