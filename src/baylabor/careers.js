// These inputs and the selected file only live in this tab and in this dossier.
const resumeSessions=new WeakMap();
function resumeSession(d){
 if(!resumeSessions.has(d))resumeSessions.set(d,{jobs:['','',''],active:0,resume:'',offer:'',file:null,view:0,dirty:false});
 return resumeSessions.get(d);
}
function resumeEditor(d,report,busy){
 const t=tr, state=resumeSession(d), offering=d.jobMode==='offer';
 const cv=byId('jobText');
 const draft=offering?state.offer:state.resume;
 if(cv.value!==draft)cv.value=draft;
 cv.autocomplete='off';
 cv.oninput=()=>{state[offering?'offer':'resume']=cv.value;if(!offering)state.file=null};
 byId('cvJobCompare')?.remove();
 if(offering||busy||report?.example)return;
 const box=document.createElement('section');
 box.id='cvJobCompare';
 box.style.cssText='margin:14px 0 22px;max-width:100%;min-width:0;overflow-wrap:anywhere';
 const labels=t(['城市','固定月薪','夜班','经验'],['城市','固定月薪','夜班','經驗'],['City','Fixed monthly pay','Night shifts','Experience']);
 const keys=['city','salary','night','experience'];
 const level={priority:t('优先投','優先投','Apply first'),confirm:t('先确认','先確認','Check first'),mismatch:t('暂不匹配','暫不匹配','Not a fit yet')};
 const colors={priority:'#056754',confirm:'#855100',mismatch:'#a33426'};
 const check={pass:t('符合','符合','Meets'),fail:t('不符','不符','Conflict'),unknown:t('待确认','待確認','Check')};
 const matches=report?.matches||[];
 const head=t('简历与岗位对照','履歷與職位對照','Compare your CV with jobs');
 const prompt=t('逐份粘贴岗位描述，最多 3 份','逐份貼上職位描述，最多 3 份','Paste up to 3 job descriptions');
 const sample=t('工作地点：广州\n固定月薪：13000元\n最低经验：2年\n班次：白班\n必备技能：SQL、Excel','工作地點：香港\n固定月薪：HKD 23000\n最低經驗：2年\n班次：日班\n必備技能：SQL、Excel','Location: Hong Kong\nFixed monthly salary: HKD 23000\nMinimum experience: 2 years\nShift: day shift\nRequired skills: SQL, Excel');
 const cvHint=t('简历可另起几行写明条件，例如','履歷可另起幾行寫明條件，例如','You can add these lines to your CV');
 const cvExample=t('相关经验：3年\n只接受城市：广州\n最低固定月薪：12300元\n不接受夜班','相關經驗：3年\n只接受城市：香港\n最低固定月薪：HKD 21000\n不接受夜班','Relevant experience: 3 years\nOnly city: Hong Kong\nMinimum fixed monthly salary: HKD 21000\nNo night shifts');
 const privacy=t('岗位对照只在本服务内处理，不保存材料，不调用外部 AI。请先隐去个人信息。','職位對照只在本服務內處理，不儲存資料，不調用外部 AI。請先遮蓋個人資料。','Comparisons use this service only. No external AI or saved documents. Remove personal details first.');
 const row='display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin:10px 0';
 const button=(key,val,txt,on)=>'<button type="button" data-'+key+'="'+val+'" aria-pressed="'+on+'" class="'+(on?'jade':'')+'" style="min-height:42px;max-width:100%;white-space:normal">'+txt+'</button>';
 box.innerHTML='<h3>'+head+'</h3><div data-resume-results></div><details data-resume-edit '+(matches.length?'':'open')+'><summary style="cursor:pointer;font-weight:600;color:var(--action);padding:6px 0">'+(matches.length?t('修改岗位并重新对照','修改職位並重新對照','Edit and compare again'):prompt)+'</summary>'+
 '<small>'+privacy+'</small><div data-resume-switch style="'+row+'"></div>'+
 '<textarea rows="5" autocomplete="off" spellcheck="false" maxlength="6000" id="cvJobDescription" style="width:100%;box-sizing:border-box;padding:10px 12px;display:block;border:1px solid var(--border)"></textarea>'+
 '<details><summary style="padding:7px 0;cursor:pointer">'+t('查看简历和岗位填写示例','查看履歷及職位填寫例子','See example CV and job format')+'</summary><small>'+cvHint+'</small><p style="white-space:pre-line">'+cvExample+'</p><small>'+t('岗位描述示例','職位描述例子','Example vacancy')+'</small><p style="white-space:pre-line">'+sample+'</p></details>'+
 '<div style="'+row+'"><button type="button" class="jade" id="cvCompareRun">'+t('对照岗位','對照職位','Compare jobs')+'</button><button type="button" id="cvClearJobs">'+t('清空岗位','清空職位','Clear jobs')+'</button></div><small data-resume-notice role="status"></small></details>';
 const result=box.querySelector('[data-resume-results]'), editor=byId('jobResult');
 if(report)editor.querySelector('.reportNav').after(box);
 else document.querySelector('#jobs .pasteLine').after(box);
 function showResult(){
  result.replaceChildren();
  if(!matches.length||state.dirty)return;
  const m=matches[state.view]||matches[0];
  const evidence=Object.entries(m.matched).map(([word,lines])=>'<div><strong>'+esc(word)+'</strong>　'+t('简历第 '+lines.join('、')+' 行','履歷第 '+lines.join('、')+' 行','CV line(s) '+lines.join(', '))+'</div>').join('');
  const terms=m.job_terms||{};
  const jobValue=k=>{
   const v=terms[k];
   if(v==null||v==='')return '—';
   if(k==='night')return v?t('有夜班','有夜班','Required'):t('无夜班','無夜班','No nights');
   if(k==='experience')return esc(v)+t(' 年',' 年',' yr');
   return esc(v);
  };
  const details=keys.map((k,i)=>'<div style="display:flex;justify-content:space-between;gap:10px;border-bottom:1px solid var(--border);padding:6px 0"><span>'+labels[i]+'　'+jobValue(k)+'</span><b style="flex:none;color:'+colors[{pass:'priority',fail:'mismatch',unknown:'confirm'}[m.checks[k]]]+'">'+check[m.checks[k]]+'</b></div>').join('');
  const questions=m.translations?.map(q=>t(...q))||m.questions;
  const incomplete=m.incomplete.map(k=>labels[keys.indexOf(k)]).join(' / ');
  result.innerHTML='<div style="'+row+'">'+matches.map((x,i)=>button('resume-result',i,x.id+' '+level[x.status],x===m)).join('')+'</div>'+
   '<article style="margin:8px 0 15px;padding:12px 14px;background:var(--control);border-radius:14px;line-height:1.6">'+
   '<strong style="color:'+colors[m.status]+'">'+m.id+'　'+level[m.status]+'</strong>'+
   '<p style="margin:10px 0 2px">'+t('已找到的能力证据','已找到的能力證據','Skills with CV evidence')+'</p>'+
   (evidence||'<small>'+t('暂未找到匹配的简历行。','暫未找到相符的履歷行。','No matching CV lines yet.')+'</small>')+
   (m.missing.length?'<p>'+t('简历待补证','履歷待補證','Evidence needed')+'　'+m.missing.map(esc).join(' / ')+'</p>':'')+
   (m.required.length?'':'<p>'+t('未识别必备技能，请核对岗位原文。','未識別必備技能，請核對職位原文。','Required skills unclear. Check the vacancy.')+'</p>')+
   details+(incomplete?'<small>'+t('请补充简历条件','請補充履歷條件','Check your CV details')+'　'+incomplete+'</small>':'')+
   (questions.length?'<p><b>'+t('可以这样问','可以這樣問','Ask the recruiter')+'</b></p>'+questions.map(q=>'<p style="margin:4px 0">'+esc(q)+'</p>').join(''):'')+'</article>'+
   '<small>'+t('行号从简历首行起，空行计入。仅按明确条件和技能用词核对，不预测录用。','行號由履歷首行起，空行計入。僅核對明示條件與技能字眼，不預測錄用。','Blank lines count. This checks explicit terms and skill wording, not hiring chances.')+'</small>';
  result.querySelectorAll('[data-resume-result]').forEach(b=>b.onclick=()=>{state.view=Number(b.dataset.resumeResult);state.active='ABC'.indexOf(matches[state.view].id);selectJob();showResult()});
 }
 const field=byId('cvJobDescription'), notice=box.querySelector('[data-resume-notice]'), tabs=box.querySelector('[data-resume-switch]');
 field.placeholder=sample;
 function sync(){
  tabs.querySelectorAll('button').forEach((btn,i)=>btn.textContent='ABC'[i]+(state.jobs[i].trim()?' ✓':''));
  const comparing=state.jobs.some(j=>j.trim());
  byId('jobAI').hidden=comparing||!hasProvider||!!d.isSampleDemo;
  if(!report)text('jobRun',comparing?t('对照','對照','Match'):t('看看','看看','Go'));
 }
 function selectJob(){
  tabs.innerHTML=state.jobs.map((j,i)=>button('resume-slot',i,'ABC'[i],state.active===i)).join('');
  tabs.querySelectorAll('button').forEach((btn,i)=>btn.onclick=()=>{state.active=i;selectJob();field.focus()});
  field.value=state.jobs[state.active];
  field.setAttribute('aria-label',t('岗位描述 ','職位描述 ','Job description ')+'ABC'[state.active]);
  sync();
 }
 function invalidate(){
  state.dirty=true;showResult();sync();
  notice.textContent=matches.length?t('岗位已修改，请重新对照。','職位已修改，請重新對照。','Job changed. Compare again.'):'';
 }
 field.oninput=()=>{state.jobs[state.active]=field.value;invalidate()};
 byId('cvClearJobs').onclick=()=>{state.jobs=['','',''];state.active=0;selectJob();invalidate();field.focus()};
 byId('cvCompareRun').onclick=()=>{
  if(!state.jobs.some(j=>j.trim())){notice.textContent=prompt;field.focus();return}
  if(!state.file&&!cv.value.trim()){
   if(report)editJob();
   cv.focus();showToast(t('请先填写或上传简历。','請先填寫或上載履歷。','Add or upload your CV first.'));return
  }
  analyzeJob(state.file?[state.file]:[]);
 };
 selectJob();showResult();
}
function openJobs(mode){
 const d=activePractice();if(mode&&!d.jobBusy)d.jobMode=mode;
 switchTab('tools');selectStudio(true);drawJobs(d);
}
function jobPortals(d){
 const hk=d.jurisdiction==='HK',cn=d.jurisdiction==='PRC';
 if(!hk&&!cn)return '<p>'+tr('先选择工作地区，再查岗位、企业登记和工资统计。','請先選工作地區，再查職位、公司登記及工資統計。','Choose a work region to check jobs, employers and earnings.')+'</p>';
 const links=hk?[
  ['https://www.jobs.gov.hk/',tr('香港 · 劳工处','香港 · 勞工處','Labour Department')],
  ['https://www.cr.gov.hk/tc/electronic/e-servicesportal/faq/e-search.htm',tr('公司注册处 · 查册说明','公司註冊處 · 查冊說明','Companies Registry · Search guide')],
  ['https://www.censtatd.gov.hk/sc/web_table.html?id=210-06316A',tr('政府统计处 · 行业月收入中位数','政府統計處 · 行業月收入中位數','C&SD · Median monthly earnings by industry')],
  ['https://www.labour.gov.hk/tc/erb/smw_cal/smw_cal.html',tr('最低工资参考计算机','最低工資參考計算機','Minimum wage calculator')]
 ]:[
  ['https://www.jobonline.cn/',tr('内地 · 就业在线','內地 · 就業在線','Mainland · Job Online')],
  ['https://www.gsxt.gov.cn/',tr('国家企业信用信息公示系统','國家企業信用信息公示系統','Enterprise Credit Information Publicity System')],
  ['https://www.stats.gov.cn/sj/zxfb/202605/t20260515_1963707.html',tr('国家统计局 · 2025 城镇单位年平均工资','國家統計局 · 2025 城鎮單位年平均工資','NBS · 2025 urban unit average annual wages')]
 ];
 if(cn&&d.city==='深圳')links.push(['https://hrss.sz.gov.cn/szksy/zpxd/mindex.html',tr('深圳市考试院 · 招聘公告','深圳市考試院 · 招聘公告','Shenzhen · Public vacancies')]);
 return '<div class="deskCard"><details class="deskVacancies"><summary>'+tr('核实岗位与雇主','核實職位及僱主','Check vacancies and employers')+'</summary><small>'+
  tr('对照签约主体、职位和截止日期。统计口径各异，不能直接当作个人工资。以下链接不会附带简历。','核對簽約主體、職位和截止日。統計數字不能直接用作個人工資。連結不會附帶履歷。','Check the employer and deadline. Aggregate earnings are not personal entitlements. Links do not include your CV.')+'</small>'+
  links.map(([url,name])=>'<p><a rel="noopener noreferrer" target="_blank" href="'+url+'">'+name+' ↗</a></p>').join('')+
  (hk?'<button onclick="checkVacancies(this)">'+tr('查香港政府职位','查香港政府職位','Check government vacancies')+'</button><div id="hkJobs"></div>':'')+'</details>'+
  '<button onclick="taskDesk.open(\'jobs\')">'+tr('岗位与薪资','職位與薪資','Vacancies')+'</button>'+
  '<button onclick="taskDesk.open(\'resume\')">'+tr('定制简历','訂製履歷','Tailor CV')+'</button>'+
  '<button onclick="taskDesk.open(\'mail\',\'resume\')">'+tr('准备投递邮件','準備應徵電郵','Draft application email')+'</button>'+
  '<button onclick="jobSheet()">'+tr('下载求职跟进表','下載求職跟進表','Save job tracker')+'</button></div>';
}
async function checkVacancies(button){
 const d=activePractice(),area=byId('hkJobs');
 if(d.jurisdiction!=='HK'||!area)return;
 button.disabled=true;
 area.textContent=tr('正在查询…','正在查詢…','Checking…');
 try{
  const r=await workerFetch('/api/v3/worker/desk/hk-jobs?lang='+(currentLang==='en'?'en':'tc'),{signal:AbortSignal.timeout(7000)});
  const data=await r.json();
  if(!caseIsActive(d)||!area.isConnected||d.jurisdiction!=='HK')return;
  if(!r.ok||data.state!=='ok')throw Error();
  area.innerHTML='<small>'+tr('香港公务员事务局 · 仅政府职位，以原文为准。请核对资格和申请途径。','香港公務員事務局 · 只列政府職位，請核對原文、資格及申請途徑。','Civil Service Bureau · government vacancies only. Verify eligibility and how to apply.')+' '+esc(data.as_of)+'</small>';
  const q=document.createElement('input'),rows=document.createElement('div');
  q.placeholder=tr('按职位或部门筛选','按職位或部門篩選','Filter by job or department');
  q.setAttribute('aria-label',q.placeholder);q.className='inp';area.append(q,rows);
  const norm=s=>s.toLowerCase().replace(/[职员务理药师计机护书级习医术资导处门]/g,c=>'職員務理藥師計機護書級習醫術資導處門'['职员务理药师计机护书级习医术资导处门'.indexOf(c)]);
  q.oninput=()=>{
   const list=data.jobs.filter(x=>norm(x.title+x.org).includes(norm(q.value.trim())));
   rows.innerHTML='<small>'+list.length+tr(' 条 · 最多预览 10 条',' 項 · 最多顯示 10 項',' results · first 10 shown')+'</small>'+
    list.slice(0,10).map(x=>'<p><a target="_blank" rel="noopener noreferrer" href="'+esc(x.url)+'">'+esc(x.title)+' ↗</a> · '+esc(x.org)+'<small>'+esc(x.pay)+'<br>'+tr('截止','截止','Closing')+' '+esc(x.end||'—')+'</small></p>').join('');
  };q.oninput();
 }catch{area.textContent=tr('未取得最新职位，请改查官方入口。','未能取得最新職位，請到官方網站查詢。','No fresh feed. Check the official portal.')}
 finally{button.disabled=false}
}
function jobSheet(){
 const d=activePractice(),offer=d.jobMode==='offer',r=offer?d.jobOffer:d.jobResume;
 if(!r||r.engine==='pending')return;
 const labels=offer?tr(['方案','币种','月薪','周工时','参考时薪'],['方案','幣別','月薪','週工時','參考時薪'],['Offer','Currency','Monthly','Hours/week','Hourly estimate']):
    tr(['方向','简历线索','下一步'],['方向','履歷線索','下一步'],['Track','Evidence','Next']);
 const tracks=jobTrack();
 const rows=offer?r.items.map((x,i)=>['AB'[i]||String(i+1),x.currency,x.base,x.hours,x.rate]):
  [...new Set([...r.choices.map(c=>c.track),...Object.keys(r.signals)])].slice(0,3).map(k=>[tracks[k][0],r.signals[k].join(' · '),r.choices.find(c=>c.track===k)?.exercise||tracks[k][1]]);
 const extra=tr(['签约单位','岗位原文链接','截止日期','投递日期','回复','下一步日期'],['簽約公司','職位原文連結','截止日','申請日','回覆','下次跟進'],['Employer','Job URL','Deadline','Applied','Reply','Next date']);
 taskDesk.table([[...labels,...extra],...rows.map(row=>[...row,...extra.map(()=>'')])],'BayLabor-career.csv');
}
function jobTrack(){
 return {
 cloud:[tr('云服务 · 软件开发','雲端服務 · 軟件開發','Cloud · Software development'),tr('用可运行的项目展示接口、测试和部署。','用可執行專案展示介面、測試及部署。','Show a working service, tests and deployment.'),'https://career.huawei.com/cn/job-details?advertisementId=36395',tr('华为 · 云服务开发（应届生）','華為 · 雲服務開發（應屆生）','Huawei · Graduate cloud developer')],
 product:[tr('电商 · 产品策划','電商 · 產品策劃','E-commerce · Product planning'),tr('用一个商家问题展示需求、方案和验证结果，核实经验年限。','以商戶問題展示需求和驗證結果，核實經驗年期。','Show how you solved a merchant problem. Check experience requirements.'),'https://careers.tencent.com/jobdesc.html?postId=2097166275703910400',tr('腾讯 · 商家客服产品策划','騰訊 · 商戶客服產品策劃','Tencent · Merchant product')],
 data:[tr('零售与互联网 · 业务数据分析','零售與互聯網 · 業務數據分析','Retail & tech · Business intelligence'),tr('展示查询、看板和影响业务决策的过程。','展示查詢、看板和影響業務決策的過程。','Show how a dashboard informed a decision.'),'details/15-2051.01'],
 mechanical:[tr('装备制造 · 机械设计','裝備製造 · 機械設計','Manufacturing · Mechanical design'),tr('用图纸说明公差和验证方法。','用圖紙說明公差及驗證。','Explain tolerances and validation on a drawing.'),'summary/17-2141.00'],
 electric:[tr('工业自动化 · 电气工程','工業自動化 · 電氣工程','Automation · Electrical engineering'),tr('说明控制系统的接线、调试和排障。','說明控制系統的接線、調試及排障。','Explain wiring, testing and debugging.'),'details/17-2071.00'],
 finance:[tr('企业财务 · 会计审计','企業財務 · 會計審計','Finance · Accounting'),tr('用模拟账目展示对账步骤，核实证书要求。','以模擬賬目展示對賬，核實資格要求。','Reconcile a sample ledger. Check credentials.'),'custom/13-2011.00'],
 market:[tr('消费品 · 市场研究','消費品 · 市場研究','Consumer goods · Research'),tr('展示一次调研如何改变选品或投放。','展示調研如何改變選品或投放。','Show how research changed a campaign.'),'details/13-1161.00'],
 design:[tr('品牌 · 视觉设计','品牌 · 視覺設計','Brand · Graphic design'),tr('把需求和多个草稿放进作品集。','把需求及草稿放進作品集。','Show briefs and design iterations.'),'details/27-1024.00'],
 supply:[tr('制造与零售 · 供应链','製造與零售 · 供應鏈','Retail · Logistics'),tr('用库存或交付异常说明你怎样协调解决。','以庫存或交付異常說明協調過程。','Explain how you resolved an inventory problem.'),'details/13-1081.00'],
 hr:[tr('人力资源 · 招聘','人力資源 · 招聘','HR · Recruiting'),tr('说明从筛选到入职的流程改进。','展示篩選至入職的流程改善。','Show how you improved onboarding.'),'result/13-1071.00'],
 law:[tr('法律服务 · 法务助理','法律服務 · 法務助理','Legal support'),tr('整理匿名检索记录并说明筛选依据。','整理匿名檢索紀錄及篩選依據。','Prepare an anonymised research memo.'),'details/23-2011.00'],
 teaching:[tr('教育 · 教学支持','教育 · 教學支援','Education · Teaching support'),tr('用教案说明如何评估学习效果，核实当地资质。','用教案說明如何評估學習成效，核實資格。','Explain lesson assessment and check local eligibility.'),'summary/25-2021.00']
 };
}
function drawJobs(d){
 const offer=d.jobMode==='offer',busy=!!d.jobBusy,summary=byId('jobResult');
 text('offerTitle',offer?tr('哪份工作更适合我？','哪份工作更適合我？','Which job fits me?'):tr('这份简历，能往哪里投？','這份履歷，可以投哪裏？','Where could my skills fit?'));
 text('offerSub',offer?tr('发来一两份录用通知，或直接说说你知道的条件。','傳來一兩份聘書，或直接講已知條件。','Share one or two offers or describe the terms.'):tr('还没有 Offer 也可以。发简历或说说做过的事，我帮你找投递方向。','未有聘書也可以。上載履歷或講講做過的事，看看適合的方向。','Share a CV or describe a project to explore roles.'));
 text('jobUpload',offer?tr('上传 Offer','上載聘書','Upload offers'):tr('上传简历','上載履歷','Upload CV'));
 text('jobType',offer?tr('我想看简历','看看履歷','Check CV'):tr('我有 Offer →','已有聘書 →','Compare offers →'));
 text('jobRun',tr('看看','看看','Go'));text('jobSample',tr('看个例子','看看例子','Try an example'));
 text('jobAI',d.optIn?tr('AI 已开','AI 已開','AI on'):tr('启用 AI','開啟 AI','Enable AI'));
 byId('jobAI').hidden=!hasProvider||!!d.isSampleDemo;
 byId('jobText').placeholder=offer?tr('A：国企研发，每周 45 小时；B：外企技术支持，常出差…','A：國企研發，每週 45 小時；B：外企技術支援，常出差…','A: R&D, 45 hours per week. B: support, frequent travel…'):tr('做过什么项目？用到了哪些工具？','做過甚麼項目？用了哪些工具？','What have you built or worked on?');
 byId('jobFiles').multiple=offer;
 text('jobSub',tr('图片、文字 PDF、DOCX、TXT · 每份 5 MB 内。请遮住姓名和联系方式。','圖片、文字 PDF、DOCX、TXT · 每份 5 MB 內。請遮住姓名及聯絡資料。','Image, text PDF, DOCX or TXT · 5 MB each. Remove personal details first.'));
 for(const key of ['jobRun','jobText','jobUpload','jobSample','jobType','jobAI'])byId(key).disabled=busy;
 byId('offerDetails').hidden=!offer;
 text('offerOptional',tr('选填 · 另算房租和通勤后的结余','選填 · 另算租金及交通後結餘','Optional rent and commute calculation'));
 text('btnOfferRun',tr('测算生活结余','估算生活結餘','Estimate remaining income'));
 const report=offer?d.jobOffer:d.jobResume;
 const pending=report?.engine==='pending';
 const viewing=!!(report&&(!busy||pending)&&!d.jobError);
 byId('jobs').classList.toggle('insight',viewing);
 document.querySelector('#jobs .jobIntro').hidden=viewing;
 byId('jobFocus').hidden=!offer;
 byId('jobFocus').replaceChildren(...[['balanced',tr('综合考虑','綜合考慮','Balanced')],['time',tr('工作强度','工作強度','Workload')],['pay',tr('收入福利','收入福利','Pay')],['stability',tr('稳定性','穩定性','Stability')],['growth',tr('发展空间','發展空間','Growth')],['fit',tr('专业匹配','專業配對','Field fit')]].map(([k,v])=>new Option(v,k)));
 byId('jobFocus').value=d.jobFocus||'balanced';
 if(!viewing){summary.textContent=busy?tr('正在看材料…','正在閱讀…','Reading…'):d.jobError||'';resumeEditor(d,null,busy);return}
 const notice=report.partial?tr('只分析了提取到的前 12,000 字。','只分析首 12,000 字。','Only the first 12,000 characters were used.'):'';
 summary.innerHTML='<div class="reportNav"><button '+(pending?'disabled':'')+' onclick="editJob()">← '+tr('换一份','換一份','Back')+'</button><span>'+(pending?tr('基础核对已完成 · AI 正在分析…','基本核對完成 · AI 分析中…','Initial results · AI is reviewing…'):report.example?tr('示例分析','例子分析','Example'):report.engine==='live'?tr('小湾 · AI 分析','小灣 · AI 分析','AI analysis'):report.engine==='fallback'?tr('AI 未返回可核实的分析 · 已用基础核对','AI 未有可核實分析 · 基本核對','AI unavailable · Basic review'):tr('小湾 · 基础核对','小灣 · 基本核對','Basic review'))+'</span></div><small>'+notice+'</small>'+(offer?offerInsights(report,d):resumeInsights(report))+jobPortals(d)+forumLink('career',tr('去论坛聊选岗','到論壇聊選職','Discuss career choices'));
 resumeEditor(d,report,busy);
 if(offer)bindTravel(report);
}
function editJob(){const d=activePractice();if(d.jobBusy)return;if(d.jobMode!=='offer')resumeSession(d).file=null;d[d.jobMode==='offer'?'jobOffer':'jobResume']=null;drawJobs(d);window.scrollTo(0,0)}
function switchJobs(){
 const d=activePractice();d.jobError='';d.jobDrafts??={};d.jobDrafts[d.jobMode||'resume']=byId('jobText').value;
 d.jobMode=d.jobMode==='offer'?'resume':'offer';byId('jobText').value=d.jobDrafts[d.jobMode]||'';drawJobs(d);
}
function jobExample(){
 const offer=activePractice().jobMode==='offer';
 analyzeJob([],offer?tr('A：央企子公司，月薪 14000 元，每周 40 小时，有企业年金和员工宿舍，轮岗，机械设计和 CAD 制图。\nB：外企直签，月薪 16000 元，每周 50 小时，年假 12 天，补充医疗，偶尔出差，负责技术销售。','A：央企子公司，月薪 HKD 21000，每週 50 小時，輪崗，機械設計。\nB：外企直簽，月薪 HKD 20000，每週 40 小時，年假 12 天，偶爾出差。','A: monthly salary CNY 15000, 50 hours per week, rotation, engineering.\nB: monthly salary CNY 14000, 40 hours per week, annual leave 12 days, travel.'):tr('统计学专业，实习时用 SQL 和 Python 清洗数据，为电商团队做了复购看板和转化率分析。','統計學專業，實習時用 SQL 和 Python 清洗數據，為電商團隊做了復購看板和轉化率分析。','I used SQL and Python to build a dashboard tracking e-commerce conversion.'));
}
async function analyzeJob(files=[],example='',home=false){
 const d=activePractice(),mode=d.jobMode||'resume',source=example||(home?'':byId('jobText').value);
 if(d.jobBusy)return;
 if(!files.length&&!source.trim()){byId('jobText').focus();return}
 if(files.length>(mode==='offer'?2:1)||files.some(f=>f.size>5242880)){showToast(byId('jobSub').textContent);return}
 const session=resumeSession(d);
 const jobs=mode==='resume'&&!example&&!home?session.jobs.map((value,i)=>({value,id:'ABC'[i]})).filter(x=>x.value.trim()):[];
 if(mode==='resume'&&!example){
  session.resume=files.length?'':source;session.file=files[0]||null;
  if(home){session.jobs=['','',''];session.active=0}
 }
 const data=new FormData();data.append('text',files.length&&mode==='resume'?'':source);data.append('lang',currentLang);data.append('mode',mode);data.append('use_live_llm',!!(hasProvider&&d.optIn&&!d.isSampleDemo&&!example&&!jobs.length));
 for(const job of jobs)data.append('jobs',job.value);
 data.append('progressive','true');data.append('focus',d.jobFocus||'balanced');
 if(!example&&!d.jobResume?.example)data.append('cv_tracks',Object.keys(d.jobResume?.signals||{}).join(','));
 for(const f of files)data.append('files',f,'file.'+f.name.split('.').pop());
 d.jobBusy=true;d.jobError='';d.scenario=null;d[mode==='offer'?'jobOffer':'jobResume']=null;drawJobs(d);
 try{
  const r=await workerFetch('/api/v3/worker/career',{method:'POST',body:data});
  if(!r.ok)throw Error();
  const key=mode==='offer'?'jobOffer':'jobResume';
  const update=result=>{
   if(localDossiers[d.dossier_id]!==d)return;
   if(result.matches){
    result.matches.forEach((m,i)=>m.id=jobs[i].id);
    session.view=Math.max(0,result.matches.findIndex(m=>m.id==='ABC'[session.active]));
    session.active='ABC'.indexOf(result.matches[session.view].id);
    session.dirty=false;
   }
   result.example=!!example;result.lang=currentLang;
   d[key]=result;
   if(result.engine==='pending'&&caseIsActive(d))drawJobs(d)
  };
  try{await readReports(r,update)}
  finally{if(d[key]?.engine==='pending')d[key].engine='fallback'}
 }catch{if(d[mode==='offer'?'jobOffer':'jobResume']?.engine!=='fallback')d.jobError=tr('请粘贴文字或上传清晰材料，两份工作可以用 A、B 分开。','請貼文字或上載清晰文件，兩份工作可用 A、B 分開。','Try clearer material or separate offers with A and B.')}
 finally{d.jobBusy=false;if(caseIsActive(d)){drawJobs(d);if(!byId('jobs').hidden&&byId('view-tools').classList.contains('show')&&!d.jobError&&data.get('use_live_llm')!=='true')window.scrollTo(0,0)}}
}
function resumeInsights(r){
 const tracks=jobTrack(),list=[...new Set([...r.choices.map(c=>c.track),...Object.keys(r.signals)])].slice(0,3);
 return '<small>'+ (r.example?tr('示例','例子','Example'):r.engine==='live'?tr('AI 选岗建议','AI 選職建議','AI-assisted'):tr('按简历关键词匹配','按履歷關鍵詞配對','Skill matching'))+'</small><h3>'+
 (list.length?tr('值得了解的投递方向','值得了解的求職方向','Directions to explore'):tr('暂时找不到足够依据','暫時未有足夠依據','Not enough evidence yet'))+'</h3>'+
 list.map(k=>{
  const [title,tip,url,label]=tracks[k],step=r.choices.find(c=>c.track===k)?.exercise;
  return `<article class="jobPoint"><small>${r.signals[k].length<2?tr('仅一项线索 · 先补经历','只有一項線索 · 先補經歷','One signal · add evidence'):tr('简历中有相关线索','履歷有相關線索','Related skills')}</small><h3>${title}</h3><div class="askLine">${r.signals[k].map(esc).join(' · ')}</div><p>${esc(step||tip)}</p><a target="_blank" rel="noopener noreferrer" href="${label?url:'https://www.onetonline.org/link/'+url}">${label||tr('O*NET 美国职业任务参考','O*NET 美國職業任務參考','O*NET US occupational tasks')} ↗</a></article>`
 }).join('')+
 '<p class="scope">'+tr('仅参考提供的经历与岗位样本。方向库覆盖有限，请核实专业、经验、资格和在招状态。','只參考履歷和職位例子。覆蓋有限，請核實專業、經驗、資格和招聘狀態。','Based on supplied skills and role examples. Verify qualifications, experience and current openings.')+'</p><a rel="noopener noreferrer" target="_blank" href="https://www.zhihu.com/tardis/bd/ans/1968376789">'+tr('求职经验 · 把项目写成目标、行动和结果（知乎）','求職經驗 · 項目目標、行動和成果（知乎）','Presenting projects (Zhihu, Chinese)')+' ↗</a>';
}
function offerInsights(r,d){
 const unknown=tr('未写明','未寫明','Not stated');
 const rows=[
 ['work',tr('工作强度','工作強度','Workload'),tr('普通周和忙季各几点走？上个月周末值班几次？','平日及旺季幾點走？上月週末當值多少次？','How late does the team stay in peak weeks? How often are weekends on call?')],
 ['benefits',tr('福利待遇','福利待遇','Benefits'),tr('哪些福利从入职生效？奖金、补贴和额外年假有书面条件吗？','哪些福利入職即有？花紅、津貼及年假有書面條件嗎？','Which benefits start immediately? Are bonus and leave terms written down?')],
 ['rate',tr('平均工作时薪','平均工作時薪','Average hourly pay'),tr('月薪 × 12 ÷（每周工时 × 52）。不含奖金，未扣休假。请核实币种和加班。','月薪 × 12 ÷（每週工時 × 52），未計花紅及休假。請核實幣種及加班。','Monthly base × 12 ÷ (weekly hours × 52). Excludes bonuses and leave adjustments. Check currency and actual hours.')],
 ['stability',tr('岗位稳定性','職位穩定性','Stability'),tr('新增还是替补？谁签合同、谁发薪？如果项目结束，岗位怎么安排？','新增還是補缺？誰簽約出糧？項目結束後如何安排？','New role or backfill? Who employs you? What happens when the project ends?')],
 ['growth',tr('发展空间','發展空間','Progression'),tr('上一位同事去了哪里？半年后能独立负责什么，晋升看哪些成果？','上一位同事去了哪裏？半年後可獨立做甚麼？晉升看哪些成果？','Where did the last person go? What can I own in six months and how is progression assessed?')],
 ['fit',tr('专业对口','專業對口','Field fit'),tr('一周多少时间真正用到专业技能？请举例说明新人最近交付的工作。','每週有多少時間會用到專業技能？可否舉例說明新人最近的成果？','How much time uses specialist skills? What did a recent hire actually deliver?')]
 ];
 const brands={state:tr('核实集团、子公司或派遣签约，以及轮岗范围。','核實集團、子公司或派遣簽約及輪崗範圍。','Verify subsidiary, agency and rotation scope.'),foreign:tr('确认本地团队预算和总部审批状态。','確認本地團隊預算和總部批核情況。','Check local budget and headquarters approval.'),tech:tr('确认业务阶段、考核和内部转岗条件。','確認業務階段、考核和內部調職條件。','Ask about funding, reviews and transfers.')};
 const [a,b]=r.items,hours=a.hours&&b?.hours?Number(a.hours)-Number(b.hours):0;
 const rate=a.rate&&b?.rate&&a.currency&&a.currency===b.currency?Number(a.rate)-Number(b.rate):null;
 const more=hours>0?'A':'B',less=hours>0?'B':'A',winner=rate>0?'A':'B';
 const gap=b&&a.base&&b.base&&a.currency&&a.currency===b.currency?Number(a.base)-Number(b.base):null;
 let title=tr('先核实这份工作的条件','先核實這份工作的條件','Check these terms first'),detail='';
 if(b)title=tr('先看两边承诺了什么','先看雙方承諾了甚麼','What is actually promised?');
 if(hours){
  title=less+tr(' 每周少工作 ',' 每週少工作 ',' saves ')+Math.abs(hours)+tr(' 小时',' 小時',' hours per week');
  detail=tr('按 52 周折算，一年相差 ','按 52 週折算，一年相差 ','Annual difference at 52 weeks: ')+Math.abs(hours)*52+tr(' 小时。',' 小時。',' hours.');
 }
 if(gap!==null&&gap!==0)detail=(gap>0?'A':'B')+tr(' 月薪多 ',' 月薪多 ',' pays ')+a.currency+' '+Math.abs(gap).toLocaleString()+tr('。','。',' more per month. ')+detail;
 if(rate&&hours&&winner===less)title+=tr('，时薪还高 ','，時薪還高 ',' and pays more per hour by ')+Math.abs(rate).toFixed(2)+tr(' 元',' 元',' '+a.currency);
 const metric=(key,label,unit)=>{
  const max=Math.max(...r.items.map(i=>Number(i[key])));
  if(!max)return '';
  const comparable=key==='hours'||!b||!!a.currency&&a.currency===b.currency;
  return '<div class="metric"><span>'+label+'</span><div>'+r.items.map((i,n)=>'<div><b>'+('AB'[n])+'</b><i><em style="width:'+(comparable?100*Number(i[key])/max:0)+'%"></em></i><strong>'+(i[key]?esc(key==='hours'?String(i[key]):(comparable?'':i.currency+' ')+String(i[key])):unknown)+'</strong></div>').join('')+'</div></div>';
 };
 const intro='<div class="decision"><small>'+tr('时间与回报','時間與回報','TIME & PAY')+'</small><h2>'+title+'</h2><p>'+detail+'</p><div class="metrics">'+metric('hours',tr('每周工时','每週工時','Hours / week'))+metric('rate',tr('估算时薪','估算時薪','Pay / hour'))+metric('base',tr('月薪','月薪','Monthly pay'))+'</div></div>';
 const ai=r.advice;
 const insight=ai?'<section class="aiReview"><h3>'+esc(ai.verdict)+'</h3><p>'+esc(ai.tradeoff)+'</p><div class="askLine">'+esc(ai.question)+'</div><button id="aiPractice">'+tr('拿这句去演练','拿這句練習','Practise this question')+'</button><details><summary>'+tr('原文依据','原文依據','Evidence')+'</summary>'+ai.evidence.map((x,i)=>'<p>'+('AB'[i])+' · '+esc(x)+'</p>').join('')+'</details></section>':'';
 const refs=(r.refs||[]).map(x=>'<a rel="noreferrer" target="_blank" href="'+esc(x.url)+'">'+esc(x.title)+' ↗</a>').join('');
 return insight+choiceReason(r,d)+jobScenarios(r,d)+intro+jobComparison(r)+'<h3 class="consider">'+tr('还有哪些差异？','還有哪些差異？','Beyond the numbers')+'</h3>'+rows.map(([k,title,q])=>{
  const notes=r.items.map((item,i)=>{
   let v=item[k];
   if(k==='rate')v=item.rate?[item.currency+' '+item.rate+' / h · '+item.base+' × 12 ÷ ('+item.hours+' × 52)']:[tr('需要明确月薪和每周工时','需要月薪和每週工時','Need monthly salary and weekly hours')];
   let hint=k==='stability'?brands[item.brand]:'';
   if(k==='fit'&&d.jobResume&&!d.jobResume.example&&!r.example){
    const same=Object.keys(item.skills).filter(s=>d.jobResume.signals[s]);
    hint=same.length?tr('与简历有交集 · ','與履歷有交集 · ','CV overlap · ')+same.map(s=>jobTrack()[s][0]).join(' / '):tr('暂未识别到与简历相同的专业方向','暫未識別相同專業方向','No common field identified yet');
   }
   return '<p><b>'+('AB'[i])+'</b>　'+esc(v.join(' · ')||unknown)+'</p>'+(hint?'<small>'+hint+'</small>':'');
  }).join('');
  const benefit=k==='benefits'?benefitDetail(r.items):'';
  const summary=k==='rate'?tr('计算依据','計算依據','Calculation'):r.items.filter(z=>z[k].length).length===r.items.length?tr('查看原话','查看原話','See terms'):tr('需要追问','需要追問','Ask HR');
  return '<details class="considerRow" '+(k==='stability'?'open':'')+'><summary>'+title+'<small>'+summary+'  ﹀</small></summary>'+notes+benefit+'<div class="askLine">'+q+'</div></details>';
 }).join('')+(refs?'<h3 class="consider">'+tr('再核实一下','再核實一下','Check the sources')+'</h3>'+refs:'');
}
byId('jobFiles').onchange=e=>{const files=[...e.target.files];e.target.value='';if(files.length)analyzeJob(files)};
byId('jobText').onpaste=e=>{if(e.clipboardData.files.length){e.preventDefault();analyzeJob([...e.clipboardData.files])}};
byId('jobs').ondragover=e=>e.preventDefault();
byId('jobs').ondrop=e=>{e.preventDefault();if(e.dataTransfer.files.length)analyzeJob([...e.dataTransfer.files])};

