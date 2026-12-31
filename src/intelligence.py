"""Research event registry; conservative scope-specific stage checks.
Source excerpts are curated public-source evidence, not full announcements.
"""
import re,json,csv,collections
from datetime import date
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
from pathlib import Path
R=Path(__file__).resolve().parents[1]
STAGES=['研发合作','技术发布','道路测试','订单披露','实际装车/量产','待核查']
ASOF='2026-12-31'
def canonical(url):
 u=urlsplit(url)
 if u.scheme!='https' or not u.hostname or u.username or u.password or u.port not in (None,443):raise ValueError('invalid public HTTPS source')
 return urlunsplit(('https',u.hostname.lower(),u.path.rstrip('/') or '/',urlencode(sorted((k,v) for k,v in parse_qsl(u.query) if not k.startswith('utm_'))),''))
def classify(text):
 """Deterministic, small, bilingual classification aid; not a fact verifier.
 Operates on individual claim sentences. If contradictory cues, flag for review.
 """
 t=text.lower().replace('‑','-').replace('–','-')
 explicit_sop=bool(re.search(r'首次大规模装车量产|已(?:实现|正式|开始)?量产|已批量交付|already deployed in mass-produced vehicles|went into series production|has entered series production|已装车量产',t))
 neg_sop=bool(re.search(r'尚未量产|未量产|未进入量产|预计量产|计划量产|即将进入量产|expected start of production|planned (?:to be put into )?mass production|production-ready|not yet in (?:mass|series) production|not in production|expected to start production',t))
 order=bool(re.search(r'已获.{0,35}订单|获.{0,10}定点|secured.{0,35}design win|won.{0,20}order|已获得项目定点',t))
 road=bool(re.search(r'passed road test|已(?:经)?通过道路测试|完成道路测试',t))
 neg=bool(re.search(r'未通过道路测试|尚未通过道路测试|not passed road test|未获订单|not secured',t))
 if neg:return '待核查'
 if explicit_sop and neg_sop:return '待核查'
 if explicit_sop:return '实际装车/量产'
 if order:return '订单披露'
 if road:return '道路测试'
 if re.search(r'unveiled|showcase|is sampling|发布|展示|概念验证|poc|送样',t):return '技术发布'
 if re.search(r'collaborat|partner|合作|联合研发|jointly develop|supports diverse hardware setups',t):return '研发合作'
 return '待核查'
def validate_event(x):
 req=['id','date','company','role','product','scope','stage','publisher','url','title','evidence','fact','caveat','action']
 for k in req:
  if not x.get(k):raise ValueError('missing '+k)
 if x['stage'] not in STAGES or x['role'] not in ['系统供应商','芯片生态']:raise ValueError('enum')
 if not re.fullmatch(r'E\d{2,}',x['id']):raise ValueError('ID')
 if date.fromisoformat(x['date'])>date.fromisoformat(ASOF):raise ValueError('future source')
 canonical(x['url'])
 if x['stage'] in ['实际装车/量产','订单披露','道路测试'] and classify(x['evidence'])!=x['stage']:raise ValueError('high-stage claim needs explicit evidence')
 return True
def build(events):
 ids=set();urls=set();latest={}
 for e in sorted(events,key=lambda x:(x['date'],x['id'])):
  validate_event(e);u=canonical(e['url'])
  if e['id'] in ids or u in urls:raise ValueError('duplicate ID/source URL; separate claims require explicit claim key')
  ids.add(e['id']);urls.add(u)
  k=(e['company'],e['product'],e['scope'])
  latest[k]=e
 return {'as_of':ASOF,'events':events,'latest':list(latest.values()),'source_count':len(urls),'stage_counts':dict(collections.Counter(e['stage'] for e in events))}
def generate():
 events=json.loads((R/'data/events.json').read_text())
 data=build(events)
 out=R/'outputs';out.mkdir(exist_ok=True)
 (out/'registry.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
 for name,rows in [('event_register',events),('latest_by_product',data['latest'])]:
  with (out/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
   w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 h=(R/'src/dashboard.html').read_text().replace('__DATA__',json.dumps(data,ensure_ascii=False).replace('</','<\\/'))
 (R/'docs/index.html').write_text(h,encoding='utf-8')
 return data
if __name__=='__main__':
 d=generate();print('sources',d['source_count'],'product/scopes',len(d['latest']),'stages',d['stage_counts'])
