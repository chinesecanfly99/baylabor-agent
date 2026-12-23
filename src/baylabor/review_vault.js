// Encrypted snapshots are explicit, independent copies. Never attach a model credential.
;(()=>{
 'use strict';
 const online=location.origin==='https://baylabor-agent.netlify.app'&&onEdgeSite;
 const t=(cn,en)=>currentLang==='en'?en:L(cn);
 const hex=b=>Array.from(b,n=>n.toString(16).padStart(2,'0')).join('');
 const secret=()=>hex(crypto.getRandomValues(new Uint8Array(32)));
 const hash=async s=>hex(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s))));
 const schema='baylabor-archive-v1';
 let active=null;
 const el=(tag,text='',cls='')=>{const n=document.createElement(tag);n.textContent=text;n.className=cls;return n};
 function end(){if(active)active.close()}
 window.closeReviewFiles=()=>{window.closeAnnual?.();end()};
 window.addEventListener('pagehide',()=>{end();window.clearPayReview?.()});
 function sheet(name){
  end();
  const dialog=el('dialog'); dialog.id='reviewFiles'; dialog.setAttribute('aria-labelledby','rvHeading');
  const head=el('header'), heading=el('h2',name);heading.id='rvHeading';
  const who=activeDossierId,space=spaceTag,controller=new AbortController();
  const note=el('p','','rvNote');note.id='rvNote';note.setAttribute('role','status');
  const body=el('div');let busy=false;
  const current=()=>dialog.open&&who===activeDossierId&&space===spaceTag&&!controller.signal.aborted;
  function msg(str,err=false){note.textContent=str;note.dataset.error=String(err)}
  function button(parent,id,title,fn,cls=''){
   const b=el('button',title,cls);b.type='button';b.id=id;b.onclick=fn;parent.append(b);return b;
  }
  function field(root,id,label,type,opts={}){
   const wrap=el('label',label),n=el(type==='textarea'?'textarea':'input');
   if(type!=='textarea')n.type=type;
   n.id=id;n.autocomplete=type==='password'?'new-password':'off';
   n.spellcheck=false;Object.assign(n,opts);wrap.append(n);root.append(wrap);return n;
  }
  const close=()=>{controller.abort();if(dialog.open)dialog.close();dialog.replaceChildren();dialog.remove();if(active?.dialog===dialog)active=null};
  dialog.oncancel=e=>{e.preventDefault();if(!busy)close()};
  dialog.onclose=()=>{if(dialog.isConnected)close()};
  head.append(heading);button(head,'rvClose',t('关闭','Close'),close);
  dialog.append(head,body,note);document.body.append(dialog);active={dialog,close};dialog.showModal();
  function run(fn){
   return async()=>{
    if(busy||!current())return;
    busy=true;const buttons=[...dialog.querySelectorAll('button, input, textarea')].filter(x=>!x.disabled);
    buttons.forEach(b=>b.disabled=true);msg(t('正在处理…','Working…'));
    try{await fn()}catch(e){if(current())msg(e.userMessage||t('请核对口令、恢复码与备份类型，当前内容未改动。','Check the password, recovery code and backup type. Your current draft is unchanged.'),true)}
    finally{busy=false;buttons.forEach(b=>b.disabled=false)}
   };
  }
  return {dialog,body,button,field,close,current,msg,run,signal:controller.signal};
 }
 function reject(s){throw Object.assign(new Error('review'),{userMessage:s})}
 function clean(d){
  if(!d||!Array.isArray(d.wages)||!Array.isArray(d.events)||!Array.isArray(d.evidence)||
    !['PRC','HK',''].includes(d.region)||d.wages.length>36||d.events.length>120||d.evidence.length>30)throw Error();
  const fields=(o,keys)=>Object.fromEntries(keys.map(k=>{
   if(typeof o[k]!=='string'||o[k].length>4000)throw Error();
   return [k,o[k]];
  }));
  return {...fields(d,['region','city','requests','narrative']),
   wages:d.wages.map(o=>fields(o,['period','due','paid'])),
   events:d.events.map(o=>fields(o,['id','period','amount','status'])),
   evidence:d.evidence.map(o=>fields(o,['name','date','source','purpose','excerpt']))};
 }
 function hasData(d){return !!(d.wages.some(r=>r.period||r.due||r.paid)||d.events.length||d.evidence.length||d.requests||d.narrative)}
 const download=(name,obj)=>{
  const a=el('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(obj)],{type:'application/octet-stream'}));
  a.download=name;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),60000);
 };
 async function request(payload,signal){
  if(!online||signal.aborted)throw Error();
  const c=new AbortController(),timer=setTimeout(()=>c.abort(),25000);
  const cancel=()=>c.abort();signal.addEventListener('abort',cancel,{once:true});
  try{
   const r=await fetch('/.netlify/functions/vault',{method:'POST',cache:'no-store',redirect:'error',
    referrerPolicy:'no-referrer',credentials:'omit',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal:c.signal});
   if(r.status===404)reject(t('没有找到这份备份，请核对恢复码。','Backup not found. Check the recovery code.'));
   if(!r.ok)throw Error();
   return await r.json();
  }catch(err){if(err.userMessage)throw err;reject(t('云端操作尚未确认。请保留恢复码，用“恢复”核实后再试。','Cloud action unconfirmed. Keep the code and check with Restore before retrying.'))}
  finally{clearTimeout(timer);signal.removeEventListener('abort',cancel)}
 }
 function backup(op,work){
  const kind=work?'work':'pay';
  const ui=sheet(work?t('办事工作区备份','Workspace backup'):t('工资复核备份','Pay review backup'));
  const {body,button,field,run,current,close,msg,signal}=ui;
  const tabs=el('div','','rvSwitch'),form=el('div');body.append(tabs,form);
  const options=work?['put','read']:online?[op,'put','read']:[op];
  const labels={save:t('加密下载','Save file'),load:t('打开文件','Open file'),put:t('云端备份','Cloud backup'),read:t('恢复与删除','Restore or delete')};
  const valid=()=>current()&&(!work||work.current());
  for(const key of options)button(tabs,'rvTab-'+key,labels[key],()=>draw(key));
  function draw(mode){
   if(!valid())return close();
   form.replaceChildren();msg('');
   tabs.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.id==='rvTab-'+mode)));
   const cloud=mode==='put'||mode==='read';
   const reading=mode==='read'||mode==='load';
   form.append(el('p',cloud?t('仅在主动备份时上传加密副本。恢复需要这份备份的恢复码和口令，二者请分开保管。每次保存都是独立副本，删除需逐份操作。','Only encrypted copies are uploaded on request. Keep the code and password separately. Each snapshot must be removed individually.'):
    t('文件只在本机加解密。换设备时请携带文件和口令。','Files are encrypted and opened on this device. Transfer the file and passphrase separately.')));
   if(!reading)form.append(el('small',work?t('保存工作区手稿和材料目录，原文件和对话不随档案上传。','Includes your workspace draft and index, excluding original files and chats.'):t('仅保存工资、补发记录、凭证摘录和申请草稿。恢复时需要重新授权。','Pay rows, adjustments, evidence excerpts and draft only. Consent is not restored.')));
   const file=mode==='load'?field(form,'rvFile',t('选择工资复核文件','Select a pay review file'),'file',{accept:'.bay'}):null;
   const code=mode==='read'?field(form,'rvCode',t('这份备份的恢复码','Recovery code'),'textarea',{rows:2,maxLength:100}):null;
   const pass=field(form,'rvPass',t('独立口令，至少 10 个字符','Separate passphrase, at least 10 characters'),'password',{maxLength:160});
   const confirmPass=!reading?field(form,'rvRepeat',t('再次输入口令','Repeat passphrase'),'password',{maxLength:160}):null;
   const actions=el('div','','rvActions');form.append(actions);
   function validate(){
    if(!crypto.subtle)reject(t('请通过 HTTPS 使用加密功能。','Open the secure HTTPS site to encrypt.'));
    if(pass.value.length<10||confirmPass&&pass.value!==confirmPass.value)reject(t('请检查口令长度和两次输入是否一致。','Check the length and make sure the passwords match.'));
   }
   async function process(remove){
    validate();
    if(!reading){
     const data=work?work.snapshot():clean(window.getPayReviewDraft());
     if(!work&&!hasData(data))reject(t('请先填写工资或补发记录。','Add a pay row or adjustment first.'));
     const erase=secret(), box=await studio.seal(pass.value,{schema,kind,data,erase});
     if(!valid())return;
     if(box.data.length>266600)reject(t('备份过大，请精简凭证摘录。','Shorten the evidence excerpts before saving.'));
     pass.value=confirmPass.value='';
     if(mode==='save'){download('BayLabor-pay.bay',box);msg(t('已生成加密文件，请妥善保存。','Encrypted file created. Keep it safe.'));return}
     const recovery=secret(),eraseHash=await hash(erase);
     if(!valid())return;
     const out=field(form,'rvRecovery',t('恢复码，仅在此处显示一次','Recovery code, shown once'),'textarea',{rows:3,readOnly:true,value:recovery});
     button(form,'rvCopy',t('复制恢复码','Copy code'),async()=>{try{await navigator.clipboard.writeText(recovery);out.select()}catch{out.focus();out.select()}});
     form.removeChild(actions);
     await request({op:'put',code:recovery,box,eraseHash},signal);
     if(valid())msg(t('已在 Netlify 保存密文。请先复制恢复码，丢失后不能找回。','Encrypted copy saved to Netlify. Copy the code now. A lost code cannot be recovered.'));
     return;
    }
    let box,key;
    if(file){
     const selected=file.files[0];
     if(!selected||selected.size>300000)reject(t('请选择有效的工资复核备份。','Choose a valid pay review file.'));
     box=JSON.parse(await selected.text());
    }else{
     key=code.value.replace(/\s+/g,'').toLowerCase();
     if(!/^[0-9a-f]{64}$/.test(key))reject(t('请输入 64 位恢复码。','Enter the 64-character code.'));
     box=(await request({op:'read',code:key},signal)).box;
    }
    if(!valid())return;
    const x=await studio.seal(pass.value,box,true);
    if(!valid()||x.schema!==schema||x.kind!==kind||!x.data||!/^[a-f0-9]{64}$/.test(x.erase))throw Error();
    if(remove){
     if(!confirm(t('永久删除这个恢复码对应的云端副本？本机文件和其他副本不变。','Permanently remove this cloud copy? Local files and other copies stay unchanged.')))return msg('');
     await request({op:'remove',code:key,erase:x.erase},signal);
     if(valid()){pass.value=code.value='';msg(t('该云端副本已删除。','Cloud copy deleted.'))}
     return;
    }
    if(work){close();work.restore(x.data);return}
    const restored=clean(x.data);
    if(hasData(window.getPayReviewDraft())&&!confirm(t('恢复将替换当前工资草稿，尚未保存的修改将丢失。继续吗？','Replace this pay draft and lose any unsaved changes?')))return msg('');
    close();window.openPayReview({draft:restored});
   }
   button(actions,'rvSubmit',mode==='put'?t('加密并上传','Encrypt and upload'):mode==='read'?t('解密恢复','Decrypt and restore'):labels[mode],run(()=>process(false)),'rvGo');
   if(code)button(actions,'rvRemove',t('删除此云备份','Delete this cloud copy'),run(()=>process(true)),'rvDanger');
  }
  draw(options[0]);
 }
 window.workspaceCloud=work=>{if(online)backup('put',work)};
 window.saveReviewFile=()=>backup('save');
 window.loadReviewFile=()=>backup('load');
 window.importReviewEvidence=()=>{
  const {body,button,field,run,close,msg,current,signal}=sheet(t('导入工资凭证','Import pay evidence'));
  body.append(el('p',t('仅在点击识别后将所选文件交给工合通服务读取。不会调用外部模型。请先遮盖无关信息，再核对原件和摘录。','Only the selected file goes to the app server when you choose Read. No separate model call. Hide unrelated details and check the excerpt against the original.')));
  const file=field(body,'rvFile',t('工资单或回执，最大 5 MB','Pay slip or receipt, up to 5 MB'),'file',{accept:'.pdf,.txt,.docx,.jpg,.jpeg,.png'});
  const read=button(body,'rvScan',t('识别文件','Read file'),run(async()=>{
   const src=file.files[0];
   if(!src||!src.size||src.size>5242880||!/\.(pdf|txt|docx|jpeg|jpg|png)$/i.test(src.name))
    return msg(t('请选择不超过 5 MB 的 PDF、图片、TXT 或 DOCX。','Select a PDF, image, TXT or DOCX up to 5 MB.'),true);
   const f=new FormData();f.append('file',src,'evidence.'+src.name.split('.').pop());f.append('lang',currentLang);
   const r=await workerFetch('/api/v3/worker/review/material',{method:'POST',body:f,signal});
   if(!current())return;
   if(!r.ok||!r.headers.get('content-type')?.includes('json'))return msg(t('未能读取文件，请核对清晰度和格式，或手动摘录。','Could not read this file. Check clarity and format or enter an excerpt manually.'),true);
   const out=await r.json();
   if(!current()||typeof out.text!=='string')return;
   read.hidden=true;file.parentElement.hidden=true;
   const label=out.kind==='rows'?t('按行识别，请逐项核实空位和金额。','Table recognized. Verify gaps and amounts.'):out.kind==='ocr'?t('图片文字，请核对列和数字。','OCR text. Verify the columns and figures.'):t('已读取文字。','Text extracted.');
   body.append(el('p',label+(out.clipped?t(' 仅显示前 12,000 字。',' Showing the first 12,000 characters.'):'')+t(' 仅带入选中的文字，最多 1,200 字。',' Select an excerpt of at most 1,200 characters.')));
   const name=field(body,'rvName',t('凭证名称','Document label'),'text',{maxLength:120,value:t('工资凭证','Pay record')});
   const excerpt=field(body,'rvExcerpt',t('核对并编辑摘录','Check and edit text'),'textarea',{rows:7,value:out.text});
   const attach=button(body,'rvAttach',t('确认加入证据目录','Add to evidence'),()=>{
    const draft=window.getPayReviewDraft(),a=excerpt.selectionStart,b=excerpt.selectionEnd;
    const quote=(a===b?excerpt.value:excerpt.value.slice(a,b)).trim();
    if(!name.value.trim()||quote.length<1||quote.length>1200)return msg(t('请填名称，并选取或编辑 1 至 1,200 字的摘录。','Add a name and select or edit an excerpt of 1–1,200 characters.'),true);
    if(draft.evidence.length>=30)return msg(t('证据目录已满。','Evidence list full.'),true);
    draft.evidence.push({name:name.value.trim(),excerpt:quote,source:'',date:'',purpose:''});
    delete draft.draft_id;draft.version=1;close();window.openPayReview({draft});
   },'rvGo');
   attach.onmousedown=e=>e.preventDefault();
   msg('');
  }),'rvGo');
 };
})();
