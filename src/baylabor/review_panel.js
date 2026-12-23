/* Pay review: one ephemeral draft per active conversation, no browser storage. */
;(() => {
  'use strict';
  const api = '/api/v3/worker/review/';
  const limits = {wages:36, events:120, evidence:30};
  const templates = {
    wages:{period:'',due:'',paid:''},
    events:{id:'',period:'',amount:'',status:'confirmed'},
    evidence:{name:'',source:'',date:'',purpose:'',excerpt:''}
  };
  const cols = ['period','currency','region','gap'];
  const lang = () => typeof currentLang === 'string' ? currentLang : document.documentElement.lang;
  const owner = () => typeof activeDossierId === 'string' ? activeDossierId : '';
  const copy = data => JSON.parse(JSON.stringify(data));
  const uid = () => Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
  const esc = x => String(x ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let modal, s;
  const locale = () => s?.language || lang() || 'zh-CN';
  window.reviewPanelLocale = locale;
  const t = (cn,hk,en) => locale()==='en' ? en : locale()==='zh-HK' ? hk : cn;
  const icons = {
    book:'M5 3h14v18l-3-2-2 2-2-2-2 2-2-2-3 2V3z M9 8h6 M9 12h2 M13 15l2 2 3-4',
    close:'M6 6l12 12M18 6L6 18', plus:'M12 5v14M5 12h14',
    trash:'M4 7h16M9 7V4h6v3 M6 7l1 13h10l1-13M10 10v7m4-7v7',
    back:'M20 12H4m7-7-7 7 7 7', next:'M4 12h16m-7-7 7 7-7 7',
    save:'M4 16v4h16v-4M12 3v12m-5-5 5 5 5-5',
    file:'M3 7h7l2 2h9v11H3z M3 7V4h8l2 2h6v3',
    lock:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3m-4 4v3',
    chart:'M4 4v16h16M9 15v-4m5 4V6m5 9V9', check:'M5 12l5 5L20 7'
  };
  const icon = key => '<svg class="pr-icon" aria-hidden="true" viewBox="0 0 24 24"><path d="'+icons[key]+'"/></svg>';
  const btn = (act,label,ico='',cls='',attrs='') => '<button type="button" class="pr-btn '+cls+'" data-pr="'+act+'" '+attrs+'>'+(ico?icon(ico):'')+'<span>'+esc(label)+'</span></button>';
  const $ = q => modal.querySelector(q);
  const id = a => '[data-pr="'+a+'"]';
  const active = state => !!state && s===state && owner()===state.owner && modal?.open;
  const str = x => typeof x==='string' || typeof x==='number' ? String(x) : '';
  const labels = () => ({
    period:t('工资月份','工資月份','Pay month'),due:t('应实发','應實發','Net due'),
    paid:t('原到账','原到帳','Initially paid'),currency:t('币种','幣種','Currency'),
    region:t('工作地','工作地','Work region'),gap:t('差额','差額','Difference'),
    confirmed:t('已到账','已入帳','Confirmed'),pending:t('待核实','待核實','Pending'),
    reversed:t('已冲销','已沖銷','Reversed'),pay:t('工资核对表','工資核對表','Pay statement'),
    letter:t('催付函草稿','催款函草稿','Payment request'),evidence:t('证据目录','證據目錄','Evidence index'),
    application:t('申请草稿','申請草稿','Application draft')
  });
  function draft(src={}){
    const rows = key => Array.isArray(src?.[key]) ? src[key].map(r=>Object.fromEntries(
      Object.entries(templates[key]).map(([k,v])=>[k,str(r?.[k] ?? v)]))) : [];
    const wages=rows('wages');
    return {draft_id:/^[a-zA-Z0-9_-]{8,64}$/.test(str(src?.draft_id)) ? str(src.draft_id) : uid(),
      version:Number.isSafeInteger(src?.version)&&src.version>0 ? src.version : 1,
      region:['PRC','HK'].includes(src?.region)?src.region:'',
      city:src?.region==='PRC'?str(src.city):'', wages:wages.length?wages:[{...templates.wages}],
      events:rows('events'), evidence:rows('evidence'),requests:str(src?.requests),narrative:str(src?.narrative)};
  }
  function initial(opts={}){
    return {owner:owner(), language:opts.lang||lang(), d:draft(opts.draft),
      tab:'pay', consent:false, preview:[], review:null, onlyFlags:false, examples:new Set(),
      more:!!(opts.draft?.evidence?.length||opts.draft?.requests||opts.draft?.narrative),
      calc:Array(8).fill(''), cite:{title:'',article:'',period:'',facts:'',proposed:''},
      pending:null, extra:null, zipOK:false};
  }
  function post(path,body,signal){
    const fn=typeof workerFetch==='function'?workerFetch:window.fetch.bind(window);
    return fn(api+path,{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify(body),cache:'no-store',signal});
  }
  function stop(state){
    state.pending?.abort();
    state.pending=null;
  }
  function revoke(state){
    if(!state) return;
    stop(state);
    if(state.submitted){
      const draft_id=state.d.draft_id;
      state.d.draft_id=uid();
      state.submitted=false;
      post('revoke',{draft_id}).catch(()=>{});
    }
    state.consent=false; state.review=null; state.preview=[]; state.zipOK=false;
  }
  function changed(){
    stop(s);
    s.review=null; s.zipOK=false; s.extra=null;
    if(s.tab==='pay') window.dispatchEvent(new CustomEvent('payreviewchange',{detail:copy(s.d)}));
  }
  function close(){
    if(!modal?.open) return;
    revoke(s);
    modal.close(); modal.replaceChildren();
  }
  window.clearPayReview = () => { close(); s=null; };
  window.getPayReviewDraft = () => s && s.owner===owner() ? copy(s.d) : draft();
  window.openPayReview = (opts={})=>{
    if(!modal){
      modal=document.createElement('dialog');
      modal.id='payReviewPanel';
      modal.setAttribute('aria-labelledby','prTitle');
      document.body.appendChild(modal);
      modal.addEventListener('cancel',e=>{e.preventDefault();close();});
      modal.addEventListener('click',click);
      modal.addEventListener('input',edit);
    }
    if(!s || s.owner!==owner() || opts.draft){
      const rotate=s?.submitted && opts.draft?.draft_id===s.d.draft_id;
      const sample=s && s.owner===owner() && s.examples.has('pay') && opts.draft?.draft_id===s.d.draft_id;
      revoke(s);
      s=initial(opts);
      if(rotate)s.d.draft_id=uid();
      if(sample)s.examples.add('pay');
    }else{
      revoke(s);s.language=opts.lang||lang();s.tab='pay';s.extra=null;
    }
    if(['calc','cite'].includes(opts.tab)) s.tab=opts.tab;
    render();
    if(!modal.open) modal.showModal();
    if(opts.draft) changed();
    return modal;
  };
  const entry = (path,label,value,opts={})=>{
    const {type='text',max=40,hint='',numeric=false,choices}=opts;
    const attrs='data-bind="'+path+'" aria-label="'+esc(label)+'"';
    const content=choices?'<select '+attrs+'>'+choices.map(([k,v])=>'<option value="'+esc(k)+'" '+(value===k?'selected':'')+'>'+esc(v)+'</option>').join('')+'</select>'
      :type==='area'?'<textarea '+attrs+' rows="3" maxlength="'+max+'" placeholder="'+esc(hint)+'">'+esc(value)+'</textarea>'
      :'<input '+attrs+' type="'+type+'" '+(numeric?'inputmode="'+numeric+'" ':'')+'maxlength="'+max+'" placeholder="'+esc(hint)+'" value="'+esc(value)+'">';
    return '<label class="pr-field"><span>'+esc(label)+'</span>'+content+'</label>';
  };
  const amountField=(path,label,value)=>entry(path,label,value,{numeric:'decimal',max:16,hint:'0.00'});
  const check=(key,label,on)=>'<label class="pr-check"><input type="checkbox" data-bind="'+key+'" '+(on?'checked':'')+'><span>'+esc(label)+'</span></label>';
  const help = text=>'<p class="pr-help">'+esc(text)+'</p>';
  const panel = (title,body,tools='')=>'<section class="pr-card"><div class="pr-between"><h3>'+esc(title)+'</h3>'+tools+'</div>'+body+'</section>';
  function header(){
    const tabs=[['pay',t('逐月工资','逐月工資','Monthly pay')],['calc',t('香港结算','香港結算','HK settlement')],['cite',t('引文核验','引文核實','Citations')]];
    return '<div class="pr-head"><div class="pr-between"><h2 id="prTitle">'+icon('book')+t('工资复核','工資覆核','Pay review')+'</h2>'+
      '<div class="pr-between">'+(s.review?'':resetBtn())+btn('close',t('关闭','關閉','Close'),'close','pr-icon-only')+'</div></div><nav aria-label="'+t('复核工具','覆核工具','Review tools')+'">'+
      tabs.map(([k,v])=>btn('tab:'+k,v,'','pr-tab','aria-pressed="'+(s.tab===k)+'"')).join('')+'</nav></div>';
  }
  const sampleBtn=()=>btn('sample',t('填入示例','填入範例','Try sample'),'','pr-link');
  const resetBtn=()=>btn('reset',t('清空','清空','Clear'),'','pr-subtle');
  function tools(){
    return '<div class="pr-tools">'+(s.examples.has(s.tab)?'<b class="pr-tag">'+t('虚构示例','虛構範例','Sample only')+'</b>':sampleBtn())+
      (s.tab==='pay'?btn('annual',t('年度工资分析','年度薪金分析','Annual report'),'book','pr-primary')+btn('import',t('导入凭证','匯入憑證','Import evidence'),'file')+
      btn('save',t('加密保存','加密儲存','Save encrypted'),'lock')+
      btn('load',t('读取草稿','讀取草稿','Load draft'),''):'')+'</div>';
  }
  const del = (type,i)=>btn('remove:'+type+':'+i,t('删除','刪除','Remove')+' '+(i+1),'trash','pr-icon-only pr-remove');
  const add = (type,label)=>btn('add:'+type,label,'plus','pr-add',s.d[type].length>=limits[type]?'disabled':'');
  const cities = () => [['',t('不指定','不指定','Unspecified')],['北京',t('北京','北京','Beijing')],['上海',t('上海','上海','Shanghai')],['深圳',t('深圳','深圳','Shenzhen')],['广州',t('广州','廣州','Guangzhou')],['杭州',t('杭州','杭州','Hangzhou')]];
  const regions = () => [['',t('请选择','請選擇','Choose region')],['PRC',t('中国内地 · CNY','中國內地 · CNY','Mainland China · CNY')],['HK',t('香港 · HKD','香港 · HKD','Hong Kong · HKD')]];
  function wages(){
    const d=s.d,l=labels();
    const region='<div class="pr-region">'+entry('region',l.region,d.region,{choices:regions()})+
      (d.region==='PRC'?entry('city',t('城市','城市','City'),d.city,{choices:cities()}):'')+'</div>';
    const body=d.wages.map((w,i)=>{
      const path='wages.'+i+'.';
      return '<div class="pr-line pr-wage" data-row="wages.'+i+'">'+entry(path+'period',l.period,w.period,{type:'month'})+
        amountField(path+'due',l.due,w.due)+amountField(path+'paid',l.paid,w.paid)+
        (d.wages.length>1?del('wages',i):'')+'</div>';
    }).join('');
    return panel(t('工资单与原到账','糧單與原到帳','Payslips and initial payments'),region+
      help(t('每月填一行。原到账不含后续补发，确实未收到请填 0。','每月填一行。原到帳不包括其後補發，確實未收到請填 0。','One row per month. Exclude later payments. Enter 0 if nothing arrived.'))+
      body+add('wages',t('添加月份','新增月份','Add month')));
  }
  function events(){
    const l=labels();
    const months=[['',t('请选择','請選擇','Select')],...[...new Set(s.d.wages.map(w=>w.period).filter(Boolean))].map(m=>[m,m])];
    const body=s.d.events.map((r,i)=>{
      const p='events.'+i+'.';
      const choices=r.period&&!months.some(([m])=>m===r.period)?[...months,[r.period,r.period+' ⚠']]:months;
      return '<div class="pr-line pr-event" data-row="events.'+i+'">'+
        entry(p+'period',l.period,r.period,{choices})+entry(p+'id',t('流水号','流水編號','Reference'),r.id,{max:64})+
        amountField(p+'amount',t('金额','金額','Amount'),r.amount)+entry(p+'status',t('状态','狀態','Status'),r.status,
          {choices:['confirmed','pending','reversed'].map(k=>[k,l[k]])})+del('events',i)+'</div>';
    }).join('');
    return panel(t('补发与冲销','補發與沖銷','Later payments and reversals'),
      help(t('只计已到账的补发。发生冲销时，把原流水改为“已冲销”。','只計已入帳的補發。發生沖銷時，將原流水改為「已沖銷」。','Only confirmed payments count. For a reversal, change the original payment status to Reversed.'))+
      body+add('events',t('添加流水','新增流水','Add payment')));
  }
  function optional(){
    const d=s.d;
    const evidence=d.evidence.map((r,i)=>{
      const p='evidence.'+i+'.';
      return '<div class="pr-evidence" data-row="evidence.'+i+'"><div class="pr-between"><strong>'+t('凭证','憑證','Evidence')+' '+(i+1)+'</strong>'+del('evidence',i)+'</div><div class="pr-pair">'+
        entry(p+'name',t('名称','名稱','Name'),r.name,{max:240})+entry(p+'date',t('日期','日期','Date'),r.date,{type:'date'})+
        entry(p+'source',t('来源','來源','Source'),r.source,{max:120})+entry(p+'purpose',t('证明事项','證明事項','What it shows'),r.purpose,{max:220})+'</div>'+
        entry(p+'excerpt',t('凭证摘录','憑證摘錄','Excerpt'),r.excerpt,{type:'area',max:1200})+'</div>';
    }).join('');
    return '<details class="pr-card pr-more" '+(s.more?'open':'')+'><summary>'+t('凭证与申请草稿','憑證與申請草稿','Evidence and application')+' · '+t('选填','選填','Optional')+
      (d.evidence.length?' ('+d.evidence.length+')':'')+'</summary>'+evidence+add('evidence',t('添加凭证','新增憑證','Add evidence'))+
      help(t('同时填写诉求和事实才会生成申请草稿。','同時填寫訴求和事實才會產生申請草稿。','An application draft needs both a request and a factual summary.'))+
      entry('requests',t('具体诉求','具體訴求','Your request'),d.requests,{type:'area',max:1400})+
      entry('narrative',t('事实经过','事實經過','What happened'),d.narrative,{type:'area',max:3000})+'</details>';
  }
  const note=(msg)=>'<div class="pr-callout">'+icon('lock')+'<span>'+esc(msg)+'</span></div>';
  function scope(){
    return panel(t('出件范围','文件範圍','Document scope'),
      '<ul class="pr-list"><li>'+t('按月对比应发与实收，补发计入对应月份。','逐月比較應發與實收，補發計入所屬月份。','Compare net pay with receipts for each pay month.')+'</li><li>'+
      t('生成工资表和催付函草稿。附凭证可加目录。','產生工資表和催款函草稿。附憑證可加目錄。','Prepare a pay statement and a payment request. Add evidence for an index.')+'</li></ul>')+
      panel(t('共享预览','分享預覽','Sharing preview'),help(t('选填。仅模拟所选字段，不发送给第三方，也不改变 ZIP 内容。','選填。只預覽所選欄位，不傳給第三方，亦不影響 ZIP 內容。','Optional. Preview selected fields only. Nothing is shared, and ZIP contents stay the same.'))+
        '<div class="pr-shares">'+cols.map(k=>check('share.'+k,labels()[k],s.preview.includes(k))).join('')+'</div>')+
      note(t('请勿填写真实姓名、证件号或银行账号。','請勿填寫真實姓名、證件號碼或銀行戶口。','Leave out names, ID numbers and bank details.'));
  }
  const total = (label,val,cls='')=>'<div class="pr-total '+cls+'"><span>'+esc(label)+'</span><strong>'+esc(val)+'</strong></div>';
  const fmt=x=>Number(x).toLocaleString(locale(),{minimumFractionDigits:2,maximumFractionDigits:2});
  const rowJump=row=>'jump:wages:'+s.d.wages.findIndex(w=>w.period===row.period);
  function monthChart(row){
    const gap=Number(row.gap),l=labels();
    const scale=Math.max(1,...s.review.data.rows.flatMap(r=>[Number(r.due),Number(r.adjusted_paid)]));
    const bar=(label,num,kind)=>'<div class="pr-bar"><span>'+label+'</span><i><b class="'+kind+'" style="width:'+Math.min(100,100*Number(num)/scale)+'%"></b></i><strong>'+fmt(num)+'</strong></div>';
    const status=gap>0?t('少付','少付','Short'):gap<0?t('多付','多付','Excess'):t('已核平','已核平','Matched');
    const badge='<b class="pr-badge">'+status+(gap?' '+fmt(Math.abs(gap)):'')+'</b>';
    return '<article class="pr-month '+(gap>0?'pr-short':gap<0?'pr-over':'')+'"><div class="pr-between"><strong>'+esc(row.period)+'</strong>'+badge+'</div>'+
      bar(l.due,row.due,'pr-target')+bar(t('实收','實收','Received'),row.adjusted_paid,'pr-paid')+
      '<div class="pr-between">'+help(l.paid+' '+fmt(row.paid)+' ＋ '+t('已补发','已補發','Later pay')+' '+fmt(row.confirmed))+
        btn(rowJump(row),t('核对这月','核對此月','Edit month'),'next','pr-link')+'</div></article>';
  }
  function resultView(){
    const a=s.review.data,l=labels(),rows=a.rows;
    const pending=a.pending_ids||[], reversed=a.reversed_ids||[];
    const events=s.review.body.events, flaggedMonths=new Set();
    let warnings='';
    // Link to the status retained by the review even when an older notice was replayed.
    for(const [list,status] of [[pending,'pending'],[reversed,'reversed']]){
      list.forEach(code=>{
        const i=events.findIndex(e=>e.id===code&&e.status===status);
        if(i<0)return;
        flaggedMonths.add(events[i].period);
        warnings+=btn('jump:events:'+i,l[status]+' · '+code+' · '+events[i].period,'next','pr-warning');
      });
    }
    const focus=rows.filter(row=>Number(row.gap)!==0||flaggedMonths.has(row.period));
    if(a.duplicate_count) warnings+=help(t('重复流水已去重','重複流水已去重','Duplicate payments removed')+' × '+a.duplicate_count);
    const matched=focus.length===0;
    const chart=panel(t('逐月对照','逐月對照','Monthly comparison')+' · '+esc(a.currency),
      help(t('少付和多付分开列示，不跨月抵销。','少付和多付分開顯示，不跨月抵銷。','Shortfalls and excess payments are kept separate across months.'))+
      (s.onlyFlags?focus:rows).map(monthChart).join(''),matched?'':btn('filter',s.onlyFlags?t('显示全部','顯示全部','Show all'):t('只看异常','只看異常','Issues only')+' ('+focus.length+')','','pr-link','aria-pressed="'+s.onlyFlags+'"'));
    const files=panel(t('压缩包内容','壓縮檔內容','ZIP contents'),'<ul class="pr-files">'+a.files.map(file=>'<li>'+icon('check')+esc(l[file]||file)+'</li>').join('')+'</ul>');
    const fields=Object.entries(a.preview?.fields||{}).map(([k,v])=>'<div><dt>'+esc(l[k]||k)+'</dt><dd>'+esc(v)+'</dd></div>').join('');
    const summary=panel(t('共享预览','分享預覽','Sharing preview'),(fields?'<dl>'+fields+'</dl>':'')+help(t('未对外发送。','未對外傳送。','Nothing was sent externally.')));
    return '<div class="pr-between pr-heading"><h3>'+t('复核结果','覆核結果','Review results')+' · '+esc(a.currency)+'</h3>'+
      (s.examples.has('pay')?'<b class="pr-tag">'+t('虚构示例','虛構範例','Sample only')+'</b>':'')+
      btn('edit',t('修改记录','修改記錄','Edit records'),'back')+'</div>'+
      '<div class="pr-totals">'+total(t('未付合计','未付合計','Outstanding'),fmt(a.outstanding),'pr-primary-value')+
      total(t('多付合计','多付合計','Excess paid'),fmt(a.excess))+total(t('已复核月份','已覆核月份','Months reviewed'),rows.length)+'</div>'+
      '<div class="pr-split"><div>'+chart+'</div><div class="pr-stack">'+
      (warnings?panel(t('未计入与去重','未計入與去重','Excluded payments'),warnings):'')+files+summary+
      btn('revoke',t('撤销授权并返回','撤銷授權並返回','Revoke consent and return'),'lock','pr-link')+'</div></div>';
  }
  const calcNames=()=>[
    t('前段月薪','前段月薪','Earlier monthly pay'),t('后段月薪','後段月薪','Later monthly pay'),
    t('前段整月数','前段整月數','Earlier months'),t('后段整月数','後段整月數','Later months'),
    t('已核定可抵销额','已核定可抵銷額','Approved MPF offset'),t('代通知金','代通知金','Pay in lieu of notice'),
    t('假期款','假期款','Leave pay'),t('已付款','已付款','Amount paid')
  ];
  const safeLink=(url)=>/^https:\/\//i.test(url||'')?'<a class="pr-source" href="'+esc(url)+'" target="_blank" rel="noreferrer noopener">'+t('查看官方来源','查看官方來源','Open official source')+' ↗</a>':'';
  function calcView(){
    const names=calcNames();
    const sheet=panel(t('香港离职结算 · HKD','香港離職結算 · HKD','HK termination worksheet · HKD'),
      help(t('按 2025-05-01 前后分段，输入已核定的月薪和整月数。没有的项目填 0，未知留空。','以 2025-05-01 劃分前後段，填入已核定的月薪及整月數。沒有的項目填 0，未知留空。','Split at 1 May 2025. Use agreed monthly wages and whole months. Enter 0 for none. Leave unknowns blank.'))+
      '<div class="pr-pair">'+names.map((n,i)=>entry('calc.'+i,n,s.calc[i],{numeric:[2,3].includes(i)?'numeric':'decimal',max:14})).join('')+'</div>');
    const info=note(t('仅作已确认金额的试算。抵销额只填已核准的雇主强制供款，不合并遣散费与长期服务金，也不判断资格。','僅試算已確認金額。抵銷額只填已核准的僱主強制性供款，不合併遣散費與長期服務金，亦不判斷資格。','Enter only approved mandatory employer contributions as the offset. This estimate does not determine eligibility or combine severance with long service pay.'));
    return '<div class="pr-split">'+sheet+'<div class="pr-stack">'+info+'<div id="prExtra">'+extraView()+'</div></div></div>';
  }
  function citeView(){
    const c=s.cite;
    return '<div class="pr-split">'+panel(t('核对法条原文','核對法條原文','Check statutory wording'),
      entry('cite.title',t('法规全称','法規全名','Official title'),c.title,{max:100})+
      '<div class="pr-pair">'+entry('cite.article',t('条号','條號','Article number'),c.article,{numeric:'numeric',max:4})+
      entry('cite.period',t('适用月份','適用月份','Relevant month'),c.period,{type:'month'})+'</div>'+
      entry('cite.facts',t('要核对的事项','要核對的事項','Issue to check'),c.facts,{type:'area',max:1500})+
      entry('cite.proposed',t('待核引文（选填）','待核引文（選填）','Proposed quote (optional)'),c.proposed,{type:'area',max:500}))+
      '<div class="pr-stack">'+note(t('只比对已收录的法条和适用期间。摘录不代表已核实你的法律结论。','僅比對已收錄的法條及適用期間。摘錄不代表已核實你的法律結論。','Checks indexed provisions and dates only. A matching extract does not establish a legal conclusion.'))+
      '<div id="prExtra">'+extraView()+'</div></div></div>';
  }
  function extraView(){
    const a=s.extra;
    if(!a) return '';
    if(s.tab==='calc'){
      if(a.status!=='ready'){
        const missing=calcNames().filter((_,i)=>!s.calc[i].trim());
        return panel(t('仍需核实','仍需核實','Still needed'),help(missing.join(' · ')));
      }
      const names=[t('前段','前段','Earlier period'),t('后段','後段','Later period'),t('实际抵销','實際抵銷','Offset used'),t('结算余额','結算餘額','Remaining balance')];
      return panel(t('结算试算 · HKD','結算試算 · HKD','Estimate · HKD'),
        '<dl>'+names.map((n,i)=>'<div><dt>'+n+'</dt><dd>'+fmt(a.result[i])+'</dd></div>').join('')+'</dl>'+
        (a.overpayment?help(t('余额为负，请核实已付款。','餘額為負，請核實已付款。','Negative balance. Recheck payments.')):'')+
        (Number(a.reduction)>0?help(t('上限调减','上限調減','Cap reduction')+' '+fmt(a.reduction)):'')+safeLink(a.source));
    }
    if(!['verified','extracted'].includes(a.status)) return panel(t('暂无法核实','暫無法核實','Unable to verify'),
      help(t('请核对法规全称、条号、适用时间、问题与原文。','請核對法規全名、條號、適用時間、問題及原文。','Check the title, article, date, issue and wording against the source.')));
    return panel(a.status==='verified'?t('引文核对通过','引文核對通過','Quote verified'):t('已找到相关摘录','已找到相關摘錄','Relevant extract found'),
      '<strong>'+esc(a.title)+' · '+esc(a.article)+'</strong><blockquote>'+esc(a.quote||a.extract)+'</blockquote>'+
      help([a.version_start,a.covered_through].filter(Boolean).join(' – '))+safeLink(a.url));
  }
  function footer(){
    const pay=s.tab==='pay',done=Boolean(s.review),busy=Boolean(s.pending);
    const main=pay?(done?t('下载 ZIP','下載 ZIP','Download ZIP'):t('复核工资','覆核工資','Review pay')):s.tab==='calc'?t('计算余额','計算餘額','Calculate'):t('核验引文','核實引文','Check citation');
    const consent=pay?done?check('zipOK',t('已核对资料和文件范围，同意下载。','已核對資料及文件範圍，同意下載。','I checked the figures and files and agree to download.'),s.zipOK):
      check('consent',t('同意本次在工合通处理所填资料。','同意本次在工合通處理所填資料。','Allow BayLabor to process these entries for this review.'),s.consent):'';
    return consent+btn('submit',busy?t('处理中…','處理中…','Working…'):main,done?'save':'next','pr-main',busy||pay&&!(done?s.zipOK:s.consent)?'disabled':'');
  }
  function render(reset=true){
    const scroll=$('.pr-body')?.scrollTop||0;
    const body=s.tab==='calc'?calcView():s.tab==='cite'?citeView():s.review?resultView():
      '<div class="pr-split"><div class="pr-stack">'+wages()+events()+optional()+'</div><aside class="pr-stack">'+scope()+'</aside></div>';
    modal.setAttribute('lang',locale());
    modal.innerHTML=header()+'<div class="pr-body">'+(s.review?'':tools())+body+'</div>'+
      '<div class="pr-bottom"><div id="prNote" role="status" aria-live="polite"></div><div class="pr-footer">'+footer()+'</div></div>';
    $('.pr-body').scrollTop=reset?0:scroll;
  }
  const announce=(msg,bad=false)=>{
    const out=$('#prNote');
    if(out){out.textContent=msg;out.classList.toggle('pr-error',bad);}
  };
  function focus(path,bad=false){
    const node=$('[data-bind="'+path+'"]')||$('[data-row="'+path+'"] input');
    if(!node) return;
    const details=node.closest('details');
    if(details) details.open=true;
    if(bad) node.setAttribute('aria-invalid','true');
    const box=node.closest('[data-row]')||node;
    box.classList.add('pr-focus');
    node.focus({preventScroll:true});
    box.scrollIntoView({block:'center',behavior:'instant'});
  }
  function edit(e){
    const node=e.target,path=node.dataset.bind;
    if(!path || !active(s)) return;
    announce('');
    const d=s.d;
    if(path==='consent'||path==='zipOK'){
      s[path]=node.checked;
      if(path==='zipOK'&&!node.checked && s.pending){
        stop(s);$('.pr-footer').innerHTML=footer();
      }else if(path==='consent'&&!node.checked){
        revoke(s);
        render(false);
      }else $(id('submit')).disabled=!node.checked||!!s.pending;
      return;
    }
    s.more=$('.pr-more')?.open||false;
    node.removeAttribute('aria-invalid');
    node.closest('.pr-focus')?.classList.remove('pr-focus');
    const [group,index,field]=path.split('.');
    if(group==='share') s.preview=cols.filter(k=>$('[data-bind="share.'+k+'"]').checked);
    else if(group==='calc'||group==='cite') s[group][index]=node.value;
    else if(field) d[group][Number(index)][field]=node.value;
    else d[group]=node.value;
    if(group==='region'&&d.region!=='PRC')d.city='';
    const wasBusy=!!s.pending;
    changed();
    if(wasBusy) $('.pr-footer').innerHTML=footer();
    if(group==='region')return render(false);
    if(group==='wages'&&field==='period'){
      const options=[...new Set(d.wages.map(r=>r.period).filter(Boolean))];
      for(const [i,r] of d.events.entries()){
        const select=$('[data-bind="events.'+i+'.period"]');
        const head=select.options[0].text;
        select.replaceChildren(new Option(head,''));
        for(const month of options) select.add(new Option(month,month));
        if(r.period&&!options.includes(r.period)) select.add(new Option(r.period+' ⚠',r.period));
        select.value=r.period;
      }
    }
    if(s.tab==='pay'){
      s.consent=false;
      $('[data-bind="consent"]').checked=false;
    }else $('#prExtra').replaceChildren();
    $(id('submit')).disabled=s.tab==='pay';
  }
  function fill(example){
    let dirty=s.tab==='pay'?s.d.wages.some(r=>r.period||r.due||r.paid)||s.d.events.length||s.d.evidence.length||s.d.requests||s.d.narrative:
      s.tab==='calc'?s.calc.some(Boolean):Object.values(s.cite).some(Boolean);
    if(dirty&&!window.confirm(t('替换此页的现有内容？','取代本頁的現有內容？','Replace the entries on this tab?'))) return;
    if(s.tab==='pay'){
      revoke(s);s.more=false;
      s.d=example?draft({region:'PRC',city:'深圳',
        wages:[['2026-01','12000','12000'],['2026-02','12600','9300'],['2026-03','12800','13100'],['2026-04','13500','10300']].map(([period,due,paid])=>({period,due,paid})),
        events:[{id:'R1',period:'2026-02',amount:'1000',status:'confirmed'},
          {id:'R2',period:'2026-02',amount:'300',status:'reversed'},
          {id:'R3',period:'2026-04',amount:'1200',status:'pending'}]}):draft();
    }else if(s.tab==='calc') s.calc=example?['20000','22000','36','12','2000','1000','200','500']:initial().calc;
    else s.cite=example?{title:'中华人民共和国劳动合同法',article:'24',period:'2026-03',facts:'竞业限制期限多久',proposed:''}:initial().cite;
    if(example)s.examples.add(s.tab);else s.examples.delete(s.tab);
    changed();render();
  }
  async function click(e){
    const node=e.target.closest('button[data-pr]');
    if(!node||node.disabled||!active(s)) return;
    const [cmd,key,idx]=node.dataset.pr.split(':');
    const n=Number(idx),d=s.d;
    if(cmd==='close')return close();
    if(cmd==='annual')return window.openAnnual();
    if(cmd==='submit')return submit();
    if(cmd==='save'||cmd==='load'||cmd==='import'){
      const hook=window[{save:'saveReviewFile',load:'loadReviewFile',import:'importReviewEvidence'}[cmd]];
      if(typeof hook==='function')return hook();
      return announce(t('此入口暂不可用。','此入口暫不可用。','This action is unavailable.'),true);
    }
    if(cmd==='tab'){
      if(s.tab===key) return;
      revoke(s); s.tab=key; s.extra=null;
      return render();
    }
    if(cmd==='sample'||cmd==='reset')return fill(cmd==='sample');
    if(cmd==='filter'){s.onlyFlags=!s.onlyFlags;return render(false);}
    if(['edit','jump','revoke'].includes(cmd)){
      revoke(s);render();
      if(cmd==='jump')focus(key+'.'+n);
      if(cmd==='revoke')announce(t('已取消本次授权。','已取消本次授權。','Consent withdrawn.'));
      return;
    }
    if(cmd!=='add'&&cmd!=='remove')return;
    s.more=$('.pr-more')?.open||key==='evidence';
    if(cmd==='add'){
      if(d[key].length>=limits[key])return;
      const row={...templates[key]};
      if(key==='events'&&d.wages.length===1) row.period=d.wages[0].period;
      d[key].push(row);
    }else{
      if(Object.values(d[key][n]).some(Boolean)&&!window.confirm(t('移除这一条记录？','移除此項記錄？','Remove this entry?')))return;
      d[key].splice(n,1);
    }
    changed();s.consent=false;render(false);
    if(cmd==='add')focus(key+'.'+(d[key].length-1));
  }
  const issue = code=>({
    invalid:t('请填写标记的必填项。','請填寫標記的必填項。','Complete the highlighted field.'),
    number:t('请输入非负金额，最多两位小数。补发金额须大于零。','請輸入非負金額，最多兩位小數。補發金額須大於零。','Use a nonnegative amount with up to two decimal places. Later payments must be positive.'),
    wages:t('每个月份只填一次，请合并重复的工资记录。','每個月份只填一次，請合併重複的工資記錄。','Enter each pay month only once. Merge duplicate rows.'),
    period:t('请给流水选择已填写的工资月份。','請為流水選擇已填寫的工資月份。','Choose a listed pay month for this payment.'),
    receipt:t('流水号只可用文字、数字、横线或下划线。同号记录请先核实金额和状态。','流水編號只可用文字、數字、橫線或底線。同號記錄請先核實金額和狀態。','Use a unique reference with letters, digits, hyphens or underscores. Check conflicting entries.'),
    evidence:t('请核对凭证金额、币种和工资记录。','請核對憑證金額、幣種和工資記錄。','Check evidence amounts and currency against the payroll.'),
    application:t('请同时填写诉求和事实，或同时留空。','請同時填寫訴求和事實，或同時留空。','Complete both application fields or leave both blank.'),
    scope:t('请先确认本次处理授权。','請先確認本次處理授權。','Confirm consent for this review.'),
    region:t('申请草稿与工作地区不一致，请核对。','申請草稿與工作地區不符，請核對。','Check the work region against the draft.'),
    changed:t('记录已变化或授权过期，请重新复核。','記錄已變更或授權過期，請重新覆核。','The record changed or expired. Review again.'),
    pending:t('请先核对案卷中的待确认记录。','請先核對案卷中待確認的記錄。','Resolve pending case details first.'),
    large:t('内容过长，请删减后重试。','內容過長，請刪減後重試。','Reduce the input size and retry.'),
    busy:t('服务繁忙，请稍后重试。','服務繁忙，請稍後重試。','Service busy. Try again shortly.'),
    format:t('请核对填写格式、金额范围和字段长度。','請核對填寫格式、金額範圍和欄位長度。','Check the input format, amount range and field lengths.'),
    network:t('暂未完成，请检查网络后重试。','暫未完成，請檢查網絡後重試。','Could not complete the request. Check your connection and retry.')
  })[code]||t('资料尚未核实，请检查输入。','資料尚未核實，請檢查輸入。','Check the entries and review again.');
  function bad(path,code='invalid'){announce(issue(code),true);focus(path,true);return false;}
  const money=(x,max=10000000)=>/^\d{1,8}(?:\.\d{1,2})?$/.test(x)&&Number(x)<=max;
  const validMonth=x=>/^20\d{2}-(?:0[1-9]|1[0-2])$/.test(x);
  function payload(){
    if(s.tab==='calc'){
      const record=[];
      for(const [i,val] of s.calc.entries()){
        const x=val.trim(), months=i===2||i===3;
        if(x && !(months?/^\d{1,4}$/.test(x)&&Number(x)<=1200:money(x,99999999.99)))return bad('calc.'+i,'format');
        record.push(x?months?Number(x):x:null);
      }
      return {record};
    }
    if(s.tab==='cite'){
      const c=s.cite;
      for(const k of ['title','article','period','facts'])if(!c[k].trim())return bad('cite.'+k);
      if(!/^[1-9]\d{0,3}$/.test(c.article))return bad('cite.article','format');
      if(!validMonth(c.period))return bad('cite.period','format');
      return {...c,article:Number(c.article)};
    }
    if(!s.consent)return false;
    const d=copy(s.d);
    if(!d.region)return bad('region');
    const months=new Set(),refs=new Map();
    for(const [i,w] of d.wages.entries()){
      const p='wages.'+i+'.';
      if(!validMonth(w.period))return bad(p+'period');
      if(months.has(w.period))return bad(p+'period','wages');
      months.add(w.period);
      for(const k of ['due','paid']){
        w[k]=w[k].trim();
        if(!money(w[k]))return bad(p+k,'number');
      }
    }
    for(const [i,e] of d.events.entries()){
      const p='events.'+i+'.';
      if(!months.has(e.period))return bad(p+'period','period');
      e.id=e.id.trim();e.amount=e.amount.trim();
      if(!money(e.amount)||Number(e.amount)<=0)return bad(p+'amount','number');
      if(!/^[\u4e00-\u9fffA-Za-z0-9_-]{1,64}$/.test(e.id))return bad(p+'id','receipt');
      const stamp=[e.period,Number(e.amount)].join('/');
      if(refs.has(e.id)&&refs.get(e.id)!==stamp)return bad(p+'id','receipt');
      refs.set(e.id,stamp);
    }
    for(const [i,e] of d.evidence.entries())if(!e.name.trim())return bad('evidence.'+i+'.name');
    if(!!d.narrative.trim()!==!!d.requests.trim())return bad(d.requests.trim()?'narrative':'requests','application');
    return {...d,local_consent:true,lang:locale(),share_fields:[...s.preview]};
  }
  async function submit(){
    if(s.pending) return;
    const state=s,download=!!s.review;
    if(download&&!s.zipOK)return;
    const body=download?{...s.review.body,token:s.review.data.token}:payload();
    if(!body)return;
    const path=download?'zip':{pay:'pay',calc:'settlement',cite:'citation'}[s.tab];
    if(path==='pay')s.submitted=true;
    const ctrl=new AbortController(),valid=()=>active(state)&&state.pending===ctrl;
    const timer=setTimeout(()=>ctrl.abort(),30000);
    s.pending=ctrl;
    $('.pr-footer').innerHTML=footer();announce('');
    try{
      const r=await post(path,body,ctrl.signal);
      if(!valid()) return;
      if(!r.ok){
        const error=await r.json().catch(()=>({}));
        if(!valid())return;
        const code=r.status===409?(['region','pending'].includes(error.detail)?error.detail:'changed'):
          ({413:'large',422:'format',429:'busy',503:'busy'})[r.status]||'network';
        if(r.status===409){revoke(s);render();}
        announce(issue(code),true);return;
      }
      if(download){
        const blob=await r.blob();
        if(!valid())return;
        if(!blob.type.startsWith('application/zip') || blob.size<4)throw new Error();
        const url=URL.createObjectURL(blob),a=document.createElement('a');
        a.href=url;a.download='BayLabor-review-v'+body.version+'.zip';
        document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);
        s.zipOK=false;
        announce(t('已请求下载，请在浏览器下载列表核对文件。','已要求下載，請在瀏覽器下載清單核對檔案。','Download requested. Check your browser downloads.'));
        return;
      }
      const answer=await r.json();
      if(!valid())return;
      if(path==='pay'){
        if(answer.status!=='ready'){
          const target={wages:'wages.0.period',receipt:'events.0.id',period:'events.0.period',evidence:'evidence.0.excerpt',application:'requests'}[answer.reason];
          return bad(target||'region',answer.reason);
        }
        if(!answer.token||!Array.isArray(answer.rows)||!Array.isArray(answer.files))throw new Error();
        s.review={body,data:answer};s.onlyFlags=false;s.zipOK=false;
        render();
        $('.pr-body').setAttribute('tabindex','-1');$('.pr-body').focus({preventScroll:true});
      }else{
        s.extra=answer;
        $('#prExtra').innerHTML=extraView();
        $('#prExtra').scrollIntoView({block:'nearest'});
      }
    }catch{
      if(valid()) announce(issue('network'),true);
    }finally{
      clearTimeout(timer);
      if(valid()){state.pending=null;$('.pr-footer').innerHTML=footer();}
    }
  }
})();
