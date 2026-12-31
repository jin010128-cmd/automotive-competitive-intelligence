import unittest,json,sys
from pathlib import Path
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'src'))
from intelligence import *
class RegistryTests(unittest.TestCase):
 def setUp(self):self.events=json.loads((R/'data/events.json').read_text())
 def test_unique_registry(self):self.assertEqual(build(self.events)['source_count'],12)
 def test_latest_per_scope(self):self.assertEqual(len(build(self.events)['latest']),10)
 def test_desay_transition(self):self.assertEqual([x['id'] for x in build(self.events)['latest'] if x['company']=='Desay SV'],['E08'])
 def test_no_role_mix(self):self.assertEqual([x['role'] for x in build(self.events)['latest'] if x['company']=='Qualcomm'],['芯片生态'])
 def test_duplicate(self):
  with self.assertRaises(ValueError):build(self.events+[self.events[0]])
 def test_url(self):self.assertEqual(canonical('https://www.foo.com/x/?utm_source=test#frag'),'https://www.foo.com/x')
 def test_bad_url(self):
  with self.assertRaises(ValueError):canonical('http://www.foo.com/x')
 def test_overclaim(self):
  e=dict(self.events[3],stage='实际装车/量产')
  with self.assertRaises(ValueError):validate_event(e)
 def test_future(self):
  with self.assertRaises(ValueError):validate_event(dict(self.events[0],date='2027-01-01'))
 def test_regression(self):
  for x in json.loads((R/'data/eval_cases.json').read_text()):
   with self.subTest(case=x['id']):self.assertEqual(classify(x['text']),x['expected'])
if __name__=='__main__':unittest.main()
