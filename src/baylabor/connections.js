// A directory-only MCP client. No secret, arbitrary server proxy, chat history or execution.
const connections=(()=>{
 const t=(cn,en)=>currentLang==='en'?en:L(cn);
 const opts=()=> 'bay.tools.1.'+spaceTag;
 const pending=new Map(),publicSearch=new Set();
 const mode=()=>!recommend('autoWeb')?'off':publicSearch.has(opts())?'public':'official';
 const prefs=()=>{try{return JSON.parse(localStorage.getItem(opts()))||{}}catch{return {}}};
 const recommend=k=>prefs()[k]!==false;
 function address(input){
  if(!/^https:\/\/[a-z0-9.-]+\.[a-z]{2,24}(\/[a-z0-9._~-]{1,40}){1,6}\/?$/i.test(input)||input.length>180)return '';
  if(/sk-|token|secret|api[-_]?key/i.test(input))return '';
  const u=new URL(input);
  if(!u.pathname.endsWith('/mcp'))return '';
  if(/(\.internal|\.lan|\.local|\.localhost|\.home|\.test|\.invalid)$/i.test(u.hostname)||u.href!==input)return '';
  return u.href;
 }
 // One short, user-initiated stream. No credentials, redirects or tool execution.
 async function changed(endpoint,info,signal){
  const headers={'Accept':'text/event-stream','MCP-Protocol-Version':info.protocol};
  if(info.session)headers['Mcp-Session-Id']=info.session;
  const r=await fetch(endpoint,{headers,credentials:'omit',referrerPolicy:'no-referrer',cache:'no-store',redirect:'error',signal});
  if(!r.ok||!/^text\/event-stream\b/i.test(r.headers.get('content-type')||''))throw Error();
  const reader=r.body.getReader(),decoder=new TextDecoder();
  let bytes=0,buf='';
  try{
   for(;;){
    const {value,done}=await reader.read();
    if(done)throw Error();
    if((bytes+=value.byteLength)>65536)throw Error();
    buf+=decoder.decode(value,{stream:true});
    const frames=buf.split(/\r?\n\r?\n/);buf=frames.pop();
    for(const frame of frames){
     const data=frame.split(/\r?\n/).filter(x=>x.startsWith('data:')).map(x=>x.slice(5)).join('\n');
     if(!data)continue;
     const n=JSON.parse(data);
     if(n?.jsonrpc==='2.0'&&!('id' in n)&&n.method==='notifications/tools/list_changed')return;
    }
   }
  }finally{await reader.cancel().catch(()=>{})}
 }
 async function list(endpoint){
  const signal=AbortSignal.timeout(5000);
  let session='',protocol='2025-06-18';
  async function request(id,method,params){
   const headers={'Content-Type':'application/json',Accept:'application/json, text/event-stream'};
   if(session)headers['Mcp-Session-Id']=session;
   if(id!==1)headers['MCP-Protocol-Version']=protocol;
   const r=await fetch(endpoint,{method:'POST',headers,body:JSON.stringify({jsonrpc:'2.0',id,method,params}),
      credentials:'omit',referrerPolicy:'no-referrer',cache:'no-store',redirect:'error',signal});
   if(!r.ok)throw Error();
   if(id===undefined){await r.body?.cancel();return}
   if(!/^application\/json\b/i.test(r.headers.get('content-type')||''))throw Error();
   const reader=r.body.getReader(),decoder=new TextDecoder();
   let total=0,s='';
   for(;;){
    const {done,value}=await reader.read();if(done)break;
    if((total+=value.byteLength)>131072){await reader.cancel();throw Error()}
    s+=decoder.decode(value,{stream:true});
   }
   const a=JSON.parse(s+decoder.decode());
   if(a.id!==id||a.jsonrpc!=='2.0'||a.error||!a.result)throw Error();
   if(id===1){
    session=r.headers.get('Mcp-Session-Id')||'';
    protocol=a.result.protocolVersion;
    if(!['2025-03-26','2025-06-18','2025-11-25'].includes(protocol)||session.length>200)throw Error();
   }
   return a.result;
  }
  const hello=await request(1,'initialize',{protocolVersion:protocol,capabilities:{},clientInfo:{name:'BayLaborDirectory',version:'1'}});
  await request(undefined,'notifications/initialized',{});
  const a=await request(2,'tools/list',{});
  const names=new Map();
  for(const x of a.tools){
   if(typeof x.name!=='string'||!/^[\w.-]{1,64}$/.test(x.name))continue;
   if(names.has(x.name))throw Error();
   names.set(x.name,JSON.stringify([x.inputSchema,x.outputSchema,x.annotations]));
   if(names.size>=30)break;
  }
  return {names,session,protocol,listen:hello.capabilities?.tools?.listChanged===true,partial:!!a.nextCursor||a.tools.length>30};
 }
 function draw(){
  const el=byId('sheet-connections'),conf=prefs(),key=opts(),saved=pending.get(key)||[];
  pending.set(key,saved);
  const labels=taskDesk.tabNames();
  el.innerHTML='<p class="sheetNote">'+t('选择在本机主动推荐的操作。关闭后仍可在对话中提出需求。','Choose suggestions on this device. You can always ask in chat.')+'</p>'+
   taskDesk.groups().map(([name,...keys])=>'<h3 class="toolGroup">'+name+'</h3><div class="settingsGroup">'+
    keys.map(k=>'<label><span>'+labels[k]+'</span><input type="checkbox" data-pref="'+k+'" class="prefSwitch" '+(conf[k]===false?'':'checked')+'></label>').join('')+'</div>').join('')+
    '<details id="webSettings"><summary>'+t('对话联网核对','Online checks')+'</summary><div class="settingsGroup">'+
    '<label><span>'+t('按工作地自动查官方资料','Automatically check official sources')+'</span><input id="onlineOfficial" type="checkbox" class="prefSwitch" data-pref="autoWeb" '+(conf.autoWeb===false?'':'checked')+'></label>'+
    '<label id="exaSessionLabel" hidden><span>'+t('本页同时查 Exa MCP','Include Exa MCP on this page')+'</span><input id="exaSession" type="checkbox" class="prefSwitch" '+(mode()==='public'?'checked':'')+'></label></div>'+
    '<p class="sheetNote">'+t('仅使用地区和固定主题词。不会发送消息或文件给搜索服务。自动核对不使用付费搜索密钥。','Preset topics and location only. No chat, documents or paid search credentials.')+'</p></details>'+
    '<details id="svcPrefs"><summary>'+t('更多工具推荐','More suggestions')+'</summary><div class="settingsGroup">'+
    Object.entries(services.names()).map(([k,v])=>'<label><span>'+v+'</span><input type="checkbox" data-pref="'+k+'" class="prefSwitch" '+(conf[k]===false?'':'checked')+'></label>').join('')+'</div></details>'+
    '<details id="mcpSetup"><summary>'+t('添加 MCP 服务','Add MCP server')+'</summary><p class="sheetNote">'+t('只留在本页，刷新清除。请填不含密钥的 HTTPS 地址。只有允许名单内的服务可手动查看工具名，不会调用远程工具。','This page only. Use HTTPS without secrets. Approved servers support manual tool discovery only. No remote execution.')+'</p>'+
    '<p class="sheetNote">'+t('要查公开信息，可在对话里输入“法规案例报告”“核查雇主”或“岗位与薪资”，展开外部检索。内置服务逐次授权。','For public searches, ask for a research report, employer check, or vacancies and expand optional external search. Each search requires consent.')+'</p>'+
    '<input id="mcpAddress" type="url" class="inp" aria-label="MCP URL" placeholder="https://example.org/mcp" autocomplete="off" maxlength="180"><button id="mcpAdd" class="soft">'+t('添加到本页','Add to this page')+'</button><div class="sheetNote" role="status" id="mcpNote"></div><div id="mcpList"></div></details>'+
    '<button id="mcpBack" class="soft">‹ '+t('返回设置','Back to settings')+'</button>';
  el.querySelectorAll('[data-pref]').forEach(b=>b.onchange=()=>{
   conf[b.dataset.pref]=b.checked;
   try{localStorage.setItem(key,JSON.stringify(conf));renderChatFeed(activePractice())}catch{if(prefs()[b.dataset.pref]!==b.checked)text('mcpNote',t('未能保存偏好','Preference could not be saved'))}
  });
  const check=byId('exaSession'),official=byId('onlineOfficial');
  workerFetch('/api/v3/worker/desk/config').then(r=>r.json()).then(cfg=>{if(check.isConnected&&cfg.anonymous_exa)check.parentElement.hidden=false}).catch(()=>{});
  check.disabled=!official.checked;
  official.addEventListener('change',()=>{check.disabled=!official.checked;if(check.disabled){check.checked=false;publicSearch.delete(key)}});
  check.onchange=()=>{if(check.checked)publicSearch.add(key);else publicSearch.delete(key)};
  byId('mcpBack').onclick=()=>openPersonal('settings');
  const render=()=>{
   const parent=byId('mcpList');parent.replaceChildren();
   for(const endpoint of saved){
    const row=document.createElement('div'),label=document.createElement('p'),status=document.createElement('p');
    row.className='deskCard';row.style.overflowWrap='anywhere';label.textContent=endpoint;
    status.textContent=t('未连接 · 未授予任何权限','Disconnected · no access');
    const check=document.createElement('button'),del=document.createElement('button'),watch=document.createElement('button');
    const visible=()=>row.isConnected&&byId('personalSheet').open&&!byId('sheet-connections').hidden&&!document.hidden&&key===opts();
    let info,ctrl;
    watch.hidden=true;
    const listenText=t('监听变化 · 2 分钟','Watch changes · 2 min');
    watch.textContent=listenText;
    const update=next=>{
     const prev=info?.names,now=next.names,names=[...now.keys()];
     const delta=prev&&!info.partial&&!next.partial?[
      ...names.filter(n=>!prev.has(n)).map(n=>'＋ '+n),
      ...[...prev.keys()].filter(n=>!now.has(n)).map(n=>'− '+n),
      ...names.filter(n=>prev.has(n)&&prev.get(n)!==now.get(n)).map(n=>'Δ '+n)
     ]:[];
     info=next;watch.hidden=!next.listen;
     status.textContent=t('只读目录 · 禁止执行','Directory only · execution blocked')+' · '+names.length+(info.partial?t('（部分）',' (partial)'):'')+' · '+names.join(' / ')+(delta.length?t('。变动（Δ 表示定义变化） ',' · Change (Δ definition) ')+delta.join(' / '):'');
    };
    const approved=async()=>{
     const r=await workerFetch('/api/v3/worker/desk/config',{signal:AbortSignal.timeout(5000)});
     return r.ok&&(await r.json()).directories?.includes(endpoint)&&visible();
    };
    watch.onclick=async()=>{
     if(ctrl){ctrl.abort();return}
     if(!visible()||!info?.listen||!confirm(t('短时监听目录变化？仅收到通知后再读一次目录，不执行工具。','Listen briefly? Read the directory once on change. Never execute tools.')+'\n'+endpoint))return;
     ctrl=new AbortController();
     const timer=setTimeout(()=>ctrl?.abort(),120000),guard=setInterval(()=>{if(!visible())ctrl?.abort()},300);
     watch.textContent=t('停止监听','Stop listening');check.disabled=true;
     try{
      if(!await approved()||ctrl.signal.aborted)throw Error();
      await changed(endpoint,info,ctrl.signal);
      if(!await approved()||ctrl.signal.aborted)throw Error();
      update(await list(endpoint));
     }catch{if(!ctrl.signal.aborted)status.textContent=t('监听中断，可手动检查。','Watch unavailable. Check manually.')}
     finally{clearTimeout(timer);clearInterval(guard);ctrl.abort();ctrl=null;watch.textContent=listenText;check.disabled=false}
    };
    check.textContent=t('检查许可','Check access');del.textContent=t('移除','Remove');
    del.onclick=()=>{ctrl?.abort();saved.splice(saved.indexOf(endpoint),1);render()};
    check.onclick=async()=>{
     check.disabled=true;watch.hidden=true;
     try{
      const r=await workerFetch('/api/v3/worker/desk/config');
      const cfg=await r.json();
      if(!r.ok||!cfg.directories?.includes(endpoint)){status.textContent=t('未列入允许名单，已阻止外部连接。','Not approved. No external connection made.');return}
      if(!row.isConnected||!byId('personalSheet').open||byId('sheet-connections').hidden)return;
      if(!confirm(t('仅向以下服务读取工具目录和参数定义，服务可见网络地址，不发送对话或文件。','Read the tool directory and schemas only. The server can see your network address. No files or chat.')+'\n'+endpoint))return;
      update(await list(endpoint));
     }catch{status.textContent=t('未读取目录。需支持跨域、免登录的 MCP JSON 响应。','Unavailable. Requires anonymous MCP JSON and CORS.')}
     finally{check.disabled=false}
    };
    row.append(label,status,check,watch,del);parent.append(row);
   }
  };
  byId('mcpAdd').onclick=()=>{
   const q=byId('mcpAddress');let url='';
   try{url=address(q.value.trim())}catch{}
   q.value='';
   if(!url||saved.length>=8||saved.includes(url))return text('mcpNote',t('请使用唯一、无密钥的 HTTPS /mcp 地址，最多 8 个。','Use a unique HTTPS /mcp URL without secrets. Limit 8.'));
   saved.push(url);text('mcpNote','');render();
  };
  render();
 }
 async function calendar(day,kind,button){
  button.disabled=true;
  try{
   const r=await workerFetch('/api/v3/worker/desk/calendar',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({day,kind,lang:currentLang}),signal:AbortSignal.timeout(5000)});
   if(!r.ok)throw Error();
   const file=await r.blob();
   if(button.isConnected)taskDesk.save(file,'BayLabor-'+day+'.ics');
  }catch{showToast(t('请核实日期并重试','Check date and retry'))}
  finally{button.disabled=false}
 }
 return {draw,recommend,calendar,mode};
})();
