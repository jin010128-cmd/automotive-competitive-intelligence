"""One loopback process, independent industry SQLite files, no cross-space query."""
from __future__ import annotations
import json, os, re, threading
from pathlib import Path
from fastapi import FastAPI,Request
from fastapi.responses import FileResponse,JSONResponse,RedirectResponse
from .app import create_app,HERE
from .store import Store,uid,Conflict,Missing,ROOT,text
from .profiles import preset,profile,update_profile
from .collection import Collector
class Hub:
    def __init__(self,home,test=False,fetcher=None):
        self.home=Path(home).resolve();self.home.mkdir(parents=True,exist_ok=True);self.root=self.home/'spaces';self.root.mkdir(exist_ok=True,mode=0o700)
        self.test=test;self.fetcher=fetcher;self.lock=threading.RLock();self.apps={};self.stop=threading.Event()
        self.external=os.environ.get('CI_BACKUP_DIR')
        self.base=self.open('default')
        if not self.base[1].monitors():self.base[1].install_presets('auto',self.base[0].info()['epoch'])
        self.portal=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
        @self.portal.middleware('http')
        async def local(request,call_next):
            host=request.headers.get('host','')
            if host.split(':',1)[0] not in ({'127.0.0.1','localhost'}|({'testserver'} if test else set())):return JSONResponse({'detail':'Local host required'},403)
            if request.method not in ('GET','HEAD') and (request.headers.get('x-workbench-client')!='local-ui' or request.headers.get('origin','http://'+host)!='http://'+host):return JSONResponse({'detail':'Unexpected write'},403)
            r=await call_next(request);r.headers['Cache-Control']='no-store';r.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'";return r
        @self.portal.exception_handler(ValueError)
        async def invalid(r,e):return JSONResponse({'detail':str(e)},400)
        @self.portal.get('/spaces')
        def spaces():return FileResponse(HERE/'static'/'spaces.html')
        @self.portal.get('/spaces/api')
        def listing():return self.list()
        @self.portal.post('/spaces/api')
        def create(data:dict):return self.create(data)
    def open(self,key):
        if not re.fullmatch(r'default|[a-f0-9]{32}',key):raise Missing('Invalid workspace')
        with self.lock:
            if key not in self.apps:
                path=self.home if key=='default' else self.root/key
                if key!='default' and not (path/'research.sqlite3').is_file():raise Missing('Workspace not found')
                backup_dir=Path(self.external)/key if self.external else None
                s=Store(path,seed=key=='default',backup_dir=backup_dir)
                col=Collector(s,self.fetcher) if self.fetcher else Collector(s)
                self.apps[key]=(s,col,create_app(s,test=self.test,collector=col))
            return self.apps[key]
    def list(self):
        out=[]
        for key in ['default']+[p.name for p in sorted(self.root.iterdir()) if p.is_dir() and re.fullmatch(r'[a-f0-9]{32}',p.name) and (p/'research.sqlite3').is_file()]:
            s,_,_=self.open(key);out.append({'id':key,'name':profile(s)['name'],'industry':profile(s)['industry'],'source_count':s.info()['source_count'],'url':'/' if key=='default' else '/w/'+key+'/'})
        return out
    def create(self,data):
        p=preset(data.get('preset','custom'))
        p['name']=text(data.get('name') or p['name'],100,'name',True)
        with self.lock:
            if len(self.list())>=20:raise ValueError('At most 20 local workspaces')
            key=uid();path=self.root/key
            s=Store(path,seed=False,backup_dir=Path(self.external)/key if self.external else None)
            e=s.info()['epoch'];update_profile(s,p,e)
            col=Collector(s,self.fetcher) if self.fetcher else Collector(s)
            col.install_presets(data.get('preset','custom'),e)
            if data.get('preset')=='semi' and data.get('examples') is True:
                with s.db(True) as c:
                    for r in json.loads((ROOT/'data/semiconductor_public_examples.json').read_text(encoding='utf-8')):
                        c.execute('INSERT INTO sources VALUES(?,?,?,?,?,?,?,?,?,?,?)',(r['id'],'Public publisher example',r['title'],r['company'],r['scope'],r['date'],r['url'],r['stage'],r['evidence'],r['fact'],r['boundary']))
            if data.get('preset')=='edrive' and data.get('examples') is True:
                with s.db(True) as c:
                    for r in json.loads((ROOT/'data/edrive_public_sources.json').read_text(encoding='utf-8')):
                        c.execute('INSERT INTO sources VALUES(?,?,?,?,?,?,?,?,?,?,?)',(r['id'],'Public source / curated',r['title'],r['company'],r['scope'],r['date'],r['url'],r['stage'],r['evidence'],r['fact'],r['boundary']))
                        c.execute('INSERT INTO source_relationships VALUES(?,?,?,?)',(r['id'],r['relationship'],r['relationship_reason'],r['relationship_url']))
                    for r in json.loads((ROOT/'data/edrive_installations.json').read_text(encoding='utf-8')):
                        columns=list(r)
                        c.execute('INSERT INTO installations('+','.join(columns)+') VALUES('+','.join('?' for _ in columns)+')',list(r.values()))
            s.backup('checkpoint')
            self.apps[key]=(s,col,create_app(s,test=self.test,collector=col))
            return {'id':key,'url':'/w/'+key+'/'}
    def tick(self):
        for row in self.list():
            if self.stop.is_set():break
            s,col,_=self.open(row['id'])
            try:col.scan(s.info()['epoch'],scheduled=True);s.daily_backup()
            except (Conflict,Missing,ValueError,OSError):pass
    def start(self):
        def loop():
            while not self.stop.is_set():
                try:self.tick()
                except Exception:pass # per-source failures are already recorded; no secret logs
                self.stop.wait(60)
        t=threading.Thread(target=loop,daemon=True);t.start();return t
    def close(self):
        self.stop.set()
        for s,_,_ in list(self.apps.values()):
            try:
                items=s.backups_list()
                if not items or items[0].get('source_mtime_ns')!=s.path.stat().st_mtime_ns:s.backup('checkpoint')
            except Exception:pass
    async def __call__(self,scope,receive,send):
        if scope['type']!='http':return await self.base[2](scope,receive,send)
        path=scope['path']
        if path=='/spaces' or path=='/spaces/api':return await self.portal(scope,receive,send)
        if path.startswith('/w/'):
            parts=path.split('/',3);key=parts[2]
            try:app=self.open(key)[2]
            except Missing:return await JSONResponse({'detail':'Workspace not found'},404)(scope,receive,send)
            if len(parts)==3:return await RedirectResponse('/w/'+key+'/',307)(scope,receive,send)
            sub=dict(scope);sub['path']='/'+parts[3];sub['raw_path']=sub['path'].encode();sub['root_path']=''
            return await app(sub,receive,send)
        return await self.base[2](scope,receive,send)
