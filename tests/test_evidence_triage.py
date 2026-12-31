import copy, csv, json, sys, unittest
from pathlib import Path
from html.parser import HTMLParser
R=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(R/'src'))
from evidence_triage import *
class EvidenceTriageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=json.loads((R/'data/public_claims_v3.json').read_text())
        cls.queue=[queue_item(x) for x in cls.rows]
    def test_source_claim_count_and_language(self):
        self.assertEqual(len(validate_claims(self.rows)),19)
        self.assertEqual(len({canonical(x['url']) for x in self.rows}),18)
        self.assertEqual({x['lang'] for x in self.rows},{'zh','en','ko'})
        self.assertFalse({canonical(x['url']) for x in self.rows}&{canonical(x['url']) for x in json.loads((R/'data/events.json').read_text())})
    def test_same_document_different_claim(self):
        a,b=self.rows[11:13]
        self.assertEqual(a['url'],b['url'])
        self.assertNotEqual(a['target'],b['target'])
        self.assertEqual(classify_v3(' | '.join(a['fragments'])),ORDER)
        self.assertEqual(classify_v3(' | '.join(b['fragments'])),SOP)
        self.assertNotEqual(source_hash(a),source_hash(b))
    def test_duplicate_claim(self):
        with self.assertRaises(ValueError):validate_claims(self.rows+[dict(self.rows[0],id='P99')])
    def test_duplicate_id_and_future(self):
        with self.assertRaises(ValueError):validate_claims(self.rows+[dict(self.rows[0],target='new')])
        with self.assertRaises(ValueError):validate_claims([dict(self.rows[0],date='2027-01-02')])
    def test_regression_original(self):
        for fixture in json.loads((R/'data/eval_cases.json').read_text()):
            with self.subTest(fixture=fixture['id']):
                self.assertEqual(classify_v3(fixture['text']),fixture['expected'])
    def test_safety_cases(self):
        for excerpt, expected in [
            ('New platform production-ready; not yet in series production',UNKNOWN),
            ('A Letter of Intent for a supply agreement',UNKNOWN),
            ('A merger agreement; other product has entered mass production',UNKNOWN),
            ('已有项目预定点，预计12月量产',UNKNOWN),
            ('该款尚未量产，已正式量产',UNKNOWN),
            ('Not secured a design win',UNKNOWN),
            ('다음 해 양산 예정',UNKNOWN),
            ('차량 제어기를 양산 개발 중',UNKNOWN),
            ('고객사와 공동 개발',COLLAB),
            ('软件在环 POC，未进入量产',TECH),
            ('该项目已通过道路测试',ROAD),
            ('has entered mass production; secured a new design win',UNKNOWN),
        ]:
            with self.subTest(excerpt=excerpt):self.assertEqual(classify_v3(excerpt),expected)
    def test_metrics_reconcile(self):
        rows=replay(self.rows)
        self.assertEqual(metrics(rows,'keyword')['false_sop'],7)
        self.assertEqual(metrics(rows,'v2')['correct'],7)
        self.assertEqual(metrics(rows,'v3')['correct'],18)
        self.assertEqual(metrics(rows,'v3')['sop_detected'],4)
        self.assertEqual(metrics(rows,'v3')['wrong_high'],0)
        self.assertEqual([r['id'] for r in rows if not r['v3_correct']],['P10'])
    def test_unknown_is_not_approval(self):
        self.assertTrue(all(q['status']=='pending' and q['commercial_handoff']=='BLOCKED' for q in self.queue))
        self.assertEqual(Counter(q['priority'] for q in self.queue),{'P1':4,'P2':12,'P3':3})
    def demo_review(self,item,**kwargs):
        return {'claim_id':item['claim_id'],'source_sha256':item['source_sha256'],
                'reviewer':'TEST-ONLY','reviewed_on':ASOF.isoformat(),'decision':'approve_for_monitoring',
                'reason':'synthetic unit-test review, not a real reviewer',
                'confirmed_scope':item['scope'],'confirmed_stage':item['draft_stage'],**kwargs}
    def test_direct_approval_only_verify(self):
        q=self.queue[2]
        out=apply_review(q,self.demo_review(q))
        self.assertEqual(out['commercial_handoff'],'VERIFY_ONLY')
        self.assertEqual(out['status'],'approve_for_monitoring')
        self.assertNotIn('volume',out)
        self.assertNotIn('price',out)
    def test_adjacent_approval_only_monitor(self):
        q=self.queue[0]
        out=apply_review(q,self.demo_review(q))
        self.assertEqual(out['commercial_handoff'],'MONITOR_ONLY')
    def test_no_scope_or_sop_upgrade(self):
        q=self.queue[2]
        for kwargs in [{'confirmed_scope':'单域座舱'},{'confirmed_stage':SOP},{'confirmed_stage':ORDER}]:
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):apply_review(q,self.demo_review(q,**kwargs))
    def test_stale_or_missing_reviewer(self):
        q=self.queue[2]
        for kwargs in [{'source_sha256':'invalid'},{'reviewer':''},{'reviewed_on':'2026-12-31'}]:
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):apply_review(q,self.demo_review(q,**kwargs))
        changed=dict(self.rows[2],boundary='revised')
        self.assertNotEqual(q['source_sha256'],source_hash(changed))
        with self.assertRaises(ValueError):apply_review(queue_item(changed),self.demo_review(q))
    def test_review_request_stays_blocked(self):
        q=self.queue[2]
        for decision in ('request_evidence','reject'):
            self.assertEqual(apply_review(q,self.demo_review(q,decision=decision))['commercial_handoff'],'BLOCKED')
    def test_batch_unknown_duplicate(self):
        q=self.queue[2];r=self.demo_review(q)
        with self.assertRaises(ValueError):apply_review_batch(self.queue,[r,r])
        with self.assertRaises(ValueError):apply_review_batch(self.queue,[dict(r,claim_id='NOPE')])
        self.assertEqual(sum(x['status']=='approve_for_monitoring' for x in apply_review_batch(self.queue,[r])),1)
    def test_rendered_rows_no_approval(self):
        class Parser(HTMLParser):
            def __init__(self):super().__init__();self.count=0
            def handle_starttag(self,tag,attrs):
                if tag=='tr' and 'data-priority' in dict(attrs):self.count+=1
        page=R/'docs/evidence_review.html'
        p=Parser();p.feed(page.read_text())
        self.assertEqual(p.count,19)
        self.assertIn('待审核 / BLOCKED',page.read_text())
        self.assertNotIn('__QUEUE__',page.read_text())
if __name__=='__main__':unittest.main()
