// The public HTML is identical for all visitors. Never select an account from a URL or client ID.
const accountUI=(()=>{
 const form=byId('otpForm'), options=byId('signInOptions'), region=byId('otpRegion');
 const phone=byId('otpNumber'),code=byId('otpCode'),submit=byId('otpSubmit');
 const messenger=typeof BroadcastChannel==='function'?new BroadcastChannel('baylabor.account'):null;
 const hint=()=>document.cookie.split(';').some(x=>x.trim()==='bl_signed=1');
 const names=()=>({
  phone:tr('手机短信验证码','手機短訊驗證碼','SMS code'),
  whatsapp:tr('WhatsApp 验证码','WhatsApp 驗證碼','WhatsApp code'),
  wechat:tr('微信扫码登录','微信掃碼登入','Sign in with WeChat QR'),
  google:tr('使用 Google 登录','使用 Google 登入','Sign in with Google')
 });
 let available=null,selected=null,sent=false,epoch=0,requesting=false,fail=false;
 const notice=s=>text('loginStatus',s);
 const failed=()=>tr('暂时无法验证，请稍后再试。','暫時無法驗證，請稍後再試。','Verification unavailable. Try again later.');
 const refresh=()=>location.replace('/?lang='+currentLang);
 async function api(path,options={}){
  const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),18000);
  try{
   const r=await fetch('/account/'+path,{cache:'no-store',credentials:'same-origin',redirect:'error',signal:ctrl.signal,...options});
   if(!r.ok)throw Object.assign(Error(),{status:r.status});
   return r.status===204?{}:await r.json();
  }finally{clearTimeout(timer)}
 }
 async function status(){
  const data=await api('status');
  if(!Array.isArray(data.methods)||!(/^(guest|[a-f0-9]{16})$/).test(data.space))throw Error();
  available=data.methods.filter(m=>Object.hasOwn(names(),m.id));
  edgeAuth=!!available.length;
  return data.space;
 }
 function reset(){
  ++epoch;selected=null;sent=requesting=false;
  form.reset();phone.value=code.value='';form.hidden=true;submit.disabled=false;
  options.hidden=false;notice('');
 }
 function action(label,run,id){
  const b=document.createElement('button');
  b.type='button';b.textContent=label;b.dataset.login=id;
  b.onclick=run;options.append(b);
 }
 function paint(){
  const signed=spaceTag!=='guest';
  if(signed){
   text('loginInfo',tr('访客和账号的记录分开。保留的对话只在此浏览器可用，退出后仍保留本机副本。','訪客和帳戶紀錄分開。已儲存的對話只在此瀏覽器可用，登出後仍保留本機副本。','Guest and account histories are separate. Saved chats stay in this browser after sign-out.'));
  }else if(selected){
   text('loginInfo',names()[selected.id]);
   return;
  }else if(fail){
   text('loginInfo',tr('暂时无法获取登录方式，可以先以访客使用。','暫時無法取得登入方式，可以先以訪客使用。','Cannot load sign-in options. You can continue as a guest.'));
  }else if(!available){
   text('loginInfo',tr('正在获取登录方式…','正在取得登入方式…','Loading sign-in options…'));
  }else if(!available.length){
   text('loginInfo',tr('暂未开放账号登录。访客可直接咨询、核对合同和练习谈判。需要回看时，可在对话列表中选择保留本机文字。','暫未開放帳戶登入。訪客可直接諮詢、核對合約和練習談判。如需重溫，可在對話列表保留本機文字。','Sign-in is unavailable. Guests can ask questions, check contracts and practise negotiations. You can keep individual chats on this device.'));
  }else{
   text('loginInfo',tr('登录会重新加载页面。请先保存需要的对话，访客记录不会自动转入账号。','登入會重新載入網頁。請先儲存需要的對話，訪客紀錄不會自動轉入帳戶。','Signing in reloads the page. Save any chats you need first. Guest records stay separate.'));
  }
  options.replaceChildren();
  if(signed)action(tr('退出登录','登出','Sign out'),logout,'logout');
  else if(fail)action(tr('重试','重試','Retry'),show,'retry');
  else for(const m of available||[])action(names()[m.id],()=>{
   if(m.kind==='otp')choose(m);
   else location.assign('/account/start/'+m.id+'?lang='+currentLang);
  },m.id);
 }
 async function show(){
  reset();fail=false;
  const run=epoch;
  if(spaceTag==='guest'&&!edgeAuth&&document.body.dataset.auth!=='1'&&(!onEdgeSite||lastReady)){
   available=[];paint();return;
  }
  paint();
  try{
   const actual=await status();
   if(epoch!==run)return;
   if(actual!==spaceTag){refresh();return}
  }catch{if(epoch!==run)return;fail=true}
  paint();
 }
 function choose(m){
  selected=m;sent=false;
  options.hidden=true;form.hidden=false;
  region.replaceChildren(...m.regions.map(n=>new Option(n,n)));
  region.setAttribute('aria-label',tr('区号','區號','Calling code'));
  text('numberLabel',tr('手机号码','手機號碼','Phone number'));
  text('codeLabel',tr('验证码','驗證碼','Verification code'));
  text('otpBack',tr('其他登录方式','其他登入方式','Other sign-in options'));
  text('otpInfo',tr('点击发送后，号码将交给 Twilio Verify 发送验证码。相同号码的短信和 WhatsApp 验证对应同一账号。','點擊傳送後，號碼會交給 Twilio Verify 傳送驗證碼。相同號碼的短訊及 WhatsApp 驗證對應同一帳戶。','Sending shares your number with Twilio Verify. SMS and WhatsApp for the same number use one account.'));
  step(false);paint();phone.focus();
 }
 function step(checking){
  sent=checking;
  byId('otpCodeRow').hidden=code.disabled=!sent;
  byId('otpNumberRow').hidden=phone.disabled=region.disabled=sent;
  text('otpSubmit',sent?tr('验证并登录','驗證並登入','Verify and sign in'):tr('发送验证码','傳送驗證碼','Send code'));
  notice('');
 }
 byId('otpBack').onclick=()=>{reset();paint()};
 form.onsubmit=async e=>{
  e.preventDefault();
  if(requesting||!selected)return;
  const run=epoch,number=region.value+phone.value.replace(/[\s-]/g,'');
  if(!sent&&!/^\+(852[456789]\d{7}|861\d{10})$/.test(number)){
   notice(tr('请检查区号和手机号码。','請檢查區號和手機號碼。','Check the calling code and number.'));return;
  }
  requesting=submit.disabled=true;
  notice(tr('正在处理…','處理中…','Working…'));
  try{
   const checking=sent;
   const data=await api(checking?'otp/check':'otp/send',{method:'POST',
    headers:{'Content-Type':'application/json','X-BayLabor-Login':'1'},
    body:JSON.stringify(checking?{code:code.value}:{method:selected.id,number})});
   if(!data.ok)throw Error();
   if(checking){code.value=phone.value='';location.replace('/?lang='+currentLang+'&signin=1');return}
   if(run!==epoch)return;
   phone.value='';step(true);
   text('otpInfo',tr('已向尾号 ','已向尾號 ','Code sent to •••• ')+number.slice(-4)+tr(' 发送验证码，5 分钟内有效。',' 傳送驗證碼，5 分鐘內有效。','. Valid for 5 minutes.'));
   code.focus();
  }catch(error){
   if(run!==epoch)return;
   code.value='';
   notice(error.status===429?tr('发送过于频繁，请稍后重试。','傳送太頻密，請稍後再試。','Too many requests. Try again later.'):
    sent&&[400,403].includes(error.status)?tr('验证码无效或已过期。请重试，或返回重新发送。','驗證碼無效或已過期，請重試或返回重新發送。','Code invalid or expired. Retry or go back to request a new code.'):failed());
  }finally{if(run===epoch)requesting=submit.disabled=false}
 };
 async function logout(){
  if(requesting)return;
  requesting=true;
  try{
   await api('logout',{method:'POST',headers:{'X-BayLabor-Signout':'1'}});
   personalAI.reset();messenger?.postMessage('changed');refresh();
  }catch{notice(tr('退出失败，请重试。','登出失敗，請重試。','Sign-out failed. Please retry.'))}
  finally{requesting=false}
 }
 async function start(launch){
  const params=new URLSearchParams(location.search);
  const signed=location.hash==='#signed-in'||params.get('signin')==='1',error=location.hash==='#signin-error';
  params.delete('signin');
  const lang=params.get('lang');
  if(['zh-CN','zh-HK','en'].includes(lang))currentLang=lang;
  if(signed||error)history.replaceState(null,'',location.pathname+(params.size?'?'+params:''));
  if(onEdgeSite&&(hint()||signed)){
   const wait=byId('sessionWait'),main=byId('mainSurface');
   main.hidden=true;main.inert=true;wait.hidden=false;
   text('sessionWaitText',tr('正在确认登录状态…','正在確認登入狀態…','Checking your session…'));
   try{
    spaceTag=await status();document.body.dataset.space=spaceTag;
   }catch{
    text('sessionWaitText',failed());text('sessionRetry',tr('重试','重試','Retry'));
    byId('sessionRetry').hidden=false;return;
   }
   main.hidden=false;main.inert=false;wait.hidden=true;
  }
  launch();
  if(signed&&spaceTag!=='guest')messenger?.postMessage('changed');
  if(error||signed&&spaceTag==='guest')showToast(tr('登录未完成，请重新登录。','登入未完成，請重新登入。','Sign-in incomplete. Try again.'));
  let checking=false;
  async function revalidate(){
   if(checking||document.hidden)return;
   if(hint()!==(spaceTag!=='guest')){refresh();return}
   if(spaceTag==='guest')return;
   checking=true;
   try{if(await status()!==spaceTag)refresh()}catch{/* Offline mode cannot change identity. */}
   finally{checking=false}
  }
  if(messenger)messenger.onmessage=revalidate;
  window.addEventListener('bay-session-changed',revalidate);
  window.addEventListener('pageshow',e=>{if(e.persisted&&(spaceTag!=='guest'||hint()))refresh()});
  document.addEventListener('visibilitychange',revalidate);
 }
 return {paint,show,reset,start};
})();
