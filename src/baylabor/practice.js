// One microphone owner. End each listening turn before playing audio to avoid feedback.
const voiceIcons={
 adjust:'M3 7h4m4 0h10M3 17h10m4 0h4M7 7a2 2 0 1 0 4 0 2 2 0 1 0-4 0M13 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0',
 close:'M6 6l12 12M18 6 6 18',
 ai:'M10 3c.9 6 1.7 7.1 8 8-6.3.9-7.1 2-8 9-.9-7-1.7-8.1-8-9 6.3-.9 7.1-2 8-8ZM19 2v5m-2.5-2.5h5M19 16v5m-2.5-2.5h5',
 call:'M6.2 3.3c.6-.3 1.5-.2 1.9.5l2 4a1.6 1.6 0 0 1-.3 1.8l-1.4 1.5a15.3 15.3 0 0 0 4.6 4.6l1.5-1.4a1.6 1.6 0 0 1 1.8-.3l4 2c.7.4.8 1.3.5 1.9l-1 2.1c-.6 1.2-2.4 1.3-3.8.9A19 19 0 0 1 3.1 8c-.4-1.4-.3-3.2.9-3.8z',
 hangup:'M3.5 15.5a2 2 0 0 1-1-3.4 15 15 0 0 1 19 0 2 2 0 0 1-1 3.4l-3 .8c-1 .2-1.7-.5-1.7-1.4v-1.6a13 13 0 0 0-7.6 0v1.6c0 .9-.7 1.6-1.7 1.4z',
 sound:'M3 9h4l5-4v14l-5-4H3zM16 8q4 4 0 8M19 5q7 7 0 14',
 mute:'M3 9h4l5-4v14l-5-4H3zM16 9l6 6m0-6-6 6',
 mic:'M9 6a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0zM5 11a7 7 0 0 0 14 0M12 18v4M9 22h6',
 wave:'M3 10v4m4-8v12m5-15v18m5-14v10m4-7v4',
 end:'M6 6h12v12H6z',pause:'M8 5v14m8-14v14',play:'M7 4l12 8-12 8z',
 attach:'M19 12 11 20a5.4 5.4 0 0 1-7.6-7.6L13 3a3.9 3.9 0 1 1 5.5 5.5l-9.2 9.2a2 2 0 0 1-2.8-2.8L15 6',
 send:'M12 20V4m-7 7 7-7 7 7',copy:'M9 9h11v12H9zM5 15H3V3h12v2'
};
const glyph=k=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.9" aria-hidden="true"><path d="'+voiceIcons[k]+'"/></svg>';
const activePractice=()=>localDossiers[activeDossierId];
const privatePractice=d=>!!d.practicePrivate||d.coachTurns.slice(d.drillFrom||0).some(turn=>turn.protected||turn.rulesOnly);
function rehearsalIdeas(){
 return [
  [tr('面试经历','面試經歷','Interview'),tr('面试官想听我主导过的项目，我只参与过一部分，怎么回答？','面試官想聽我主導過的項目，我只參與過一部分，怎樣回答？','The interviewer asks about a project I led. I contributed only part of it. How should I answer?')],
  [tr('谈薪','談薪','Pay range'),tr('HR 问我现薪和最低要求，怎么把话题带回岗位预算？','HR 問我現薪及最低要求，怎樣把話題帶回職位預算？','HR wants my current pay and minimum. How can I ask about the budget instead?')],
  [tr('加班凭据','加班憑據','Overtime'),tr('加班记录和考勤对不上，应该先问什么？','加班記錄與考勤不一致，應先問甚麼？','The overtime and attendance records disagree. What should I ask first?')],
  [tr('离职协议','離職協議','Exit terms'),tr('对方催我签离职协议，补偿和付款日还没写清楚，怎么回？','對方催我簽離職協議，補償及付款日期仍未寫清楚，怎樣回應？','I am asked to sign an exit agreement before the payment terms are clear. What can I say?')]
 ];
}
function rehearseLine(line){
 const d=activePractice(),input=byId('coachInput');
 if(!line||d.coachBusy||d.reviewBusy||phone)return;
 if(input.value.trim()&&input.value!==line){
  notePractice(tr('输入框有草稿，请先处理草稿。','輸入框有草稿，請先處理草稿。','Finish your current draft first.'));
  input.focus();return;
 }
 input.value=line;notePractice(tr('可以先改成自己的说法，再发送。','可先改成自己的說法，再傳送。','Edit it in your own words before sending.'));
 continuePractice();
}
const inPractice=()=>!document.hidden&&!drawerShown()&&byId('view-tools').classList.contains('show')&&!byId('practice').hidden;
const Recognition=window.SpeechRecognition||window.webkitSpeechRecognition;
let voiceOn=true,phone=null,voiceEpoch=0,player=null,audioSeq=0,playingLine=null,speechTimer=null;
let audioRequest=null,lastAudio=null;
function notePractice(msg=''){
 const el=byId('practiceNote');el.hidden=!msg;el.textContent=msg;
}
function control(id,symbol,label,visible=true){
 const el=byId(id);labelButton(id,label);
 const key=symbol+'-'+label+visible;
 if(el.dataset.content!==key||!el.querySelector('svg')){el.innerHTML=glyph(symbol)+(visible?'<span>'+esc(label)+'</span>':'');el.dataset.content=key}
}
function repaintVoice(){
 const d=activePractice();if(!d)return;
 const count=d.coachTurns.length-(d.drillFrom||0), busy=d.coachBusy||d.reviewBusy;
 const stage=byId('studio');
 const phase=d.reviewBusy?'review':d.coachBusy?'thinking':playingLine?'speaking':phone?.paused?'paused':phone?(phone.phase||'connecting'):'idle';
 const labels={
  idle:voiceOn?tr('回复自动播放','回覆自動播放','Voice replies on'):tr('已静音','已靜音','Muted'),
  listening:tr('我在听，说完会自动发送','我聽緊，講完會自動傳送','Listening · pause to send'),
  thinking:d.readingFile?tr('正在读材料…','正在閱讀文件…','Reading your file…'):tr('正在准备回应…','正在準備回覆…','Preparing a reply…'),
  review:tr('正在回顾刚才的对话…','正在重溫剛才的對話…','Reviewing your practice…'),
  speaking:speaking?tr('小湾正在说话','小灣講緊','Bay is speaking'):tr('正在准备语音…','正在準備語音…','Preparing audio…'),
  paused:tr('麦克风已暂停','咪高峰已暫停','Mic paused')
 };
 stage.dataset.phase=phase;text('spokenState',micStatus(phone,phase)||labels[phase]);
 paintCall(d,busy);
 const soundLabel=voiceOn?tr('静音','靜音','Mute replies'):tr('打开声音','開啟聲音','Unmute replies');
 control('readAloud',voiceOn?'sound':'mute',soundLabel,false);
 byId('readAloud').setAttribute('aria-pressed',String(voiceOn));
 const call=phone?.kind==='call';
 const speak=call&&['connecting','decoding','thinking'].includes(phase)?tr('请稍候','請稍候','One moment'):playingLine&&call?tr('我来说','我來講','My turn'):phone?.failed?tr('重试','重試','Retry'):phone?.paused?tr('继续说','繼續講','Resume'):call?tr('说完了','講完了','Send now'):tr('语音对话','語音對話','Voice call');
 control('micCoach',!call?'call':!phone.paused&&!playingLine?'wave':'mic',speak,call);
 byId('micCoach').disabled=!!busy||!!phone&&!phone.paused&&(!call||!playingLine&&phase!=='listening');
 const pause=byId('pauseCoach');pause.hidden=!call||phone.paused;
 control('pauseCoach','pause',tr('暂停','暫停','Pause'),false);
 const end=byId('endPractice');
 end.hidden=!call&&!count&&!d.coachBusy;
 end.disabled=!!d.reviewBusy;
 control('endPractice',call?'hangup':'end',call?tr('挂断','掛斷','Hang up'):count||d.coachBusy?tr('结束并复盘','結束並重溫','End & review'):tr('结束','結束','End'));
 byId('btnCoachSend').disabled=!!busy;
 byId('attachCoach').disabled=!!busy;byId('coachFile').disabled=!!busy;
 byId('removeMaterial').disabled=!!busy;
 byId('hrRole').disabled=byId('adviceRole').disabled=!!busy;
 byId('coachAssist').disabled=!!busy;
 const locked=privatePractice(d),priorPrivate=d.coachTurns.slice(d.drillFrom||0).some(turn=>turn.protected||turn.rulesOnly);
 byId('practicePrivate').checked=locked;
 byId('practicePrivate').disabled=!!busy||!!phone||priorPrivate;
 byId('practiceFresh').hidden=!count||!!d.drill;
 byId('practiceFresh').disabled=!!busy||!!phone;
 byId('practiceStarts').hidden=!!count||!!d.drill||!!phone||!!busy;
 byId('practiceScope').hidden=!locked;
 text('practiceScope',tr('文字和材料仍由本站处理。本段练习停用生成模型，语音识别设置另计。','文字及文件仍由本站處理。本段練習停用生成模型，語音辨識設定另計。','The site still processes text and files. This practice skips the generative model. Speech recognition has separate settings.'));
 const talk=d.practiceRole==='hr';
 byId('hrRole').setAttribute('aria-pressed',String(talk));
 byId('adviceRole').setAttribute('aria-pressed',String(!talk));
 byId('coachModeBadge').textContent=d.coachTurns.at(-1)?.mode==='verify'?tr('先核对资料','先核對資料','Check records'):
  locked?tr('规则练习','規則練習','Rules only'):
  d.optIn&&hasProvider&&!d.drill?.sample&&!d.isSampleDemo?
  (phone?.last?.mode==='fallback'?tr('AI 未返回 · 基础演练','AI 未回覆 · 基礎演練','AI unavailable · guided'):tr('AI 辅助','AI 輔助','AI on')):tr('基础演练','基礎演練','Guided practice');
}
function stopSpeaking(){
 ++audioSeq;clearTimeout(speechTimer);
 audioRequest?.abort();audioRequest=null;
 const old=utterance;utterance=null;speaking=false;playingLine=null;
 if(old&&synth)synth.cancel();
 if(phone?.source){phone.source.onended=null;try{phone.source.stop()}catch{}phone.source=null}
 if(player){player.pause();player.removeAttribute('src');player.load();player=null}
 repaintVoice();
}
function releaseMic(){
 if(!phone)return;
 clearTimeout(phone.timer);
 const old=phone.mic;phone.mic=null;
 if(old)try{old.abort()}catch{}
 text('liveWords','');byId('liveWords').hidden=true;
}
function stopCall(){
 voiceEpoch++;
 releaseMic();closeVoiceSession(phone);phone=null;stopSpeaking();
}
function pauseCall(){
 if(!phone)return;
 phone.paused=!phone.paused;releaseMic();stopSpeaking();
 if(phone.paused)dropCapture(phone);else{phone.failed=false;micNotice();startMic(phone)}
 repaintVoice();
}
function listenNext(delay=200){
 const c=phone;
 if(c?.kind!=='call'||c.paused||c.mic||playingLine||!inPractice()||activePractice()?.coachBusy||activePractice()?.reviewBusy)return;
 c.phase='connecting';repaintVoice();
 clearTimeout(c.timer);c.timer=setTimeout(()=>{if(c===phone&&!c.paused&&!playingLine&&!c.mic&&inPractice())startMic(c)},delay);
}
function toggleCoachSound(){
 voiceOn=!voiceOn;
 if(!voiceOn){stopSpeaking();listenNext()}
 repaintVoice();
}
function speakReply(item,explicit=false){
 // A held recording owns the mic until release and transcription complete.
 if(!item?.speech||!inPractice()||phone?.kind==='hold')return;
 if(!voiceOn&&!explicit){listenNext();return}
 releaseMic();stopSpeaking();
 const seq=audioSeq,lang=item.language||currentLang;
 playingLine=item;repaintVoice();
 const valid=()=>seq===audioSeq&&inPractice();
 const done=(failed=false)=>{
  if(seq!==audioSeq)return;
  stopSpeaking();
  if(failed){
   if(phone&&!phone.paused){
    pauseCall();micNotice(phone.captions?
     tr('无法播放。可阅读字幕，点「继续说」恢复。','無法播放。可閱讀字幕，點「繼續講」恢復。','Audio unavailable. Read the caption and tap Resume.'):
     tr('无法播放。可打开右上角的字幕查看回复。','無法播放。可開啟右上角的字幕查看回覆。','Audio unavailable. Turn on captions to read the reply.'));
   }
   notePractice(tr('未能自动播放。可点回复下方的播放键，或直接阅读文字。','未能自動播放。可點回覆下方的播放鍵，或閱讀文字。','Audio blocked or unavailable. Tap play below the reply or read the text.'));
  }else listenNext();
 };
 const began=()=>{if(valid()){speaking=true;clearTimeout(speechTimer);speechTimer=setTimeout(()=>done(true),65000);repaintVoice()}};
 const local=async()=>{
  if(!valid())return;
  clearTimeout(speechTimer);speechTimer=setTimeout(()=>done(true),10000);
  try{
   let blob=lastAudio?.item===item&&lastAudio.lang===lang?lastAudio.blob:null;
   if(!blob){
    audioRequest=new AbortController();
    const r=await workerFetch('/api/v3/worker/coach/audio',{method:'POST',signal:audioRequest.signal,headers:{'Content-Type':'application/json'},body:JSON.stringify({ticket:item.ticket,line:item.speech,lang})});
    if(!r.ok)throw Error();
    blob=await r.blob();if(!valid())return;
    audioRequest=null;
   }
   const started=()=>{if(valid()){lastAudio={item,lang,blob};began()}};
   const c=phone;
   if(c?.ctx?.state==='running'){
    const decoded=await c.ctx.decodeAudioData(await blob.arrayBuffer());
    if(!valid()||c!==phone)return;
    const source=c.source=c.ctx.createBufferSource();source.buffer=decoded;
    source.playbackRate.value=Number(byId('voiceRate').value);
    source.connect(c.ctx.destination);source.onended=()=>done();source.start();started();return;
   }
   const url=URL.createObjectURL(blob);
   const a=player=new Audio(url);a.playbackRate=Number(byId('voiceRate').value);
   a.onplaying=started;a.onended=()=>done();a.onerror=()=>done(true);
   a.addEventListener('emptied',()=>URL.revokeObjectURL(url),{once:true});
   await a.play();
  }catch{done(true)}
 };
 if(!synth||!window.SpeechSynthesisUtterance){local();return}
 try{
  const voice=byId('voiceList').value;
  const choices=coachVoices(lang);
  const choice=(choices.find(v=>v.id===voice)||choices[0])?.voice;
  if(lang==='zh-HK'&&!choice){local();return}
  const u=utterance=new SpeechSynthesisUtterance(item.speech);
  u.lang=choice?.lang||(lang==='en'?'en-US':lang);
  if(choice)u.voice=choice;
  u.rate=Number(byId('voiceRate').value);
  const fallback=()=>{if(utterance!==u||!valid())return;utterance=null;synth.cancel();speaking=false;local()};
  u.onstart=()=>{if(utterance===u)began()};
  u.onend=()=>{if(utterance===u){if(speaking)done();else fallback()}};
  u.onerror=fallback;
  speechTimer=setTimeout(fallback,1050);
  synth.speak(u);
 }catch{utterance=null;local()}
}
function stageLabels(){
 text('coachTitle',tr('和小湾练一次','同小灣練一次','Practice with Bay'));
 text('offerSwitch',tr('简历与选岗','履歷與選職','Career fit'));
 text('coachSwitch',tr('谈判演练','談判演練','Rehearse'));
 text('adviceRole',tr('教我回应','教我回應','Coach me'));
 text('hrRole',tr('模拟 HR','模擬 HR','Play HR'));
 text('practicePrivateLabel',tr('只用本站规则，停用生成模型','只用本站規則，停用生成模型','Use site rules only, skip the generative model'));
 text('practiceFresh',tr('另开一段练习','另開一段練習','Start a new practice'));
 byId('practiceStarts').setAttribute('aria-label',tr('选一个练习示例','選一個練習例子','Choose a practice example'));
 byId('practiceStarts').innerHTML=rehearsalIdeas().map(([label],i)=>'<button type="button" data-example="'+i+'">'+esc(label)+'</button>').join('');
 text('voiceLabel',tr('声音','聲音','Voice'));
 text('rateLabel',tr('语速','語速','Speed'));
 updateRecognitionChoice();
 labelButton('moreVoice',tr('声音设置','聲音設定','Voice settings'));
 labelButton('removeMaterial',tr('移除材料','移除文件','Remove file'));
 const d=activePractice();if(!d)return;
 control('coachAssist','ai',d.optIn?tr('AI 已开','AI 已開','AI on'):tr('启用 AI','啟用 AI','Use AI'),false);
 byId('coachAssist').setAttribute('aria-pressed',String(!!d.optIn));
 text('gestureHint',tr('按住麦克风说话，松开发送。点电话连续对话。','按住咪高峰講話，放開傳送。按電話連續對話。','Hold the mic to speak and release to send. Tap the phone for a call.'));
 control('attachCoach','attach',tr('图片或文档','圖片或文件','Image or file'),false);
 control('btnCoachSend','send',tr('发送','傳送','Send'));
 byId('coachInput').placeholder=tr('贴上 HR 的原话，或说说你想争取什么…','貼上 HR 原話，或講低你想爭取甚麼…','Paste what HR said or tell me your goal…');
 text('materialHelp',tr('截图、照片、文字 PDF、DOCX、TXT · 5 MB 内 · 请先遮住个人信息','截圖、相片、文字 PDF、DOCX、TXT · 5 MB 內 · 請遮蓋個人資料','PNG, JPG, text PDF, DOCX, TXT · up to 5 MB · remove personal details'));
 updateCoachHint(d);populateVoices();repaintVoice();drawMaterial(d);
}
function updateCoachHint(d){
 const hr=d.practiceRole==='hr';
 text('coachSub',hr?tr('我来扮演 HR，每轮追问一句。试着把你的请求说具体。','我會扮演 HR，每輪追問一句。試試講清楚你的要求。','I’ll play HR and ask one question at a time. Make your request specific.'):
 tr('把对方的话或材料发给我，我先示范一句你可以怎么回。','傳對方的說話或文件給我，我先示範一句回應。','Send the message or a document. I’ll suggest what you could say next.'));
}
function chooseRole(role){
 const d=activePractice();if(d.coachBusy||d.reviewBusy)return;
 stopCall();d.practiceRole=role;updateCoachHint(d);repaintVoice();
}
function coachConsent(){
 if(!hasProvider){
  personalAI.fromCoach();return;
 }
 helpWithAI();
 repaintVoice();renderReview(activePractice());
}
function drawMaterial(d){
 const bar=byId('coachAttachment');bar.hidden=!d.coachFile;
 bar.firstElementChild.textContent=d.coachFile?.name||'';
}
function setMaterial(file){
 const d=activePractice();
 if(!d||d.coachBusy||d.reviewBusy)return;
 if(file&&(file.size>5242880||!file.size||!/\.(png|jpg|jpeg|docx|txt|pdf)$/i.test(file.name))){
  notePractice(byId('materialHelp').textContent);return;
 }
 if(file)stopCall();
 d.coachFile=file;notePractice();drawMaterial(d);
}
function resetPractice(d){
 d.drill=null;d.drillFrom=0;
 if(caseIsActive(d))stopCall();
 d.practiceRun=(d.practiceRun||0)+1;d.coachTurns=[];d.coachBusy=false;d.reviewBusy=false;
 d.coachFile=null;d.pendingCoach=null;d.review=null;d.failedLine=null;d.endAfter=false;d.readingFile=false;
 if(caseIsActive(d)){notePractice();renderCoachFeed(d)}
}
function modeName(mode){
 return ({
  verify:tr('待核实','待核實','Verify first'),live:tr('AI 辅助','AI 輔助','AI-assisted'),
  fallback:tr('AI 未返回，使用基础建议','AI 未回覆，使用基礎建議','AI unavailable · basic guidance'),
  rules:tr('基础建议','基礎建議','Basic guidance')
 })[mode]||'';
}
function renderCoachFeed(d){
 if(!caseIsActive(d))return;
 paintDrill(d);
 const feed=byId('coachFeed'),turns=d.coachTurns;
 feed.hidden=!turns.length&&!d.pendingCoach;
 const entries=turns.map((x,i)=>{
  const hr=x.role==='hr'&&x.mode!=='verify',obj=x.content;
  const spoken=x.speech&&x.speech!==(hr?obj.question:obj.say);
  const tag=spoken&&!hr?tr('小湾 · 谈判教练','小灣 · 談判教練','Bay · Coach'):hr?tr('模拟 HR','模擬 HR','Simulated HR'):tr('小湾 · 你可以这样说','小灣 · 可以這樣回應','Bay · try saying');
  const file=x.fileName?'<div class="fileLine">'+esc(x.fileName)+'</div>':'';
  const caption=x.attachment==='ocr'?tr('图片识别 · 请核对','圖片辨識 · 請核對','Image text · verify accuracy'):tr('文件文字摘录','文件文字節錄','File excerpt');
  const excerpt=x.preview?'<details class="excerpt"><summary>'+caption+'</summary><p>'+esc(x.preview)+'…</p></details>':'';
  const say=spoken?x.speech:hr?obj.question:obj.say;
  const more=hr?tr('参考回应','參考回應','Suggested reply'):tr('模拟追问','模擬追問','Possible HR response');
  return `<article class="coachTurn">
   <div class="myLine">${file}${x.protected?tr('原话已隐藏','原話已隱藏','Original hidden')+' · ':''}${esc(x.user)}</div>${excerpt}
   <div class="bayLine"><small>${esc(tag)} · ${esc(modeName(x.mode))}</small>
   ${x.revision?'<p class="practiceRevision">'+esc(x.revision)+'</p>':''}
   <p class="hr-q">${esc(say)}</p>
   ${hr||spoken?'<p class="practiceReply"><strong>'+tr('参考回应','參考回應','Suggested reply')+'</strong> '+esc(obj.say)+'</p>':''}
   <div class="turnActions">
     <button data-voice-index="${i}" aria-label="${tr('播放','播放','Play')}">${glyph('play')}</button>
     <button type="button" data-copy-index="${i}">${glyph('copy')}${tr('复制回应','複製回應','Copy reply')}</button>
     <button type="button" data-retry-index="${i}">${tr('改写重练','改寫再練','Edit & retry')}</button>
     <details><summary>${tr('表达与材料建议','表達與文件建議','Tips & evidence')}</summary>
       <p>${esc(obj.tip)}</p><p><strong>${tr('可准备','可準備','Bring')}</strong> ${esc(obj.evidence)}</p>
       ${obj.plan_b?'<p><strong>'+tr('备选行动','備選行動','Alternative')+'</strong> '+esc(obj.plan_b)+'</p>':''}
       ${hr?'':'<p>'+more+' · '+esc(obj.question)+'</p>'}
     </details>
   </div></div></article>`;
 });
 if(d.pendingCoach)entries.push('<div class="myLine">'+tr('正在处理本轮内容…','正在處理本輪內容…','Processing this turn…')+'</div>');
 feed.innerHTML=entries.join('');feed.scrollTop=feed.scrollHeight;
 updateCoachHint(d);drawMaterial(d);renderReview(d);repaintVoice();
 const restore=byId('restoreLine');
 restore.hidden=!d.failedLine;
 restore.disabled=!!d.coachBusy||!!d.reviewBusy;
 if(d.failedLine)text('restoreLine',tr('把未发出的上一句加到草稿','將未傳送的上一句加入草稿','Add unsent turn to draft'));
}
function restoreCoachLine(){
 const d=activePractice(),input=byId('coachInput');
 if(!d.failedLine||d.coachBusy||d.reviewBusy)return;
 const next=[input.value,d.failedLine].filter(Boolean).join('\n');
 if(next.length>input.maxLength){notePractice(tr('草稿已满，请先缩短草稿。','草稿已滿，請先縮短草稿。','Shorten the draft first.'));return}
 input.value=next;d.failedLine=null;byId('restoreLine').hidden=true;input.focus();
}
function practicePayload(d){
 return {dossier_id:d.dossier_id,role:d.practiceRole||'coach',use_live_llm:!!(hasProvider&&d.optIn&&!d.drill?.sample&&!privatePractice(d)),ui_lang:currentLang,
 drill:d.drill?.payload||null,
 history:d.coachTurns.slice(d.drillFrom||0).slice(-12).map(t=>({user:t.user.slice(0,800),coach:t.speech.slice(0,450),material:(t.preview||'').slice(0,480)}))};
}
function sameRun(d,run){return localDossiers[d.dossier_id]===d&&d.practiceRun===run}
function showPracticeError(code){
 const unreadable=tr('没有读到清晰文字。请换清晰截图、文字版文件或粘贴原话。','未讀到清晰文字。請改用清晰截圖、文字檔或貼上原文。','No readable text. Try a clear image or paste the words.');
 notePractice(({
  unreadable,unsupported:unreadable,upload_size:byId('materialHelp').textContent,
  ocr_unavailable:tr('图片识别暂不可用，请粘贴原文。','圖片辨識暫不可用，請貼上原文。','Image reading unavailable. Paste the text.'),
  media_busy:tr('材料处理繁忙，请稍后再试。','文件處理繁忙，請稍後再試。','File processing is busy. Try again shortly.')
 })[code]||tr('本轮没有完成，请检查网络后重试。','本輪未能完成，請檢查網絡再試。','This turn could not finish. Check your connection and try again.'));
}
async function sendCoachTurn(transcript){
 const d=activePractice(),input=byId('coachInput');
 if(d.coachBusy||d.reviewBusy)return;
 byId('dictationHint').hidden=true;
 const voiced=typeof transcript==='string';
 const message=(voiced?transcript:input.value).trim(),file=voiced?null:d.coachFile;
 if(!message&&!file){showToastKey('coach_need_input');return}
 if(message.length>4000){notePractice(tr('请分段发送，每次不超过 4000 字。','請分段傳送，每次不超過 4000 字。','Split this into turns of up to 4,000 characters.'));return}
 const interaction=voiced?phone?.kind||'hold':'text';
 if(phone?.kind==='hold')stopCall();
 releaseMic();stopSpeaking();notePractice();
 const epoch=voiceEpoch,run=d.practiceRun,request=practicePayload(d);
 const form=new FormData();form.append('payload',JSON.stringify({...request,message,interaction}));
 if(file)form.append('file',file);
 d.coachBusy=true;d.readingFile=!!file;
 d.pendingCoach={message,file:file?.name};
 if(!voiced)input.value='';
 renderCoachFeed(d);
 let item;
 try{
  const data=await workerResult('coach/turn',{method:'POST',body:form},file?35000:22000);
  if(!data.speech)throw Error();
  if(!sameRun(d,run))return;
  item={...data,user:data.protected?(data.context||''):message,fileName:data.protected?'':file?.name||'',role:request.role,rulesOnly:privatePractice(d)};
  d.coachTurns.push(item);d.review=null;
  if(file)d.coachFile=null;
 }catch(error){
  if(!sameRun(d,run))return;
  if(caseIsActive(d)&&!input.value)input.value=message;
  else if(d.draft&&!d.draft.fields.coachInput)d.draft.fields.coachInput=message;
  else if(message)d.failedLine=message;
  if(caseIsActive(d)&&epoch===voiceEpoch){
   showPracticeError(error.message);
   if(voiced&&phone?.kind==='call'){
    phone.last={user:message};
    suspendCall(tr('这句没收到回复，已保留文字。可以再说一次，或挂断后编辑。','這句未收到回覆，已保留文字。可以再講一次，或掛斷後編輯。','No reply. Your words are saved. Speak again or hang up to edit.'));
   }
   else stopCall();
  }
 }finally{
  if(sameRun(d,run)){
   d.coachBusy=false;d.pendingCoach=null;d.readingFile=false;
   const summarize=d.endAfter;d.endAfter=false;
   if(caseIsActive(d)){
    if(phone?.kind==='call'&&item&&epoch===voiceEpoch)phone.last=item;
    renderCoachFeed(d);
    if(item&&summarize&&inPractice())finishPractice(false,summarize==='silent');
    else if(item&&epoch===voiceEpoch&&inPractice()&&!phone?.paused)speakReply(item);
   }
  }
 }
}
const reviewFields=()=>({
 goal:tr('核心诉求','核心訴求','Main objective'),strength:tr('做得好的地方','做得好的地方','What worked'),
 gap:tr('还缺什么','尚欠甚麼','Gaps'),next_step:tr('下一步','下一步','Next step'),
 plan_b:tr('对方拒绝时','對方拒絕時','If HR declines'),better_phrase:tr('下次可以这样说','下次可以這樣回應','Try this wording')
});
function renderReview(d){
 const out=byId('recap');out.hidden=!d.review&&!d.reviewBusy;
 if(out.hidden){out.replaceChildren();return}
 if(d.reviewBusy){out.textContent=tr('正在整理这次演练…','正在整理今次演練…','Preparing your review…');return}
 const r=d.review;
 out.innerHTML=`<header><h3>${tr('这次谈得怎么样','今次傾成點','Your practice review')}</h3><small>${esc(modeName(r.mode))} · ${tr('最近','最近','Last')} ${r.count} ${tr('轮','輪','turns')}</small></header>
  <dl>${Object.entries(reviewFields()).map(([k,v])=>'<div><dt>'+v+'</dt><dd>'+esc(r.content[k])+'</dd></div>').join('')}</dl>
  ${forumLink('coach',tr('到论坛交流谈判经验','到論壇交流談判經驗','Discuss negotiation'))}<div class="recapActions"><button onclick="speakReply(activePractice().review,true)">${glyph('sound')}${tr('听重点','聽重點','Listen')}</button>
  <button onclick="copyReview()">${tr('复制复盘','複製重溫','Copy review')}</button>
  <button onclick="exportReview()">${tr('下载谈判准备表','下載談判準備表','Download prep sheet')}</button>
  <button onclick="continuePractice()">${tr('再练一句','再練一句','Practice again')}</button>
  ${hasProvider&&!privatePractice(d)&&!r.protected&&r.mode!=='live'&&r.mode!=='verify'&&!d.isSampleDemo&&!d.drill?.sample?'<button onclick="aiReview()">'+tr('AI 深入复盘','AI 深入重溫','AI review')+'</button>':''}</div>`;
 if(d.drill&&r.mode!=='verify')out.insertAdjacentHTML('beforeend',drillRecap(d,r));
}
function exportReview(){
 const review=activePractice().review;
 if(!review)return;
 taskDesk.table([tr(['复盘项目','演练记录','实际回复（自填）'],['重溫項目','演練紀錄','實際回覆（自填）'],['Topic','Rehearsal','Actual response']),
  ...Object.entries(reviewFields()).map(([key,label])=>[label,review.content[key]||'',''])],'BayLabor-practice.csv');
}
function continuePractice(){
 stopSpeaking();
 byId('coachInput').focus();
 byId('coachComposer').scrollIntoView({block:'center'});
}
function copyReview(){
 const r=activePractice().review;
 copyPlainText(Object.entries(reviewFields()).map(([k,v])=>v+'\n'+r.content[k]).join('\n\n'));
}
function aiReview(){
 if(!activePractice().optIn)coachConsent();
 if(activePractice().optIn)finishPractice(true);
}
async function finishPractice(force=false,silent=phone?.kind==='call'){
 const d=activePractice();if(d.reviewBusy)return;
 stopCall();
 if(d.coachBusy){d.endAfter=silent?'silent':true;return}
 if(d.coachTurns.length<=(d.drillFrom||0))return;
 const show=()=>byId('recap').scrollIntoView({block:'start',behavior:lowMotion()?'instant':'smooth'});
 if(d.review&&!force){show();return}
 const epoch=voiceEpoch,run=d.practiceRun,body=practicePayload(d);
 d.reviewBusy=true;repaintVoice();renderReview(d);notePractice();
 try{
  const data=await workerResult('coach/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)},35000);
  if(sameRun(d,run))d.review={...data,count:body.history.length};
 }catch{
  if(caseIsActive(d)&&sameRun(d,run))showPracticeError();
 }finally{
  if(sameRun(d,run)){
   d.reviewBusy=false;
   if(caseIsActive(d)){
    repaintVoice();renderReview(d);
    if(d.review&&inPractice()&&epoch===voiceEpoch){show();if(!silent)speakReply(d.review)}
   }
  }
 }
}
function initStudio(){
 byId('offerTitle').closest('section').hidden=true;
 synth?.addEventListener?.('voiceschanged',populateVoices);
 initMicControls();
 byId('practiceStarts').onclick=e=>{
  const b=e.target.closest('button[data-example]');
  if(b)rehearseLine(rehearsalIdeas()[+b.dataset.example]?.[1]);
 };
 byId('practicePrivate').onchange=e=>{
  const d=activePractice();d.practicePrivate=e.target.checked;renderReview(d);repaintVoice();
 };
 byId('practiceFresh').onclick=()=>{
  const d=activePractice();if(d.coachBusy||d.reviewBusy||phone||d.drill)return;
  stopCall();d.drillFrom=d.coachTurns.length;d.review=null;d.practiceRun=(d.practiceRun||0)+1;
  renderCoachFeed(d);
  notePractice(tr('新练习不会带入前面的对话。','新練習不會帶入之前的對話。','The new practice will exclude earlier turns.'));
  byId('coachInput').focus();
 };
 byId('restoreLine').onclick=restoreCoachLine;
 byId('coachFile').onchange=e=>{const file=e.target.files[0];e.target.value='';if(file)setMaterial(file)};
 byId('coachInput').onkeydown=e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)&&!e.isComposing){e.preventDefault();sendCoachTurn()}};
 byId('coachInput').addEventListener('paste',e=>{
  const file=e.clipboardData.files[0];if(file){e.preventDefault();setMaterial(file)}
 });
 byId('practice').addEventListener('dragover',e=>{if(e.dataTransfer.types.includes('Files'))e.preventDefault()});
 byId('practice').addEventListener('drop',e=>{
  if(e.dataTransfer.files.length){e.preventDefault();setMaterial(e.dataTransfer.files[0])}
 });
 byId('coachFeed').onclick=e=>{
  const b=e.target.closest('button');if(!b)return;
  const d=activePractice();
  if(b.hasAttribute('data-voice-index'))speakReply(d.coachTurns[+b.dataset.voiceIndex],true);
  if(b.hasAttribute('data-copy-index'))copyPlainText(d.coachTurns[+b.dataset.copyIndex].content.say);
  if(b.hasAttribute('data-retry-index'))rehearseLine(d.coachTurns[+b.dataset.retryIndex].content.say);
 };
 document.addEventListener('click',e=>{if(!e.target.closest('#voicePrefs'))byId('voicePrefs').open=false});
 document.addEventListener('visibilitychange',()=>{
  if(!document.hidden)return;
  // iOS may briefly cover the page to request permission. Always stop capture,
  // but keep the call screen and require an explicit resume when returning.
  if(phone?.kind==='call'){
   if(!phone.paused)pauseCall();
  }else stopVoice();
 });
 window.addEventListener('pagehide',stopVoice);
}
