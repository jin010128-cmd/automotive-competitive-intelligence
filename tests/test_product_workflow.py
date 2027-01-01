"""Integration: disposable physical SQLite, synthetic web fixtures, mocked LLM.
No tests imply live provider or real user performance."""
import io,json,os,sqlite3,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from workbench.hub import Hub
from workbench.store import Store,DDL,uid,now
from workbench.collection import Collector,canonical,discover,public_ips,preview_extract
from workbench.grounding import validate_answer
from workbench.word import word_bytes
RSS='<rss><channel><item><title>ASML EUV new research</title><link>https://example.com/article?a=1#fragment</link><pubDate>Mon, 21 Dec 2026 12:00:00 GMT</pubDate><description>Project planned for next year</description></item><item><title>ASML EUV duplicate</title><link>https://example.com/article?a=1</link></item><item><title>ASML EUV external</title><link>https://outside.example/article</link></item></channel></rss>'
HDR={'X-Workbench-Client':'local-ui'}
class ProductTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.h=Hub(Path(self.tmp.name),test=True,fetcher=lambda u:RSS);self.c=TestClient(self.h)
    def tearDown(self):self.c.close();self.tmp.cleanup()
    def create_space(self,key='semi'):
        r=self.c.post('/spaces/api',headers=HDR,json={'preset':key,'examples':True});self.assertEqual(r.status_code,200)
        return r.json()['url'].rstrip('/')
    def hdr(self,p=''):
        return {**HDR,'X-Workspace-Epoch':self.c.get(p+'/api/info').json()['epoch']}
    def create_task(self,p,q):
        return self.c.post(p+'/api/tasks',headers=self.hdr(p),json={'title':'test','question':q}).json()
    def test_isolation_and_reopen(self):
        p=self.create_space()
        self.assertEqual(self.c.get('/api/info').json()['source_count'],31)
        self.assertEqual(self.c.get(p+'/api/info').json()['source_count'],6)
        t=self.create_task(p,'ASML 光刻进展')
        self.assertEqual(self.c.get('/api/tasks/'+t['id']).status_code,404)
        self.assertEqual(self.c.get(p+'/static/app.js').status_code,200)
        r=self.c.post(p+'/api/tasks/'+t['id']+'/agent-runs',headers=self.hdr(p),json={'question':'ASML 光刻进展'}).json()
        self.assertEqual(r['status'],'completed');self.assertIn('semi/S01',r['report']);self.assertNotIn('v2/E',r['report'])
        self.assertIn('制程节点',r['report']);self.assertEqual(len(Hub(Path(self.tmp.name),test=True).list()),2)
        self.assertEqual(self.c.post('/spaces/api',json={'preset':'custom'}).status_code,403)
    def test_candidate_dedup_and_review(self):
        p=self.create_space('custom');h=self.hdr(p)
        m=self.c.post(p+'/api/monitors',headers=h,json={'name':'Fixture','url':'https://example.com/index','keywords':['EUV']}).json()
        self.assertEqual(self.c.post(p+'/api/collect',headers=h,json={'monitor_id':m['id']}).status_code,400)
        for expected in (1,0):
            r=self.c.post(p+'/api/collect',headers=h,json={'monitor_id':m['id'],'consent':True}).json()
            self.assertEqual(r[0]['new'],expected)
        cand=self.c.get(p+'/api/candidates').json()[0];self.assertEqual(cand['state'],'pending')
        self.assertEqual(self.c.get(p+'/api/info').json()['source_count'],0)
        payload={'decision':'register','revision':cand['revision'],'title':'ASML example','company':'ASML','product_scope':'EUV','published':'2026-12-21','evidence':'Project planned for next year','fact':'Planned','note':'Fixture only; no proof of delivery','confirm':True}
        r=self.c.post(p+'/api/candidates/'+cand['id']+'/review',headers=h,json=payload)
        self.assertEqual(r.status_code,200);self.assertEqual(self.c.get(p+'/api/sources').json()[0]['stage'],'待核查')
        self.assertEqual(self.c.post(p+'/api/candidates/'+cand['id']+'/review',headers=h,json=payload).status_code,409)
    def test_preview_candidate_keeps_review_gate(self):
        p=self.create_space('custom');h=self.hdr(p)
        mid=self.c.post(p+'/api/monitors',headers=h,json={'name':'Fixture','url':'https://example.com/index','keywords':['EUV']}).json()['id']
        self.c.post(p+'/api/collect',headers=h,json={'monitor_id':mid,'consent':True})
        cand=self.c.get(p+'/api/candidates').json()[0];url=p+'/api/candidates/'+cand['id']+'/preview'
        self.assertEqual(self.c.post(url,headers=h,json={}).status_code,400)
        col=self.h.open(p.split('/')[-1])[1]
        col.fetcher=lambda _: '<html><meta property="article:published_time" content="2026-12-21T12:00:00Z"><p>This is a synthetic EUV test paragraph planned for a later year.</p></html>'
        r=self.c.post(url,headers=h,json={'consent':True}).json()
        self.assertEqual(r['status'],'ok');self.assertIn('synthetic EUV',r['candidate']['excerpt']);self.assertEqual(r['candidate']['state'],'pending')
        self.assertEqual(self.c.get(p+'/api/info').json()['source_count'],0)
    def test_schedule_requires_consent_and_once(self):
        p=self.create_space('custom');h=self.hdr(p);url=p+'/api/monitors'
        payload={'name':'Fixture','url':'https://example.com/index','keywords':['EUV'],'interval_hours':6}
        self.assertEqual(self.c.post(url,headers=h,json=payload).status_code,400)
        self.assertEqual(self.c.post(url,headers=h,json={**payload,'consent':True}).status_code,200)
        self.h.tick();self.h.tick();self.assertEqual(len(self.c.get(p+'/api/collection-runs').json()),1)
    def test_profile_and_text_lookup(self):
        p=self.create_space('custom');h=self.hdr(p)
        conf={'name':'New research','industry':'Demo','aliases':{'特定产品':['product-x']},'stages':['发布'],'checks':['请核对客户']}
        self.assertEqual(self.c.put(p+'/api/profile',headers=h,json=conf).status_code,200)
        r=self.c.post(p+'/api/sources',headers=h,json={'title':'test','company':'Example','product_scope':'other','published':'2026-12-01','url':'https://example.com/p','evidence':'product-x confirmed plan','fact':'not deployed','boundary':'demo'});self.assertEqual(r.status_code,200)
        t=self.create_task(p,'知识库 原文 特定产品')
        r=self.c.post(p+'/api/tasks/'+t['id']+'/agent-runs',headers=h,json={'question':'知识库 原文 特定产品'}).json()
        self.assertEqual(r['plan'][0]['tool'],'knowledge');self.assertIn('product-x confirmed plan',r['report']);self.assertIn('请核对客户',r['report'])
        bad=self.c.post(p+'/api/tasks/'+t['id']+'/agent-runs',headers=h,json={'question':'query','keywords':["' OR 1=1 --"]}).json()
        self.assertEqual(bad['steps'][0]['result']['matched'],0)
        doc=self.c.get(p+'/api/agent-runs/'+r['id']+'/export.docx')
        self.assertEqual(doc.status_code,200)
        self.assertIn('word/document.xml',zipfile.ZipFile(io.BytesIO(doc.content)).namelist())
    def test_backup_download_and_feedback(self):
        p=self.create_space('custom');h=self.hdr(p)
        r=self.c.post(p+'/api/feedback',headers=h,json={'kind':'comparison','manual_minutes':14,'agent_minutes':8,'quality':'test only','note':'synthetic UI test'});self.assertEqual(r.status_code,200)
        b=self.c.post(p+'/api/backups',headers=h).json()
        z=zipfile.ZipFile(io.BytesIO(self.c.get(p+'/api/backups/'+b['id']+'/download').content));self.assertEqual(len(z.namelist()),2)
        self.assertEqual(self.c.get(p+'/api/feedback').json()[0]['agent_minutes'],8)
    def test_grounded_answer_optin(self):
        p=self.create_space();h=self.hdr(p);t=self.create_task(p,'ASML 光刻');r=self.c.post(p+'/api/tasks/'+t['id']+'/agent-runs',headers=h,json={'question':'ASML 光刻'}).json()
        answerurl=p+'/api/agent-runs/'+r['id']+'/answers'
        self.assertEqual(self.c.post(answerurl,headers=h,json={}).status_code,400)
        quote=r['steps'][0]['result']['rows'][0]['evidence'];sid=r['steps'][0]['result']['rows'][0]['id']
        with patch.dict(os.environ,{'CI_MODEL_URL':'https://example.com/model','CI_MODEL_KEY':'dummy','CI_MODEL_NAME':'mock'}):
            with patch('workbench.app.request_answer',return_value={'claims':[{'statement':'demo','source_id':sid,'quote':'fabricated'}],'unknowns':[]}):
                self.assertEqual(self.c.post(answerurl,headers=h,json={'consent':True}).status_code,422)
            with patch('workbench.app.request_answer',return_value={'claims':[{'statement':'demo','source_id':sid,'quote':quote}],'unknowns':[]}):
                self.assertEqual(self.c.post(answerurl,headers=h,json={'consent':True}).status_code,200)
        self.assertEqual(len(self.c.get(answerurl).json()),1)
