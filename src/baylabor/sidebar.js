// Small stroke icons share a 24-unit grid. Public QR destinations are built offline.
const marks={
 payreview:'M4 4v16h16M8 15v-4m5 4V5m5 10V9',
 spark:'M10 3l2.5 6.5L19 12l-6.5 2.5L10 21l-2.5-6.5L1 12l6.5-2.5ZM19 2v6m-3-3h6',
 book:'M3 4h4q4 0 5 3 1-3 5-3h4v15h-4q-4 0-5 2-1-2-5-2H3V4Zm9 3v14',
 sidebar:'M3 7h18M3 17h18',
 compose:'M12 4H7a4 4 0 0 0-4 4v9a4 4 0 0 0 4 4h9a4 4 0 0 0 4-4v-4M9 15l.6-3.4 8.5-8.5a2 2 0 0 1 2.8 2.8l-8.5 8.5L9 15Z',
 search:'M19 10.5a8 8 0 1 1-16 0 8 8 0 1 1 16 0Zm-2.5 6L22 22',
 close:'M6 6l12 12M18 6 6 18',
 terms:'M6 3h8l5 5v12a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1ZM14 3v5h5M8 14l2.5 2.5L16 11',
 coach:'M5 14a6 6 0 0 1 4-11h3a6 6 0 0 1 0 12H9l-5 3 1-4Zm14-5a6 6 0 0 1 1 9l1 3-4-2h-4a5 5 0 0 1-4-2M8 9h.1m3 0h.1m3 0h.1',
 bubble:'M21 11a8.5 8.5 0 0 1-9 8c-1 0-2-.1-3-.4L4 21l1-5A8 8 0 0 1 3 11a9 8 0 1 1 18 0Z',
 qr:'M3 8V5a2 2 0 0 1 2-2h3m8 0h3a2 2 0 0 1 2 2v3m0 8v3a2 2 0 0 1-2 2h-3M8 21H5a2 2 0 0 1-2-2v-3M4 12h16',
 bell:'M6 9a6 6 0 0 1 12 0c0 6 3 6 3 8a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1c0-2 3-2 3-8ZM10 21q2 2 4 0',
 settings:'M10 2h4l.7 2.4 2 .9L19 4l2 3-1.4 2.1.4 1.6 2 1.3-1 3-2.4.5-1 1.5.4 2.4-3 1.8-1.8-1.5h-2.4L9 21.2l-3-1.8.4-2.4-1-1.5L3 15l-1-3 2-1.3.4-1.6L3 7l2-3 2.3 1.3 2-.9L10 2Zm5.5 10a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0Z',
 account:'M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 21c0-10 16-10 16 0',
 lock:'M6 10h12a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2Zm1 0V7a5 5 0 0 1 10 0v3M12 14v3',
 share:'M12 15V3m-5 5 5-5 5 5M5 11H3v8a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-8h-2',
 trash:'M3 6h18m-12 0V3h6v3M6 6l1 14h10l1-14M10 10v6m4-6v6'
};
function stroke(name){
 return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+marks[name]+'"/></svg>';
}
function labelButton(id,label){
 const el=byId(id);el.title=label;el.setAttribute('aria-label',label);
}
let edgeAuth=false, sheetKind='', lastFocus=null, touched=null, ignoreTapUntil=0;
function drawerShown(){return document.body.classList.contains('history-open')}
function lowMotion(){return document.body.classList.contains('still')||matchMedia('(prefers-reduced-motion: reduce)').matches}
function setDrawer(open,bySwipe=false){
 const rail=byId('panelDossiers'),body=document.body,main=byId('mainSurface');
 const changed=open!==drawerShown();
 body.classList.toggle('history-open',open);
 body.classList.remove('tracking');
 body.style.removeProperty('--travel');
 body.style.removeProperty('--fraction');
 if(!changed)return;
 if(open){
  personalAI.leave();
  stopVoice();stopSpeaking();
  if(!byId('guidePanel').hidden)toggleGuide();
  lastFocus=document.activeElement;
  byId('caseFind').value='';
  renderDossierList();
  rail.scrollTop=rail.querySelector('.drawerScroll').scrollTop=0;
 }
 byId('caseHistoryJump').setAttribute('aria-expanded',String(open));
 rail.inert=!open; main.inert=open;
 rail.setAttribute('aria-hidden',String(!open));
 if(open){
  const focusSearch=!bySwipe&&matchMedia('(hover:hover) and (pointer:fine)').matches;
  (focusSearch?byId('caseFind'):rail).focus({preventScroll:true});
 }else{
  const dest=lastFocus?.isConnected&&lastFocus.matches('button')?lastFocus:byId('caseHistoryJump');
  dest.focus({preventScroll:true});lastFocus=null;
 }
}
function toggleHistory(){setDrawer(!drawerShown())}
function bindDrawerTouch(){
 // Let vertical scrolling, text editing, zoom and the browser edge gesture take priority.
 const blocked='input,textarea,select,[contenteditable],dialog,.tbl-wrap,table,canvas,audio,video,.chat-feed pre,[data-no-swipe]';
 document.addEventListener('touchstart',e=>{
  if(touched)finish(false);
  const t=e.touches[0];
  if(e.touches.length!==1||e.target.closest(blocked)||document.querySelector('dialog[open]')||
     (window.getSelection()?.toString()||'').length||t.clientX<16||t.clientX>innerWidth-12)return;
  for(let n=e.target;n&&n!==document.body;n=n.parentElement){
   if(n.scrollWidth>n.clientWidth+4&&/auto|scroll/.test(getComputedStyle(n).overflowX))return;
  }
  touched={open:drawerShown(),x:t.clientX,y:t.clientY,time:performance.now(),dist:0,
           width:byId('panelDossiers').getBoundingClientRect().width};
 },{passive:true});
 document.addEventListener('touchmove',e=>{
  const g=touched;if(!g)return;
  if(e.touches.length!==1||!e.cancelable){finish(false);return}
  const t=e.touches[0],dx=(t.clientX-g.x)*(g.open?-1:1),dy=Math.abs(t.clientY-g.y);
  if(!g.locked){
   if(Math.max(Math.abs(dx),dy)<9)return;
   if(dx<dy*1.35||dx<=0){touched=null;return}
   g.locked=true;
   document.body.classList.add('tracking');
  }
  e.preventDefault();
  g.dist=Math.min(g.width,Math.max(0,dx));
  if(!lowMotion()){
   const offset=g.open?g.width-g.dist:g.dist;
   document.body.style.setProperty('--travel',offset+'px');
   document.body.style.setProperty('--fraction',String(offset/g.width));
  }
 },{passive:false});
 function finish(commit){
  const g=touched;touched=null;
  if(!g?.locked)return;
  const speed=g.dist/Math.max(1,performance.now()-g.time);
  const flip=commit&&(g.dist>g.width*.28||(g.dist>38&&speed>.36));
  ignoreTapUntil=performance.now()+240;
  setDrawer(flip?!g.open:g.open,true);
 }
 document.addEventListener('touchend',()=>finish(true),{passive:true});
 document.addEventListener('touchcancel',()=>finish(false),{passive:true});
 document.addEventListener('click',e=>{
  if(e.detail&&performance.now()<ignoreTapUntil&&e.sourceCapabilities?.firesTouchEvents){
   e.preventDefault();e.stopImmediatePropagation();
  }
 },true);
}
function animateTab(prev,next){
 if(lowMotion()||!prev||prev===next)return;
 const order=['advisor','paycheck','tools','knowledge','privacy'];
 const page=byId('view-'+next);
 if(!page.animate)return;
 const distance=(order.indexOf(next)>order.indexOf(prev)?1:-1)*Math.min(innerWidth*.12,72);
 page.getAnimations().filter(a=>a.id==='bay-tab').forEach(a=>a.cancel());
 page.animate([{transform:'translate3d('+distance+'px,0,0)',opacity:.45},{transform:'none',opacity:1}],
   {id:'bay-tab',duration:340,easing:'cubic-bezier(.2,.78,.18,1)'});
}
let settingsOrigin='advisor', settingsSection='privacy';
function openSettingsPage(section){
 const previous=document.querySelector('.view.show')?.id.slice(5);
 if(previous&&previous!=='privacy')settingsOrigin=previous;
 if(settingsSection==='model'&&section!=='model')personalAI.leave();
 settingsSection=section;
 closePersonal();
 byId('personalAI').hidden=section!=='model';
 byId('privacyControls').hidden=section!=='privacy';
 byId('privacyMemory').checked=byId('bayMemory').checked;
 switchTab('privacy');
 refreshSidebar();
 byId('settingsBack').focus({preventScroll:true});
}
function backFromSettings(){
 switchTab(settingsOrigin);
 setDrawer(true,true);
 openPersonal('settings');
}
function startChat(){
 stopDictation();
 if(!byId('view-advisor').classList.contains('show'))switchTab('advisor');
 document.body.classList.remove('case-chat');
 const active=localDossiers[activeDossierId];
 if(active.vacant){delete active.vacant;activateCase(active)}else createNewDossier();
 window.scrollTo(0,0);
 byId('chatInput').focus({preventScroll:true});
}
function openChat(id){
 if(!byId('view-advisor').classList.contains('show'))switchTab('advisor');
 selectDossier(id);
}
function drawRecent(mount,ids){
 const remove=tr('删除对话','刪除對話','Delete chat');
 ids.sort((a,b)=>(b===activeDossierId)-(a===activeDossierId)||(localDossiers[b].lastVisit||0)-(localDossiers[a].lastVisit||0));
 mount.innerHTML=ids.map(id=>{
  const d=localDossiers[id],current=id===activeDossierId;
  const tag=d.keepText||d.baySaved?tr('已保留','已保留','Saved'):d.busy?tr('核对中','核對中','Checking'):d.isSampleDemo?tr('示例','例子','Demo'):'';
  const rowTitle=dossierDisplayTitle(d);
  return `<div class="chatLine ${current?'current':''}">
   <button class="dos-item ${current?'active':''}" onclick="openChat('${esc(id)}')" aria-current="${current}">
    <span class="threadIcon">${stroke('bubble')}</span><span class="dos-title">${esc(rowTitle)}</span>
    ${tag?'<small>'+esc(tag)+'</small>':''}
   </button>
   <button type="button" class="dos-del" aria-haspopup="dialog" aria-label="${esc(remove+' '+rowTitle)}" onclick="deleteOneDossier('${esc(id)}')">${stroke('trash')}</button>
  </div>`;
 }).join('');
}
function syncArea(){
 const area=byId('compactArea');
 if(area.dataset.lang!==currentLang){
  const prompt=tr('工作地区','工作地區','Region');
  const group=document.createElement('optgroup');
  group.label=tr('内地','內地','Mainland');
  for(const city of byId('citySel').options)group.append(new Option(cityLabel(city.value),city.value));
  area.replaceChildren(new Option(prompt,'UNSET'),new Option(tr('香港','香港','Hong Kong'),'HK'),group);
  area.dataset.lang=currentLang;area.setAttribute('aria-label',prompt);
 }
 area.value=byId('regionSel').value==='PRC'?byId('citySel').value:byId('regionSel').value;
 // Match each native picker to the visible option, independent of the longest translation.
 for(const [select,display] of [['compactArea','areaText'],['regionSel','regionText'],['citySel','cityText'],['langSel','langText']]){
  text(display,byId(select).selectedOptions[0]?.label||'');
 }
 byId('cityText').parentElement.hidden=byId('regionSel').value!=='PRC';
}
function pickArea(value){
 const mainland=!['UNSET','HK'].includes(value);
 byId('regionSel').value=mainland?'PRC':value;
 if(mainland)byId('citySel').value=value;
 onRegionChange();
}
function refreshSidebar(){
 const auth=spaceTag!=='guest', ready=document.body.dataset.auth==='1'||edgeAuth;
 const chats=tr('我的对话','我的對話','My chats');
 const newChat=tr('新对话','新對話','New chat');
 const dismiss=tr('关闭','關閉','Close');
 const settings=tr('个人设置','個人設定','Settings');
 const qr=tr('扫码打开','掃碼開啟','Open on phone');
 const alerts=tr('我的提醒','我的提醒','Reminders');
 const account=auth?tr('我的账号','我的帳戶','My account'):tr('账号与登录','帳戶與登入','Sign in & account');
 labelButton('caseHistoryJump',chats);labelButton('newQuick',newChat);
 labelButton('drawerClose',dismiss);labelButton('sheetClose',dismiss);
 labelButton('mobileCode',qr);labelButton('mySettings',settings);labelButton('myProfile',account);
 const large=document.body.classList.contains('large-font');
 text('hdDossiers',chats);text('btnNewDossier',newChat);
 text('drawerBrand',currentLang==='en'?'BayLabor':I18N[currentLang].uiBrand);
 syncArea();
 text('langShort',tr('简体','繁體','EN'));
 text('settingFont',byId('btnLargeFont').textContent);
 byId('settingFont').setAttribute('aria-pressed',String(large));
 byId('btnLargeFont').setAttribute('aria-label',byId('btnLargeFont').textContent);
 byId('tab-knowledge').title=tr('在浏览器中打开论坛','在瀏覽器中開啟論壇','Open forum in browser');
 document.querySelectorAll('#panelDossiers .ntab').forEach(el=>{
  if(!el.querySelector('svg'))el.insertAdjacentHTML('afterbegin',stroke(el.dataset.icon));
  el.setAttribute('aria-current',String(el.classList.contains('active')));
 });
 text('profileLabel',auth?tr('已登录','已登入','Signed in'):tr('访客','訪客','Guest'));
 text('profileDetail',auth?account:ready?tr('登录账号','登入帳戶','Sign in'):tr('账号与隐私','帳戶與私隱','Account & privacy'));
 text('guestName',byId('profileLabel').textContent);
 text('connectionLabel',tr('工具与连接','工具與連接','Tools & connections'));
 text('modelSettingsLabel',tr('我的 AI 模型','我的 AI 模型','My AI model'));
 text('settingsBack','‹ '+settings);
 text('accessLabel',account);text('storageLabel',tr('隐私与资料管理','私隱與資料管理','Privacy & data'));
 text('accountPrivacy',byId('storageLabel').textContent);
 text('continueGuest',auth?tr('返回','返回','Back'):tr('继续以访客使用','繼續以訪客使用','Continue as guest'));
 if(sheetKind==='account')accountUI.paint();
 text('languageLabel',tr('界面语言','介面語言','Language'));
 text('sizeLabel',tr('文字大小','文字大小','Text size'));
 text('motionLabel',tr('减少动态效果','減少動態效果','Reduce motion'));
 text('buddyLabel',tr('显示小湾助手','顯示小灣助手','Show Bay'));
 text('installLabel',tr('分享与安装','分享與安裝','Share & install'));
 text('prefHint',tr('显示偏好在当前页面生效。保存对话文字需单独开启。','顯示偏好在目前頁面生效。保留對話文字需另行開啟。','Display preferences last for this page. Saving chat text requires separate consent.'));
 byId('settingLang').value=currentLang;byId('buddyPref').checked=guideVisible;
 byId('gentleMotion').checked=lowMotion();byId('gentleMotion').disabled=matchMedia('(prefers-reduced-motion: reduce)').matches;
 byId('langSel').setAttribute('aria-label',byId('languageLabel').textContent);
 byId('regionSel').setAttribute('aria-label',tr('工作地区','工作地區','Work region'));
 byId('citySel').setAttribute('aria-label',tr('城市','城市','City'));
 text('remMore',tr('类型与备注','類型及備註','Category & notes'));
 text('remBack',tr('返回列表','返回列表','Back to list'));
 text('addAlert',tr('为当前对话添加提醒','為目前對話新增提醒','Add a reminder to this chat'));
 text('alertsNote',tr('本机案卷和当前页面的对话提醒，回站查看，无系统推送。','本機案卷和目前頁面的對話提醒，回站查看，無系統推送。','Device cases and reminders from chats on this page. Check here on return. No push notifications.'));
 text('qrDescription',tr('用手机相机或微信扫一扫，直接打开所选功能。只传递公开网址，不带对话、文件或登录状态。','用手機相機或微信掃碼開啟功能。只包含公開網址，不含對話、檔案或登入狀態。','Scan with your camera or WeChat to open this tool. No conversations, files or sign-in data are included.'));
 if(sheetKind)text('sheetTitle',({settings,qr,account,alerts,connections:byId('connectionLabel').textContent})[sheetKind]);
 refreshAlerts();
}
function alertRows(){
 return Object.values(localDossiers).flatMap(d=>(d.reminders||[]).map(item=>({d,item})))
   .sort((a,b)=>String(a.item.due_date).localeCompare(String(b.item.due_date)));
}
function refreshAlerts(){
 const rows=alertRows();
 const count=rows.length+continuity.due().length;
 text('alertCount',count>99?'99+':String(count));
 byId('alertCount').hidden=!count;
 labelButton('myAlerts',tr('我的提醒','我的提醒','Reminders')+' ('+count+')');
 if(sheetKind!=='alerts')return;
 const box=byId('reminderListMount');box.replaceChildren();
 continuity.alerts(box);
 if(!rows.length&&!box.childElementCount)box.textContent=tr('还没有提醒','暫時沒有提醒','No reminders yet');
 for(const {item,d} of rows){
  const row=document.createElement('div'),b=document.createElement('button'),del=document.createElement('button');
  const sub=document.createElement('small');sub.textContent=item.due_date+' · '+dossierDisplayTitle(d);
  const meta=document.createElement('small');meta.textContent=[reminderCategoryLabel(item.category),item.notes].filter(Boolean).join(' · ');
  b.textContent=item.title;b.append(sub,meta);
  b.onclick=()=>{closePersonal();openChat(d.dossier_id)};
  del.className='roundAction';del.innerHTML=stroke('trash');
  del.setAttribute('aria-label',tr('删除提醒','刪除提醒','Remove reminder')+' '+item.title);
  del.onclick=async()=>{del.disabled=true;try{await removeReminder(item.reminder_id,d)}finally{del.disabled=false}};
  const cal=document.createElement('button');cal.className='soft';cal.textContent=tr('存日历','存日曆','Calendar');
  cal.title=tr('仅导出日期，标题为核对资料','只匯出日期，標題為核對資料','Export day using a private generic title');
  cal.onclick=()=>connections.calendar(item.due_date,'check',cal);
  row.append(b,cal,del);box.append(row);
 }
}
function showReminderForm(show){
 byId('reminderControls').hidden=!show;
 byId('addAlert').hidden=byId('reminderListMount').hidden=show;
 byId('addAlert').setAttribute('aria-expanded',String(show));
 byId('extraReminder').open=false;
 text('remStatus','');
 if(show)byId('remTitle').focus();
}
function openReminders(edit=false){
 openPersonal('alerts');showReminderForm(edit);
}
function setupQr(){
 const opts=byId('qrTarget'),offer=byId('offerSwitch').classList.contains('selected');
 const names={'/':tr('权益咨询','權益諮詢','Advice'),'/#contract':byId('tab-paycheck').textContent,'/#paycheck':tr('工资核对','糧單核對','Pay records'),
   '/#resume':tr('简历选岗','履歷選職','Resume'),'/#coach':tr('谈判练习','談判練習','Practice with HR'),'/#offer':tr('比较 Offer','比較 Offer','Compare offers'),
   '/guides':byId('knwTitle').textContent,'/#reminders':byId('myAlerts').title.split(' (')[0]};
 const route=({'view-paycheck':byId('payRecords').open?'/#paycheck':'/#contract','view-tools':offer?(activePractice().jobMode==='offer'?'/#offer':'/#resume'):'/#coach',
   'view-knowledge':'/guides','view-privacy':'/'})[document.querySelector('.view.show').id]||'/';
 opts.replaceChildren(...Object.entries(names).map(([path,name])=>new Option(name,path)));
 opts.value=route;opts.setAttribute('aria-label',tr('选择功能','選擇功能','Choose tool'));paintQr();
}
function paintQr(){
 const path=byId('qrTarget').value;
 if(!Object.prototype.hasOwnProperty.call(entryCodes,path))return;
 if(['localhost','127.0.0.1','[::1]'].includes(location.hostname)){
  byId('qrPanel').hidden=true;
  byId('qrURL').value=location.origin+path;
  text('qrDescription',tr('本机版链接仅供这台电脑打开。','本機版連結只供這部電腦開啟。','This local link works only on this computer.'));
  text('copyQr',tr('复制本机链接','複製本機連結','Copy local link'));
  return;
 }
 const [n,hex]=entryCodes[path];let d='';
 for(let i=0;i<n*n;i++)if(parseInt(hex[i>>2],16)&(8>>(i%4)))d+='M'+(i%n)+' '+Math.floor(i/n)+'h1v1h-1Z';
 byId('qrPanel').innerHTML='<svg viewBox="0 0 '+n+' '+n+'" shape-rendering="crispEdges" aria-hidden="true"><path fill="#102b28" d="'+d+'"/></svg>';
 byId('qrURL').value=agentPublicURL+path;
 text('copyQr',tr('复制功能链接','複製功能連結','Copy link'));
}
async function copyPageCode(){
 const field=byId('qrURL');
 try{await navigator.clipboard.writeText(field.value);text('copyQr',tr('已复制 ✓','已複製 ✓','Copied ✓'))}
 catch{field.select();text('copyQr',tr('长按网址复制','長按網址複製','Hold to copy'))}
}
function openPersonal(which){
 const modal=byId('personalSheet');sheetKind=which;
 for(const part of modal.querySelectorAll('section'))part.hidden=part.id!=='sheet-'+which;
 refreshSidebar();
 if(which==='account')accountUI.show();else accountUI.reset();
 if(which==='connections')connections.draw();
 if(which==='qr')setupQr();
 if(which==='alerts')showReminderForm(false);
 if(!modal.open)modal.showModal();
 modal.scrollTop=0;
}
function closePersonal(){
 const modal=byId('personalSheet');
 accountUI.reset();
 if(modal.open)modal.close();
 sheetKind='';
}
function initSidebar(){
 // A fresh workspace after the last deletion is not a history item until used.
 const markUsed=()=>{const d=localDossiers[activeDossierId];if(d?.vacant)delete d.vacant};
 for(const event of ['input','change','click'])byId('mainSurface').addEventListener(event,e=>{
  if(event!=='click'||e.target.closest('.view button'))markUsed();
 },true);
 const confirmDialog=byId('deleteChatDialog');
 confirmDialog.addEventListener('click',e=>{if(e.target===confirmDialog)confirmDialog.close()});
 confirmDialog.addEventListener('close',()=>{if(!confirmDialog.open)byId('confirmDeleteChat').onclick=null});
 for(const el of document.querySelectorAll('[data-mark]'))el.innerHTML=stroke(el.dataset.mark);
 byId('drawerShield').onclick=()=>setDrawer(false);
 byId('personalSheet').addEventListener('click',e=>{if(e.target===byId('personalSheet'))closePersonal()});
 byId('personalSheet').addEventListener('close',()=>{if(!byId('personalSheet').open){sheetKind='';accountUI.reset()}});
 byId('gentleMotion').onchange=e=>document.body.classList.toggle('still',e.target.checked);
 byId('buddyPref').onchange=e=>{
  if(!e.target.checked){hideBuddy();return}
  guideVisible=true;byId('buddy').hidden=false;byId('showBuddy').hidden=true;dock();
 };
 document.addEventListener('keydown',e=>{
  if(!drawerShown()||e.key!=='Tab'||document.querySelector('dialog[open]'))return;
  const keys=Array.from(byId('panelDossiers').querySelectorAll('input,button')).filter(el=>!el.disabled&&el.getClientRects().length);
  if(!keys.length)return;
  const first=keys[0],last=keys[keys.length-1];
  if((e.shiftKey&&document.activeElement===first)||(!e.shiftKey&&document.activeElement===last)){
   e.preventDefault();(e.shiftKey?last:first).focus();
  }
 });
 bindDrawerTouch();
}
