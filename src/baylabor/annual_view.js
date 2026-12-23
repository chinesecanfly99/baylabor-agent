;(()=>{
 'use strict';
const sample={
 "months": [
  {
   "month": "2025-01",
   "base": "8720.35",
   "hours": "13.75",
   "rate": "38.50",
   "ot_paid": "529.38",
   "allowed": "313.50",
   "deducted": "313.50",
   "bank": "8936.23",
   "slip": "S01",
   "clock": "C01",
   "flow": "B01"
  },
  {
   "month": "2025-02",
   "base": "9200.00",
   "hours": "8.50",
   "rate": "46.25",
   "ot_paid": "350.00",
   "allowed": "400.55",
   "deducted": "430.55",
   "bank": "9119.45",
   "slip": "S02",
   "clock": "C02",
   "flow": "B02"
  },
  {
   "month": "2025-03",
   "base": "8898.88",
   "hours": "17.25",
   "rate": "41.70",
   "ot_paid": "719.33",
   "allowed": "380.00",
   "deducted": "380.00",
   "bank": "9000.00",
   "slip": "S03",
   "clock": "C03",
   "flow": "B03"
  },
  {
   "month": "2025-04",
   "base": "9540.00",
   "hours": "0.00",
   "rate": "43.50",
   "ot_paid": "0.00",
   "allowed": "300.00",
   "deducted": "345.00",
   "bank": "9195.00",
   "slip": "S04",
   "clock": "C04",
   "flow": "B04"
  },
  {
   "month": "2025-05",
   "base": "10110.10",
   "hours": "10.10",
   "rate": "35.95",
   "ot_paid": "370.00",
   "allowed": "473.20",
   "deducted": "460.20",
   "bank": "10019.90",
   "slip": "S05",
   "clock": "C05",
   "flow": "B05"
  },
  {
   "month": "2025-06",
   "base": "9780.60",
   "hours": "11.50",
   "rate": "44.80",
   "ot_paid": "515.20",
   "allowed": "600.80",
   "deducted": "600.80",
   "bank": "9695.00",
   "slip": "S06",
   "clock": "C06",
   "flow": "B06"
  },
  {
   "month": "2025-07",
   "base": "8600.00",
   "hours": "22.75",
   "rate": "51.95",
   "ot_paid": "1000.00",
   "allowed": "245.10",
   "deducted": "280.11",
   "bank": "9220.50",
   "slip": "S07",
   "clock": "C07",
   "flow": "B07"
  },
  {
   "month": "2025-08",
   "base": "11057.22",
   "hours": "5.25",
   "rate": "48.50",
   "ot_paid": "254.62",
   "allowed": "750.22",
   "deducted": "750.22",
   "bank": "10561.62",
   "slip": "S08",
   "clock": "C08",
   "flow": "B08"
  },
  {
   "month": "2025-09",
   "base": "11500.00",
   "hours": "10.00",
   "rate": "60.75",
   "ot_paid": "607.50",
   "allowed": "400.00",
   "deducted": "400.00",
   "bank": "11500.50",
   "slip": "S09",
   "clock": "C09",
   "flow": "B09"
  },
  {
   "month": "2025-10",
   "base": "9600.88",
   "hours": "14.75",
   "rate": "33.34",
   "ot_paid": "491.77",
   "allowed": "300.20",
   "deducted": "500.20",
   "bank": "9592.45",
   "slip": "S10",
   "clock": "C10",
   "flow": "B10"
  },
  {
   "month": "2025-11",
   "base": "8420.00",
   "hours": "23.40",
   "rate": "41.69",
   "ot_paid": "900.00",
   "allowed": "500.00",
   "deducted": "500.00",
   "bank": "8820.00",
   "slip": "S11",
   "clock": "C11",
   "flow": "B11"
  },
  {
   "month": "2025-12",
   "base": "12800.35",
   "hours": "19.20",
   "rate": "52.05",
   "ot_paid": "900.12",
   "allowed": "905.44",
   "deducted": "995.44",
   "bank": "12555.03",
   "slip": "S12",
   "clock": "C12",
   "flow": "B12"
  }
 ],
 "events": [
  {
   "month": "2025-02",
   "id": "R71",
   "amount": "50.00",
   "status": "paid"
  },
  {
   "month": "2025-03",
   "id": "R22",
   "amount": "237.77",
   "status": "paid"
  },
  {
   "month": "2025-02",
   "id": "R71",
   "amount": "50.00",
   "status": "paid"
  },
  {
   "month": "2025-04",
   "id": "R10",
   "amount": "45.00",
   "status": "pending"
  },
  {
   "month": "2025-02",
   "id": "R39",
   "amount": "23.13",
   "status": "pending"
  },
  {
   "month": "2025-03",
   "id": "R82",
   "amount": "250.00",
   "status": "paid"
  },
  {
   "month": "2025-03",
   "id": "R22",
   "amount": "237.77",
   "status": "reversed"
  },
  {
   "month": "2025-04",
   "id": "R10",
   "amount": "45.00",
   "status": "pending"
  },
  {
   "month": "2025-07",
   "id": "R86",
   "amount": "132.12",
   "status": "pending"
  },
  {
   "month": "2025-07",
   "id": "R11",
   "amount": "55.55",
   "status": "pending"
  },
  {
   "month": "2025-07",
   "id": "R44",
   "amount": "9.00",
   "status": "paid"
  },
  {
   "month": "2025-04",
   "id": "R10",
   "amount": "45.00",
   "status": "paid"
  },
  {
   "month": "2025-08",
   "id": "R16",
   "amount": "0.01",
   "status": "pending"
  },
  {
   "month": "2025-09",
   "id": "R77",
   "amount": "103.50",
   "status": "paid"
  },
  {
   "month": "2025-07",
   "id": "R11",
   "amount": "55.55",
   "status": "pending"
  },
  {
   "month": "2025-07",
   "id": "R86",
   "amount": "132.12",
   "status": "paid"
  },
  {
   "month": "2025-07",
   "id": "R44",
   "amount": "9.00",
   "status": "reversed"
  },
  {
   "month": "2025-10",
   "id": "R43",
   "amount": "200.00",
   "status": "pending"
  },
  {
   "month": "2025-09",
   "id": "R41",
   "amount": "103.50",
   "status": "paid"
  },
  {
   "month": "2025-10",
   "id": "R43",
   "amount": "200.00",
   "status": "paid"
  },
  {
   "month": "2025-07",
   "id": "R86",
   "amount": "132.12",
   "status": "paid"
  },
  {
   "month": "2025-08",
   "id": "R16",
   "amount": "0.01",
   "status": "paid"
  },
  {
   "month": "2025-11",
   "id": "R63",
   "amount": "60.00",
   "status": "pending"
  },
  {
   "month": "2025-11",
   "id": "R63",
   "amount": "60.00",
   "status": "paid"
  },
  {
   "month": "2025-09",
   "id": "R77",
   "amount": "103.50",
   "status": "paid"
  },
  {
   "month": "2025-12",
   "id": "R08",
   "amount": "100.00",
   "status": "pending"
  },
  {
   "month": "2025-10",
   "id": "R43",
   "amount": "200.00",
   "status": "paid"
  },
  {
   "month": "2025-11",
   "id": "R74",
   "amount": "75.56",
   "status": "paid"
  },
  {
   "month": "2025-12",
   "id": "R51",
   "amount": "115.00",
   "status": "pending"
  },
  {
   "month": "2025-12",
   "id": "R08",
   "amount": "100.00",
   "status": "paid"
  },
  {
   "month": "2025-11",
   "id": "R63",
   "amount": "60.00",
   "status": "reversed"
  },
  {
   "month": "2025-12",
   "id": "R20",
   "amount": "45.00",
   "status": "paid"
  },
  {
   "month": "2025-12",
   "id": "R51",
   "amount": "115.00",
   "status": "pending"
  }
 ]
};
const style=`*{box-sizing:border-box}body{margin:0;background:#f3f6f8}.book{--ink:#152e40;--muted:#4c6879;--teal:#007968;--blue:#4470c9;--coral:#c74727;--line:#dce5ea;background:#f3f6f8;color:var(--ink);font:14px/1.55 Inter,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums;min-height:100%;letter-spacing:0;text-align:left}.wrap{width:min(1240px,100%);margin:auto;padding:22px 30px 44px}.book h1,.book h2,.book h3,.book p{margin:0}.book h1{font-size:26px;letter-spacing:-.7px}.book h2{font-size:18px}.book h3{font-size:15px}.book small,.sub{font-size:12px;color:var(--muted)}button,.file{cursor:pointer;border:1px solid #d1dee5;border-radius:8px;background:white;padding:8px 13px;font:inherit;font-weight:600;color:#233e53;display:inline-flex;gap:6px;align-items:center;justify-content:center;white-space:nowrap}button:hover,.file:hover{background:#e9f5f3;border-color:#91c4ba}button:focus-visible,.file:focus-within,select:focus-visible{outline:3px solid #0098b5;outline-offset:2px}.primary{background:#007565;border-color:#007565;color:white}.primary:hover{background:#006154}.row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.split{justify-content:space-between}.brand{font-size:16px;font-weight:750;letter-spacing:.5px}.logo{display:grid;place-items:center;background:#063f45;color:#94f0d2;width:33px;height:33px;border-radius:10px}.brand i{height:16px;width:1px;background:#c2d1d9;margin:0 3px}.actions{gap:7px;font-size:13px}.head{padding:20px 0 13px}.demo{font-size:12px;background:#fff1d9;border:1px solid #f1dcaf;color:#844708;border-radius:5px;padding:2px 7px;font-weight:600}.score{display:grid;grid-template-columns:1.16fr 1fr 1fr 1fr;align-items:center;border-radius:16px;background:#102f41;color:#fff;padding:25px 0;overflow:hidden;box-shadow:0 4px 8px #0d36480a}.kpi{padding:0 8%;border-left:1px solid #315163}.kpi:first-child{border:none}.kpi label,.kpi em{display:block;font-style:normal;color:#c1d4e0;font-size:13px}.kpi em{font-size:12px}.kpi b{display:block;font-size:clamp(21px,2.15vw,32px);letter-spacing:-.9px;line-height:1.55;white-space:nowrap}.kpi:first-child b{color:#ffb196}.kpi:nth-child(2) b{color:#81e7c4}.box{background:white;border:1px solid var(--line);border-radius:15px;padding:21px;min-width:0;box-shadow:0 2px 5px #133b5003}.main{display:grid;grid-template-columns:minmax(0,2.18fr) minmax(288px,1fr);gap:15px;margin:15px 0}.legend{display:flex;gap:13px;color:var(--muted);font-size:12px;flex-wrap:wrap}.key:before{content:"";display:inline-block;width:9px;height:9px;border-radius:2px;background:var(--col);margin-right:5px}.chart{display:grid;grid-template-columns:52px minmax(0,1fr);margin-top:18px}.axis{position:relative;color:var(--muted);font-size:11px}.axis span{position:absolute;right:7px;transform:translateY(-50%)}.plot{display:flex;position:relative;background:repeating-linear-gradient(to bottom,#e2eaee 0,#e2eaee 1px,transparent 1px,transparent 25%);border-bottom:1px solid #d4e2e7}.chart .axis,.plot{height:184px}.chart.gaps{margin-top:14px}.gaps .axis,.gaps .plot{height:110px}.gaps .plot{background:linear-gradient(to bottom,transparent calc(65% - .5px),#a4b4bb calc(65% - .5px),#a4b4bb calc(65% + .5px),transparent calc(65% + .5px));border-top:1px solid #ecf0f3}.plot button,.months button{flex:1 1 0;min-width:0;width:0;border:none;padding:0;border-radius:0;background:none;position:relative;align-items:flex-end;gap:clamp(1px,.3vw,4px);color:var(--muted)}.plot button:hover,.plot button.sel,.months button.sel{background:#0a908213}.plot button.sel{box-shadow:inset 0 2px #0b8877}.plot b{position:relative;border-radius:3px 3px 0 0;width:26%;max-width:19px;display:block;background:var(--col);height:var(--ht)}.gaps b{width:44%;max-width:25px;position:absolute;top:var(--top);border-radius:3px;min-height:0}.gaps b.zero{height:3px;background:#a9bbc2}.months{display:flex;margin-left:52px}.months button{display:block;font-size:12px;line-height:32px;font-weight:500}.months .sel{color:var(--teal);font-weight:800;border-radius:0 0 6px 6px}.chartTitle{margin-top:18px;border-top:1px solid var(--line);padding-top:15px}.focus{background:#f0f7f6;border-radius:9px;padding:13px 14px;margin-top:13px;color:#204d4d;font-size:13px}.detail{display:flex;flex-direction:column;gap:12px}.detail select{font:inherit;border-radius:7px;border:1px solid #cedae2;background:#fff;color:#133548;font-weight:bold;padding:5px}.item{display:flex;justify-content:space-between;align-items:baseline;gap:10px;font-size:13px}.item strong{font-size:14px}.group{display:grid;gap:6px}.gaprow{border-top:1px dashed #cbd9e0;padding-top:8px}.gaprow strong{font-size:21px}.red{color:var(--coral)}.green{color:var(--teal)}.tags{display:flex;gap:4px;flex-wrap:wrap}.tag{background:#fff0e9;color:#a3381d;border-radius:5px;font-size:12px;display:inline-block;padding:2px 6px;white-space:nowrap;font-weight:600}.ok{background:#e4f5ef;color:#116955}.neutral{background:#ebf0fa;color:#325895}.refs{display:flex;gap:5px;flex-wrap:wrap;word-break:break-all}.refs span{border:1px solid #cfe0e7;background:#f5f8fa;font-size:12px;padding:3px 6px;border-radius:5px}.guide{font-size:13px;border-left:3px solid #139783;padding:2px 0 2px 10px;line-height:1.65}.switch{display:flex;background:#edf2f5;border-radius:9px;padding:3px;gap:2px}.switch button{border:0;background:none;font-size:12px;padding:5px 12px;color:#486575}.switch .sel{background:white;box-shadow:0 1px 3px #102d4415;color:#006c5e}table{border-collapse:collapse;width:100%;margin-top:15px;font-size:13px}th,td{padding:11px 9px;text-align:right;border-bottom:1px solid #e4ebef}th{font-weight:500;background:#f4f7f9;color:#567080;white-space:nowrap}th:first-child,td:first-child,th:nth-child(n+5),td:nth-child(n+5){text-align:left}td:first-child button{border:none;padding:4px;background:none;color:#145f75;font-size:13px;border-radius:4px;text-decoration:underline;text-underline-offset:3px}td:last-child{width:24%;word-break:break-word;color:#4c6879;font-size:12px}tr.active{background:#edf8f6}.foot{margin-top:15px;font-size:12px;color:var(--muted);line-height:1.8}.foot summary{cursor:pointer;font-weight:650}.foot p{margin-top:6px}.file{position:relative;overflow:hidden}.file input{position:absolute;inset:0;opacity:0;cursor:pointer;width:100%}.warn{color:#a3381d;padding:8px 0}.tools{margin-top:16px;font-size:12px}.book [hidden]{display:none!important}.printOnly{display:none}
@media(max-width:960px){.wrap{padding:16px}.main{grid-template-columns:1fr}.score{grid-template-columns:repeat(2,1fr);gap:17px 0}.kpi:nth-child(3){border:none}.detail{display:grid;grid-template-columns:1fr 1fr}.detail>div:first-child,.detail>.guide{grid-column:1/-1}.chart .axis,.plot{height:155px}.gaps .axis,.gaps .plot{height:105px}}
@media(max-width:700px){.wrap{padding:12px 10px 30px}.box{padding:15px 12px}.book h1{font-size:22px}.book h2{font-size:16px}.brand{font-size:14px}.head{padding-top:14px}.actions{gap:5px;font-size:12px}.actions button,.file{padding:7px 9px}.score{padding:17px 0}.kpi b{font-size:clamp(17px,5.7vw,26px);letter-spacing:-.7px}.kpi label{font-size:12px}.kpi em{font-size:10px}.main{margin:10px 0;gap:10px}.chart{grid-template-columns:38px minmax(0,1fr)}.axis span{font-size:10px;right:4px}.months{margin-left:38px}.months button{font-size:10px}.detail{display:flex}.plot b{width:32%}.gaps b{width:50%}.legend{font-size:11px;gap:8px}.focus{font-size:12px;padding:10px}.tableBox{padding-bottom:0}table,tbody{display:block}thead{display:none}tbody tr{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));padding:10px 6px;gap:7px 3px;border-top:1px solid var(--line)}td,td:last-child{display:block;padding:0;border:0;text-align:left;width:100%}td:first-child,td:nth-child(n+5){grid-column:1/-1}td[data-title]:before{content:attr(data-title);display:block;font-size:11px;color:var(--muted)}td:first-child button{padding:0}td[data-title]{font-weight:650;font-size:12px;overflow-wrap:anywhere}}
@media print{body,.book{background:#fff}.wrap{padding:0;max-width:none}.tools,.actions,.switch,.file,.warn{display:none!important}.book,.score,.tag,.plot b,.plot,button{-webkit-print-color-adjust:exact;print-color-adjust:exact}.main{display:block}.box,.score,tr{break-inside:avoid}.detail{display:none}.tableBox{break-before:page;break-inside:auto}.book h1{font-size:22px}.score{grid-template-columns:repeat(4,1fr)}.kpi b{font-size:18px}.kpi label,.kpi em{font-size:10px}.printOnly{display:block;font-size:12px}.book td,.book th{font-size:11px;padding:6px}.head{padding:12px 0}.book .wrap{width:100%}}
.formula{border-top:1px solid #cddfdd;margin-top:7px;padding-top:7px;font-size:12px}.val{position:absolute;font-weight:650;font-size:11px;white-space:nowrap;font-variant-numeric:tabular-nums}.book .item span,.book .item strong,.kpi b,.kpi em{overflow-wrap:anywhere;white-space:normal;min-width:0}.book .item{flex-wrap:wrap}.book .item strong{margin-left:auto}.plot button.sel{box-shadow:inset 0 2px #0b8877}
@media(max-width:1120px){.val{display:none}}
@media print{.tableBox{padding:12px 8px}.book th,.book td{padding:4px;font-size:10px}.book .printOnly,.book .tag,.foot{font-size:10px}.foot{line-height:1.4}.book .tableBox table{margin-top:5px}.book .box{box-shadow:none}.book .formula{margin-top:4px}.book td:last-child{width:19%}.book .tableBox td button{font-size:11px}.printOnly{line-height:1.35}.foot{margin-top:8px}}.insights{display:flex;flex-wrap:wrap;gap:5px 22px;margin:14px 0;padding:10px 16px;background:#e6eff2;color:#284755;border-radius:10px;justify-content:space-between;font-size:13px}.insights b{font-weight:700;color:#104855}.minor{font-size:12px;color:#455e71;margin-top:7px}.switch{flex-wrap:wrap}.gaps b.zero{background:transparent;height:0}.book .score{padding:20px 0}.val{font-weight:700}
@media(max-width:760px){.insights{font-size:12px;padding:8px 10px;gap:2px}.switch button{padding:6px 8px}.book .score{padding:15px 0}.book .main{gap:9px}.book .detail{scroll-margin-top:12px}}
@media print{.insights{font-size:11px}.book .main{margin-top:8px}.book .main .box{padding:16px}.book .switch{display:none}}`;
function annual(root,rows,demo,host){
 const $=s=>root.querySelector(s), esc=x=>String(x).replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]));
 const cents=x=>BigInt(x.replace('.','')),money=n=>{let a=n<0n?-n:n;return (n<0n?'−':'')+(a/100n).toLocaleString('en-US')+'.'+String(a%100n).padStart(2,'0')};
 const fmt=x=>money(cents(x)),sum=k=>rows.reduce((a,r)=>a+cents(r[k]),0n);
 const short=rows.filter(r=>+r.gap>0),over=rows.filter(r=>+r.gap<0),balance=a=>a.reduce((v,r)=>v+cents(r.gap),0n);
 const bad=rows.filter(r=>r.flags.length), focus=rows.reduce((a,b)=>+a.gap>=+b.gap?a:b);
 const names={OT:'加班少计',DED:'超额扣款',BANK:'流水不符',PEND:'补发待核',REV:'补发冲销',SHORT:'欠付',OVER:'多付'};
 const advice={OT:'用考勤核对工时、费率及已入单加班费',DED:'索取扣款明细及书面依据',BANK:'逐笔核对工资单净额与银行主流水',PEND:'取得到账回单后再计入',REV:'核实冲销原因及新回单',SHORT:'留存差额并书面核对补发安排',OVER:'核对是否为跨月款项'};
 const tags=r=>r.flags.length?r.flags.map(k=>`<span class="tag ${['PEND','REV','OVER'].includes(k)?'neutral':''}">${names[k]}</span>`).join(''):'<span class="tag ok">已核平</span>';
 const recommend=r=>r.flags.map(k=>advice[k]).join('，')||'留存本月工资单与流水备查';
 const glyph=d=>`<svg width="17" height="17" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" fill="none" aria-hidden="true"><path d="${d}"/></svg>`;
 const kpi=(label,value,caption)=>`<div class="kpi"><label>${label}</label><b>${money(value)}</b><em>${caption}</em></div>`;
 const key=(label,c)=>`<span class="key" style="--col:${c}">${label}</span>`;
 const months=rows.map(r=>r.month),a=months[0],b=months.at(-1),mono=a.slice(0,4)===b.slice(0,4);
 const current=focus.month;
 const pending=rows.flatMap(r=>r.events.filter(e=>e.status==='pending')), pendingSum=pending.reduce((v,e)=>v+cents(e.amount),0n);
 const settled=bad.filter(r=>+r.gap===0),priority=[...short].sort((x,y)=>+y.gap-+x.gap).slice(0,2);
 const priorityText=priority.map(r=>(mono?Number(r.month.slice(-2)):r.month)+' 月').join('、');
 const mini=rows.filter(r=>+r.gap&&Math.abs(+r.gap)<1);
 let selected=current,filter='all',first=Math.max(0,Math.floor(months.indexOf(current)/12)*12);
 const paths={close:'M6 6l12 12M18 6L6 18',in:'M4 16v4h16v-4M12 15V3M6 9l6-6 6 6',out:'M4 16v4h16v-4M12 3v12M6 9l6 6 6-6',print:'M6 9V3h12v6M6 18H3V9h18v9h-3M6 14h12v7H6z'};
 root.innerHTML=`<main class="book"><div class="wrap">
 <div class="row split"><div class="row brand"><span class="logo">${glyph('M5 16v3M11 11v8M17 13v6M3 10l6-6 6 4 6-5')}</span>工合通<i></i>工资核查 ${demo?'<span class="demo">虚构示例</span>':''}</div>
 <div class="row actions">${host?`<label class="file">${glyph(paths.in)}导入账目<input type="file" id="annualFile" accept=".json,application/json" aria-label="导入 JSON 账目"></label><button id="html" class="primary">${glyph(paths.out)}导出报告</button><button id="close" aria-label="关闭">${glyph(paths.close)}关闭</button>`:`<button id="print">${glyph(paths.print)}打印 / 保存 PDF</button>`}</div></div>
 <div class="warn" role="alert" hidden></div><div class="row split head"><h1>${mono?a.slice(0,4)+' 年':''}工资核对报告</h1><div class="sub">${a.replace('-','.')} – ${b.replace('-','.')}　·　${rows.length} 个月　·　人民币 / 元</div></div>
 <section class="score">${kpi('欠付合计',balance(short),`${short.length} 个月有差额，未抵扣多付`)}${kpi('多付合计',-balance(over),`${over.length} 个月需核实入账`)}${kpi('应到账',sum('due'),'底薪 ＋ 加班费 − 允许扣款')}${kpi('已到账',sum('received'),'含已确认补发 '+money(sum('confirmed')))}</section>
 <div class="insights">
 <div><b>优先核对</b>　${priority.length?priorityText+'，共欠付 '+money(balance(priority))+' 元':'没有欠付月份'}。</div>
 <div><b>补发待核</b>　${pending.length} 笔共 ${money(pendingSum)} 元，未计入到账。</div>
 <div><b>账平仍有疑点</b>　${settled.length} 个月需复核原始记录。</div></div>
 <div class="main"><section class="box">
 <div class="row split"><h2>应收与实收</h2><div class="legend">${key('应到账','var(--blue)')}${key('已到账','var(--teal)')}</div></div>
 <div id="pay"></div><div class="row split chartTitle"><h3>逐月差额</h3><div class="legend">${key('欠付 (+)','var(--coral)')}${key('多付 (−)','var(--teal)')}</div></div>
 <div id="gap"></div>${mini.length?'<div class="minor">不足 1 元的差额　'+mini.map(r=>r.month+'　'+(+r.gap<0?'多付 ':'欠付 ')+fmt(r.gap.replace('-',''))+' 元').join('　·　')+'</div>':''}<div class="focus" id="focus" aria-live="polite"></div>
 </section><section class="box detail" id="details"></section></div>
 <section class="box tableBox"><div class="row split"><h2>逐月明细与凭证</h2><div class="switch"><button data-filter="all">全部 ${rows.length}</button><button data-filter="bad">有异常 ${bad.length}</button><button data-filter="short">欠付 ${short.length}</button><button data-filter="over">多付 ${over.length}</button><button data-filter="settled">账平有疑点 ${settled.length}</button></div></div>
 <table><thead><tr><th>月份</th><th>应到账</th><th>已到账</th><th>差额</th><th>核对结果</th><th>凭证编号</th></tr></thead><tbody></tbody></table></section>
 <div class="foot"><b>核算口径</b>　加班工时 × 费率，四舍五入到分。同一补发编号只看最终状态，待核与冲销均不计入到账。差额为应到账减已到账，各月独立核对。<br>核查结果依据所填记录，不能单凭金额差异认定扣款违法或款项性质。点击月份可查工时、扣款、流水与补发明细。</div>
 ${host?`<div class="tools row"><button id="template">下载示例 JSON</button><span>导入时按示例填写 1 至 36 个连续月份，文件上限 1 MB。账目仅在此设备计算。</span></div><div class="foot">导出的 HTML 含明文金额和凭证编号，请仅交给获授权的接收人。关闭后清除本次导入。</div>`:''}
 </div></main>`;
 function plot(){
  const visible=rows.slice(first,first+12);
  const scale=n=>{const x=Math.max(1,n),unit=10**(Math.floor(Math.log10(x))-1);return Math.ceil(x/unit/4)*4*unit};
  const high=scale(Math.max(...visible.flatMap(r=>[+r.due,+r.received]))),low=Math.min(0,...visible.map(r=>+r.due));
  const pos=scale(Math.max(...visible.map(r=>+r.gap))),neg=scale(Math.max(...visible.map(r=>-r.gap)));
  const axis=(n,top)=>`<span style="top:${top}%">${Math.abs(n)>99999?(n/1000).toFixed(0)+'k':Number(n.toFixed(2))}</span>`;
  const label=r=>`${r.month} 应到账 ${r.due}，已到账 ${r.received}，差额 ${r.gap}`;
  const button=(r,v)=>`<button data-month="${r.month}" aria-label="${label(r)}" title="${label(r)}">${v}</button>`;
  const bar=(value,color,height,style='')=>`<b data-amount="${value}" style="--col:${color};--ht:${height}%;${style}"></b>`;
  const ticks=`<div class="months">${visible.map(r=>button(r,r.month.slice(-2))).join('')}</div>`;
  $('#pay').innerHTML=`<div class="chart"><div class="axis">${[0,1,2,3,4].map(i=>axis(high-i*(high-low)/4,i*25)).join('')}</div><div class="plot">${visible.map(r=>button(r,[r.due,r.received].map((v,i)=>bar(v,i?'var(--teal)':'var(--blue)',Math.abs(+v)/(high-low)*100,`bottom:${(Math.min(+v,0)-low)/(high-low)*100}%`)).join(''))).join('')}</div></div>${ticks}`;
  const u=Math.max(1,Math.ceil(Math.max(neg/7,pos/13))),bottom=7*u,top=13*u;
  $('#gap').innerHTML=`<div class="chart gaps"><div class="axis">${axis(top,0)+axis(0,65)+axis(-bottom,100)}</div><div class="plot">${visible.map(r=>{
   const n=+r.gap,h=n>=0?n/top*65:-n/bottom*35;
   return button(r,n?bar(r.gap,n>0?'var(--coral)':'var(--teal)',h,`--top:${n>0?65-h:65}%`)+`<span class="val ${n>0?'red':'green'}" style="${n>0?'bottom:5%':'top:10%'}">${fmt(r.gap)}</span>`:'<b class="zero" data-amount="0.00" style="--top:65%"></b>');
  }).join('')}</div></div>${ticks}`;
 }
 function details(){
  const r=rows.find(r=>r.month===selected);
  const deltas=[['加班差额',cents(r.ot_due)-cents(r.ot_paid)],['扣款差额',cents(r.deducted)-cents(r.allowed)],['工资单与主流水差额',cents(r.base)+cents(r.ot_paid)-cents(r.deducted)-cents(r.bank)],['已确认补发',-cents(r.confirmed)]].filter(x=>x[1]!==0n);
  const parts=deltas.map(([k,v],i)=> (i===0?(v<0n?'− ':''):(v<0n?' − ':' + '))+k+' '+money(v<0n?-v:v)).join('');
  const line=(name,value,c='')=>`<div class="item ${c}"><span>${name}</span><strong>${value}</strong></div>`;
  $('#focus').innerHTML=`<b>${selected}</b>　应到账 ${fmt(r.due)}　·　已到账 ${fmt(r.received)}　·　差额 <b class="${+r.gap>0?'red':'green'}">${fmt(r.gap)}</b>${parts?'<div class="formula">'+parts+' = <b>'+fmt(r.gap)+'</b></div>':''}`;
  $('#details').innerHTML=`<div class="row split"><h2>凭证核对</h2><select aria-label="核对月份" id="pick">${months.map(m=>`<option ${selected===m?'selected':''}>${m}</option>`).join('')}</select></div>
   <div class="group">${line('底薪',fmt(r.base))}${line(`加班 ${+r.hours} h × ${fmt(r.rate)}`,fmt(r.ot_due))}${line('工资单已列加班费',fmt(r.ot_paid))}${line('允许扣款 / 实扣',fmt(r.allowed)+' / '+fmt(r.deducted))}${line('主流水 / 确认补发',fmt(r.bank)+' / '+fmt(r.confirmed))}${line(+r.gap<0?'本月多付':+r.gap>0?'本月欠付':'本月差额',fmt(r.gap.replace('-','')),'gaprow '+(+r.gap>0?'red':'green'))}</div>
   <div class="group"><div class="tags">${tags(r)}</div><p class="guide">${recommend(r)}。</p></div>
   <div class="group"><h3>凭证与回单</h3><div class="refs">${r.refs.map((v,i)=>`<span>${r.refs.length===r.events.length+3?(['工资单','考勤','流水'][i]||'补发'):'编号'} ${esc(v)}</span>`).join('')}</div>
   ${r.events.map(e=>line(esc(e.id)+' · '+({paid:'到账',pending:'待核',reversed:'冲销'})[e.status],fmt(e.amount))).join('')}</div>`;
  $('#pick').onchange=e=>select(e.target.value);
  root.querySelectorAll('[data-month]').forEach(el=>{el.classList.toggle('sel',el.dataset.month===selected);el.setAttribute('aria-pressed',String(el.dataset.month===selected))});
  root.querySelectorAll('tbody tr').forEach(el=>el.classList.toggle('active',el.dataset.m===selected));
 }
 function table(){
  root.querySelectorAll('[data-filter]').forEach(el=>{el.classList.toggle('sel',el.dataset.filter===filter);el.setAttribute('aria-pressed',String(el.dataset.filter===filter))});
  $('tbody').innerHTML=({all:rows,bad,short,over,settled})[filter].map(r=>`<tr data-m="${r.month}"><td><button data-month="${r.month}" class="jump">${r.month}</button></td><td data-title="应到账">${fmt(r.due)}</td><td data-title="已到账">${fmt(r.received)}</td><td data-title="差额" class="${+r.gap>0?'red':'green'}">${fmt(r.gap)}</td><td><div class="tags">${tags(r)}</div><div class="printOnly">${recommend(r)}</div></td><td>${r.refs.map(esc).join(' · ')}</td></tr>`).join('')||'<tr><td colspan="6">本组没有记录。</td></tr>';
 }
 function select(m){selected=m;let n=Math.floor(months.indexOf(m)/12)*12;if(n!==first){first=n;plot()}details()}
 root.onclick=e=>{
  const el=e.target.closest('button');if(!el)return;
  if(el.dataset.month){select(el.dataset.month);if(el.classList.contains('jump'))$('#details').scrollIntoView({block:'center'})}
  if(el.dataset.filter){filter=el.dataset.filter;table();details()}
 };
 root.onkeydown=e=>{
  const btn=e.target.closest('.plot button,.months button');
  if(!btn||!['ArrowLeft','ArrowRight'].includes(e.key))return;
  e.preventDefault();const i=months.indexOf(btn.dataset.month)+(e.key==='ArrowLeft'?-1:1);
  if(!months[i])return;
  const aim=btn.closest('#gap')?'#gap':'#pay';select(months[i]);$(aim+' .plot [data-month="'+months[i]+'"]').focus()
 };
 if(host){$('#annualFile').onchange=host.load;$('#close').onclick=host.close;$('#html').onclick=host.download;$('#template').onclick=host.template}
 else {$('#print').onclick=()=>window.print();window.addEventListener('beforeprint',()=>{filter='all';table();details()})}
 plot();table();details()
}
 let panel;
 function end(){if(panel){panel.close();panel.remove();panel=null}}
 window.closeAnnual=end;
 window.addEventListener('pagehide',end);
 window.openAnnual=()=>{
  end();
  const popup=document.createElement('dialog');
  popup.id='annualReview';popup.setAttribute('aria-label','年度工资核查');
  popup.style.cssText='width:min(100%,1280px);max-width:100vw;height:min(96dvh,1140px);max-height:100dvh;background:#f3f6f8;border:0;border-radius:14px;padding:0;margin:auto;overflow:auto;overscroll-behavior:contain';
  const target=document.createElement('div'),shadow=target.attachShadow({mode:'open'}),css=document.createElement('style'),root=document.createElement('div');
  target.id='annualView';css.textContent=style;shadow.append(css,root);popup.append(target);
  popup.oncancel=e=>{e.preventDefault();end()};
  document.body.append(popup);panel=popup;popup.showModal();
  const save=(name,body,mime)=>{
   const link=document.createElement('a');
   link.download=name;link.href=URL.createObjectURL(new Blob([body],{type:mime}));
   popup.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(link.href),45000)
  };
  function draw(rows,demo){
   function warning(message){const w=root.querySelector('.warn');w.hidden=false;w.textContent=message}
   annual(root,rows,demo,{
    close:end,template:()=>save('BayLabor-sample.json',JSON.stringify(sample,null,2),'application/json'),
    download:()=>{
     const text=JSON.stringify(rows).replaceAll('<','\\u003c').replaceAll('>','\\u003e').replaceAll('&','\\u0026');
     const report='<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'"><title>工合通 · 工资核对报告</title><style>'+style+'</style></head><body class="audit-page"><div id="app"></div><script id="audit" type="application/json">'+text+'<\/script><script type="text/javascript">('+annual.toString()+')(document.getElementById("app"),JSON.parse(document.getElementById("audit").textContent),'+demo+',null)<\/script></body></html>';
     save('BayLabor-'+rows[0].month+'-report.html',report,'text/html;charset=utf-8');
    },
    load:async event=>{
     const input=event.target, file=input.files[0];input.value='';if(!file)return;
     if(!file.size||file.size>1048576)return warning('请选择 1 MB 以内的 JSON 文件，当前报告未变。');
     input.disabled=true;
     try{
      const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
      if(popup!==panel||!popup.open)return;
      const result=window.auditPayrollText(text);
      draw(result,JSON.stringify(result)===JSON.stringify(window.auditPayrollText(JSON.stringify(sample))));
     }catch(e){warning('无法导入。请核对连续月份、金额及回单状态，当前报告未变。')}
     finally{input.disabled=false}
    }
   });popup.scrollTop=0;
  }
  draw(window.auditPayrollText(JSON.stringify(sample)),true);
 };
})();
