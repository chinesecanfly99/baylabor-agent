// Sharing is deliberately limited to two public routes. Never copy the current case URL.
const isWeChat=/MicroMessenger/i.test(navigator.userAgent);
const isAppleMobile=/iPad|iPhone|iPod/.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
const onEdgeSite=document.body.hasAttribute('data-edge');
let pendingInstall=null, pendingSession=null, lastReady=0, connectFailed=false;
function publicURL(guide=false){return location.origin+(guide?'/guides':'/')}
function mobileTexts(){
 const title=tr('分享与安装','分享與安裝','Share & install');
 const menu=byId('quickMenu');
 menu.title=title;menu.setAttribute('aria-label',title);
 text('shareTitle',title);
 text('coverLead',tr('工资、合同、离职','薪金、合約、離職','Pay, contracts & leaving'));
 text('coverCall',tr('小湾帮你理清下一步','小灣陪你諗下一步','Plan your next step with Bay'));
 text('installIntro',tr('把工合通放到手机桌面','將工合通加入主畫面','Add Bay to your home screen'));
 text('shareSafety',tr('只分享公开入口，不包含你的对话、文件或核算结果。','只分享公開連結，不會包含你的對話、文件或核對結果。','Only a public link is shared. Your messages, files and results stay private.'));
 text('copyPublic',tr('复制链接','複製連結','Copy link'));
 text('nativeShare',tr('分享','分享','Share'));
 byId('nativeShare').hidden=!navigator.share||isWeChat;
 text('installNow',tr('安装到桌面','加入主畫面','Install app'));
 const installed=window.matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;
 byId('installNow').hidden=installed||!pendingInstall||isWeChat;
 const instructions= installed?
 tr('你正在使用桌面版工合通。','你正在使用主畫面版工合通。','Already running as an app.'):
 isWeChat?tr('在微信右上角点「···」，选择用浏览器打开。再从浏览器的分享或菜单中选择添加到主屏幕。','點選微信右上角「···」，選擇以瀏覽器開啟，再從分享或選單加入主畫面。','In WeChat, tap ··· and open in your browser. Use the browser menu or Share to add to your home screen.'):
 isAppleMobile?tr('在 Safari 打开，点分享，再选择「添加到主屏幕」。','在 Safari 開啟，點分享，再選「加入主畫面」。','In Safari, tap Share, then Add to Home Screen.'):
 tr('打开浏览器菜单，选择「安装应用」或「添加到主屏幕」。可用选项取决于浏览器。','開啟瀏覽器選單，選擇安裝應用程式或加入主畫面。選項視乎瀏覽器。','In your browser menu, choose Install App or Add to Home Screen where available.');
 text('installNote',instructions);
 text('wechatNote',tr('微信内可点右上角「···」分享。建议复制下方链接，避免分享其他页面。','在微信內可點右上角「···」分享。建議複製下方連結。','You can use ··· in WeChat. Copy the link below to share the intended page.'));
 byId('wechatNote').hidden=!isWeChat;
 text('closeShare',tr('完成','完成','Done'));
 text('openOriginal',tr('打开备用入口 ↗','開啟備用連結 ↗','Open backup site ↗'));
 byId('openOriginal').hidden=!onEdgeSite;
 text('coldNote',connectFailed?
  tr('暂时未能连接，稍后提交会再次尝试。','暫時未能連接，稍後提交會再試。','Could not connect. Submit again to retry.'):
  tr('正在连接核查服务，可以先写下问题。','正在連接核對服務，可以先寫低問題。','Connecting to the service. Start typing while it warms up.'));
 text('networkNote',tr('当前未联网。请保留本页，联网后再提交。','目前未連線。請保留此頁，連線後再提交。','Offline. Keep this page open and submit when reconnected.'));
}
function openShare(guide=false){
 mobileTexts();
 text('publicTitle',guide?tr('职场论坛','職場論壇','Workplace community'):tr('工合通 · 劳动权益顾问','工合通 · 勞工權益顧問','BayLabor Agent'));
 byId('publicURL').value=publicURL(guide);
 const dialog=byId('publicDialog');
 if(typeof dialog.showModal==='function')dialog.showModal();else dialog.setAttribute('open','');
}
function closeShare(){
 const sheet=byId('publicDialog');
 if(sheet.close)sheet.close();else sheet.removeAttribute('open');
}
async function sharePublic(native){
 const url=byId('publicURL').value;
 if(![publicURL(),publicURL(true)].includes(url))return;
 try{
  if(native){await navigator.share({title:byId('publicTitle').textContent,url})}
  else{await navigator.clipboard.writeText(url);text('copyPublic',tr('已复制 ✓','已複製 ✓','Copied ✓'))}
  if(url===publicURL(true))countPublic('share');
 }catch(e){
  if(e.name==='AbortError')return;
  const field=byId('publicURL');field.focus();field.select();field.setSelectionRange(0,url.length);
  text('copyPublic',tr('长按网址复制','長按網址複製','Hold to copy'));
 }
}
function refreshNetwork(){
 byId('networkNote').hidden=navigator.onLine;
 if(!navigator.onLine){lastReady=0;byId('connectNotice').hidden=true}
 else if(onEdgeSite)connectWorker().catch(()=>{});
}
async function connectWorker(){
 if(!onEdgeSite||Date.now()-lastReady<8*60*1000)return;
 if(pendingSession)return pendingSession;
 pendingSession=(async()=>{
  connectFailed=false;mobileTexts();
  const show=setTimeout(()=>{byId('connectNotice').hidden=!navigator.onLine},1200);
  try{
   // The origin can wake more slowly than one proxy request. Only retry this read, never a submission.
   for(let attempt=0;attempt<3;attempt++){
    const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),24500);
    try{
     const r=await fetch('/api/v3/worker/session',{cache:'no-store',signal:ctrl.signal});
     if(!r.ok)throw Error('unavailable');
     const meta=await r.json();
     if(meta.ready!==true)throw Error('unavailable');
     personalAI.site(meta.model===true);
     lastReady=Date.now();
     edgeAuth=meta.auth===true;refreshSidebar();
     refreshExperience(localDossiers[activeDossierId]);
     byId('connectNotice').hidden=true;
     return;
    }catch{
     if(!navigator.onLine||attempt===2)break;
     await new Promise(done=>setTimeout(done,800*(attempt+1)));
    }finally{clearTimeout(timer)}
   }
   connectFailed=true;mobileTexts();
   byId('connectNotice').hidden=!navigator.onLine;
   throw Error('unavailable');
  }finally{clearTimeout(show);pendingSession=null}
 })();
 return pendingSession;
}
async function workerFetch(url,options={}){
 const unavailable=()=>new Response(JSON.stringify({detail:tr('未能连接服务，请检查网络再试。','未能連接服務，請檢查網絡後重試。','Connection unavailable. Please try again.')}),{status:503,headers:{'Content-Type':'application/json'}});
 if(!navigator.onLine)return unavailable();
 try{
  const r=await personalAI.request(url,options);
  if(r.status===409)window.dispatchEvent(new Event("bay-session-changed"));
  if(r.status>=502){lastReady=0;return unavailable()}
  return r;
 }catch{if(!options.signal?.aborted)lastReady=0;return unavailable()}
}
// Cap the whole operation, including a shared session wake-up and response parsing.
// A timed-out request must not post later or be retried automatically.
async function workerResult(path,options,ms,ctrl=new AbortController()){
 let timer;
 const deadline=new Promise((_,reject)=>{
  timer=setTimeout(()=>{ctrl.abort();reject(new Error('timeout'))},ms);
 });
 const load=async()=>{
  const response=await workerFetch('/api/v3/worker/'+path,{...options,signal:ctrl.signal});
  const data=await response.json();
  if(!response.ok)throw new Error(data.detail||'unavailable');
  return data;
 };
 try{return await Promise.race([load(),deadline])}finally{clearTimeout(timer)}
}
function startMobile(){
 const forumLang=new URLSearchParams(location.search).get('lang');
 if(['zh-CN','zh-HK','en'].includes(forumLang)&&forumLang!==currentLang)applyUiLang(forumLang,true);
 document.body.classList.toggle('in-wechat',isWeChat);
 byId('quickMenu').onclick=()=>{setDrawer(false);openShare(byId('view-knowledge').classList.contains('show'))};
 byId('publicDialog').addEventListener('click',e=>{if(e.target===byId('publicDialog'))closeShare()});
 byId('installNow').onclick=async()=>{
  if(!pendingInstall)return;
  const prompt=pendingInstall;pendingInstall=null;
  try{await prompt.prompt();await prompt.userChoice}finally{mobileTexts()}
 };
 window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();pendingInstall=e;mobileTexts()});
 window.addEventListener('appinstalled',()=>{pendingInstall=null;closeShare();showToast(tr('已添加到桌面','已加入主畫面','App installed'))});
 window.addEventListener('online',refreshNetwork);
 window.addEventListener('offline',refreshNetwork);
 if('serviceWorker' in navigator&&window.isSecureContext){
  navigator.serviceWorker.register('/sw.js',{scope:'/',updateViaCache:'none'}).catch(()=>{});
 }
 if(/^#bay-draft-[0-9a-f-]{36}$/.test(location.hash)&&window.BroadcastChannel){
  const channel=new BroadcastChannel(location.hash.slice(1));
  history.replaceState(null,'',location.pathname+location.search);
  const timer=setTimeout(()=>channel.close(),20000);
  channel.onmessage=e=>{
   clearTimeout(timer);channel.close();
   const text=e.data?.text,input=byId('chatInput');
   if(typeof text!=='string'||text.length>1200||!text.trim()||input.value||activePractice()?.busy)return;
   startChat();input.value=text;input.dispatchEvent(new Event('input',{bubbles:true}));
   showToast(tr('已放入私密草稿，请核对工作地和内容后再发送。','已放入私人草稿，請核對工作地和內容再傳送。','Draft ready. Check your work region and text before sending.'));
  };
  channel.postMessage('ready');
 }
 if(location.hash==='#contract')switchTab('paycheck');
 if(location.hash==='#verify'){switchTab('paycheck');openCross()}
 if(location.hash==='#paycheck')openPayRecords();
 if(location.hash==='#coach'){switchTab('tools');selectStudio(false)}
 if(location.hash==='#offer')openJobs('offer');
 if(location.hash==='#resume')openJobs('resume');
 if(location.hash==='#reminders')openReminders();
 if(location.hash==='#privacy')openSettingsPage('privacy');
 if(location.hash==='#model')openSettingsPage('model');
 mobileTexts();refreshNetwork();
}

// First show verified results. Only replace them once a complete second report has been checked.
async function readReports(response,update){
 if(!response.headers.get('content-type')?.includes('ndjson')){update(await response.json());return}
 if(!response.body?.getReader||!window.TextDecoder){
  for(const line of (await response.text()).trim().split('\n'))if(line.trim())update(JSON.parse(line));
  return;
 }
 const reader=response.body.getReader(),decoder=new TextDecoder();
 let rest='';
 for(;;){
  const {value,done}=await reader.read();
  const lines=(rest+decoder.decode(value,{stream:!done})).split('\n');
  rest=lines.pop();
  for(const line of lines)if(line.trim())update(JSON.parse(line));
  if(done)break;
 }
 if(rest.trim())update(JSON.parse(rest));
}
