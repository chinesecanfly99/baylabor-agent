// The input is never part of case fields, exports, browser storage, or the chat composer.
const personalAI=(()=>{
 const $=byId,field=$('pkSecret'),provider=$('pkProvider'),model=$('pkModel'),eye=$('pkEye');
 const root='/api/v3/worker/personal/';
 const {models,versions}=__PERSONAL_MODELS__;
 const think=$('pkThink'),custom=$('pkCustom'),manual=()=>model.value==='__custom__';
 const help={qianwen:'https://platform.qianwenai.com/docs/api-reference/preparation/api-key',
  scnet:'https://www.scnet.ai/ac/openapi/doc/2.0/zh/moduleapi/tutorial/apikeymgt.html',
  qwen:'https://help.aliyun.com/zh/model-studio/get-api-key',deepseek:'https://platform.deepseek.com/api_keys'};
 const opts={cache:'no-store',credentials:'same-origin',redirect:'error',referrerPolicy:'no-referrer'};
 const scope=()=>({'X-BayLabor-Space':spaceTag});
 const paths=new Set(['desk/project','consult','consult-with-file','follow-up','paycheck-check','paycheck-check/upload',
                      'career','signing/check','signing/compare','signing/cases','coach','coach/turn','coach/review'].map(s=>'/api/v3/worker/'+s));
 let handle='',until=0,siteModel=hasProvider,hideTimer,expiry,controller=null,version=0,selectedName='';
 function say(t){text('pkStatus',t)}
 function reveal(on){
  clearTimeout(hideTimer);
  field.type=on?'text':'password';
  eye.setAttribute('aria-pressed',String(on));
  labelButton('pkEye',on?tr('隐藏密钥','隱藏密鑰','Hide key'):tr('查看密钥','查看密鑰','Show key'));
  eye.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M2 12Q12-4 22 12Q12 28 2 12Z"/><circle cx="12" cy="12" r="3.4"/>'+(on?'<path d="m4 3 16 18"/>':'')+'</svg>';
  if(on)hideTimer=setTimeout(()=>reveal(false),8000);
 }
 function erase(){reveal(false);field.value='';$('pkConsent').checked=false}
 function modelName(id){
  if(versions[id])return versions[id];
  return id.replace(/^qwen/,'Qwen ').replace(/^deepseek-v/,'DeepSeek V')
   .replace(/^kimi-k/,'Kimi K').replace(/^glm-/,'GLM ')
   .replace(/-(max|plus|flash|pro)/,(_,word)=>' '+word[0].toUpperCase()+word.slice(1))
   .replace('-35b-a3b',' 35B-A3B').replace(/-(\d{4})$/,' · $1').replace(/ +/g,' ');
 }
 function modelDetails(){
  const direct=provider.value==='deepseek'&&!manual(),id=model.value;
  $('pkCustomBox').hidden=!manual();
  text('pkCustomLabel',tr('模型 ID','模型 ID','Model ID'));
  custom.placeholder=tr('粘贴平台提供的完整模型 ID','貼上平台提供的完整模型 ID','Paste the exact model ID');
  model.options[model.options.length-1].textContent=tr('自定义模型…','自訂模型…','Custom model…');
  $('pkMode').hidden=$('pkVersion').hidden=!direct;
  text('pkId',manual()?'':id);
  text('pkRoute',manual()?tr('仅填模型 ID。需支持对话和 JSON 回复。','只填模型 ID。須支援對話和 JSON 回覆。','Enter only the model ID. Requires chat and JSON replies.'):
   direct?tr('跟随官方更新','跟隨官方更新','Tracks official releases'):
   provider.value==='scnet'?tr('支持 SCNet.AI 通用按量及 Token Plan 密钥，模型权限以验证结果为准。','支援 SCNet.AI 通用按量及 Token Plan 密鑰，模型權限以驗證結果為準。','Supports SCNet.AI pay-as-you-go and Token Plan keys. Testing confirms model access.'):
   provider.value==='qwen'?tr('使用百炼北京地域密钥','使用百煉北京地域密鑰','Bailian · Beijing key'):
   tr('使用千问 AI 平台密钥','使用千問 AI 平台密鑰','Qianwen platform key'));
  text('pkVersion',tr('版本说明 ↗','版本說明 ↗','Versions ↗'));
 }
 function choose(){
  erase();say('');think.checked=false;custom.value='';
  const groups=new Map();
  for(const id of models[provider.value]){
   const family=/^qwen/i.test(id)?'Qwen':/^deepseek/i.test(id)?'DeepSeek':/^kimi/i.test(id)?'Kimi':'GLM';
   if(!groups.has(family)){
    const group=document.createElement('optgroup');group.label=family;groups.set(family,group);
   }
   groups.get(family).append(new Option(modelName(id),id));
  }
  const entries=Array.from(groups.values());
  model.replaceChildren(...(entries.length===1?entries[0].children:entries),new Option('','__custom__'));
  model.value=models[provider.value][0];
  $('pkExecutor').replaceChildren(new Option('',''),...models[provider.value].map(id=>new Option(modelName(id),id)));
  $('pkHelp').href=help[provider.value];
  modelDetails();
 }
 let coachId=null;
 function fromCoach(){
  openSettingsPage('model');
  coachId=activeDossierId;describe();
  $('personalAI').scrollIntoView({block:'start'});
 }
 function returnToTask(){
  if(!coachId||coachId!==activeDossierId){switchTab('advisor');return}
  switchTab('tools');selectStudio(false);
  $('coachComposer').scrollIntoView({block:'center'});
 }
 function describe(){
  const active=!!handle,working=!!controller;
  if(coachId!==activeDossierId)coachId=null;
  const back=tr('返回谈判演练','返回談判演練','Back to practice');
  $('pkReturn').hidden=!coachId||active;
  text('pkReturn','← '+back);
  $('personalAI').dataset.linked=String(active);
  $('pkConnected').hidden=!active;$('pkSetup').hidden=active;
  text('pkTitle',tr('我的 AI 模型','我的 AI 模型','My AI model'));
  text('pkState',active?tr('已验证','已驗證','Verified'):working?tr('正在验证','正在驗證','Testing'):tr('未连接','未連接','Not connected'));
  text('pkIntro',active?tr('密钥已从输入框清除。仅这个页面可用，刷新或断开后需重新连接。','輸入框已清空。只限此頁，重新載入或中斷後需重新連接。','The input has been cleared. This tab only. Reloading or disconnecting ends access.'):
   tr('用自己的额度咨询、查合同、选工作或练谈判。优先选 Flash，回复更快。','使用自己的額度諮詢、查合約、選工作或練習談判。優先選 Flash，回覆較快。','Use your own plan for advice, contracts, career decisions and practice. Start with Flash for speed.'));
  text('pkProviderLabel',tr('密钥来源','密鑰來源','Provider'));
  text('pkModelLabel',tr('交互模型','互動模型','Conversation model'));
  text('pkExecutorLabel',tr('执行模型 · 规划与选工具','執行模型 · 規劃及選工具','Execution model · planning and tools'));
  if($('pkExecutor').options.length)$('pkExecutor').options[0].textContent=tr('沿用交互模型','沿用互動模型','Same as conversation');
  text('pkExecutorNote',tr('同一平台共用密钥。每步只请求对应模型，未授权的工具不会执行。','同平台共用密鑰。每步只請求對應模型，未授權的工具不會執行。','One provider and key. Each step calls only its assigned model. Tools still require permission.'));
  provider.querySelector('[value=qianwen]').textContent=tr('千问 AI','千問 AI','Qianwen');
  provider.querySelector('[value=scnet]').textContent=tr('海光 SCNet.AI','海光 SCNet.AI','SCNet.AI');
  provider.querySelector('[value=qwen]').textContent=tr('阿里云百炼','阿里雲百煉','Bailian');
  modelDetails();
  text('pkThinkLabel',tr('复杂分析时开启思考','複雜分析時開啟思考','Reason through complex decisions'));
  text('pkThinkHint',tr('仅用于查合同、比较 Offer 和谈判复盘。可能更慢、费用更高。','只用於查合約、比較 Offer 和談判覆盤。可能較慢、費用較高。','Only for contracts, offer comparisons and debriefs. May take longer and cost more.'));
  text('pkHelp',tr('去官方获取 ↗','前往官方取得 ↗','Get a key ↗'));
  field.placeholder=tr('粘贴个人 API Key','貼上個人 API Key','Paste your API key');
  text('pkHint',tr('请用所选平台的按量付费密钥。密钥加密传至小湾服务器，加密暂存于内存，最长 30 分钟。不会写入对话或本机存储。','請使用所選平台按量付費的密鑰。密鑰加密傳至小灣伺服器，在記憶體加密暫存最多 30 分鐘。不寫入對話或裝置儲存。','Use a pay-as-you-go key. Encrypted in transit and held encrypted in Bay’s server memory for up to 30 minutes. Never saved in chats or browser storage.'));
  text('pkNotice',tr('同意发送一次不含个人资料的测试请求，并为当前对话开启 AI。脱敏后的问题和材料摘录会发给所选平台，每轮最多 6 次模型规划调用，测试和使用均可能扣费。','同意發送一次不含個人資料的測試，並為此對話開啟 AI。經遮蔽的問題和材料摘錄會傳送至所選平台，每輪最多 6 次模型規劃呼叫，測試及使用均可能收費。','Send one test without personal data and enable AI for this chat. Redacted questions and excerpts go to this provider. Up to 6 planner calls per turn. Testing and use may cost money.'));
  text('pkConnect',working?tr('取消验证','取消驗證','Cancel test'):tr('验证并启用','驗證並啟用','Test and enable'));
  text('pkDisconnect',tr('断开并清除','中斷並清除','Disconnect'));
  text('pkEnableLabel',tr('在这段对话中使用个人模型','在此對話使用個人模型','Use my model in this chat'));
  text('pkHome',coachId?back:tr('开始咨询','開始諮詢','Start a chat'));
  if($('pkExecutor').value&&$('pkExecutor').value!==(manual()?custom.value:model.value))text('pkNotice',tr('同意为两个模型各发一次无个人资料的验证请求。当前对话将使用这两个模型处理已脱敏的问题和材料摘录，每轮合计最多 6 次规划调用，测试与使用均可能扣费。','同意各發一次不含個人資料的測試。兩個模型處理已遮蔽的問題及材料摘錄，每輪合計最多 6 次規劃，測試及使用均可能收費。','Test each model once without personal data and enable both for redacted chat and excerpts. Up to 6 planning calls total per turn. Charges may apply.'));
  for(const node of [provider,model,$('pkExecutor'),think,custom,field,eye,$('pkConsent')])node.disabled=working||active;
  if(active){
   text('pkChoice',provider.selectedOptions[0].textContent+' · '+(manual()?selectedName:modelName(selectedName))+($('pkExecutor').value?' / '+modelName($('pkExecutor').value):'')+(think.checked?tr(' · 已开启思考',' · 已開啟思考',' · Reasoning on'):''));
   text('pkTime',tr('自动断开时间 ','自動中斷時間 ','Disconnects at ')+new Date(until).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'}));
   $('pkUse').checked=!!activePractice()?.optIn;
  }
  if(field.type==='password')reveal(false);
 }
 function revoke(id){
  if(id)fetch(root+'disconnect',{...opts,method:'POST',keepalive:true,headers:{...scope(),'X-BayLabor-Model':id}}).catch(()=>{});
 }
 function reset(note='',notify=false){
  version++;controller?.abort();controller=null;clearTimeout(expiry);erase();
  const old=handle;handle='';until=0;selectedName='';hasProvider=siteModel;
  if(old){
   Object.values(localDossiers).forEach(d=>d.optIn=false);
   refreshExperience(activePractice());revoke(old);
  }
  say(note);describe();if(notify&&note)showToast(note)
 }
 const expired=()=>tr('个人模型已断开，请在设置中重新连接。','個人模型已中斷，請在設定內重新連接。','Personal model disconnected. Reconnect in Settings.');
 function failure(code){
  if(manual()&&['model','invalid_json','forbidden'].includes(code))return tr('该模型未通过验证。请核对模型 ID、调用权限和 JSON 回复支持。','此模型未通過驗證。請核對模型 ID、使用權限和 JSON 回覆支援。','Model check failed. Check the ID, access and JSON support.');
  if(['user_limit','site_limit','network_limit','limited','busy'].includes(code))return tr('已达到调用上限或请求过快，请稍后再试。','已達上限或請求過快，請稍後再試。','Call limit reached. Please try later.');
  if(['invalid','auth','forbidden','model','scope'].includes(code))return tr('未通过验证，请核对密钥来源、模型权限及浏览器 Cookie 设置。','驗證失敗，請核對密鑰來源、模型權限與 Cookie 設定。','Check the key, provider, model access and cookies.');
  if(code==='balance')return tr('模型账户额度不足。','模型帳戶額度不足。','Insufficient provider credit.');
  if(code==='model_access')return tr('SCNet.AI 账号尚未获准调用所选模型。请换用已开通的模型。','SCNet.AI 帳戶尚未獲准呼叫所選模型。請改用已開通的模型。','Your SCNet.AI account lacks access to this model. Choose an authorized model.');
  if(code==='team_limit')return tr('已达到 SCNet.AI 团队设置的消费上限。请联系团队管理员。','已達到 SCNet.AI 團隊設定的消費上限。請聯絡團隊管理員。','SCNet.AI team spending limit reached. Contact your team administrator.');
  if(code==='free_limit')return tr('SCNet.AI 免费额度已用完或过期。请在控制台核对额度及付费设置。','SCNet.AI 免費額度已用完或過期。請在控制台核對額度及付費設定。','SCNet.AI free quota is depleted or expired. Check quota and billing settings in the console.');
  if(code==='disabled')return tr('服务已暂停 AI 调用。','服務已暫停 AI 呼叫。','AI calls are paused.');
  return tr('没有收到有效回复。请检查网络或更换模型后重试。','未收到有效回覆。請檢查網絡或更換模型。','No valid response. Check your connection or try another model.');
 }
 async function connect(){
  if(controller){reset(tr('已取消，已发出的测试可能计费。','已取消，已發出的測試可能收費。','Cancelled. An already sent test may still be billed.'));return}
  if(!isSecureContext||!crypto.subtle)return say(tr('请在支持安全加密的 HTTPS 浏览器中打开。','請使用支援加密的 HTTPS 瀏覽器。','Open in a secure HTTPS browser.'));
  const choice=manual()?custom.value.trim():model.value;
  if(manual()&&(!/^[A-Za-z0-9][A-Za-z0-9._:-]*(?:\/[A-Za-z0-9][A-Za-z0-9._:-]*)?$/.test(choice)||choice.length>96||choice.includes('..')||/(^|\/)sk-/i.test(choice))){
   reveal(false);custom.focus();
   return say(tr('请填写有效的模型 ID，不要粘贴网址或密钥。','請填寫有效的模型 ID，請勿貼上網址或密鑰。','Enter a valid model ID, not a URL or key.'));
  }
  if(/^sk-sp-/.test(field.value.trim())||(/^sk-tp-/.test(field.value.trim())&&provider.value!=='scnet')){
   erase();field.focus();
   return say(tr('该套餐密钥不支持所选平台。海光 SCNet.AI 支持 sk-tp-，其他平台请用通用按量 API Key。','此套餐密鑰不支援所選平台。海光 SCNet.AI 支援 sk-tp-，其他平台請用通用按量 API Key。','This subscription key is not supported on the selected provider. SCNet.AI accepts sk-tp-; use a pay-as-you-go API key elsewhere.'));
  }
  if(!/^sk-[A-Za-z0-9._~-]{15,220}$/.test(field.value.trim())){reveal(false);field.focus();return say(failure('invalid'))}
  if(!$('pkConsent').checked){reveal(false);$('pkConsent').focus();return say(tr('请先确认测试与费用说明。','請先確認測試與收費說明。','Confirm testing and billing first.'))}
  const d=activePractice(),v=++version,name=provider.value,analysis=name==='deepseek'&&!manual()&&think.checked;
  const ctrl=controller=new AbortController(),timer=setTimeout(()=>{if(controller===ctrl)reset(failure("timeout"))},22000);
  reveal(false);describe();say(tr('正在验证所选模型…','驗證所選模型中…','Checking model access…'));
  let code='unavailable';
  try{
   await connectWorker();
   if(v!==version||ctrl.signal.aborted)throw Error();
   const r=await fetch(root+'start',{...opts,headers:scope(),signal:ctrl.signal});
   if(!r.ok)throw Error();
   const info=await r.json();
   const pub=await crypto.subtle.importKey('spki',Uint8Array.from(atob(info.public),c=>c.charCodeAt(0)),
      {name:'RSA-OAEP',hash:'SHA-256'},false,['encrypt']);
   if(v!==version||!field.value)return;
   const plain=new TextEncoder().encode(JSON.stringify([info.challenge,name,choice,field.value.trim(),analysis,manual()]));
   erase();
   let encrypted;
   try{encrypted=await crypto.subtle.encrypt({name:'RSA-OAEP'},pub,plain)}finally{plain.fill(0)}
   const executor=$('pkExecutor').value;
   const ans=await fetch(root+'connect',{...opts,method:'POST',headers:{...scope(),'Content-Type':'text/plain',...(executor?{'X-BayLabor-Executor':executor}:{})},
      body:btoa(String.fromCharCode(...new Uint8Array(encrypted))),signal:ctrl.signal});
   const data=await ans.json();
   if(!ans.ok||(executor&&data.executor!==executor)||data.model!==choice||data.think!==analysis||!/^[\w-]{43}$/.test(data.handle||'')){code=data.detail;throw Error()}
   if(v!==version||!caseIsActive(d)){revoke(data.handle);return}
   handle=data.handle;selectedName=choice;
   until=Date.now()+data.seconds*1000;expiry=setTimeout(()=>reset(expired(),true),data.seconds*1000);
   Object.values(localDossiers).forEach(x=>x.optIn=false);
   d.optIn=!d.isSampleDemo;hasProvider=true;refreshExperience(d);
   say(d.isSampleDemo?tr('示例不调用模型，请新建对话。','範例不呼叫模型，請新增對話。','Samples stay offline. Start a new chat.'):
       tr('已收到模型回复。本次连接只为当前对话开启 AI。','已收到模型回覆。只為此對話開啟 AI。','Model replied. AI enabled for this chat only.'));
  }catch{if(v===version)say(failure(code))}
  finally{clearTimeout(timer);if(v===version){erase();controller=null;describe()}}
 }
 function attach(url,options){
  if(!handle||options.method!=='POST'||!paths.has(url))return '';
  let request=options.body;
  try{
   if(request instanceof FormData){
    request=request.has('payload')?JSON.parse(request.get('payload')):{use_live_llm:request.get('use_live_llm')==='true'};
   }else request=JSON.parse(request);
  }catch{return ''}
  if(!request?.use_live_llm&&!url.endsWith('/follow-up'))return '';
  return handle;
 }
 const pendingStreams=new WeakMap();
 function result(id,value){
  if(!id||handle!==id)return;
  if(['expired','auth','forbidden'].includes(value))reset(expired(),true);
  else if(value&&!['ok','ready'].includes(value))showToast(failure(value))
 }
 async function request(url,options){
  const id=attach(url,options);
  await connectWorker();
  if(id&&id!==handle)throw Error('Personal connection changed');
  const response=await fetch(url,{...options,redirect:'error',headers:{...options.headers,...scope(),
    ...(id?{'X-BayLabor-Model':id}:{})}});
  if(id&&response.headers.get('content-type')?.includes('ndjson'))pendingStreams.set(response,id);
  result(id,response.headers.get('X-BayLabor-AI'));
  return response;
 }
 function leave(){coachId=null;$('pkReturn').hidden=true;if(controller)reset();else erase()}
 eye.onpointerdown=e=>e.preventDefault();
 eye.onclick=()=>{if(field.value)reveal(field.type==='password');else field.focus()};
 field.oninput=()=>{if(!field.value)reveal(false);$('pkConsent').checked=false;say('')};
 field.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();connect()}if(e.key==='Escape')reveal(false)};
 $('personalAI').addEventListener('focusout',e=>{if(!e.relatedTarget?.closest('.pkInput'))reveal(false)});
 window.addEventListener('blur',()=>reveal(false));
 document.addEventListener('visibilitychange',()=>{if(document.hidden)reveal(false);else if(handle&&Date.now()>=until)reset(expired(),true)});
 window.addEventListener('pagehide',()=>reset());
 window.addEventListener('pageshow',()=>erase());
 provider.onchange=()=>{choose();describe()};
 $('pkExecutor').onchange=()=>{changed();describe()};
 function changed(){$('pkConsent').checked=false;reveal(false);say('')}
 model.onchange=()=>{changed();think.checked=false;custom.value='';describe();if(manual())custom.focus()};
 think.onchange=changed;
 custom.oninput=()=>{
  changed();
  if(/(^|[\s/])sk-/i.test(custom.value)){
   custom.value='';
   say(tr('密钥请填在下方的 API Key 栏。','密鑰請填在下方的 API Key 欄。','Paste your key in the API Key field below.'));
  }
 };
 if('IntersectionObserver' in window){
  new IntersectionObserver(entries=>{
   $('view-privacy').classList.toggle('modelInView',entries[entries.length-1].isIntersecting);
  }).observe($('personalAI'));
 }
 $('pkConnect').onclick=connect;
 $('pkDisconnect').onclick=()=>reset(tr('已在本页断开。','已在本頁中斷。','Disconnected from this page.'));
 $('pkUse').onchange=e=>{const d=activePractice();d.optIn=e.target.checked&&!d.isSampleDemo;refreshExperience(d)};
 $('pkHome').onclick=$('pkReturn').onclick=returnToTask;
 choose();
 function settled(response,value){
  result(pendingStreams.get(response),value);
  pendingStreams.delete(response);
 }
 return {connected:()=>!!handle&&Date.now()<until,describe,reset,leave,request,settled,fromCoach,site(value){siteModel=value;hasProvider=!!handle||siteModel}};
})();
