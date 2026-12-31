"""Bounded RSS/Atom and official index discovery. Network explicitly opt-in, never auto-approve."""
import argparse,json,urllib.request,urllib.robotparser,urllib.parse,xml.etree.ElementTree as ET,re,hashlib
from html.parser import HTMLParser
from pathlib import Path
from intelligence import canonical,R
class Links(HTMLParser):
 def __init__(self):super().__init__();self.links=[];self.current=None
 def handle_starttag(self,tag,attrs):
  if tag=='a':self.current=[dict(attrs).get('href',''),'']
 def handle_data(self,text):
  if self.current:self.current[1]+=text
 def handle_endtag(self,tag):
  if tag=='a' and self.current:self.links.append(self.current);self.current=None
def discover(content,base,host):
 rows=[]
 try:
  root=ET.fromstring(content)
  if root.tag.lower().endswith("html"):raise ET.ParseError("HTML index")
  for x in root.findall('.//item')+root.findall('.//{*}entry'):
   link=x.findtext('link') or ''
   if not link:
    obj=x.find('{*}link');link=obj.get('href','') if obj is not None else ''
   rows.append((link,x.findtext('title') or x.findtext('{*}title') or ''))
 except ET.ParseError:
  parser=Links();parser.feed(content);rows=parser.links
 out={}
 for path,title in rows:
  title=' '.join(title.split())
  if not path or not title or not re.search(r'ADAS|cockpit|central comput|舱驾|座舱|HPC|智能驾驶|中央计算',title,re.I):continue
  try:u=canonical(urllib.parse.urljoin(base,path))
  except ValueError:continue
  if urllib.parse.urlsplit(u).hostname!=host:continue
  out[u]={'candidate_id':hashlib.sha256(u.encode()).hexdigest()[:12],'url':u,'title':title[:300],'publication_date':None,'review_status':'待人工审核','source_index':base}
 return list(out.values())
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None
def fetch(url,host):
 if urllib.parse.urlsplit(canonical(url)).hostname!=host:raise ValueError('unapproved host')
 opener=urllib.request.build_opener(NoRedirect())
 useragent='PortfolioResearchBot/1.0'
 def get(u):
  with opener.open(urllib.request.Request(u,headers={'User-Agent':useragent}),timeout=15) as f:
   raw=f.read(1000001)
   if len(raw)>1000000:raise ValueError('response too large')
   return raw.decode(f.headers.get_content_charset() or 'utf8',errors='replace')
 rp=urllib.robotparser.RobotFileParser();rp.parse(get('https://'+host+'/robots.txt').splitlines())
 if not rp.can_fetch(useragent,url):raise PermissionError('robots.txt disallows')
 return get(url)
def run(live=False):
 sources=json.loads((R/'data/collector_sources.json').read_text())
 known={canonical(x['url']) for x in json.loads((R/'data/events.json').read_text())};found={};log=[]
 for x in sources:
  try:
   body=fetch(x['url'],x['host']) if live else (R/x['fixture']).read_text()
   candidates=discover(body,x['url'],x['host'])
   for c in candidates:
    if c['url'] not in known:found[c['url']]=c
   log.append({'source':x['url'],'status':'ok','count':len(candidates)})
  except Exception as e:log.append({'source':x['url'],'status':'error','error':type(e).__name__})
 result={'mode':'live opt-in' if live else 'synthetic fixture; no real source fetched','candidates':list(found.values()),'log':log}
 (R/'outputs/discovery_queue.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));return result
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--live',action='store_true');a=p.parse_args();print(json.dumps(run(a.live),ensure_ascii=False))
