"""Public source manifest, curated 2027-01-02. Quotations are short exact anchors."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
items=[]
def add(company,title,scope,date,url,stage,evidence,fact,boundary,relation='待核实',relation_reason='',relation_url=''):
    items.append(dict(id=f'edrive/D{len(items)+1:02}',company=company,title=title,scope=scope,date=date,url=url,stage=stage,evidence=evidence,fact=fact,boundary=boundary,relationship=relation,relationship_reason=relation_reason,relationship_url=relation_url))
F='弗迪动力';I='汇川联合动力';H='华为数字能源';S='星驱科技'
G='https://auto.gasgoo.com/news/202602/10I70446508C103.shtml'
N='https://www.ne-time.cn/web/article/'
U='https://www.sae-china.org/omember/info.php?id=105'
P='https://static.cninfo.com.cn/finalpage/2025-09-19/1224668626.PDF'
A='https://static.cninfo.com.cn/finalpage/2026-04-28/1225213188.PDF#page=4'
DP='https://digitalpower.huawei.com/cn/'
ST='https://www.infimotion.com/CN/detail/'
def competitor(company):return ('竞品','公开同类驱动电机/电控产品装机榜中与联合电子并列；仅指产品市场重叠，不代表实际RFQ竞争或客户关系。',G)
def self_supply():return ('车企自供','NE时代2024年11月报道弗迪动力依托自主供应；仅指比亚迪体系配套，不推断全部销量。',N+'35101')
add(F,'海豚车型八合一电动力总成','八合一电驱总成','2022-09-30','https://auto.hangzhou.com.cn/news/content/content_8366150_2.html','实际装车/量产','每月工厂出货量在5万台套左右','报道引述弗迪CTO称八合一总成已出货；海豚有试驾搭载。','工厂出货不等于终端装机；月度具体统计期未披露。',*self_supply())
add(F,'八合一电驱的分级功率平台','70kW/150kW八合一','2022-11-11','https://auto.gasgoo.com/news/202211/11I70320913C103.shtml','技术发布','150kW八合一智能电驱系统','企业演讲介绍车型分级适配方案。','演讲中的适配范围不代表全部车型已量产。')
add(F,'东莞弗迪动力关键零部件工厂进展','电动总成/驱动电机/控制器','2025-02-28','https://pub.timedg.com/a/2025-02/28/AP67c11f46e4b09ef8b677d59e.html','产能建设','6栋厂房已全部竣工投入生产','地方媒体报道一期6栋厂房投入生产。','厂房投产不等于指定产品SOP；规划产值不是收入。')
add(F,'2025年全年电驱系统与DHT装机','电驱系统/DHT（分母不同）','2026-02-02',N+'37801','行业统计','19.1%的份额蝉联第一','NE时代称电驱系统占比19.1%，DHT另为181.57万套、46.4%。','中国市场终端销售乘用车推算；不含商用车、随车出口及部分库存；不可混比。',*self_supply())
add(F,'2025年4月电驱系统与定子装机','电驱系统/定子（分开）','2025-06-09',N+'36026','行业统计','弗迪动力以21.8%份额绝对领先','4月整体电驱系统份额21.8%，定子份额32%。','不同产品分母；未在文字披露企业精确装机量，不反推。',*self_supply())
add(F,'2024年11月自供与电驱装机','乘用车电驱系统','2024-12-31',N+'35101','行业统计','弗迪动力依托自主供应','报告称整体电驱装机占比22.1%。','安装量口径非外采可竞争市场。',*self_supply())
add(I,'2026年半年报电驱平台','60–400kW电驱系统','2026-08-25','https://static.cninfo.com.cn/finalpage/2026-08-25/1225495851.PDF#page=13','技术发布','功率覆盖 60-400kW','半年报披露多动力构型及400V/800V适配。','产品组合覆盖不等于每个功率/车型已SOP。',*competitor(I))
add(I,'招股说明书车企自制比例','驱动总成/电机/电控/OBC','2025-09-19',P+'#page=17','行业统计','主机厂自制比例分别达到 70.22%','招股书披露2024年驱动总成主机厂自制比例70.22%。','为行业自制比例，不能当汇川客户份额。')
add(I,'2025年报电驱产品SOP放量','电控/电驱总成/电机','2026-04-28',A,'实际装车/量产','已经形成大批量应用','年报摘要披露战略客户定点和SOP放量。','公司汇总口径，未列每个项目的量产时间。',*competitor(I))
add(I,'2025年报乘用车份额','驱动总成/电控/定子','2026-04-28','https://disc.static.szse.cn/download/disc/disk03/finalpage/2026-04-28/22b9f4a5-8a34-4659-86c1-db1ce2b100a2.PDF#page=19','行业统计','驱动总成产品份额约 7.8%','引用NE时代的2025年新能源乘用车数据：驱动总成约7.8%，电控约8.7%。','未披露对应数量，不从四舍五入的份额反算。',*competitor(I))
add(I,'招股书电驱集成技术进展','三合一/多合一驱动总成','2025-09-19',P+'#page=124','技术发布','产品形态从传统的三合一进化到多合一','招股书披露电气与机械集成、轻量化及模块复用。','技术进展不等于指定车型量产。',*competitor(I))
add(I,'汇川多合一首次装车','多合一驱动系统','2024-12-31',N+'35101','实际装车','汇川联合动力多合一也实现首次装车','NE时代在月度终端统计中报告首次装车。','未披露车型或项目具体SOP时间；此阶段表示实际装车，不等于量产规模。',*competitor(I))
add(H,'DriveONE百万发货','动力总成累计发货','2024-11-01',DP+'news/driveone/2895','交付','首个动力总成“百万发货”里程碑时刻','官方披露累计发货达到百万。','累计发货不是当期装机，也不是市场份额。',*competitor(H))
add(H,'DriveONE超融合黄金动力平台','B/B+级纯电及增程混动、A级纯电','2023-04-17',DP+'news/driveone/342','技术发布','DriveONE新一代超融合黄金动力平台','发布分车型级别动力总成方案。','本条仅记录发布，不将所有方案当成量产。',*competitor(H))
add(H,'华为智擎新品牌与碳化硅平台','DriveONE双碳化硅动力平台','2026-04-22',DP+'news/driveone/new-brand','技术发布','首发双94%碳化硅动力平台','官方发布华为智擎中文品牌与新平台。','标称效率工况需核对；非量产或装机统计。',*competitor(H))
add(H,'问界M9及智界V9、尊界S800配套','800V双SiC/增程/分布式动力总成','2026-05-29',DP+'news/driveone/ias2026','实际装车','均搭载了华为智擎解决方案','官方称多款已上市车型搭载智擎方案。','车型搭载不等于该供应商全部车型份额，具体版本需核对。',*competitor(H))
add(H,'DriveONE高海拔道路展示','电机/动力总成','2025-09-26',DP+'news/driveone/net-zero-pathways-driveone','样机/验证','挑战5000米高海拔直播','企业展示搭载DriveONE电机的汽车在高海拔运行。','展示非标准可靠性认证或量产证明。',*competitor(H))
add(H,'智界RX高性能电驱获得奖项','800V碳化硅双电机平台','2026-10-28',DP+'news/driveone/luxeed-rx-top10-powertrain','实际装车/量产','智界RX搭载华为智擎新一代高性能电驱','公布配套车型及测试/奖项，明确量产SUV。','奖项和峰值效率不等于全工况平均效率。',*competitor(H))
add(H,'三合一及六合一量产历程','DriveONE三合一/六合一','2026-11-27',DP+'blogs/driveone-integrated-electric-powertrain-packaging','实际装车/量产','2022年六合一动力总成量产','官方回顾2020年三合一及2022年六合一量产。','历史回顾，登记日期是文章发布日而非SOP日期。',*competitor(H))
add(S,'CES镁铝合金双电机总成','双电机总成/银河M9及领克900','2026-01-08',ST+'486.html','实际装车/量产','目前已量产搭载于银河M9及领克900等车型','公司明确高性能镁铝合金总成量产搭载。','同场展示其他新产品不自动继承量产阶段。',*competitor(S))
add(S,'智能高压高集成电驱项目首批样机','高压高集成电驱','2026-05-14',ST+'619.html','样机/验证','首批样机正式下线','官方披露5月12日首批样机下线。','样机下线不是SOP量产。',*competitor(S))
add(S,'雷霆16合1智能电驱发布','16合1电驱/银河TT系列','2026-07-20',ST+'628.html','技术发布','雷霆16合1智能电驱','公司披露7月16日新品发布、计划优先车型。','发布会信息不独立证明批量交付。',*competitor(S))
add(S,'星驱科技B轮融资','超集成电驱/SiC研发','2025-07-31',ST+'461.html','产能建设','完成数亿元的B轮融资','官方披露新一轮投资并描述资金用途。','融资用途为计划，非新产品已经量产。',*competitor(S))
add(S,'商用车电驱DA90与DT320','商用车电驱产品','2025-06-13',ST+'455.html','技术发布','DA90和DT320两款商用车电驱新品','TMC展出两款商用车电驱产品。','商用车不同于乘用车；新品展出不等于量产。',*competitor(S))
add(S,'新一代超集成电驱系统项目签约','超集成电驱生产项目','2025-08-22',ST+'463.html','产能建设','正式签署新一代超集成电驱系统项目合作协议','公告8月20日政企项目签约。','产能建设计划非产品订单、非实际投产。',*competitor(S))
add(S,'VDI大会800V两挡油冷电驱','800V两挡扁线油冷电驱','2024-06-17',ST+'331.html','实际装车/量产','全球首款量产800V','企业称800V两挡扁线油冷电驱已量产。','同场12合1总成不继承该阶段；全球首款为原文口径。',*competitor(S))
add(S,'TMC高速电机与集成域控电驱','24000rpm电机/域控电驱','2024-07-05',ST+'335.html','技术发布','转速高达24000rpm的超高速电机','公司披露展会创新奖项及产品。','奖项/展示非量产证据。',*competitor(S))
add(S,'百万电机下线及半年发电机装机','累计电机产出/发电机装机','2025-08-07',ST+'462.html','行业统计','星驱科技发电机装机量达150,744台','公告称累计第100万套电机下线，并引用NE时代半年发电机装机量150744台、8.2%。','累计下线与半年发电机装机不是同一指标；发电机非主驱电机。',*competitor(S))
# Installations: exact published quantity and share only, no inverse estimate.
vol=[]
def volume(company,product,qty,share,url,date,series,vehicle,basis,boundary,start='2025-01-01',end='2025-12-31',unit='套'):
    vol.append(dict(id=f'edrive/I{len(vol)+1:02}',company=company,period_start=start,period_end=end,product_scope=product,vehicle_scope=vehicle,geography='中国',basis=basis,unit=unit,series=series,quantity=qty,share=share,source_url=url,published=date,boundary=boundary))
for product,data in [('驱动电机',[(F,3811205,25.6),(H,1065760,7.2),(S,946624,6.4),(I,835231,5.6),('联合电子',530020,3.6)]),('电机控制器',[(F,3811206,25.6),(I,1442833,9.7),(H,1070134,7.2),(S,658859,4.4),('联合电子',570443,3.8)])]:
    for c,n,s in data:volume(c,product,n,s,G,'2026-02-10','盖世汽车研究院2025年电气化排行榜','新能源汽车（原文未细分乘/商用）','来源公布的装机量及份额','原文未披露完整车型覆盖、出口及库存细则；仅在同来源同产品排行内比较。')
volume(F,'DHT系统',1815700,46.4,N+'37801','2026-02-02','NE时代2025年全年终端统计','中国新能源乘用车（DHT为插混）','终端销量推算装机','不含商用车、随车出口及部分库存；原文181.57万套换算。')
volume(H,'电驱系统',809500,8.2,N+'37801','2026-02-02','NE时代2025年全年终端统计','中国新能源乘用车','终端销量推算装机','不含商用车、随车出口及部分库存；原文80.95万套换算。')
volume(I,'新能源物流车电机',138043,22,A,'2026-04-28','电车资源（汇川年报摘要引用）','新能源物流车','来源披露的电机装机','公司年报引用第三方；非全乘用车市场。',unit='台')
volume(S,'发电机',150744,8.2,ST+'462.html','2025-08-07','NE时代（星驱官网引用）','新能源汽车（官网未细分车型）','来源披露的发电机装机','公司公告转述NE时代，不等同驱动电机。',end='2025-06-30',unit='台')
for name,data in [('edrive_public_sources.json',items),('edrive_installations.json',vol)]:
    (ROOT/'data'/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(len(items),len(vol))
