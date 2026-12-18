function choiceReason(report,d){
 const [a,b]=report.items,focus=d.jobFocus||'balanced';
 if(report.advice)return '';

 const sameCurrency=a.currency&&b&&a.currency===b.currency;
 const gap=sameCurrency&&a.base&&b.base?Number(a.base)-Number(b.base):0;
 const lower=gap?(gap<0?'A':'B'):'',more=gap>0?'A':'B';
 const who=report.items.findIndex(i=>i.brand==='state');
 const state=who>=0?report.items[who]:null;
 const letter='AB'[who],less=lower==='B'?b:a;
 const money=Math.round(Math.abs(gap)*12).toLocaleString(currentLang);

 const extra=lower&&a.hours&&b.hours?Number((lower==='A'?b:a).hours)-Number(less.hours):0;
 let title=tr('先问清这份工作的日常','先問清工作的日常','Ask what an ordinary week looks like');
 let note=tr('福利写得多，未必是你用得上的。先确认哪些是固定待遇，哪些要等转正、考核通过或做满一定年限。','先確認哪些福利是固定的，哪些要等轉正、考核或服務滿指定年期。','Separate guaranteed benefits from those that depend on probation, performance or tenure.');
 let q=tr('能给我一份适用于这个岗位和签约公司的福利清单吗？','可否給我一份這職位及簽約公司適用的福利清單？','Could I see the written benefits for this role and employing entity?');
 if(gap){
  title=tr('选 '+lower+'，一年少拿的 '+money+' 元换来了什么？','選 '+lower+'，一年少收的 '+money+' 元換來甚麼？','What does giving up '+a.currency+' '+money+' a year for '+lower+' buy you?');
  note=tr('按十二个月固定月薪算，'+more+' 的现金更多。','按十二個月固定月薪算，'+more+' 的現金較多。',more+' pays more over twelve base months. ');
  if(extra>0){
   note+=tr(lower+' 每周能多留出 '+extra+' 小时。要是你想读研、照顾家人或留时间做自己的事，这可能比月薪差更重要。',lower+' 每週多出 '+extra+' 小時。若要進修或照顧家人，這段時間可能更重要。',lower+' leaves '+extra+' hours a week for study, family or yourself. ');
   q=tr('团队上个月周末值了几次班？下班以后需要一直在线吗？','上月週末當值多少次？下班後要一直在線嗎？','How many weekends were on call last month? Are evenings truly free?');
  }else note+=tr('从现有信息看，还不能确定少拿的部分能换来更多自由时间。','現有資料未能確定少收的部分能換來更多私人時間。','The terms do not yet show that lower pay buys more time. ');
 }
 if(state){
  note+=tr('别把集团的稳定当成 '+letter+' 岗位的稳定。','別把集團的穩定當成 '+letter+' 職位的穩定。','The group’s reputation does not establish job security at '+letter+'. ');
  if(/轮岗|輪崗|外派|驻|出差/.test(state.growth.join()+state.work.join())){
   note+=tr('如果轮岗要长期去外地，想留在本地的优势就可能没了。','若輪崗要長駐外地，留在本地的優勢便可能消失。','Rotations could mean long periods away from home.');
   q=tr('上一届同岗位的同事都轮到了哪些城市？能约定常驻地吗？','上一屆同事輪調到哪些城市？可否約定常駐地？','Where did the last cohort rotate? Can we agree a home base?');
  }else q=tr('我跟哪家公司签？项目结束后，是内部转岗，还是要重新找工作？','跟哪家公司簽約？項目結束後會內部調職嗎？','Who employs me and what happens to my role when the project ends?');
 }
 if(focus==='stability'&&!state){
  title=tr('先问清这份工作为什么招人','先問為何有這空缺','Why is this role open?');
  note=tr('新项目扩编和接替一个长期岗位，后续安排可能很不同。问清预算、签约主体和项目结束后去向，再判断是否值得为稳定少拿工资。','項目擴張和補缺可能不同。先了解預算、簽約主體及項目結束後的安排。','Project hiring and a permanent replacement have different risks. Verify the budget, employer and reassignment plan before taking less pay.');
  q=tr('这个岗位是长期预算还是项目预算？项目结束后，同岗位的人通常怎么安排？','這是長期還是項目預算？項目結束後同事怎樣安排？','Is there recurring funding for this role, and what happens when a project ends?');
 }
 if(focus==='growth'||focus==='fit'){
  title=tr('两年后，哪份工作能让你拿出作品？','兩年後，哪份工作讓你有作品？','Which role will give you work you can show?');
  note=tr('职称相近，日常可能差很多。独立负责项目和长期做协调会积累不同经验。想走专业路线，就确认具体负责哪一步、谁能给反馈。','職稱相近，工作可能不同。想走專業路線，先確認負責哪一步及誰會給回饋。','Similar titles can hide different work. Ask which technical tasks you would own and who would review them.');
  q=tr('最近入职的新人独立交付了什么？这个岗位一周花多少时间做专业工作？','新同事獨立完成了甚麼？每週有多少時間做專業工作？','What did the last hire own, and how much time goes into specialist work?');
 }
 return `<section class="sayWhy"><h2>${title}</h2><p>${note}</p>
 <details><summary>${tr('面试时可以这样问','面試時可以這樣問','Try asking this')}</summary>
 <p id="decisionQuestion">${q}</p><button id="askDecision">${tr('先练一遍','先練一次','Rehearse')}</button></details></section>`;
}
function benefitDetail(items){
 const raw=items.map(x=>x.benefits.join(' ')).join(' ');
 const tips=[
 [/年金|pension/i,tr('年金要问归属时间。两年后离职，单位交的部分能带走多少？','年金要問歸屬期。兩年後離職可帶走多少？','How much of the employer pension contribution vests after two years?'),'https://www.teda.gov.cn/contents/220/115738.html'],
 [/年终|年終|[奖獎]金|花紅|bonus/i,tr('年终奖要问发放条件。离职、调岗或入职不满一年怎么算？','花紅有甚麼條件？離職、調職或未滿一年怎樣算？','Check partial years, transfer and departure before bonus payment.'),'https://www.court.gov.cn/fabu/xiangqing/364671.html'],
 [/公[积積]金|五险|五險/,tr('公积金问清基数和双方比例，别只看有没有。','公積金問清基數和雙方比例。','Ask for the contribution base and rates.')],
 [/医|醫|保险|保險|health|medical/i,tr('补充医疗能覆盖家属吗？门诊限额和自付额是多少？','額外醫療保障包括家人嗎？門診上限和自付額呢？','Check dependent coverage, outpatient limits and deductibles.')],
 [/房|宿舍|安家|班车|班車|housing/i,tr('宿舍能住几年？调岗后能续住吗？通勤成本会不会抵掉房租差额？','宿舍可住多久？調職後還能住嗎？交通費會否抵銷租金差額？','Ask about housing limits and compare actual commuting costs.')],
 [/期[权權]|股票|RSU|股[权權]|vesting/i,tr('授予和归属是两件事，离职时未归属的部分怎么处理？','授予及歸屬不同，離職時未歸屬部分怎樣處理？','Check vesting and what you forfeit when leaving.')],
 [/年假|带薪|帶薪|leave/i,tr('假期能否在试用期使用？忙季能否排休，未用完如何处理？','試用期可用嗎？旺季能否放假，未用完如何處理？','Check blackout dates, eligibility and carry-over.')]
 ];
 const lines=tips.filter(([re])=>re.test(raw)).map(([,q,url])=>'<li>'+q+(url?' <a href="'+url+'" target="_blank" rel="noreferrer">'+tr('内地参考','內地參考','Mainland source')+' ↗</a>':'')+'</li>').join('');
 return lines?'<ul>'+lines+'</ul>':'';
}