byId('jobResult').onclick=e=>{
 const d=activePractice(),r=d.jobOffer;
 if(e.target.closest('#aiPractice'))practiceText(r.advice.question);
 if(e.target.closest('#askDecision'))practiceText(byId('decisionQuestion').textContent);
 const choice=e.target.closest('[data-case]');
 if(choice){
  d.scenario=choice.dataset.case;
  byId('jobScenario').outerHTML=jobScenarios(r,d);
  byId('jobScenario').querySelector('[aria-pressed=true]').focus({preventScroll:true});
 }
 if(e.target.closest('#scenarioDrill')){
  const topic=byId('jobScenario').dataset.topic;
  const refs=[...byId('jobScenario').querySelectorAll('.scenarioRef')].map(a=>a.textContent);
  beginDrill({topic,job:true,excerpts:refs,sample:r.example},null,byId('scenarioAsk').textContent);
 }
};

// Commute time is a personal assumption. It never leaves the current pane.
function jobComparison(report){
 const t=tr,items=report.items,comparison=report.comparison;
 const line=(title,value)=>'<div style="display:flex;flex-wrap:wrap;gap:5px 14px;justify-content:space-between"><span>'+esc(title)+'</span><strong>'+esc(value)+'</strong></div>';
 const fmt=n=>Number(n).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
 const proof=items.map((item,i)=>{
  const c=new Set(item.checks||[]),s=[];
  if(c.has('currency'))s.push(t('币种混用或暂不支持，请分开核实。','幣別混用或未支援，請分開核實。','Mixed or unsupported currency. Check each component.'));
  else if(c.has('salary_conflict'))s.push(t('存在多个月薪金额，请确认最新书面版本。','月薪數額不一，請確認最新書面版本。','Conflicting salaries. Confirm the current written terms.'));
  else if(!item.base)s.push(t('请确认转正后税前固定月薪，排除提成和区间报价。','請確認轉正後稅前固定月薪，不計提成和範圍報價。','Confirm fixed gross monthly pay after probation, excluding variable pay.'));
  if(!item.hours)s.push(t('请确认每周固定工时，不能用范围或上下班时间推算。','請確認每週固定工時，不能按範圍或上下班時間推算。','Confirm fixed weekly hours. Ranges and clock times are insufficient.'));
  if(item.base&&item.hours&&!item.currency)s.push(t('未标明币种，暂不比较金额。','未標明幣別，暫不比較金額。','Currency missing. No ranking.'));
  const locations=[['pay_lines',t('月薪','月薪','Pay')],['week_lines',t('周工时','週工時','Hours')]].map(([k,name])=>item[k]?.length?name+' L'+item[k].join(', L'):'').filter(Boolean);
  return '<div style="margin:7px 0;line-height:1.55"><b>'+('AB'[i])+'</b>　'+esc(s.join(' ')||t('已找到固定月薪和周工时。','已找到固定月薪和週工時。','Fixed pay and weekly hours found.'))+
  (locations.length?'<small style="display:block">'+esc(t('材料行号','資料行號','Source lines')+' · '+locations.join(' / '))+'</small>':'')+'</div>';
 }).join('');
 let html='<div class="deskCard" id="offerProof" style="padding:15px;margin:14px 0;overflow-wrap:anywhere"><h3>'+t('报价依据与待核条件','報價依據與待核條件','Terms to verify')+'</h3>'+proof;
 if(!comparison){
  if(items.length===2&&items.every(x=>x.currency)&&items[0].currency!==items[1].currency)
   html+='<p>'+t('两份报价币种不同，仅比较时间。','兩份報價幣別不同，只比較時間。','Different currencies. Only working time is comparable.')+'</p>';
  return html+'</div>';
 }
 const c=comparison,u=esc(c.currency)+' ',delta=Number(c.annual_delta);
 const who=delta>0?'A':'B';
 html+='<div style="border-top:1px solid #94a9af70;margin-top:12px;padding-top:12px"><h3>'+t('多花的时间值多少？','多花的時間值多少？','What does the extra time earn?')+'</h3>'+
 line(t('按 12 个月折算的固定工资差','按 12 個月折算的固定薪金差','Annual fixed pay difference'),(delta?who+' +':'')+u+fmt(Math.abs(delta)))+
 (c.extra_hour?line(t('多工作 1 小时换来的固定收入','多工作 1 小時換來的固定收入','Additional income per extra hour'),u+fmt(c.extra_hour)):'')+
 '<small style="display:block;margin-top:6px">'+t('按 52 周估算，不含奖金、税费和休假调整。','按 52 週估算，不含花紅、稅費和休假調整。','52 weeks, before bonuses, tax or leave adjustments.')+'</small></div>'+
 '<div id="payScenario" style="background:rgba(0,128,116,.065);padding:14px;border-radius:12px;margin-top:12px"><b>'+t('算上通勤，哪份更划算？','算上通勤，哪份更划算？','Include your commute')+'</b>'+
 '<p style="margin:5px 0 10px;font-size:.92em">'+t('填写每周往返总小时数，只在当前页面试算。','填寫每週往返總小時，只在此頁試算。','Enter total weekly travel hours. This estimate stays on this page.')+'</p>'+
 '<div style="display:flex;gap:10px;flex-wrap:wrap">'+items.map((x,i)=>'<label style="flex:1 1 88px;min-width:0;font-weight:600">'+('AB'[i])+' · '+t('小时 / 周','小時 / 週','h/week')+'<input aria-label="'+('AB'[i])+' '+t('每周通勤时间','每週通勤時間','weekly travel hours')+'" type="number" min="0" max="168" step="0.01" value="0" inputmode="decimal" style="border:1px solid #9bb2bb;border-radius:7px;padding:7px;font:inherit;width:100%;box-sizing:border-box" id="weeklyTravel'+i+'"></label>').join('')+'</div>'+
 '<div id="travelResult" style="margin-top:11px" aria-live="polite"></div><small>'+t('月薪 × 12 ÷ [52 × (周工时 + 周通勤)]。仅供择业比较。','月薪 × 12 ÷ [52 × (週工時 + 週通勤)]。僅供擇業比較。','Monthly pay × 12 ÷ [52 × (work + travel hours)]. For comparing offers only.')+'</small></div>';
 return html+'</div>';
}
function bindTravel(report){
 const box=byId('travelResult');
 if(!box||!report.comparison)return;
 const fields=[byId('weeklyTravel0'),byId('weeklyTravel1')];
 const update=()=>{
  const times=fields.map((e,i)=>Number(report.items[i].hours)+e.valueAsNumber);
  if(fields.some((e,i)=>!e.checkValidity()||!Number.isFinite(times[i])||times[i]>168)){
   box.textContent=tr('请填写非负数，工作与通勤每周合计不能超过 168 小时。','請輸入非負數，工作與通勤每週合計不可超過 168 小時。','Enter nonnegative hours. Work plus travel cannot exceed 168 h/week.');return;
  }
  const curr=report.comparison.currency;
  const base=report.items.map(v=>BigInt(Math.round(Number(v.base)*100)));
  const total=times.map(h=>BigInt(Math.round(h*100)));
  const cents=base.map((v,i)=>Number((v*1200n+26n*total[i])/(52n*total[i])));
  const high=cents[0]>=cents[1]?0:1,low=1-high;
  const aim=Number((base[high]*total[low]+total[high]-1n)/total[high])/100;
  box.replaceChildren();
  const vals=document.createElement('strong');
  vals.textContent='A  '+curr+' '+(cents[0]/100).toFixed(2)+' / h　·　B  '+curr+' '+(cents[1]/100).toFixed(2)+' / h';
  const hint=document.createElement('p');hint.style.margin='6px 0';
  hint.textContent=cents[0]===cents[1]?tr('计入通勤后，两份报价每小时收入相同（精确到分）。','計入通勤後，兩份報價每小時收入相同（精確到分）。','Equal return per hour to the nearest cent.'):
   tr('若 '+('AB'[low])+' 要追平 '+('AB'[high])+' 的每小时收入，固定月薪至少需 '+curr+' '+aim.toFixed(2)+'。','若 '+('AB'[low])+' 要追平 '+('AB'[high])+' 的每小時收入，固定月薪至少需 '+curr+' '+aim.toFixed(2)+'。',('AB'[low])+' needs at least '+curr+' '+aim.toFixed(2)+' per month to match '+('AB'[high])+' per hour.');
  box.append(vals,hint);
 };
 fields.forEach(e=>e.addEventListener('input',update));update();
}
