"""Test real SQLite files and HTTP integration using disposable workspace paths."""
import json, tempfile, unittest, sys
from pathlib import Path
from fastapi.testclient import TestClient
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from workbench.store import Store, Conflict
from workbench.app import create_app
from workbench.lock import workspace_lock

def draft(title='公开研究任务',notes='第一份笔记'):
    return {'title':title,'question':'竞争对手的产品范围是什么？','scope':'汽车电子','status':'draft','notes':notes}

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.home=Path(self.tmp.name);self.s=Store(self.home)
        self.epoch=self.s.info()['epoch']
    def tearDown(self):self.tmp.cleanup()
    def task(self,**kwargs):return self.s.create_task(draft(**kwargs),self.epoch)
    def test_seed_and_reopen(self):
        t=self.task(); self.s.attach(t['id'],'v3/P03',self.epoch)
        s=Store(self.home)
        self.assertEqual(s.info()['source_count'],31)
        self.assertEqual(s.task(t['id'])['notes'],'第一份笔记')
        self.assertEqual(s.links(t['id'])[0]['id'],'v3/P03')
        self.assertEqual(s.links(t['id'])[0]['stage'],'待核查')
    def test_version_and_noop(self):
        t=self.task();u=self.s.update_task(t['id'],draft(notes='新版'),t['revision'],self.epoch)
        self.assertEqual(u['version'],2);self.assertEqual(len(self.s.history(t['id'])),2)
        n=self.s.update_task(t['id'],draft(notes='新版'),u['revision'],self.epoch);self.assertEqual(n['version'],2)
        v=self.s.restore_version(t['id'],1,u['revision'],self.epoch)
        self.assertEqual(v['version'],3);self.assertEqual(v['notes'],t['notes'])
    def test_stale_revision_blocked(self):
        t=self.task();u=self.s.update_task(t['id'],draft(notes='A'),t['revision'],self.epoch)
        with self.assertRaises(Conflict):self.s.update_task(t['id'],draft(notes='B'),t['revision'],self.epoch)
        self.assertEqual(self.s.task(t['id'])['notes'],'A')
    def test_recycle_restore(self):
        t=self.task();self.s.attach(t['id'],'v2/E08',self.epoch)
        r=self.s.recycle(t['id'],True,t['revision'],self.epoch)
        self.assertEqual(self.s.list_tasks(),[]);self.assertEqual(len(self.s.list_tasks(True)),1)
        with self.assertRaises(Conflict):self.s.update_task(t['id'],draft(),r['revision'],self.epoch)
        u=self.s.recycle(t['id'],False,r['revision'],self.epoch)
        self.assertFalse(u['deleted']);self.assertEqual(len(self.s.links(t['id'])),1)
    def test_review_no_automatic_approval(self):
        t=self.task();r=self.s.attach(t['id'],'v3/P12',self.epoch)[0]
        self.s.attach(t['id'],'v3/P12',self.epoch)
        self.assertEqual(len(self.s.links(t['id'])),1);self.assertEqual(r['disposition'],'pending')
        with self.assertRaises(ValueError):self.s.review(t['id'],r['id'],{'disposition':'monitor'},r['revision'],self.epoch)
        out=self.s.review(t['id'],r['id'],{'disposition':'monitor','note':'需核实客户','reviewer':'TEST ONLY'},r['revision'],self.epoch)[0]
        self.assertEqual(out['disposition'],'monitor');self.assertEqual(out['stage'],'待核查')
        self.assertNotIn('commercial_handoff',out)
        with self.assertRaises(Conflict):self.s.review(t['id'],r['id'],{'disposition':'reject','note':'why','reviewer':'tester'},r['revision'],self.epoch)
    def test_backup_restore_and_safety(self):
        t=self.task();b=self.s.backup();u=self.s.update_task(t['id'],draft(notes='更新后'),t['revision'],self.epoch)
        with self.assertRaises(ValueError):self.s.restore_backup(b['id'],'NO',self.epoch)
        r=self.s.restore_backup(b['id'],'RESTORE',self.epoch)
        self.assertEqual(self.s.task(t['id'])['notes'],'第一份笔记');self.assertNotEqual(r['epoch'],self.epoch)
        self.assertIn(r['safety_backup'],[x['id'] for x in self.s.backups_list()])
        with self.assertRaises(Conflict):self.s.create_task(draft(),self.epoch)
        # The pre-restore backup really recovers the edits that were replaced.
        r2=self.s.restore_backup(r['safety_backup'],'RESTORE',r['epoch'])
        self.assertEqual(self.s.task(t['id'])['notes'],'更新后')
        self.assertIn(r2['safety_backup'],[x['id'] for x in self.s.backups_list()])
    def test_corrupted_backup_blocked(self):
        t=self.task();b=self.s.backup();p=self.s.backups/(b['id']+'.sqlite3')
        with p.open('ab') as f:f.write(b'tamper')
        with self.assertRaises(ValueError):self.s.restore_backup(b['id'],'RESTORE',self.epoch)
        self.assertEqual(self.s.task(t['id'])['notes'],'第一份笔记')
    def test_export_and_local_source(self):
        t=self.task();data={'title':'Test','company':'TEST','product_scope':'scope','published':'2026-01-01','url':'https://example.com/public','evidence':'excerpt','boundary':'not verified','fact':'=1+1'}
        sid=self.s.add_source(data,self.epoch);self.s.attach(t['id'],sid,self.epoch)
        out=self.s.export_csv(t['id']);self.assertIn("'=1+1",out)
        self.assertIn('Evidence (not verified business inputs)',self.s.export_markdown(t['id']))
        with self.assertRaises(ValueError):self.s.add_source(dict(data,url='file:///etc/passwd'),self.epoch)
    def test_launcher_lock(self):
        with workspace_lock(self.home):
            with self.assertRaises(RuntimeError):
                with workspace_lock(self.home):pass
        with workspace_lock(self.home):pass
    def test_daily_backup(self):
        self.assertEqual(sum(b['reason']=='daily' for b in self.s.backups_list()),1)
        self.task();Store(self.home)
        self.assertEqual(sum(b['reason']=='daily' for b in self.s.backups_list()),1)

