let lens='all';
const threadModes=new Map();
let beforePost='',readingOlder=false,beforeMine='',readingMine=false;
let threadStats={},feedRevision=0,navigation=0;
const threadCursors=new Map(),threadLoads=new Map(),shelfRows=new Map();
let shelfRequest=null,shelfError=false;
const replyCount=id=>threadStats[id]?.total??replies(id).length;
const olderLabel=()=>tr('加载更早的回复','載入較早的回覆','Load earlier replies');
function resetFeed(data){
 feedRevision++;posts=data.posts;beforePost=data.before||'';threadStats=data.threads||{};
 threadCursors.clear();threadLoads.clear();shelfRows.clear();shelfError=false;shelfRequest=null;
}
function includePage(data){
 Object.assign(threadStats,data.threads||{});
 mergePublic(data.posts);
}
// Fetch just the public titles missing from the current page, in bounded batches.
function fillShelf(list){
 if(!loaded||unavailable||shelfError||shelfRequest)return;
 const have=new Set(list.map(p=>p.id));
 const ids=page==='saved'?[...saved].reverse():mine.filter(p=>!p.thread_hidden&&p.state!=='hidden').map(p=>p.parent||p.id);
 const batch=[...new Set(ids)].filter(id=>!have.has(id)&&!shelfRows.has(id)).slice(0,60);
 if(!batch.length)return;
 const token=shelfRequest={};
 api('/api/public/community/lookup','POST',{ids:batch}).then(data=>{
  if(token!==shelfRequest)return;
  Object.assign(threadStats,data.threads||{});
  batch.forEach(id=>shelfRows.set(id,null));
  data.posts.forEach(post=>shelfRows.set(post.id,post));
 }).catch(()=>{if(token===shelfRequest)shelfError=true}).finally(()=>{
  if(token===shelfRequest){shelfRequest=null;if(privatePage())render()}
 });
}
async function earlierMine(){
 if(!beforeMine||readingMine||hold)return;
 const cursor=beforeMine;
 readingMine=true;el('earlier').disabled=true;
 try{
  const data=await api('stories?before='+cursor);
  if(beforeMine!==cursor)return;
  mine=[...new Map([...mine,...data.posts].map(p=>[p.id,p])).values()];
  beforeMine=data.before||'';render();
 }catch{notice(tr('列表已变化，请刷新后重试','列表已變更，請重新整理','Refresh to reload your posts'))}
 finally{readingMine=false;el('earlier').disabled=false}
}
const threadHash=()=>location.hash.match(/^#thread-([0-9a-f]{24})$/)?.[1];
function mergePublic(list){
 posts=[...new Map(posts.concat(list).map(r=>[r.id,r])).values()].sort((a,b)=>b.stamp-a.stamp)
}
async function earlierPosts(){
 if(page==='mine')return earlierMine();
 if(!beforePost||readingOlder||hold)return;
 const revision=feedRevision;
 readingOlder=true;
 const button=el('earlier');
 button.disabled=true;
 try{
  const a=await api('/api/public/community?before='+beforePost);
  if(revision!==feedRevision)return;
  includePage(a);beforePost=a.before;render();
 }catch{notice(tr('列表已更新，请刷新后重试','列表已更新，請重新整理','Refresh to reload the current list'))}
 finally{readingOlder=false;button.disabled=false}
}
function linkControl(id){
 const label=tr('复制讨论链接','複製討論連結','Copy discussion link');
 return `<button class="shareStory" title="${label}" aria-label="${label}" onclick="copyDiscussion('${id}')"><svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M10 13a5 5 0 0 0 7 .2l3-3a5 5 0 0 0-7-7l-2 2M14 11a5 5 0 0 0-7-.2l-3 3a5 5 0 1 0 7 7l2-2"/></svg></button>`;
}
async function copyDiscussion(id){
 if(!isId(id))return;
 const address=new URL('/community',location.origin);
 address.searchParams.set('lang',lang);address.hash='thread-'+id;
 try{await navigator.clipboard.writeText(address.href);notice(tr('已复制讨论链接','已複製討論連結','Discussion link copied'))}
 catch{dialog(tr('复制链接','複製連結','Copy link'),'<input readonly id="publicLink" />');el('publicLink').value=address.href;el('publicLink').select()}
}
// Public feeds are paginated by recent activity. Opening a discussion must also
// work for an old post, including editorial posts without a database parent row.
async function loadThread(id,older=false,focus=''){
 if(!isId(id))return false;
 if(threadLoads.has(id))return threadLoads.get(id);
 const revision=feedRevision,cursor=older&&threadCursors.get(id);
 const load=async()=>{
  try{
   const data=await api('/api/public/community?thread='+id+(cursor?'&before='+cursor:isId(focus)?'&focus='+focus:''));
   if(revision!==feedRevision)return false;
   if(!cursor){
    posts=posts.filter(x=>x.parent!==id&&x.id!==id);
    delete threadStats[id];
    shelfRows.delete(id);
   }
   includePage(data);
   threadCursors.set(id,data.before||'');
   if(!starters().some(p=>p.id===id)&&!posts.some(p=>p.id===id&&!p.parent)){
    opened.delete(id);
    notice(tr('帖子已撤回或暂时不可见','帖子已撤回或暫時無法查看','This post is no longer available'));
    return false;
   }
   return true;
  }catch{
   if(revision===feedRevision)notice(tr('暂时无法刷新，请稍后重试','暫時未能重新整理','Could not update. Please retry.'));
   return false;
  }finally{if(revision===feedRevision)threadLoads.delete(id)}
 };
 const task=load();threadLoads.set(id,task);return task;
}
async function locateThread(id,push=true,focus=''){
 if(!isId(id))return;
 const mark=++navigation;
 const known=starters().some(p=>p.id===id)||posts.some(p=>p.id===id&&!p.parent);
 if(!known||replyCount(id)>replies(id).length||focus&&!replies(id).some(r=>r.id===focus)){
  const ok=await loadThread(id,false,focus);
  if(mark!==navigation)return;
  if(!ok&&!known){render();return}
 }
 showThread(id,push);
 const row=focus&&el('reply'+focus);
 if(row){row.classList.add('justSent');row.scrollIntoView({block:'center'})}
}
async function updateThread(id,older=false){
 const mark=navigation,button=el((older?'moreReplies':'reloadReplies')+id);
 if(button)button.disabled=true;
 if(older&&!threadCursors.has(id)){
  if(!await loadThread(id)||mark!==navigation){if(button)button.disabled=false;return}
 }
 const ok=await loadThread(id,older);
 if(button)button.disabled=false;
 if(mark!==navigation||!opened.has(id)){if(!ok&&mark===navigation)render();return}
 if(!ok)return;
 render();
 if(older)el('moreReplies'+id)?.scrollIntoView({block:'nearest'});
 else el('thread'+id)?.scrollIntoView({block:'start'});
}
function discussionPrompts(){
 return [
 {subject:tr('说好 14 薪，合同只写月薪，怎么开口问？','談好 14 薪，合約只寫月薪，如何開口問？','Fourteen months of pay, but only monthly pay in writing?'),
 situation:tr('招聘页写了薪资区间和 14 薪，HR 说要看考核。签字前，你会请对方补充哪句话？','招聘頁列出薪金範圍及 14 薪，HR 表示視乎考核。簽署前，你會請對方補充哪句話？','The ad mentions fourteen months of pay, but HR says it depends on performance. What would you want in writing?'),
 angles:[tr('先问固定月薪。没有拿到绩效的月份，工资条会怎么列？','先問固定月薪。未獲績效獎金時，糧單如何列明？','Ask what the payslip looks like if no performance bonus is earned.'),
 tr('再问额外两薪的条件。年中入职、发放前离职分别怎么算？','再問額外兩薪的條件。年中入職、發放前離職如何計算？','Clarify how a midyear start or an exit before payment affects the additional months.')]},
 {subject:tr('科技岗先去网点，多久能做研发？','科技崗先到分行，何時能做研發？','A tech role starting at a branch. When does development work start?'),
 situation:tr('岗位介绍强调技术培养，入职安排写着先轮岗。你会怎样判断未来做技术的机会？','招聘強調科技培訓，入職先輪調。你會如何判斷未來做技術的機會？','A graduate programme promises technical training but begins with rotations. How would you assess the pathway?'),
 angles:[tr('问上一批学员的实际去向、定岗标准和等待期。','詢問上一屆的實際去向、定崗標準及等候期。','Ask where the last cohort went, how placements were decided and how long they waited.'),
 tr('问轮岗期间能否参与真实项目。不能转岗时，现岗位能积累哪些可迁移技能？','問輪調時能否參與項目，未能調職時可累積甚麼技能。','Check project access and which skills you can still build if the transfer does not happen.')]},
 {subject:tr('房租补贴和企业年金，哪个对你更实用？','租金津貼和退休保障，哪項對你更實用？','Housing allowance or pension contributions?'),
 situation:tr('一份工作每月补贴房租，另一份强调长期福利。如果准备两年后换城市，你会查哪些限制？','一份工作有租金津貼，另一份強調長期福利。若打算兩年後搬遷，你會查哪些限制？','One role offers rent support, the other long-term benefits. Which restrictions matter if you expect to move?'),
 angles:[tr('租房补贴先问发票、住址和试用期限制。','租金津貼先問單據、地址及試用期限制。','Check receipt, address and probation conditions for rent support.'),
 tr('长期福利先问归属时间、离职后能否保留和转移。','長期福利先問歸屬期、離職後能否保留及轉移。','Ask about vesting dates and what you keep or can transfer on leaving.')]},
 {subject:tr('写着双休，周末还要回消息吗？','寫明週休兩日，週末仍要回訊息嗎？','Weekends off, but always online?'),
 situation:tr('跨时区团队有晚间会议，偶尔还要值班。怎样问清工作强度，又不让人误解？','跨時區團隊有晚間會議，偶爾要當值。如何問清工作強度？','An international team has evening calls and occasional duty shifts. How can a candidate ask about workload?'),
 angles:[tr('请对方描述上一个完整工作周，区分常态与忙季。','請對方講述上一個工作週，分清平時和旺季。','Ask about the last full week and compare it with a busy period.'),
 tr('确认值班轮换、响应时间和补休安排。','確認當值輪替、回覆時限及補假安排。','Check duty rotations, response windows and time off in lieu.')]}
 ];
}
function toolLabel(k){return ({contract:tr('对照合同','核對合約','Check terms'),career:tr('比较 Offer','比較 Offer','Compare offers'),coach:tr('去演练','去演練','Practise'),pay:tr('核对工资','核對薪金','Check pay')})[k]||tr('问小湾','問小灣','Ask Bay')}
function inLens(p,key){
 const thread=replies(p.id);
 const stats=threadStats[p.id];
 if(key==='updates')return !!p.outcome&&!p.editor||!!stats?.updated||thread.some(r=>r.own_update);
 if(key==='choice')return !!stats?.chosen||thread.some(r=>r.chosen);
 if(key==='files')return !!p.size||!!stats?.files||thread.some(r=>r.size);
 if(key==='ask')return !p.link&&!stats?.answered&&!thread.some(r=>!r.own_update);
 if(key==='angles')return !!p.angles;
 return true;
}
function renderLenses(list){
 const labels={all:tr('全部内容','所有內容','All posts'),updates:tr('有后续','有後續','Updates'),choice:tr('已采纳','已採納','Chosen'),files:tr('含资料','有資料','Files'),ask:tr('等回答','待回覆','Open'),angles:tr('多角度','不同角度','Perspectives')};
 const options=Object.entries(labels).map(([k,v])=>[k,v,list.filter(p=>inLens(p,k)).length]);
 if(!options.some(([k,_,n])=>k===lens&&n))lens='all';
 const available=options.filter(([k,v,n])=>k==='all'||n);
 el('lensBar').innerHTML=`<div><span>${tr('找到 ','找到 ','Showing ')}${list.filter(p=>inLens(p,lens)).length}${tr(' 条',' 則','')}</span><select id="topicLens" aria-label="${tr('筛选讨论','篩選討論','Filter discussions')}">${available.map(([k,v,n])=>`<option value="${k}" ${k===lens?'selected':''}>${v} · ${n}</option>`).join('')}</select></div>`+
 (!enabled&&loaded?'<small>'+tr('公开投稿暂未开放。可在本机写草稿、收藏和查案例。','公開投稿暫未開放。可在本機寫草稿、收藏及查閱個案。','Posting is closed. Drafts and bookmarks are available on this device.')+'</small>':'');
 el('topicLens').onchange=e=>{lens=e.target.value;render()};
}
function anglesHTML(p,thread){
 const picked=threadStats[p.id]?.chosen||thread.find(r=>r.chosen),update=threadStats[p.id]?.updated||thread.find(r=>r.own_update);
 const angle=p.angles?`<details class="peerAngles"><summary>${tr('换个角度想 · 编辑提示','換個角度想 · 編輯提示','Two perspectives · editorial')}</summary>${p.angles.map((a,i)=>`<p><b>${i+1}</b>${safe(a)}</p>`).join('')}</details>`:'';
 const badge=(kind,v)=>`<button class="threadFlag" onclick="changeMode('${p.id}','${kind}')">${v} →</button>`;
 return angle+(update?badge('author',tr('楼主有后续','樓主有更新','Author update')):'')+(picked?badge('choice',tr('楼主采纳','樓主採納','Chosen reply')):'');
}
function changeMode(id,mode){
 threadModes.set(id,mode);opened.add(id);render();el('thread'+id)?.scrollIntoView({block:'nearest'})
}
async function chooseReply(id,reply){
 try{
  await api('stories/'+id+'/choice/'+reply,'POST');
  threadModes.set(id,'all');await updateThread(id);
  notice(reply==='clear'?tr('已取消采纳','已取消採納','Selection removed'):tr('已标记为有帮助的回复','已標記為有用回覆','Reply highlighted'));
 }catch(e){notice(e.message)}
}
function discussionReplies(p,thread){
 const own=mine.some(x=>x.id===p.id),mode=threadModes.get(p.id)||'all';
 const options={all:tr('全部','全部','All'),latest:tr('最新','最新','Latest'),author:tr('只看楼主','只看樓主','Author'),choice:tr('已采纳','已採納','Chosen'),files:tr('资料','資料','Files')};
 const accepts=(x,k)=>k==='author'?x.own_update:k==='choice'?x.chosen:k==='files'?x.size:true;
 const active=thread.some(x=>accepts(x,mode))?mode:'all';
 const toolbar=thread.length?'<div class="replyModes">'+Object.entries(options).filter(([k])=>thread.some(r=>accepts(r,k))).map(([k,v])=>`<button aria-pressed="${k===active}" onclick="changeMode('${p.id}','${k}')">${v}</button>`).join('')+'</div>':'';
 const list=thread.filter(x=>accepts(x,active));
 if(active!=='latest')list.reverse();
 if(active==='all')list.sort((x,y)=>Number(y.chosen)-Number(x.chosen));
 const rows=list.map(r=>`<div id="reply${r.id}" class="reply ${r.chosen?'highlighted':''}">
 <small>${r.own_update?tr('楼主更新','樓主更新','Author update'):tr('湾友 ','灣友 ','Peer ')+safe(r.author)}
 · ${new Date(r.stamp*1000).toLocaleDateString()} ${r.chosen?' · '+tr('楼主采纳','樓主採納','Chosen by author'):''}</small><p>${safe(r.situation)}</p>${attachment(r)}${flagButton(r)}
 ${own&&!r.own_update&&enabled?`<button class="pickReply" onclick="chooseReply('${p.id}','${r.chosen?'clear':r.id}')">${r.chosen?tr('取消采纳','取消採納','Undo choice'):tr('采纳这条回复','採納此回覆','Choose this reply')}</button>`:''}</div>`).join('');
 const label=enabled?(own?tr('补充进展','補充進展','Add an update'):tr('写评论','寫回覆','Reply')):tr('写一份回复草稿','寫一份回覆草稿','Draft a reply');
 const refreshLabel=tr('刷新回复','更新回覆','Refresh replies');
 const write=`<button class="writeReply" onclick="writePost('${p.id}','${p.topic}')">${icon('create')} ${label}</button>`;
 const left=Math.max(0,replyCount(p.id)-thread.length);
 const more=left?`<button class="olderReplies" id="moreReplies${p.id}" onclick="updateThread('${p.id}',true)">${olderLabel()} · ${left}</button>`:'';
 const top=`<div class="replyTools">${write}<button id="reloadReplies${p.id}" onclick="updateThread('${p.id}')">${refreshLabel}</button></div>`;
 return top+toolbar+(active==='latest'?rows+more:more+rows);
}
