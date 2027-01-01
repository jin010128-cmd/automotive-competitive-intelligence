"""Agent integration and recovery on disposable SQLite; no outbound model calls."""
import json, os, sqlite3, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from workbench.agent import Agent,local_plan,validate_plan,model_plan
from workbench.store import Store,DDL,Conflict,uid,now
from workbench.app import create_app

class AgentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)
        self.s=Store(self.path);self.epoch=self.s.info()['epoch']
        self.t=self.s.create_task({'title':'公开研究','question':'研究竞品','notes':'仅保存在本机的任务笔记'},self.epoch)
        self.a=Agent(self.s)
    def tearDown(self):self.tmp.cleanup()
    def run_question(self,q,**kwargs):
        return self.a.start(self.t['id'],{'question':q,**kwargs},self.epoch)
    def test_comparison_real_tool_outputs(self):
        r=self.run_question('对比德赛西威和博世的产品进展')
        self.assertEqual(r['status'],'completed')
        self.assertEqual([x['tool'] for x in r['steps']],['search','count','timeline','report'])
        self.assertEqual(r['steps'][0]['result']['matched'],9)
        self.assertEqual(r['steps'][1]['result']['unique_urls'],8)
        self.assertIn('v2/E08',r['report']);self.assertIn('v3/P12',r['report']);self.assertIn('v3/P13',r['report'])
        self.assertIn('待核查',r['report']);self.assertIn('不是完整市场统计',r['report'])
        self.assertEqual(self.s.task(self.t['id'])['notes'],self.t['notes'])
    def test_intent_changes_plan(self):
        self.assertEqual([x['tool'] for x in local_plan('查询全部证据',[],'','')],['all','report'])
        self.assertEqual([x['tool'] for x in local_plan('统计关联证据',[],'','')],['linked','count','report'])
        self.assertEqual(local_plan('全部证据',['bosch'],'','')[0]['tool'],'search')
    def test_date_filter_no_match(self):
        r=self.run_question('统计证据',keywords=['bosch'],start='2027-01-01',end='2027-01-02')
        self.assertEqual(r['steps'][0]['result']['matched'],0);self.assertIn('不代表市场没有',r['report'])
        with self.assertRaises(ValueError):self.run_question('统计',start='2026-12-31',end='2026-01-01')
    def test_linked_reads_only_task_evidence(self):
        self.s.attach(self.t['id'],'v3/P03',self.epoch)
        r=self.run_question('统计已关联证据')
        self.assertEqual(r['steps'][0]['tool'],'linked');self.assertEqual(r['steps'][0]['result']['included'],1)
        self.assertIn('v3/P03',r['report']);self.assertNotIn('v2/E08',r['report'])
    def test_persistence_and_confirmed_save(self):
        r=self.run_question('查询全部证据')
        reopened=Store(self.path);a=Agent(reopened)
        self.assertEqual(a.detail(r['id'])['report'],r['report'])
        with self.assertRaises(ValueError):a.save_to_task(r['id'],self.t['revision'],self.epoch,False)
        u=a.save_to_task(r['id'],self.t['revision'],self.epoch,True)
        self.assertEqual(u['version'],2);self.assertIn('人工确认保存',u['notes']);self.assertIn('仅保存在本机',u['notes'])
        with self.assertRaises(Conflict):a.save_to_task(r['id'],u['revision'],self.epoch,True)
        self.assertEqual(len(reopened.history(self.t['id'])),2)
    def test_failure_resume_uses_saved_snapshot(self):
        with patch('workbench.agent.timeline',side_effect=RuntimeError('simulated failure')):
            r=self.run_question('对比德赛西威和博世的产品进展')
        self.assertEqual(r['status'],'failed');self.assertEqual(len(r['steps']),2)
        saved=r['steps'][0]['result']
        # Changing the library after failure must not retroactively replace completed observations.
        self.s.add_source({'title':'Bosch new entry','company':'Bosch','product_scope':'test','published':'2026-12-31','url':'https://example.com/new','evidence':'test','boundary':'simulated'},self.epoch)
        r2=Agent(Store(self.path)).execute(r['id'],self.epoch)
        self.assertEqual(r2['status'],'completed');self.assertEqual(r2['steps'][0]['result'],saved);self.assertEqual(len(r2['steps']),4)
    def test_invalid_plan_rejected(self):
        with self.assertRaises(ValueError):validate_plan([{'tool':'execute_sql','args':{}},{'tool':'report','args':{}}])
        with self.assertRaises(ValueError):validate_plan([{'tool':'search','args':{'keywords':[],'start':'','end':''}},{'tool':'report','args':{}}])
        with self.assertRaises(ValueError):validate_plan([{'tool':'all','args':{'keywords':[],'start':'2024-01-01','end':''}},{'tool':'report','args':{}}])
    def test_model_opt_in_and_mocked_planning(self):
        test_env={'CI_MODEL_URL':'https://example.com/authorized','CI_MODEL_NAME':'test-model','CI_MODEL_KEY':'test-placeholder'}
        with patch.dict(os.environ,test_env):
            with self.assertRaises(ValueError):self.run_question('公开问题',mode='model')
            with self.assertRaises(PermissionError):model_plan('public',[],'','',False)
            # Mock planner only, not real provider; verifies public contract and local execution.
            def mock(q,keywords,start,end,consent):
                self.assertEqual(q,'公开问题');self.assertTrue(consent)
                self.assertNotIn(self.t['notes'],q)
                return ([{'tool':'search','args':{'keywords':['bosch'],'start':start,'end':end}},{'tool':'count','args':{}},{'tool':'report','args':{}}],'test-model')
            self.a=Agent(self.s,planner=mock)
            r=self.run_question('公开问题',mode='model',consent=True,keywords=['bosch'])
            self.assertEqual(r['status'],'completed');self.assertEqual(r['model'],'test-model')
            def bad(*args):return ([{'tool':'delete','args':{}},{'tool':'report','args':{}}],'test')
            self.a=Agent(self.s,planner=bad)
            r=self.run_question('公开问题',mode='model',consent=True)
            self.assertEqual(r['status'],'failed');self.assertEqual(r['steps'],[])
    def test_backup_contains_runs(self):
        r=self.run_question('统计全部证据');b=self.s.backup()
        self.a.save_to_task(r['id'],self.t['revision'],self.epoch,True)
        restore=self.s.restore_backup(b['id'],'RESTORE',self.epoch)
        self.assertEqual(self.a.detail(r['id'])['status'],'completed')
        self.assertIsNone(self.a.detail(r['id'])['saved_version'])
        self.assertEqual(self.s.task(self.t['id'])['notes'],self.t['notes'])
        with self.assertRaises(Conflict):self.a.save_to_task(r['id'],self.t['revision'],self.epoch,True)
        self.a.save_to_task(r['id'],self.s.task(self.t['id'])['revision'],restore['epoch'],True)

