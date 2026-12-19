/* Worker experience. Extra features never replay old transcripts or send ambient clicks to AI. */
const tr=caseText;
let hasProvider=document.body.dataset.model==='1';
let listening=null, guideVisible=true, guideJob='', adEnabled=false, shown=new Set(), observing=null;
const text=(id,value)=>{byId(id).textContent=value};
function choices(d){return {ui_lang:currentLang,use_live_llm:!!d.optIn,defer_guidance:true,guidance_goal:d.goal||"next"}}
function addChoices(fd,d){for(const [k,v] of Object.entries(choices(d)))fd.set(k,String(v))}
function togglePrefs(){
 const p=byId('preferences');p.hidden=!p.hidden;
 byId('moreOptions').setAttribute('aria-expanded',String(!p.hidden));
}
function refreshExperience(d){
 if(byId('identity')){
   const guest=spaceTag==='guest';
   byId('identity').replaceChildren(new Option(guest?tr('登录','登入','Sign in'):tr('我的账号','我的賬戶','Account'),''));
   if(guest){byId('identity').add(new Option(tr('手机号','手機號碼','Phone'),'phone'));byId('identity').add(new Option(tr('微信','微信','WeChat'),'wechat'))}
   else byId('identity').add(new Option(tr('退出登录','登出','Sign out'),'logout'));
 }
 const empty=!d.messages.length;stageLabels();
 document.body.classList.toggle('blank-case',empty);if(byId('examples')&&!empty)byId('examples').open=false;
 byId('panelCards').hidden=!(d.cards||[]).length && !d.lastMeta;
 byId('working').hidden=!d.busy;
 byId('useAI').checked=!!d.optIn;byId('objective').value=d.goal||'next';
 text('tab-career',tr('简历与选岗','履歷與選職','Career fit'));
 text('optRegUnset',tr('工作地区','工作地區','Region'));
 if(byId('demoToggle'))text('demoToggle',tr('不知道怎么问？看看例子','唔知點問？睇下例子','See example questions'));
 if(empty&&byId('taskFocusSel').value==='auto')byId('chatInput').placeholder=tr('我在深圳工作三年，公司给了离职方案，怎么判断合不合理？','我喺香港做咗三年，公司提出終止合約，應該點核對？','I was given a settlement offer. How do I check it?');
 if(!empty)byId('chatInput').placeholder=tr('补充情况，或者上传一份材料…','補充情況，或上載一份文件…','Add details or attach a document…');
 text('working',tr('正在核对本案材料…','正在核對本案文件…','Checking this case…'));
 text('heroTitle',tr('工作上，遇到了什么？','工作上，遇到咩問題？','What happened at work?'));
 text('heroSub',tr('我是小湾。告诉我你在哪里工作、遇到了什么，我帮你理清下一步。','我係小灣。講低你喺邊度返工、遇到咩事，我幫你理清下一步。','I’m Bay. Tell me where you work and what happened. We’ll check what to do next.'));
 const nav=[['权益咨询','權益諮詢','Advice'],['签约前查合同','簽約前看合約','Contract check'],['谈判演练','談判演練','Practice'],['职场论坛','職場論壇','Community'],['隐私与提醒','私隱與提醒','Privacy']];
 ['advisor','paycheck','tools','knowledge','privacy'].forEach((k,i)=>text('tab-'+k,tr(...nav[i])));
 text('uiBrand',tr('湾劳智核','灣勞智核','BayLabor'));
 text('caseView',document.body.classList.contains('case-chat')?tr('显示示例','顯示示例','Show examples'):tr('精简视图','精簡檢視','Focus'));
 refreshSidebar();personalAI.describe();paintSigning(d);renderNews();drawJobs(d);
 const discussion=d.messages.filter(x=>x.role==='user').slice(-2).map(x=>x.rawText||'').join(' ');
 const board=/合同|合約|contract/i.test(discussion)?'contract':/工资|工資|薪|加班|pay|salary/i.test(discussion)?'pay':/仲裁|离职|離職|辞退|dismissal/i.test(discussion)?'coach':/简历|履歷|offer|resume/i.test(discussion)?'career':'other';
 byId('chatDiscuss').innerHTML=d.messages.length?forumLink(board,tr('去论坛交流','到論壇交流','Discuss'))+'<button class="soft" onclick="openStory()">'+tr('整理经历','整理經歷','Draft')+'</button>':'';
 text('hdCards',tr('核对结果','核對結果','Check results'));
 text('shareGuide',tr('分享 ↗','分享 ↗','Share ↗'));
 text('knwTitle',tr('职场论坛','職場論壇','Workplace community'));
 text('btnAttach',tr('上传文件','上載文件','Attach'));
 paintAttachment();
 paintDictation();
 text('moreOptions',d.optIn?tr('AI 辅助已开','AI 輔助已開','AI on'):tr('AI 辅助','AI 輔助','AI options'));
 text('aiText',tr('开启本对话的 AI 辅助。脱敏后的问题、材料摘录、演练和核查摘要会发给模型服务商，可能产生费用。请先删除个人标识。','開啟後，遮蔽後的問題、履歷和文件節錄、近期演練及核對摘要可能傳送給模型供應商。請先移除個人資料。','Online AI may send masked questions, CV and document excerpts, recent practice and check summaries to the model provider. Remove personal details first.'));
 mobileTexts();
 byId('useAI').disabled=!hasProvider;
 byId('coachAssist').hidden=!hasProvider;
 if(!hasProvider){
  byId('useAI').disabled=true;
  text('moreOptions',tr('核对偏好','核對偏好','Options'));
  text('aiText',tr('当前为基础核对。可在「隐私与提醒」连接个人模型。','目前為基本核對。可在「私隱與提醒」連接個人模型。','Basic mode. Connect your model under Privacy.'));
  byId('coachAssist').hidden=true;
 }
 const purposes=[['告诉我下一步','話我知下一步','Suggest a next step'],['帮我找缺少的证据','幫我搵欠缺的證明','Identify missing evidence'],['帮我准备谈判','幫我準備談判','Prepare for negotiation']];
 Array.from(byId('objective').options).forEach((o,i)=>o.textContent=tr(...purposes[i]));
 const tasks=[['离职补偿','離職補償','Leaving a job'],['查合同','查合約','Contract check'],['谈判演练','談判演練','Practice with HR']];
 ['heroBtnDep','heroBtnCon','heroBtnPay'].forEach((id,i)=>text(id,tr(...tasks[i])));
 byId('heroBtnPay').insertAdjacentHTML('afterbegin',glyph('wave'));
 const examples=[['深圳离职报价','深圳離職方案','Shenzhen settlement'],['香港工时','香港工時','Hong Kong hours'],['入职合同','僱傭合約','Employment terms'],['工资有出入','薪金有出入','Pay discrepancy']];
 Array.from(byId('demoChips').children).forEach((b,i)=>{if(examples[i])b.textContent=tr(...examples[i])});
 byId('demoChips').dataset.label=tr('试试示例','試試例子','Examples');
 text('caseHint',tr('图片、TXT、DOCX、文字版 PDF · 5 MB 内 · 请隐去身份信息','圖片、TXT、DOCX、文字版 PDF · 5 MB 內 · 請隱去身分資料','Images, TXT, DOCX or text PDF · 5 MB max · Remove personal IDs'));
 for(const el of document.querySelectorAll('.kit'))el.textContent=tr('下载材料包','下載文件包','Download case pack');
 text('showBuddy',tr('找小湾','搵小灣','Ask Bay'));
 text('muteBuddy',tr('收起助手','收起助手','Hide'));
 byId('buddy').setAttribute('aria-label',tr('小湾帮我','小灣幫我','Ask Bay for help'));
 if(!byId('guidePanel').hidden)guideContext();
 dock();
}
function planHtml(data){
 const a=data?.action_plan;if(!a)return '';
 const mark=data.follow_up?tr('正在补充说明…','正在補充說明…','Preparing notes…'):a.mode==='live'?tr('AI 整理','AI 整理','AI-assisted'):a.mode==='fallback'?tr('已用规则建议','已用規則建議','Rules-based guidance'):tr('下一步','下一步','Next step');
 const focus=a.priority==='evidence', practice=a.priority==='negotiation';
 const next={contract:[tr('检查合同原文','檢查合約原文','Check contract'),"switchTab('paycheck')"],
  paycheck:[tr('核对工资记录','核對薪金記錄','Check pay records'),'openPayRecords()'],
  resume:[tr('分析简历','分析履歷','Review CV'),"openJobs('resume')"],
  offer:[tr('看看这份工作','看看這份工作','Compare offers'),"openJobs('offer')"]};
 const task=Object.hasOwn(next,a.tool)?next[a.tool]:null;
 const go=task?`<button class="soft" onclick="${task[1]}">${task[0]} →</button>`:'';
 const evidence='<p>'+tr('准备材料','準備文件','Gather')+' · '+esc(a.evidence)+'</p>';
 const message='<blockquote>'+esc(a.draft)+'</blockquote><button class="soft copyDraft">'+tr('复制给 HR 的话','複製給 HR 的說話','Copy message for HR')+'</button><button class="soft rehearse">'+tr('带着这句话去演练 →','用這句話演練 →','Practise this →')+'</button>';
 return '<div class="actionPlan"><small>'+mark+'</small><strong>'+esc(a.title)+'</strong>'+(a.reason?'<p>'+esc(a.reason)+'</p>':'')+
 (practice?message+evidence:focus?evidence+'<details><summary>'+tr('向 HR 索取材料','向人事部索取文件','Request the records')+'</summary>'+message+'</details>':evidence+message)+go+'</div>';
}
async function getFollowUp(d,data,pay){
 if(!data.follow_up)return;
 if(!d.optIn||localDossiers[d.dossier_id]!==d){delete data.follow_up;if(data.action_plan)data.action_plan.mode='rules';return}
 let result;
 try{
 const r=await workerFetch('/api/v3/worker/follow-up',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:data.follow_up})});
 if(r.ok)result=(await r.json()).action_plan;
 }catch{}
 delete data.follow_up;
 if(localDossiers[d.dossier_id]!==d)return;
 if(result)data.action_plan=result;else if(data.action_plan)data.action_plan.mode='fallback';
 if(!caseIsActive(d))return;
 if(pay&&d.lastPaycheckObj?.data===data)renderPaycheckResult(d);
 if(!pay&&d.lastMeta===data)renderChatFeed(d);
}
// An OCR preview belongs to its attachment, never the next file or conversation.
const imageDrafts=new WeakMap();
let imageRead=null;
function consultRoute(msg,focus){
 const f=pendingFile;
 if(imageDrafts.has(f))return 'consult';
 if(f){
  const about=msg+' '+f.name;
  if(/简历|簡歷|履歷|resume|\bcv\b/i.test(about))return 'resume';
  if(/offer/i.test(about))return 'offer';
 }
 if((f||msg)&&focus==='contract')return 'contract';
 if(f&&((!msg&&/合同|合[約约]|contract/i.test(f.name))||/查合同|看合同|看合約|有坑|签约前|簽約前|review (this |my )?contract/i.test(msg)))return 'contract';
 return f&&/\.(png|jpe?g)$/i.test(f.name)?'image':'consult';
}
function paintAttachment(){
 const draft=imageDrafts.get(pendingFile),field=byId('imageDraft');
 const image=consultRoute(byId('chatInput').value.trim(),byId('taskFocusSel').value)==='image';
 byId('fileBar').style.display=pendingFile?'flex':'none';
 const name=draft?tr('原图','原圖','Source image'):tr('附件','附件','File');
 text('fileBarText',pendingFile?name+' · '+pendingFile.name+' ('+Math.max(1,Math.round(pendingFile.size/1024))+' KB)':'');
 byId('imageCheck').hidden=!draft&&!imageRead;
 field.hidden=!draft;
 if(field.value!==(draft?.text||''))field.value=draft?.text||'';
 const notice=imageRead?tr('正在识别图片…','正在辨識圖片…','Reading image…'):draft?
  (draft.partial?tr('只提取了部分文字。','只擷取了部分文字。','Only part of the text was read. '):'')+
  tr('请核对金额和日期，删去个人信息。继续时只发送下方文字和你的问题。','請核對金額和日期，刪去個人資料。繼續時只傳送下方文字和你的問題。','Check amounts and dates and remove personal details. Only the edited text and your question will be sent for review.'):'';
 text('imageStatus',notice);
 labelButton('removePending',tr('移除附件','移除附件','Remove attachment'));
 text('btnSend',image?tr('识别图片','辨識圖片','Read'):tr('开始核对','開始核對','Check'));
 byId('btnSend').disabled=!!imageRead||!!listening||!!activePractice()?.busy;
}
async function readConsultImage(){
 const file=pendingFile,d=activePractice(),form=new FormData();
 const job=imageRead={controller:new AbortController()};
 form.append('file',file,'image.'+file.name.split('.').pop().toLowerCase());
 form.append('lang',currentLang);paintAttachment();
 try{
  const data=await workerResult('signing/extract',{method:'POST',body:form},22000,job.controller);
  if(imageRead!==job||file!==pendingFile||!caseIsActive(d))return;
  if(data.kind!=='ocr'||!data.text?.trim())throw Error();
  imageDrafts.set(file,{text:data.text,partial:data.partial});
 }catch{
  if(imageRead===job)showToast(tr('图片未能识别。请换清晰截图，或移除图片后粘贴文字。','未能辨識圖片。請換清晰截圖，或移除圖片後貼上文字。','Image unreadable. Try a clearer screenshot or remove it and paste the text.'));
 }finally{
  if(imageRead===job){imageRead=null;paintAttachment()}
 }
}
byId('imageDraft').addEventListener('input',e=>{
 const draft=imageDrafts.get(pendingFile);if(draft)draft.text=e.target.value;
});
byId('chatInput').addEventListener('input',()=>{if(pendingFile)paintAttachment()});
byId('taskFocusSel').addEventListener('change',paintAttachment);
function stopVoice(){
 stopCall();lastAudio=null;
 stopDictation();
}
function paintDictation(){
 const c=listening,recording=c?.phase==='listening';
 const button=byId('voice'),bar=byId('draftVoice');
 bar.hidden=!c;
 button.setAttribute('aria-pressed',String(!!c));
 paintAttachment();
 text('voice',!c?tr('语音','語音','Dictate'):recording?tr('停止','停止','Stop'):tr('取消','取消','Cancel'));
 if(!c){text('draftStatus','');return}
 byId('discardVoice').hidden=!recording;
 text('discardVoice',tr('取消','取消','Cancel'));
 text('draftStatus',recording?tr('正在听写，停顿后填入草稿','正在聽寫，停頓後填入草稿','Listening · pause to fill the draft'):micStatus(c,c.phase));
}
function stopDictation(){
 const c=listening;listening=null;
 if(c){
  try{c.mic?.abort()}catch{}
  dropCapture(c);
 }
 paintDictation();
}
function dictate(){
 if(listening){
  if(listening.phase==='listening')listening.mic.stop();else stopDictation();
  return;
 }
 const pcm=usesPCM();
 if(!pcm&&!Recognition){
  showToast(tr('这里无法录音，请用键盘麦克风听写。','這裡無法錄音，請用鍵盤咪高峰聽寫。','Use your keyboard microphone to dictate here.'));
  byId('chatInput').focus();return;
 }
 const notice=pcm?
  tr('本站将转写这段语音，不保存录音。文字只填入草稿，确认后再发送。请避免说出个人资料。','本站會轉寫這段語音，不保存錄音。文字只填入草稿，確認後再傳送。請避免讀出個人資料。','This site transcribes audio into your draft without saving the recording. Avoid personal details. Review before sending.'):
  tr('浏览器可能通过外部语音服务转写。请勿说出个人资料。文字只填入草稿，确认后再发送。','瀏覽器可能透過外部語音服務轉寫。請勿讀出個人資料。文字只會加入草稿。','Your browser may send audio to a speech service. Avoid personal details. Review the draft before sending.');
 if(!confirm(notice))return;
 const c=listening={id:activeDossierId,kind:'draft',phase:'connecting'};
 paintDictation();
 if(pcm)startPCM(c);else startNativeMic(c);
}
async function downloadKit(){
 const d=localDossiers[activeDossierId];
 const msg=tr('下载本案的待补证据清单、HR 沟通草稿和跟进表。有工资记录时还会生成跨月对照表。请在私人设备保存。','下載本案的補證清單、溝通草稿及跟進表。如有糧單紀錄，亦會整理按月對照表。請用私人裝置保存。','Download an evidence checklist, HR drafts and follow-up log, plus a comparison CSV if you have pay records. Save on a private device.');
 if(!confirm(msg))return;
 try{
 const r=await workerFetch('/api/v3/worker/case-kit.zip',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({dossier_id:d.dossier_id,ui_lang:currentLang,expected_version:d.dossierVersion})});
 if(!r.ok)throw Error();
 const url=URL.createObjectURL(await r.blob());const a=document.createElement('a');a.href=url;a.download='BayLabor-'+d.dossier_id+'.zip';a.click();setTimeout(()=>URL.revokeObjectURL(url),30000);
 }catch{showToast(tr('请先完成本案核查，解决凭证冲突后再下载。','請先完成核對，解決文件矛盾後再下載。','Complete the check and resolve discrepancies before exporting.'))}
}
function countPublic(kind){
 if(!byId('view-knowledge').classList.contains('show')||shown.has(kind))return;
 shown.add(kind);
 return fetch('/api/public/interest/'+kind,{method:'POST',keepalive:true,credentials:'omit',referrerPolicy:'no-referrer'}).then(r=>{if(!r.ok)throw Error()}).catch(()=>{shown.delete(kind)});
}
async function loadGuidePage(){
 try{adEnabled=(await (await fetch('/api/public/guide',{credentials:'omit'})).json()).sponsor===true}catch{adEnabled=false}
 drawGuidePage();
}
function drawGuidePage(){
 const box=byId('publicOptions');box.replaceChildren();observing?.disconnect();
 if(!byId('view-knowledge').classList.contains('show'))return;
 if(adEnabled){
 const ad=document.createElement('div');ad.className='bossSlot';ad.id='bossSlot';
 ad.innerHTML='<div><small>'+tr('示例广告 · 无商业合作','廣告示例 · 未有商業合作','Sample ad · No affiliation')+'</small><strong>BOSS直聘</strong>'+tr('了解岗位要求，比较工作机会。','了解職位要求，比較工作機會。','Explore roles and compare openings.')+'</div><a href="https://www.zhipin.com/" target="_blank" rel="noopener noreferrer sponsored" referrerpolicy="no-referrer">'+tr('浏览职位 ↗','瀏覽職位 ↗','View jobs ↗')+'</a>';
 ad.querySelector('a').onclick=()=>{countPublic('ad_view');countPublic('ad_click')};box.append(ad);
 }
 if('IntersectionObserver' in window){
 observing=new IntersectionObserver(entries=>entries.forEach(entry=>{if(entry.isIntersecting&&entry.intersectionRatio>=.5)countPublic('ad_view')}),{threshold:.5});
 for(const item of box.children)observing.observe(item);
 }
}
function toggleGuide(){
 const panel=byId('guidePanel');panel.hidden=!panel.hidden;
 byId('buddy').setAttribute('aria-expanded',String(!panel.hidden));
 if(!panel.hidden)guideContext();
}
function hideBuddy(){if(!byId('guidePanel').hidden)toggleGuide();guideVisible=false;byId('buddy').hidden=true;byId('showBuddy').hidden=false}
function returnBuddy(){guideVisible=true;byId('buddy').hidden=false;byId('showBuddy').hidden=true;dock();toggleGuide()}
function guideContext(){
 const d=localDossiers[activeDossierId],view=document.querySelector('main.show').id.slice(5);
 guideJob=view;
 const options={
 advisor:[tr('先告诉我你实际工作的城市。合同和工资单可直接上传，我会把需要核对的项目列出来。','先講低實際工作城市。可直接上載合約或糧單，我會列出要核對的項目。','Start with your work location. Attach a contract or payslip to identify records to check.'),tr('写下情况','寫低情況','Start typing')],
 paycheck:[tr('上传合同或粘贴条款，先看需要追问的原句。','上載合約或貼上條款，先看需要追問的原句。','Upload a contract or paste one clause. Start with the wording worth clarifying.'),tr('粘贴条款','貼上條款','Paste terms')],
 tools:[tr('把 HR 原话放进谈判教练，先练习书面回复。有两份工作邀约时可比较扣除住房与通勤后的收入。','將人事部原話放入談判教練，先練習書面回覆。亦可比較兩份聘書。','Rehearse a reply to HR or compare offers after housing and commuting costs.'),tr('练习回复','練習回覆','Practise a reply')],
 knowledge:[tr('社区经验仅供参考。可以先私下整理自己的经历，再决定是否投稿。','社區經驗只供參考。先私下整理經歷，再決定是否投稿。','Community stories are personal accounts. Draft yours privately before deciding whether to share.'),tr('回到咨询','返回諮詢','Back to advice')],
 privacy:[tr('可以为本案设置提醒，或管理保存同意。共用设备上建议关闭本机保留文字。','可為個案設定提醒或管理儲存同意。共用裝置建議關閉本機文字儲存。','Set reminders for this case. Avoid saving transcripts on shared devices.'),tr('添加提醒','新增提醒','Add reminder')]
 };
 const obj=view==='paycheck'&&byId('payRecords').open?d.lastPaycheckObj?.data:view==='advisor'?d.lastMeta:null;
 const plan=obj?.action_plan;
 text('buddyName',tr('小湾 · 帮我理清下一步','小灣 · 下一步','Bay · Next step'));
 text('guideBody',plan?[plan.title,plan.reason||plan.evidence,plan.draft].join('\n\n'):options[view][0]);
 if(obj&&(obj.field_conflicts?.length||/confirmation|human_legal/.test(obj.status||''))){
   guideJob='conflict';text('guideBody',tr('材料之间有出入。先对照原始凭证确认，再继续核算。','文件資料有出入。請先核對原始憑證。','Resolve discrepancies against original records before continuing.'));options.conflict=['',tr('查看冲突','查看矛盾','Review discrepancy')];
 }else if(plan){guideJob='copy';options.copy=['',tr('复制沟通稿','複製草稿','Copy draft')]}
 text('guideAction',options[guideJob][1]);byId('guideAction').dataset.draft=plan?.draft||'';
 byId('guideAI').hidden=!hasProvider||!['advisor','paycheck','tools'].includes(view);
 text('guideAI',d.optIn?tr('关闭本案 AI 辅助','關閉本案 AI 輔助','Turn off AI for this case'):tr('为本案启用 AI 辅助','啟用本案 AI 輔助','Enable AI for this case'));
}
function helpWithAI(){
 const d=localDossiers[activeDossierId];
 if(!hasProvider)return;
 if(!d.optIn&&!confirm(byId('aiText').textContent))return;
 d.optIn=!d.optIn;refreshExperience(d);
 showToast(d.optIn?tr('下次核对或演练时使用，仅限本案。','下次核對或演練時使用，只限本案。','Enabled for your next check in this case.'):tr('已关闭','已關閉','AI off'));
}
function guideAction(){
 toggleGuide();
 if(guideJob==='tools'&&!byId('jobs').hidden){byId('jobText').focus();return}
 if(guideJob==='copy')return copyPlainText(byId('guideAction').dataset.draft);
 if(guideJob==='knowledge')switchTab('advisor');
 if(guideJob==='conflict')return byId(byId('view-advisor').classList.contains('show')?'panelCards':'paycheckResultMount').scrollIntoView({block:'center'});
 byId(({tools:'coachInput',paycheck:'contractText',privacy:'remTitle'})[guideJob]||'chatInput').focus();
}
function dock(){
 const b=byId('buddy');b.style.left=b.style.top='';
 const home=byId('buddyHome');
 const atHome=document.body.classList.contains('blank-case')&&byId('view-advisor').classList.contains('show')&&!document.body.classList.contains('case-chat');
 if(atHome){home.append(b)}else if(b.parentNode!==byId('mainSurface'))byId('mainSurface').append(b);
 b.classList.toggle('rest',!atHome);
}
function hop(e){
 const b=byId('buddy');
 if(e.target.closest('#buddy,#guidePanel,#showBuddy'))return;
 if(!byId('guidePanel').hidden)toggleGuide();
 if(!guideVisible||byId('view-tools').classList.contains('show'))return;
 const before=b.getBoundingClientRect();
 const anchor=e.target.closest('button,select,textarea,input,.dos-item,.rcard,.item-box');
 if(!anchor||anchor.closest('.topbar,.comp-row,#panelDossiers,.status-strip')||!anchor.getClientRects().length){dock();return}
 const r=anchor.getBoundingClientRect();let x=r.right+9,y=r.top-12;
 if(x+54>=innerWidth)x=r.left-60;
 const near=document.elementFromPoint(x+22,Math.max(70,y)+20);
 if(x<4||innerWidth<620||r.width>innerWidth*.65||near?.closest('input,button,a,select,label,textarea')){dock();return}
 const bottomGap=onEdgeSite&&x>innerWidth-245?124:62;
 b.classList.add('rest');b.style.left=x+'px';b.style.top=Math.min(innerHeight-bottomGap,Math.max(70,y))+'px';
 if(!lowMotion()){
  b.animate([{transform:'translate('+(before.x-x)+'px,'+(before.y-b.offsetTop)+'px)'},{transform:'translateY(-14px) rotate(9deg)',offset:.7},{transform:'none'}],{duration:390,easing:'ease-out'});
 }
}
function shareGuide(){openShare(true)}
function initExperience(){
 if(document.body.dataset.auth==='1'){
   const field=document.createElement("select");field.className="top-sel";field.id="identity";
   field.onchange=async()=>{
     const next=field.value;field.value='';
     if(!next||!confirm(tr("切换身份会重新加载页面，请先保存需要保留的资料。","轉換身份會重新載入網頁，請先儲存資料。","Changing accounts reloads the page. Save what you need first.")))return;
     if(next==="logout"){await fetch('/account/logout',{method:'POST',headers:{'X-BayLabor-Signout':'1'}});location.replace('/')}
     else location.assign('/account/start/'+next);
   };
   byId("signInOptions").append(field);
 }

 const hero=document.querySelector('.hero'),actions=document.querySelector('.hero-actions');
 byId('panelChat').before(hero);byId('panelChat').after(actions);
 byId('buddyHome').append(byId('buddy'));
 const more=document.createElement('details');more.id='examples';more.innerHTML='<summary id="demoToggle"></summary>';actions.after(more);more.append(byId('demoChips'));
 byId('preferences').prepend(byId('taskFocusSel'));
 byId('useAI').onchange=e=>{const d=localDossiers[activeDossierId];d.optIn=e.target.checked;refreshExperience(d)};
 byId('objective').onchange=e=>localDossiers[activeDossierId].goal=e.target.value;
 document.addEventListener('click',e=>{
  if(e.target.classList.contains('rehearse')){
   const input=byId('coachInput');
   if(!input.value||confirm(tr('用沟通稿替换当前演练草稿？','以溝通稿取代演練草稿？','Replace the practice draft?'))){
    input.value=e.target.closest('.actionPlan').querySelector('blockquote').textContent;switchTab('tools');selectStudio(false);input.focus({preventScroll:true});
   }
   return;
  }
  if(e.target.classList.contains('copyDraft'))copyPlainText(e.target.previousElementSibling.textContent);
  if(e.target.closest('#panelDossiers,dialog,#drawerShield')||drawerShown())return;
  if(!e.target.closest('#personalAI'))hop(e);
 });
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!document.querySelector('dialog[open]')){setDrawer(false);if(!byId('guidePanel').hidden)toggleGuide();stopVoice()}});
 window.addEventListener('resize',dock);window.addEventListener('scroll',dock,{passive:true});
 dock();
}
