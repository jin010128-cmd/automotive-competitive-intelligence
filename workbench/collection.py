"""Opt-in, rate-bounded official source discovery. No redirects, arbitrary execution or auto-approval."""
from __future__ import annotations
import datetime as dt, email.utils, hashlib, http.client, ipaddress, json, re, socket, ssl, threading, urllib.robotparser
from html.parser import HTMLParser
from urllib.parse import urlsplit,urlunsplit,urljoin
from xml.etree import ElementTree
from .store import text,uid,now,Conflict,Missing
from .profiles import MONITORS
MAX_BODY=1_500_000
AGENT='PortfolioResearchWorkbench/1.0'
def canonical(url):
    url=text(url,2000,'HTTPS URL',True)
    if any(ord(x)<33 for x in url): raise ValueError('Invalid URL whitespace')
    u=urlsplit(url)
    if u.scheme!='https' or not u.hostname or u.username or u.password or u.port not in (None,443):
        raise ValueError('HTTPS public URL with port 443 required')
    host=u.hostname.lower().rstrip('.')
    if not re.fullmatch(r'[a-z0-9.-]+',host) or '.' not in host:raise ValueError('Public DNS hostname required')
    try:ipaddress.ip_address(host)
    except ValueError:pass
    else:raise ValueError('IP literal is not allowed')
    if host.endswith(('.local','.localhost','.internal','.test','.invalid')):raise ValueError('Non-public host blocked')
    return urlunsplit(('https',host,u.path or '/',u.query,''))
def public_ips(host):
    addresses=list(dict.fromkeys(x[4][0] for x in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)))
    if not addresses or any(not ipaddress.ip_address(a).is_global or ipaddress.ip_address(a).is_multicast or ipaddress.ip_address(a).is_reserved for a in addresses):raise PermissionError('Non-public DNS resolution blocked')
    return addresses
class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self,hostname,ip):
        super().__init__(hostname,port=443,timeout=12,context=ssl.create_default_context());self.ip=ip
    def connect(self):
        raw=socket.create_connection((self.ip,443),self.timeout)
        try:self.sock=self._context.wrap_socket(raw,server_hostname=self.host)
        except BaseException:raw.close();raise
def request_page(url):
    u=urlsplit(canonical(url));ip=public_ips(u.hostname)[0]
    conn=PinnedHTTPS(u.hostname,ip)
    try:
        conn.request('GET',(u.path or '/')+('?' +u.query if u.query else ''),headers={'User-Agent':AGENT,'Accept':'text/html, application/rss+xml, application/atom+xml, text/xml, text/plain','Accept-Encoding':'identity'})
        r=conn.getresponse();status=r.status;kind=r.getheader('Content-Type','').lower()
        if status==404:return status,''
        if status!=200:raise OSError(f'HTTP {status}; redirects, authentication and challenge pages are not bypassed')
        if not any(x in kind for x in ('text/','xml','rss','atom')):raise ValueError('Unapproved content type')
        raw=r.read(MAX_BODY+1)
        if len(raw)>MAX_BODY:raise ValueError('Response size exceeded')
        charset=re.search(r'charset=([\w-]+)',kind)
        try:return status,raw.decode(charset.group(1) if charset else 'utf-8',errors='replace')
        except LookupError:return status,raw.decode('utf-8',errors='replace')
    finally:conn.close()
def fetch(url):
    url=canonical(url);u=urlsplit(url);status,body=request_page('https://'+u.hostname+'/robots.txt')
    if status==200:
        parser=urllib.robotparser.RobotFileParser();parser.parse(body.splitlines())
        if not parser.can_fetch(AGENT,url):raise PermissionError('robots.txt disallows retrieval')
    elif status!=404:raise PermissionError('robots policy unavailable')
    status,body=request_page(url)
    if status!=200:raise OSError('Source not found')
    return body
class Links(HTMLParser):
    def __init__(self):super().__init__();self.active=None;self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag=='a':self.active=[dict(attrs).get('href',''),'']
    def handle_data(self,data):
        if self.active:self.active[1]+=data
    def handle_endtag(self,tag):
        if tag=='a' and self.active:self.links.append((*self.active,'',''));self.active=None
class Plain(HTMLParser):
    def __init__(self):super().__init__();self.parts=[];self.depth=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','noscript'):self.depth+=1
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript'):self.depth=max(0,self.depth-1)
    def handle_data(self,data):
        if not self.depth:self.parts.append(data)
def clean(v):
    p=Plain();p.feed(v or '');return ' '.join(' '.join(p.parts).split())
def date_only(v):
    if not v:return ''
    try:return dt.date.fromisoformat(v[:10]).isoformat()
    except ValueError:
        try:return email.utils.parsedate_to_datetime(v).date().isoformat()
        except (ValueError,TypeError,OverflowError):return ''