class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name))
        self.c=TestClient(create_app(self.s,test=True));self.headers={'X-Workbench-Client':'local-ui','X-Workspace-Epoch':self.s.info()['epoch']}
    def tearDown(self):self.c.close();self.tmp.cleanup()
    def test_http_persistence_and_exports(self):
        self.assertEqual(self.c.get('/').status_code,200)
        self.assertEqual(self.c.get('/static/app.js').status_code,200)
        t=self.c.post('/api/tasks',json=draft(),headers=self.headers).json()
        self.assertEqual(self.c.put('/api/tasks/'+t['id'],json={**draft(notes='API save'),'revision':t['revision']},headers=self.headers).status_code,200)
        self.assertEqual(self.c.get('/api/tasks/'+t['id']).json()['notes'],'API save')
        r=self.c.post('/api/tasks/'+t['id']+'/sources',json={'source_id':'v3/P03'},headers=self.headers)
        self.assertEqual(r.status_code,200)
        self.assertIn('v3/P03',self.c.get('/api/tasks/'+t['id']+'/export.csv').text)
        self.assertIn('API save',self.c.get('/api/tasks/'+t['id']+'/export.md').text)
        self.assertEqual(Store(self.s.home).task(t['id'])['notes'],'API save')
    def test_cross_origin_and_lease(self):
        self.assertEqual(self.c.post('/api/tasks',json=draft()).status_code,403)
        self.assertEqual(self.c.post('/api/tasks',json=draft(),headers={**self.headers,'Origin':'https://example.com'}).status_code,403)
        self.assertEqual(self.c.get('/api/info',headers={'Host':'example.com'}).status_code,403)
        self.assertEqual(self.c.post('/api/tasks',json=draft(),headers={**self.headers,'X-Workspace-Epoch':'unknown'}).status_code,409)
        self.assertEqual(len(self.s.list_tasks()),0)
    def test_restore_http_keeps_pre_restore(self):
        t=self.c.post('/api/tasks',json=draft(),headers=self.headers).json()
        b=self.c.post('/api/backups',headers=self.headers).json()
        self.c.put('/api/tasks/'+t['id'],json={**draft(notes='later'),'revision':t['revision']},headers=self.headers)
        r=self.c.post('/api/backups/'+b['id']+'/restore',json={'confirm':'RESTORE'},headers=self.headers)
        self.assertEqual(r.status_code,200)
        self.assertEqual(self.c.get('/api/tasks/'+t['id']).json()['notes'],'第一份笔记')
        self.assertEqual(self.c.post('/api/tasks',json=draft(),headers=self.headers).status_code,409)
