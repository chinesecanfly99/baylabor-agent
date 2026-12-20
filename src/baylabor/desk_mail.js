const deskMail=(()=>{
 const path='/api/v3/worker/desk/mail/';
 const t=(cn,en)=>currentLang==='en'?en:L(cn);
 const code=bytes=>{
  let s='';for(let i=0;i<bytes.length;i+=24576)s+=String.fromCharCode(...bytes.subarray(i,i+24576));
  return btoa(s);
 };
 const encode=s=>code(new TextEncoder().encode(s));
 const lines=x=>x.match(/.{1,76}/g)?.join('\r\n')||'';
 function eml(data){
  const boundary='bay_'+crypto.randomUUID();
  const parts=['X-Unsent: 1','To: '+data.to,'Subject: =?UTF-8?B?'+encode(data.subject)+'?=','MIME-Version: 1.0',
    'Content-Type: multipart/mixed; boundary="'+boundary+'"','','--'+boundary,'Content-Type: text/plain; charset=UTF-8',
    'Content-Transfer-Encoding: base64','',lines(encode(data.body))];
  if(data.attachment)parts.push('--'+boundary,'Content-Type: application/pdf',
   "Content-Disposition: attachment; filename*=UTF-8''"+encodeURIComponent(data.name).replaceAll("'","%27"),
   'Content-Transfer-Encoding: base64','',lines(data.attachment));
  return new Blob([parts.join('\r\n')+'\r\n--'+boundary+'--\r\n'],{type:'message/rfc822'});
 }
 async function request(s,key,payload={}){
  const r=await workerFetch(path+key,{method:'POST',headers:{'Content-Type':'application/json','X-BayLabor-Mail':'1'},
   body:JSON.stringify({case:s.d.dossier_id,tab:s.tab,...payload}),signal:AbortSignal.timeout(25000)});
  if(!r.ok)throw Error('mail');return r.json();
 }
 function stop(s,disconnect=false){
  const m=s.mail;clearInterval(m.timer);clearInterval(m.authTimer);m.timer=m.authTimer=null;
  m.generation=(m.generation||0)+1;
  if(disconnect&&(m.address||m.connecting)){
   request(s,'disconnect').catch(()=>{});delete m.address;delete m.connecting;m.track=false;
  }
 }
 function track(s){
  const m=s.mail,gen=m.generation;
  m.timer=setInterval(async()=>{
   if(document.hidden||!caseIsActive(s.d)||m.reading)return;
   m.reading=true;
   try{
    const x=await request(s,'replies');
    if(gen!==m.generation||!x.id||x.id===m.last)return;
    m.last=x.id;m.incoming=x.text||'';m.received=true;
    const msg=t('收到新回复，在对话输入“跟进回复”即可核对。','New email. Type “track reply” to check it.');
    if(byId('mailIncoming')&&caseIsActive(s.d)){text('mailIncoming',msg);byId('mailLoad').hidden=false}else if(caseIsActive(s.d))showToast(msg);
   }catch{
    if(gen===m.generation){stop(s);m.interrupted=true;if(caseIsActive(s.d))showToast(t('跟进暂停，请检查邮箱。','Tracking paused. Check your mailbox.'))}
   }finally{m.reading=false}
  },60000);
 }
 let enable=()=>{};
 function draw(k,tools){
  const {s,node,button,draft,providers,note,current,save,select,box,d}=tools,m=s.mail;
  if(k==='reply'){
   node.innerHTML='<small>'+t('核对原文后再决定下一步，不会自动回复。','Review the original first. No automatic reply.')+'</small>'+
    '<div id="mailIncoming" role="status"></div><div class="deskRow">'+button('mailLoad',t('载入回信','Load reply'))+button('mailStop',t('停止跟进','Stop tracking'))+'</div>'+
    '<textarea id="mailReply" placeholder="'+t('粘贴对方最新回复…','Paste the latest reply…')+'" maxlength="5000" rows="5" aria-label="'+t('回复原文','Reply')+'"></textarea><div class="deskRow">'+button('mailAnalyse',t('准备下一步','Plan next step'),true)+button('mailCompare',t('对照工作区','Compare in workspace'))+'</div><div id="mailAdvice"></div>';
   node.insertAdjacentHTML('beforeend','<details class="deskFold" id="mailReminder"><summary>'+t('添加跟进提醒','Set a reminder')+'</summary><label>'+t('跟进日期','Follow-up date')+'<input type="date" id="mailDay"></label><div class="deskRow">'+button('mailCalendar',t('存到日历 · 仅日期','Calendar · date only'))+'</div></details>');
   byId('mailCalendar').onclick=e=>{const day=byId('mailDay').value;if(day)connections.calendar(day,m.forJob?'job':'hr',e.currentTarget);else note(t('请先选择日期','Select a date'))};
   const reply=byId('mailReply');reply.value=m.reply||'';reply.oninput=()=>{m.reply=reply.value;text('mailAdvice','')};
   byId('mailLoad').hidden=!m.incoming&&!m.timer;
   byId('mailStop').hidden=!m.timer;
   text('mailIncoming',m.received?t('有新回复待核对。','New message available.'):m.timer?t('正在跟进最近发送的一封邮件。','Watching the last sent message.'):'');
   byId('mailStop').onclick=()=>{stop(s);select('reply')};
   byId('mailLoad').onclick=()=>{
    if(!m.incoming)return note(t('暂无可读取的纯文本，请检查邮箱。','No plain text yet. Check your mailbox.'));
    if(reply.value&&!confirm(t('替换当前输入？','Replace your input?')))return;
    reply.value=m.incoming;reply.oninput();m.received=false;text('mailIncoming','');
   };
   byId('mailCompare').onclick=()=>{
    const raw=reply.value.trim();
    if(!raw)return note(t('先粘贴本次回信正文。','Paste the latest reply first.'));
    if(!['PRC','HK'].includes(d.jurisdiction))return note(t('请先选择工作地区。','Choose a workplace first.'));
    if(s.work?.incoming&&s.work.incoming!==raw&&s.work.prior&&!confirm(t('将当前回信移到前信栏，替换更早一封？','Move the current reply to the previous field, replacing the older one?')))return;
    s.pendingReply=raw;select('project');
   };
   byId('mailAnalyse').onclick=()=>{
    const raw=reply.value.trim();if(!raw)return;
    const advice=follow(raw,d);
    byId('mailAdvice').innerHTML=box('<strong>'+esc(advice[0])+'</strong><p>'+esc(advice[1])+'</p><p>'+esc(advice[2])+'</p>'+
     '<div class="deskRow">'+button('mailUse',t('用此稿写邮件','Compose'))+button('mailHandoff',t('带回小湾核对','Review in chat'))+'</div>');
    byId('mailUse').onclick=()=>{if(m.body&&m.body!==advice[2]&&!confirm(t('用这份草稿替换当前邮件正文？','Replace your current draft?')))return;m.body=advice[2];m.file=null;select('mail')};
    byId('mailHandoff').onclick=()=>{
     const inp=byId('chatInput');if(inp.value&&!confirm(t('替换输入框草稿？','Replace current chat draft?')))return;
     inp.value=t('这是 HR 的回复，请只核对内容并建议下一步。\n','Review this HR response and suggest next steps.\n')+raw;
     byId('taskDesk').close();inp.focus();
    };
   };return;
  }
  node.innerHTML='<small>'+t('草稿可带附件。打开邮箱后需重新添加附件。','Saved drafts can include attachments. Reattach the PDF in your email app.')+'</small>'+
   '<div class="deskRow">'+button('mailCase',t('带入核对草稿','Use case draft'))+button('mailJob',t('求职模板','Job application'))+'</div>'+
   '<label>'+t('收件人','Recipient')+'<input type="email" id="mailTo" autocomplete="off" maxlength="245"></label>'+
   '<label>'+t('主题','Subject')+'<input id="mailSubject" maxlength="140"></label>'+
   '<label>'+t('正文','Body')+'<textarea id="mailBody" rows="6" maxlength="12000"></textarea></label>'+
   '<label class="deskPick"><span aria-hidden="true">＋</span>'+t('添加附件 · PDF，最大 3 MB','Attach PDF · up to 3 MB')+'<input id="mailFile" type="file" accept=".pdf"></label>'+
   '<div class="deskRow"><small id="mailFilename"></small>'+button('mailRemove',t('移除附件','Remove PDF'))+'</div>'+
   '<div class="deskRow">'+button('mailEML',t('下载 EML','Save draft · EML'),true)+button('mailApp',t('打开邮箱','Open mail app'))+button('mailCopy',t('复制正文','Copy body'))+'</div>'+
   '<div id="mailAuth"></div>';
  if(m.log?.length){
    const log=document.createElement('details');log.className='deskFold';
    log.innerHTML='<summary>'+t('本次投递记录','Session history')+'</summary>'+m.log.map(x=>'<p>'+esc(x.join(' · '))+'</p>').join('')+button('mailHistory',t('下载记录','Save history'));
    node.append(log);byId('mailHistory').onclick=()=>taskDesk.table([[t('时间','Time'),t('收件人','Recipient'),t('主题','Subject'),t('状态','State')],...m.log],'BayLabor-sent.csv');
  }
  byId('mailJob').after(byId('mailCopy'));
  const fields={to:byId('mailTo'),subject:byId('mailSubject'),body:byId('mailBody')};
  for(const [key,input] of Object.entries(fields)){input.value=m[key]||'';input.oninput=()=>m[key]=input.value}
  const fill=job=>{
   if(m.body&&!confirm(t('替换当前邮件草稿并移除附件？','Replace the body and remove the attachment?')))return;
   m.subject=job?t('应聘【岗位】 · 【姓名】','Application for 【role】 · 【name】'):t('请书面确认工作安排','Request to confirm employment terms');
   m.body=job?t('您好！\n\n我希望应聘贵公司的【岗位】。我曾在【项目】负责【具体工作】，取得【可核实的成果】。这段经历与贵岗位的【要求】相关。\n\n随信附上简历，期待进一步沟通。感谢您的时间。\n【姓名】','Hello,\n\nI am applying for 【role】. In 【project】, I was responsible for 【work】 and achieved 【result】, relevant to your requirement for 【skill】.\n\nI have attached my CV. Thank you for your time.\n【name】'):draft;
   fields.subject.value=m.subject;fields.body.value=m.body;byId('mailRemove').click();m.forJob=job;
  };
  byId('mailCase').hidden=!draft;byId('mailCase').onclick=()=>fill(false);byId('mailJob').onclick=()=>fill(true);
  const filename=()=>{text('mailFilename',m.file?.name||'');byId('mailRemove').hidden=!m.file};
  byId('mailRemove').onclick=()=>{m.file=null;byId('mailFile').value='';filename()};
  byId('mailFile').onchange=e=>{
   const f=e.target.files[0];m.file=null;
   if(f&&f.size<=3145728&&/\.pdf$/i.test(f.name)&&f.name.length<=140&&!/[\r\n/\\]/.test(f.name))m.file=f;
   else {e.target.value='';note(t('请选择 3 MB 内的 PDF。','Choose a PDF up to 3 MB.'))}
   filename();
  };
  if(m.job||(!m.body&&m.body===undefined&&draft))fill(!!m.job);
  m.job=false;filename();
  byId('mailCopy').onclick=()=>copyPlainText(m.body||'');
  async function make(action){
   const f=m.file, data={to:(m.to||'').trim(),subject:(m.subject||'').trim(),body:(m.body||'').trim()};
   if(!/^[A-Za-z0-9_+.-]+@[A-Za-z0-9.-]+\.[a-zA-Z]{2,32}$/.test(data.to)||!data.body||!data.subject||/[\r\n]/.test(data.subject))return note(t('请填写一位收件人、主题和正文。','Check recipient, subject and body.'));
   if(action!=='eml'&&f&&f===m.unfinished)return note(t('请先在本机补全姓名和联系方式，再上传核对后的简历。','Complete contact details offline, then upload your reviewed CV.'));
   if(action!=='eml'&&(/【[^】]+】/.test(data.subject+data.body)||(m.forJob&&!f)))return note(t('请填完模板并确认已选简历。','Fill placeholders and choose your CV.'));
   if(action==='app'){
    if(f&&!confirm(t('系统邮箱需再次手动添加附件，继续吗？','Attach the PDF again in the mail app. Continue?')))return;
    location.href='mailto:'+data.to+'?subject='+encodeURIComponent(data.subject)+'&body='+encodeURIComponent(data.body);return;
   }
   if(f){
    const bytes=new Uint8Array(await f.arrayBuffer());
    if(new TextDecoder().decode(bytes.slice(0,5))!=='%PDF-')return note(t('附件不是有效的 PDF 文件头。','Invalid PDF header.'));
    data.name=f.name;data.attachment=code(bytes);
   }
   if(!current()||m.file!==f)return;
   if(action==='eml'){save(eml(data),'BayLabor-draft.eml');return}
   if(m.sending||!m.address)return;
   m.sending=true;
   try{
    if(!confirm(t('将收件人、主题、正文与所选附件发送到本站生成预览？还不会发信。','Send recipient, subject, body and attachment to this service for preview? This does not send the email.')))return;
    const preview=await request(s,'send',data);
    if(!current()||m.file!==f||data.to!==fields.to.value.trim()||data.subject!==fields.subject.value.trim()||data.body!==fields.body.value.trim())return;
    if(!confirm(t('确认立即发送这一封邮件？','Send this email now?')+'\n'+preview.sender+' → '+data.to+'\n'+preview.subject+'\n'+
      (f?f.name+' · '+f.size+' B':t('无附件','No attachment'))+'\n\n'+data.body))return;
    const sent=await request(s,'send',{...data,confirmation:preview.confirmation});
    if(sent.accepted&&current()&&m.address===preview.sender){stop(s);m.received=false;m.incoming='';(m.log??=[]).push([new Date().toISOString(),data.to,data.subject,t('邮箱受理，送达待核','Accepted, delivery unconfirmed')]);if(m.track)track(s);select('mail');text('deskStatus',t('邮箱已受理，送达情况请到邮箱核实。','Accepted by your provider. Check delivery in your mailbox.'))}
   }catch{note(t('未确认发送结果。请先检查已发送文件夹，不要重复发送。','Unconfirmed. Check Sent before retrying.'))}
   finally{m.sending=false}
  }
  byId('mailEML').onclick=()=>make('eml');byId('mailApp').onclick=()=>make('app');
  enable=providers=>{
   if(!current())return;
   const auth=byId('mailAuth');
   if(!providers.length){auth.innerHTML='<small>'+t('站内直发未配置。可先保存邮件草稿，或使用邮箱应用。','Direct delivery is not configured. Save a draft or use your mail app.')+'</small>';return}
   if(m.address){
    auth.innerHTML=box('<b>'+esc(m.address)+'</b><p>'+(m.track?t('已授权跟进最近一封信','Reply tracking authorised'):t('仅授权发送','Send only'))+'</p><div class="deskRow">'+button('mailSend',t('预览并确认发送','Review and send'),true)+button('mailOff',t('断开邮箱','Disconnect'))+'</div>');
    byId('mailSend').onclick=()=>make('send');
    byId('mailOff').onclick=()=>{stop(s,true);m.incoming='';m.received=false;select('mail')};return;
   }
   auth.innerHTML=box('<label><input id="mailRead" type="checkbox"> '+t('另授邮箱读取权限，跟进最近一封站内发信。','Also allow mailbox read access for the last sent thread.')+'</label><small>'+
     t('读取授权涵盖邮箱。本站只查询对应会话，按收件人筛选。当前对话在前台时每分钟检查，最长 30 分钟。','Read permission covers the mailbox. Only the tracked thread is queried, matching the recipient. Checks every minute while active, up to 30 minutes.')+'</small><div class="deskRow">'+
     providers.map(p=>button('auth'+p,p==='gmail'?'Gmail':'Outlook / Microsoft 365')).join('')+'</div>');
   for(const p of providers)byId('auth'+p).onclick=async()=>{
    const popup=window.open('about:blank','_blank','popup,width=520,height=710');if(!popup)return note(t('请允许授权弹窗。','Allow the sign-in window.'));
    popup.opener=null;stop(s);m.connecting=true;
    const gen=m.generation;
    try{
     const r=await request(s,'start',{provider:p,track:byId('mailRead').checked});
     if(!current()||gen!==m.generation||!/^https:\/\/(accounts\.google\.com|login\.microsoftonline\.com)\//.test(r.url))throw Error();
     popup.location.href=r.url;let left=90;
     m.authTimer=setInterval(async()=>{
      try{
       const auth=await request(s,'status');
       if(gen!==m.generation)return;
       if(auth.address){clearInterval(m.authTimer);m.connecting=false;Object.assign(m,auth);if(current())enable(providers)}
       else if(--left<=0||popup.closed){clearInterval(m.authTimer);note(t('未完成邮箱授权。','Authorisation incomplete.'))}
      }catch{clearInterval(m.authTimer)}
     },3000);
    }catch{popup.close();note(t('授权失败，请检查配置。','Authorisation failed.'))}
   };
  };
  enable(providers);
 }

 function follow(raw,d){
  const first=raw.split(/\n(?:>|On .+wrote:|发件人[:：]|From:|原始邮件)/i)[0];
  if(/自愿离职|自願離職|主动辞职|自己辞职|自愿辞职|resign voluntarily/i.test(first))
   return [t('核实离职发起方','Check who initiated departure'),t('保留原话，核对公司提出的安排与你是否同意。','Keep the original and distinguish the request from your own decision.'),t('您好，请先把公司提出的安排、理由和完整文件发来，方便核对。谢谢。','Could you share the proposed arrangements, reasons and full documents for review?')];
  if(/绩效|績效|条件|條件|考核|bonus|performance/i.test(first))
   return [t('分清固定与浮动收入','Separate fixed and variable pay'),t('对照合同、考核规则与发放时间。','Compare contract, criteria and payout date.'),t('请书面列出固定部分、考核条件和发放日期，方便我与合同逐项核对。','Could you confirm fixed pay, conditions and the payment date in writing?')];
  if(/面试|面試|interview/i.test(first))
   return [t('确认面试安排','Review the interview'),t('核实邀请人、时间、时区、形式和地点。','Check the inviter, time zone, time and location.'),t('感谢邀请！烦请确认面试时间、形式及需要准备的材料。','Thank you. Could you confirm the time, format and any materials to prepare?')];
  if(d.jurisdiction==='PRC'&&/N\s*2|2\s*N|N\s*[+＋]\s*2|补偿|赔偿|賠償|補償/i.test(first))
   return [t('核对方案明细','Verify the offer'),t('把最新方案与原方案分开，先核对计算基数和包含项目。','Compare the new proposal to the original and check its basis.'),t('请提供方案的书面明细，包括计算基数、月数、各项金额及支付时间。','Could you itemise the pay basis, months, amounts and payment dates?')];
  return [t('核实原文','Verify the original'),t('信息不足以确认变更。先保留邮件，核对待办事项和日期。','Keep the email and check open questions and dates.'),t('谢谢回复。请书面确认下一步安排、时间和需要补充的材料。','Thank you. Could you confirm the next steps, dates and any outstanding documents?')];
 }
 return {stop,draw,enable:providers=>enable(providers)};
})();
