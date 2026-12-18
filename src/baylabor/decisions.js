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
  title=tr('只算月薪，选 '+lower+' 一年少 '+money+' 元，值得吗？','只計月薪，選 '+lower+' 每年少 '+money+' 元，值得嗎？','Is '+lower+' worth '+a.currency+' '+money+' less in annual base pay?');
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
  title=b?tr('两年后，哪份工作能让你拿出作品？','兩年後，哪份工作讓你有作品？','Which role will give you work you can show?'):tr('两年后，你能独立做出什么？','兩年後，你能獨立完成甚麼？','What could you deliver on your own in two years?');
  note=tr('职称相近，日常可能差很多。独立负责项目和长期做协调会积累不同经验。想走专业路线，就确认具体负责哪一步、谁能给反馈。','職稱相近，工作可能不同。想走專業路線，先確認負責哪一步及誰會給回饋。','Similar titles can hide different work. Ask which technical tasks you would own and who would review them.');
  q=tr('最近入职的新人独立交付了什么？这个岗位一周花多少时间做专业工作？','新同事獨立完成了甚麼？每週有多少時間做專業工作？','What did the last hire own, and how much time goes into specialist work?');
 }
 if(extra>0&&gap){
  const cost=(Math.abs(gap)*12/(extra*52)).toFixed(2);
  note+=tr('按一年 52 周粗算，选 '+more+' 每多工作一小时，月薪折算后多拿 '+a.currency+' '+cost+'。未计奖金、休假和通勤。','按每年 52 週估算，選 '+more+' 每多工作一小時約多賺 '+a.currency+' '+cost+'。未計花紅、假期及交通。','At 52 weeks, each extra hour at '+more+' buys '+a.currency+' '+cost+' in base pay. This excludes bonuses, leave and commuting.');
 }
 return `<section class="sayWhy"><h2>${title}</h2><p>${note}</p>
 <details><summary>${tr('面试时可以这样问','面試時可以這樣問','Try asking this')}</summary>
 <p id="decisionQuestion">${q}</p><button id="askDecision">${tr('先练一遍','先練一次','Rehearse')}</button></details></section>`;
}
function jobScenarios(r,d){
 const choices={
  employer:[tr('签约身份','簽約身份','Employer'),tr('如果一直由第三方签约，你还愿意去吗？','若一直由第三方簽約，你仍會接受嗎？','Would you accept if the agency remained your employer?'),
   tr('先按现在能签下的身份比较。等到有名额才转直签，可能影响你看中的年金、内部调岗和晋升资格。','先按現有身分比較。若要等名額，退休福利、內部調職或晉升資格可能有別。','Compare the contract on the table. A future transfer may affect access to pensions, internal jobs or promotion.'),
   tr('我入职时和谁签？去年同岗位有多少人转成直签，没转成的同事后来怎么安排？','入職跟誰簽約？去年同職位有多少人轉為直簽，未能轉的同事有甚麼安排？','Who signs my contract? How many people in this role transferred last year and what happened to the others?')],
  bonus:[tr('奖金落空','獎金落空','Bonus'),tr('如果第一年没拿满奖金呢？','若首年未拿足花紅呢？','What if the first bonus falls short?'),
   tr('先用固定月薪看每月开销。额外几薪要看考核或发放日在职，提前离职和年中入职的结果可能完全不同。','先看固定月薪能否應付開支。額外薪金若視乎考核或發放日在職，年中入職及提前離職都可能有影響。','Check your budget against monthly base pay. Start dates, performance and an active-employment rule could change your first payout.'),
   tr('能写明哪几个月固定发放、哪部分看考核，以及入职未满一年怎样折算吗？','可否寫明固定及考核部分，入職不足一年怎樣計算？','Could you put the guaranteed portion, performance conditions and first-year proration in writing?')],
  growth:[tr('轮岗去向','輪調去向','Placement'),tr('轮岗后没回到目标岗位，留下来还值吗？','輪調後未能回到目標職位，仍值得留下嗎？','What if the rotation never leads to your target role?'),
   tr('想做研发，就看轮岗期间能否交付技术项目。长期做客户维护，下一次求职时能展示的经历会很不同。','若想從事研發，先看輪調期間能否交付技術項目。長期維繫客戶會累積另一類經驗。','If you want to work in engineering, check access to real technical projects. A year in account service gives you different experience to show.'),
   tr('上一届最后去了哪些岗位？谁决定定岗，等名额时能参与什么项目？','上屆同事去了哪些職位？由誰決定，等候期間能參與哪些項目？','Where did the previous cohort land? Who decides placements and what projects can I take on while I wait?')],
  overtime:[tr('下班待命','下班待命','On call'),tr('下班后还能自由安排时间吗？','下班後能自由安排時間嗎？','How much of the evening is really free?'),
   tr('工时相近，固定轮班和随时响应对生活的影响不同。先看最近的排班，再比较能稳定留给自己的整段时间。','固定輪班及隨時候命影響不同。先看近期更表，再比較可自由安排的時間。','Predictable shifts and constant availability can consume very different amounts of personal time. Ask for a recent duty schedule.'),
   tr('过去四周，团队晚上或周末一般要响应几次？多久内要回复，次日能补休吗？','過去四週夜間或週末要回覆多少次？時限多久，翌日能補假嗎？','How often was the team on call last month, what was the response window, and how was time off arranged?')],
  mobility:[tr('异地出差','異地出差','Travel'),tr('如果忙季每月都要出差呢？','若旺季每月都要出差呢？','What if busy months involve regular travel?'),
   tr('出差会占用路上和过夜时间。想留在本地，就先核实驻点期限、周末返程和差旅垫付，再判断工资差值不值得。','出差會佔用交通和留宿時間。若想留在本地，先查駐點期限、週末回程和墊支安排。','Count nights away and travel time. Confirm home base, weekend returns and upfront expenses before trading flexibility for pay.'),
   tr('能举个最近项目的例子吗？每月在外几晚，周末赶路怎么安排，差旅费谁先付？','以最近項目為例，每月在外幾晚？週末交通怎樣安排，費用誰先付？','On a recent project, how many nights were away each month? Who covered expenses and weekend travel?')],
  insurance:[tr('离职前归属','離職前歸屬','Vesting'),tr('如果两年后离职，你实际能带走多少？','若兩年後離職，實際能帶走多少？','What could you keep if you left after two years?'),
   tr('把已经归你的部分和需要继续任职才能拿到的部分分开。准备短期换城市时，这个差别可能影响你是否愿意接受较低月薪。','分清已歸屬和需要繼續任職的部分。若短期會搬遷，這可能影響你是否願意接受較低月薪。','Separate vested benefits from future awards. A planned move may change how much pay you would give up for long-term benefits.'),
   tr('能给我看一下适用的归属表吗？如果两年后离职，哪些能保留或转移？','可否提供歸屬表？若兩年後離職，哪些可保留或轉移？','May I see the vesting schedule and what I could keep or transfer if I left after two years?')]
 };
 const order=({time:['overtime','mobility'],pay:['bonus','insurance'],growth:['growth'],fit:['growth'],stability:['employer']})[d.jobFocus]||[];
 const keys=[...new Set([...order,...Object.keys(choices)])].filter(k=>r.items.some(i=>i.scenarios?.[k]));
 if(!keys.length)return '';
 const k=keys.includes(d.scenario)?d.scenario:keys[0],x=choices[k];
 const refs=r.items.map((i,n)=>i.scenarios?.[k]?'AB'[n]+' · '+i.scenarios[k]:'').filter(Boolean);
 return `<section id="jobScenario" class="sayWhy" data-topic="${k}">
 <small>${tr('换个情况再选 · 假设','換個情況再選 · 假設','What if · hypothetical')}</small>
 <div class="scenarioTabs">${keys.map(id=>`<button data-case="${id}" aria-pressed="${k===id}">${choices[id][0]}</button>`).join('')}</div>
 <h3>${x[1]}</h3>${refs.map(s=>'<div class="scenarioRef">'+esc(s)+'</div>').join('')}<p>${x[2]}</p>
 <details><summary>${tr('这样问 HR','這樣問 HR','Ask HR')}</summary><p id="scenarioAsk">${x[3]}</p>
 <button id="scenarioDrill">${tr('模拟一次','模擬一次','Rehearse')}</button></details></section>`;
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
