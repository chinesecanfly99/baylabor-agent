const el=k=>document.getElementById(k),url=new URL(location.href);
const lang=['zh-HK','en'].includes(url.searchParams.get('lang'))?url.searchParams.get('lang'):'zh-CN';
const tr=(c,h,e)=>lang==='en'?e:lang==='zh-HK'?h:c;
const safe=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const topics={all:tr('全部','全部','All'),career:tr('求职与选岗','求職選崗','Jobs'),contract:tr('签约避坑','簽約提醒','Contracts'),pay:tr('工资福利','薪金福利','Pay'),coach:tr('沟通与仲裁','溝通與仲裁','Disputes'),other:tr('职场日常','職場日常','Work life')};
const tabs={hot:tr('讨论','討論','Discuss'),latest:tr('最新回复','最新回覆','Latest'),cases:tr('看案例','看案例','Cases'),notes:tr('看指南','看指南','Guides')};
const icons={hot:'M4 5h16v12H9l-5 4V5M8 9h8m-8 4h5',saved:'M6 4h12v17l-6-4-6 4z',mine:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21a8 7 0 0 1 16 0',wallet:'M3 6h17v14H3zM5 6l13-3v3m2 5h-6v4h6',create:'M4 20h4L20 8l-4-4L4 16zM13 7l4 4',more:'M5 12h14M12 5v14',reply:'M21 11a9 8 0 0 1-9 8q-2 0-4-.7L3 20l1-5A9 8 0 1 1 21 11z',search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0m-2 5 6 6'};
const icon=k=>'<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.7"><path d="'+icons[k]+'"/></svg>';
let posts=[],mine=[],wallet={},enabled=false,lastNews={},selected=Object.keys(topics).includes(url.searchParams.get('topic'))?url.searchParams.get('topic'):'all',page='hot',opened=new Set(),saved=new Set(),hold=false;
const modal=el('modal'),panel=el('panel'),base='/api/v3/worker/',app='/'+(lang==='zh-CN'?'':'?lang='+lang);
let toastTimer,semanticAvailable=false,instantAvailable=false;
let walletTask=null,walletError=false,mineError=false;
const forumErrors={
 muted:tr('当前身份暂时无法发言，可在我的发布中申诉被隐藏的内容。','暫時無法發言，可在我的發佈中申訴被隱藏的內容。','Posting is restricted. You can still appeal hidden content.'),
 repeated:tr('今天已发送过相同评论，请勿重复提交。','今天已發送過相同回覆。','You already sent this comment today.'),
 already_flagged:tr('已收到反馈，无需重复提交。','已收到意見，無需重複提交。','Feedback already received.'),
 moderation_unavailable:tr('投稿暂未开放，可以先存草稿。','投稿暫未開放，可先存草稿。','Posting is closed. Please save a draft.'),
 missing:tr('内容已撤回或暂不可见。','內容已撤回或暫時隱藏。','This content is unavailable.'),
 incomplete:tr('请写下具体内容。','請寫下具體內容。','Please add a little more detail.')
};
function flagButton(p){
 if(!enabled||p.editor||mine.some(x=>x.id===p.id))return '';
 return `<button class="flag" onclick="feedbackDialog('${p.id}')">${tr('举报','舉報','Report')}</button>`
}
function feedbackDialog(id,appeal=false){
 const reasons={privacy:tr('泄露个人信息','洩露個人資料','Privacy'),spam:tr('广告、诈骗或引流','廣告、詐騙或引流','Spam or scams'),abuse:tr('攻击或骚扰','攻擊或騷擾','Harassment'),misleading:tr('误导信息','誤導資訊','Misleading claims')};
 dialog(appeal?tr('申请人工复核','申請人工覆核','Appeal'):tr('举报内容','舉報內容','Report'),
  appeal?'<p>'+tr('管理员会重新查看这条内容，结果可在我的发布中查看。','管理員會重新審視內容，可在我的發佈查閱結果。','A moderator will review this again. See your submissions for the outcome.')+'</p><button class="primary" data-reason="appeal">'+tr('提交申诉','提交申訴','Send appeal')+'</button>':
  '<p>'+tr('请选择原因。举报人信息不会展示给作者。','請選擇原因。舉報人資料不會顯示給作者。','Choose a reason. The author will not see who reported this.')+'</p>'+
  Object.entries(reasons).map(([k,v])=>`<button class="flagOption" data-reason="${k}">${v}</button>`).join(''));
 const buttons=panel.querySelectorAll('[data-reason]');
 for(const b of buttons)b.onclick=async()=>{
  buttons.forEach(x=>x.disabled=true);
  try{
   await api('stories/'+id+'/feedback','POST',{kind:b.dataset.reason});
   if(!b.isConnected)return;
   modal.close();if(appeal)await refresh();
   notice(tr('已提交，等待管理员复核','已提交，等候管理員覆核','Submitted for review'));
  }catch(err){buttons.forEach(x=>x.disabled=false);notice(err.message)}
 };
}
function moderationNote(p){
 if(p.thread_hidden&&p.state==='visible')return '<small>'+tr('原帖已隐藏，回复暂不可见。','原帖已隱藏，回覆暫不可見。','Hidden with the original post.')+'</small>';
 if(p.state==='pending')return '<small>'+(({
  offline:tr('自动审核暂未完成，已转人工，无需重发。','自動審核未完成，已轉人工。','Automatic review unavailable. Queued for a moderator.'),
  unclear:tr('自动审核没能判断这条评论，已转人工。待审不代表违规。','自動審核未能判斷這則回覆，已轉人工。待審不代表違規。','Automatic review was inconclusive. A moderator will check your reply.'),
  material:tr('附带资料需要人工核对。','附帶資料需人工核對。','A moderator will check the attachment.'),
  context:tr('需要结合上下文判断，已转人工。','需結合上文判斷，已轉人工。','A moderator will check the context.')
 })[p.reason]||tr('等待管理员审核。','等待管理員審核。','Awaiting review.'))+'</small>';
 if(p.state==='visible'&&p.appeal==='publish')return '<small>'+tr('申诉通过，已恢复公开。','申訴通過，已恢復公開。','Appeal accepted. Published again.')+'</small>';
 if(p.state!=='hidden')return '';
 const why=p.reason==='staff'?tr('管理员已隐藏此内容。','管理員已隱藏內容。','Hidden by a moderator.'):tr('可能涉及攻击、诈骗或引流，尚未公开。','可能涉及攻擊、詐騙或引流，尚未公開。','Withheld for possible abuse or solicitation.');
 return '<div class="reviewNote">'+why+(p.appeal?(p.appeal==='open'?tr('申诉处理中。','申訴處理中。','Appeal pending.'):tr('复核后维持隐藏。','覆核後維持隱藏。','Appeal declined.')):
  `<button class="link" onclick="feedbackDialog('${p.id}',true)">${tr('申请复核','申請覆核','Appeal')}</button>`)+'</div>';
}
function notice(t){const m=modal.open?'message':'status';el(m).textContent=t;clearTimeout(toastTimer);toastTimer=setTimeout(()=>el(m).textContent='',4600)}
function dialog(title,markup){el('message').textContent='';el('modalTitle').textContent=title;panel.innerHTML=markup;if(!modal.open)modal.showModal();modal.scrollTop=0}
async function api(path,method='GET',data){
 const controller=new AbortController();
 const timer=setTimeout(()=>controller.abort(),method==='GET'?18000:30000);
 const failed=()=>tr('服务暂未响应，请稍后重试。','服務暫未回應，請稍後重試。','Service unavailable. Try again shortly.');
 try{
  const publicPath=path.startsWith('/api/public/');
  const r=await fetch(path.startsWith('/')?path:base+path,{method,signal:controller.signal,cache:'no-store',
   credentials:publicPath?'omit':'same-origin',
   headers:{...(publicPath?{}:{'X-BayLabor-Space':accountSpace}),...(data?{'Content-Type':'application/json'}:{})},
   body:data?JSON.stringify(data):undefined});
  const j=await r.json();
  if(!r.ok)throw Error(({...forumErrors,insufficient:tr('体验积分不足','體驗積分不足','Not enough trial points'),private:tr('请移除个人资料、公司名及链接','請移除個人資料、公司名及連結','Remove identifiers, company names and links'),limit:tr('今天提交次数已达上限','已達每日上限','Daily limit reached')})[j.detail]||tr('暂未完成，请检查内容或稍后重试','未完成，請核對內容或稍後重試','Could not complete. Please check and retry.'));
  return j;
 }catch(e){
  if(e.name==='AbortError'||e instanceof TypeError||e instanceof SyntaxError){
   if(path==='stories'&&method==='POST')throw Error(tr('未能确认发送结果。请先查看我的发布，避免重复提交。','未能確認傳送結果。請先查看我的發佈，以免重複提交。','Delivery unconfirmed. Check your posts before resending.'));
   throw Error(failed());
  }
  throw e;
 }finally{clearTimeout(timer)}
}
function starters(){
 const topics=['pay','coach','contract','career','coach'];
 const examples=publicCases().map(([link,date,title,story,steps,result,tip])=>({link,date,subject:title,situation:story,steps,outcome:result,tip}));
 examples.push(
 {subject:tr('央企月薪少两千，你会怎么选？','央企月薪少兩千，你會怎樣選？','Would you take less for a state-sector job?'),situation:tr('一个岗位离家近但要轮岗，另一个月薪高、常出差。你会先打听签约公司、年金归属，还是过去一年的实际外派天数？','一份近家但要輪崗，另一份月薪較高但要出差。你會先問簽約公司、年金歸屬還是外派天數？','One job is close to home but rotates locations. The other pays more with travel. What would you verify first?')},
 {subject:tr('谈离职方案时，哪句话让事情有了转机？','商討離職安排時，哪句說話帶來轉機？','What helped a difficult HR conversation?'),situation:tr('可以只分享沟通方法。请隐去公司、同事和具体案件编号。','只分享溝通方法便可，請隱去公司、同事及個案編號。','Share the approach, leaving out companies, names and case numbers.')});
 topics.push('contract','career','pay','other');
 examples.push(...discussionPrompts());
 return examples.map((p,i)=>({...p,topic:topics[i],id:String(i+1).padStart(24,'0'),editor:true,stamp:0}));
}
// Private sections keep their own filters and use only the current browser space.
const accountSpace=document.body.dataset.space||'guest';
const bookmarkKey=accountSpace==='guest'?'bay-star':'bay-star:'+accountSpace;
const draftKey='bay-forum-drafts.v1:'+accountSpace;
const isId=id=>typeof id==='string'&&/^[a-f0-9]{24}$/.test(id);
const privatePage=()=>page==='saved'||page==='mine';
const pageName=()=>['saved','mine',...Object.keys(tabs)].includes(location.hash.slice(1))?location.hash.slice(1):'hot';
let drafts=[],collection='all',mySection='',loaded=false,unavailable=false;
function readLocal(key){
 try{const value=JSON.parse(localStorage.getItem(key)||'[]');return Array.isArray(value)?value:[]}
 catch{return []}
}
function restoreShelf(){
 saved=new Set(readLocal(bookmarkKey).filter(isId));
 drafts=readLocal(draftKey).filter(d=>d&&isId(d.id)&&(!d.parent||isId(d.parent))&&Object.hasOwn(topics,d.topic));
}
function writeLocal(key,list){
 try{
  if(list.length)localStorage.setItem(key,JSON.stringify(list));else localStorage.removeItem(key);
  return true;
 }catch{
  notice(tr('此浏览器无法保存更改，请检查存储设置。','此瀏覽器無法儲存，請檢查設定。','Unable to save. Check browser storage.'));
  return false;
 }
}
restoreShelf();
window.addEventListener('storage',e=>{
 if(e.key===null||e.key===bookmarkKey||e.key===draftKey){restoreShelf();render()}
});
function openPage(next,push=true){
 navigation++;lens='all';threadModes.clear();
 if(privatePage()&&next==='cases')selected='all';
 if(push&&(next!==page||threadHash()))history.pushState(null,'','#'+next);
 page=next;el('search').value='';el('shelfSearch').value='';
 if(page==='saved')collection='all';
 if(page==='mine'&&loaded&&!mySection)mySection=defaultSection();
 render();window.scrollTo(0,0)
}
window.addEventListener('popstate',()=>{
 if(modal.open)modal.close();
 const id=threadHash();
 if(id)locateThread(id,false);else openPage(pageName(),false);
});
function defaultSection(){
 return drafts.length?'drafts':mine.some(x=>!x.parent)?'posts':mine.length?'replies':'drafts'
}
function pickShelf(k){
 if(page==='saved')collection=k;else mySection=k;
 el('shelfSearch').value='';render()
}
function showThread(id,push=true){
 if(push&&threadHash()!==id)history.pushState(null,'','#thread-'+id);
 opened.add(id);selected='all';openPage('hot',false);
 const node=el('p'+id);
 if(node)node.scrollIntoView({block:'start'});
}
function shelfNav(groups,current){
 el('shelfTabs').innerHTML=groups.map(([key,name,total])=>`<button aria-pressed="${key===current}" onclick="pickShelf('${key}')">${name}<span>${total}</span></button>`).join('');
}
function shelfHeader(nav){
 const library=page==='saved';
 document.body.classList.toggle('privateView',privatePage());
 el('shelf').hidden=!privatePage();
 if(!privatePage())return;
 el('shelf').className=page;
 el('shelfSymbol').innerHTML=icon(library?'saved':'create');
 el('shelfTitle').textContent=nav[page];
 el('shelfHint').textContent=library?
 tr('按收藏时间排序，仅在此浏览器保存。','按收藏時間排列，僅儲存在此瀏覽器。','Newest saves first. Stored in this browser.'):
 tr('管理草稿、跟进审核和讨论进展。','管理草稿、跟進審核和討論進展。','Edit drafts and follow your submissions.');
 el('shelfSearchBox').hidden=!library;
 el('shelfRefresh').hidden=library;
 el('shelfSearch').placeholder=tr('搜索收藏的标题、内容或话题','搜尋收藏的標題、內容或話題','Search saved items and topics');
 el('shelfSearch').setAttribute('aria-label',el('shelfSearch').placeholder);
 el('shelfAction').innerHTML=icon(library?'hot':'create')+(library?tr('看讨论','看討論','Feed'):tr('写一篇','寫一篇','Write'));
 el('shelfAction').onclick=()=>library?openPage('hot'):writePost();
}
function emptyShelf(title,hint,action,label){
 return `<div class="emptyShelf"><strong>${title}</strong><p>${hint}</p><button onclick="${action}">${label} →</button></div>`
}
function statusLine(){
 if(unavailable||shelfError||page==='mine'&&mineError)return '<div class="shelfInfo">'+tr('未能更新论坛内容。','未能更新論壇內容。','Could not refresh the forum.')+' <button onclick="refresh()">'+tr('重试','重試','Retry')+'</button></div>';
 if(!loaded||shelfRequest)return '<div class="shelfInfo">'+tr('正在同步…','正在同步…','Updating…')+'</div>';
 return '';
}
function renderSaved(publicRows){
 const byKey=new Map(publicRows.map(x=>[x.id,x]));
 const rows=[...saved].reverse().map(id=>byKey.get(id)||{id,missing:true});
 const cases=rows.filter(p=>p.link),talks=rows.filter(p=>!p.link&&!p.missing);
 const groups={all:rows,talks,cases};
 const q=forumQuery(el('shelfSearch').value);
 const items=groups[collection].filter(p=>{
  if(!q.length)return true;
  const body=forumTerms([p.subject,p.situation,p.steps,p.outcome,p.tip,topics[p.topic]].join(' '));
  return q.every(word=>body.includes(word));
 });
 shelfNav([['all',topics.all,rows.length],['talks',tabs.hot,talks.length],['cases',tr('案例','案例','Cases'),cases.length]],collection);
 const unsave=tr('取消收藏','取消收藏','Unsave');
 const empty=q.length?emptyShelf(tr('没有找到匹配的收藏','沒有相符收藏','No matching saves'),tr('试试岗位、合同或工资等关键词。','試試職位、合約或薪金等關鍵詞。','Try a different keyword.'),"pickShelf('all')",tr('查看全部收藏','查看全部收藏','See all saves')):
 collection==='cases'?emptyShelf(tr('还没收藏案例','尚未收藏案例','No saved cases'),tr('收藏感兴趣的案例，方便回来看处理经过。','收藏個案，方便重溫處理經過。','Save a case to return to its outcome.'),"openPage('cases')",tabs.cases):
 emptyShelf(collection==='all'?tr('还没有收藏','暫時沒有收藏','Nothing saved yet'):tr('还没收藏讨论','暫時沒有收藏討論','No saved discussions'),tr('在帖子或案例下点一下「收藏」，下次就能在这里找到。','在帖子或案例下點「收藏」，下次就可在這裏找到。','Tap Save on a discussion or case to find it here.'),"openPage('hot')",tr('去看看讨论','去看看討論','Explore discussions'));
 el('feed').innerHTML=statusLine()+(items.map(p=>{
  if(p.missing&&(!loaded||unavailable||shelfError||!shelfRows.has(p.id)))return '';
  const title=p.missing?tr('这条内容暂时无法查看','這項內容暫時無法查看','Item currently unavailable'):safe(p.subject);
  return `<article class="savedItem"><button class="savedRead" onclick="locateThread('${p.id}')">
   <small>${p.missing?'':(p.link?tr('案例研读','案例研讀','Case study'):tabs.hot)+' · '+topics[p.topic]}</small>
   <strong>${title}</strong><span>${safe(p.situation)}</span>
   ${p.missing?'':'<em>'+(p.link?tr('查看经过与结果','查看經過與結果','Read outcome'):tr('查看讨论','查看討論','Read discussion'))+' →</em>'}
   </button><button class="unstar" onclick="savePost('${p.id}')" aria-label="${unsave} · ${title}" title="${unsave}">${icon('saved')}</button></article>`;
 }).join('')||(items.length?'':empty));
}
function renderMine(publicRows){
 const posts=mine.filter(x=>!x.parent),repliesByMe=mine.filter(x=>x.parent);
 const groups={drafts,posts,replies:repliesByMe};
 const active=mySection||defaultSection();
 const names={drafts:tr('草稿','草稿','Drafts'),posts:tr('帖子','帖子','Posts'),replies:tr('回复','回覆','Replies')};
 shelfNav(Object.keys(groups).map(k=>[k,names[k],groups[k].length]),active);
 const drafting=active==='drafts',replying=active==='replies';
 const titles={drafts:tr('还没有草稿','暫時沒有草稿','No drafts yet'),posts:tr('还没有提交过帖子','還未提交帖子','No submissions yet'),replies:tr('还没参与讨论','尚未參與討論','No replies yet')};
 const tips={drafts:tr('点「写一篇」，随时存下你的经历，下次接着写。','點「寫一篇」，儲存經歷，下次繼續寫。','Start a post and save it to finish later.'),posts:tr('提交后可以在这里查看审核状态和大家的回应。','提交後可查看審核進度及大家的回應。','Follow moderation and responses to your posts here.'),replies:tr('在讨论下分享看法，这里会保留你回复过的原帖入口。','參與討論後，可在這裏重溫原帖。','After replying you can revisit the original discussion here.')};
 const empty=emptyShelf(titles[active],tips[active],replying?"openPage('hot')":'writePost()',replying?tr('浏览讨论','瀏覽討論','Browse discussions'):tr('写一篇','寫一篇','Write'));
 const info=loaded&&!enabled&&!unavailable?'<div class="shelfInfo">'+tr('暂未开放投稿和回复，草稿可保存在此浏览器。','投稿與回覆暫未開放，可將草稿儲存在此瀏覽器。','Submissions and replies are closed. You can save a draft in this browser.')+'</div>':'';
 const items=groups[active].map(p=>{
  const original=publicRows.find(x=>x.id===(p.parent||p.id)),pending=p.state!=='visible'||p.thread_hidden;
  const title=p.parent?tr('回复 · ','回覆 · ','Re: ')+(original?.subject||topics[p.topic]):p.subject||tr('未命名草稿','未命名草稿','Untitled draft');
  const state=drafting?tr('本机草稿','本機草稿','Local draft'):p.state==='hidden'||p.thread_hidden?tr('已隐藏','已隱藏','Hidden'):pending?tr('待审核','待審核','In review'):tr('已公开','已公開','Published');
  const detail=drafting||pending||p.parent?'':replyCount(p.id)+tr(' 条回复',' 則回覆',' replies');
  return `<article class="ownRow">
   <div class="ownMeta"><span class="${drafting?'draftState':pending?'pendingState':'liveState'}">${state}</span><small>${topics[p.topic]} · ${new Date(p.stamp*1000).toLocaleDateString(lang==='en'?'en':'zh-CN')}</small></div>
   <h2>${safe(title)}</h2><p>${safe(p.situation)}</p>
   ${!drafting?moderationNote(p)+attachment(p):''}
   <div class="ownActions">
   ${drafting?`<button onclick="editDraft('${p.id}')">${icon('create')}${tr('继续编辑','繼續編輯','Edit draft')}</button>`:
     original?`<button onclick="locateThread('${original.id}',true,'${p.parent&&!drafting?p.id:''}')">${p.parent?tr('查看原帖','查看原帖','Original post'):tr('跟进讨论','跟進討論','Follow thread')} ${detail}</button>`:
     `<button onclick="previewMine('${p.id}')">${tr('查看内容','查看內容','View submission')}</button>`}
   ${!p.parent?'<button type="button" data-private-id="'+safe(p.id)+'" data-draft="'+Number(drafting)+'">'+tr('私下问小湾','私下問小灣','Ask privately')+'</button>':''}
   <button class="removeOwn" onclick="removeMine('${p.id}',${drafting})">${drafting?tr('删除草稿','刪除草稿','Delete draft'):tr('撤回并删除','撤回並刪除','Withdraw')}</button></div></article>`
 }).join('');
 el('feed').innerHTML=statusLine()+info+(items||(!drafting&&(!loaded||unavailable)?'':empty));
}
// Private text goes through a single-use same-origin channel. No draft content in the URL.
function privatePreview(host,subject,situation){
 host.replaceChildren();
 const label=document.createElement('label'),text=document.createElement('textarea'),go=document.createElement('button');
 label.textContent=tr('仅带入下面的文字。请隐去个人信息。不会发布、附带资料或自动发送。','只帶入以下文字。請隱去個人資料。不會發佈、附加文件或自動傳送。','Review and redact this text. No attachments, publication or automatic submission.');
 text.rows=5;text.maxLength=1200;text.autocomplete='off';text.value=[subject,situation].filter(Boolean).join('\n');
 label.append(text);
 go.type='button';go.className='primary';go.id='privateGo';
 go.textContent=tr('同意带入新对话','同意帶入新對話','Use in a new chat');
 host.append(label,go);
 go.onclick=()=>{
  const value=text.value.trim();
  if(!value||value.length>1200||/sk-[a-z0-9_-]{12,}/i.test(value)){
   text.focus();notice(tr('请填写问题，并移除密钥。','請填寫問題，並移除密鑰。','Enter a question and remove any keys.'));return
  }
  if(!window.BroadcastChannel||!crypto.randomUUID){notice(tr('请手动复制到新对话。','請手動複製至新對話。','Copy the text into a new chat.'));return}
  const token='bay-draft-'+crypto.randomUUID(),channel=new BroadcastChannel(token);
  go.disabled=true;
  const close=()=>{clearTimeout(timer);channel.close();go.disabled=false};
  const timer=setTimeout(()=>{close();if(go.isConnected)notice(tr('转入超时，可重试或手动复制。','轉入逾時，可重試或手動複製。','Timed out. Retry or copy manually.'))},20000);
  channel.onmessage=e=>{
   if(e.data==='ready'&&modal.open&&text.isConnected&&text.value.trim()===value){
    channel.postMessage({text:value});close();host.replaceChildren();
   }
  };
  window.open(app+'#'+token,'_blank','noopener,noreferrer');
 };
}
el('feed').addEventListener('click',e=>{
 const b=e.target.closest('[data-private-id]');if(!b)return;
 const p=(b.dataset.draft==='1'?drafts:mine).find(x=>x.id===b.dataset.privateId&&!x.parent);
 if(!p)return;
 dialog(tr('私下问小湾','私下問小灣','Ask privately'),'<div id="privateReview"></div>');
 privatePreview(el('privateReview'),p.subject,p.situation);
});
function previewMine(id){
 const p=mine.find(x=>x.id===id);
 if(p)dialog(p.subject||tr('我的回复','我的回覆','My reply'),[p.situation,p.steps,p.outcome].filter(Boolean).map(s=>'<p>'+safe(s)+'</p>').join(''))
}
function updateDraft(id,next){
 const list=drafts.filter(d=>d.id!==id);
 if(next)list.unshift(next);
 if(!writeLocal(draftKey,list))return false;
 drafts=list;return true;
}
function editDraft(id){
 const d=drafts.find(x=>x.id===id);if(!d)return;
 writePost(d.parent,d.topic,d);
}
// Local index only. Query words are literal substrings, never HTML, regular
// expressions, URL parameters or API filters. Never index private or paid text.
function forumTerms(value){
 return value.normalize('NFKC').toLowerCase()
  .replace(/[\u200b-\u200f\ufeff]/gu,'')
  .replace(/拖欠工[资資]|欠薪|拖欠薪[资資金酬]|欠[发發]工[資资]|unpaid wages?|late pay/g,'欠工资')
  .replace(/月薪|底薪|工資|薪[金资資酬]|工钱|工錢|\bsalar(?:y|ies)\b|\bwages?\b/g,'工资')
  .replace(/加班[費费]|超時工作|超时工作|加班|\bovertime\b/g,'加班')
  .replace(/合約|合约|\bcontracts?\b/g,'合同')
  .replace(/離職|辞職|辭職|辞职|\bresign(?:ing|ation)?\b/g,'离职')
  .replace(/補發/g,'补发').replace(/勞動/g,'劳动').replace(/調解/g,'调解')
  .replace(/證據/g,'证据').replace(/記錄/g,'记录').replace(/赔償|賠償/g,'赔偿').replace(/補償/g,'补偿')
  .replace(/試用/g,'试用').replace(/轉正/g,'转正').replace(/週末/g,'周末')
  .replace(/面試/g,'面试').replace(/入職/g,'入职').replace(/雙休/g,'双休')
  .replace(/社會保險|社会保险/g,'社保').replace(/強積金|\bmpf\b/g,'强积金');
}
function forumQuery(text){
 return [...new Set(forumTerms(text.slice(0,100)).trim().split(/\s+/u).filter(Boolean))];
}
function searchDiscussion(p,words,matches){
 if(!words.length)return true;
 if(!p.editor&&p.state!=='visible')return false;
 const base=forumTerms([p.subject,p.situation,p.steps,p.outcome,p.tip,topics[p.topic],...(p.angles||[])].join(' '));
 const remaining=words.filter(word=>!base.includes(word));
 if(!remaining.length)return true;
 // A topic and one of its replies can together satisfy a query. Require one
 // reply to contain the remaining terms, not a mix of unrelated comments.
 const found=replies(p.id).find(r=>{
  if(r.state!=='visible')return false;
  const body=forumTerms(r.situation);
  return remaining.every(word=>body.includes(word));
 });
 if(found)matches.set(p.id,found.id);
 return !!found;
}
function showSearchReply(id,reply){
 threadModes.set(id,'all');opened.add(id);render();
 const item=el('reply'+reply);
 if(item){
  item.tabIndex=-1;item.focus({preventScroll:true});item.scrollIntoView({block:'center'});
 }
}
function searchSummary(words,n){
 const node=el('forumSearchNote');
 node.hidden=privatePage()||page==='notes'||!words.length;
 node.replaceChildren();
 if(node.hidden)return;
 const info=document.createElement('span'),clear=document.createElement('button');
 info.textContent=n+tr(' 条匹配 · 仅查已加载的公开帖子和回复',' 則符合 · 只搜尋已載入的公開帖文及回覆',' matches · Loaded public posts and replies only');
 clear.type='button';clear.textContent=tr('清空搜索','清除搜尋','Clear search');
 clear.onclick=()=>{el('search').value='';render();el('search').focus()};
 node.append(info,clear);
}
function render(){
 const nav={hot:tr('看讨论','看討論','Feed'),saved:tr('我的收藏','我的收藏','Saved'),mine:tr('我的发布','我的發佈','Posts'),wallet:tr('我的积分','我的積分','Points')};
 const links=Object.entries(nav).map(([k,v])=>`<button class="${page===k?'on':''}" aria-current="${page===k?'page':'false'}" onclick="${k==='wallet'?'walletPage()':"openPage('"+k+"')"}">${icon(k)}${v}</button>`).join('');
 el('rail').innerHTML=links+'<button class="primary" onclick="writePost()">'+icon('create')+tr('发起讨论','發起討論','New post')+'</button>';
 el('bottom').innerHTML=links;
 shelfHeader(nav);
 searchSummary([],0);
 const cards=starters(),rows=posts.filter(x=>!x.parent);
 let list=[...rows,cards[5],cards[3],cards[0],cards[6],cards[4],cards[7],cards[1],cards[8],cards[2]];
 el('lensBar').hidden=privatePage()||page==='notes'||page==='cases';
 const earlier=el('earlier');
 earlier.hidden=page==='mine'?!beforeMine||mySection==='drafts':!beforePost||el('lensBar').hidden;
 earlier.textContent=page==='mine'?tr('加载更早的发布','載入較早的發佈','Load older submissions'):tr('加载更早的讨论和回复','載入較早的討論和回覆','Load earlier discussions and replies');
 if(privatePage()){
  fillShelf(list);
  const shelf=list.concat([...shelfRows.values()].filter(Boolean));
  return page==='saved'?renderSaved(shelf):renderMine(shelf);
 }
 el('tabs').innerHTML=Object.entries(tabs).map(([k,v])=>`<button onclick="openPage('${k}')" class="${page===k?'on':''}">${v}</button>`).join('')+'<button onclick="findPost()" aria-label="Search">'+icon('search')+'</button>';
 el('topics').innerHTML=Object.entries(topics).map(([k,v])=>`<button class="${k===selected?'on':''}" onclick="selected='${k}';render()">${v}</button>`).join('');
 el('topics').hidden=page==='notes';
 if(page==='cases')list=cards.filter(x=>x.link);
 if(page==='latest')list.sort((a,b)=>last(b)-last(a));
 const query=forumQuery(el('search').value),found=new Map();
 const match=p=>(selected==='all'||p.topic===selected)&&searchDiscussion(p,query,found);
 const empty='<div class="blank">'+tr('这里还没有相关帖子。可以发个问题，邀请大家分享做法。','這裏還未有相關帖子。歡迎提問。','Nothing here yet. Start a discussion.')+'</div>';
 if(page==='notes'){
  const items=reads(),offset=Math.floor(Date.now()/21600000)%items.length;
  el('feed').innerHTML=[...items.slice(offset),...items.slice(0,offset)].map(([q,v])=>'<article class="read"><small>'+tr('小湾手记','小灣手記','Field notes')+'</small><h2>'+q+'</h2><p>'+v+'</p></article>').join('')+'<article class="read"><a href="'+new URL('/guides',app).href+'?lang='+lang+'">'+tr('更多指南','更多指南','More guides')+' ↗</a></article>';return;
 }
 const hits=list.filter(match);
 if(!el('lensBar').hidden)renderLenses(hits);
 const visible=el('lensBar').hidden?hits:hits.filter(p=>inLens(p,lens));
 searchSummary(query,visible.length);
 el('feed').innerHTML=(!loaded||unavailable?statusLine():'')+(visible.map(p=>postView(p,found.get(p.id))).join('')||empty);
}
function replies(id){return posts.filter(x=>x.parent===id)}
function myPending(id,thread){
 if(unavailable)return [];
 return mine.filter(r=>r.parent===id&&r.state==='pending'&&!r.thread_hidden&&!thread.some(x=>x.id===r.id));
}
function last(p){return Math.max(p.stamp,threadStats[p.id]?.latest||0,...replies(p.id).map(r=>r.stamp))}
function where(k){return app+({contract:'#verify',career:'#offer',pay:'#paycheck',coach:'#coach'}[k]||'')}
function attachment(p){
 if(!p.size||p.thread_hidden||p.state!=='visible')return '';
 const unlocked=!p.price||mine.some(x=>x.id===p.id)||wallet.unlocked?.includes(p.id);
 return `<button class="link" onclick="readFile('${p.id}',${unlocked?0:p.price})">${tr('查看资料','查看資料','Read attachment')} · ${p.size} ${tr('字','字','chars')}${unlocked?'':' · '+p.price+tr(' 体验积分',' 體驗積分',' trial points')}</button>`;
}
function postView(p,replyHit){
 const id=p.id,t=p.topic,thread=replies(id),expanded=opened.has(id);
 const pending=myPending(id,thread),total=replyCount(id);
 const name=p.editor?(p.link?tr('案例研读','案例研讀','Case notes'):tr('小湾提问','小灣提問','Open question')):tr('湾友 ','灣友 ','Peer ')+safe(p.author);
 const desc=p.editor?(p.link?tr('最高人民法院','最高人民法院','SPC')+' · '+p.date:tr('编辑话题','編輯話題','Editorial')):tr('个人自述','個人自述','Personal account')+' · '+new Date(p.stamp*1000).toLocaleDateString();
 const info=(title,body)=>body?'<b>'+title+'</b><p>'+safe(body)+'</p>':'';
 return `<article class="post" id="p${id}"><div class="face ${t}">${p.editor?icon(p.link?'saved':'hot'):safe(p.author[0])}</div>
 <div><div class="intro"><b>${name}</b><small>${desc}</small>${linkControl(id)}${flagButton(p)}</div>
 <h2>${safe(p.subject||tr('我的回复','我的回覆','My reply'))}</h2><p>${safe(p.situation)}</p>
 ${anglesHTML(p,thread)}
 ${replyHit&&isId(replyHit)?`<button class="threadFlag" onclick="showSearchReply('${id}','${replyHit}')">${tr('查看匹配的回复','查看符合的回覆','View matching reply')} →</button>`:''}
 <span class="tag"># ${topics[t]}</span>
 ${p.steps||p.outcome?`<details ${expanded||page==='cases'?'open':''}><summary>${tr('经过与结果','經過與結果','Steps and outcome')}</summary>
 ${info(tr('怎么处理','怎樣處理','What happened next'),p.steps)}${info(tr('最后怎样了','結果如何','Outcome'),p.outcome)}${info(tr('值得借鉴','值得參考','Takeaway'),p.tip)}
 ${p.link?'<a target="_blank" rel="noopener noreferrer" href="'+p.link+'">'+tr('核对原文','核對原文','Original')+' ↗</a>':''}</details>`:''}
 ${attachment(p)}
 <div class="act"><button onclick="${total||pending.length?`toggleThread('${id}')`:`writePost('${id}','${t}')`}">${icon('reply')}${total||(pending.length?'':tr('写评论','寫回覆','Reply'))}${pending.length?(total?' · ':'')+tr('我的待审','我的待審','My pending')+' '+pending.length:''}</button>
 <button class="${saved.has(id)?'on':''}" onclick="savePost('${id}')">${icon('saved')}${saved.has(id)?tr('已收藏','已收藏','Saved'):tr('收藏','收藏','Save')}</button>
 <a href="${where(t)}" rel="noreferrer">${toolLabel(t)} ↗</a></div>
 <div id="thread${id}" class="thread">${expanded?threadHTML(p,thread):''}</div></div></article>`
}
function threadHTML(p,thread){
 const privateRows=myPending(p.id,thread).map(r=>`<div class="reply pendingReply" id="reply${r.id}">
  <small><b>${tr('待审核','待審核','In review')}</b> · ${tr('仅自己可见','僅自己可見','Only you can see this')}</small>
  <p>${safe(r.situation)}</p>${moderationNote(r)}
  <button class="link" onclick="checkReply('${p.id}','${r.id}')">${tr('刷新状态','重新整理狀態','Refresh status')}</button></div>`).join('');
 return privateRows+discussionReplies(p,thread);
}
async function checkReply(parent,id){
 await refresh();
 if(unavailable)return;
 threadModes.set(parent,'all');
 await locateThread(parent);
 const row=el('reply'+id);
 if(row)row.scrollIntoView({block:'center'});
 else{mySection='replies';openPage('mine')}
}
function toggleThread(id){
 if(opened.has(id)){
  opened.delete(id);
  if(threadHash()===id)history.replaceState(null,'','#'+page);
  render();return;
 }
 opened.add(id);render();el('thread'+id)?.scrollIntoView({block:'nearest'});
 if(replyCount(id)>replies(id).length&&!threadCursors.has(id))updateThread(id);
}
function savePost(id){
 const list=new Set(saved),remove=list.has(id);
 if(remove)list.delete(id);else list.add(id);
 if(!writeLocal(bookmarkKey,[...list]))return;
 saved=list;render();
 notice(remove?tr('已取消收藏','已取消收藏','Removed from saves'):tr('已加入我的收藏','已加入我的收藏','Saved'));
}
function findPost(){
 if(page==='notes')openPage('hot');
 const field=el('search');
 if(window.matchMedia('(max-width:740px)').matches){
  el('tabs').after(field);field.classList.add('inlineSearch');
 }
 field.focus();field.scrollIntoView({block:'nearest'});
}
async function refresh(){
 if(hold)await hold;
 if(hold)return hold;
 hold=loadForum();
 try{await hold}finally{hold=false}
}
async function loadWallet(){
 const task=walletTask=api('community-wallet');
 try{
  const data=await task;
  if(task===walletTask){wallet=data;walletError=false}
 }catch{if(task===walletTask)walletError=true}
 finally{if(task===walletTask)walletTask=null}
}
async function loadForum(){
 // Wallet latency or failure cannot block public posts, replies or submissions.
 loadWallet();
 const [feed,own]=await Promise.allSettled([api('/api/public/community'),api('stories')]);
 unavailable=feed.status!=='fulfilled'||!Array.isArray(feed.value?.posts);
 mineError=own.status!=='fulfilled'||!Array.isArray(own.value?.posts);
 if(!mineError){mine=own.value.posts;beforeMine=own.value.before||''}
 if(!unavailable){
  const a=feed.value;
  loaded=true;resetFeed(a);
  enabled=a.enabled;instantAvailable=!!a.instant;semanticAvailable=!!a.semantic;
  el('ask').innerHTML=icon('more')+' '+(enabled?tr('发个问题','發個問題','Ask a question'):tr('写个草稿','撰寫草稿','Draft a question'));
 }
 render();
}
function writePost(parent='',t=selected,editing=null){
 const replyingTo=parent&&[...starters(),...posts].find(x=>x.id===parent)?.subject;
 const hint=tr('新话题和资料由管理员审核后公开。想回复已有讨论，请在原帖下点「写评论」。请隐去身份信息。','新話題和資料由管理員審核後公開。回覆討論請在原帖下點「寫回覆」。請隱去身份。','New topics and attachments need moderator approval. To reply, use Reply on the original post. Remove identifiers.');
 const field=(id,name,n,h=2)=>'<label>'+name+'<textarea id="'+id+'" rows="'+h+'" maxlength="'+n+'"></textarea></label>';
 dialog(parent?tr('说说你的看法','說說你的看法','Reply'):tr('发起讨论','發起討論','Start a discussion'),`${replyingTo?'<div class="replyTo">'+safe(replyingTo)+'</div>':parent?'':'<small>'+hint+'</small>'}<form id="draft">
 ${parent?'':'<select id="topic">'+Object.entries(topics).slice(1).map(([k,v])=>'<option value="'+k+'" '+(t===k?'selected':'')+'>'+v+'</option>').join('')+'</select>'+field('subject',tr('你想问什么？','你想問甚麼？','Your question'),70,1)}
 ${field('situation',parent?tr('回复或后续进展','回覆或進展','Your reply or update'):tr('发生了什么？','發生了甚麼？','What happened?'),500,4)}
 ${parent?'':'<details><summary>'+tr('补充经过和结果（可选）','補充經過及結果（選填）','Optional timeline')+'</summary>'+field('steps',tr('我试过的办法','我試過的方法','What I tried'),500)+field('outcome',tr('目前的进展','目前進展','Outcome so far'),300)+'</details>'}
 <details id="attach"><summary>${tr('附一份原创资料（可选）','附原創資料（選填）','Attach original work')}</summary>
 <small>${tr('可以分享清单、提纲或模板。仅纯文字或 UTF-8 TXT，30 到 12,000 字。','只支援文字或 UTF-8 TXT，30 至 12,000 字。','Plain text or UTF-8 TXT, 30–12,000 characters.')}</small>
 <input type="file" id="upload" accept=".txt,text/plain">
 ${field('material',tr('资料正文','資料內容','Resource text'),12000,4)}
 <label>${tr('体验积分 · 0 为免费，上限 30','體驗積分 · 0 為免費，上限 30','Trial points · 0 for free, max 30')}<input type="number" id="price" min="0" max="30" value="0"></label>
 <label><input id="original" type="checkbox"> ${tr('原创且有权分享，已删除隐私和商业秘密。积分无现金价值。','原創且可分享，已刪除私隱和商業秘密。積分無現金價值。','I own this work and removed confidential information. Points have no cash value.')}</label></details>
 <small id="draftHint">${tr('点「存草稿」会将文字和资料正文保存在此浏览器。共用设备请勿保存。','按「存草稿」會把文字與資料正文儲存在此瀏覽器。共用裝置請勿儲存。','Saving stores your draft and resource text in this browser. Avoid shared devices.')}</small>
 <div id="quickNotice" hidden><small>${enabled&&instantAvailable?
  tr('常见短评自动审核，需核实的内容转人工。发送即同意公开，请隐去身份信息。','常見短評自動審核，需核實的內容轉人工。發送即同意公開，請隱去身份資料。','Common replies are checked automatically. Others go to a moderator. Sending means you agree to publish. Remove identifiers.'):
  tr('当前需人工审核。发送即同意审核后公开，请隐去身份信息。','現時需人工審核。發送即同意審核後公開，請隱去身份資料。','Replies need manual approval. Sending means you agree to publication after review. Remove identifiers.')}</small>
 ${semanticAvailable?'<label><input type="checkbox" id="allowAI"> '+tr('允许平台将这条评论交给 DeepSeek 辅助审核（可选）','允許平台將此回覆交給 DeepSeek 輔助審核（可選）','Allow DeepSeek to help review this comment (optional)')+'</label>':''}</div>
 <div class="row draftActions"><button id="saveDraft" type="button">${tr('存草稿','存草稿','Save draft')}</button><button type="button" onclick="copyDraft()">${tr('复制草稿','複製草稿','Copy draft')}</button><button type="submit" class="primary">${tr('预览','預覽','Preview')}</button></div></form><div id="preview" hidden></div>`);
 const form=el('draft'),preview=el('preview');
 if(!parent){
  const toggle=document.createElement('button'),host=document.createElement('div');
  toggle.id='privateAsk';toggle.type='button';toggle.textContent=tr('不公开，私下问小湾','不公開，私下問小灣','Ask privately instead');
  toggle.onclick=()=>{
   if(host.firstChild){host.replaceChildren();return}
   privatePreview(host,el('subject').value.trim(),el('situation').value.trim());
   host.scrollIntoView({block:'nearest'});
  };
  form.after(toggle,host);
 }
 if(editing){
  for(const key of ['subject','situation','steps','outcome','material','price'])if(el(key))el(key).value=editing[key]??'';
  if(editing.material)el('attach').open=true;
  if(editing.steps||editing.outcome)el('steps').closest('details').open=true;
 }
 const val=k=>el(k)?.value.trim()||'';
 const read=()=>({parent,topic:parent?t:val('topic'),subject:val('subject'),situation:val('situation'),steps:val('steps'),outcome:val('outcome'),material:val('material'),price:Number(val('price'))});
 const local=document.createElement('section');
 local.id='postCheck';local.hidden=true;local.tabIndex=-1;
 local.setAttribute('aria-live','polite');
 const fieldNames={
  subject:tr('标题','標題','Title'),situation:tr('正文','正文','Message'),
  steps:tr('已试办法','已試方法','What I tried'),outcome:tr('进展','進展','Outcome'),
  material:tr('资料正文','資料內容','Resource')
 };
 const checkBtn=document.createElement('button');
 checkBtn.type='button';checkBtn.id='checkDraft';
 checkBtn.textContent=tr('本机检查草稿','本機檢查草稿','Check draft on device');
 checkBtn.setAttribute('aria-controls','postCheck');
 form.querySelector('.draftActions').prepend(checkBtn);
 form.after(local);
 const resultFor=data=>window.reviewForumPost(data,lang);
 // The checker returns Unicode offsets in trimmed values. Textarea selections
 // take UTF-16 offsets and include the original indent. Never quote the match.
 function jumpToIssue(data,{field,start,end}){
  const node=el(field),characters=Array.from(data[field]);
  const indent=node.value.length-node.value.trimStart().length;
  const from=indent+characters.slice(0,start).join('').length;
  const to=from+characters.slice(start,end).join('').length;
  const lines=node.value.slice(0,from).split('\n'),line=lines.length;
  const column=Array.from(lines[line-1]).length+1;
  const button=document.createElement('button');button.type='button';
  button.textContent=fieldNames[field]+' · '+tr('第'+line+'行第'+column+'字','第'+line+'行第'+column+'字','Line '+line+', col '+column)+' ↗';
  button.onclick=()=>{
   if(node.value.trim()!==data[field]){form.oninput();return}
   const details=node.closest('details');if(details)details.open=true;
   node.focus({preventScroll:true});node.setSelectionRange(from,to);
   node.scrollIntoView({block:'center'});
  };
  return button;
 }
 function checkGuide(result){
  const guide=document.createElement('details');guide.className='checkGuide';
  const heading=document.createElement('summary');
  heading.textContent=tr('改写示例和审核流程','改寫示例及審核流程','Examples & review process');
  const example=document.createElement('blockquote');
  const payment=result.categories.some(x=>x==='solicitation'||x==='deposit_request');
  const incident=result.categories.some(x=>x==='context'||x==='abuse');
  example.textContent=payment?
   tr('招聘方要求我上班前先付款。我还没付款，应该如何核实？','招聘方要求我上班前先付款。我還未付款，應如何核實？','A recruiter wants me to pay before starting. I have not paid. How can I check this request?'):
   incident?tr('同事在工作群里辱骂我。我保留了聊天记录，可以向谁反映？','同事在工作群組辱罵我。我保留了對話紀錄，可以向誰反映？','A colleague insulted me in a work chat. I kept the messages. Who can I speak to?'):
   tr('上月少发了两天工资。我有工资单和考勤记录，怎样核对？','上月少發了兩天工資。我有糧單和出勤紀錄，怎樣核對？','Two days of pay are missing. I have my payslip and time records. How can I check them?');
  const intro=document.createElement('small');
  intro.textContent=tr('以下为虚构示例。请按真实经历改写，再检查一次。','以下為虛構示例。請按真實經歷改寫，再檢查一次。','Fictional example. Use your own facts and check again after editing.');
  const process=document.createElement('p');
  process.textContent=tr('提交或发送后，服务器会再次检查。管理员审核新话题、资料和需核实的回复。可到「我的发布」查看进度，未公开时可申请复核。','提交或發送後，伺服器會再次檢查。管理員審核新話題、資料及需核實的回覆。可到「我的發佈」查看進度，未公開時可申請覆核。','The server checks posts when you submit or send them. Moderators review new topics, resources and flagged replies. Track progress in Posts and appeal a withheld post there.');
  const stamp=document.createElement('small');stamp.className='checkVersion';
  stamp.textContent=tr('本机规则版本','本機規則版本','On-device rules')+' · '+result.policy_id;
  guide.append(heading,intro,example,process,stamp);
  return guide;
 }
 function showCheck(data,result,displayText=false){
  const level=result.decision;
  local.hidden=false;local.dataset.level=level;local.dataset.policy=result.policy_id;
  const title={
   block:tr('请先修改标记内容','請先修改標記內容','Edit the marked sections first'),
   review:tr('建议补充背景，提交后人工审核','建議補充背景，提交後人工審核','Add context for a human moderator'),
   clear:tr('未发现常见风险','未發現常見風險','No common risks detected')
  }[level];
  local.innerHTML='<strong>'+title+'</strong><small>'+
    tr('本机检查，未上传。结果仅供参考。','本機檢查，未上傳。結果只供參考。','Checked on this device. Nothing uploaded. This is a preliminary check.')+
    '</small>';
  if(result.findings.length){
   const hint=document.createElement('small');
   hint.textContent=tr('点击位置选中原文。每类先标一处，修改后请复查。','按位置選取原文。每類先標一處，修改後請覆查。','Select a location to edit. One match per issue and field is shown. Check again after editing.');
   local.append(hint);
  }
  result.suggestions.forEach((suggestion,index)=>{
   const item=document.createElement('div');item.className='checkIssue';
   item.textContent=suggestion;
   const buttons=document.createElement('div');buttons.className='checkFields';
   for(const match of result.findings){
    if(match.category===result.categories[index])buttons.append(jumpToIssue(data,match));
   }
   if(buttons.childElementCount)item.append(buttons);
   local.append(item);
  });
  local.append(checkGuide(result));
  if(displayText&&level==='clear'){
   const part=document.createElement('div');part.className='localText';
   for(const key of Object.keys(fieldNames)){
    if(!data[key])continue;
    const heading=document.createElement('b'),text=document.createElement('p');
    heading.textContent=fieldNames[key];text.textContent=data[key];part.append(heading,text);
   }
   local.append(part);
  }
  if(displayText||level==='block'){
   preview.hidden=true;preview.replaceChildren();
   local.focus({preventScroll:true});local.scrollIntoView({block:local.offsetHeight>modal.clientHeight-90?'start':'nearest'});
  }
 }
 checkBtn.onclick=()=>{
  const data=read();
  if(!Object.keys(fieldNames).some(key=>data[key])){
   notice(tr('请先填写草稿。','請先填寫草稿。','Write a draft first.'));return;
  }
  showCheck(data,resultFor(data),true);
 };
 el('saveDraft').onclick=()=>{
  const data=read();
  const result=resultFor(data);
  if(result.decision==='block')return showCheck(data,result);
  if(![data.subject,data.situation,data.steps,data.outcome,data.material].some(Boolean)){
   notice(tr('先写点内容再保存吧','請先輸入內容','Write something first'));return;
  }
  const id=editing?.id||Array.from(crypto.getRandomValues(new Uint8Array(12)),n=>n.toString(16).padStart(2,'0')).join('');
  if(!updateDraft(id,{...data,id,stamp:Math.floor(Date.now()/1000)}))return;
  modal.close();mySection='drafts';openPage('mine');
  notice(tr('草稿已存到此浏览器','草稿已儲存至此瀏覽器','Draft saved in this browser'));
 };
 const sendButton=form.querySelector('[type=submit]'),quick=()=>!!parent&&!val('material')&&!Number(val('price'));
 form.oninput=()=>{
  local.hidden=true;local.replaceChildren();
  preview.hidden=true;preview.replaceChildren();
  el('quickNotice').hidden=!quick();el('draftHint').hidden=quick();
  sendButton.textContent=quick()?tr('发送评论','發送回覆','Send reply'):tr('提交前预览','提交前預覽','Preview for submission');
 };
 form.oninput();
 if(parent)el('situation').focus();
 let busy=false;
 const send=async(obj,btn)=>{
  if(busy)return;
  const current=read();
  if(Object.keys(current).some(key=>obj[key]!==current[key])||obj.original!==el('original').checked){
   form.oninput();notice(tr('草稿已更改，请重新预览。','草稿已更改，請重新預覽。','Draft changed. Preview it again.'));return;
  }
  const result=resultFor(current);
  if(result.decision==='block')return showCheck(current,result);
  if(result.decision==='review')obj.semantic=false;
  busy=true;const label=btn.textContent;
  const controls=[...form.querySelectorAll('textarea,input,button,select'),btn].filter(c=>!c.disabled);
  controls.forEach(c=>c.disabled=true);btn.textContent=tr('发送中…','發送中…','Sending…');
  try{
   const result=await api('stories','POST',obj);
   if(!form.isConnected||!modal.open)return;
   const clean=!editing||updateDraft(editing.id,null);
   modal.close();await refresh();
   if(['visible','pending'].includes(result.state)&&parent&&!unavailable){
    threadModes.set(parent,'all');
    await locateThread(parent);
    const row=el('reply'+result.id);
    if(row){row.classList.add('justSent');row.scrollIntoView({block:'center'})}
    else{mySection='replies';openPage('mine')}
    notice(result.state==='visible'?tr('评论已公开','回覆已公開','Reply published'):tr('已收到，待审核期间仅自己可见。','已收到，待審期間僅自己可見。','Received. Only you can see it until approved.'));
   }else{
    mySection=parent?'replies':'posts';openPage('mine');
    notice(result.state==='visible'?tr('评论已公开，列表暂未更新。','回覆已公開，列表暫未更新。','Reply published. The list is still updating.'):
     result.state==='hidden'?tr('评论未公开，可以申请复核。','回覆未公開，可以申請覆核。','Not published. You may appeal.'):tr('已提交，等待管理员审核。','已提交，等待管理員審核。','Submitted for moderator review.'));
   }
   if(!clean)notice(tr('已提交，未能移除本机草稿','已提交，未能移除本機草稿','Submitted. Could not remove local draft.'));
  }catch(err){if(form.isConnected)notice(err.message)}
  finally{busy=false;controls.forEach(c=>c.disabled=false);btn.textContent=label}
 };
 el('upload').onchange=async e=>{
  const file=e.target.files[0];if(!file)return;
  if(!/\.txt$/i.test(file.name)||file.size>50000){notice('UTF-8 TXT · ≤ 50 KB');return}
  const raw=await file.text();if(raw.length>12000||raw.includes('\uFFFD')){notice('UTF-8 TXT · ≤ 12000');return}
  if(form.isConnected){el('material').value=raw;form.oninput()}
 };
 form.onsubmit=async e=>{
  e.preventDefault();
  const obj={...read(),original:el('original').checked,consent:true};
  const result=resultFor(obj);
  if(result.decision==='block')return showCheck(obj,result);
  if(quick()){
   if([...obj.situation].length<2){notice(tr('评论至少 2 个字','回覆至少 2 個字','Write at least 2 characters'));return}
   obj.instant=true;
   if(result.decision==='clear')return send({...obj,semantic:!!el('allowAI')?.checked},sendButton);
  }
  if(!obj.instant&&(obj.situation.length<6||!parent&&obj.subject.length<3)){notice(tr('标题至少 3 字，正文至少 6 字','標題至少 3 字，內容至少 6 字','Title ≥ 3, body ≥ 6 characters'));return}
  if((obj.material||obj.price)&&(!obj.original||obj.material.length<30)){notice(tr('请检查资料字数和原创声明','請檢查字數和原創聲明','Check resource length and rights'));return}
  showCheck(obj,result);
  preview.hidden=false;
  const summary=result.decision==='review'?
    '<p>'+tr('请在上方确认原文。提交后管理员可以查看全文。','請在上方確認原文。提交後管理員可以查看全文。','Check the original text above. Moderators can see the full text after submission.')+'</p>':
    '<b>'+safe(obj.subject||tr('回复','回覆','Reply'))+'</b><p>'+safe([obj.situation,obj.steps,obj.outcome].filter(Boolean).join('\n\n'))+'</p>';
  preview.innerHTML=summary+
    (obj.material?'<small>TXT · '+obj.material.length+' / '+obj.price+tr(' 体验积分',' 體驗積分',' trial points')+'</small>':'')+
    (enabled?'<label><input id="consent" type="checkbox"> '+tr('我已去除身份信息，同意审核后公开。','已刪除身份資料，同意審核後公開。','I removed identifiers and consent to publication after review.')+'</label><button class="primary" id="submit" disabled>'+tr('提交审核','提交審核','Submit for review')+'</button>':'<p class="warn">'+tr('暂未开放投稿，可点「存草稿」稍后继续。内容未上传。','投稿暫未開放，請先儲存草稿。內容未上傳。','Posting is closed. Save a draft to continue later. Nothing was sent.')+'</p>');
  local.focus({preventScroll:true});local.scrollIntoView({block:'nearest'});if(!enabled)return;
  el('consent').onchange=e=>el('submit').disabled=!e.target.checked;
  el('submit').onclick=e=>send(obj,e.target);
 };
}
async function copyDraft(){try{await navigator.clipboard.writeText([...panel.querySelectorAll('textarea')].map(x=>x.value).filter(Boolean).join('\n\n'));notice(tr('已复制','已複製','Copied'))}catch{notice(tr('请手动复制','請手動複製','Please copy manually'))}}
function removeMine(id,draft=false){
 const entry=(draft?drafts:mine).find(x=>x.id===id);if(!entry)return;
 const label=draft?tr('删除草稿','刪除草稿','Delete draft'):tr('撤回并删除','撤回並刪除','Withdraw');
 const note=draft?tr('将从此浏览器删除这份草稿，无法恢复。','將從此瀏覽器刪除草稿，無法復原。','This permanently removes the draft from this browser.'):
 tr('此内容及其回复将被删除，相关资料将下架并退回体验积分。','此內容及回覆將移除，相關資料將下架並退回體驗積分。','This removes the submission, replies and attachments and refunds trial points.');
 dialog(label,`<strong>${safe(entry.subject||entry.situation.slice(0,50))}</strong><p>${note}</p>
  <div class="row"><button onclick="modal.close()">${tr('取消','取消','Cancel')}</button><button id="removeConfirmed">${label}</button></div>`);
 el('removeConfirmed').onclick=async e=>{
  const btn=e.currentTarget;btn.disabled=true;
  try{
   if(draft){if(!updateDraft(id,null))return}
   else{await api('stories/'+id,'DELETE');await refresh()}
   modal.close();render();notice(tr('已删除','已刪除','Deleted'))
  }catch(err){notice(err.message)}finally{btn.disabled=false}
 };
}
async function readFile(id,price){
 if(price&&!confirm(tr('用 '+price+' 体验积分解锁？优先使用奖励积分，重复打开不再扣除。','使用 '+price+' 體驗積分解鎖？重開不再扣除。','Unlock for '+price+' trial points? No repeat charge.')))return;
 try{
  const data=await api('material/'+id,'POST');
  dialog(tr('共享资料','共享資料','Shared resource'),'<div id="materialBody"></div><button class="primary" id="download">'+tr('保存 TXT','儲存 TXT','Download TXT')+'</button>');
  el('materialBody').textContent=data.text;
  el('download').onclick=()=>{
   const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([data.text],{type:'text/plain;charset=utf-8'}));a.download='BayLabor-note.txt';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  };await loadWallet();render();
 }catch(err){notice(err.message)}
}
async function pointAction(k){
 try{await api('community-wallet/'+k,'POST');await refresh();walletPage()}catch(e){notice(e.message)}
}
async function walletPage(){
 if(walletTask)await walletTask.catch(()=>{});
 if(walletError){
  dialog(tr('交流积分','交流積分','Community points'),'<p>'+tr('积分暂时无法读取，仍可正常浏览和发言。','積分暫時無法讀取，仍可瀏覽及留言。','Points are temporarily unavailable. Discussions still work.')+'</p><button class="primary" id="retryPoints">'+tr('重试','重試','Retry')+'</button>');
  el('retryPoints').onclick=async e=>{const button=e.currentTarget;button.disabled=true;await loadWallet();if(button.isConnected&&modal.open)walletPage()};return;
 }
 const w=wallet;
 dialog(tr('交流积分 · 模拟体验','交流積分 · 模擬體驗','Community points · Demo'),`<p>${tr('不收真钱，不能兑换现金。访客积分仅用于当前浏览器，服务重建可能清空记录。','不收費，不能兌現。訪客和示範紀錄可能重設。','No real money or cash value. Guest and demo records may reset.')}</p>
 <div class="notice">${tr('奖励积分','獎勵積分','Rewards')} <b>${w.bonus||0}</b>　${tr('模拟充值','模擬充值','Test credits')} <b>${w.credit||0}</b></div>
 <p>${tr('按北京时间，每日签到 +1。每天首次通过审核且回复他人满 6 个字可得 2 积分，问候和测试除外。同网络每天最多奖励 3 人。','按北京時間，每日簽到 +1。每日首次審核通過且回覆他人滿 6 字可得 2 分，問候和測試除外。同網絡每日最多 3 人。','Beijing time. Check in for 1 point. First approved reply to another person with 6 letters or digits earns 2 points, up to 3 people per network daily. Greetings and tests are excluded.')}</p>
 <div class="row"><button class="primary" id="checkin" onclick="pointAction('checkin')" ${w.checked?'disabled':''}>${w.checked?tr('已签到','已簽到','Checked in'):tr('今日签到 +1','今日簽到 +1','Check in +1')}</button>
 <button onclick="pointAction('trial')" ${w.trial?'disabled':''}>${tr('模拟充值 +10','模擬充值 +10','Test top-up +10')}</button></div>
 <h3>${tr('作者体验收益','作者體驗收益','Simulated earnings')} · ${w.earned||0}</h3>
 <p>${tr('仅用模拟充值余额解锁的部分计入模拟收益。奖励积分不产生收益。下架资料会退还积分并冲回收益。','只計模擬充值解鎖部分，獎勵積分不計收益。下架會沖回。','Only test credits generate simulated earnings. Removal reverses entries.')}</p>
 <button onclick="pointAction('payout')" ${w.earned>0?'':'disabled'}>${tr('模拟申请提现','模擬申請提現','Simulate payout request')}</button>
 ${(w.requests||[]).map(r=>'<p>'+r.amount+' · '+({pending:tr('待审','待審','Pending'),accept:tr('模拟完成','模擬完成','Simulated'),reject:tr('已退回','已退回','Returned')})[r.state]+'</p>').join('')}`);
}
async function news(){
 try{const info=await api('/api/public/news');const list=[info[lang==='en'?'en':'hk'],info.cn];
 el('headlines').innerHTML='<h3>'+tr('职场动态','職場動態','Headlines')+'</h3>'+list.map(s=>s.items.slice(0,2).map(x=>'<a target="_blank" rel="noopener noreferrer" href="'+safe(x.url)+'">'+safe(x.title)+' ↗<small>'+safe(x.date)+' · '+new URL(x.url).hostname+(s.state==='fresh'?'':tr(' · 选编',' · 選編',' · saved'))+'</small></a>').join('')).join('');
 }catch{el('headlines').hidden=true}
}
function setup(){
 document.documentElement.lang=lang;
 el('brand').href='/community?lang='+lang;
 el('return').href=app;
 el('shelfRefresh').textContent=tr('刷新','更新','Refresh');
 el('shelfRefresh').onclick=async e=>{
  const button=e.currentTarget;button.disabled=true;
  try{await refresh()}finally{button.disabled=false}
 };
 el('name').textContent=tr('小湾职场论坛','小灣職場論壇','Bay Forum');
 el('headline').textContent=tr('工作里的事，一起聊聊','工作上的事，一起傾','Talk about work');
 el('dek').textContent=tr('多听一种经历，多一种解法。','多聽一段經歷，多一個方法。','Learn from each other’s experience.');
 el('ask').innerHTML=icon('more')+' '+tr('发个问题','發個問題','Ask a question');
 el('return').textContent=tr('回到小湾 ↗','回到小灣 ↗','App ↗');
 el('person').innerHTML=icon('wallet')+' '+tr('签到','簽到','Points');
 el('search').placeholder=tr('本机搜索 · 空格分隔多词','本機搜尋 · 以空格分隔多詞','Search here · Separate words with spaces');
 el('search').setAttribute('aria-label',el('search').placeholder);
 page=pageName();
 el('shelfSearch').oninput=render;
 el('search').oninput=()=>{if(page==='notes'){page='hot';history.replaceState(null,'','#hot')}render()};
 el('tools').innerHTML='<h3>'+tr('带着问题找小湾','帶着問題找小灣','Try Bay')+'</h3>'+['career','contract','coach','pay'].map(k=>'<a rel="noreferrer" href="'+where(k)+'">'+topics[k]+' ↗</a>').join('');
 api('/api/public/guide').then(r=>{if(!r.sponsor)return;el('sponsor').hidden=false;el('sponsor').innerHTML='<small>'+tr('示例广告 · 无商业合作','廣告示例 · 無商業合作','Sample ad · No affiliation')+'</small><a rel="sponsored noreferrer" target="_blank" href="https://www.zhipin.com/">BOSS直聘 ↗</a>';
 const count=k=>api('/api/public/interest/ad_'+k,'POST').catch(()=>{});
 el('sponsor').onclick=()=>count('click');
 const io=new IntersectionObserver(a=>{if(a[0].isIntersecting){count('view');io.disconnect()}});io.observe(el('sponsor'));
 }).catch(()=>{});
 render();refresh().then(()=>{if(threadHash())locateThread(threadHash(),false)});news();setInterval(()=>{if(!document.hidden)news()},300000);
 setInterval(()=>{if(!document.hidden&&!modal.open&&!opened.size&&!readingOlder&&!beforePost&&!document.querySelector('.post details[open]'))refresh()},60000)
}
setup();
