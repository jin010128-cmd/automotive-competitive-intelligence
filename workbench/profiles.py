"""Industry vocabulary is data, not executable instructions. Public-source presets."""
import json, re
from .store import text
AUTO_ALIASES={
 '德赛西威':['desay sv','德赛西威','德赛'],'博世':['bosch','博世'],'亿咖通':['ecarx','亿咖通'],
 '现代摩比斯':['hyundai mobis','摩比斯','mobis','현대모비스'],'高通':['qualcomm','高通'],
 '采埃孚':['zf','采埃孚'],'法雷奥':['valeo','法雷奥'],'哈曼':['harman','哈曼'],'大陆集团':['continental','大陆集团','大陆汽车'],
 '舱驾融合':['舱驾','跨域','cross-domain','central comput','中央计算','融合'],
 '智能座舱':['cockpit','座舱','ivi','인포테인먼트'],'辅助驾驶':['adas','智驾','智能驾驶','驾驶辅助'],
 '雷达':['radar','雷达'],'芯片':['chip','soc','芯片']}
SEMI_ALIASES={'ASML':['asml','阿斯麦'],'应用材料':['applied materials','应用材料','amat'],
 '泛林集团':['lam research','泛林','lam'],'东京电子':['tokyo electron','东京电子','tel'],
 '光刻':['lithography','euv','光刻','high-na','high na'],'刻蚀':['etch','刻蚀'],
 '先进封装':['advanced packaging','先进封装','hybrid bonding'],'沉积':['deposition','epitaxy','沉积']}
COMPANY_LABELS={'德赛西威','博世','亿咖通','现代摩比斯','高通','采埃孚','法雷奥','哈曼','大陆集团','大陆','ASML','应用材料','泛林集团','东京电子','弗迪动力','汇川联合动力','华为数字能源','星驱科技'}
EDRIVE_ALIASES={'弗迪动力':['弗迪','fudi','fin dreams powertrain','比亚迪动力'],'汇川联合动力':['汇川联合动力','汇川','inovance','联合动力'],'华为数字能源':['华为数字能源','华为智擎','driveone','华为'],'星驱科技':['星驱','infimotion'],'电驱系统':['电驱','驱动总成','电桥','edrive','e-drive'],'驱动电机':['驱动电机','扁线电机','电机'],'电控':['电控','控制器','逆变器','inverter'],'多合一':['多合一','三合一','六合一','八合一','16合1','11合1','12合1'],'DHT':['dht','混动'],'碳化硅':['sic','碳化硅']}
PRESETS={
 'edrive':{'name':'电驱动','industry':'电驱动','aliases':EDRIVE_ALIASES,'stages':['研发合作','技术发布','样机/验证','订单披露','实际装车','实际装车/量产','交付','产能建设','行业统计','待核查'],'checks':['工程：核对整机、电控、主驱、发电机与平台范围。','销售：确认自供/外采和产品竞争关系。','市场：装机、发货、产能与订单不得混比。']},
 'auto':{'name':'汽车电子竞争情报','industry':'汽车电子','aliases':AUTO_ALIASES,'stages':['研发合作','技术发布','道路测试','订单披露','实际装车量产','待核查'],
         'checks':['产品/工程：核对产品范围、验证、SOP证据。','销售：核对目标车型、采购和实际定点。']},
 'semi':{'name':'半导体设备研究','industry':'半导体设备','aliases':SEMI_ALIASES,'stages':['研发/合作','产品发布','客户验证','订单披露','交付','客户生产应用','待核查'],
         'checks':['工程：核对设备型号、制程节点、客户验证与生产环境。','销售：核实订单、交付与客户采购口径，避免将工艺应用推断为设备销量。']},
 'custom':{'name':'新研究空间','industry':'自定义行业','aliases':{},'stages':['合作/计划','产品发布','客户验证','订单/交付','待核查'],
           'checks':['核对来源、事件主体、范围及事实证据。','明确商业假设和需要补充的证据。']}
}
MONITORS={
 'auto':[
  {'name':'Desay SV News Center','url':'https://en.desaysv.com/news.html','keywords':['cockpit','driving','computing','ADAS','智能']},
  {'name':'Bosch 新闻中心','url':'https://www.bosch-presse.de/pressportal/de/en/','keywords':['cockpit','ADAS','central computer','vehicle computer','automotive']},
  {'name':'Hyundai Mobis 新闻中心','url':'https://www.mobis.com/en/aboutus/press.do','keywords':['cockpit','ADAS','controller','vehicle','mobility']},
 ],
 'semi':[
  {'name':'ASML 投资者新闻','url':'https://www.investor.asml.com/news/press-releases','keywords':['EUV','lithography','collaboration','high-volume','net sales']},
  {'name':'Applied Materials 新闻','url':'https://www.appliedmaterials.com/us/en/newsroom/press-releases.html','keywords':['system','semiconductor','packaging','etch','deposition']},
  {'name':'Lam Research 新闻','url':'https://newsroom.lamresearch.com/news-releases','keywords':['etch','deposition','technology','system','semiconductor']},
 ]}
def preset(key):
    if key not in PRESETS:raise ValueError('Unknown industry preset')
    return json.loads(json.dumps(PRESETS[key],ensure_ascii=False))
def profile(s):
    with s.db() as c:
        row=c.execute("SELECT value FROM meta WHERE key='industry_profile'").fetchone()
    return json.loads(row[0]) if row else preset('auto')
def validate_profile(data):
    aliases=data.get('aliases',{})
    if not isinstance(aliases,dict) or len(aliases)>80:raise ValueError('Aliases must be an object of up to 80 entries')
    def strings(arr,n,limit):
        if not isinstance(arr,list) or len(arr)>n:raise ValueError('Invalid list')
        return list(dict.fromkeys(text(x,limit,'entry',True) for x in arr))
    stages=strings(data.get('stages',[]),20,80)
    if '待核查' not in stages:stages.append('待核查')
    return {'name':text(data.get('name',''),100,'name',True),'industry':text(data.get('industry',''),100,'industry',True),
        'aliases':{text(k,80,'alias',True):strings(v,15,80) for k,v in aliases.items()},
        'stages':stages,'checks':strings(data.get('checks',[]),12,250)}
def update_profile(s,data,epoch):
    p=validate_profile(data)
    with s.db(True) as c:
        s.check_epoch(c,epoch)
        c.execute("INSERT OR REPLACE INTO meta VALUES('industry_profile',?)",(json.dumps(p,ensure_ascii=False),))
        s._log(c,None,'industry_profile','changed')
    s.daily_backup()
    return p