def discover(body,index,keywords):
    rows=[]
    try:
        root=ElementTree.fromstring(body)
        if root.tag.lower().endswith('html'):raise ElementTree.ParseError()
        for x in root.findall('.//item')+root.findall('.//{*}entry'):
            def val(*names):
                for name in names:
                    v=x.findtext(name)
                    if v:return v
                return ''
            link=val('link')
            if not link:
                n=x.find('{*}link');link=n.attrib.get('href','') if n is not None else ''
            rows.append((link,val('title','{*}title'),val('pubDate','{*}published','{*}updated'),val('description','{*}summary')))
    except ElementTree.ParseError:
        parser=Links();parser.feed(body);rows=parser.links
    host=urlsplit(index).hostname;out={}
    for link,title,date,excerpt in rows:
        title=clean(title)[:300];excerpt=clean(excerpt)[:500]
        if not title or not link or len(title)<8:continue
        if keywords and not any(k.lower() in (title+' '+excerpt).lower() for k in keywords):continue
        try:url=canonical(urljoin(index,link))
        except ValueError:continue
        if urlsplit(url).hostname!=host or url==index:continue
        if url in out:
            if not out[url]['published']:out[url]['published']=date_only(date)
            if not out[url]['excerpt']:out[url]['excerpt']=excerpt
        else:out[url]={'url':url,'title':title,'published':date_only(date),'excerpt':excerpt}
        if len(out)>=50:break
    return list(out.values())
class ArticlePreview(HTMLParser):
    """Keep only a short paragraph and explicit publication metadata, never full pages."""
    def __init__(self):
        super().__init__();self.parts=[];self.active=None;self.published=''
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='meta' and (a.get('property','').lower() in ('article:published_time','datepublished') or a.get('itemprop','').lower()=='datepublished' or a.get('name','').lower() in ('datepublished','publication_date','pubdate')):
            self.published=self.published or date_only(a.get('content',''))
        if tag=='p':self.active=[]
    def handle_data(self,v):
        if self.active is not None:self.active.append(v)
    def handle_endtag(self,tag):
        if tag=='p' and self.active is not None:
            v=' '.join(' '.join(self.active).split())
            if len(v)>=40:self.parts.append(v)
            self.active=None
def preview_extract(body,keywords):
    parser=ArticlePreview();parser.feed(body)
    matched=[v for v in parser.parts if any(k.lower() in v.lower() for k in keywords)]
    # No inferred publication date and no guessed facts.
    return {'published':parser.published,'excerpt':(matched or parser.parts or [''])[0][:500]}