class MigrationTest(unittest.TestCase):
    def test_upgrade_v4_and_restore_legacy_backup(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td);p=path/'research.sqlite3'
            old_ddl=DDL.split('CREATE TABLE IF NOT EXISTS agent_runs')[0]
            with sqlite3.connect(p) as c:
                c.executescript(old_ddl);c.execute('PRAGMA user_version=1');c.execute("INSERT INTO meta VALUES('workspace_epoch',?)",(uid(),))
                c.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?)',('old-task','V4 data','old question','scope','draft','未丢失',0,1,uid(),now(),now()))
            s=Store(path)
            self.assertEqual(s.info()['schema'],4);self.assertEqual(s.task('old-task')['notes'],'未丢失')
            legacy=next(x for x in s.backups_list() if x['reason']=='before-migration')
            self.assertEqual(legacy['schema'],1)
            a=Agent(s);r=a.start('old-task',{'question':'全部证据'},s.info()['epoch'])
            self.assertEqual(r['status'],'completed')
            out=s.restore_backup(legacy['id'],'RESTORE',s.info()['epoch'])
            self.assertEqual(s.info()['schema'],4);self.assertEqual(s.task('old-task')['notes'],'未丢失')
            self.assertEqual(a.list('old-task'),[]);self.assertEqual(out['epoch'],s.info()['epoch'])
class AgentApiTest(unittest.TestCase):
    def test_agent_http_workflow(self):
        with tempfile.TemporaryDirectory() as td:
            s=Store(Path(td));c=TestClient(create_app(s,test=True))
            h={'X-Workbench-Client':'local-ui','X-Workspace-Epoch':s.info()['epoch']}
            t=c.post('/api/tasks',headers=h,json={'title':'task','question':'研究','notes':'notes'}).json()
            r=c.post('/api/tasks/'+t['id']+'/agent-runs',headers=h,json={'question':'统计全部证据'}).json()
            self.assertEqual(r['status'],'completed')
            self.assertEqual(c.get('/api/tasks/'+t['id']+'/agent-runs').json()[0]['id'],r['id'])
            self.assertEqual(c.get('/api/agent-runs/'+r['id']+'/export.md').status_code,200)
            self.assertEqual(c.post('/api/agent-runs/'+r['id']+'/save',headers=h,json={'revision':t['revision'],'confirm':False}).status_code,400)
            self.assertEqual(c.post('/api/agent-runs/'+r['id']+'/save',headers=h,json={'revision':t['revision'],'confirm':True}).status_code,200)
            self.assertIn('草稿',c.get('/api/tasks/'+t['id']).json()['notes'])
            self.assertEqual(c.post('/api/tasks/'+t['id']+'/agent-runs',json={'question':'test'}).status_code,403)
            c.close()
