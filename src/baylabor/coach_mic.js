// Each call owns a microphone and each turn owns a fresh, abortable decoder.
const CoachAudio=window.AudioContext||window.webkitAudioContext;
const canRecord=()=>currentLang==='zh-CN'&&!!CoachAudio&&!!navigator.mediaDevices?.getUserMedia;
const usesPCM=kind=>canRecord()&&(kind==='hold'||isWeChat||!Recognition||/iPhone|iPad|Android/.test(navigator.userAgent));
function micStatus(c,phase){
 if(!c)return '';
 if(phase==='connecting')return tr('正在连接麦克风…','正在連接咪高峰…','Connecting microphone…');
 if(phase==='decoding')return tr('正在识别…','正在辨識…','Transcribing…');
 if(phase==='listening'){
  if(c.kind==='hold')return c.cancel?tr('松开取消','放開取消','Release to cancel'):tr('松开发送 · 上滑取消','放開傳送 · 上滑取消','Release to send · slide up to cancel');
  return c.heard?tr('在听，停顿后自动发送','聽緊，停頓後自動傳送','Listening · pause to send'):tr('轮到你了，直接说就好','到你了，直接講就好','Your turn · just speak');
 }
 return '';
}
function paintCall(d,busy){
 const c=phone,call=c?.kind==='call',hold=byId('holdCoach');
 hold.hidden=call;hold.disabled=!!busy||c?.phase==='decoding'&&c.kind==='hold';
 control('holdCoach','mic',c?.kind==='hold'?tr('松开发送','放開傳送','Release to send'):tr('按住说话','按住講話','Hold to talk'));
 hold.classList.toggle('pressed',c?.kind==='hold'&&c.phase!=='decoding');
 hold.classList.toggle('cancel',!!c?.cancel);
 byId('micPrivacy').hidden=!!c;
 text('micPrivacy',usesPCM('hold')?'按住用普通话说，松开发送，上滑取消。本站转写，不保存录音。':tr('松开发送，上滑取消。设备语音识别可能联网。','放開傳送，上滑取消。裝置語音辨識可能連線。','Release to send, slide up to cancel. Device dictation may use the internet.'));
 byId('captionToggle').hidden=!call;
 byId('callCaption').hidden=!call||!c.captions;
 if(!call)return;
 const pending=d.pendingCoach?.message;
 text('callUser',pending||c.last?.user||'');
 text('callReply',pending?'':c.last?.speech||'');
 text('callTitle',d.practiceRole==='hr'?tr('模拟 HR','模擬 HR','Simulated HR'):tr('谈判教练 · 小湾','談判教練 · 小灣','Bay · Coach'));
 byId('captionToggle').setAttribute('aria-pressed',String(c.captions));
 labelButton('captionToggle',tr('对话字幕','對話字幕','Captions'));
}
function micNotice(msg,action=null,dictate=false){
 byId('micHelp').hidden=!msg;text('micMessage',msg||'');
 const btn=byId('connectVoice');
 btn.hidden=!action;btn.onclick=action;
 text('connectVoice',tr('开始通话','開始通話','Start call'));
 byId('voiceAI').hidden=!action||!!activePractice()?.optIn&&hasProvider||!!activePractice()?.drill?.sample||!!activePractice()?.isSampleDemo;
 text('voiceAI',hasProvider?tr('启用 AI','啟用 AI','Enable AI'):tr('连接 AI','連接 AI','Connect AI'));
 byId('keyboardMic').hidden=!dictate;
 text('keyboardMic',tr('键盘听写','鍵盤聽寫','Keyboard dictation'));
}
function keyboardMicInput(){
 stopVoice();
 const input=byId('coachInput'),hint=byId('dictationHint');
 hint.hidden=false;
 hint.textContent=tr('点手机键盘上的麦克风，说完后点发送。','點手機鍵盤上的咪高峰，講完點傳送。','Tap the microphone on your keyboard, then tap Send.');
 input.focus();input.scrollIntoView({block:'center'});
}
function micFailure(reason){
 stopCall();
 const help=tr('当前无法使用麦克风，请检查麦克风权限。','目前無法使用咪高峰，請檢查咪高峰權限。','Microphone unavailable. Check microphone permissions.');
 const browser=isWeChat?tr('也可以点微信右上角「···」用浏览器打开。','也可點微信右上角「···」用瀏覽器開啟。','You can also open this page in your browser from the WeChat menu.'):'';
 const messages={
  permission:tr('请允许麦克风访问后重试。','請允許咪高峰權限後再試。','Allow microphone access and retry.'),
  silent:tr('没有听清，请再说一次。','聽唔清，請再講一次。','I missed that. Please try again.'),
  busy:tr('语音识别繁忙，请稍后重试。','語音辨識繁忙，請稍後再試。','Transcription is busy. Please retry shortly.'),
  network:tr('未能完成转写，这句话没有发送。','未能完成轉寫，這句話未有傳送。','Transcription failed. This turn was not sent.'),
  unsupported:tr('这里无法录音。可改用键盘听写。','此處無法錄音，可改用鍵盤聽寫。','Recording unavailable here. Try keyboard dictation.')
 };
 micNotice((messages[reason]||help)+browser,null,true);
}
function talkAction(){
 if(phone){
  if(phone.paused){micNotice();pauseCall();return}
  if(playingLine){stopSpeaking();listenNext(0);return}
  phone.mic?.stop();return;
 }
 if(!usesPCM('call')&&!Recognition){micFailure('unsupported');return}
 stopVoice();
 const explain=usesPCM('call')?'普通话停顿后自动发送，小湾说完会接着听。本站转写，不保存录音。':
  tr('停顿后自动发送，回复结束后继续听。浏览器识别可能联网。','停頓後自動傳送，回覆後繼續聽。瀏覽器辨識可能連線。','Pause to send. Listening resumes after replies. Browser dictation may use online services.');
 micNotice(explain+tr('请避开个人信息。草稿和附件不会发送。','請避免個人資料。草稿和附件不會傳送。',' Avoid personal details. Drafts and files stay separate.'),()=>beginVoice('call'),true);
}
function dropCapture(c){
 if(c.stream)for(const track of c.stream.getTracks()){track.onended=null;track.stop()}
 c.stream=null;
 if(c.ctx)c.ctx.close().catch(()=>{});
 c.ctx=null;
}
function closeVoiceSession(c){
 if(c){
  clearInterval(c.clock);dropCapture(c);
  const modal=byId('coachCall');
  if(modal.open){
   if(modal.close)modal.close();else modal.removeAttribute('open');
   modal.after(byId('studio'));
  }
 }
 byId('studio').style.removeProperty('--level');
 byId('dictationHint').hidden=true;micNotice();
}
function beginVoice(kind,pointer=null){
 if(!inPractice()||activePractice().coachBusy||activePractice().reviewBusy)return;
 stopVoice();notePractice();
 const pcm=usesPCM(kind);
 if(!pcm&&!Recognition){micFailure('unsupported');return}
 byId('voicePrefs').open=false;
 const c=phone={id:activeDossierId,kind,pcm,pointer,mic:null,empty:0,paused:false,phase:'connecting',captions:true};
 if(kind==='call'){
  const modal=byId('coachCall');
  modal.append(byId('studio'));
  if(modal.showModal)modal.showModal();else modal.setAttribute('open','');
  const start=Date.now();
  const update=()=>{
   const sec=Math.floor((Date.now()-start)/1000);
   text('callClock',String(Math.floor(sec/60)).padStart(2,'0')+':'+String(sec%60).padStart(2,'0'));
  };
  update();c.clock=setInterval(update,1000);
 }
 startMic(c);
}
function stillListening(c,rec){
 return c===phone&&c.mic===rec&&!c.paused&&c.id===activeDossierId&&inPractice();
}
function deliverSpeech(c,word){
 if(!word){
  if(c.kind==='hold'){micFailure('silent');return}
  releaseMic();
  if(++c.empty>=3){
   c.empty=0;pauseCall();micNotice(tr('没有听清，点「继续说」再试。','沒有聽清，點「繼續講」再試。','No speech heard. Tap Resume to retry.'));
  }else listenNext(250);
  return;
 }
 c.empty=0;releaseMic();sendCoachTurn(word);
}
function startMic(c){
 if(!inPractice()||c!==phone||c.id!==activeDossierId||c.paused||c.mic||playingLine||activePractice().coachBusy||activePractice().reviewBusy)return;
 c.phase='connecting';c.heard=false;repaintVoice();
 if(c.pcm)startPCM(c);else startNativeMic(c);
}
function startNativeMic(c){
 const hold=c.kind==='hold';
 let speech,timer,word='',released=false;
 try{speech=new Recognition()}catch{micFailure('unsupported');return}
 const rec=c.mic={
  abort(){clearTimeout(timer);speech.abort()},
  stop(){
   if(released)return;
   released=true;clearTimeout(timer);
   c.phase='decoding';repaintVoice();
   timer=setTimeout(finish,1800);
   try{speech.stop()}catch{finish()}
  }
 };
 const owns=()=>stillListening(c,rec);
 function finish(){if(owns())deliverSpeech(c,word)}
 speech.lang=currentLang==='en'?'en-US':currentLang;
 speech.interimResults=true;speech.continuous=hold;
 speech.onstart=()=>{
  if(!owns()||released)return;
  clearTimeout(timer);c.phase='listening';repaintVoice();
  timer=setTimeout(()=>{if(owns()){if(hold)cancelHold();else rec.stop()}},45000);
 };
 speech.onresult=e=>{
  if(!owns())return;
  const all=Array.from(e.results);
  word=all.map(r=>r[0].transcript).join(' ').trim();
  text('liveWords',word);byId('liveWords').hidden=!word;
  if(!hold&&word&&all.at(-1).isFinal)finish();
 };
 speech.onerror=e=>{
  if(!owns())return;
  if(e.error==='no-speech'&&!hold){deliverSpeech(c,'');return}
  micFailure(e.error==='not-allowed'?'permission':'unsupported');
 };
 speech.onend=()=>{
  if(!owns())return;
  if(hold&&!released){
   clearTimeout(timer);timer=setTimeout(()=>{if(owns())cancelHold()},30000);
   if(!word)micFailure('silent');
  }else finish();
 };
 timer=setTimeout(()=>{if(owns())micFailure('unsupported')},9000);
 try{speech.start()}catch{micFailure('unsupported')}
}
// Resample only the speaker's turn. Never send idle audio or the coach's playback.
function pcmBlock(input,rate){
 const step=rate/16000,out=new Int16Array(Math.round(input.length/step));
 for(let i=0;i<out.length;i++){
  const from=Math.floor(i*step),end=Math.min(input.length,Math.max(from+1,Math.floor((i+1)*step)));
  let sum=0;for(let j=from;j<end;j++)sum+=input[j];
  out[i]=Math.round(32767*Math.max(-1,Math.min(1,sum/(end-from))));
 }
 return out;
}
async function startPCM(c){
 const hold=c.kind==='hold',controller=new AbortController();
 let input,node,gain,watchdog,done=false,frames=0,voiced=0,quiet=0,floor=.002,zero=0;
 const chunks=[];
 const rec=c.mic={stop:finish,abort(){done=true;controller.abort();detach()}};
 const owns=()=>stillListening(c,rec);
 function detach(){
  clearTimeout(watchdog);
  if(node)node.onaudioprocess=null;
  for(const part of [input,node,gain])part?.disconnect();
  if(c.stream)for(const track of c.stream.getAudioTracks())track.enabled=false;
  byId('studio').style.removeProperty('--level');
 }
 function deadline(ms,cause){
  clearTimeout(watchdog);
  watchdog=setTimeout(()=>{if(owns())micFailure(cause)},ms);
 }
 async function finish(){
  if(!owns()||done)return;
  done=true;detach();
  if(voiced<.12||frames<3200){deliverSpeech(c,'');return}
  c.phase='decoding';repaintVoice();
  const raw=new Int16Array(frames);
  let offset=0;
  for(const chunk of chunks){raw.set(chunk,offset);offset+=chunk.length}
  deadline(15000,'network');
  try{
   const r=await fetch('/api/v3/worker/coach/transcribe',{
    method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',signal:controller.signal,
    headers:{'Content-Type':'application/octet-stream','X-Baylabor-Voice':'pcm16'},body:raw
   });
   if(!owns())return;
   if(!r.ok){micFailure(r.status===429?'busy':'network');return}
   const result=await r.json();
   if(owns())deliverSpeech(c,typeof result.text==='string'?result.text.trim():'');
  }catch{if(owns())micFailure('network')}
 }
 function capture(event){
  if(!owns()||done)return;
  if(c.phase!=='listening'){
   c.phase='listening';repaintVoice();
   deadline(hold?47000:90000,'silent');
  }
  const samples=event.inputBuffer.getChannelData(0),rate=event.inputBuffer.sampleRate;
  const dt=samples.length/rate;
  let energy=0;
  for(const v of samples)energy+=v*v;
  const rms=Math.sqrt(energy/samples.length);
  zero=rms===0?zero+dt:0;
  if(!c.heard&&zero>5){micFailure('silent');return}
  byId('studio').style.setProperty('--level',String(Math.min(1,rms*17)));
  // Keep a short pre-roll, adapt to quiet room noise, and tolerate short pauses.
  const speech=rms>Math.max(.006,floor*3);
  if(!speech)floor=.94*floor+.06*Math.min(rms,.012);
  const chunk=pcmBlock(samples,rate);
  if(frames+chunk.length>720000){
   if(hold){cancelHold('单次按住最长 45 秒，请分段说。这次没有发送。');return}
   finish();return;
  }
  chunks.push(chunk);frames+=chunk.length;
  if(speech){voiced+=dt;quiet=0}else quiet+=dt;
  if(!c.heard&&voiced>=.12){
   c.heard=true;if(!hold)deadline(48000,'silent');
   repaintVoice();
  }
  if(!c.heard&&quiet>.24)voiced=0;
  if(hold)return;
  if(!c.heard){
   while(frames>7200)frames-=chunks.shift().length;
  }else if(quiet>=(voiced<.7?1.25:.92)){
   finish();
  }
 }
 deadline(12000,'permission');
 try{
  const ctx=c.ctx||(c.ctx=new CoachAudio());
  // Both calls start synchronously in a tap/press, as required by mobile WebKit.
  const ready=ctx.resume().catch(()=>{if(owns())micFailure('unsupported')});
  if(!c.stream){
   const stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,channelCount:1},video:false});
   if(!owns()){stream.getTracks().forEach(t=>t.stop());return}
   c.stream=stream;
   for(const track of stream.getAudioTracks())track.onended=()=>{if(c===phone&&c.stream===stream)micFailure('permission')};
  }
  await ready;
  if(!owns())return;
  for(const track of c.stream.getAudioTracks())track.enabled=true;
  input=ctx.createMediaStreamSource(c.stream);
  node=ctx.createScriptProcessor(2048,1,1);gain=ctx.createGain();gain.gain.value=0;
  node.onaudioprocess=capture;
  input.connect(node);node.connect(gain);gain.connect(ctx.destination);
  deadline(5500,'unsupported');
 }catch(err){if(owns())micFailure(err.name==='NotAllowedError'?'permission':'unsupported')}
}
function cancelHold(msg){
 stopCall();
 micNotice(msg||tr('已取消，没有发送。','已取消，沒有傳送。','Cancelled. Nothing sent.'));
}
function initMicControls(){
 const hold=byId('holdCoach'),modal=byId('coachCall');
 modal.oncancel=e=>{e.preventDefault();stopCall()};
 byId('captionToggle').onclick=()=>{if(phone){phone.captions=!phone.captions;repaintVoice()}};
 hold.oncontextmenu=e=>e.preventDefault();
 hold.onpointerdown=e=>{
  if(!e.isPrimary||e.button!==0||phone||hold.disabled)return;
  e.preventDefault();
  hold.setPointerCapture(e.pointerId);
  beginVoice('hold',{id:e.pointerId,y:e.clientY});
 };
 const matches=e=>phone?.kind==='hold'&&phone.pointer?.id===e.pointerId;
 hold.onpointermove=e=>{
  if(!matches(e))return;
  const cancel=phone.pointer.y-e.clientY>55;
  if(cancel!==phone.cancel){phone.cancel=cancel;repaintVoice()}
 };
 const release=()=>{
  const c=phone;
  if(c?.kind!=='hold'||!c.pointer)return;
  c.pointer=null;
  if(c.cancel){cancelHold();return}
  if(c.phase==='connecting'){
   cancelHold(tr('请允许录音，再按住说话。','請允許錄音，再按住講話。','Allow microphone access, then hold to talk.'));return;
  }
  c.mic?.stop();
 };
 hold.onpointerup=e=>{if(matches(e)){hold.onpointermove(e);release()}};
 hold.onpointercancel=hold.onlostpointercapture=e=>{if(matches(e))cancelHold()};
 hold.onkeydown=e=>{
  if(e.key===' '||e.key==='Enter'){e.preventDefault();if(!e.repeat&&!phone)beginVoice('hold',{id:'key'})}
 };
 hold.onkeyup=e=>{if((e.key===' '||e.key==='Enter')&&phone?.pointer?.id==='key')release()};
 hold.onblur=()=>{if(phone?.pointer?.id==='key')cancelHold()};
}