class Collector:
    def __init__(self,s,fetcher=fetch):self.s=s;self.fetcher=fetcher;self.lock=threading.Lock()
    def monitors(self):
        with self.s.db() as c:return [{**dict(r),'keywords':json.loads(r['keywords'])} for r in c.execute('SELECT * FROM monitors ORDER BY name')]
    def register(self,data,epoch,mid=None):
        name=text(data.get('name',''),100,'name',True);url=canonical(data.get('url',''))
        kw=data.get('keywords',[])
        if not isinstance(kw,list) or len(kw)>20:raise ValueError('At most 20 keywords')
        kw=[text(x,80,'keyword',True) for x in kw]
        hours=data.get('interval_hours',0)
        if type(hours)!=int or hours not in (0,6,12,24,48,168):raise ValueError('Unsupported schedule')
        if hours and data.get('consent') is not True:raise ValueError('Explicit opt-in for scheduled public network access')
        with self.s.db(True) as c:
            self.s.check_epoch(c,epoch)
            if mid:
                old=c.execute('SELECT * FROM monitors WHERE id=?',(mid,)).fetchone()
                if not old:raise Missing('Monitor not found')
                if old['revision']!=data.get('revision'):raise Conflict('Monitor changed')
                if old['url']!=url:raise ValueError('Register a new monitor to change URL')
                c.execute('UPDATE monitors SET name=?,keywords=?,interval_hours=?,revision=? WHERE id=?',(name,json.dumps(kw,ensure_ascii=False),hours,uid(),mid))
            else:
                if c.execute('SELECT COUNT(*) FROM monitors').fetchone()[0]>=30:raise ValueError('At most 30 monitors in one workspace')
                if c.execute('SELECT 1 FROM monitors WHERE url=?',(url,)).fetchone():raise Conflict('Source already registered')
                mid=uid();c.execute('INSERT INTO monitors VALUES(?,?,?,?,?,?,?)',(mid,name,url,json.dumps(kw,ensure_ascii=False),hours,'',uid()))
            self.s._log(c,None,'monitor_saved',mid)
        self.s.daily_backup()
        return mid
    def install_presets(self,key,epoch):
        for m in MONITORS.get(key,[]):
            try:self.register(m,epoch)
            except Conflict:pass
    def scan(self,epoch,mid=None,consent=False,scheduled=False):
        if not scheduled and consent is not True:raise ValueError('Confirm public network access before scan')
        if not self.lock.acquire(False):raise Conflict('A collection run is already in progress')
        results=[]
        try:
            for m in self.monitors():
                if mid and m['id']!=mid:continue
                if scheduled:
                    if not m['interval_hours']:continue
                    if m['last_attempt'] and (dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(m['last_attempt'])).total_seconds()<m['interval_hours']*3600:continue
                with self.s.db() as c:self.s.check_epoch(c,epoch)
                try:
                    rows=discover(self.fetcher(m['url']),m['url'],m['keywords']);status='ok';detail='Only candidate links; no stage approval.'
                except Exception as e:
                    rows=[];status='error';detail=type(e).__name__+': '+('HTTP/robots/network or parse failure; inspect source manually.')
                stamp=now();new=0
                with self.s.db(True) as c:
                    self.s.check_epoch(c,epoch)
                    # An edit while network was running invalidates the operation.
                    cur=c.execute('SELECT revision FROM monitors WHERE id=?',(m['id'],)).fetchone()
                    if cur is None or cur[0]!=m['revision']:continue
                    known=set()
                    for r in c.execute('SELECT url FROM sources'):
                        try:known.add(canonical(r[0]))
                        except ValueError:pass
                    for r in rows:
                        if r['url'] in known:continue
                        new+=c.execute('INSERT OR IGNORE INTO candidates VALUES(?,?,?,?,?,?,?,?,?,?,?)',(uid(),m['id'],r['url'],r['title'],r['published'],r['excerpt'],stamp,'pending',None,'',uid())).rowcount
                    c.execute('UPDATE monitors SET last_attempt=? WHERE id=?',(stamp,m['id']))
                    c.execute('INSERT INTO collection_runs VALUES(?,?,?,?,?,?)',(uid(),m['id'],stamp,status,new,detail))
                results.append({'monitor':m['name'],'status':status,'new':new,'detail':detail})
            if mid and not results:raise Missing('Monitor not found or changed')
            self.s.daily_backup();return results
        finally:self.lock.release()
    def candidates(self):
        with self.s.db() as c:return [dict(r) for r in c.execute("SELECT * FROM candidates ORDER BY CASE state WHEN 'pending' THEN 0 ELSE 1 END,discovered DESC,id DESC LIMIT 250")]
    def history(self):
        with self.s.db() as c:return [dict(r) for r in c.execute('SELECT r.*,m.name FROM collection_runs r JOIN monitors m ON m.id=r.monitor_id ORDER BY r.created DESC LIMIT 100')]
    def preview(self,cid,epoch,consent=False):
        if consent is not True:raise ValueError('Confirm retrieval of original public source')
        with self.s.db() as c:
            self.s.check_epoch(c,epoch)
            r=c.execute('SELECT c.*,m.keywords FROM candidates c JOIN monitors m ON m.id=c.monitor_id WHERE c.id=?',(cid,)).fetchone()
            if not r:raise Missing('Candidate missing')
            if r['state']!='pending':raise Conflict('Candidate already reviewed')
            r=dict(r)
        try:p=preview_extract(self.fetcher(r['url']),json.loads(r['keywords']))
        except Exception:return {'status':'error','message':'Original page could not be retrieved; open source manually. Existing information was retained.'}
        if not p['excerpt'] and not p['published']:return {'status':'empty','message':'No extractable paragraph or publication date; verify manually.'}
        with self.s.db(True) as c:
            self.s.check_epoch(c,epoch)
            cur=c.execute('SELECT revision,state FROM candidates WHERE id=?',(cid,)).fetchone()
            if not cur or cur['revision']!=r['revision'] or cur['state']!='pending':raise Conflict('Candidate changed')
            c.execute('UPDATE candidates SET excerpt=?,published=?,revision=? WHERE id=?',(p['excerpt'] or r['excerpt'],r['published'] or p['published'],uid(),cid))
            out=dict(c.execute('SELECT * FROM candidates WHERE id=?',(cid,)).fetchone())
            self.s._log(c,None,'candidate_preview',cid)
        self.s.daily_backup();return {'status':'ok','candidate':out}
    def decide(self,cid,data,epoch):
        choice=data.get('decision');note=text(data.get('note',''),4000,'Review note',True)
        if choice not in ('register','dismiss'):raise ValueError('Unknown decision')
        with self.s.db(True) as c:
            self.s.check_epoch(c,epoch)
            r=c.execute('SELECT * FROM candidates WHERE id=?',(cid,)).fetchone()
            if not r:raise Missing('Candidate missing')
            if r['revision']!=data.get('revision') or r['state']!='pending':raise Conflict('Candidate already reviewed or changed')
            sid=None
            if choice=='register':
                if not data.get('confirm') is True:raise ValueError('Confirm reading original public evidence')
                date=data.get('published','')
                if not date_only(date) or date_only(date)!=date:raise ValueError('Publication date YYYY-MM-DD required')
                sid='local/'+uid()
                row=(sid,'Human registered / unverified',text(data.get('title',r['title']),200,'title',True),
                     text(data.get('company',''),120,'company',True),text(data.get('product_scope',''),200,'scope',True),date,r['url'],'待核查',
                     text(data.get('evidence',''),500,'evidence',True),text(data.get('fact',''),4000,'fact'),note)
                c.execute('INSERT INTO sources VALUES(?,?,?,?,?,?,?,?,?,?,?)',row)
            c.execute('UPDATE candidates SET state=?,source_id=?,review_note=?,revision=? WHERE id=?',('registered' if sid else 'dismissed',sid,note,uid(),cid))
            self.s._log(c,None,'candidate_review',cid)
        self.s.daily_backup();return {'source_id':sid}
