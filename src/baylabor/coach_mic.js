// Each call owns a microphone and each turn owns a fresh, abortable decoder.
// Use site transcription on desktop and mobile in every supported language. A browser
// can expose SpeechRecognition even when its cloud service is unavailable.
const coachContext=()=>window.AudioContext||window.webkitAudioContext;
function coachRecorder(){
 const media=navigator.mediaDevices;
 if(typeof media?.getUserMedia==='function')return settings=>media.getUserMedia(settings);
 const legacy=navigator.getUserMedia||navigator.webkitGetUserMedia||navigator.mozGetUserMedia;
 if(legacy)return settings=>new Promise((resolve,reject)=>legacy.call(navigator,settings,resolve,reject));
}
const siteSpeechAvailable=()=>!!coachContext()&&!!coachRecorder();
const recognitionSelect=()=>byId('recognitionChoice').querySelector('select');
const usesPCM=()=>siteSpeechAvailable()&&(!Recognition||recognitionSelect().value!=='device');
function updateRecognitionChoice(){
 const field=recognitionSelect();
 if(field.lang!==currentLang){field.lang=currentLang;field.value='site'}
 byId('recognitionChoice').hidden=!Recognition||!siteSpeechAvailable();
 text('recognitionLabel',tr('语音识别','語音辨識','Transcription'));
 field.options[0].text=tr('本站识别','本站辨識','This site');
 field.options[1].text=tr('设备识别','裝置辨識','Device');
 text('systemVoiceNote',usesPCM()?tr('本站不保存录音。通话停顿后自动发送。','本站不保存錄音。通話停頓後自動傳送。','Calls send transcripts automatically. Audio is not saved.'):Recognition?
  tr('设备语音识别可能使用在线服务。','裝置語音辨識可能使用網上服務。','Device recognition may use online services.'):
  tr('此窗口未提供语音输入。','這個視窗未提供語音輸入。','Voice input unavailable here.'));
}
function requestCoachAudio(){
 const record=coachRecorder();
 if(!record)throw new Error('no recorder');
 return record({audio:true,video:false});
}
function micReason(err){
 return ({
  NotAllowedError:'permission',PermissionDeniedError:'permission',SecurityError:'permission',
  NotFoundError:'device',DevicesNotFoundError:'device',NotReadableError:'occupied',
  TrackStartError:'occupied',AbortError:'occupied',OverconstrainedError:'device'
 })[err?.name]||'unsupported';
}
function micStatus(c,phase){
 if(!c)return '';
 if(c.failed&&phase==='paused')return tr('通话已暂停','通話已暫停','Call paused');
 if(phase==='connecting')return tr('正在连接麦克风…','正在連接咪高峰…','Connecting microphone…');
 if(phase==='decoding')return c.slow?tr('正在转写，首次识别可能稍慢…','正在轉寫，首次辨識可能較慢…','Still transcribing. The first turn can take longer…'):tr('正在识别…','正在辨識…','Transcribing…');
 if(phase==='listening'){
  if(c.kind==='hold')return c.cancel?tr('松开取消','放開取消','Release to cancel'):tr('松开发送 · 上滑取消','放開傳送 · 上滑取消','Release to send · slide up to cancel');
  return c.heard?tr('可以接着说，或点「说完了」','可以繼續講，或按「講完了」','Keep speaking or tap Send now'):tr('轮到你了，直接说就好','到你了，直接講就好','Your turn · just speak');
 }
 return '';
}
function paintCall(d,busy){
 const c=phone,call=c?.kind==='call',hold=byId('holdCoach');
 hold.hidden=call;hold.disabled=!!busy||c?.phase==='decoding'&&c.kind==='hold';
 hold.setAttribute('aria-busy',String(c?.kind==='hold'&&c.phase==='decoding'));
 control('holdCoach','mic',c?.kind==='hold'&&c.phase==='decoding'?tr('转写中','轉寫中','Working'):c?.kind==='hold'?tr('松开发送','放開傳送','Release to send'):tr('按住说话','按住講話','Hold to talk'),false);
 hold.classList.toggle('pressed',c?.kind==='hold'&&c.phase!=='decoding');
 hold.classList.toggle('cancel',!!c?.cancel);
 const holding=c?.kind==='hold';
 byId('gestureHint').hidden=!!c;
 byId('holdStatus').hidden=!holding;
 if(holding)text('holdStatus',micStatus(c,c.phase));
 byId('voiceAI').hidden=hasProvider||!!d.drill?.sample||!!d.isSampleDemo;
 control('voiceAI','ai',tr('连接 AI','連接 AI','Link AI'),false);
 byId('captionToggle').hidden=!call;
 const caption=byId('callCaption'),wasHidden=caption.hidden;
 caption.hidden=!call||!c.captions;
 byId('liveWords').hidden=!byId('liveWords').textContent||call&&!c.captions;
 if(!call)return;
 const pending=d.pendingCoach?.message,user=pending||c.last?.user||'',reply=pending?'':c.last?.speech||'';
 const changed=byId('callUser').textContent!==user||byId('callReply').textContent!==reply;
 if(changed){text('callUser',user);text('callReply',reply)}
 if((changed||wasHidden)&&c.captions){
  caption.scrollTop=0;
  if(reply)caption.scrollTop=Math.max(0,byId('callReply').getBoundingClientRect().top-caption.getBoundingClientRect().top);
 }
 text('callTitle',d.practiceRole==='hr'?tr('模拟 HR','模擬 HR','Simulated HR'):tr('谈判教练 · 小湾','談判教練 · 小灣','Bay · Coach'));
 byId('captionToggle').setAttribute('aria-pressed',String(c.captions));
 labelButton('captionToggle',tr('对话字幕','對話字幕','Captions'));
}
function micNotice(msg='',alternatives=false){
 const el=byId('micHelp');
 el.hidden=!msg;text('micMessage',msg);
 byId('keyboardMic').hidden=!alternatives;
 text('keyboardMic',tr('键盘听写','鍵盤聽寫','Keyboard dictation'));
 byId('voiceLink').hidden=!alternatives||!isWeChat;
 text('voiceLink',tr('复制通话链接','複製通話連結','Copy call link'));
 const clip=alternatives&&!!coachContext();
 byId('pickVoiceClip').hidden=byId('clipInfo').hidden=!clip;
 text('pickVoiceClip',tr('导入录音','匯入錄音','Import audio'));
 text('clipInfo',tr('普通话录音限 45 秒。选择后由本站转写到草稿，确认后再发送。','粵語錄音限 45 秒。選取後由本站轉寫為草稿，確認後再傳送。','English recordings up to 45 seconds. We transcribe your selection into a draft for review.'));
}
function keyboardMicInput(){
 stopVoice();
 const input=byId('coachInput'),hint=byId('dictationHint');
 hint.hidden=false;
 hint.textContent=tr('点键盘上的麦克风，说完后点发送。','點鍵盤上的咪高峰，講完點傳送。','Dictate using your keyboard, then tap Send.');
 input.focus();input.scrollIntoView({block:'center'});
}
function suspendCall(msg,alternatives=false){
 const c=phone;
 if(c?.kind==='call'){
  c.failed=true;c.paused=true;c.phase='paused';
  releaseMic();stopSpeaking();dropCapture(c);
 }else stopCall();
 micNotice(msg,alternatives);
}
function micFailure(c,reason){
 const draft=c?.kind==='draft';
 if(c!==(draft?listening:phone))return;
 const browser=isWeChat?tr('点微信右上角「···」，选择在浏览器打开。','點微信右上角「···」，選擇在瀏覽器開啟。','Use the WeChat ··· menu to open this page in a browser.'):'';
 const messages={
  permission:tr('麦克风访问被拒绝。请在设备或浏览器设置中允许录音，再点重试。','咪高峰存取被拒絕。請允許錄音後重試。','Allow microphone access in your device or site settings and retry.'),
  device:tr('未找到麦克风，请连接后重试。','找不到咪高峰，請連接後重試。','Connect a microphone and retry.'),
  occupied:tr('麦克风启动失败，请结束其他录音或通话再试。','未能啟動咪高峰，請結束其他錄音或通話後重試。','Microphone unavailable. Close other recordings or calls and retry.'),
  silent:tr('没有听清，请靠近麦克风再试。','聽唔清，請靠近咪高峰再試。','I missed that. Try speaking closer to the microphone.'),
  busy:tr('语音识别繁忙，请稍后重试。','語音辨識繁忙，請稍後重試。','Transcription is busy. Please retry shortly.'),
  network:tr('转写连接中断，这句话没有发送。','轉寫連線中斷，這句話未有傳送。','Transcription failed. This turn was not sent.'),
  waiting:tr('麦克风没有响应。请确认录音授权后重试。','咪高峰沒有回應，請確認錄音授權後重試。','Microphone not responding. Check permissions and retry.'),
  unsupported:tr('当前窗口没有可用的语音输入。','目前視窗沒有可用的語音輸入。','No voice input available in this browser.')
 };
 const help=['permission','waiting','unsupported','occupied','device'].includes(reason);
 const msg=(messages[reason]||messages.unsupported)+(help?browser:'');
 if(draft){
  stopDictation();
  showToast(msg+tr('也可用键盘听写。','亦可用鍵盤聽寫。',' You can also dictate with your keyboard.'));
  byId('chatInput').focus();return;
 }
 suspendCall(msg,true);
}
function talkAction(){
 if(!phone){beginVoice('call');return}
 if(phone.paused){phone.failed=false;pauseCall();return}
 if(playingLine){stopSpeaking();listenNext(0);return}
 phone.mic?.stop();
}
function dropCapture(c){
 if(c.stream)for(const track of c.stream.getTracks()){track.onended=null;track.stop()}
 c.stream=null;
 if(c.ctx)c.ctx.close().catch(()=>{});
 c.ctx=null;
}
function closeVoiceSession(c){
 cancelVoiceClip();
 if(c){
  clearInterval(c.clock);dropCapture(c);
  const modal=byId('coachCall');
  if(c.kind==='call'){
   byId('composerButtons').append(byId('micCoach'));
   byId('composerVoice').append(byId('micHelp'));
  }
  if(modal.open||modal.hasAttribute('open')){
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
 byId('voicePrefs').open=false;
 const c=phone={id:activeDossierId,kind,pointer,mic:null,empty:0,paused:false,phase:'connecting',captions:true};
 if(kind==='call'){
  const modal=byId('coachCall');
  byId('endPractice').before(byId('micCoach'));
  byId('callHelp').append(byId('micHelp'));
  modal.append(byId('studio'));
  try{modal.showModal()}catch{modal.setAttribute('open','')}
  c.duration=0;c.tick=performance.now();
  const update=()=>{
   const now=performance.now();
   if(c.connected&&!c.paused)c.duration+=now-c.tick;
   c.tick=now;
   const sec=Math.floor(c.duration/1000);
   text('callClock',String(Math.floor(sec/60)).padStart(2,'0')+':'+String(sec%60).padStart(2,'0'));
  };
  update();c.clock=setInterval(update,1000);
 }
 startMic(c);
}
function stillListening(c,rec){
 if(c.mic!==rec||c.paused||c.id!==activeDossierId||document.hidden)return false;
 if(c.kind==='draft')return c===listening&&byId('view-advisor').classList.contains('show');
 return c===phone&&inPractice();
}
function showCapture(c){
 if(c.kind==='draft')paintDictation();else repaintVoice();
}
function deliverSpeech(c,word){
 if(c.kind==='draft'){
  if(!word){micFailure(c,'silent');return}
  stopDictation();
  const input=byId('chatInput');
  input.value+=[input.value&&!/\s$/.test(input.value)?' ':'',word].join('');
  input.dispatchEvent(new Event('input',{bubbles:true}));
  input.scrollTop=input.scrollHeight;
  return;
 }
 if(!word){
  if(c.kind==='hold'){micFailure(c,'silent');return}
  releaseMic();
  if(++c.empty>=3){
   c.empty=0;micFailure(c,'silent');
  }else listenNext(250);
  return;
 }
 c.empty=0;releaseMic();sendCoachTurn(word);
}
function startMic(c){
 if(c.kind==='hold'&&!c.pointer)return;
 if(!inPractice()||c!==phone||c.id!==activeDossierId||c.paused||c.mic||playingLine||activePractice().coachBusy||activePractice().reviewBusy)return;
 c.pcm=usesPCM();c.phase='connecting';c.heard=false;repaintVoice();
 if(c.pcm)startPCM(c);
 else if(Recognition)startNativeMic(c);
 else micFailure(c,'unsupported');
}
// Share end-of-turn rules between on-device recognition and the site decoder.
// A speech recognizer's "final" only ends a phrase, not necessarily the user's turn.
function turnPause(c,word,seconds){
 const t=word.trim().replace(/[。！？.!?\s]+$/u,'');
 const draft=c.kind==='draft';
 if(/(?:然后|然後|因为|因為|但是|还有|還有|所以|如果|比如|这个|這個|月薪|工资|工資|工作了|公司说|公司說|我想|就是|呃|嗯|[，,、：:]|\b(?:and|but|because|my|the|if|uh|um|so|salary is))$/i.test(t))return draft?3.2:2.65;
 if(/^(好的?|可以|是的|没有|沒有|不是|对|對|明白|继续|繼續|yes|no|okay|thanks)$/i.test(t))return draft?1.25:.85;
 return (draft?1.9:1.38)+(seconds<.85?.4:0)+Math.min(.6,(c.pauses||0)*.2);
}
function previewSpeech(c,words){
 c.preview=words;
 if(c.kind==='draft'){
  const el=byId('draftPreview');
  el.textContent=words;el.hidden=!words;el.scrollTop=el.scrollHeight;
 }else{
  text('liveWords',words);byId('liveWords').hidden=!words||c.kind==='call'&&!c.captions;
 }
}
function startNativeMic(c){
 const hold=c.kind==='hold';
 let speech,timer,quiet,word='',released=false,started=0,ended=false;
 try{speech=new Recognition()}catch{micFailure(c,'unsupported');return}
 const rec=c.mic={
  abort(){clearTimeout(timer);clearTimeout(quiet);speech.abort()},
  stop(){
   if(released)return;
   released=true;clearTimeout(timer);clearTimeout(quiet);
   c.phase='decoding';showCapture(c);
   if(ended){finish();return}
   timer=setTimeout(finish,650);
   try{speech.stop()}catch{finish()}
  }
 };
 const owns=()=>stillListening(c,rec);
 function finish(){if(owns())deliverSpeech(c,word)}
 speech.lang=currentLang==='en'?'en-US':currentLang;
 speech.interimResults=true;speech.continuous=true;
 speech.onstart=()=>{
  if(!owns()||released)return;
  clearTimeout(timer);c.phase='listening';c.connected=true;started=performance.now();showCapture(c);
  timer=setTimeout(()=>{if(owns()){if(hold)cancelHold();else rec.stop()}},45000);
 };
 speech.onresult=e=>{
  if(!owns())return;
  const all=Array.from(e.results);
  word=all.map(r=>r[0].transcript.trim()).join(currentLang==='en'?' ':'').trim();
  c.heard=!!word;previewSpeech(c,word);
  clearTimeout(quiet);
  if(released){if(all.at(-1)?.isFinal)finish();return}
  if(!hold&&word&&all.at(-1)?.isFinal){
   quiet=setTimeout(()=>{if(owns())finish()},1000*turnPause(c,word,(performance.now()-started)/1000));
  }
 };
 speech.onerror=e=>{
  if(!owns())return;
  if(e.error==='no-speech'&&!hold){finish();return}
  micFailure(c,({'not-allowed':'permission','audio-capture':'device','network':'network','service-not-allowed':'unsupported'})[e.error]||'unsupported');
 };
 speech.onend=()=>{
  if(!owns())return;
  ended=true;
  if(hold&&!released){
   clearTimeout(timer);timer=setTimeout(()=>{if(owns())cancelHold()},30000);
   if(!word)micFailure(c,'silent');
  }else finish();
 };
 timer=setTimeout(()=>{if(owns())micFailure(c,'unsupported')},9000);
 try{speech.start()}catch{micFailure(c,'unsupported')}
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
 let input,node,gain,watchdog,waiting,done=false,frames=0,voiced=0,quiet=0,floor=.002,zero=0;
 const chunks=[];
 const rec=c.mic={stop:finish,abort(){done=true;controller.abort();detach()}};
 const owns=()=>stillListening(c,rec);
 function detach(){
  clearTimeout(watchdog);clearTimeout(waiting);c.slow=false;
  if(node)node.onaudioprocess=null;
  for(const part of [input,node,gain])part?.disconnect();
  if(c.stream)for(const track of c.stream.getAudioTracks())track.enabled=false;
  if(c.kind==='draft'){dropCapture(c);return}
  byId('studio').style.removeProperty('--level');
 }
 function deadline(ms,cause){
  clearTimeout(watchdog);
  watchdog=setTimeout(()=>{if(owns())micFailure(c,cause)},ms);
 }
 // Decode phrase boundaries while listening for a continuation. Only one request
 // can be in flight. Hold-to-talk never uploads anything before release.
 let inflight=false,segmentVoice=0,started=false,elapsed=0,parts=0,transcript='';
 c.preview='';c.pauses=0;
 function settle(){
  if(!owns()||inflight)return;
  if(done){
   if(segmentVoice>=.10&&frames>=3200){decodePart();return}
   deliverSpeech(c,transcript);return;
  }
  if(!hold&&started&&quiet>=turnPause(c,transcript,voiced)&&segmentVoice<.10)finish();
 }
 function finish(){
  if(!owns()||done)return;
  done=true;detach();
  if(!started||voiced<.12){deliverSpeech(c,'');return}
  c.phase='decoding';showCapture(c);
  deadline(28000,'network');
  waiting=setTimeout(()=>{if(owns()){c.slow=true;showCapture(c)}},3600);
  settle();
 }
 async function decodePart(){
  if(inflight||!owns())return;
  const size=Math.min(frames,Math.max(3200,frames-Math.floor(Math.max(0,quiet-.14)*16000)));
  // A user may speak as soon as the mic opens. Give the Mandarin streaming
  // decoder its normal 400 ms lead-in even if the first block starts mid-word.
  // Fill only missing context with silence. Don't wait or drop speech to fit.
  const headroom=currentLang==='zh-CN'&&!parts?Math.min(6400,720000-size):0;
  const buffer=new Int16Array(size+headroom),raw=buffer.subarray(headroom);
  let offset=0;
  for(const chunk of chunks){
   const take=Math.min(chunk.length,size-offset);
   raw.set(chunk.subarray(0,take),offset);offset+=take;
   if(offset===size)break;
  }
  chunks.length=0;frames=0;segmentVoice=0;inflight=true;parts++;
  try{
   const onset=raw.subarray(0,headroom).findIndex(sample=>Math.abs(sample)>400);
   const words=await transcribeCoachPCM(onset<0?raw:buffer.subarray(onset),controller.signal);
   if(!owns())return;
   // A missing clause could reverse the meaning. Never auto-send a partial turn.
   if(!words){micFailure(c,'silent');return}
   transcript+=[transcript&&currentLang==='en'?' ':'',words].join('');
   previewSpeech(c,transcript);
   inflight=false;settle();
  }catch(err){if(owns())micFailure(c,err.message==='busy'?'busy':'network')}
 }
 function capture(event){
  if(!owns()||done)return;
  if(c.phase!=='listening'){
   c.phase='listening';c.connected=true;showCapture(c);
   deadline(hold?47000:c.kind==='draft'?12000:90000,'silent');
  }
  const samples=event.inputBuffer.getChannelData(0),rate=event.inputBuffer.sampleRate;
  const dt=samples.length/rate;
  let energy=0;
  for(const v of samples)energy+=v*v;
  const rms=Math.sqrt(energy/samples.length);
  zero=rms===0?zero+dt:0;
  if(!started&&zero>5){micFailure(c,'silent');return}
  if(c.kind!=='draft')byId('studio').style.setProperty('--level',String(Math.min(1,rms*17)));
  // Hysteresis keeps softer syllables after a louder onset. The pre-roll covers
  // the consonant before that onset without buffering entire idle intervals.
  const speech=rms>Math.max(started&&quiet<.16?.0045:.006,floor*(started?2.2:3));
  if(!speech)floor=.94*floor+.06*Math.min(rms,.012);
  const chunk=pcmBlock(samples,rate);
  if(started||hold)elapsed+=dt;
  if(frames+chunk.length>720000||elapsed>=45){
   if(hold){cancelHold(tr('按住说话限 45 秒，这次没有发送。','按住講話限 45 秒，未有傳送。','Hold for up to 45 seconds. Nothing was sent.'));return}
   finish();return;
  }
  chunks.push(chunk);frames+=chunk.length;
  if(speech){
   if(started&&quiet>.65)c.pauses++;
   voiced+=dt;segmentVoice+=dt;quiet=0;
  }else quiet+=dt;
  if(!started&&voiced>=.12){
   started=true;c.heard=true;if(!hold)deadline(48000,'silent');
   showCapture(c);
  }
  if(!started&&quiet>.24)voiced=segmentVoice=0;
  if(hold)return;
  if(!started||segmentVoice===0){
   while(frames>6400&&chunks.length>1)frames-=chunks.shift().length;
  }
  if(!started)return;
  if(!inflight&&segmentVoice>=.10&&frames>=3200&&
     (quiet>=turnPause(c,transcript,voiced)||
      (parts<6&&quiet>=(segmentVoice<.5?.55:parts?.46:.32))))decodePart();
  settle();
 }
 deadline(18000,'waiting');
 try{
  const Context=coachContext(),ctx=c.ctx||(c.ctx=new Context());
  // Both calls start synchronously in a tap/press, as required by mobile WebKit.
  const ready=Promise.resolve(ctx.resume()).catch(()=>{if(owns())micFailure(c,'waiting')});
  if(!c.stream){
   const stream=await requestCoachAudio();
   if(!owns()){stream.getTracks().forEach(t=>t.stop());return}
   c.stream=stream;
   for(const track of stream.getAudioTracks())track.onended=()=>{if(c.stream===stream)micFailure(c,'permission')};
  }
  // Acquiring an iOS audio session can interrupt the context we just resumed.
  if(ctx.state==='interrupted'||ctx.state==='suspended')await ctx.resume();
  await ready;
  if(!owns())return;
  for(const track of c.stream.getAudioTracks())track.enabled=true;
  input=ctx.createMediaStreamSource(c.stream);
  node=ctx.createScriptProcessor(1024,1,1);gain=ctx.createGain();gain.gain.value=0;
  node.onaudioprocess=capture;
  input.connect(node);node.connect(gain);gain.connect(ctx.destination);
  deadline(6500,'waiting');
 }catch(err){if(owns())micFailure(c,micReason(err))}
}
function cancelHold(msg){
 stopCall();
 micNotice(msg||tr('已取消，没有发送。','已取消，沒有傳送。','Cancelled. Nothing sent.'));
}
// Reuse the same bounded, same-origin PCM endpoint for a recording the user
// selects when a webview has no live microphone. Only text reaches the draft.
async function transcribeCoachPCM(raw,signal){
 const r=await fetch('/api/v3/worker/coach/transcribe',{
  method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',signal,
  headers:{'Content-Type':'application/octet-stream','X-Baylabor-Voice':'pcm16','X-Baylabor-Language':currentLang},body:raw
 });
 if(!r.ok)throw new Error(r.status===429?'busy':'network');
 const result=await r.json();
 return typeof result.text==='string'?result.text.trim():'';
}
let pendingVoiceClip=null;
function cancelVoiceClip(){
 const job=pendingVoiceClip;pendingVoiceClip=null;
 if(job)job.abort();
}
async function importVoiceClip(file){
 if(!file||!inPractice())return;
 const Context=coachContext(),input=byId('coachInput');
 const invalid=tr('请选择设备能播放的普通话录音，限 45 秒、5 MB。','請選擇裝置能播放的粵語錄音，限 45 秒、5 MB。','Choose a playable English recording up to 45 seconds and 5 MB.');
 if(!Context||!file.size||file.size>5*1024*1024||!(/\.(aac|m4a|mp3|wav|ogg|opus|webm)$/i.test(file.name)||file.type.startsWith('audio/'))){
  micNotice(invalid,true);return;
 }
 stopVoice();
 const job=pendingVoiceClip=new AbortController(),epoch=voiceEpoch,id=activeDossierId;
 const owns=()=>pendingVoiceClip===job&&epoch===voiceEpoch&&id===activeDossierId&&inPractice();
 const timeout=setTimeout(()=>job.abort(),30000);
 let ctx,reading=true;
 try{
  micNotice(tr('正在读取录音…','正在讀取錄音…','Reading audio…'));
  ctx=new Context();
  const audio=await ctx.decodeAudioData(await file.arrayBuffer());
  if(!owns())return;
  if(!Number.isFinite(audio.duration)||audio.duration<.2||audio.duration>45){micNotice(invalid,true);return}
  const raw=pcmBlock(audio.getChannelData(0),audio.sampleRate);
  if(job.signal.aborted)throw new Error('timeout');
  reading=false;micNotice(tr('正在转写录音，完成后请核对文字。','正在轉寫錄音，完成後請核對文字。','Transcribing your recording for review…'));
  const words=await transcribeCoachPCM(raw,job.signal);
  if(!owns())return;
  if(!words){micNotice(tr('没有听清，请换一段录音。','未能辨識，請換一段錄音。','Could not hear speech. Try another clip.'),true);return}
  const draft=[input.value,words].filter(Boolean).join('\n');
  if(draft.length>input.maxLength){micNotice(tr('请先缩短草稿。','請先縮短草稿。','Shorten your draft first.'),true);return}
  input.value=draft;input.dispatchEvent(new Event('input',{bubbles:true}));
  micNotice(tr('已转为文字。请核对后点发送。','已轉為文字。請核對後點傳送。','Review the transcript before sending.'));
  input.scrollIntoView({block:'center'});
 }catch(err){
  if(owns())micNotice(reading?invalid:tr('转写未完成，请稍后重试。','轉寫未完成，請稍後重試。','Transcription failed. Try again shortly.'),true);
 }finally{
  clearTimeout(timeout);if(ctx)ctx.close().catch(()=>{});
  if(job===pendingVoiceClip)pendingVoiceClip=null;
 }
}
async function copyCoachLink(){
 const link=new URL('/#coach',location.origin).href;
 const modal=phone;
 try{
  await navigator.clipboard.writeText(link);
  if(phone===modal)text('voiceLink',tr('链接已复制','已複製連結','Link copied'));
 }catch{
  if(phone===modal)text('micMessage',tr('长按复制到浏览器打开 ','長按複製到瀏覽器開啟 ','Copy and open in your browser ')+link);
 }
}
function initMicControls(){
 recognitionSelect().onchange=()=>{
  if(phone?.kind==='hold')cancelHold();
  if(phone?.kind==='call'&&!phone.paused)pauseCall();
  updateRecognitionChoice();
 };
 byId('voiceLink').onclick=copyCoachLink;
 byId('pickVoiceClip').onclick=()=>byId('voiceClip').click();
 byId('voiceClip').onchange=e=>{
  const file=e.target.files[0];e.target.value='';importVoiceClip(file);
 };
 const hold=byId('holdCoach'),modal=byId('coachCall');
 modal.oncancel=e=>{e.preventDefault();stopCall()};
 byId('captionToggle').onclick=()=>{if(phone){phone.captions=!phone.captions;repaintVoice()}};
 hold.oncontextmenu=e=>e.preventDefault();
 hold.onpointerdown=e=>{
  if(e.isPrimary===false||e.button!==0||phone||hold.disabled)return;
  e.preventDefault();
  // Some embedded browsers expose pointer events without explicit capture.
  try{hold.setPointerCapture?.(e.pointerId)}catch{}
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
 const finishHold=e=>{if(matches(e)){hold.onpointermove(e);release()}};
 const abortHold=e=>{if(matches(e))cancelHold()};
 document.addEventListener('pointerup',finishHold,true);
 document.addEventListener('pointercancel',abortHold,true);
 hold.onlostpointercapture=abortHold;
 if(!window.PointerEvent){
  hold.addEventListener('touchstart',e=>{
   if(e.touches.length!==1||phone||hold.disabled)return;
   e.preventDefault();beginVoice('hold',{id:'touch',y:e.touches[0].clientY});
  },{passive:false});
  const touch=e=>({pointerId:'touch',clientY:e.changedTouches[0]?.clientY});
  hold.addEventListener('touchmove',e=>hold.onpointermove(touch(e)));
  hold.addEventListener('touchend',e=>finishHold(touch(e)));
  hold.addEventListener('touchcancel',()=>abortHold({pointerId:'touch'}));
 }
 hold.onkeydown=e=>{
  if(e.key===' '||e.key==='Enter'){e.preventDefault();if(!e.repeat&&!phone)beginVoice('hold',{id:'key'})}
 };
 hold.onkeyup=e=>{if((e.key===' '||e.key==='Enter')&&phone?.pointer?.id==='key')release()};
 hold.onblur=()=>{if(phone?.pointer?.id==='key')cancelHold()};
}
