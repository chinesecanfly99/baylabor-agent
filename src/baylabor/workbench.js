// Shared layout controls do not submit requests or persist case data.
const workbench=(()=>{
 const desktop=matchMedia('(min-width: 1024px)');
 const modal=byId('taskDesk');
 const label=(zh,en)=>currentLang==='en'?en:L(zh);
 let wide=false;
 function size(){
  const b=byId('deskExpand');
  if(!b)return;
  modal.classList.toggle('expanded',wide&&desktop.matches);
  b.setAttribute('aria-pressed',String(wide));
  b.textContent=wide?label('恢复分屏','Split view'):label('展开宽屏','Expand');
 }
 function present(){
  if(desktop.matches)modal.show();else modal.showModal();
  size();
 }
 desktop.addEventListener('change',()=>{
  if(!modal.open)return;
  const focus=modal.contains(document.activeElement)?document.activeElement:null;
  modal.close();wide=false;present();focus?.focus({preventScroll:true});
 });
 // The native dialog has to change modality at the breakpoint. A queued close
 // from that transition must not discard the form or cancel an active run.
 modal.addEventListener('close',e=>{if(modal.open)e.stopImmediatePropagation()},true);
 document.addEventListener('keydown',e=>{
  if(e.key!=='Escape'||!modal.open||!desktop.matches||document.querySelector(':modal'))return;
  if(!modal.contains(document.activeElement))return;
  const other=byId('deskOther');
  if(other.open){other.open=false;other.querySelector('summary').focus()}
  else if(wide){wide=false;size()}else modal.close();
  e.stopPropagation();e.preventDefault();
 },true);
 function mount(){
  wide=false;
  byId('deskExpand').onclick=()=>{wide=!wide;size()};
  present();
 }
 const categories=()=>[
  [label('核对与法规','Review & sources'),'plan','pay','research','policy','monitor'],
  [label('证据与申请','Evidence & drafts'),'files','timeline','form','letter','bundle'],
  [label('求职与跟进','Jobs & follow-up'),'employer','jobs','resume','mail','reply']
 ];
 function menu(active,names,hk,select){
  const entries={
   plan:['核','看缺口，备好下一问','Review open questions'],
   pay:['算','逐月算差额与加班','Compare monthly payments'],
   research:['查','查办事入口和原文','Find official guidance'],
   policy:['法','分开看法规与案例','Review rules and cases'],
   monitor:['讯','跟踪公开政策动态','Track public updates'],
   files:['证','整理并去重材料','Organise evidence'],
   timeline:['序','按日期梳理经过','Build a timeline'],
   form:['拟',hk?'准备调停材料':'预填仲裁申请','Prepare a local draft'],
   letter:['函','书面核对未付工资','Request a pay review'],
   bundle:['包','打包交给专业人士','Collect files for advice'],
   employer:['企','比对招聘和签约主体','Check company names'],
   jobs:['岗','按经历比较岗位','Compare job listings'],
   resume:['历','按目标准备多个版本','Tailor your CV'],
   mail:['信','检查附件和正文','Review a draft email'],
   reply:['回','梳理回信与跟进日','Review the next steps']
  };
  if(hk)names.form=label('劳资调停准备单','Conciliation notes');
  const nav=modal.querySelector('.deskTabs');
  let n=0;
  nav.innerHTML=categories().map(([group,...keys])=>'<section><small>'+group+'</small>'+keys.map(k=>{
    const [icon,zh,en]=entries[k];n++;
    return '<button aria-pressed="'+(k===active)+'" data-desk="'+k+'"><i aria-hidden="true">'+(currentLang==='en'?String(n).padStart(2,'0'):L(icon))+'</i><span>'+names[k]+'<small>'+label(zh,en)+'</small></span></button>';
  }).join('')+'</section>').join('');
  nav.querySelectorAll('button').forEach(b=>b.onclick=()=>select(b.dataset.desk));
  const review=document.createElement('button');
  review.type='button';review.id='deskPayReview';
  review.innerHTML='<i aria-hidden="true">'+stroke('payreview')+'</i><span>'+tr('工资与证据复核','薪金與證據核對','Pay & evidence')+'<small>'+tr('补发、冲销与逐月图表','補發、沖銷與逐月圖表','Adjustments and monthly charts')+'</small></span>';
  review.onclick=()=>{byId('deskOther').open=false;openPayReview()};
  nav.querySelector('section')?.prepend(review);
 }
 function related(node,buttons){
  const items=buttons.filter(Boolean);
  if(!items.length)return;
  const div=document.createElement('div');
  div.className='relatedTools';
  const heading=document.createElement('small');
  heading.textContent=label('关联工具','Related tools');
  div.append(heading,...items);node.append(div);
 }
 function filters(list,rows){
  const panel=byId('fileFilters');
  const q=panel.querySelector('input');
  const chips=panel.querySelector('nav');
  let selected='';
  const categories=[...new Set(rows.map(r=>r.category||r.source))];
  chips.replaceChildren();
  const count=panel.querySelector('small');
  function refresh(){
   const term=q.value.trim().toLowerCase();
   let total=0;
   rows.forEach((r,i)=>{
    const item=list.children[i];
    item.hidden=!!(selected&&selected!==(r.category||r.source))||![r.name,r.date,r.source,r.purpose].join(' ').toLowerCase().includes(term);
    if(!item.hidden)total++;
   });
   count.textContent=term||!total?total+' / '+rows.length+(total?'':label(' · 无匹配材料',' · No matches')):'';
  }
  for(const key of ['',...categories]){
   const chip=document.createElement('button');
   const short=currentLang==='en'?key:key.replace(/记录$|記錄$/,'').replace('用工文件','合同');
   chip.textContent=(short||label('全部','All'))+' '+rows.filter(r=>!key||(r.category||r.source)===key).length;
   chip.setAttribute('aria-pressed',String(!key));
   chip.onclick=()=>{
    selected=key;for(const b of chips.children)b.setAttribute('aria-pressed',String(chip===b));
    refresh();
   };
   chips.append(chip);
  }
  q.oninput=refresh;refresh();
 }
 return {menu,mount,related,filters};
})();
// The textarea is the canonical bulk input. Invalid rows never become a
// different, valid set of numbers. The server rechecks each submitted row.
function monthlyPay(raw,hk,t){
 const length=hk?5:7, standard=byId('svcStd');
 const fields=[t('月份','Month'),t('同口径应付','Expected'),t('已付','Paid'),t('约定时薪','Hourly rate'),hk?t('加班时数','Hours'):t('工作日延时','Weekday'),t('休息日未补休','Rest days'),t('法定休假日','Holidays')].slice(0,length);
 const host=document.createElement('div');
 host.className='payGrid';
 host.innerHTML='<div class="pjBar"><b>'+t('逐月核对','Monthly entries')+'</b><span>'+(hk?'HKD':'CNY')+'</span></div><div id="payMonths"></div>'+
  '<button type="button" id="payAdd">＋ '+t('加一个月','Add month')+'</button><output id="payPreview" aria-live="polite"></output>'+
  '<details class="deskFold" id="payBulk"><summary>'+t('批量粘贴','Paste multiple rows')+'</summary></details>';
 const wrap=raw.closest('label'),hint=wrap.nextElementSibling;
 wrap.before(host);
 const bulk=byId('payBulk'),list=byId('payMonths'),preview=byId('payPreview');
 bulk.append(wrap,hint);
 if(standard)preview.before(standard.closest('label'));
 const parse=()=>raw.value.trim().split(/\n/).filter(x=>x.trim()).map(x=>x.trim().split(/[\s，,]+/));
 let writing=false;
 const rows=()=>[...list.children].map(card=>[...card.querySelectorAll('input')].map(i=>i.value.trim()));
 const money=n=>(n/100).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
 function errorFor(a){
  if(!/^\d{4}-(0[1-9]|1[0-2])$/.test(a[0]))return t('请填有效月份','Check the month');
  if(![3,length].includes(a.length)||a.slice(1).some((x,i)=>!(i===2?/^\d+(\.\d{1,4})?$/:/^\d+(\.\d{1,2})?$/).test(x)||+x>(i<2?1e7:i===2?1e5:744)))return t('请检查金额及加班列','Check pay and overtime');
  if(a.length>3&&!(+a[3]>0))return t('加班时薪须为正数','Enter an hourly rate');
  return '';
 }
 function feedback(){
  let gap=0,ot=0,excess=0;const seen=new Set(),lines=parse();
  if(!lines.length){preview.textContent=t('填入应付和已付后显示试算。','Enter expected and paid amounts to preview.');return}
  if(lines.length>36){preview.textContent=t('每次最多 36 个月','Limit 36 months');return}
  for(const [i,row] of lines.entries()){
   let err=errorFor(row);
   if(seen.has(row[0]))err=t('月份重复','Duplicate month');
   if(err){preview.textContent=(i+1)+' · '+err;return}
   seen.add(row[0]);
   const [,due,paid,h=0,a=0,b=0,c=0]=row;
   const difference=Math.round(due*100)-Math.round(paid*100);
   gap+=Math.max(0,difference);
   excess+=Math.max(0,-difference);
   // Integer arithmetic, half up per month (hourly to four decimals, time to two).
   const factors= Math.round(a*100)*(hk?2:3)+Math.round(b*100)*4+Math.round(c*100)*6;
   ot+=Math.floor((Math.round(h*10000)*factors+10000)/20000);
  }
  preview.textContent=t('差额试算 ','Gap ')+money(gap)+(excess?t(' · 超出应付另列 ',' · Above expected, separate ')+money(excess):'')+'　·　'+(ot&&standard&&!standard.checked?t('勾选标准工时后试算加班','Confirm standard hours'):t('加班另列 ','Overtime ')+money(ot));
 }
 function sync(){
  raw.value=rows().map(parts=>{
   const overtime=parts.slice(3).some(Boolean);
   if(!parts.some(Boolean))return '';
   return parts.slice(0,overtime?length:3).map((v,i)=>v?(/^[\d.]+$/.test(v)||!i?v:'—'):(i>3?'0':'—')).join(' ');
  }).filter(Boolean).join('\n');
  writing=true;raw.dispatchEvent(new Event('input',{bubbles:true}));writing=false;feedback();
 }
 function card(values=[]){
  const el=document.createElement('div');el.className='payMonth';
  const optional=document.createElement('details');
  optional.innerHTML='<summary>'+t('加班时数（选填）','Overtime (optional)')+'</summary><div></div>';
  optional.open=values.length>3;
  fields.forEach((label,i)=>{
   const field=document.createElement('label');field.textContent=label;
   const input=document.createElement('input');
   input.type=i?'text':'month';input.autocomplete='off';input.maxLength=13;
   if(i)input.inputMode='decimal';
   input.placeholder=i?'0.00':'YYYY-MM';
   input.value=values[i]&&values[i]!=='—'?values[i]:'';
   input.oninput=sync;field.append(input);
   (i<3?el:optional.lastChild).append(field);
  });
  const remove=document.createElement('button');remove.type='button';remove.textContent=t('移除','Remove');
  remove.onclick=()=>{el.remove();if(!list.children.length)card();sync()};
  el.append(optional,remove);list.append(el);
  return el;
 }
 function fill(){
  const lines=parse();list.replaceChildren();
  if(lines.some(a=>errorFor(a))||lines.length>36){
   bulk.open=true;byId('payAdd').disabled=true;
  }else{
   byId('payAdd').disabled=false;
   if(!lines.length)card();else lines.forEach(card);
  }
  feedback();
 }
 byId('payAdd').onclick=()=>{
  if(list.children.length>=36){preview.textContent=t('每次最多 36 个月','Limit 36 months');return}
  card().querySelector('input').focus();
 };
 raw.addEventListener('input',()=>{if(!writing)fill()});
 standard?.addEventListener('input',feedback);fill();
}
