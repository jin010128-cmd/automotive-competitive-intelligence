"""V7 new-space, audit, comparison and Excel acceptance. No external calls."""
import io,json,tempfile,unittest,zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from fastapi.testclient import TestClient
from workbench.hub import Hub
from workbench.agent import Agent
from workbench.store import Store
from workbench.excel import evidence_excel,installations_excel
class EdriveTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.h=Hub(Path(self.temp.name),test=True)
        self.key=self.h.create({'preset':'edrive','examples':True})['id'];self.s=self.h.open(self.key)[0];self.e=self.s.info()['epoch']
    def tearDown(self):self.h.close();self.temp.cleanup()
    def test_seed_isolated_and_real_fields(self):
        rows=self.s.library()
        self.assertEqual(len(rows),28);self.assertEqual(len(self.s.installations()),14)
        self.assertEqual({r['company'] for r in rows},{'弗迪动力','汇川联合动力','华为数字能源','星驱科技'})
        for r in rows:
            self.assertTrue(r['evidence'] and r['url'].startswith('https://') and r['published'] and r['boundary'])
        self.assertEqual(len(self.h.base[0].library()),31)
        bosch=[r for r in self.h.base[0].library() if r['company']=='Bosch']
        self.assertTrue(bosch);self.assertTrue(all(r['relationship']=='股东/关联方' for r in bosch))
        for company in ['弗迪动力','汇川联合动力','华为数字能源','星驱科技']:
            t=self.s.create_task({'title':'验证','question':company},self.e);r=Agent(self.s).start(t['id'],{'question':company+'的产品进展'},self.e)
            got=r['steps'][0]['result']['rows'];self.assertTrue(got)
            self.assertEqual({x['company'] for x in got},{company})
    def test_comparison_guard_and_validation(self):
        rows=self.s.installations();motor=[r for r in rows if r['product_scope']=='驱动电机']
        self.assertEqual(len(motor),5);result=self.s.compare_installations([r['id'] for r in motor]);self.assertEqual(result['rows'][0]['company'],'弗迪动力')
        self.assertEqual(result['rows'][0]['quantity'],3811205)
        with self.assertRaises(ValueError):self.s.compare_installations([motor[0]['id'],next(r['id'] for r in rows if r['product_scope']=='电机控制器')])
        d={**motor[0],'vehicle_scope':''}
        with self.assertRaises(ValueError):self.s.add_installation(d,self.e)
        with self.assertRaises(ValueError):self.s.add_installation({**motor[0],'share':101},self.e)
    def test_stage_history_recovery(self):
        sid='edrive/D01';r=next(x for x in self.s.library() if x['id']==sid)
        u=self.s.update_stage(sid,'待核查','测试撤回阶段','测试摘录',r['stage_revision'],self.e)
        self.assertEqual(u['verified_quote'],'测试摘录');snap=self.s.backup()
        out=self.s.undo_stage(sid,u['stage_revision'],self.e)
        self.assertEqual(out['verified_quote'],r['evidence'])
        self.s.restore_backup(snap['id'],'RESTORE',self.e)
        self.assertEqual(len(self.s.stage_history(sid)),1)
        self.assertEqual(next(x for x in self.s.library() if x['id']==sid)['stage'],'待核查')
    def test_xlsx_structure_and_no_formula(self):
        ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
        for data,n in [(evidence_excel(self.s),29),(installations_excel(self.s),15)]:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                tree=ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
                self.assertEqual(len(tree.findall('s:sheetData/s:row',ns)),n)
                self.assertFalse(tree.findall('.//s:mergeCell',ns));self.assertFalse(tree.findall('.//s:f',ns))
                if n==29:
                    self.assertEqual(len(tree.findall('s:dataValidations/s:dataValidation',ns)),3)
    def test_http_routes(self):
        c=TestClient(self.h);base='/w/'+self.key+'/api';h={'X-Workbench-Client':'local-ui','X-Workspace-Epoch':self.e}
        self.assertEqual(c.get(base+'/sources/export.xlsx').status_code,200)
        self.assertEqual(c.get(base+'/installations/export.xlsx').status_code,200)
        r=c.put(base+'/source-stage',headers=h,json={'source_id':'edrive/D01','stage':'待核查','reason':'核实依据','quote':'公开短摘录','revision':0})
        self.assertEqual(r.status_code,200);rev=r.json()['stage_revision']
        self.assertEqual(c.get(base+'/source-stage/history',params={'source_id':'edrive/D01'}).json()[0]['reason'],'核实依据')
        self.assertEqual(c.post(base+'/source-stage/undo',headers=h,json={'source_id':'edrive/D01','revision':rev}).status_code,200)
        self.assertEqual(c.put(base+'/source-relationship',headers=h,json={'source_id':'edrive/D01','relationship':'客户','reason':'','url':''}).status_code,400)
        c.close()
    def test_truncation_and_rejection_scope(self):
        # Disposable synthetic records, never seeded or published.
        t=self.s.create_task({'title':'test','question':'test'},self.e)
        for n in range(53):self.s.add_source({'title':f'测试 {n}','company':'星驱科技','product_scope':'电驱测试','published':'2026-12-31','url':f'https://example.com/{n}','evidence':'测试','boundary':'合成'},self.e)
        r=Agent(self.s).start(t['id'],{'question':'对比星驱科技、华为数字能源'},self.e)
        v=r['steps'][0]['result'];self.assertTrue(v['truncated']);self.assertIn('截断',r['report'])
        self.assertGreater(len([x for x in v['rows'] if x['company']=='华为数字能源']),0)
        sid='edrive/D01';l=self.s.attach(t['id'],sid,self.e)[0];self.s.review(t['id'],sid,{'disposition':'reject','note':'测试','reviewer':'测试'},l['revision'],self.e)
        t2=self.s.create_task({'title':'另一任务','question':'test'},self.e)
        r=Agent(self.s).start(t2['id'],{'question':'弗迪动力'},self.e)
        self.assertIn(sid,{x['id'] for x in r['steps'][0]['result']['rows']})
