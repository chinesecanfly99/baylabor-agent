// One microphone owner. End each listening turn before playing audio to avoid feedback.
const voiceIcons={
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
const inPractice=()=>!document.hidden&&!drawerShown()&&byId('view-tools').classList.contains('show')&&!byId('practice').hidden;
const Recognition=window.SpeechRecognition||window.webkitSpeechRecognition;
let voiceOn=true,phone=null,voiceEpoch=0,player=null,audioSeq=0,playingLine=null,speechTimer=null;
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
 const phase=d.reviewBusy?'review':d.coachBusy?'thinking':playingLine?'speaking':phone?.paused?'paused':phone?'listening':'idle';
 const labels={
  idle:voiceOn?tr('回复自动播放','回覆自動播放','Voice replies on'):tr('已静音','已靜音','Muted'),
  listening:tr('我在听，说完会自动发送','我聽緊，講完會自動傳送','Listening · pause to send'),
  thinking:d.readingFile?tr('正在读材料…','正在閱讀文件…','Reading your file…'):tr('正在准备回应…','正在準備回覆…','Preparing a reply…'),
  review:tr('正在回顾刚才的对话…','正在重溫剛才的對話…','Reviewing your practice…'),
  speaking:speaking?tr('小湾正在说话','小灣講緊','Bay is speaking'):tr('正在准备语音…','正在準備語音…','Preparing audio…'),
  paused:tr('麦克风已暂停','咪高峰已暫停','Mic paused')
 };
 stage.dataset.phase=phase;text('spokenState',labels[phase]);
 const soundLabel=voiceOn?tr('静音','靜音','Mute replies'):tr('打开声音','開啟聲音','Unmute replies');
 control('readAloud',voiceOn?'sound':'mute',soundLabel,false);
 byId('readAloud').setAttribute('aria-pressed',String(voiceOn));
 const speak=playingLine?tr('我来说','我來講','My turn'):phone?.paused?tr('继续说','繼續講','Resume'):phone?tr('说完了','講完了','Send now'):tr('语音对话','語音對話','Start voice');
 control('micCoach',phone&&!phone.paused&&!playingLine?'wave':'mic',speak);
 byId('micCoach').disabled=!!busy;
 const pause=byId('pauseCoach');pause.hidden=!phone;
 control('pauseCoach',phone?.paused?'play':'pause',phone?.paused?tr('继续','繼續','Resume'):tr('暂停','暫停','Pause'),false);
 const end=byId('endPractice');
 end.hidden=!phone&&!count&&!d.coachBusy;
 end.disabled=!!d.reviewBusy;
 control('endPractice','end',count||d.coachBusy?tr('结束并复盘','結束並重溫','End & review'):tr('结束','結束','End'));
 byId('btnCoachSend').disabled=!!busy;
 byId('attachCoach').disabled=!!busy;byId('coachFile').disabled=!!busy;
 byId('removeMaterial').disabled=!!busy;
 byId('hrRole').disabled=byId('adviceRole').disabled=!!busy;
 byId('coachAssist').disabled=!!busy;
 const talk=d.practiceRole==='hr';
 byId('hrRole').setAttribute('aria-pressed',String(talk));
 byId('adviceRole').setAttribute('aria-pressed',String(!talk));
 byId('coachModeBadge').textContent=d.coachTurns.at(-1)?.mode==='verify'?tr('先核对资料','先核對資料','Check records'):
  d.optIn&&hasProvider?tr('AI 辅助','AI 輔助','AI on'):tr('基础演练','基礎演練','Guided practice');
}
function stopSpeaking(){
 ++audioSeq;clearTimeout(speechTimer);
 const old=utterance;utterance=null;speaking=false;playingLine=null;
 if(old&&synth)synth.cancel();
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
 releaseMic();phone=null;stopSpeaking();
}
function pauseCall(){
 if(!phone)return;
 phone.paused=!phone.paused;releaseMic();stopSpeaking();
 if(!phone.paused)listenNext();
 repaintVoice();
}
function listenNext(delay=200){
 const c=phone;
 if(!c||c.paused||c.mic||playingLine||!inPractice()||activePractice()?.coachBusy||activePractice()?.reviewBusy)return;
 clearTimeout(c.timer);c.timer=setTimeout(()=>{if(c===phone&&!c.paused&&!playingLine&&!c.mic&&inPractice())startMic(c)},delay);
}
function toggleCoachSound(){
 voiceOn=!voiceOn;
 if(!voiceOn){stopSpeaking();listenNext()}
 repaintVoice();
}
function voiceFallback(){
 stopCall();
 notePractice(tr('语音识别当前不可用。可用键盘麦克风听写，再点发送。','暫時無法語音辨識。可用鍵盤咪高峰輸入，再點傳送。','Speech recognition is unavailable. Try your keyboard microphone, then tap Send.'));
 byId('coachInput').focus({preventScroll:true});
}
function talkAction(){
 if(!Recognition){if(playingLine)stopSpeaking();voiceFallback();return}
 if(phone){
  if(phone.paused){pauseCall();return}
  if(playingLine){stopSpeaking();listenNext(0);return}
  if(phone.mic){try{phone.mic.stop()}catch{voiceFallback()}return}
  listenNext(0);return;
 }
 if(!confirm(tr('开启连续对话后，说完一句会自动发送，回复结束后再听。浏览器可能使用在线语音服务。请避免个人信息，草稿和附件不会随语音发送。','開啟對話後，講完會自動傳送，回覆完再聽。瀏覽器可能使用網上語音服務。請避免個人資料，草稿及附件不會隨語音傳送。','Each final transcript is sent automatically. Listening resumes after each reply. Your browser may use online speech services. Avoid personal details. Drafts and attachments stay separate.')))return;
 stopVoice();notePractice();
 phone={id:activeDossierId,mic:null,timer:null,empty:0,paused:false};
 repaintVoice();startMic(phone);
}
function startMic(c){
 if(!inPractice()||c!==phone||c.id!==activeDossierId||c.paused||playingLine||activePractice().coachBusy||activePractice().reviewBusy)return;
 let rec;
 try{rec=new Recognition()}catch{voiceFallback();return}
 c.mic=rec;rec.lang=currentLang==='en'?'en-US':currentLang;rec.interimResults=true;rec.continuous=false;
 const owns=()=>phone===c&&c.mic===rec&&c.id===activeDossierId&&inPractice()&&!c.paused;
 let submitted=false;
 rec.onresult=e=>{
  if(!owns()||submitted)return;
  const all=Array.from(e.results),word=all.map(r=>r[0].transcript).join(' ').trim();
  text('liveWords',word);byId('liveWords').hidden=!word;
  if(!word||!all.at(-1).isFinal)return;
  submitted=true;c.empty=0;releaseMic();
  sendCoachTurn(word);
 };
 rec.onerror=e=>{
  if(!owns()||submitted)return;
  if(e.error==='no-speech'){releaseMic();quietTurn(c);return}
  voiceFallback();
 };
 rec.onend=()=>{if(owns()&&!submitted){releaseMic();quietTurn(c)}};
 try{rec.start();repaintVoice()}catch{voiceFallback()}
}
function quietTurn(c){
 if(++c.empty>=2){c.empty=0;pauseCall();return}
 listenNext(330);
}
function speakReply(item,explicit=false){
 if(!item?.speech||!inPractice())return;
 if(!voiceOn&&!explicit){listenNext();return}
 releaseMic();stopSpeaking();
 const seq=audioSeq,lang=item.language||currentLang;
 playingLine=item;repaintVoice();
 const valid=()=>seq===audioSeq&&inPractice();
 const done=(failed=false)=>{
  if(seq!==audioSeq)return;
  stopSpeaking();
  if(failed){
   if(phone&&!phone.paused)pauseCall();
   notePractice(tr('未能自动播放。可点回复下方的播放键，或直接阅读文字。','未能自動播放。可點回覆下方的播放鍵，或閱讀文字。','Audio blocked or unavailable. Tap play below the reply or read the text.'));
  }else listenNext();
 };
 const began=()=>{if(valid()){speaking=true;clearTimeout(speechTimer);speechTimer=setTimeout(()=>done(true),65000);repaintVoice()}};
 const local=async()=>{
  if(!valid())return;
  clearTimeout(speechTimer);speechTimer=setTimeout(()=>done(true),10000);
  try{
   const r=await workerFetch('/api/v3/worker/coach/audio',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ticket:item.ticket,line:item.speech,lang})});
   if(!r.ok)throw Error();
   const blob=await r.blob();if(!valid())return;
   const url=URL.createObjectURL(blob);
   const a=player=new Audio(url);a.playbackRate=Number(byId('voiceRate').value);
   a.onplaying=began;a.onended=()=>done();a.onerror=()=>done(true);
   a.addEventListener('emptied',()=>URL.revokeObjectURL(url),{once:true});
   await a.play();
  }catch{done(true)}
 };
 if(!synth||!window.SpeechSynthesisUtterance){local();return}
 try{
  const voice=byId('voiceList').value;
  const options=synth.getVoices().filter(v=>v.lang?.toLowerCase().replace('_','-').startsWith(lang==='en'?'en':'zh')||lang==='zh-HK'&&v.lang?.startsWith('yue'));
  const choice=options.find(v=>v.voiceURI===voice)||options.find(v=>v.lang===lang&&v.localService)||options.find(v=>v.lang===lang);
  const u=utterance=new SpeechSynthesisUtterance(item.speech);
  u.lang=choice?.lang||(lang==='en'?'en-US':lang);
  if(choice)u.voice=choice;
  u.rate=Number(byId('voiceRate').value);
  const fallback=()=>{if(utterance!==u||!valid())return;utterance=null;synth.cancel();speaking=false;local()};
  u.onstart=()=>{if(utterance===u)began()};
  u.onend=()=>{if(utterance===u)done()};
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
 text('voiceLabel',tr('声音','聲音','Voice'));
 text('rateLabel',tr('语速','語速','Speed'));
 text('systemVoiceNote',tr('优先使用系统语音，部分声音需要联网。','優先使用系統語音，部分聲音需要連線。','Uses system voices first. Some require internet.'));
 labelButton('moreVoice',tr('声音设置','聲音設定','Voice settings'));
 labelButton('removeMaterial',tr('移除材料','移除文件','Remove file'));
 const d=activePractice();if(!d)return;
 text('coachAssist',d.optIn?tr('AI 已开','AI 已開','AI on'):tr('启用 AI','啟用 AI','Enable AI'));
 control('attachCoach','attach',tr('图片或文档','圖片或文件','Image or file'));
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
  const tag=hr?tr('模拟 HR','模擬 HR','Simulated HR'):tr('小湾 · 你可以这样说','小灣 · 可以這樣回應','Bay · try saying');
  const file=x.fileName?'<div class="fileLine">'+esc(x.fileName)+'</div>':'';
  const caption=x.attachment==='ocr'?tr('图片识别 · 请核对','圖片辨識 · 請核對','Image text · verify accuracy'):tr('文件文字摘录','文件文字節錄','File excerpt');
  const excerpt=x.preview?'<details class="excerpt"><summary>'+caption+'</summary><p>'+esc(x.preview)+'…</p></details>':'';
  const say=hr?obj.question:obj.say;
  const more=hr?tr('参考回应','參考回應','Suggested reply'):tr('模拟追问','模擬追問','Possible HR response');
  return `<article class="coachTurn">
   <div class="myLine">${file}${esc(x.user)}</div>${excerpt}
   <div class="bayLine"><small>${esc(tag)} · ${esc(modeName(x.mode))}</small>
   <p class="hr-q">${esc(say)}</p>
   <div class="turnActions">
     <button data-voice-index="${i}" aria-label="${tr('播放','播放','Play')}">${glyph('play')}</button>
     <button data-copy-index="${i}" aria-label="${tr('复制','複製','Copy')}">${glyph('copy')}</button>
     <details><summary>${tr('表达与材料建议','表達與文件建議','Tips & evidence')}</summary>
       <p>${esc(obj.tip)}</p><p>${tr('可准备','可準備','Bring')} · ${esc(obj.evidence)}</p>
       <p>${more} · ${esc(hr?obj.say:obj.question)}</p>
     </details>
   </div></div></article>`;
 });
 if(d.pendingCoach)entries.push('<div class="myLine">'+esc([d.pendingCoach.file,d.pendingCoach.message].filter(Boolean).join(' · '))+'</div>');
 feed.innerHTML=entries.join('');feed.scrollTop=feed.scrollHeight;
 updateCoachHint(d);drawMaterial(d);renderReview(d);repaintVoice();
 if(d.failedLine&&!byId('coachInput').value){byId('coachInput').value=d.failedLine;d.failedLine=null}
}
function practicePayload(d){
 return {dossier_id:d.dossier_id,role:d.practiceRole||'coach',use_live_llm:!!(hasProvider&&d.optIn&&!d.drill?.sample),ui_lang:currentLang,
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
 const voiced=typeof transcript==='string';
 const message=(voiced?transcript:input.value).trim(),file=voiced?null:d.coachFile;
 if(!message&&!file){showToastKey('coach_need_input');return}
 if(message.length>4000){notePractice(tr('请分段发送，每次不超过 4000 字。','請分段傳送，每次不超過 4000 字。','Split this into turns of up to 4,000 characters.'));return}
 releaseMic();stopSpeaking();notePractice();
 const epoch=voiceEpoch,run=d.practiceRun,request=practicePayload(d);
 const form=new FormData();form.append('payload',JSON.stringify({...request,message}));
 if(file)form.append('file',file);
 d.coachBusy=true;d.readingFile=!!file;
 d.pendingCoach={message,file:file?.name};
 if(!voiced)input.value='';
 renderCoachFeed(d);
 let item,code;
 try{
  const response=await workerFetch('/api/v3/worker/coach/turn',{method:'POST',body:form});
  const data=await response.json();
  if(!response.ok||!data.speech){code=data.detail;throw Error()}
  if(!sameRun(d,run))return;
  item={...data,user:message,fileName:file?.name||'',role:request.role};
  d.coachTurns.push(item);d.review=null;
  if(file)d.coachFile=null;
 }catch{
  if(!sameRun(d,run))return;
  if(!voiced&&caseIsActive(d)&&!input.value)input.value=message;
  else if(!voiced&&d.draft&&!d.draft.fields.coachInput)d.draft.fields.coachInput=message;
  else d.failedLine=message;
  if(caseIsActive(d)){stopCall();showPracticeError(code)}
 }finally{
  if(sameRun(d,run)){
   d.coachBusy=false;d.pendingCoach=null;d.readingFile=false;
   const summarize=d.endAfter;d.endAfter=false;
   if(caseIsActive(d)){
    renderCoachFeed(d);
    if(item&&summarize&&inPractice())finishPractice();
    else if(item&&epoch===voiceEpoch&&inPractice())speakReply(item);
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
  <button onclick="continuePractice()">${tr('再练一句','再練一句','Practice again')}</button>
  ${hasProvider&&r.mode!=='live'&&r.mode!=='verify'&&!d.isSampleDemo&&!d.drill?.sample?'<button onclick="aiReview()">'+tr('AI 深入复盘','AI 深入重溫','AI review')+'</button>':''}</div>`;
 if(d.drill&&r.mode!=='verify')out.insertAdjacentHTML('beforeend',drillRecap(d,r));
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
async function finishPractice(force=false){
 const d=activePractice();if(d.reviewBusy)return;
 stopCall();
 if(d.coachBusy){d.endAfter=true;return}
 if(d.coachTurns.length<=(d.drillFrom||0))return;
 const show=()=>byId('recap').scrollIntoView({block:'start',behavior:lowMotion()?'instant':'smooth'});
 if(d.review&&!force){show();return}
 const epoch=voiceEpoch,run=d.practiceRun,body=practicePayload(d);
 d.reviewBusy=true;repaintVoice();renderReview(d);notePractice();
 try{
  const r=await workerFetch('/api/v3/worker/coach/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(!r.ok)throw Error();
  const data=await r.json();
  if(sameRun(d,run))d.review={...data,count:body.history.length};
 }catch{
  if(caseIsActive(d)&&sameRun(d,run))showPracticeError();
 }finally{
  if(sameRun(d,run)){
   d.reviewBusy=false;
   if(caseIsActive(d)){
    repaintVoice();renderReview(d);
    if(d.review&&inPractice()&&epoch===voiceEpoch){show();speakReply(d.review)}
   }
  }
 }
}
function initStudio(){
 byId('offerTitle').closest('section').hidden=true;
 if(synth)synth.addEventListener('voiceschanged',populateVoices);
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
  if(b.hasAttribute('data-copy-index'))copyPlainText(d.coachTurns[+b.dataset.copyIndex].speech);
 };
 document.addEventListener('click',e=>{if(!e.target.closest('#voicePrefs'))byId('voicePrefs').open=false});
 document.addEventListener('visibilitychange',()=>{if(document.hidden)stopVoice()});
 window.addEventListener('pagehide',stopVoice);
}
