let inboxFilter='';
function drawInbox({posts,stats,policy,ai_ready,ai_state,metrics,mutes,custom_db,stable_space,backup_ready}){
 const node=(tag,text='')=>{const n=document.createElement(tag);n.textContent=text;return n};
 const op=(label,path,warning='')=>{
  const b=node('button',label);
  b.onclick=action(async()=>{
   if(!confirm(warning||label+'？'))return;
   b.disabled=true;
   try{await api('/api/ops/'+path,'POST');await load();show('操作已记录')}finally{b.disabled=false}
  });return b;
 };
 cards('forumCounts',[['自动公开',stats.visible||0],['转人工',stats.pending||0],['拦截',stats.hidden||0],['待办举报与申诉',stats.reports]]);
 el('autoPass').checked=policy.instant;
 el('semantic').disabled=!ai_ready;el('semantic').checked=ai_ready&&policy.ai;
 const states={manual:'自动公开已关闭，全部转人工。',unconfigured:'平台未配置 DeepSeek 密钥。',
  off:'平台已配置密钥，尚未启用 AI 复核。',paused:'全站模型调用已暂停。',
  site_limit:'全站今日模型额度已用完。',limit:'今日 AI 审核可用次数为零。',
  on:'AI 复核已启用。仅在用户同意、规则不能判定且有剩余额度时调用。'};
 el('semanticHint').textContent=(states[ai_state]||'')+(policy.instant&&ai_state!=='on'?'当前使用本地规则和人工审核。':'');
 el('reviewCap').value=policy.budget;
 el('forumSettings').onsubmit=action(async()=>{
  await api('/api/ops/forum-policy','POST',{instant:el('autoPass').checked,ai:el('semantic').checked,budget:el('reviewCap').valueAsNumber});
  await load();show('论坛审核设置已保存');
 });
 el('forumUsage').textContent='今日 AI 审核 '+metrics.calls+' / '+policy.budget+' 次'+(metrics.calls?
  ' · 失败 '+(metrics.failures||0)+' 次 · 平均 '+(metrics.ms??'—')+' ms · '+(metrics.priced?'已计价 '+metrics.priced+' 次，估算 ¥'+metrics.cost.toFixed(5):'费用待核对'):'');
 el('storeWarning').textContent=(custom_db?'已指定数据库路径，请确认已挂载持久盘。':'当前使用本地默认目录，临时实例重启可能丢失数据。')+
   (stable_space?'':'访客签名会随进程重启失效。');
 el('archiveHint').textContent=backup_ready?'备份密钥已配置。':'请在服务器配置独立随机密钥 BAYLABOR_FORUM_BACKUP_KEY，至少 32 位。';
 el('exportForum').disabled=el('importForum').disabled=!backup_ready;
 el('exportForum').onclick=action(async()=>{
  const {archive}=await api('/api/ops/forum-export','POST');
  const link=node('a');link.href=URL.createObjectURL(new Blob([archive],{type:'application/octet-stream'}));
  link.download='baylabor-'+Date.now()+'.blforum';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),60000);
 });
 el('importForum').onclick=()=>el('snapshot').click();
 el('snapshot').onchange=action(async()=>{
  const file=el('snapshot').files[0];el('snapshot').value='';
  if(!file||!confirm('将备份恢复到空论坛，确认继续？'))return;
  if(file.size>8*1024*1024)throw Error('文件超过 8 MB');
  const r=await api('/api/ops/forum-import','POST',{archive:await file.text()});
  await load();show('已恢复 '+r.posts+' 条内容');
 });
 const muteList=el('muteList');muteList.replaceChildren();
 for(const m of mutes){
  const p=node('p','限制发言 · '+m.id.slice(0,6)+' · 至 '+when(m.until_at)+' ');
  p.append(op('解除禁言','forum-mutes/'+m.id+'/restore'));muteList.append(p)
 }
 const labels={privacy:'泄露隐私',abuse:'攻击或骚扰',spam:'广告或诈骗',misleading:'误导信息',appeal:'作者申诉',
  manual:'需人工核对',material:'附带资料',context:'需结合语境',offline:'模型未完成',risk:'疑似攻击或引流',safe:'通过初筛',staff:'人工隐藏',
  unclear:'本地规则无法判断',opinion:'常见职场观点或追问',
  rules:'本地规则',fast:'Flash',flagship:'Pro',visible:'公开',pending:'待审',hidden:'隐藏'};
 const groups=[['flags','举报与申诉',posts.filter(p=>Object.keys(p.flags).length)],
  ...['pending','visible','hidden'].map(k=>[k,labels[k],posts.filter(p=>p.state===k)])];
 const box=el('inbox');box.replaceChildren();
 const nav=node('div'),list=node('div');box.append(nav,list);
 const render=k=>{
  inboxFilter=k;
  for(const b of nav.children)b.setAttribute('aria-pressed',String(b.dataset.filter===k));
  const items=groups.find(g=>g[0]===k)[2];
  list.replaceChildren();
  if(!items.length)list.append(node('p','这里暂时没有内容。'));
  for(const p of items){
   const row=node('article'),path='stories/'+p.id+'/';
   const reasons=Object.entries(p.flags).map(([kind,n])=>labels[kind]+' × '+n);
   row.append(node('small',[p.parent?'评论':'主帖',labels[p.state],labels[p.method],labels[p.reason],when(p.stamp)].join(' · ')));
   if(reasons.length)row.append(node('p',reasons.join(' · ')));
   if(p.thread_hidden)row.append(node('p','主帖已隐藏，评论暂不可见。'));
   row.append(node('p',[p.subject,p.situation,p.steps,p.outcome].filter(Boolean).join('\n')));
   if(p.material){
    const file=node('details');file.append(node('summary','查看资料 · '+p.price+' 体验积分'),node('p',p.material));row.append(file)
   }
   if(p.state!=='visible'&&!p.thread_hidden){
    const b=op(p.state==='pending'?'通过并公开':'恢复公开',path+'publish');b.className='primary';row.append(b);
   }
   if(p.state!=='hidden')row.append(op('隐藏',path+'hide',p.parent?'隐藏评论，作者可以申诉。':'隐藏主帖及跟帖，作者可以申诉。'));
   if(reasons.length)row.append(op(p.state==='hidden'?'维持隐藏':'驳回举报',path+'dismiss'));
   const more=node('details');
   more.append(node('summary','作者管理与记录'),node('p','内容 ID '+p.id+(p.parent?'\n原帖 '+p.parent:'')+'\n限制当前身份发言。游客更换浏览器后可能失效。'),
    op('禁言 24 小时',path+'mute'),op('禁言 30 天',path+'suspend'),
    op('永久移除',path+'remove','永久删除此内容及跟帖，退回相关体验积分。操作不可撤回，确认删除？'));
   row.append(more);list.append(row);
  }
 };
 for(const [k,name,items] of groups){
  const b=node('button',name+' '+items.length);b.dataset.filter=k;b.onclick=()=>render(k);nav.append(b)
 }
 render(inboxFilter||groups.find(g=>g[2].length)?.[0]||'pending');
}
