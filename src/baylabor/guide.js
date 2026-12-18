const forumOrigin='https://baylabor-guard-oc-ss-1139.onrender.com/community';
function forumUrl(key){if(!['career','coach','contract','pay','all','other'].includes(key))key='all';return forumOrigin+'?topic='+key+'&lang='+currentLang}
function forumLink(key,title){return '<a class="toForum" href="'+forumUrl(key)+'" target="_blank" rel="noopener noreferrer">'+title+' ↗</a>'}
function goForum(topic='all'){setDrawer(false);stopVoice();window.open(forumUrl(topic),'_blank','noopener,noreferrer')}
let forumTab='all',community=[],mine=[],moderated=false,forumRefresh=0,newsData=null,newsIndex=0,newsAt=0;
const storyLabels=()=>[tr('标题','標題','Title'),tr('起因','起因','What happened'),tr('处理经过','處理經過','Steps taken'),tr('结果或进展','結果或進展','Outcome or progress')];
function renderNews(){
 const zone=byId('guideStream');if(!zone)return;
 const tabs={all:tr('推荐','推薦','For you'),cases:tr('仲裁与判例','仲裁與判例','Cases'),people:tr('大家的经历','大家的經歷','Stories'),brief:tr('指南与动态','指南與動態','News & guides')};
 text('archiveLabel',tr('展开内地与香港职场指南','展開內地與香港職場指南','Mainland and Hong Kong guides'));
 zone.innerHTML='<div class="minorActions"><button class="jade" onclick="openStory()">＋ '+tr('整理我的经历','整理我的經歷','Draft my story')+'</button><button onclick="forumPage(\'mine\')">'+tr('我的投稿','我的投稿','My posts')+'</button></div><nav id="feedTabs">'+Object.entries(tabs).map(([k,v])=>'<button aria-pressed="'+(k===forumTab)+'" onclick="forumPage(\''+k+'\')">'+v+'</button>').join('')+'</nav>';
 zone.insertAdjacentHTML('afterbegin',forumLink('all',tr('打开独立论坛','開啟獨立論壇','Open community')));
 byId('guideArchive').hidden=!['all','brief'].includes(forumTab);
 const list=byId('communityBody'),old=new Set([...list.querySelectorAll('details[open]')].map(e=>e.id));
 const labels=storyLabels(),show=k=>forumTab==='all'||forumTab===k;
 const step=(name,msg)=>'<div class="storyStep"><strong>'+name+'</strong><p>'+esc(msg)+'</p></div>';
 const links=publicCases().map(([url,date,title,a,b,c,tip],i)=>`<details class="storyRow" id="reference${i}"><summary><small>${tr('最高人民法院 · 内地公开案例','最高人民法院 · 內地公開案例','Mainland China · SPC')} · ${date}</small>${title}</summary>${step(labels[1],a)+step(labels[2],b)+step(labels[3],c)+step(tr('可以借鉴','可以參考','Practical takeaway'),tip)}<a target="_blank" rel="noopener noreferrer" href="${url}">${tr('查看原文','查看原文','Read original')} ↗</a></details>`);
 const people=forumTab==='mine'?mine:community.filter(p=>!p.parent);
 const cards=people.map(p=>{
 const own=forumTab==='mine',replies=community.filter(r=>r.parent===p.id);
 return `<details class="storyRow" id="story${p.id}"><summary><small>${own?(p.state==='visible'?tr('已公开','已公開','Public'):tr('待审核','待審核','Pending')):tr('匿名自述 · 未核实','匿名自述 · 未核實','Personal account · unverified')} · ${new Date(p.stamp*1000).toLocaleDateString()}</small>${esc(p.subject||p.situation)}</summary>
 ${step(labels[1],p.situation)+(p.steps?step(labels[2],p.steps):'')+(!p.parent?step(labels[3],p.outcome||tr('尚未更新','尚未更新','No update yet')):'')}
 ${replies.map(r=>step(tr('匿名回复','匿名回覆','Anonymous reply'),r.situation)).join('')}
 <button onclick="${own?'withdrawStory':'goForum'}('${p.id}')">${own?tr('撤回并删除','撤回並刪除','Withdraw'):tr('写回复','寫回覆','Reply')}</button></details>`
 });
 const all=reads(),index=(Math.floor(Date.now()/21600000)+newsIndex)%all.length;
 const shorts=Array.from({length:forumTab==='brief'?all.length:1},(_,i)=>all[(index+i)%all.length]).map(([title,body])=>`<article class="shortRead"><small>${tr('小湾手记','小灣手記','Field notes')}</small><h3>${title}</h3><p>${body}</p></article>`);
 const news=['cn',currentLang==='en'?'en':'hk'].map(k=>{
 const src=newsData?.[k];if(!src?.items?.length)return '';
 const state=src.state==='fresh'?tr('上次检查','上次檢查','Checked')+' '+new Date(src.checked).toLocaleTimeString():tr('离线选编','離線選編','Saved selection');
 const rows=src.items.slice(0,12),count=forumTab==='brief'?rows.length:Math.min(2,rows.length);
 return '<section class="newsLinks"><small>'+(k==='cn'?tr('中国政府网','中國政府網','Gov.cn'):tr('香港政府新闻网','香港政府新聞網','news.gov.hk'))+' · '+state+'</small>'+Array.from({length:count},(_,i)=>rows[(i+newsIndex)%rows.length]).map(r=>'<a href="'+esc(r.url)+'" rel="noopener noreferrer" target="_blank">'+esc(r.title)+' ↗<small>'+esc(r.date)+'</small></a>').join('')+'</section>';
 }).join('');
 const briefs='<div class="minorActions"><h3>'+tabs.brief+'</h3><button onclick="newsIndex++;renderNews()">'+tr('换一批','換一批','Rotate')+'</button></div>'+shorts.join('')+(news||'<p class="scope">'+(newsData?tr('暂未获取公共动态','暫未取得公共動態','News unavailable'):tr('正在接收公共动态…','正在接收公共動態…','Loading headlines…'))+'</p>');
 list.innerHTML=(show('cases')?links[0]:'')+((show('people')||forumTab==='mine')?(cards.join('')||(['mine','people'].includes(forumTab)?'<p class="scope">'+tr('这里还没有帖子。你的对话始终由你决定是否分享。','這裏還沒有帖子。分享與否由你決定。','No posts here yet. Sharing is always your choice.')+'</p>':'')):'')+(show('cases')?links.slice(1).join(''):'')+(show('brief')?briefs:'');
 for(const el of list.querySelectorAll('details'))el.open=old.has(el.id);
 const d=activePractice();if(d&&byId('storyDraft').dataset.case!==d.dossier_id){byId('storyDraft').hidden=true;byId('storyDraft').replaceChildren()}
}
function forumPage(k){forumTab=k;renderNews();if(k==='mine'||k==='people')loadCommunity()}
async function loadNews(){
 if(Date.now()-newsAt<180000){renderNews();return}
 newsAt=Date.now();
 try{const r=await fetch('/api/public/news',{credentials:'omit',cache:'no-store'});if(r.ok)newsData=await r.json();else throw Error()}catch{newsData={}}
 renderNews();
}
setInterval(()=>{if(!document.hidden&&byId('view-knowledge').classList.contains('show'))loadNews()},300000);
async function loadCommunity(){
 const id=++forumRefresh;
 try{
  const [a,b]=await Promise.all([fetch('/api/public/community',{credentials:'omit',cache:'no-store'}),workerFetch('/api/v3/worker/stories')]);
  const res=await a.json(),own=await b.json();if(id!==forumRefresh)return;
  community=res.posts||[];moderated=!!res.enabled;mine=own.posts||[];
 }catch{community=[];mine=[];moderated=false}
 renderNews();
}
function storyOutline(d){
 if(d.isSampleDemo||d.signing?.sample)return ['', '', '', ''];
 const utterances=d.messages.filter(m=>m.role==='user'&&!m.isSystemMsg).map(m=>m.rawText||'').join(' ');
 const topic=d.signing?.items[0]?.topic||[['competition',/竞业|競業|non-compete/i],['overtime',/加班|overtime/i],['bonus',/年终|花紅|bonus/i],['mobility',/调岗|調職|relocation/i],['salary',/工资|薪金|工資|pay|salary/i],['exit',/离职|裁员|離職|dismiss/i],['probation',/试用|試用|probation/i]].find(x=>x[1].test(utterances))?.[0];
 const note=signingCopy()[topic];
 const steps=[];
 if(d.signing)steps.push(tr('我对照了合同里的相关约定。','我對照了合約相關條款。','I checked the relevant contract terms.'));
 if(d.coachTurns?.length)steps.push(tr('我先演练了如何与人事沟通。','我先練習了怎樣與人事部溝通。','I rehearsed the conversation with HR.'));
 if(d.lastPaycheckObj)steps.push(tr('我整理了工资记录。','我整理了糧單紀錄。','I checked pay records.'));
 return [note?.[0]||'',note?tr('我想弄清楚，','我想了解，','I wanted to clarify this. ')+note[2]:'',steps.join(' '),''];
}
function openStory(parent='',draft=null,category=''){
 const d=activePractice();
 if(!byId('view-knowledge').classList.contains('show'))switchTab('knowledge');
 const box=byId('storyDraft');box.dataset.case=d.dossier_id;box.hidden=false;
 const labels=storyLabels(),data=parent?['','','','']:draft||storyOutline(d);
 const buttons=()=>box.scrollIntoView({block:'start'});
 box.innerHTML=`<div class="minorActions"><h3>${parent?tr('写回复','寫回覆','Reply'):tr('私密草稿','私人草稿','Private draft')}</h3><button id="cancelStory">×</button></div>
 <p>${tr('本机整理话题与已做的步骤，不带聊天原文。请按真实情况改写，删去身份信息，没结果可留空。','本機整理話題和步驟，不帶對話原文。請核對事實並刪去身份資料，未有結果可留空。','Local outline only. Check facts, remove identifiers and leave unknown outcomes blank.')}</p>
 ${labels.map((l,i)=>parent&&i!==1?'':'<label>'+l+'<textarea maxlength="'+[70,500,500,300][i]+'" rows="'+(i?3:1)+'" id="storyPart'+i+'">'+esc(data[i])+'</textarea></label>').join('')}
 <div id="previewText" hidden></div><div class="minorActions"><button id="copyStory">${tr('复制草稿','複製草稿','Copy draft')}</button><button class="jade" id="previewStory">${tr('预览','預覽','Preview')}</button></div>
 <p id="storyState" role="status"></p>`;
 const parts=()=>labels.map((_,i)=>byId('storyPart'+i)?.value.trim()||'');
 const close=()=>{box.hidden=true;box.replaceChildren()};
 byId('cancelStory').onclick=close;
 byId('copyStory').onclick=()=>copyPlainText(parts().filter(Boolean).join('\n\n'));
 const preview=byId('previewText');
 box.oninput=()=>{preview.hidden=true;preview.replaceChildren()};
 byId('previewStory').onclick=()=>{
  const [subject,situation,steps,outcome]=parts();
  preview.hidden=false;preview.innerHTML='<p>'+esc(parts().filter(Boolean).join('\n\n'))+'</p>';
  text('storyState',tr('草稿只在本页。复制后到论坛发帖，内容由你决定。','草稿只在本頁。複製後前往論壇發帖。','Copy this private draft to post it yourself. Nothing is sent automatically.'));
  preview.insertAdjacentHTML('beforeend',forumLink(category||(d.signing?'contract':'other'),tr('前往论坛','前往論壇','Open forum')));
 };
 buttons();
}
async function withdrawStory(id){
 if(!confirm(tr('撤回并删除这条投稿及其回复？','撤回並刪除投稿和回覆？','Withdraw and delete the submission and replies?')))return;
 const r=await workerFetch('/api/v3/worker/stories/'+id,{method:'DELETE'});
 if(r.ok)loadCommunity();else showToast(tr('撤回失败，请重试','撤回失敗，請重試','Please retry'));
}
