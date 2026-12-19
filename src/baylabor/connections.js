// A directory-only MCP client. No secret, arbitrary server proxy, chat history or execution.
const connections=(()=>{
 const t=(cn,en)=>currentLang==='en'?en:L(cn);
 const opts=()=> 'bay.tools.1.'+spaceTag;
 const pending=new Map();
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
  await request(1,'initialize',{protocolVersion:protocol,capabilities:{},clientInfo:{name:'BayLaborDirectory',version:'1'}});
  await request(undefined,'notifications/initialized',{});
  const a=await request(2,'tools/list',{});
  return a.tools.map(x=>x.name).filter(n=>typeof n==='string'&&/^[\w.-]{1,64}$/.test(n)).slice(0,30);
 }
 function draw(){
  const el=byId('sheet-connections'),conf=prefs(),key=opts(),saved=pending.get(key)||[];
  pending.set(key,saved);
  const labels=taskDesk.tabNames();
  el.innerHTML='<p class="sheetNote">'+t('选择在本机主动推荐的操作。关闭后仍可在对话中提出需求。','Choose suggestions on this device. You can always ask in chat.')+'</p>'+
   taskDesk.groups().map(([name,...keys])=>'<h3 class="toolGroup">'+name+'</h3><div class="settingsGroup">'+
    keys.map(k=>'<label><span>'+labels[k]+'</span><input type="checkbox" data-pref="'+k+'" class="prefSwitch" '+(conf[k]===false?'':'checked')+'></label>').join('')+'</div>').join('')+
    '<details id="mcpSetup"><summary>'+t('添加 MCP 服务','Add MCP server')+'</summary><p class="sheetNote">'+t('只留在本页，刷新清除。请填不含密钥的 HTTPS 地址。只有允许名单内的服务可手动查看工具名，不会调用远程工具。','This page only. Use HTTPS without secrets. Approved servers support manual tool discovery only. No remote execution.')+'</p>'+
    '<input id="mcpAddress" type="url" class="inp" aria-label="MCP URL" placeholder="https://example.org/mcp" autocomplete="off" maxlength="180"><button id="mcpAdd" class="soft">'+t('添加到本页','Add to this page')+'</button><div class="sheetNote" role="status" id="mcpNote"></div><div id="mcpList"></div></details>'+
    '<button id="mcpBack" class="soft">‹ '+t('返回设置','Back to settings')+'</button>';
  el.querySelectorAll('[data-pref]').forEach(b=>b.onchange=()=>{
   conf[b.dataset.pref]=b.checked;
   try{localStorage.setItem(key,JSON.stringify(conf));renderChatFeed(activePractice())}catch{if(prefs()[b.dataset.pref]!==b.checked)text('mcpNote',t('未能保存偏好','Preference could not be saved'))}
  });
  byId('mcpBack').onclick=()=>openPersonal('settings');
  const render=()=>{
   const parent=byId('mcpList');parent.replaceChildren();
   for(const endpoint of saved){
    const row=document.createElement('div'),label=document.createElement('p'),status=document.createElement('p');
    row.className='deskCard';row.style.overflowWrap='anywhere';label.textContent=endpoint;
    status.textContent=t('未连接 · 未授予任何权限','Disconnected · no access');
    const check=document.createElement('button'),del=document.createElement('button');
    check.textContent=t('检查许可','Check access');del.textContent=t('移除','Remove');
    del.onclick=()=>{saved.splice(saved.indexOf(endpoint),1);render()};
    check.onclick=async()=>{
     check.disabled=true;
     try{
      const r=await workerFetch('/api/v3/worker/desk/config');
      const cfg=await r.json();
      if(!r.ok||!cfg.directories?.includes(endpoint)){status.textContent=t('未列入允许名单，已阻止外部连接。','Not approved. No external connection made.');return}
      if(!row.isConnected||!byId('personalSheet').open||byId('sheet-connections').hidden)return;
      if(!confirm(t('仅向以下服务读取工具名，服务可见网络地址，不发送对话或文件。','Read tool names only. The server can see your network address. No files or chat.')+'\n'+endpoint))return;
      const names=await list(endpoint);
      status.textContent=t('只读目录 · 禁止执行','Directory only · execution blocked')+' · '+names.length+' · '+names.join(' / ');
     }catch{status.textContent=t('未读取目录。需支持跨域、免登录的 MCP JSON 响应。','Unavailable. Requires anonymous MCP JSON and CORS.')}
     finally{check.disabled=false}
    };
    row.append(label,status,check,del);parent.append(row);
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
 return {draw,recommend,calendar};
})();
