"""Red tests written against V6 before implementation; real library records."""
import tempfile, unittest
from pathlib import Path
from workbench.store import Store, Conflict
from workbench.agent import Agent, expand_keywords
from workbench.profiles import SEMI_ALIASES
class RetrievalRegression(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.s=Store(Path(self.tmp.name))
        self.e=self.s.info()['epoch']; self.t=self.s.create_task({'title':'检索测试','question':'公开证据'},self.e)
    def tearDown(self): self.tmp.cleanup()
    def ask(self,q,**kw):
        r=Agent(self.s).start(self.t['id'],{'question':q,**kw},self.e)
        self.assertEqual(r['status'],'completed');return r['steps'][0]['result'],r['report']
    def test_01_stage(self):
        r,_=self.ask('哪些竞品已经量产了')
        self.assertEqual({x['id'] for x in r['rows']},{'v2/E07','v2/E08'})
    def test_02_unknown_and_no_match(self):
        self.s.attach(self.t['id'],'v2/E08',self.e)
        r,p=self.ask('请告诉我今天吃什么');self.assertEqual(r['reason'],'unrecognized');self.assertEqual(r['rows'],[]);self.assertIn('德赛',p)
        r,p=self.ask('固态电池',keywords=['固态电池']);self.assertEqual(r['reason'],'no_match');self.assertIn('库里没有',p)
    def test_03_word_boundary(self):
        self.assertNotIn('tel',expand_keywords('Intel 的产品',[],SEMI_ALIASES))
        self.assertNotIn('ivi',expand_keywords('driving',[]))
    def test_04_continental(self):
        self.assertNotIn('continental',expand_keywords('中国大陆市场',[]))
        self.assertIn('continental',expand_keywords('大陆集团的座舱',[]))
    def test_05_company_groups(self):
        r,_=self.ask('对比德赛西威、博世、亿咖通、现代摩比斯、高通、法雷奥')
        self.assertIn('v2/E05',{x['id'] for x in r['rows']})
        self.assertEqual(len(r['groups']),6)
    def test_06_rejected(self):
        link=self.s.attach(self.t['id'],'v2/E08',self.e)[0]
        self.s.review(self.t['id'],link['id'],{'disposition':'reject','note':'不适用当前任务','reviewer':'测试'},link['revision'],self.e)
        for q in ('查询全部证据','德赛西威','已关联证据'):
            r,_=self.ask(q);self.assertNotIn('v2/E08',{x['id'] for x in r['rows']})
    def test_07_stage_history(self):
        sid=self.s.add_source({'title':'测试记录','company':'测试','product_scope':'测试','published':'2026-01-01','url':'https://example.com/test','evidence':'测试原文','boundary':'仅测试'},self.e)
        with self.assertRaises(ValueError):self.s.update_stage(sid,'技术发布','','测试',0,self.e)
        with self.assertRaises(ValueError):self.s.update_stage(sid,'技术发布','理由','',0,self.e)
        r=self.s.update_stage(sid,'技术发布','核实理由','测试原文',0,self.e)
        self.assertEqual(r['stage'],'技术发布');self.assertEqual(len(self.s.stage_history(sid)),1)
        with self.assertRaises(Conflict):self.s.update_stage(sid,'待核查','理由','摘录',0,self.e)
        r=self.s.undo_stage(sid,r['stage_revision'],self.e);self.assertEqual(r['stage'],'待核查');self.assertEqual(len(self.s.stage_history(sid)),2)