class SafetyTests(unittest.TestCase):
    def test_url_blocks_private_and_redirect_targets(self):
        for u in ('http://example.com','https://127.0.0.1/','https://a.local/x','https://example.com:8443','https://user:pass@example.com/'):
            with self.assertRaises(ValueError):canonical(u)
        with patch('socket.getaddrinfo',return_value=[(0,0,0,'',('127.0.0.1',443))]):
            with self.assertRaises(PermissionError):public_ips('example.com')
    def test_rss_and_same_host(self):
        rows=discover(RSS,'https://example.com/index',['EUV']);self.assertEqual(len(rows),1)
        self.assertNotIn('#',rows[0]['url']);self.assertEqual(discover(RSS,'https://example.com/index',['unmatched']),[])
    def test_migrate_v5(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);db=p/'research.sqlite3'
            with sqlite3.connect(db) as c:
                c.executescript(DDL.split('CREATE TABLE IF NOT EXISTS monitors')[0]);c.execute('PRAGMA user_version=2')
                c.execute("INSERT INTO meta VALUES('workspace_epoch',?)",(uid(),))
                c.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?)',('legacy','V5','question','','draft','existing notes',0,1,uid(),now(),now()))
            s=Store(p);self.assertEqual(s.info()['schema'],4);self.assertEqual(s.task('legacy')['notes'],'existing notes')
            self.assertTrue(any(x['schema']==2 and x['reason']=='before-migration' for x in s.backups_list()))
            b=next(x for x in s.backups_list() if x['schema']==2)
            s.restore_backup(b['id'],'RESTORE',s.info()['epoch']);self.assertEqual(s.task('legacy')['notes'],'existing notes')
