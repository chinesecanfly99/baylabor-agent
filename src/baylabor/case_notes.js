// Short editorial readings of linked primary sources. Never infer outcomes from live headlines.
function caseNote(region,topic,quote=''){
 const court='https://www.court.gov.cn/',hours=court+'zixun/xiangqing/319151.html';
 const readings={
  PRC:{
   bonus:[court+'fabu/xiangqing/364671.html',tr('指导案例 183 号','指導案例 183 號','Guiding case 183'),
    tr('部门撤销导致劳动关系结束。公司以发奖时已离职为由拒发，二审结合离职原因和工作表现支持年终奖。','部門撤銷導致僱傭關係結束。公司以發獎時已離職為由拒發，二審考慮離職原因及工作表現後支持年終獎。','A department closed. On appeal the employee received a bonus despite leaving before payout. The reason for leaving and performance mattered.'),
    tr('本案有明确的离职背景。先问你的额外薪资是固定发放还是看考核，再确认离职时怎样算。','此案有特定離職背景。先問額外薪金是否視乎考核，並核實離職時如何計算。','This case involved a closure. Ask whether your extra pay is fixed, how it is assessed and what happens if you leave.')],
   overtime:/包薪|含.*加班|inclusive/i.test(quote)?
    [hours,tr('超时加班典型案例 4','超時加班典型案例 4','Overtime case 4'),
     tr('合同写了包薪，仲裁仍按实际工时核算并支持补差。','合約列明包薪，仲裁仍按實際工時核算並支持補差。','A flat salary included overtime. An arbitrator found a shortfall after reviewing actual hours.'),
     tr('仅凭包薪两个字算不出差额。先问覆盖多少工时、超出后怎样结算。','只憑包薪二字不能算出差額。先問涵蓋的工時及超時安排。','A flat rate alone tells us little. Check covered hours and how extra shifts are paid.')]:
    [hours,tr('超时加班典型案例 3','超時加班典型案例 3','Overtime case 3'),
     tr('员工没有走完加班审批，但考勤、聊天和会议纪要相互印证，法院支持了加班费请求。','僱員未完成加班審批，但考勤、對話及會議紀錄互相印證，法院支持加班費請求。','Attendance, messages and meeting notes corroborated employer-directed overtime despite missing approval. The court awarded overtime pay.'),
     tr('排班描述不等于已经发生加班。问清谁安排、如何记录、能否调休。','更表不等於已發生加班。問清由誰安排、如何記錄及能否補假。','An advertised schedule does not establish overtime. Ask who assigns shifts and how time off is recorded.')],
   probation:[hours,tr('超时加班典型案例 1','超時加班典型案例 1','Overtime case 1'),
    tr('员工拒绝超时工作后在试用期被辞退，仲裁支持赔偿请求。','僱員拒絕超時工作後在試用期被解僱，仲裁支持賠償請求。','An employee dismissed on probation after refusing excessive hours received compensation in arbitration.'),
    tr('这起争议涉及工时。你的转正条件和排班要求需要分别核实。','這宗爭議涉及工時。請分別核實轉正條件及更表。','The dispute was about excessive hours. Check probation criteria separately from shifts.')],
   competition:[court+'zixun/xiangqing/431252.html',tr('劳动争议典型案例三','勞動爭議典型案例三','Employment case 3'),
    tr('员工接触的是一般经营信息，公司未证实其负有相应保密义务，法院驳回竞业违约金请求。','僱員接觸的是一般經營資料，公司未證明相應保密義務，法院駁回競業違約金請求。','The employer showed access to ordinary business information only. The court rejected its claim for a non-compete penalty.'),
    tr('岗位名称不能说明你接触了哪些秘密。核对权限范围、保密清单和离职限制。','職銜無法說明你接觸哪些機密。核對權限、保密清單及離職限制。','A job title does not show access. Check confidential material, access rights and post-employment restrictions.')]
  },
  HK:{bonus:['https://www.info.gov.hk/gia/general/202012/11/P2020121100631.htm',tr('香港劳工处 · 年终酬金','香港勞工處 · 年終酬金','Hong Kong Labour Department'),
   tr('公司及董事因未按时支付工资及年终酬金被检控，认罪并被罚款。','公司及董事未依時支付工資及年終酬金，被檢控後認罪及被判罰款。','The company and a director pleaded guilty and were fined for late wages and end-of-year pay.'),
   tr('本案涉及已经到期的款项。先查你的合约如何约定花红资格和发放日。','個案涉及到期款項。先核實合約如何界定花紅資格及發放日。','This concerned payments already due. Check eligibility and the payment date in your own contract.')]}
 };
 const a=readings[region]?.[topic];if(!a)return '';
 return `<details class="caseReading"><summary>${tr('看相关案例','看相關個案','Read a related case')} · ${a[1]}</summary><p>${a[2]}</p><strong>${tr('和你的情况有什么不同？','與你的情況有何不同？','How does yours differ?')}</strong><p>${a[3]}</p><a href="${a[0]}" rel="noopener noreferrer" target="_blank">${tr('查看官方原文','查看官方原文','Official source')} ↗</a></details>`;
}
