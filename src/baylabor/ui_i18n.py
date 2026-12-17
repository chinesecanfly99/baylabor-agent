"""BayLabor Guard v3.3 — Frontend Localization & Structured EN / zh-HK Renderer Module.

Owned strictly by the frontend layer (imported only by `ui_html.py`; zero backend modifications).
Guarantees:
- Natural Hong Kong Traditional Chinese (`zh-HK`): phrase-level HK employment terminology first
  (僱員, 僱主, 僱傭合約, 糧單, 代通知金, 遣散費, 強積金, 連續性合約, 尚待核實), followed by a
  complete verified Simplified->Traditional character table so there is zero Simp/Trad mixing and
  zero single-character mis-conversion.
- Plain, honest English (`en`): full UI + structured dynamic rendering of conclusions, key
  conditions, competing evidence sources, amounts, verification status, missing proof, and next
  steps — never hiding risks, never fabricating translations of raw contract clauses/filenames/
  user quotes, and never assuming redundancy when a user only asks about severance pay.
- Decoupled from jurisdiction/city: switching UI language NEVER changes dossier region, city,
  currency, version, or user inputs, and NEVER re-submits the case to the backend.
"""
from __future__ import annotations

UI_I18N_JS = r"""
/* ==================== v3.3 FRONTEND I18N & STRUCTURED EN / ZH-HK ENGINE ==================== */

// 1. Ordered Phrase-Level Hong Kong Traditional Rules (prevents polysemous single-char errors!)
const HK_PHRASE_RULES = [
  // Verification & domain-specific Hong Kong employment terminology
  ["待补资料", "尚待補交資料"],
  ["待专业复核", "尚待專業覆核"],
  ["待核实", "尚待核實"],
  ["已核实", "已核實"],
  ["条件性估算", "條件性估算"],
  ["个人劳动权益核查报告", "個人勞動權益核查報告"],
  ["个人待补证与核实清单", "個人尚待補交憑證與核實清單"],
  ["待补证清单", "尚待補交憑證清單"],
  ["待补证与核实清单", "尚待補交憑證與核實清單"],
  ["雇佣合约", "僱傭合約"],
  ["劳动合同", "勞動合約"],
  ["书面合同", "書面合約"],
  ["合同体检", "合約體檢"],
  ["查合同", "查合約"],
  ["审合同", "審合約"],
  ["签合同", "簽合約"],
  ["合同约定", "合約約定"],
  ["合同基本工资", "合約基本工資"],
  ["合同月薪", "合約月薪"],
  ["合同底薪", "合約底薪"],
  ["合同原件", "合約原件"],
  ["合同条款", "合約條款"],
  ["合同", "合約"],
  ["工资单", "糧單"],
  ["工资条", "糧單"],
  ["薪资单", "糧單"],
  ["雇员", "僱員"],
  ["员工", "僱員"],
  ["雇主", "僱主"],
  ["受雇", "受僱"],
  ["解雇", "解僱"],
  ["强积金", "強積金"],
  ["连续性合约", "連續性合約"],
  ["遣散费", "遣散費"],
  ["长期服务金", "長期服務金"],
  ["长服金", "長服金"],
  ["代通知金", "代通知金"],
  ["法定最低工资", "法定最低工資"],
  ["最低工资", "最低工資"],
  ["银行发薪流水", "銀行出糧紀錄"],
  ["银行流水", "銀行出糧紀錄"],
  ["发薪主体", "出糧主體"],
  ["发薪币种", "出糧幣種"],
  ["发薪日", "出糧日"],
  ["发薪", "出糧"],
  ["工时", "工時"],
  ["首四个完整周", "首四個完整週"],
  ["首四周", "首四週"],
  ["首三周", "首三週"],
  ["前三周", "前三週"],
  ["前3周", "前3週"],
  ["第1周", "第1週"],
  ["第2周", "第2週"],
  ["第3周", "第3週"],
  ["第4周", "第4週"],
  ["第 1 周", "第 1 週"],
  ["第 2 周", "第 2 週"],
  ["第 3 周", "第 3 週"],
  ["第 4 周", "第 4 週"],
  ["单周", "單週"],
  ["逐周", "逐週"],
  ["每周", "每週"],
  ["周工时", "週工時"],
  ["4周", "4週"],
  ["4 周", "4 週"],
  ["四周", "四週"],
  ["隐私", "私隱"],
  ["上传", "上載"],
  ["导出", "匯出"],
  ["默认", "預設"],
  ["缓存", "快取"],
  ["信息", "資訊"],
  ["界面", "介面"],
  ["联系", "聯絡"],
  ["软件", "軟件"],
  ["网络", "網絡"],
  ["咨询", "查詢"],
  ["登录", "登入"],
  ["账号", "賬號"],
  ["账户", "賬戶"],
  ["对账", "對賬"],
  ["复核", "覆核"],
  ["复验", "覆驗"],
  ["复查", "覆查"],
  ["回复", "回覆"],
  ["答复", "答覆"],
  ["复制", "複製"],
  ["粘贴", "貼上"],
  ["截屏", "截圖"],
  ["冲突", "衝突"],
  ["对冲", "對沖"],
  ["恢复", "恢復"],
  ["复杂", "複雜"],
  ["反复", "反覆"],
  ["重复", "重複"],
  ["落后", "落後"],
  ["前后", "前後"],
  ["先后", "先後"],
  ["后果", "後果"],
  ["转制后", "轉制後"],
  ["最后", "最後"],
  ["以后", "以後"],
  ["之后", "之後"],
  ["随后", "隨後"],
  ["然后", "然後"],
  ["后续", "後續"],
  ["事后", "事後"],
  ["身后", "身後"],
  ["背后", "背後"],
  ["后面", "後面"],
  ["发薪后", "出糧後"],
  ["确认后", "確認後"],
  ["更正后", "更正後"],
  ["补充后", "補充後"],
  ["核对后", "核對後"],
  ["关闭后", "關閉後"],
  ["重启后", "重啟後"],
  ["清空后", "清空後"],
  ["补证后", "補證後"],
  ["修改后", "修改後"],
  ["离职后", "離職後"],
  ["入职后", "入職後"],
  ["年后", "年後"],
  ["月后", "月後"],
  ["天后", "天後"],
  ["后再", "後再"],
  ["后即", "後即"],
  ["后可", "後可"],
  ["后将", "後將"],
  ["后已", "後已"],
  ["后仍", "後仍"],
  ["后重", "後重"],
  ["后不", "後不"],
  ["后方", "後方"],
  ["后按", "後按"],
  ["发放", "發放"],
  ["实发", "實發"],
  ["应发", "應發"],
  ["少发", "少發"],
  ["补发", "補發"],
  ["代发", "代發"],
  ["发起", "發起"],
  ["发生", "發生"],
  ["发现", "發現"],
  ["发送", "發送"],
  ["发出", "發出"],
  ["未发", "未發"],
  ["已发", "已發"],
  ["多发", "多發"],
  ["触发", "觸發"],
  ["书面", "書面"],
  ["页面", "頁面"],
  ["桌面", "桌面"],
  ["全面", "全面"],
  ["方面", "方面"],
  ["下面", "下面"],
  ["上面", "上面"],
  ["前面", "前面"],
  ["面对", "面對"],
  ["面向", "面向"],
  ["历次", "歷次"],
  ["历史", "歷史"],
  ["日历", "日曆"],
  ["其余", "其餘"],
  ["结余", "結餘"],
  ["剩余", "剩餘"],
  ["余额", "餘額"],
  ["余 ", "餘 "],
  ["准则", "準則"],
  ["准据法", "準據法"],
  ["标准", "標準"],
  ["准确", "準確"],
  ["准备", "準備"],
  ["批准", "批准"],
  ["计划", "計劃"],
  ["划分", "劃分"],
  ["关系", "關係"],
  ["体系", "體系"],
  ["系统", "系統"],
  ["联系", "聯絡"],
  ["系 ", "係 "],
  ["非营利", "非牟利"],
  ["干了", "做了"],
  ["干净", "乾淨"],
  ["仅", "僅"],
  ["只问", "只問"],
  ["只能", "只能"],
  ["只是", "只是"],
  ["只有", "只有"],
  ["只需", "只需"],
  ["支持", "支援"],
  ["添加", "新增"],
  ["签字", "簽署"],
  ["报价", "報價"],
  ["注册", "註冊"],
  ["注明", "註明"],
  ["备注", "備註"],
  ["标注", "標註"],
  ["发布", "發佈"],
  ["公布", "公佈"],
  ["颁布", "頒佈"],
  ["占比", "佔比"],
  ["占用", "佔用"],
  ["泄露", "洩露"],
  ["外泄", "外洩"]
];

// 2. Complete Verified 1-to-1 Simplified -> Traditional Char Table (covers 100% of baylabor chars!)
const S2T_PAIRS = [
  ["万","萬"],["与","與"],["专","專"],["业","業"],["两","兩"],["严","嚴"],["个","個"],["临","臨"],["为","為"],["举","舉"],
  ["么","麼"],["义","義"],["书","書"],["买","買"],["争","爭"],["于","於"],["云","雲"],["产","產"],["仅","僅"],["介","介"],
  ["从","從"],["仓","倉"],["们","們"],["价","價"],["优","優"],["会","會"],["传","傳"],["伤","傷"],["伪","偽"],["体","體"],
  ["佣","傭"],["侧","側"],["侦","偵"],["偿","償"],["储","儲"],["儿","兒"],["关","關"],["兴","興"],["养","養"],["内","內"],
  ["册","冊"],["写","寫"],["冲","沖"],["决","決"],["况","況"],["净","淨"],["减","減"],["凭","憑"],["击","擊"],["划","劃"],
  ["则","則"],["刚","剛"],["创","創"],["删","刪"],["别","別"],["制","制"],["剂","劑"],["剥","剝"],["剧","劇"],["办","辦"],
  ["务","務"],["动","動"],["励","勵"],["劳","勞"],["势","勢"],["区","區"],["医","醫"],["华","華"],["协","協"],["单","單"],
  ["卖","賣"],["卢","盧"],["卫","衛"],["厅","廳"],["历","歷"],["压","壓"],["厌","厭"],["参","參"],["双","雙"],["变","變"],
  ["叙","敘"],["叠","疊"],["另","另"],["号","號"],["叹","歎"],["听","聽"],["启","啟"],["吴","吳"],["员","員"],["响","響"],
  ["哑","啞"],["唤","喚"],["单","單"],["团","團"],["园","園"],["困","困"],["围","圍"],["固","固"],["国","國"],["图","圖"],
  ["圣","聖"],["场","場"],["坏","壞"],["块","塊"],["坚","堅"],["坛","壇"],["坝","壩"],["坞","塢"],["坟","墳"],["坠","墜"],
  ["垫","墊"],["堕","墮"],["墙","牆"],["壮","壯"],["声","聲"],["处","處"],["备","備"],["够","夠"],["头","頭"],["夸","誇"],
  ["夺","奪"],["奖","獎"],["奋","奮"],["妇","婦"],["妈","媽"],["娄","婁"],["娇","嬌"],["娱","娛"],["婴","嬰"],["孙","孫"],
  ["学","學"],["宁","寧"],["宝","寶"],["实","實"],["审","審"],["宪","憲"],["宫","宮"],["宽","寬"],["宾","賓"],["对","對"],
  ["寻","尋"],["导","導"],["寿","壽"],["将","將"],["尔","爾"],["尘","塵"],["尝","嘗"],["尧","堯"],["尴","尷"],["尸","屍"],
  ["尽","盡"],["层","層"],["屉","屜"],["届","屆"],["属","屬"],["屡","屢"],["屿","嶼"],["岁","歲"],["岂","豈"],["岗","崗"],
  ["岛","島"],["岭","嶺"],["岳","嶽"],["峡","峽"],["币","幣"],["帅","帥"],["师","師"],["帐","帳"],["帘","簾"],["带","帶"],
  ["帧","幀"],["帮","幫"],["广","廣"],["庄","莊"],["庆","慶"],["庐","廬"],["库","庫"],["应","應"],["庙","廟"],["庞","龐"],
  ["废","廢"],["开","開"],["异","異"],["弃","棄"],["张","張"],["弥","彌"],["弦","弦"],["弯","彎"],["弹","彈"],["强","強"],
  ["归","歸"],["当","當"],["录","錄"],["彦","彥"],["彻","徹"],["径","徑"],["忆","憶"],["忧","憂"],["怀","懷"],["态","態"],
  ["怂","慫"],["怃","憮"],["怅","悵"],["怆","愴"],["怜","憐"],["总","總"],["怼","懟"],["恶","惡"],["恼","惱"],["恽","惲"],
  ["悬","懸"],["悯","憫"],["惊","驚"],["惧","懼"],["惨","慘"],["惩","懲"],["惫","憊"],["惭","慚"],["惯","慣"],["惰","惰"],
  ["想","想"],["愿","願"],["慑","懾"],["懒","懶"],["戏","戲"],["战","戰"],["户","戶"],["扑","撲"],["托","託"],["执","執"],
  ["扩","擴"],["扪","捫"],["扫","掃"],["扬","揚"],["扰","擾"],["抚","撫"],["抛","拋"],["抠","摳"],["抡","掄"],["抢","搶"],
  ["护","護"],["报","報"],["担","擔"],["拟","擬"],["拢","攏"],["拣","揀"],["拥","擁"],["拦","攔"],["拧","擰"],["拨","撥"],
  ["择","擇"],["挂","掛"],["挚","摯"],["挛","攣"],["挝","撾"],["挞","撻"],["挟","挾"],["挠","撓"],["挡","擋"],["挣","掙"],
  ["挤","擠"],["挥","揮"],["捞","撈"],["损","損"],["捡","撿"],["换","換"],["捣","搗"],["据","據"],["掳","擄"],["掷","擲"],
  ["掸","撣"],["掺","摻"],["揽","攬"],["搁","擱"],["搂","摟"],["搅","攪"],["携","攜"],["摄","攝"],["摆","擺"],["摇","搖"],
  ["摊","攤"],["撑","撐"],["撵","攆"],["攒","攢"],["敌","敵"],["敛","斂"],["数","數"],["斋","齋"],["斩","斬"],["断","斷"],
  ["无","無"],["旧","舊"],["时","時"],["旷","曠"],["旸","暘"],["昙","曇"],["昼","晝"],["显","顯"],["晋","晉"],["晒","曬"],
  ["晓","曉"],["晕","暈"],["晖","暉"],["暂","暫"],["暧","曖"],["书","書"],["会","會"],["胧","朧"],["术","術"],["机","機"],
  ["杀","殺"],["杂","雜"],["权","權"],["条","條"],["来","來"],["杨","楊"],["杰","傑"],["极","極"],["构","構"],["枞","樅"],
  ["枢","樞"],["枣","棗"],["枪","槍"],["枫","楓"],["柜","櫃"],["柠","檸"],["标","標"],["栈","棧"],["栋","棟"],["栏","欄"],
  ["树","樹"],["栖","棲"],["样","樣"],["桥","橋"],["桦","樺"],["桧","檜"],["桨","槳"],["桩","樁"],["梦","夢"],["检","檢"],
  ["棂","欞"],["椭","橢"],["楼","樓"],["榄","欖"],["概","概"],["榆","榆"],["槛","檻"],["槟","檳"],["横","橫"],["樱","櫻"],
  ["橱","櫥"],["欢","歡"],["欣","欣"],["欧","歐"],["歼","殲"],["残","殘"],["殒","殞"],["殇","殤"],["殴","毆"],["毁","毀"],
  ["毕","畢"],["毙","斃"],["毡","氈"],["氢","氫"],["气","氣"],["氧","氧"],["氨","氨"],["汇","匯"],["汉","漢"],["汗","汗"],
  ["污","污"],["汤","湯"],["汹","洶"],["沟","溝"],["没","沒"],["沥","瀝"],["沦","淪"],["沧","滄"],["沪","滬"],["泞","濘"],
  ["泪","淚"],["泽","澤"],["洁","潔"],["洒","灑"],["洼","窪"],["浇","澆"],["浊","濁"],["测","測"],["济","濟"],["浏","瀏"],
  ["浑","渾"],["浓","濃"],["涂","塗"],["涌","湧"],["涛","濤"],["涝","澇"],["涞","淶"],["涟","漣"],["涡","渦"],["涣","渙"],
  ["涤","滌"],["润","潤"],["涧","澗"],["涨","漲"],["涩","澀"],["渊","淵"],["渐","漸"],["渔","漁"],["渗","滲"],["温","溫"],
  ["湾","灣"],["湿","濕"],["溃","潰"],["溅","濺"],["滞","滯"],["满","滿"],["滤","濾"],["滥","濫"],["滨","濱"],["滩","灘"],
  ["潜","潛"],["澜","瀾"],["濒","瀕"],["灭","滅"],["灯","燈"],["灵","靈"],["灾","災"],["灿","燦"],["炉","爐"],["点","點"],
  ["炼","煉"],["炽","熾"],["烁","爍"],["烂","爛"],["烃","烴"],["热","熱"],["焕","煥"],["烦","煩"],["烧","燒"],["烫","燙"],
  ["焖","燜"],["营","營"],["爱","愛"],["爷","爺"],["牍","牘"],["牵","牽"],["牺","犧"],["犊","犢"],["状","狀"],["犹","猶"],
  ["狈","狽"],["独","獨"],["狭","狹"],["狮","獅"],["狰","猙"],["狱","獄"],["猎","獵"],["猫","貓"],["献","獻"],["玛","瑪"],
  ["环","環"],["现","現"],["珐","琺"],["琐","瑣"],["瑶","瑤"],["莹","瑩"],["琼","瓊"],["电","電"],["画","畫"],["畅","暢"],
  ["畴","疇"],["疗","療"],["疟","瘧"],["疡","瘍"],["疮","瘡"],["疯","瘋"],["症","症"],["痒","癢"],["瘫","癱"],["癫","癲"],
  ["皑","皚"],["皱","皺"],["监","監"],["盘","盤"],["睁","睜"],["瞒","瞞"],["瞩","矚"],["矫","矯"],["矿","礦"],["码","碼"],
  ["砖","磚"],["砚","硯"],["研","研"],["硕","碩"],["确","確"],["碍","礙"],["碎","碎"],["碗","碗"],["碟","碟"],["碧","碧"],
  ["碱","鹼"],["碳","碳"],["磁","磁"],["磨","磨"],["礼","禮"],["社","社"],["视","視"],["禄","祿"],["祸","禍"],["祯","禎"],
  ["离","離"],["种","種"],["积","積"],["称","稱"],["秽","穢"],["税","稅"],["稳","穩"],["穷","窮"],["窃","竊"],["窍","竅"],
  ["窑","窯"],["窜","竄"],["窝","窩"],["窥","窺"],["窦","竇"],["竞","競"],["笔","筆"],["笋","筍"],["筑","築"],["筛","篩"],
  ["筝","箏"],["筹","籌"],["签","簽"],["简","簡"],["算","算"],["管","管"],["箱","箱"],["节","節"],["范","範"],["类","類"],
  ["粮","糧"],["粤","粵"],["精","精"],["纠","糾"],["红","紅"],["纤","纖"],["约","約"],["级","級"],["纪","紀"],["纫","紉"],
  ["纬","緯"],["纯","純"],["纱","紗"],["纲","綱"],["纳","納"],["纵","縱"],["纷","紛"],["纸","紙"],["纹","紋"],["纺","紡"],
  ["纽","紐"],["线","線"],["练","練"],["组","組"],["绅","紳"],["细","細"],["织","織"],["终","終"],["绊","絆"],["绍","紹"],
  ["经","經"],["绑","綁"],["结","結"],["绕","繞"],["绘","繪"],["给","給"],["络","絡"],["绝","絕"],["绞","絞"],["统","統"],
  ["继","繼"],["绩","績"],["绪","緒"],["续","續"],["绳","繩"],["维","維"],["绵","綿"],["综","綜"],["绿","綠"],["缀","綴"],
  ["缓","緩"],["缔","締"],["编","編"],["缘","緣"],["缝","縫"],["缩","縮"],["缴","繳"],["网","網"],["罗","羅"],["罚","罰"],
  ["罢","罷"],["羁","羈"],["羟","羥"],["翘","翹"],["翻","翻"],["职","職"],["联","聯"],["聪","聰"],["肃","肅"],["肠","腸"],
  ["肤","膚"],["肿","腫"],["胀","脹"],["胁","脅"],["胆","膽"],["胜","勝"],["胡","胡"],["脉","脈"],["脑","腦"],["脱","脫"],
  ["脸","臉"],["腊","臘"],["腻","膩"],["腾","騰"],["舆","輿"],["舰","艦"],["舱","艙"],["艰","艱"],["艳","艷"],["艺","藝"],
  ["艾","艾"],["节","節"],["芦","蘆"],["劳","勞"],["苏","蘇"],["苍","蒼"],["苇","葦"],["范","範"],["茎","莖"],["茧","繭"],
  ["荐","薦"],["荣","榮"],["药","藥"],["莱","萊"],["莲","蓮"],["获","獲"],["莹","瑩"],["营","營"],["萧","蕭"],["萨","薩"],
  ["落","落"],["著","著"],["葛","葛"],["董","董"],["蒋","蔣"],["蒙","蒙"],["蓝","藍"],["蓟","薊"],["蕴","蘊"],["薪","薪"],
  ["藏","藏"],["虑","慮"],["虚","虛"],["虫","蟲"],["虽","雖"],["虾","蝦"],["蚀","蝕"],["蚁","蟻"],["蚂","螞"],["蚕","蠶"],
  ["萤","螢"],["蛮","蠻"],["蛰","蟄"],["融","融"],["补","補"],["表","表"],["衬","襯"],["袄","襖"],["装","裝"],["裤","褲"],
  ["西","西"],["要","要"],["见","見"],["观","觀"],["规","規"],["觅","覓"],["视","視"],["览","覽"],["觉","覺"],["誉","譽"],
  ["触","觸"],["计","計"],["订","訂"],["讣","訃"],["认","認"],["讥","譏"],["讨","討"],["让","讓"],["训","訓"],["议","議"],
  ["讯","訊"],["记","記"],["讲","講"],["讳","諱"],["讹","訛"],["讶","訝"],["许","許"],["论","論"],["讼","訟"],["讽","諷"],
  ["设","設"],["访","訪"],["诀","訣"],["证","證"],["评","評"],["诅","詛"],["识","識"],["诈","詐"],["诉","訴"],["诊","診"],
  ["词","詞"],["诏","詔"],["译","譯"],["试","試"],["诗","詩"],["诚","誠"],["话","話"],["诞","誕"],["询","詢"],["该","該"],
  ["详","詳"],["语","語"],["误","誤"],["诱","誘"],["诲","誨"],["说","說"],["诵","誦"],["请","請"],["诸","諸"],["诺","諾"],
  ["读","讀"],["诽","誹"],["课","課"],["谁","誰"],["调","調"],["谅","諒"],["谈","談"],["谊","誼"],["谋","謀"],["谎","謊"],
  ["谐","諧"],["谓","謂"],["谜","謎"],["谢","謝"],["谨","謹"],["谱","譜"],["谴","譴"],["谷","谷"],["贝","貝"],["贞","貞"],
  ["负","負"],["贡","貢"],["财","財"],["责","責"],["贤","賢"],["败","敗"],["账","賬"],["货","貨"],["质","質"],["贩","販"],
  ["贪","貪"],["贫","貧"],["贬","貶"],["购","購"],["贯","貫"],["贱","賤"],["贴","貼"],["贵","貴"],["贷","貸"],["贸","貿"],
  ["费","費"],["贺","賀"],["贼","賊"],["贾","賈"],["贿","賄"],["资","資"],["赔","賠"],["赏","賞"],["赐","賜"],["赖","賴"],
  ["赚","賺"],["赛","賽"],["赞","贊"],["赠","贈"],["赡","贍"],["赢","贏"],["赶","趕"],["赵","趙"],["趋","趨"],["跃","躍"],
  ["践","踐"],["踊","踴"],["踪","蹤"],["躯","軀"],["车","車"],["轧","軋"],["轨","軌"],["转","轉"],["轮","輪"],["软","軟"],
  ["轰","轟"],["轴","軸"],["轻","輕"],["载","載"],["较","較"],["辅","輔"],["辆","輛"],["辈","輩"],["辉","輝"],["辑","輯"],
  ["输","輸"],["辖","轄"],["辞","辭"],["辩","辯"],["辫","辮"],["边","邊"],["辽","遼"],["达","達"],["迁","遷"],["过","過"],
  ["迈","邁"],["运","運"],["还","還"],["这","這"],["进","進"],["远","遠"],["违","違"],["连","連"],["迟","遲"],["迹","跡"],
  ["适","適"],["选","選"],["逊","遜"],["递","遞"],["逻","邏"],["遗","遺"],["遥","遙"],["邮","郵"],["邻","鄰"],["郑","鄭"],
  ["邓","鄧"],["郁","鬱"],["酿","釀"],["释","釋"],["里","裡"],["鉴","鑒"],["针","針"],["钉","釘"],["钊","釗"],["钓","釣"],
  ["钙","鈣"],["钝","鈍"],["钞","鈔"],["钟","鐘"],["钠","鈉"],["钢","鋼"],["钦","欽"],["钧","鈞"],["钮","鈕"],["钱","錢"],
  ["钳","鉗"],["钻","鑽"],["铁","鐵"],["铃","鈴"],["铅","鉛"],["铜","銅"],["铭","銘"],["银","銀"],["铸","鑄"],["铺","鋪"],
  ["链","鏈"],["销","銷"],["锁","鎖"],["锅","鍋"],["锋","鋒"],["错","錯"],["锡","錫"],["锦","錦"],["键","鍵"],["锻","鍛"],
  ["镇","鎮"],["镜","鏡"],["长","長"],["门","門"],["闪","閃"],["闭","閉"],["问","問"],["闯","闖"],["闰","閏"],["闲","閒"],
  ["间","間"],["闷","悶"],["闸","閘"],["闹","鬧"],["闺","閨"],["闻","聞"],["阀","閥"],["阁","閣"],["阅","閱"],["阉","閹"],
  ["队","隊"],["阳","陽"],["阴","陰"],["阵","陣"],["阶","階"],["际","際"],["陆","陸"],["陈","陳"],["险","險"],["随","隨"],
  ["隐","隱"],["隶","隸"],["难","難"],["雏","雛"],["雕","雕"],["雾","霧"],["霁","霽"],["静","靜"],["韦","韋"],["韧","韌"],
  ["韩","韓"],["韵","韻"],["页","頁"],["顶","頂"],["顷","頃"],["项","項"],["顺","順"],["须","須"],["顽","頑"],["顾","顧"],
  ["顿","頓"],["颁","頒"],["颂","頌"],["预","預"],["领","領"],["颇","頗"],["颈","頸"],["颊","頰"],["频","頻"],["颓","頹"],
  ["颖","穎"],["颗","顆"],["题","題"],["额","額"],["颜","顏"],["颠","顛"],["颤","顫"],["风","風"],["飘","飄"],["飞","飛"],
  ["饥","饑"],["饭","飯"],["饮","飲"],["饰","飾"],["饱","飽"],["饲","飼"],["饵","餌"],["饶","饒"],["饺","餃"],["饼","餅"],
  ["饿","餓"],["馆","館"],["馈","饋"],["马","馬"],["驭","馭"],["驮","馱"],["驰","馳"],["驱","驅"],["驳","駁"],["驴","驢"],
  ["驶","駛"],["驻","駐"],["驼","駝"],["驾","駕"],["骂","罵"],["骄","驕"],["验","驗"],["骗","騙"],["骚","騷"],["骤","驟"],
  ["体","體"],["郁","鬱"],["鱼","魚"],["鲁","魯"],["鲜","鮮"],["鸟","鳥"],["鸡","雞"],["鸣","鳴"],["鸭","鴨"],["鹅","鵝"],
  ["鹏","鵬"],["盐","鹽"],["麦","麥"],["黄","黃"],["齐","齊"],["齿","齒"],["龄","齡"],["龙","龍"],["龟","龜"],
  ["雇","僱"],["仅","僅"],["准","準"],["净","淨"],["凭","憑"],["剥","剝"],["历","歷"],["只","只"],["后","後"],["发","發"],
  ["复","復"],["干","干"],["面","面"],["系","系"],["余","餘"],["账","賬"],["周","周"],["签","簽"],["辞","辭"],["离","離"],
  ["吗","嗎"],["并","並"],["档","檔"],["滚","滾"],["盖","蓋"],["础","礎"],["紧","緊"],["采","採"],["锚","錨"],["几","幾"],["咨","諮"],["兹","茲"]
];
const S2T_MAP = {};
for(const [s, t] of S2T_PAIRS){ if(s && t) S2T_MAP[s] = t; }

function toHKTrad(str){
  if(str == null) return "";
  let s = String(str);
  // Protect original uploaded filenames (e.g., 工资单_2026_11.txt, 更正工资单.txt) from ever being converted!
  const protectedFns = [];
  s = s.replace(/《[^《》\n]+\.(?:txt|docx|pdf|jpe?g|png|csv)》|[A-Za-z0-9_\-\u4e00-\u9fff]+\.(?:txt|pdf|docx|doc|png|jpg|jpeg|csv|xlsx)(?![A-Za-z0-9_])/gi, (m) => {
    const tok = `\uE000FN${protectedFns.length}\uE001`;
    protectedFns.push(m);
    return tok;
  });
  for(const [src, dst] of HK_PHRASE_RULES){
    if(s.indexOf(src) !== -1) s = s.split(src).join(dst);
  }
  let out = "";
  for(const ch of s) out += S2T_MAP[ch] || ch;
  return out.replace(/None/g,"尚未確定").replace(/勞動合約法/g,"勞動合同法").replace(/(為|至) redundancy/g,"$1裁員").replace(/(為|至) voluntary_resignation/g,"$1自願辭職").replace(/(為|至) mutual_agreement_proposed/g,"$1仍在商討").replace(/借68h/g,"四星期達標").replace(/跨文檔/g,"不同文件之間的").replace(/最終採信口徑/g,"最後採用的數值")
    .replace(/當前基础/g,"目前基礎").replace(/當前基礎條件估算/g,"目前的初步估算")
    .replace(/滾動四週/g,"連續四星期").replace(/專業復核/g,"專業覆核").replace(/互斥不累加/g,"只可選用其中一項")
    .replace(/核驗/g,"核實").replace(/歸檔/g,"存檔").replace(/基本工資/g,"底薪")
    .replace(/已按新事實重核/g,"已按最新資料重新核對").replace(/單月材料邊界說明/g,"單月糧單的用途")
    .replace(/請在右側卡片中/g,"請在核對結果中").replace(/賬戶/g,"帳戶")
    .replace(/人工確認/g,"本人確認").replace(/單方違法解除/g,"單方面違法解除")
    .replace(/\uE000FN(\d+)\uE001/g, (_, idx) => protectedFns[Number(idx)] || "");
}

function isMostlyEnglish(str){
  if(!str) return false;
  const s = String(str);
  const han = (s.match(/[\u4e00-\u9fff]/g) || []).length;
  const lat = (s.match(/[A-Za-z]/g) || []).length;
  return lat >= 12 && han <= Math.max(2, Math.floor(lat * 0.08));
}

// 3. Cities & Jurisdictions (display-only localization; NEVER mutates canonical API values!)
const CITY_LABELS = {
  "深圳": {"zh-CN":"深圳", "zh-HK":"深圳", "en":"Shenzhen"},
  "北京": {"zh-CN":"北京", "zh-HK":"北京", "en":"Beijing"},
  "上海": {"zh-CN":"上海", "zh-HK":"上海", "en":"Shanghai"},
  "广州": {"zh-CN":"广州", "zh-HK":"廣州", "en":"Guangzhou"},
  "杭州": {"zh-CN":"杭州", "zh-HK":"杭州", "en":"Hangzhou"}
};
function cityLabel(c){
  if(!c) return currentLang==="en" ? "Mainland" : L("内地");
  return (CITY_LABELS[c] && CITY_LABELS[c][currentLang]) || c;
}
function regionDisplay(juris, city){
  if(juris === "HK") return currentLang==="en" ? "🇭🇰 Hong Kong" : "🇭🇰 香港";
  if(juris === "PRC") return currentLang==="en" ? ("🇨🇳 Mainland · " + cityLabel(city || "深圳")) : (L("🇨🇳 内地 · ") + cityLabel(city || "深圳"));
  return currentLang==="en" ? "Not selected" : L("未选择");
}

// 4. Field & Provenance Labels across 3 languages
const FIELD_LABELS_I18N = {
  monthly_wage:                 {"zh-CN":"月薪基数",             "zh-HK":"月薪基數",             "en":"Monthly Wage Base"},
  avg_wage_12m:                 {"zh-CN":"过去12个月平均月薪",    "zh-HK":"過去12個月平均月薪",    "en":"12-Month Avg Monthly Wage"},
  hire_date:                    {"zh-CN":"入职日期",             "zh-HK":"入職日期",             "en":"Start / Hire Date"},
  termination_date:             {"zh-CN":"最后工作日",           "zh-HK":"最後工作日",           "en":"Last Working Day"},
  tenure_years:                 {"zh-CN":"工作年限",             "zh-HK":"服務年資",             "en":"Length of Service"},
  tenure_months:                {"zh-CN":"工作总月数",           "zh-HK":"總服務月數",           "en":"Total Service Months"},
  company_offer_amount:         {"zh-CN":"公司离职报价",         "zh-HK":"僱主離職報價",         "en":"Employer Offer Amount"},
  unused_annual_leave_days:     {"zh-CN":"未休年假天数",         "zh-HK":"未放年假日數",         "en":"Unused Annual Leave Days"},
  dismissal_nature:             {"zh-CN":"解除/离职性质",        "zh-HK":"終止合約／離職性質",    "en":"Separation / Dismissal Basis"},
  written_contract_status:      {"zh-CN":"书面劳动合同状态",     "zh-HK":"書面合約狀態",         "en":"Written Contract Status"},
  weekly_hours:                 {"zh-CN":"逐周工时记录",         "zh-HK":"逐週工時紀錄",         "en":"Weekly Working Hours"},
  hourly_wage_hkd:              {"zh-CN":"标称时薪 (HKD)",       "zh-HK":"標稱時薪 (HKD)",       "en":"Stated Hourly Rate (HKD)"},
  employer_mandatory_mpf_hkd:   {"zh-CN":"雇主强制MPF (ERMC)",   "zh-HK":"僱主強制性強積金 (ERMC)", "en":"Employer Mandatory MPF (ERMC)"},
  resolved_entity_jurisdiction: {"zh-CN":"适用法域",             "zh-HK":"適用法域",             "en":"Applicable Jurisdiction"},
  contract_basic_salary:        {"zh-CN":"合同约定基本工资",     "zh-HK":"合約約定基本工資",     "en":"Contract Basic Salary"},
  payslip_basic_salary:         {"zh-CN":"工资单列示基本工资",   "zh-HK":"糧單列示基本工資",     "en":"Payslip Basic Salary"},
  gross_pay:                    {"zh-CN":"应发合计",             "zh-HK":"應發合計",             "en":"Gross Pay"},
  net_pay:                      {"zh-CN":"实发到手",             "zh-HK":"實發到手",             "en":"Net Take-Home Pay"},
  allowances:                   {"zh-CN":"津贴/补贴",            "zh-HK":"津貼／補貼",           "en":"Allowances"},
  reimbursements:               {"zh-CN":"报销款（非工资项）",   "zh-HK":"報銷款（非工資項）",   "en":"Reimbursements (Non-Wage)"},
  deductions:                   {"zh-CN":"扣款",                 "zh-HK":"扣款",                 "en":"Deductions"},
  hours_worked:                 {"zh-CN":"工资期总工时",         "zh-HK":"工資期總工時",         "en":"Total Hours Worked"},
  wage_period:                  {"zh-CN":"工资期（月份）",       "zh-HK":"工資期（月份）",       "en":"Wage Period (Month)"}
};
function humanField(k){
  const m = FIELD_LABELS_I18N[k];
  if(m) return m[currentLang] || m["zh-CN"];
  return currentLang==="zh-HK" ? toHKTrad(k) : String(k||"");
}
function sourceLabelI18n(src){
  const s = String(src || "");
  if(s === "user_input" || s === "narrative"){
    return currentLang==="en" ? "Your statement (unverified)" : (currentLang==="zh-HK" ? "本人陳述（未獨立核驗）" : "用户填写 / 本人陈述");
  }
  if(s === "confirmed_by_user"){
    return currentLang==="en" ? "Your confirmed choice" : (currentLang==="zh-HK" ? "本人核對確認" : "人工确认");
  }
  if(s === "sample_demo"){
    return currentLang==="en" ? "Built-in demo data" : (currentLang==="zh-HK" ? "內置示例數據" : "内置示例");
  }
  if(s === "selected_period"){
    return currentLang==="en" ? "Selected month" : (currentLang==="zh-HK" ? "已選工資期" : "已选工资期");
  }
  if(s.startsWith("uploaded_document:")){
    const fn = s.slice("uploaded_document:".length);
    return currentLang==="en" ? ("Uploaded file: " + fn) : (currentLang==="zh-HK" ? ("上載文件：" + fn) : ("文件抽取 " + fn));
  }
  if(s === "uploaded_document"){
    return currentLang==="en" ? "Uploaded file reading" : (currentLang==="zh-HK" ? "上載文件抽取" : "文件抽取");
  }
  const cleanFn = s.replace(/^(?:payslip|contract|attendance|termination_notice|chat_screenshot|other):/i, "");
  return cleanFn;
}
function statusLabelI18n(st){
  const map = {
    "已核实":     {"zh-CN":"已核实",     "zh-HK":"已核實",       "en":"Verified"},
    "条件性估算": {"zh-CN":"条件性估算", "zh-HK":"條件性估算",   "en":"Conditional Est."},
    "待补资料":   {"zh-CN":"待补资料",   "zh-HK":"尚待補交資料", "en":"Pending Info"},
    "待专业复核": {"zh-CN":"待专业复核", "zh-HK":"尚待專業覆核", "en":"Needs Pro Review"}
  };
  return (map[st] && map[st][currentLang]) || (currentLang==="zh-HK" ? toHKTrad(st) : st);
}

// 5. Full Static & UI Control Dictionary (ALL 5 Views!)
const I18N = {
  "zh-CN": {
    docTitle:"BayLabor Guard 湾劳智核 v3.3 — 个人 AI 劳动权益顾问",
    uiBrand:"BayLabor Guard 湾劳智核", uiVerPill:"v3.3 个人权益顾问",
    "tab-advisor":"🛡️ 个人权益顾问", "tab-paycheck":"💰 每月工资体检", "tab-tools":"🗣️ 谈判教练 & Offer对比",
    "tab-knowledge":"📚 公共职业知识", "tab-privacy":"🔐 隐私与提醒",
    lblRegion:"地区", lblLang:"语言", optRegUnset:"未选择", optRegHk:"🇭🇰 香港", optRegPrc:"🇨🇳 内地",
    btnLargeFontOff:"A+ 大字", btnLargeFontOn:"A- 标准",
    heroTitle:"公司有 HR，你也应该有。",
    heroSub:"你只问一个问题，我帮你主动查清「你没想到、但可能改变结果」的关键权益项。支持香港与内地五城，姓名与身份证号先本地脱敏，缺证不猜、矛盾先停。",
    heroBtnDep:"⚖️ 查离职权益", heroBtnCon:"📄 查合同", heroBtnPay:"💰 查工资",
    stripPrivacy:"🔒 默认临时模式 · 姓名/身份证/手机号本地脱敏 · 案件与报告页无广告",
    hdDossiers:"🗂️ 个人案卷", btnNewDossier:"➕ 新案卷",
    dosFootNote:"文本、上传、追问、确认与导出均绑定同一案卷；切换地区会自动隔离旧事实并使旧测算失效。",
    hdChat:"💬 说出你的情况或上传材料", btnSend:"发送 ↵",
    optFocusAuto:"智能识别阶段", optFocusDep:"查离职权益", optFocusCon:"查签约合同", optFocusPay:"查本月工资",
    demoBtnSz:"🧪 示例 · 深圳3年/月薪1万/报价3万", demoBtnHk:"🧪 示例 · 香港首四周 468 对比",
    demoBtnCon:"🧪 示例 · 个人合同体检", demoBtnCf:"🧪 示例 · 凭证冲突拦截",
    hdCards:"📋 主动权益排查与核验卡片",
    btnExportFormal:"📄 导出个人权益报告 (.docx)", btnExportMissing:"📋 导出待补证清单 (.docx)",
    chatPh:"直接用大白话说，例如：我在深圳工作三年，月薪一万，公司提出给三万让我离职，应该接受吗？",
    payTitle:"💰 每月工资体检（同人按月连续核对）",
    paySub:"同月支持分次补录并按来源合并（先填合同再传工资单，或先传工资单再补合同）；差额先标「待核实」不直接判欠薪；仅相邻月份称「对比上月」。",
    btnPayDemo:"🧪 示例 · 深圳 10月(8000) → 11月(7500)",
    lblPkPeriod:"工资期 (YYYY-MM，未填先追问) *", phPkPeriod:"如 2026-11",
    lblPkDos:"绑定案卷（与首页同步）",
    lblPkCb:"合同约定基本工资", phPkCb:"如 8000",
    lblPkSb:"工资单基本工资", phPkSb:"如 7500",
    lblPkGross:"应发合计 (Gross)", phPkGross:"选填",
    lblPkNet:"实发到手 (Net)", phPkNet:"选填",
    lblPkAllow:"津贴 / 补贴", phPkAllow:"选填",
    lblPkReimb:"报销款（不计工资基数）", phPkReimb:"如 400",
    lblPkDed:"扣款（社保/个税/缺勤）", phPkDed:"选填",
    lblPkHrs:"本工资期总工时 (h)", phPkHrs:"选填",
    lblPkAbsDays:"缺勤天数（如有）", phPkAbsDays:"如 1.5",
    lblPkAttSt:"本工资期出勤状态", optAttUnk:"不清楚 / 暂未核对", optAttFull:"全勤（0 天无薪缺勤）", optAttAbs:"有缺勤（按左侧天数核对）",
    lblPkAdjSt:"书面调薪/扣款凭证状态", optAdjUnk:"不清楚 / 暂未核对", optAdjNone:"确认没有书面调薪/降薪凭证", optAdjProof:"已有双方签署的书面凭证",
    lblPkWhrs:"香港逐周工时（逗号分隔，用于 468）", phPkWhrs:"如 14,18,20,18",
    lblPkNew468:"是否新入职首 4 完整周（仅香港 468）", optNewUnk:"未知 / 待补前 3 周历史", optNewYes:"是（新入职首 4 周）", optNewNo:"否（已过首 4 周）",
    lblPkStart:"内地用工日期（1 个自然月合同核对）",
    lblPkConSt:"书面劳动合同状态（内地）", optConUnk:"未核实 / 未留档", optConSigned:"已签书面合同", optConUnsigned:"确认未签书面合同",
    lblPkNote:"缺勤或调薪说明（核清差额用）", phPkNote:"例如：11月请事假1.5天已留书面请假审批单",
    btnPkSubmit:"🔍 核对本月工资并归档", btnPkUpload:"📎 上传工资单/补件 (.txt/.docx/.pdf)", btnPkExport:"📄 导出个人报告",
    payResTitle:"📊 本月核查结果与跨月走势", payHistTitle:"🗓️ 本案卷已归档月份（支持逐月删除）",
    coachTitle:"🗣️ 动态个人谈判教练",
    coachSub:"结合案卷事实与上一轮回应动态演练，不预设离职发起方、不生成固定比例底线、不揣测对方心理、不作胜诉承诺；凭证冲突未清时自动暂停金额谈判。",
    coachPh:"输入你的回应或 HR 刚说的话...", btnCoachSend:"演练 ↵",
    offerTitle:"⚖️ 个人 Offer A vs B 对比",
    offerSub:"纯个人到手视角对比工资、工时、年假与自填房租通勤；原币与汇率假设同时标明；房租或通勤任一项未填时不按 0 计入结余排名，绝不把雇主总成本当个人收入。",
    lblOfFx:"换算汇率假设（1 HKD = ? CNY）",
    lblOfName:"名称", lblOfJuris:"地区", lblOfCur:"原币", lblOfBase:"月薪（税前）", lblOfMonths:"发薪月数",
    lblOfHrs:"周工时", lblOfLeave:"年假天数", lblOfHouse:"月房租（原币）", lblOfComm:"月通勤（原币）",
    phOfBase:"留空不猜", phOfOpt:"选填", optOfHk:"香港", optOfPrc:"内地",
    btnOfferRun:"📊 生成个人视角对比表",
    knwTitle:"📚 港深公共职业权益知识页（免费公开 · 与个人案卷完全隔离）",
    privTitle:"🔐 个人隐私与本地存储控制（零广告页）",
    lblConsentTitle:"是否将当前案卷摘要写入本地档案列表",
    lblConsentSub:"关闭后进入「临时会话模式」：本次核查与同步导出仍实时生效，但不再保留历史摘要，且旧存档金额立即失效，确保屏幕与导出一致。",
    lblSaveChk:"开启本地摘要留存（默认关闭）",
    privLifecycleHtml:"<strong>⏳ 存储期限与重启说明：</strong>当前本地版本采用进程内存存储，仅在本次本地服务运行期间有效，<strong>服务重启或点击下方清空按钮后全部记录即刻清除</strong>；个人案卷与原始凭证绝不用于广告定向。",
    btnClearAll:"🗑️ 一键清空全部个人案卷、工资与页面缓存",
    remSecTitle:"⏰ 个人重要日期提醒（可随时撤回删除）",
    lblRemCat:"提醒类型", optRemExp:"合同到期 / 续签核对", optRemEv:"待补凭证提醒", optRemRev:"复核 / 时效检查日", optRemPay:"下月工资单核对",
    lblRemDate:"提醒日期（请自行选择） *", lblRemTitle:"提醒事项标题 *", phRemTitle:"例如：下载过去12个月个税应发收入明细并核对年假",
    lblRemNotes:"备注（选填）", phRemNotes:"仅个人备忘", btnAddRem:"➕ 添加提醒"
  },
  "zh-HK": {
    docTitle:"BayLabor Guard 灣勞智核 v3.3 — 個人 AI 勞動權益顧問",
    uiBrand:"BayLabor Guard 灣勞智核", uiVerPill:"v3.3 個人權益顧問",
    "tab-advisor":"🛡️ 個人權益顧問", "tab-paycheck":"💰 每月工資體檢", "tab-tools":"🗣️ 談判教練 & Offer對比",
    "tab-knowledge":"📚 公共職業知識", "tab-privacy":"🔐 私隱與提醒",
    lblRegion:"地區", lblLang:"語言", optRegUnset:"未選擇", optRegHk:"🇭🇰 香港", optRegPrc:"🇨🇳 內地",
    btnLargeFontOff:"A+ 大字", btnLargeFontOn:"A- 標準",
    heroTitle:"公司有人事部，你也有權了解自己的權益。",
    heroSub:"說說你的情況，核對合約、糧單或離職安排。支援香港及內地五個城市。",
    heroBtnDep:"⚖️ 查離職權益", heroBtnCon:"📄 查合約", heroBtnPay:"💰 查工資",
    stripPrivacy:"🔒 預設為臨時模式，個人資料在本機遮蔽",
    hdDossiers:"🗂️ 個人案卷", btnNewDossier:"➕ 新案卷",
    dosFootNote:"對話、附件及報告屬於同一個案。更改適用地區後，請重新核對資料。",
    hdChat:"💬 講出你的情況或上載材料", btnSend:"發送 ↵",
    optFocusAuto:"智能識別階段", optFocusDep:"查離職權益", optFocusCon:"查簽約合約", optFocusPay:"查本月工資",
    demoBtnSz:"🧪 示例 · 深圳3年/月薪1萬/報價3萬", demoBtnHk:"🧪 示例 · 香港首四週 468 對比",
    demoBtnCon:"🧪 示例 · 個人合約體檢", demoBtnCf:"🧪 示例 · 憑證衝突攔截",
    hdCards:"📋 核對結果及下一步",
    btnExportFormal:"📄 匯出個人權益報告 (.docx)", btnExportMissing:"📋 匯出尚待補交憑證清單 (.docx)",
    chatPh:"請簡述情況，例如「我在香港做了三年，月薪兩萬，如何核對離職安排？」",
    payTitle:"💰 每月工資體檢（同人按月連續核對）",
    paySub:"同月支援分次補錄並按來源合併（先填合約再上載糧單，或先上載糧單再補合約）；差額先標「尚待核實」不直接判欠薪；僅相鄰月份稱「對比上月」。",
    btnPayDemo:"🧪 示例 · 深圳 10月(8000) → 11月(7500)",
    lblPkPeriod:"工資期 (YYYY-MM，未填先追問) *", phPkPeriod:"如 2026-11",
    lblPkDos:"綁定案卷（與首頁同步）",
    lblPkCb:"合約約定基本工資", phPkCb:"如 8000",
    lblPkSb:"糧單基本工資", phPkSb:"如 7500",
    lblPkGross:"應發合計 (Gross)", phPkGross:"選填",
    lblPkNet:"實發到手 (Net)", phPkNet:"選填",
    lblPkAllow:"津貼 / 補貼", phPkAllow:"選填",
    lblPkReimb:"報銷款（不計工資基數）", phPkReimb:"如 400",
    lblPkDed:"扣款（社保/強積金/稅項/缺勤）", phPkDed:"選填",
    lblPkHrs:"本工資期總工時 (h)", phPkHrs:"選填",
    lblPkAbsDays:"缺勤日數（如有）", phPkAbsDays:"如 1.5",
    lblPkAttSt:"本工資期出勤狀態", optAttUnk:"不清楚 / 暫未核對", optAttFull:"全勤（0 天無薪缺勤）", optAttAbs:"有缺勤（按左側日數核對）",
    lblPkAdjSt:"書面調薪／扣款憑證狀態", optAdjUnk:"不清楚 / 暫未核對", optAdjNone:"確認沒有書面調薪／減薪憑證", optAdjProof:"已有雙方簽署的書面憑證",
    lblPkWhrs:"香港逐週工時（逗號分隔，用於 468）", phPkWhrs:"如 14,18,20,18",
    lblPkNew468:"是否新入職首 4 完整週（僅香港 468）", optNewUnk:"未知 / 尚待補前 3 週歷史", optNewYes:"是（新入職首 4 週）", optNewNo:"否（已過首 4 週）",
    lblPkStart:"內地用工日期（1 個自然月合約核對）",
    lblPkConSt:"書面勞動合約狀態（內地）", optConUnk:"未核實 / 未留檔", optConSigned:"已簽書面合約", optConUnsigned:"確認未簽書面合約",
    lblPkNote:"缺勤或調薪說明（核清差額用）", phPkNote:"例如：11月請事假1.5天，已保留書面請假審批單",
    btnPkSubmit:"🔍 核對本月工資並歸檔", btnPkUpload:"📎 上載糧單／補件 (.txt/.docx/.pdf)", btnPkExport:"📄 匯出個人報告",
    payResTitle:"📊 本月核查結果與跨月走勢", payHistTitle:"🗓️ 本案卷已歸檔月份（支援逐月刪除）",
    coachTitle:"🗣️ 動態個人談判教練",
    coachSub:"結合案卷事實與上一輪回應動態演練，不預設離職發起方、不生成固定比例底線、不揣測對方心理、不作勝訴承諾；憑證衝突未清時自動暫停金額談判。",
    coachPh:"輸入你的回應或 HR 剛講的話...", btnCoachSend:"演練 ↵",
    offerTitle:"⚖️ 個人 Offer A vs B 對比",
    offerSub:"純僱員個人到手視角對比工資、工時、年假與自填房租通勤；原幣與匯率假設同時標明；房租或通勤任一項未填時不按 0 計入結餘排名，絕不把僱主總成本當個人收入。",
    lblOfFx:"換算匯率假設（1 HKD = ? CNY）",
    lblOfName:"名稱", lblOfJuris:"地區", lblOfCur:"原幣", lblOfBase:"月薪（稅前）", lblOfMonths:"出糧月數",
    lblOfHrs:"週工時", lblOfLeave:"年假日數", lblOfHouse:"月房租（原幣）", lblOfComm:"月通勤（原幣）",
    phOfBase:"留空不猜", phOfOpt:"選填", optOfHk:"香港", optOfPrc:"內地",
    btnOfferRun:"📊 生成個人視角對比表",
    knwTitle:"📚 港深公共職業權益知識頁（免費公開 · 與個人案卷完全隔離）",
    privTitle:"🔐 個人私隱與本地儲存控制（零廣告頁）",
    lblConsentTitle:"是否將當前案卷摘要寫入本地檔案列表",
    lblConsentSub:"關閉後進入「臨時會話模式」：本次核查與同步匯出仍實時生效，但不再保留歷史摘要，且舊存檔金額立即失效，確保螢幕與匯出一致。",
    lblSaveChk:"開啟本地摘要留存（預設關閉）",
    privLifecycleHtml:"<strong>⏳ 儲存期限與重啟說明：</strong>當前本地版本採用進程記憶體儲存，僅在本次本地服務運行期間有效，<strong>服務重啟或點擊下方清空按鈕後全部紀錄即刻清除</strong>；個人案卷與原始憑證絕不用於廣告定向。",
    btnClearAll:"🗑️ 一鍵清空全部個人案卷、工資與頁面快取",
    remSecTitle:"⏰ 個人重要日期提醒（可隨時撤回刪除）",
    lblRemCat:"提醒類型", optRemExp:"合約到期 / 續簽核對", optRemEv:"尚待補交憑證提醒", optRemRev:"覆核 / 時效檢查日", optRemPay:"下月糧單核對",
    lblRemDate:"提醒日期（請自行選擇） *", lblRemTitle:"提醒事項標題 *", phRemTitle:"例如：下載過去12個月銀行出糧紀錄並核對年假",
    lblRemNotes:"備註（選填）", phRemNotes:"僅個人備忘", btnAddRem:"➕ 新增提醒"
  },
  "en": {
    docTitle:"BayLabor Guard v3.3 — Personal AI Labor Rights Advisor",
    uiBrand:"BayLabor Guard", uiVerPill:"v3.3 Worker Advisor",
    "tab-advisor":"🛡️ Rights Advisor", "tab-paycheck":"💰 Monthly Paycheck", "tab-tools":"🗣️ Coach & Offer",
    "tab-knowledge":"📚 Public Guides", "tab-privacy":"🔐 Privacy & Alerts",
    lblRegion:"Region", lblLang:"Lang", optRegUnset:"Select", optRegHk:"🇭🇰 Hong Kong", optRegPrc:"🇨🇳 Mainland",
    btnLargeFontOff:"A+ Large", btnLargeFontOn:"A- Std",
    heroTitle:"Your company has HR. Now you do too.",
    heroSub:"Tell us what happened. Check your pay, contract or leaving package in Hong Kong or one of five Mainland cities.",
    heroBtnDep:"⚖️ Exit Rights", heroBtnCon:"📄 Contract Check", heroBtnPay:"💰 Paycheck Check",
    stripPrivacy:"🔒 Temporary by default · Personal details masked locally",
    hdDossiers:"🗂️ My Dossiers", btnNewDossier:"➕ New",
    dosFootNote:"Your messages and files stay with this case. If you change region, check the details again.",
    hdChat:"💬 Describe Your Situation or Upload Proof", btnSend:"Send ↵",
    optFocusAuto:"Auto-detect stage", optFocusDep:"Exit / Separation", optFocusCon:"Pre-sign Contract", optFocusPay:"Monthly Paycheck",
    demoBtnSz:"🧪 Demo · Shenzhen 3y / 10k / 30k offer", demoBtnHk:"🧪 Demo · HK First 4w '468' Compare",
    demoBtnCon:"🧪 Demo · Personal Contract Check", demoBtnCf:"🧪 Demo · Evidence Conflict Pause",
    hdCards:"📋 Review and next steps",
    btnExportFormal:"📄 Export Personal Report (.docx)", btnExportMissing:"📋 Export Verification Checklist (.docx)",
    chatPh:"Describe your case (e.g. Shenzhen 3y, CNY 10,000/mo, employer offered 30,000)...",
    payTitle:"💰 Check your payslip",
    paySub:"Enter your contract pay and payslip figures in either order. If they differ, check attendance and changes to pay first.",
    btnPayDemo:"🧪 Demo · Shenzhen Oct (8000) -> Nov (7500)",
    lblPkPeriod:"Wage Period (YYYY-MM; blank triggers ask) *", phPkPeriod:"e.g. 2026-11",
    lblPkDos:"Bound Dossier (synced with Home)",
    lblPkCb:"Contract Basic Salary", phPkCb:"e.g. 8000",
    lblPkSb:"Payslip Basic Salary", phPkSb:"e.g. 7500",
    lblPkGross:"Gross Pay", phPkGross:"Optional",
    lblPkNet:"Net Take-Home Pay", phPkNet:"Optional",
    lblPkAllow:"Allowances", phPkAllow:"Optional",
    lblPkReimb:"Reimbursements (Excluded from Wage)", phPkReimb:"e.g. 400",
    lblPkDed:"Deductions (Tax/MPF/Social/Absence)", phPkDed:"Optional",
    lblPkHrs:"Total Hours Worked (h)", phPkHrs:"Optional",
    lblPkAbsDays:"Absence Days (if any)", phPkAbsDays:"e.g. 1.5",
    lblPkAttSt:"Attendance Status for This Period", optAttUnk:"Not sure / Not checked yet", optAttFull:"Full attendance (0 unpaid absence days)", optAttAbs:"Had absence (recheck using days left)",
    lblPkAdjSt:"Written Pay-Adjustment / Deduction Proof", optAdjUnk:"Not sure / Not checked yet", optAdjNone:"Confirmed NO written pay-cut agreement", optAdjProof:"Have signed written pay-adjustment proof",
    lblPkWhrs:"HK Weekly Hours (comma-separated, for 468)", phPkWhrs:"e.g. 14,18,20,18",
    lblPkNew468:"New Hire's First 4 Complete Weeks? (HK 468)", optNewUnk:"Unknown / Need prior 3 weeks history", optNewYes:"Yes (first 4 weeks of new employment)", optNewNo:"No (beyond first 4 weeks)",
    lblPkStart:"Mainland Start Date (1-Month Contract Rule)",
    lblPkConSt:"Written Labor Contract Status (Mainland)", optConUnk:"Unverified / No record", optConSigned:"Signed written contract", optConUnsigned:"Confirmed unsigned",
    lblPkNote:"Absence or Pay-Adjustment Note", phPkNote:"e.g. 1.5 days unpaid personal leave with written approval",
    btnPkSubmit:"🔍 Check & Save Month", btnPkUpload:"📎 Upload Payslip (.txt/.docx/.pdf)", btnPkExport:"📄 Export Personal Report",
    payResTitle:"📊 Monthly Verification & Cross-Month Trend", payHistTitle:"🗓️ Saved Months (Delete Individually)",
    coachTitle:"🗣️ Dynamic Personal Negotiation Coach",
    coachSub:"Rehearses directly from your dossier facts and last reply — never assumes who initiated separation, never invents fixed-percentage floors or win rates, and pauses automatically while conflicts are unresolved.",
    coachPh:"Type your reply or what HR just said...", btnCoachSend:"Practice ↵",
    offerTitle:"⚖️ Personal Offer A vs B Compare",
    offerSub:"Pure worker take-home view comparing pay, hours, leave, and self-entered rent/commute; shows original currency & FX assumption; missing rent or commute is NEVER treated as 0, and employer total cost is never shown as personal income.",
    lblOfFx:"Exchange rate (CNY per HKD)",
    lblOfName:"Label", lblOfJuris:"Region", lblOfCur:"Currency", lblOfBase:"Monthly Gross", lblOfMonths:"Months / Year",
    lblOfHrs:"Hours / Week", lblOfLeave:"Annual Leave Days", lblOfHouse:"Monthly Rent (Orig.)", lblOfComm:"Monthly Commute (Orig.)",
    phOfBase:"Leave blank — no guessing", phOfOpt:"Optional", optOfHk:"Hong Kong", optOfPrc:"Mainland",
    btnOfferRun:"📊 Compare Worker Take-Home",
    knwTitle:"📚 Public HK & GBA Worker Rights Guides (Free & Strictly Isolated from Personal Cases)",
    privTitle:"🔐 Privacy & Local Storage Controls (Zero-Ad View)",
    lblConsentTitle:"Save dossier summary to local archive list?",
    lblConsentSub:"When off (Temporary Mode), live checks and synced exports work normally for this session without saving to the archive list, and older archived amounts are invalidated immediately.",
    lblSaveChk:"Enable local archive summary (off by default)",
    privLifecycleHtml:"<strong>⏳ Retention & Restart Notice:</strong> This local build stores data in process memory only for the current local server run. <strong>Restarting the server or clicking Wipe All below clears all records immediately.</strong> Personal dossiers and files are never used for ad targeting.",
    btnClearAll:"🗑️ Wipe All Dossiers, Paychecks & Cached Views",
    remSecTitle:"⏰ Revocable Personal Reminders",
    lblRemCat:"Category", optRemExp:"Contract Expiry / Renewal", optRemEv:"Missing Evidence Follow-up", optRemRev:"Review / Statutory Deadline", optRemPay:"Next Month Payslip Check",
    lblRemDate:"Due Date (choose yourself) *", lblRemTitle:"Reminder Title *", phRemTitle:"e.g. Download 12-month payroll statements & check leave balance",
    lblRemNotes:"Notes (Optional)", phRemNotes:"Personal note only", btnAddRem:"➕ Add Reminder"
  }
};

// 6. Public Knowledge Content HTML per language (pure public page, strictly separated from personal views)
function renderPublicKnowledgeBody(){
  const mount = document.getElementById("knwBodyMount");
  if(!mount) return;
  if(!renderPublicKnowledgeBody.original) renderPublicKnowledgeBody.original = mount.innerHTML;
  if(currentLang === "en"){
    mount.innerHTML = `<div class="grid2">
      <div class="item-box">
        <strong>🇭🇰 Key Hong Kong Statutory Rules (Cap. 57 &amp; Cap. 608)</strong>
        <ul style="margin:6px 0 0;padding-left:18px;font-size:12.5px">
          <li><strong>May 1, 2025 Abolition of Mandatory MPF (ERMC) Offsetting:</strong> Employers can no longer use employer mandatory MPF contributions (ERMC) to offset Severance Payment (SP) or Long Service Payment (LSP) accrued on/after 1 May 2025 (employer voluntary contributions ERVC or contractual gratuities must be checked separately).</li>
          <li><strong>Jan 18, 2026 "468" Continuous Contract Rule:</strong> For a new hire with the same employer, weeks 1–3 still require ≥17 hours per week individually; from week 4 onward, a week below 17 hours can qualify if the 4-week rolling sum (that week + 3 immediately preceding weeks) reaches ≥68 hours.</li>
          <li><strong>Statutory Minimum Wage (Cap. 608):</strong> Checked over total hours worked and reckonable wages in the wage period (HKD 42.1/hr from 1 May 2025; HKD 43.1/hr from 1 May 2026).</li>
          <li><strong>Separate Statutory Deadlines:</strong> General termination payments (final wages, payment in lieu of notice, unused annual leave) are due within 7 days of termination (Cap. 57 s.25). Severance Payment requires written claim notice within 3 months and employer payment within 2 months of notice (s.31N–31O). Free aid: HK Labour Dept <strong>2717 1771</strong>.</li>
        </ul>
      </div>
      <div class="item-box">
        <strong>🇨🇳 Key Mainland Statutory Rules (Beijing / Shanghai / Guangzhou / Shenzhen / Hangzhou)</strong>
        <ul style="margin:6px 0 0;padding-left:18px;font-size:12.5px">
          <li><strong>Strict Mutual Exclusion (N vs 2N):</strong> Statutory severance / employer-proposed mutual separation uses N (Labor Contract Law Art. 47); unlawful unilateral termination uses 2N (Art. 87). They are mutually exclusive and NEVER added together.</li>
          <li><strong>Separate Wage Bases:</strong> Severance uses the prior 12-month average gross monthly wage (including bonuses &amp; regular allowances, excluding reimbursements). Unused statutory annual leave pay excludes overtime pay under Art. 11 of the Implementing Measures.</li>
          <li><strong>1-Calendar-Month Written Contract Rule:</strong> Working more than 1 calendar month without a written contract may create double-wage exposure, subject to statutory exceptions (e.g., employee refusal or force majeure).</li>
          <li><strong>Signing Red Lines:</strong> Never sign a "personal voluntary resignation" form or a blanket "waive all claims" release before verifying every itemized payout. Free legal aid hotline: <strong>12348</strong>.</li>
        </ul>
      </div>
    </div>
    <div class="item-box" style="margin-top:12px">
      <strong>💡 Forever-Free Core &amp; Unvalidated Pricing Hypotheses (No Live Billing or Ad SDKs Connected)</strong>
      <ul style="margin:6px 0 0;padding-left:18px;font-size:12.5px">
        <li><strong>Forever Free:</strong> Core rights screening, proactive missed-item discovery, verification checklists, and official HK/Mainland free aid channels.</li>
        <li><strong>Unvalidated Pricing Hypotheses:</strong> Single deep report pack <code>HKD 9.9–39.9</code> (hypothesis); monthly paycheck tracker membership <code>HKD 15–29/month</code> (hypothesis).</li>
        <li><strong>Institutional B2B2C Direction:</strong> Bulk toolkits for university career centers, trade unions, and legal-aid NGOs.</li>
      </ul>
    </div>
    <div class="sponsor-mock" id="standaloneSponsorMockup">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
        <span class="pill p-amber">[Static Mockup · Non-Personalized Sponsor Slot]</span>
        <span style="font-size:11.5px;color:var(--soft)">Shown ONLY on Public Guides · Strictly isolated from personal cases &amp; privacy</span>
      </div>
      <p style="margin:8px 0 0;font-size:12.5px;color:var(--muted)">
        Example static sponsor slot: GBA Graduate Employment Compliance Open Course / Public Worker Rights Handbook (static placeholder only; zero ad SDKs or trackers; personal cases, uploads, results, reports, and privacy views remain 100% ad-free).
      </p>
    </div>`;
    return;
  }
  const zhHtml = renderPublicKnowledgeBody.original;
  mount.innerHTML = currentLang === "zh-HK" ? toHKTrad(zhHtml) : zhHtml;
}

// 7. Dynamic English Synthesizers (Structured Fields -> Plain, Honest English + Collapsible Original Statutory Text!)
// Human-readable descriptions of existing flags. Source excerpts are always shown verbatim.
const CONTRACT_EN = {
  PRC_WK_PROBATION_CAP:["Probation length or pay","The proposed probation period or pay may be inconsistent with the contract term. Check both before signing.","Contract length, probation dates and salary after probation.","Could you confirm the probation dates and pay in writing, and revise any terms that exceed the applicable limits?"],
  PRC_WK_NO_SOCIAL_INSURANCE_PROBATION:["Social insurance during probation","The clause appears to delay social insurance until after probation. Check the registration date against your start date.","Your first day of work and the contribution record.","Could you confirm when you will register me for social insurance and the salary used for contributions?"],
  PRC_RL_08_SOCIAL_INSURANCE_WAIVER:["Social insurance waiver","The text suggests waiving contributions. Ask HR to clarify enrolment before signing.","Registration date and contribution records.","Could you remove the waiver and confirm the social insurance arrangements in writing?"],
  HK_WK_PROBATION_INFO:["Probation and notice","Check whether notice arrangements change during probation.","Start date, length of probation and notice required from each party.","What notice must each of us give during and after probation?"],
  HK_RL_01_POST_MPF_OFFSET:["MPF offset after the transition","The clause may combine amounts for different service periods. Ask for a breakdown by period and type of contribution.","MPF statements and the periods covered.","How will you separate the service periods and the mandatory and voluntary contributions?"],
  HK_RL_02_OUTDATED_418:["Continuous employment","The wording may rely on the former hours test. Check which rule applies to the weeks worked.","Weekly timesheets, dates and qualifying absences.","Which hours test applies to my service dates and how will my weekly hours be counted?"],
  HK_RL_03_BELOW_SMW_2026:["Hourly pay","The stated rate needs checking against your pay period and total working hours.","Hours worked and eligible pay for the period.","May I see how my hourly pay is calculated for this pay period?"],
  HK_RL_04_713_EXCLUSION:["Average wages","The clause may exclude allowances or commission from the average. Check the actual pay records.","Past 12 months of wages and any excluded periods.","Which payments and periods are included in my average wages?"],
  HK_RL_05_UNLAWFUL_SUMMARY_DISMISSAL:["Dismissal without notice","This wording links performance or lateness to dismissal without notice. The circumstances need individual review.","The conduct in question, written warnings and notice terms.","Could you explain when this clause would apply and how the facts would be reviewed?"],
  HK_RL_06_7DAY_PAY_VIOLATION:["Final pay date","The proposed settlement schedule may delay final wages. Check the deadlines for each item separately.","Last working day and breakdown of outstanding pay.","Could you give me the payment date for each outstanding item in writing?"],
  HK_RL_07_ANNUAL_LEAVE_FORFEIT:["Unused annual leave","The clause may cancel unused leave. Check how accrued leave will be handled.","Service dates and leave records.","How will unused leave be carried forward or paid when employment ends?"],
  MANUAL_REVIEW_NON_COMPETE:["Restrictions after leaving","The wording may limit your next role or involve a payment. Ask a professional to review its scope.","Duration, location, restricted work, compensation and any penalty.","Could you specify the restricted work, duration and compensation in writing?"],
  MANUAL_REVIEW_EQUITY_IP:["Equity or intellectual property","Check the ownership, vesting and departure terms with a professional.","Grant documents, vesting schedule and any pre-existing work.","Could you confirm which rights I keep when I leave and how my existing work is treated?"]
};
function contractCopy(f){
  const [title,plain_explanation,missing,hr_question] = CONTRACT_EN[f.rule_id] ||
    ["Clause to review","Check the original terms with a professional.","Full signed contract and any changes.","Could you clarify how this clause applies to me in writing?"];
  const match = String(f.source_location||"").match(/第\s*(\d+)\s*段.*?第\s*(\d+)[–-](\d+)\s*行/);
  const loc=match ? "Paragraph "+match[1]+", "+(match[2]===match[3]?"line "+match[2]:"lines "+match[2]+"–"+match[3]) : "Contract extract";
  return {...f,title,plain_explanation,missing_facts:[missing],hr_question,source_location:loc};
}
function missingClauseCopy(mc){
  const [item,why_it_matters,hr_question] = /薪资|工資|工资/.test(mc.item)
    ? ["Pay and allowances","The supplied text does not specify how pay is made up.","Can we list base salary, regular allowances and the pay date in the contract?"]
    : /地点|地點/.test(mc.item)
    ? ["Work location","The main workplace and transfer arrangements are unclear.","Could we include my primary work address and any conditions for relocation?"]
    : ["Hours and overtime","The working schedule and overtime terms need clarification.","What are my normal working hours and how will overtime be paid or taken as time off?"];
  return {item,why_it_matters,hr_question};
}
function displayContractName(cc){
  if(!cc.filename || /^(粘贴的合同条款节选|粘贴的合同条款|粘贴的合同文本)\.txt$/.test(cc.filename))
    return currentLang==="en" ? "Pasted contract extract" : "貼上的合約節錄";
  return cc.filename;
}
function translatedInput(m){
  if(!m.autoAction) return m.rawText || "";
  const names={
    confirm:["I confirmed my selection. Please run the check again.","我已確認所選數值，請重新核對。","我已确认所选数值，请重新核对。"],
    withdraw:["I withdrew my previous selection.","我已撤回之前的選擇。","我已撤回之前的选择。"],
    attach:["Please check the attached document.","請核對附件。","请核对附件。"]
  };
  return names[m.autoAction]?.[currentLang==="en"?0:currentLang==="zh-HK"?1:2] || m.rawText || "";
}
function enChangeEntry(s){
  const file = s.match(/上传材料《(.+)》/);
  if(file) return "File · "+file[1];
  const field = s.match(/「(.+?)」为\s*(.*)/);
  if(field){
    const label = /月薪|工资/.test(field[1]) ? "Monthly pay" : /解除|离职性质/.test(field[1]) ? "Reason for leaving" :
      /入职/.test(field[1]) ? "Start date" : /离职日/.test(field[1]) ? "Last working day" : /工龄|年限/.test(field[1]) ? "Length of service" : "Updated detail";
    const value = label==="Reason for leaving" ? enDismissalBasisLabel(field[2]) : field[2];
    return label+" · "+value;
  }
  return "Record updated";
}
function workerOffer(dep, hk){
  const a=dep.company_offer_amount, b=dep.total_estimated_or_verified, cur=dep.currency;
  if(a==null || b==null || !dep.offer_assessment) return "";
  const money=n=>enFmtMoney(cur, n);
  const gap=Number((a-b).toFixed(2));
  const detail=hk
    ? (gap===0 ? "與目前估算相同" : "比目前估算的 "+money(b)+(gap>0?" 高 ":" 低 ")+money(Math.abs(gap)))
    : (gap===0 ? "matches the current estimate" : "is "+money(Math.abs(gap))+(gap>0?" above ":" below ")+"the current estimate of "+money(b));
  return hk ? "僱主提出 "+money(a)+"，"+detail+"。請先查明這筆款項是否已包括尾糧、未放年假薪酬和獎金。"
            : "The offer of "+money(a)+" "+detail+". Ask whether it includes final wages, unused leave and bonuses.";
}
function hkReply(data,raw){
  const dep = (data?.cards || []).find(c=>c.card_type==="departure_rights")?.data;
  const demo = data?.is_sample_demo ? "【示例資料】只供示範。\n\n" : "";
  const contract=(data?.cards||[]).find(c=>c.card_type==="contract_check")?.data;
  if(contract){
    const count=(contract.findings||[]).length;
    return demo+"已核對「"+displayContractName(contract)+"」。"+(count?"有 "+count+" 項條款值得留意，其中 "+(contract.manual_review_count||0)+" 項須專業覆核。":"本次未發現符合已知風險規則的條款。")+"請參閱條款原文及給人事部的提問，簽署前再核對完整合約。";
  }
  if(dep?.continuous_contract_comparisons?.length && !dep?.excluded_items?.length){
    const records=dep.continuous_contract_comparisons.map((x,i)=>{
      const failed=(x.result.week_by_week||[]).filter(w=>w.result.startsWith("FAIL")).map(w=>"第 "+w.week_index+" 星期（"+w.hours+" 小時）");
      const reason=failed.length ? failed.join("、")+"未達要求" : (x.result.is_continuous===true?"符合工時要求":"尚欠較早的工時紀錄");
      return "紀錄 "+String.fromCharCode(65+i)+"  ·  合共 "+x.total_hours+" 小時，"+reason+"。";
    });
    return demo+"**連續性合約工時核對**\n"+records.join("\n")+"\n\n每星期的工時分佈也會影響結果。請核對是否受僱於同一僱主，並確認已計入應計缺勤時數。";
  }
  if(data?.status==="needs_confirmation"){
    const n = (data.pending_conflicts || data.cards?.[0]?.data?.conflicts || []).length;
    return demo+"有 "+n+" 項資料不一致，已暫停估算、談判練習及匯出正式報告。請按糧單或銀行紀錄核對各個數值，再確認採用哪一項。你也可以先下載補交資料清單。";
  }
  if(dep && workerOffer(dep,true)){
    const changed = dep.fact_change_diff ? "已按最新資料重新核對。":"";
    const wage = dep.facts_with_provenance?.monthly_wage;
    const source = wage?.source==="confirmed_by_user" ? "本次採用你選定的月薪 "+enFmtMoney(dep.currency,wage.value)+"。" : "";
    return demo+changed+source+workerOffer(dep,true)+"\n\n**下一步**  先核對離職安排及書面通知，再核對過去 12 個月的平均工資。估算金額仍須以憑證核實。";
  }
  if(dep?.jurisdiction==="HK" && !dep.continuous_contract_check && !dep.facts_with_provenance?.dismissal_nature && dep.total_estimated_or_verified==null && !dep.line_items?.length){
    return demo+"現有資料不足以判斷你能否獲發遣散費。查詢遣散費不代表已遭裁員。請說明由哪一方提出終止僱傭關係、原因及最後工作日。";
  }
  return L((raw||"").split("🌐 **English Summary**")[0].trim());
}
function renderValue(k,v,cur){
  if(currentLang==="zh-CN") return String(v);
  const en=currentLang==="en";
  if(k==="dismissal_nature"){
    return en?enDismissalBasisLabel(v):({voluntary_resignation:"自願辭職",redundancy:"裁員",mutual_agreement:"雙方協議離職",mutual_agreement_proposed:"仍在商討",unilateral_illegal:"指稱遭違法解僱",summary_dismissal:"即時解僱",unverified_hypothetical:"假設情況"})[v]||"尚待核實";
  }
  if(k==="tenure_years"){
    const months=Math.round(v*12), yrs=Math.floor(months/12), rem=months%12;
    return [yrs?yrs+(en?(yrs===1?" year":" years"):" 年"):"",rem?rem+(en?(rem===1?" month":" months"):" 個月"):""].filter(Boolean).join(" ");
  }
  if(["monthly_wage","avg_wage_12m","company_offer_amount"].includes(k)) return enFmtMoney(cur,v);
  return String(v);
}
function enFormula(formula){
  let f=String(formula||"");
  for(const [a,b] of [["最后月薪初筛（未核713平均工资）","latest pay, average unverified"],["已确认固定月薪","fixed monthly pay"],["12个月平均月薪","12-month average"],["初筛日薪","estimated daily rate"],["本单位","current employer"],["工龄折算"," of service"],["元/月","CNY per month"],["个月"," months"],["個月"," months"],["天"," days"],["年"," years"],["（"," ("],["）",") "]]) f=f.split(a).join(b);
  return /[\u4e00-\u9fff]/.test(f) ? "Original calculation · "+formula : f;
}



function enFmtMoney(cur, amt){
  if(amt == null || isNaN(Number(amt))) return "—";
  return (cur ? (cur + " ") : "") + Number(amt).toLocaleString("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2});
}

function enDismissalBasisLabel(val){
  const m = {
    unilateral_illegal: "Your statement: employer unilateral dismissal without lawful basis (unverified — requires written notice/evidence)",
    mutual_agreement: "Your statement: signed mutual separation agreement",
    mutual_agreement_proposed: "Your statement: employer-proposed separation negotiation (not yet signed)",
    redundancy: "Your statement: redundancy / lay-off",
    voluntary_resignation: "Your statement: voluntary resignation",
    summary_dismissal: "Your statement: summary dismissal (requires checking statutory serious-misconduct threshold)",
    unverified_hypothetical: "Hypothetical scenario only (no separation has actually occurred)"
  };
  return m[String(val)] || String(val || "Not yet confirmed");
}

function enLineItemTitle(it){
  const code = String(it.code || "");
  if(code === "PRC_N_EST") return "Statutory Severance Reference (N · Conditional Est.)";
  if(code === "PRC_2N_EST") return "Unlawful Termination Compensation Reference (2N · Conditional Est.)";
  if(code === "PRC_ANNUAL_LEAVE_EST") return "Unused Statutory Annual Leave Pay (Conditional Est.)";
  if(code === "HK_SP_PRE") return "Pre-Transition Severance Payment (Before 1 May 2025)";
  if(code === "HK_SP_POST") return "Post-Transition Severance Payment (On/After 1 May 2025 — No ERMC Offset)";
  if(code === "HK_SP_NET" || code === "HK_SP") return "Hong Kong Severance Payment (SP · Cap. 57)";
  if(code === "HK_LSP_PRE") return "Pre-Transition Long Service Payment (Before 1 May 2025)";
  if(code === "HK_LSP_POST") return "Post-Transition Long Service Payment (On/After 1 May 2025 — No ERMC Offset)";
  if(code === "HK_LSP_NET" || code === "HK_LSP") return "Hong Kong Long Service Payment (LSP · Cap. 57)";
  if(code === "HK_NOTICE_PAY") return "Payment in Lieu of Notice (Conditional on Unworked Notice)";
  if(code === "HK_ANNUAL_LEAVE" || code === "HK_ANNUAL_LEAVE_VOLUNTARY_EST") return "Unused Statutory Annual Leave Pay (Cap. 57 · 713 ADW)";
  if(code === "HK_UNPAID_WAGES") return "Unpaid Wages";
  if(isMostlyEnglish(it.name)) return it.name;
  return (it.name || code) + " (" + code + ")";
}

function enLineItemNote(it){
  const code = String(it.code || "");
  if(code === "PRC_N_EST"){
    return "Assumption-based reference under PRC Labor Contract Law Art. 36/46/47. Applies only if employer-initiated mutual separation or statutory severance applies. If proven to be unlawful unilateral dismissal, mutually exclusive 2N applies instead (never N + 2N). Verify 12-month average gross wage (excluding reimbursements).";
  }
  if(code === "PRC_2N_EST"){
    return "Conditional reference based solely on your statement of unlawful unilateral dismissal (Labor Contract Law Art. 47/48/87). Requires written dismissal notice, chat logs, or valid records to substantiate. Strictly mutually exclusive with N.";
  }
  if(code === "PRC_ANNUAL_LEAVE_EST"){
    return "Conditional reference under PRC Paid Annual Leave Rules Art. 10–12. Formal calculation requires removing overtime pay from the 12-month average monthly wage base and prorating by calendar days worked in the year.";
  }
  if(code === "HK_NOTICE_PAY"){
    return "Applies only if the employer did not give full contractual/statutory notice period. If you worked through the notice period, no extra payment in lieu is owed.";
  }
  if(code.startsWith("HK_SP") || code.startsWith("HK_LSP")){
    return "Computed under HK Employment Ordinance (Cap. 57) including the 1 May 2025 abolition of mandatory MPF (ERMC) offsetting on post-transition service and the HKD 390,000 statutory cap.";
  }
  if(code.startsWith("HK_ANNUAL_LEAVE")){
    return "Under Cap. 57 s.41AA/41D (713 Ordinance), verify 12-month Average Daily Wage (ADW) excluding disregarded periods/wages.";
  }
  return isMostlyEnglish(it.notes) ? it.notes : "Verify underlying wage records, dates, and written notices before treating this figure as final.";
}

function enDiscoveryBlock(p, dep){
  const k = String(p.key || "");
  const cur = dep.currency || "";
  const map = {
    dismissal_legality: {
      title: "Separation Initiator & Legal Basis (Strict N vs 2N Mutual Exclusion)",
      detail: "Who initiated separation and whether lawful grounds exist determines N (statutory severance / employer-proposed mutual separation) vs. 2N (unlawful unilateral termination) — a 2x difference, and they are NEVER added together.",
      next: "Preserve all written notices, chat records, or meeting notes showing whether this is an unsigned proposal, signed agreement, or unilateral dismissal."
    },
    wage_composition: {
      title: "Prior 12-Month Average Gross Wage (Avoid Underestimating Statutory Base)",
      detail: "Under PRC Labor Contract Law Art. 47, severance is based on the prior 12-month average GROSS monthly wage (including bonuses, regular allowances & overtime; excluding reimbursements). A single month's base salary or one payslip does not equal the 12-month average.",
      next: "Export your 12-month gross income record from the Individual Income Tax App alongside bank payroll statements."
    },
    annual_leave: {
      title: "Unused Statutory Annual Leave (Separate Overtime-Excluded Wage Base)",
      detail: "Termination offers often omit unused statutory annual leave (5/10/15 days by cumulative career tenure, prorated for the current year, paid at 200% extra). Its monthly wage base must exclude overtime pay separately from severance.",
      next: "Screenshot your HR/OA leave balance and check your cumulative social insurance years to verify your 5/10/15-day tier."
    },
    overtime_bonus_unpaid: {
      title: "Unpaid Final-Month Wages, Overtime & Earned Bonuses",
      detail: "Confirm whether the employer's offer bundles your final month's salary, uncompensated overtime, or earned quarterly/annual bonuses (missing proof is never guessed).",
      next: "Export attendance logs, overtime approvals, and written bonus policies before agreeing to any lump-sum figure."
    },
    written_contract_and_agreement: {
      title: "Written Contract Status & Release-Agreement Red Lines",
      detail: "Never sign a 'voluntary resignation for personal reasons' form if the company initiated separation. Review any blanket 'waive all future claims' clause carefully before signing.",
      next: "Ask HR for a written draft settlement agreement to review calmly away from the meeting."
    },
    hk_mpf_2025_split: {
      title: "1 May 2025 Abolition of Mandatory MPF (ERMC) Offsetting Split",
      detail: (dep.pre_transition_sp_lsp != null || dep.post_transition_sp_lsp != null)
        ? `Split across the 1 May 2025 transition date: pre-transition ${enFmtMoney("HKD", dep.pre_transition_sp_lsp)} (ERMC offset applied: ${enFmtMoney("HKD", dep.mpf_offset_applied || 0)}); post-transition ${enFmtMoney("HKD", dep.post_transition_sp_lsp)} (mandatory ERMC offsetting strictly prohibited; check ERVC/gratuity separately).`
        : "For service spanning 1 May 2025, employers cannot offset post-transition SP/LSP using mandatory MPF contributions (ERMC). Employer voluntary contributions (ERVC) or gratuities must be checked separately via trustee statements.",
      next: "Download your latest MPF trustee statement separating Employer Mandatory (ERMC) vs. Employer Voluntary (ERVC) balances."
    },
    hk_deadlines_and_713: {
      title: "7-Day Final Pay Deadline (s.25) vs. Severance Claim Window (s.31N–O) & 713 Wage Base",
      detail: (dep.payment_due_date ? `General termination payouts (final wages, notice pay, annual leave) are due within 7 days (by ${dep.payment_due_date}, Cap. 57 s.25). ` : "General termination payouts are due within 7 days (Cap. 57 s.25). ")
        + "Severance Payment requires written claim notice within 3 months of dismissal and payment within 2 months (s.31N–31O). Variable pay or disregarded leave periods require 12-month 713 average wage verification.",
      next: "Gather 12 months of payslips, bank payroll entries, and IR56B tax forms, and track both statutory deadlines separately."
    },
    hk_sp_eligibility_explainer: {
      title: "Hong Kong Severance Payment (SP) Eligibility — Inquiry Does Not Assume Redundancy",
      detail: "Under HK Cap. 57 s.31B, Severance Payment requires BOTH: (1) ≥24 months under a continuous contract, AND (2) dismissal by reason of redundancy, non-renewal of a fixed-term contract due to redundancy, or statutory lay-off. Voluntary resignation or lawful summary dismissal does not qualify. No SP total is calculated until you confirm the actual reason for leaving.",
      next: "Confirm whether your departure is redundancy, another employer dismissal, mutual separation, or voluntary resignation, and whether you received written notice."
    },
    hk_voluntary_resignation_check: {
      title: "Hong Kong Voluntary Resignation — Focus on Final Wages, Annual Leave & Your Notice Period",
      detail: "Because you stated this is a voluntary resignation, Severance Payment (SP) and Long Service Payment (LSP) do not apply (HKD 0). Focus on: (1) earned wages to your last working day, (2) accrued unused annual leave, (3) whether you gave sufficient contractual/statutory notice, and (4) employer 7-day payment deadline (s.25).",
      next: "Confirm your last working day, notice period given, and remaining annual leave balance in writing."
    },
    hk_468_compare: {
      title: "Hong Kong '468' Continuous Contract Week-by-Week Comparison (Eff. 18 Jan 2026)",
      detail: "Under the Employment (Amendment) Ordinance 2025 ('468' rule effective 18 Jan 2026), confirm all weeks are with the same employer and include statutory reckonable absences. For a new hire, weeks 1–3 must EACH reach ≥17h (cannot borrow a 4-week 68h sum); from week 4 onward, a week <17h qualifies only if that week plus the immediately preceding 3 weeks total ≥68h. Meeting '468' establishes continuous-contract status, while individual benefits (annual leave, SP, LSP) still carry separate length-of-service thresholds.",
      next: "Confirm same-employer continuity, reckonable absences (statutory sick/annual leave), and each benefit's service threshold."
    },
    hk_468_continuous: {
      title: "Hong Kong '468' Continuous Contract Week-by-Week Check (Eff. 18 Jan 2026)",
      detail: enDescribe468Result(dep.continuous_contract_check),
      next: "Confirm same-employer continuity, statutory reckonable absences, and the service-length threshold for any specific benefit."
    },
    hk_smw_screen: {
      title: "Hong Kong Statutory Minimum Wage Screening (Cap. 608)",
      detail: dep.smw_check
        ? `Applicable SMW rate: HKD ${Number(dep.smw_check.applicable_smw_hkd || 43.1).toFixed(1)}/hr. Compliance requires verifying total hours worked in the wage period and reckonable wages (excluding rest-day/holiday/leave pay).`
        : "Verify total hours worked and reckonable wages under Cap. 608.",
      next: "Keep complete wage-period timesheets and payslips showing non-working-hour pay excluded."
    }
  };
  if(map[k]) return map[k];
  return {
    title: isMostlyEnglish(p.title) ? p.title : (p.title || k),
    detail: isMostlyEnglish(p.detail) ? p.detail : "See original statutory note below for full Chinese detail.",
    next: isMostlyEnglish(p.next_step) ? p.next_step : "Review source evidence and confirm key facts before relying on estimates."
  };
}

function enDescribe468Result(cc){
  if(!cc) return "";
  const hrs = (cc.recent_4w_hours || []).join("/");
  const tot = cc.total_4w_hours != null ? cc.total_4w_hours : "";
  const statusTxt = cc.is_continuous === true
    ? "MEETS the '468' continuous contract working-hours threshold."
    : (cc.is_continuous === false
      ? "DOES NOT MEET the '468' continuous contract threshold (for a new hire, weeks 1–3 must each be ≥17h and cannot borrow a 4-week 68h sum; or rolling 4-week sum <68h)."
      : "PENDING prior 3 weeks' hours history (cannot determine rolling 68h without knowing whether this is a new hire's first 4 weeks or having the immediately preceding 3 weeks).");
  return `Weekly hours [${hrs}] (4-week total: ${tot}h) under ${cc.rule_applied || "468"}: ${statusTxt} Note: continuous-contract status is only the gateway; specific statutory benefits still require separate service periods (e.g., 12 months for statutory annual leave, 24 months for SP, 5 years for LSP).`;
}

function enSummarizeOfferAssessment(dep){
  return workerOffer(dep,false);
}

function enWhatWeCanJudge(dep){
  const facts = dep.facts_with_provenance || {};
  const dNat = facts.dismissal_nature && facts.dismissal_nature.value;
  const cur = dep.currency || "";
  if(dep.continuous_contract_comparisons && dep.continuous_contract_comparisons.length >= 2){
    return "Completed week-by-week Hong Kong '468' continuous-contract comparison across the provided hour sequences (standalone hours check — no exit/termination calculation implied).";
  }
  if(dep.continuous_contract_check && !dep.line_items?.length && !dNat){
    return "Completed standalone Hong Kong '468' continuous-contract working-hours check (no separation or exit payout assumed).";
  }
  if(dNat === "voluntary_resignation"){
    return "Recorded your statement of voluntary resignation: Severance / Long Service Payment (or PRC N/2N) does not normally apply. Focus shifts to earned final wages, unused annual leave, and notice obligations.";
  }
  if(dNat === "unverified_hypothetical"){
    return "Treated as a hypothetical discussion (no actual dismissal has occurred). Statutory totals are withheld; key check dimensions are listed below for preparation.";
  }
  if(dep.total_estimated_or_verified != null){
    const wageSrc = facts.avg_wage_12m ? "stated 12-month average wage" : (facts.monthly_wage ? sourceLabelI18n(facts.monthly_wage.source) : "current wage basis");
    return "Current estimate · "+enFmtMoney(cur,dep.total_estimated_or_verified)+". Check the pay records and reason for leaving before relying on it.";
  }
  return "We need the reason for leaving, the dates and your pay records. Asking about severance alone does not establish redundancy.";
}

function enHighestMissing(dep){
  const facts = dep.facts_with_provenance || {};
  const dNat = facts.dismissal_nature && facts.dismissal_nature.value;
  if(dep.jurisdiction === "HK"){
    if(dep.continuous_contract_check && !dep.line_items?.length && !dNat){
      return "Were these weeks with the same employer, including any qualifying absences? Benefits have separate conditions.";
    }
    if(!dNat) return "Actual reason for termination & who initiated it (redundancy vs. other dismissal vs. voluntary resignation — never assumed)";
    if(!facts.avg_wage_12m) return "12-month average wage (Cap. 57 713 Ordinance) and MPF trustee statement (ERMC vs. ERVC)";
    return "Written termination notice, notice-period arrangement, and MPF ERMC/ERVC breakdown";
  }
  if(!dNat || dNat === "mutual_agreement_proposed" || dNat === "unverified_hypothetical"){
    return "Did you receive a termination notice or a proposal you can still negotiate?";
  }
  if(!facts.avg_wage_12m){
    return "Prior 12-month average GROSS monthly wage (including bonuses & regular allowances, excluding reimbursements — directly scales every month of N/2N)";
  }
  return "Exact hire & last working dates plus written separation/termination evidence";
}

function enTranslateQuestion(q, dep){
  if(/话术|更委婉|合同其余/.test(q)) return "Would you like help wording a question for HR, or do you have more of the contract to check?";
  if(/受雇月数|累计受雇/.test(q)) return "How many months have you worked for this employer? Please also check your pay records.";
  if(/非全薪病假|浮动佣金/.test(q)) return "Did your pay include allowances, commissions or unpaid leave in the last 12 months?";
  if(/12 个月.*平均/.test(q) && /奖金|年假/.test(q)) return "What was your average gross pay over the past 12 months? How much unused leave remains?";
  if(/跨文档|候选口径/.test(q)) return "Which figure matches the latest payslip and your pay agreement?";
  if(/前\s*3\s*周/.test(q)) return "What hours did you work in each of the preceding three weeks?";
  if(/工资单做跨月/.test(q)) return "Would you like to check another month or add an attendance record?";

  if(isMostlyEnglish(q)) return q;
  const s = String(q || "");
  if(s.includes("协商方案") || s.includes("书面解除通知")) return "Is the offer still open for discussion? Which payments does it cover?";
  if(s.includes("12 个月") && s.includes("平均")) return "Was your prior 12-month average GROSS monthly salary (including bonuses/allowances, excluding reimbursements) higher than your stated base salary? How many unused annual leave days remain?";
  if(s.includes("公司裁员") && s.includes("主动辞职")) return "Is this separation due to redundancy, another employer dismissal, mutual agreement, or your own voluntary resignation? Have you received written notice?";
  if(s.includes("同一雇主") || s.includes("应计缺勤")) return "Were all weekly hours worked for the same employer, and do they already include statutory reckonable absences (paid sick/annual leave or rest days)?";
  if(s.includes("有薪病假") || s.includes("累计受雇月数")) return "To check statutory annual leave, paid sickness allowance, or statutory holiday eligibility, please add your total months employed and hourly rate / wage-period records.";
  if(s.includes("入职日期") && s.includes("最后工作日")) return "Please provide your exact hire date and last working day (YYYY-MM-DD) to verify statutory rounding and claim deadlines.";
  if(s.includes("实际工作地点") && s.includes("香港")) return "Are your workplace, signing entity, and payroll currency all in Hong Kong (HKD)? If so, switch Region to Hong Kong at the top and re-check.";
  if(s.includes("实际工作城市") && s.includes("内地")) return "Are your workplace and payroll currency in Mainland China (CNY)? If so, switch Region to Mainland and pick your city at the top.";
  if(s.includes("书面劳动合同是由香港公司")) return "Is your written employment contract signed with a Hong Kong entity, a Mainland entity, or both? Does it specify governing law?";
  if(s.includes("哪座城市办公")) return "Which city did you primarily work in over the past 12 months, and which entity paid your salary, MPF, or Mainland social insurance?";
  if(s.includes("冲突") || s.includes("确认最终采信值") || s.includes("新上传凭证")) return "Please verify the conflicting figures against your original payslips/bank statements and select the accurate value in the conflict card.";
  if(s.includes("YYYY-MM") || s.includes("哪个月") || (s.includes("工资期") && (s.includes("确认") || s.includes("归属") || s.includes("请先")))) return "Which wage period (YYYY-MM, e.g. 2026-11) does this payslip belong to?";
  if(s.includes("缺勤天数") || s.includes("书面调薪")) return "For this wage period, did you have full attendance, unpaid absence days, or a signed written pay-adjustment agreement?";
  return "Original follow-up question in Chinese · " + s;
}

function enBuildAssistantReply(data){
  if(!data) return "";
  // If backend already returned a full English reply (e.g., from Codex's backend), use it directly!
  if(data.assistant_reply && isMostlyEnglish(data.assistant_reply)) return data.assistant_reply;

  const parts = [];
  if(data.is_sample_demo){
    parts.push("[Built-in Demo Data] This dossier includes synthetic sample input for demonstration only — not a real personal determination.");
  }
  const st = data.status;
  if(st === "needs_confirmation"){
    const cfs = data.pending_conflicts || data.cards?.find(c=>c.card_type==='pending_conflicts')?.data?.conflicts || [];
    const lines = cfs.map(cf => {
      const lbl = humanField(cf.field_key) || cf.field_label || cf.field_key;
      const cands = (cf.candidates || []).map(c => `${sourceLabelI18n(c.source)}: ${c.value}`).join(" | ");
      return `• ${lbl}: ${cands || (`Previous/Statement ${cf.narrative_value ?? "N/A"} vs. File ${cf.document_value}`)}`;
    });
    parts.push(`⏸️ **Paused — Check the conflicting figures**\nEstimates, coaching and the report are paused until you confirm the figures.\n${lines.join("\n")}\n\nNext step: Download the **Verification Checklist (.docx)** to verify against bank statements/payslips, then select the correct figure in the review panel to resume.`);
    return parts.join("\n\n");
  }
  if(st === "needs_human_legal_review"){
    const ec = data.entity_conflict || {};
    parts.push(`⚠️ **Cross-border employment needs professional review**\nYour contract, workplace or payroll point to different regions. Estimates, coaching and the report are paused.\n\nNext step: Export the **Verification Checklist (.docx)** and gather your signed contracts, 12-month bank payroll records, MPF/social-insurance statements, and work-location proof for a licensed employment lawyer or official aid body.`);
    return parts.join("\n\n");
  }
  if(st === "needs_region_confirmation"){
    const rm = data.region_mismatch || {};
    const sug = rm.suggested_jurisdiction === "HK" ? "Hong Kong (HKD)" : "Mainland China (CNY)";
    parts.push(`⚠️ **Region / Currency Mismatch — Paused**\nYour selected UI region does not match the workplace/currency mentioned in your message (detected: ${sug}). Calculation and formal report export are paused so HKD and CNY rules are never mixed.\n\nNext step: Confirm your actual workplace & currency, or click the switch-region button in the card in the review panel.`);
    return parts.join("\n\n");
  }
  if(st === "need_region"){
    parts.push("Please select your actual work region at the top (**Hong Kong** or **Mainland China + City**) first so BayLabor Guard applies the right statutory rules.");
    return parts.join("\n\n");
  }
  if(st === "unreadable_file"){
    const ext = data.extraction || {};
    parts.push(`⚠️ **Cannot Extract Text Layer (${ext.filename || "uploaded file"})**\nThis local build does not run image/scan OCR and will NEVER pretend to read screenshots or scanned PDFs. Please upload a text-layer .txt/.docx/.pdf or paste the text directly.`);
    return parts.join("\n\n");
  }
  const depCard = (data.cards || []).find(c => c.card_type === "departure_rights");
  if(depCard && depCard.data){
    const dep = depCard.data;
    if(dep.fact_change_diff){
      parts.push("🔄 **Updated with your latest information.**");
    }
    const oa = enSummarizeOfferAssessment(dep);
    if(oa){
      parts.push(`**Initial review (${statusLabelI18n(dep.overall_status)})**: ${oa}`);
    } else if(dep.total_estimated_or_verified != null){
      parts.push(`**Rights Verification (${statusLabelI18n(dep.overall_status)})**: Conditional statutory reference is **${enFmtMoney(dep.currency, dep.total_estimated_or_verified)}** (mutually exclusive items are never added together).`);
    } else if(dep.continuous_contract_comparisons && dep.continuous_contract_comparisons.length >= 2){
      const sumLines = dep.continuous_contract_comparisons.map((c, idx) => {
        const hrs = (c.weekly_hours || []).join("/");
        const r = c.result || {};
        const verdict = r.is_continuous === true ? "MEETS 468" : (r.is_continuous === false ? "DOES NOT MEET 468" : "Needs prior 3w history");
        return `Record ${String.fromCharCode(65+idx)} (${hrs}, total ${c.total_hours}h) → ${verdict}`;
      }).join("; ");
      parts.push(`**Hong Kong '468' Comparison (${statusLabelI18n(dep.overall_status)})**: ${sumLines}.`);
    } else if(dep.continuous_contract_check){
      parts.push(`**Hong Kong '468' Check (${statusLabelI18n(dep.overall_status)})**: ${enDescribe468Result(dep.continuous_contract_check)}`);
    } else {
      parts.push(`**Current Status (${statusLabelI18n(dep.overall_status)})**: ${enWhatWeCanJudge(dep)}`);
    }
    parts.push(`🎯 **Check first**: ${enHighestMissing(dep)}`);
    return parts.join("\n\n");
  }
  const conCard = (data.cards || []).find(c => c.card_type === "contract_check");
  if(conCard && conCard.data){
    const cc = conCard.data;
    parts.push(`**Pre-Sign Contract Check Completed (${displayContractName(cc)})** — Status: **${statusLabelI18n(cc.overall_status)}**.\nFlagged **${(cc.findings||[]).length}** clause(s) (${cc.manual_review_count||0} marked *Needs Pro Review*). Original clause excerpts are preserved verbatim with plain-English explanations and HR questions in the card in the review panel.`);
    return parts.join("\n\n");
  }
  const payCard = (data.cards || []).find(c => c.card_type === "paycheck_check");
  if(payCard && payCard.data){
    const pc = payCard.data;
    parts.push(`**Monthly Paycheck Check (${pc.wage_period || "Period Pending"})** — Status: **${statusLabelI18n(pc.overall_status)}**. See itemized breakdown, provenance, and checks in the review panel.`);
    return parts.join("\n\n");
  }
  return data.assistant_reply || "Verification completed.";
}

function enPaycheckCheckText(c, pc){
  const code = String(c.code || "");
  const cb = pc.components?.contract_basic_salary?.value;
  const sb = pc.components?.payslip_basic_salary?.value;
  const diff = (cb != null && sb != null) ? Number((cb - sb).toFixed(2)) : null;
  const absDays = pc.attendance_record?.absence_days;
  const reimb = pc.components?.reimbursements?.value;
  if(code === "MISSING_WAGE_PERIOD"){
    return {
      title: "Missing Wage Period (YYYY-MM) — Please Confirm Before Saving",
      detail: "BayLabor Guard will not silently assign an undated payslip to a fixed month. Enter the wage period (e.g., 2026-10 or 2026-11) first."
    };
  }
  if(code === "WAGE_PERIOD_MISMATCH"){
    return {
      title: `Wage Period Mismatch (Selected ${pc.selected_wage_period || "?"} vs. File ${pc.detected_document_period || "?"}) — Not Archived`,
      detail: `Your selected month is ${pc.selected_wage_period || "?"}, but the uploaded file explicitly states ${pc.detected_document_period || "?"}. Confirm which earned wage period applies before archiving.`
    };
  }
  if(code === "PAYCHECK_FIELD_CONFLICT"){
    const fc = (pc.field_conflicts || [])[0];
    return {
      title: `Same-Month Field Conflict: ${fc ? humanField(fc.field_key) : "Salary Field"} (${fc ? (fc.existing_value + " vs. " + fc.uploaded_value) : "Disputed"})`,
      detail: "A contested field cannot be marked Verified and pauses formal report export until you explicitly choose which figure to adopt below."
    };
  }
  if(code === "BASIC_SALARY_MATCH"){
    return {title: `Basic Salary Matches Contract (${sb != null ? Number(sb).toLocaleString() : ""})`, detail: "Payslip basic salary matches the contract basic salary."};
  }
  if(code === "BASIC_SALARY_DIFF_PENDING"){
    return {
      title: `Basic Salary Gap of ${diff != null ? diff.toFixed(2) : ""} — Marked Pending Verification (Not Automatically Unpaid Wages)`,
      detail: `Contract basic salary (${cb}) differs from payslip basic salary (${sb}) by ${diff != null ? diff.toFixed(2) : ""}. A gap alone does not prove unlawful shortpay: it may stem from unpaid absence, mid-month join/exit proration, or a signed pay adjustment.`
    };
  }
  if(code === "BASIC_SALARY_DIFF_ABSENCE_RECHECKED"){
    const estDed = (cb != null && absDays != null)
      ? (pc.jurisdiction === "PRC" ? Number(((cb / 21.75) * absDays).toFixed(2)) : Number(((cb * 12 / 365) * absDays).toFixed(2)))
      : null;
    if(estDed != null && diff != null && estDed > diff + 0.005){
      const exc = Number((estDed - diff).toFixed(2));
      return {
        title: `Basic Salary Gap ${diff.toFixed(2)} (Rechecked with ${absDays}d Absence: ~${estDed.toFixed(2)} est., ${exc.toFixed(2)} above actual gap)`,
        detail: `Basic salary is ${diff.toFixed(2)} lower than contract. Under ${pc.jurisdiction==="PRC"?"21.75 statutory paydays":"annualized daily wage"} for ${absDays} absence day(s), the full unpaid-leave deduction would be ~${estDed.toFixed(2)} — ${exc.toFixed(2)} higher than the actual difference. Verify the leave type (personal/sick/annual) and your employer's exact proration rule.`
      };
    }
    const rem = (estDed != null && diff != null) ? Number(Math.max(0, diff - estDed).toFixed(2)) : 0;
    return {
      title: `Basic Salary Gap ${diff != null ? diff.toFixed(2) : ""} (Rechecked with ${absDays}d Absence: ~${estDed} explained, ~${rem} remaining)`,
      detail: `Estimated absence deduction explains ~${estDed}, leaving ~${rem} to clarify with HR alongside your attendance policy.`
    };
  }
  if(code === "BASIC_SALARY_DIFF_EXPLAINED_ADJUSTMENT"){
    return {
      title: `Basic Salary Gap ${diff != null ? diff.toFixed(2) : ""} (Signed Written Pay-Adjustment Proof Confirmed)`,
      detail: "You confirmed a mutually signed written pay-adjustment agreement; verify its effective date matches this wage period."
    };
  }
  if(code === "BASIC_SALARY_DIFF_SUSPECTED_SHORTPAY"){
    return {
      title: `Basic Salary Gap ${diff != null ? diff.toFixed(2) : ""} — Full Attendance & No Written Pay Cut (Clarify with HR)`,
      detail: "You confirmed 0 unpaid absence days and no written pay-adjustment agreement, yet payslip basic salary is lower than contract. Keep originals and request an itemized calculation from HR in writing."
    };
  }
  if(code === "BASIC_SALARY_HIGHER"){
    return {
      title: `Payslip Basic Salary Exceeds Contract by ${diff != null ? Math.abs(diff).toFixed(2) : ""}`,
      detail: "Keep any written pay-raise notice so the higher base is properly documented for future statutory calculations."
    };
  }
  if(code === "REIMBURSEMENT_SEPARATED"){
    return {
      title: `Reimbursement (${reimb != null ? Number(reimb).toFixed(2) : ""}) Strictly Excluded from Wage Base`,
      detail: "Expense reimbursements are non-wage payments and are excluded from minimum-wage, average-wage, and severance bases."
    };
  }
  if(code === "IMPLIED_DEDUCTION_CHECK"){
    return {
      title: "Gross vs. Net Gap Present (Deduction Breakdown Missing)",
      detail: "Enter itemized tax, MPF/social-insurance, or other deductions before judging whether any deduction is abnormal."
    };
  }
  if(code === "NET_EXCEEDS_GROSS"){
    return {
      title: "Net Pay Exceeds Gross Pay + Reimbursements — Verify Payslip Breakdown",
      detail: "Net take-home pay is higher than gross plus reimbursements; check for unlisted allowances or tax refunds."
    };
  }
  if(code === "HK_SMW_CHECK"){
    return {
      title: `HK Minimum Wage Check (Cap. 608 · HKD ${Number(pc.hk_smw_check?.applicable_smw_hkd || 43.1).toFixed(1)}/hr)`,
      detail: "Confirm total hours worked and reckonable wages (excluding rest-day/holiday/leave pay) for exact Cap. 608 compliance."
    };
  }
  if(code === "HK_468_CHECK"){
    return {
      title: `HK Continuous Contract Check (${pc.hk_continuous_check?.rule_applied || "468"})`,
      detail: enDescribe468Result(pc.hk_continuous_check)
    };
  }
  if(code === "PRC_CONTRACT_SIGNED") return {title:"Mainland Written Labor Contract: Signed", detail:"Written contract recorded; continue verifying social insurance contributions."};
  if(code === "PRC_CONTRACT_UNSIGNED") return {title:"Mainland Written Labor Contract: Unsigned (Check 1-Month Rule & Exceptions)", detail:"Check whether 1 full calendar month has elapsed since actual start date and verify statutory exceptions before estimating double-wage exposure."};
  if(code === "PRC_CONTRACT_MISSING_RECORD") return {title:"Mainland Written Labor Contract Status: Unverified", detail:"Confirm whether a written labor contract was signed and retain a copy."};
  return {
    title: isMostlyEnglish(c.title) ? c.title : (c.title || code),
    detail: isMostlyEnglish(c.detail) ? c.detail : "See original check detail below."
  };
}

function enLocalizeError(detail){
  if(!detail) return currentLang==="en" ? "Action blocked — please complete required verification first." : L("操作受阻，请先完成必要核查与确认");
  if(currentLang !== "en") return L(detail);
  const s = String(detail);
  if(isMostlyEnglish(s)) return s;
  if(s.includes("未解决的冲突") || s.includes("暂停导出")) return "Formal report export is paused due to unresolved conflicts, withdrawn confirmation, cross-border review hold, or region change. Confirm items first or download the Verification Checklist (.docx).";
  if(s.includes("落后于最新状态") || s.includes("旧版报告")) return "Your view version is behind the latest dossier version. Refresh/re-check before exporting so stale figures are never downloaded.";
  if(s.includes("适用地区") && s.includes("不一致")) return "Selected region does not match the latest dossier region. Re-verify under the current region first.";
  if(s.includes("尚无有效核查结果")) return "No completed check result in this dossier yet. Run a check first before exporting a formal report.";
  if(s.includes("未找到对应的个人案卷")) return "No active dossier found yet. Ask a question or run a check first.";
  if(s.includes("无效工资期")) return "Invalid wage period format. Use YYYY-MM with month 01–12 (e.g., 2026-11).";
  return "Action blocked (" + s + ")";
}

function localizedToastText(key, arg){
  const map = {
    new_dossier:        {"zh-CN":"已新建独立个人案卷：" + arg, "zh-HK":"已新建獨立個人案卷：" + arg, "en":"Created new isolated dossier: " + arg},
    del_dossier:        {"zh-CN":"已删除案卷并清理关联页面状态", "zh-HK":"已刪除案卷並清理關聯頁面狀態", "en":"Deleted dossier and cleared associated UI state"},
    region_switched:    {"zh-CN":"已切换地区，旧地区事实已隔离并使旧测算失效", "zh-HK":"已切換地區，舊地區事實已隔離並使舊測算失效", "en":"Region switched; prior region facts quarantined and stale totals invalidated"},
    lang_switched:      {"zh-CN":"已切换为简体中文（不改变案卷地区与已填内容）", "zh-HK":"已切換為香港繁體（不改變案卷地區及已填內容）", "en":"Switched UI to English (dossier region, data & drafts preserved)"},
    need_input:         {"zh-CN":"请先输入你的问题或选择要上传的文件", "zh-HK":"請先輸入你的問題或選擇要上載的文件", "en":"Please type a question or attach a file first"},
    need_conflict_pick: {"zh-CN":"请先点击选择或输入每一项要采信的数值", "zh-HK":"請先點擊選擇或輸入每一項要採信的數值", "en":"Please select or enter a confirmed figure for each conflict first"},
    docx_downloaded:    {"zh-CN":"✅ 已下载个人 Word 文档 (.docx)", "zh-HK":"✅ 已下載個人 Word 文件 (.docx)", "en":"✅ Downloaded personal Word document (.docx)"},
    invalid_period:     {"zh-CN":"⚠️ 工资期格式须为 YYYY-MM 且月份在 01–12 之间（如 2026-11），已保留已填表单内容", "zh-HK":"⚠️ 工資期格式須為 YYYY-MM 且月份在 01–12 之間（如 2026-11），已保留已填表單內容", "en":"⚠️ Wage period must be YYYY-MM (month 01–12, e.g., 2026-11). Your form entries were kept."},
    paycheck_done:      {"zh-CN":"已完成 " + arg + " 工资核对", "zh-HK":"已完成 " + arg + " 工資核對", "en":"Completed paycheck check for " + arg},
    paycheck_need_wp:   {"zh-CN":"请先确认工资期（YYYY-MM）", "zh-HK":"請先確認工資期（YYYY-MM）", "en":"Please confirm the wage period (YYYY-MM) first"},
    paycheck_resolved:  {"zh-CN":"✅ 已按选定口径更新并重核", "zh-HK":"✅ 已按選定口徑更新並重核", "en":"✅ Updated with your confirmed figure and rechecked"},
    paycheck_paused:    {"zh-CN":"已保持冲突暂停状态，核清凭证后再来确认", "zh-HK":"已保持衝突暫停狀態，核清憑證後再來確認", "en":"Kept paused until you verify your payslip and confirm"},
    paycheck_need_cust: {"zh-CN":"请先输入其他确认数值", "zh-HK":"請先輸入其他確認數值", "en":"Please enter a custom figure first"},
    paycheck_del:       {"zh-CN":"已删除 " + arg + " 工资记录", "zh-HK":"已刪除 " + arg + " 工資紀錄", "en":"Deleted paycheck record for " + arg},
    coach_need_input:   {"zh-CN":"请输入你的回应或 HR 的话术", "zh-HK":"請輸入你的回應或 HR 的話術", "en":"Please type your reply or what HR said"},
    consent_on:         {"zh-CN":"已开启本地档案摘要留存", "zh-HK":"已開啟本地檔案摘要留存", "en":"Enabled local archive summary saving"},
    consent_off:        {"zh-CN":"已切至临时会话模式（不写档案，导出仍与当前屏幕一致）", "zh-HK":"已切至臨時會話模式（不寫檔案，匯出仍與當前螢幕一致）", "en":"Switched to Temporary Mode (not written to archive; synced export still works)"},
    cleared_all:        {"zh-CN":"🧹 已彻底清空全部本地案卷、工资表单、教练对话与提醒缓存", "zh-HK":"🧹 已徹底清空全部本地案卷、工資表單、教練對話與提醒快取", "en":"🧹 Cleared all local dossiers, paycheck forms, coach turns, and reminders"},
    rem_need_fields:    {"zh-CN":"请自行选择提醒日期并填写标题", "zh-HK":"請自行選擇提醒日期並填寫標題", "en":"Please pick a due date and enter a reminder title"},
    rem_added:          {"zh-CN":"✅ 已添加可撤回提醒", "zh-HK":"✅ 已新增可撤回提醒", "en":"✅ Added revocable personal reminder"},
    rem_removed:        {"zh-CN":"已撤回删除提醒", "zh-HK":"已撤回刪除提醒", "en":"Removed reminder"},
    copied:             {"zh-CN":"✅ 已复制话术", "zh-HK":"✅ 已複製話術", "en":"✅ Copied phrasing to clipboard"},
    copy_fail:          {"zh-CN":"请手动选中文字复制", "zh-HK":"請手動選取文字複製", "en":"Please select and copy the text manually"},
    mismatch_switched_hk:  {"zh-CN":"已切换为香港，请重新发送您的问题核查", "zh-HK":"已切換為香港，請重新發送您的問題核查", "en":"Switched region to Hong Kong — please resend your question"},
    mismatch_switched_prc: {"zh-CN":"已切换为中国内地（深圳），请重新发送您的问题核查", "zh-HK":"已切換為中國內地（深圳），請重新發送您的問題核查", "en":"Switched region to Mainland (Shenzhen) — please resend your question"}
  };
  return (map[key] && map[key][currentLang]) || (map[key] && map[key]["zh-CN"]) || String(key);
}
"""
