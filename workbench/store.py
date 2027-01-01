"""Single-user, local SQLite store. Explicit transactions and versioned tasks."""
from __future__ import annotations
import csv, hashlib, io, json, os, re, sqlite3, threading, uuid
from contextlib import contextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]
SCHEMA=4
STATUSES={'draft','in_progress','review','done'}
DISPOSITIONS={'pending','monitor','request_evidence','reject'}
RELATIONSHIPS=('待核实','竞品','股东/关联方','客户','供应商','车企自供')
SCOPE_FIELDS=('period_start','period_end','product_scope','vehicle_scope','geography','basis','unit','series')
class Conflict(Exception): pass
class Missing(Exception): pass
def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
def uid(): return uuid.uuid4().hex
def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()
def text(value, limit, name, required=False):
    if not isinstance(value,str) or len(value)>limit or (required and not value.strip()):
        raise ValueError(f'{name} is required or too long')
    return value.strip() if required else value

DDL="""
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY,title TEXT NOT NULL,question TEXT NOT NULL,scope TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('draft','in_progress','review','done')),
 notes TEXT NOT NULL,deleted INTEGER NOT NULL CHECK(deleted IN (0,1)),
 version INTEGER NOT NULL,revision TEXT NOT NULL,created TEXT NOT NULL,updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS task_versions(task_id TEXT NOT NULL REFERENCES tasks(id),version INTEGER NOT NULL,
 snapshot TEXT NOT NULL,operation TEXT NOT NULL,created TEXT NOT NULL,PRIMARY KEY(task_id,version));
CREATE TABLE IF NOT EXISTS sources(id TEXT PRIMARY KEY,origin TEXT NOT NULL,title TEXT NOT NULL,company TEXT NOT NULL,
 product_scope TEXT NOT NULL,published TEXT NOT NULL,url TEXT NOT NULL,stage TEXT NOT NULL,
 evidence TEXT NOT NULL,fact TEXT NOT NULL,boundary TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS task_sources(task_id TEXT NOT NULL REFERENCES tasks(id),source_id TEXT NOT NULL REFERENCES sources(id),
 disposition TEXT NOT NULL CHECK(disposition IN ('pending','monitor','request_evidence','reject')),
 note TEXT NOT NULL,reviewer TEXT NOT NULL,revision TEXT NOT NULL,updated TEXT NOT NULL,
 PRIMARY KEY(task_id,source_id));
CREATE TABLE IF NOT EXISTS activity(id INTEGER PRIMARY KEY AUTOINCREMENT,task_id TEXT,operation TEXT NOT NULL,detail TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS agent_runs(id TEXT PRIMARY KEY,task_id TEXT NOT NULL REFERENCES tasks(id),
 question TEXT NOT NULL,keywords TEXT NOT NULL,mode TEXT NOT NULL,model TEXT NOT NULL,
 status TEXT NOT NULL,plan TEXT NOT NULL,report TEXT NOT NULL,error TEXT NOT NULL,
 created TEXT NOT NULL,updated TEXT NOT NULL,saved_version INTEGER);
CREATE TABLE IF NOT EXISTS agent_steps(run_id TEXT NOT NULL REFERENCES agent_runs(id),step INTEGER NOT NULL,
 tool TEXT NOT NULL,args TEXT NOT NULL,result TEXT NOT NULL,created TEXT NOT NULL,
 PRIMARY KEY(run_id,step));
CREATE TABLE IF NOT EXISTS monitors(id TEXT PRIMARY KEY,name TEXT NOT NULL,url TEXT NOT NULL UNIQUE,keywords TEXT NOT NULL,
 interval_hours INTEGER NOT NULL DEFAULT 0,last_attempt TEXT NOT NULL DEFAULT '',revision TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS candidates(id TEXT PRIMARY KEY,monitor_id TEXT NOT NULL REFERENCES monitors(id),url TEXT NOT NULL UNIQUE,
 title TEXT NOT NULL,published TEXT NOT NULL,excerpt TEXT NOT NULL,discovered TEXT NOT NULL,
 state TEXT NOT NULL,source_id TEXT REFERENCES sources(id),review_note TEXT NOT NULL,revision TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS collection_runs(id TEXT PRIMARY KEY,monitor_id TEXT NOT NULL REFERENCES monitors(id),
 created TEXT NOT NULL,status TEXT NOT NULL,discovered INTEGER NOT NULL,detail TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS grounded_answers(id TEXT PRIMARY KEY,run_id TEXT NOT NULL REFERENCES agent_runs(id),created TEXT NOT NULL,model TEXT NOT NULL,result TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS feedback(id TEXT PRIMARY KEY,task_id TEXT REFERENCES tasks(id),created TEXT NOT NULL,
 kind TEXT NOT NULL,manual_minutes REAL,agent_minutes REAL,quality TEXT NOT NULL,note TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS stage_history(id INTEGER PRIMARY KEY AUTOINCREMENT,source_id TEXT NOT NULL REFERENCES sources(id),
 old_stage TEXT NOT NULL,new_stage TEXT NOT NULL,reason TEXT NOT NULL,quote TEXT NOT NULL,previous_quote TEXT NOT NULL,operation TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS source_relationships(source_id TEXT PRIMARY KEY REFERENCES sources(id),relationship TEXT NOT NULL,reason TEXT NOT NULL,url TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS installations(id TEXT PRIMARY KEY,company TEXT NOT NULL,period_start TEXT NOT NULL,period_end TEXT NOT NULL,
 product_scope TEXT NOT NULL,vehicle_scope TEXT NOT NULL,geography TEXT NOT NULL,basis TEXT NOT NULL,unit TEXT NOT NULL,series TEXT NOT NULL,
 quantity INTEGER NOT NULL CHECK(quantity>=0),share REAL NOT NULL CHECK(share>=0 AND share<=100),source_url TEXT NOT NULL,published TEXT NOT NULL,boundary TEXT NOT NULL);
"""
class Store:
    def __init__(self,home:Path,seed=True,backup_dir=None):
        self.home=Path(home).expanduser().resolve()
        self.home.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.backups=Path(backup_dir).expanduser().resolve() if backup_dir else self.home/'backups';self.backups.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.path=self.home/'research.sqlite3'
        self.lock=threading.RLock();self.backup_warning=None
        with self.lock,closing(self.connect()) as c:
            version=c.execute('PRAGMA user_version').fetchone()[0]
            if version not in (0,1,2,3,SCHEMA):raise ValueError('Unsupported database schema; preserve database and use compatible application')
            if version in (1,2,3):self.backup('before-migration')
            self._migrate(c)
            c.execute("INSERT OR IGNORE INTO meta VALUES('workspace_epoch',?)",(uid(),))
            if seed:self._seed(c)
            c.commit()
        if os.name=='posix':os.chmod(self.path,0o600)
        self.daily_backup()
    def _migrate(self,c):
        c.executescript("BEGIN IMMEDIATE;\n"+DDL+f"\nPRAGMA user_version={SCHEMA};\nCOMMIT;")
    def connect(self,path=None,readonly=False):
        if readonly:
            c=sqlite3.connect(Path(path).as_uri()+'?mode=ro',uri=True,timeout=10)
        else:c=sqlite3.connect(path or self.path,timeout=10)
        c.row_factory=sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('PRAGMA busy_timeout=10000')
        if not readonly:c.execute('PRAGMA synchronous=FULL')
        return c
    @contextmanager
    def db(self,write=False):
        with self.lock,closing(self.connect()) as c:
            if write:c.execute('BEGIN IMMEDIATE')
            try:
                yield c
                if write:c.commit()
            except BaseException:
                if write:c.rollback()
                raise
    def _seed(self,c):
        # Idempotent; existing source versions are not overwritten. V2 and V3 remain distinct.
        for e in json.loads((ROOT/'data/events.json').read_text(encoding='utf-8')):
            c.execute('INSERT OR IGNORE INTO sources VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                ('v2/'+e['id'],'V2 curated',e['product'],e['company'],e['scope'],e['date'],e['url'],e['stage'],e['evidence'],e['fact'],e['caveat']))
        for e in json.loads((ROOT/'data/public_claims_v3.json').read_text(encoding='utf-8')):
            c.execute('INSERT OR IGNORE INTO sources VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                ('v3/'+e['id'],'V3 candidate',e['target'],e['company'],e['scope'],e['date'],e['url'],'待核查',' | '.join(e['fragments']),e['fact'],e['boundary']))
        c.execute("""INSERT OR IGNORE INTO source_relationships SELECT id,'股东/关联方','中国汽车工程学会会员资料：联合汽车电子为中联汽车电子与德国罗伯特·博世的合资企业；仅指股权关系，不推断具体业务。','https://www.sae-china.org/omember/info.php?id=105' FROM sources WHERE company='Bosch'""")
    def _epoch(self,c):return c.execute("SELECT value FROM meta WHERE key='workspace_epoch'").fetchone()[0]
    def check_epoch(self,c,epoch):
        if epoch!=self._epoch(c):raise Conflict('Workspace changed after restore; reload before writing')
    def info(self):
        with self.db() as c:return {'epoch':self._epoch(c),'schema':SCHEMA,'path':str(self.path),'source_count':c.execute('SELECT COUNT(*) FROM sources').fetchone()[0],'backup_warning':self.backup_warning,'backup_path':str(self.backups)}
    def _task(self,c,tid):
        r=c.execute('SELECT * FROM tasks WHERE id=?',(tid,)).fetchone()
        if not r:raise Missing('Task not found')
        return dict(r)
    def _log(self,c,tid,op,detail):c.execute('INSERT INTO activity(task_id,operation,detail,created) VALUES(?,?,?,?)',(tid,op,detail,now()))
    def _record(self,c,tid,op):
        r=self._task(c,tid)
        c.execute('INSERT INTO task_versions VALUES(?,?,?,?,?)',(tid,r['version'],json.dumps(r,ensure_ascii=False),op,now()))
        self._log(c,tid,op,f"version {r['version']}")
        return r
    @staticmethod
    def fields(data):
        status=data.get('status','draft')
        if status not in STATUSES:raise ValueError('Invalid status')
        return (text(data.get('title',''),180,'title',True),text(data.get('question',''),4000,'question',True),
            text(data.get('scope',''),250,'scope'),status,text(data.get('notes',''),60000,'notes'))
    def create_task(self,data,epoch):
        values=self.fields(data);tid=uid();stamp=now()
        with self.db(True) as c:
            self.check_epoch(c,epoch)
            c.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?)',(tid,*values,0,1,uid(),stamp,stamp))
            r=self._record(c,tid,'create')
        self.daily_backup();return r
    def list_tasks(self,deleted=False):
        with self.db() as c:return [dict(x) for x in c.execute('SELECT * FROM tasks WHERE deleted=? ORDER BY updated DESC,id',(int(deleted),))]
    def task(self,tid):
        with self.db() as c:return self._task(c,tid)
    def _check(self,r,rev):
        if r['revision']!=rev:raise Conflict('This record has changed; reload and reconcile your draft')
    def update_task(self,tid,data,rev,epoch):
        vals=self.fields(data)
        with self.db(True) as c:
            self.check_epoch(c,epoch);r=self._task(c,tid);self._check(r,rev)
            if r['deleted']:raise Conflict('Restore task before editing')
            if tuple(r[k] for k in ('title','question','scope','status','notes'))==vals:return r
            c.execute('UPDATE tasks SET title=?,question=?,scope=?,status=?,notes=?,version=version+1,revision=?,updated=? WHERE id=?',(*vals,uid(),now(),tid))
            r=self._record(c,tid,'edit')
        self.daily_backup();return r
    def recycle(self,tid,deleted,rev,epoch):
        with self.db(True) as c:
            self.check_epoch(c,epoch);r=self._task(c,tid);self._check(r,rev)
            if bool(r['deleted'])==deleted:return r
            c.execute('UPDATE tasks SET deleted=?,version=version+1,revision=?,updated=? WHERE id=?',(int(deleted),uid(),now(),tid))
            r=self._record(c,tid,'recycle' if deleted else 'recover')
        self.daily_backup();return r
    def history(self,tid):
        with self.db() as c:
            self._task(c,tid)
            return [{'version':v['version'],'operation':v['operation'],'created':v['created'],'snapshot':json.loads(v['snapshot'])}
              for v in c.execute('SELECT * FROM task_versions WHERE task_id=? ORDER BY version DESC',(tid,))]
    def restore_version(self,tid,version,rev,epoch):
        with self.db(True) as c:
            self.check_epoch(c,epoch);r=self._task(c,tid);self._check(r,rev)
            if r['deleted']:raise Conflict('Recover task before restoring content')
            v=c.execute('SELECT snapshot FROM task_versions WHERE task_id=? AND version=?',(tid,version)).fetchone()
            if not v:raise Missing('Version not found')
            s=json.loads(v['snapshot']);vals=self.fields(s)
            c.execute('UPDATE tasks SET title=?,question=?,scope=?,status=?,notes=?,version=version+1,revision=?,updated=? WHERE id=?',(*vals,uid(),now(),tid))
            out=self._record(c,tid,f'restore version {version}')
        self.daily_backup();return out
    def library(self):
        with self.db() as c:return [dict(x) for x in c.execute("""
          SELECT s.*,COALESCE(r.relationship,'待核实') relationship,COALESCE(r.reason,'') relationship_reason,
          COALESCE(r.url,'') relationship_url,COALESCE((SELECT h.quote FROM stage_history h WHERE h.source_id=s.id ORDER BY h.id DESC LIMIT 1),s.evidence) verified_quote,COALESCE((SELECT MAX(h.id) FROM stage_history h WHERE h.source_id=s.id),0) stage_revision
          FROM sources s LEFT JOIN source_relationships r ON r.source_id=s.id ORDER BY published DESC,id""")]
    def search_sources(self,keywords,start='',end='',knowledge=False):
        from .matching import matches
        cols=('id','title','company','product_scope','fact','evidence','boundary') if knowledge else ('id','title','company','product_scope')
        rows=[r for r in self.library() if (not start or r['published']>=start) and (not end or r['published']<=end)
              and (not keywords or any(matches(k,r[col]) for k in keywords for col in cols))]
        return len(rows),rows[:50]
    def stage_history(self,sid):
        with self.db() as c:
            if not c.execute('SELECT 1 FROM sources WHERE id=?',(sid,)).fetchone():raise Missing('Source not found')
            return [dict(x) for x in c.execute('SELECT * FROM stage_history WHERE source_id=? ORDER BY id DESC',(sid,))]
    def update_stage(self,sid,stage,reason,quote,revision,epoch):
        from .profiles import profile
        reason=text(reason,2000,'核实理由',True);quote=text(quote,500,'核实原文',True)
        if stage not in set(profile(self)['stages'])|{'实际装车/量产'}:raise ValueError('阶段必须选自当前行业配置')
        with self.db(True) as c:
            self.check_epoch(c,epoch)
            row=c.execute('SELECT stage,evidence FROM sources WHERE id=?',(sid,)).fetchone()
            if not row:raise Missing('Source not found')
            latest=c.execute('SELECT COALESCE(MAX(id),0) FROM stage_history WHERE source_id=?',(sid,)).fetchone()[0]
            if type(revision) is not int or latest!=revision:raise Conflict('阶段已改变，刷新后重试')
            prev=c.execute('SELECT quote FROM stage_history WHERE source_id=? ORDER BY id DESC LIMIT 1',(sid,)).fetchone()
            c.execute('INSERT INTO stage_history(source_id,old_stage,new_stage,reason,quote,previous_quote,operation,created) VALUES(?,?,?,?,?,?,?,?)',(sid,row['stage'],stage,reason,quote,prev['quote'] if prev else row['evidence'],'核实',now()))
            c.execute('UPDATE sources SET stage=? WHERE id=?',(stage,sid))
            self._log(c,None,'verify_stage',sid)
        self.daily_backup();return next(r for r in self.library() if r['id']==sid)
    def undo_stage(self,sid,revision,epoch):
        with self.db(True) as c:
            self.check_epoch(c,epoch)
            latest=c.execute('SELECT * FROM stage_history WHERE source_id=? ORDER BY id DESC LIMIT 1',(sid,)).fetchone()
            if not latest or latest['id']!=revision:raise Conflict('阶段已改变或没有可撤回记录')
            if latest['operation']=='撤回':raise Conflict('最近一次已撤回；重新核实才能再次修改')
            c.execute('INSERT INTO stage_history(source_id,old_stage,new_stage,reason,quote,previous_quote,operation,created) VALUES(?,?,?,?,?,?,?,?)',(sid,latest['new_stage'],latest['old_stage'],'撤回核实记录 #'+str(latest['id']),latest['previous_quote'],latest['quote'],'撤回',now()))
            c.execute('UPDATE sources SET stage=? WHERE id=?',(latest['old_stage'],sid));self._log(c,None,'undo_stage',sid)
        self.daily_backup();return next(r for r in self.library() if r['id']==sid)
    def set_relationship(self,sid,data,epoch):
        rel=data.get('relationship')
        if rel not in RELATIONSHIPS:raise ValueError('未知关系类别')
        reason=text(data.get('reason',''),2000,'关系依据',rel!='待核实');url=text(data.get('url',''),2000,'关系来源',rel!='待核实')
        if url:
            u=urlsplit(url)
            if u.scheme!='https' or not u.hostname or u.username or u.password:raise ValueError('需要公开HTTPS来源')
        with self.db(True) as c:
            self.check_epoch(c,epoch)
            if not c.execute('SELECT 1 FROM sources WHERE id=?',(sid,)).fetchone():raise Missing('Source not found')
            c.execute('INSERT OR REPLACE INTO source_relationships VALUES(?,?,?,?)',(sid,rel,reason,url))
            self._log(c,None,'relationship',sid)
        self.daily_backup();return next(r for r in self.library() if r['id']==sid)
    def installations(self):
        with self.db() as c:return [dict(r) for r in c.execute('SELECT * FROM installations ORDER BY period_end DESC,series,product_scope,company')]
    def add_installation(self,data,epoch):
        fields=('company',*SCOPE_FIELDS,'source_url','published','boundary')
        vals={k:text(data.get(k,''),2000,k,True) for k in fields}
        for k in ('period_start','period_end','published'):
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',vals[k]):raise ValueError('日期需要 YYYY-MM-DD')
            datetime.strptime(vals[k],'%Y-%m-%d')
        if vals['period_start']>vals['period_end']:raise ValueError('时间段错误')
        u=urlsplit(vals['source_url'])
        if u.scheme!='https' or not u.hostname or u.username or u.password:raise ValueError('需要公开HTTPS来源')
        q=data.get('quantity');share=data.get('share')
        if type(q) is not int or q<0 or type(share) not in (int,float) or not 0<=share<=100:raise ValueError('数量必须为非负整数，份额为0–100的数字')
        sid=uid(); cols=('id','company',*SCOPE_FIELDS,'quantity','share','source_url','published','boundary')
        vals.update(id=sid,quantity=q,share=share)
        with self.db(True) as c:
            self.check_epoch(c,epoch);c.execute('INSERT INTO installations('+','.join(cols)+') VALUES('+','.join('?' for _ in cols)+')',[vals[k] for k in cols])
        self.daily_backup();return vals
    def compare_installations(self,ids):
        if not isinstance(ids,list) or len(set(ids))<2 or len(ids)!=len(set(ids)):raise ValueError('选择至少两条不同记录')
        rows=[r for r in self.installations() if r['id'] in ids]
        if len(rows)!=len(ids):raise Missing('装机量记录不存在')
        bad=[k for k in SCOPE_FIELDS if len({r[k] for r in rows})>1]
        if bad:raise ValueError('禁止直接比较：统计口径不同（'+', '.join(bad)+'）')
        if len({r['company'] for r in rows})!=len(rows):raise ValueError('同一企业重复记录，请先核实数据版本')
        return {'rows':sorted(rows,key=lambda r:r['quantity'],reverse=True),'scope':{k:rows[0][k] for k in SCOPE_FIELDS}}
    def activity(self,tid):
        with self.db() as c:
            self._task(c,tid)
            return [dict(x) for x in c.execute('SELECT * FROM activity WHERE task_id=? ORDER BY id DESC LIMIT 100',(tid,))]
    def links(self,tid):
        with self.db() as c:
            self._task(c,tid)
            return [dict(x) for x in c.execute("SELECT s.*,l.disposition,l.note,l.reviewer,l.revision,l.updated,COALESCE(r.relationship,'待核实') relationship,COALESCE(r.reason,'') relationship_reason,COALESCE(r.url,'') relationship_url,COALESCE((SELECT h.quote FROM stage_history h WHERE h.source_id=s.id ORDER BY h.id DESC LIMIT 1),s.evidence) verified_quote FROM task_sources l JOIN sources s ON s.id=l.source_id LEFT JOIN source_relationships r ON r.source_id=s.id WHERE task_id=? ORDER BY s.published DESC,s.id",(tid,))]
    def attach(self,tid,sid,epoch):
        with self.db(True) as c:
            self.check_epoch(c,epoch)
            if self._task(c,tid)['deleted']:raise Conflict('Task is in recycle bin')
            if not c.execute('SELECT 1 FROM sources WHERE id=?',(sid,)).fetchone():raise Missing('Source not found')
            cur=c.execute('INSERT OR IGNORE INTO task_sources VALUES(?,?,?,?,?,?,?)',(tid,sid,'pending','','',uid(),now()))
            if cur.rowcount:self._log(c,tid,'attach',sid)
        self.daily_backup()
        return self.links(tid)
    def review(self,tid,sid,data,rev,epoch):
        disposition=data.get('disposition')
        if disposition not in DISPOSITIONS:raise ValueError('Invalid disposition')
        note=text(data.get('note',''),10000,'note',disposition!='pending')
        reviewer=text(data.get('reviewer',''),100,'reviewer',disposition!='pending')
        with self.db(True) as c:
            self.check_epoch(c,epoch)
            if self._task(c,tid)['deleted']:raise Conflict('Task is in recycle bin')
            old=c.execute('SELECT * FROM task_sources WHERE task_id=? AND source_id=?',(tid,sid)).fetchone()
            if not old:raise Missing('Source link not found')
            self._check(dict(old),rev)
            c.execute('UPDATE task_sources SET disposition=?,note=?,reviewer=?,revision=?,updated=? WHERE task_id=? AND source_id=?',(disposition,note,reviewer,uid(),now(),tid,sid))
            self._log(c,tid,'review',f'{sid} / {disposition}')
        self.daily_backup();return self.links(tid)
    def add_source(self,data,epoch):
        url=text(data.get('url',''),2000,'url',True);u=urlsplit(url)
        if u.scheme!='https' or not u.hostname or u.username or u.password:raise ValueError('Only public HTTPS source URLs are accepted')
        published=text(data.get('published',''),10,'published',True);datetime.strptime(published,'%Y-%m-%d')
        row=('local/'+uid(),'Local unverified',text(data.get('title',''),200,'title',True),
             text(data.get('company',''),120,'company',True),text(data.get('product_scope',''),200,'scope',True),
             published,url,'待核查',text(data.get('evidence',''),500,'evidence',True),
             text(data.get('fact',''),4000,'fact'),text(data.get('boundary',''),4000,'boundary',True))
        with self.db(True) as c:
            self.check_epoch(c,epoch);c.execute('INSERT INTO sources VALUES(?,?,?,?,?,?,?,?,?,?,?)',row)
        self.daily_backup();return row[0]
    def export_csv(self,tid):
        rows=self.links(tid);o=io.StringIO()
        cols=['id','origin','title','company','product_scope','published','url','stage','fact','boundary','disposition','note','reviewer','updated']
        w=csv.DictWriter(o,fieldnames=cols,extrasaction='ignore');w.writeheader()
        # Spreadsheet formula injection guard; keep source records unchanged.
        for row in rows:w.writerow({k:("'"+str(v)) if str(v).lstrip().startswith(('=','+','-','@','\t','\r')) else v for k,v in row.items()})
        return '\ufeff'+o.getvalue()
    def export_markdown(self,tid):
        t=self.task(tid);rows=self.links(tid)
        return '# '+t['title']+'\n\n## Research question\n'+t['question']+'\n\n## Scope\n'+t['scope']+'\n\n## Notes\n'+t['notes']+'\n\n## Evidence (not verified business inputs)\n'+''.join(f"\n- {r['title']} ({r['published']}, {r['origin']}, {r['disposition']}) — {r['url']}\n  - Boundary: {r['boundary']}\n  - Review note: {r['note']}\n" for r in rows)
    def _valid_db(self,p):
        with closing(self.connect(p,readonly=True)) as c:
            if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Database integrity check failed')
            version=c.execute('PRAGMA user_version').fetchone()[0]
            if version not in (1,2,3,SCHEMA):raise ValueError('Incompatible schema')
            tables={x[0] for x in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {'tasks','task_versions','sources','task_sources','activity','meta'}<=tables:raise ValueError('Required tables missing')
            if version>=2 and not {'agent_runs','agent_steps'}<=tables:raise ValueError('Agent tables missing')
            if version>=3 and not {'monitors','candidates','collection_runs','feedback','grounded_answers'}<=tables:raise ValueError('Research automation tables missing')
            if version>=4 and not {'stage_history','source_relationships','installations'}<=tables:raise ValueError('V7 tables missing')
            if c.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('Foreign-key check failed')
            return version
    def backup(self,reason='manual'):
        if reason not in {'manual','daily','checkpoint','before-restore','before-migration'}:raise ValueError('Invalid backup reason')
        with self.lock:
            key=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+reason+'-'+uid()[:8]
            final=self.backups/(key+'.sqlite3');tmp=self.backups/(key+'.partial');meta=self.backups/(key+'.json')
            try:
                with closing(self.connect()) as live,closing(self.connect(tmp)) as target:live.backup(target)
                version=self._valid_db(tmp)
                if os.name=='posix':os.chmod(tmp,0o600)
                info={'id':key,'created':now(),'reason':reason,'schema':version,'sha256':digest(tmp),'bytes':tmp.stat().st_size,'source_mtime_ns':self.path.stat().st_mtime_ns}
                os.replace(tmp,final)
                mp=meta.with_suffix('.json.partial');mp.write_text(json.dumps(info,indent=2),encoding='utf-8');os.replace(mp,meta)
                return info
            finally:
                tmp.unlink(missing_ok=True)
    def backups_list(self):
        with self.lock:
            items=[]
            for p in self.backups.glob('*.json'):
                try:
                    info=json.loads(p.read_text(encoding='utf-8'))
                    if info['id']==p.stem and (self.backups/(p.stem+'.sqlite3')).is_file():items.append(info)
                except (ValueError,KeyError,OSError):continue
            return sorted(items,key=lambda x:x['created'],reverse=True)
    def daily_backup(self):
        with self.lock:
            items=self.backups_list(); today=now()[:10]
            daily=not any(x.get('reason')=='daily' and x.get('created','')[:10]==today for x in items)
            last=max((x.get('created','') for x in items),default='')
            changed=not items or items[0].get('source_mtime_ns')!=self.path.stat().st_mtime_ns
            due=changed and (not last or (datetime.now(timezone.utc)-datetime.fromisoformat(last)).total_seconds()>=1800)
            if daily or due:
                try:
                    result=self.backup('daily' if daily else 'checkpoint');self.backup_warning=None;return result
                except (OSError,sqlite3.Error,ValueError) as exc:
                    self.backup_warning='Automatic backup failed: '+type(exc).__name__+'; use manual backup after checking storage'
                    return None
    def restore_backup(self,key,confirm,epoch):
        if confirm!='RESTORE':raise ValueError('Explicit RESTORE confirmation required')
        if not re.fullmatch(r'[0-9]{8}T[0-9]{6}-(?:manual|daily|checkpoint|before-restore|before-migration)-[a-f0-9]{8}',key):raise ValueError('Invalid backup ID')
        with self.lock:
            with self.db() as c:self.check_epoch(c,epoch)
            p=self.backups/(key+'.sqlite3');m=self.backups/(key+'.json')
            if not p.is_file() or not m.is_file():raise Missing('Backup missing')
            info=json.loads(m.read_text(encoding='utf-8'))
            if info.get('id')!=key or info.get('sha256')!=digest(p):raise ValueError('Backup checksum mismatch')
            version=self._valid_db(p)
            if info.get('schema')!=version:raise ValueError('Backup schema metadata mismatch')
            safety=self.backup('before-restore')
            # Single process: all store reads/writes are serialized by the RLock.
            with closing(self.connect(p,readonly=True)) as source,closing(self.connect()) as target:source.backup(target)
            self._valid_db(self.path)
            if version<SCHEMA:
                with closing(self.connect()) as c:self._migrate(c)
            with self.db(True) as c:
                c.execute("UPDATE meta SET value=? WHERE key='workspace_epoch'",(uid(),))
                self._log(c,None,'restore_backup',key)
            return {'restored':key,'safety_backup':safety['id'],'epoch':self.info()['epoch']}
