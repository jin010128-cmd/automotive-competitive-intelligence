import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from collector import run,discover
from weekly import report
from real_eval import run as evaluate
class ExtensionTests(unittest.TestCase):
 def test_fixture_queue(self):
  x=run();self.assertEqual(len(x['candidates']),2);self.assertTrue(all(c['publication_date'] is None and c['review_status']=='待人工审核' for c in x['candidates']))
 def test_external(self):self.assertEqual(discover('<a href="https://bad.example/x">ADAS</a>','https://press.zf.com/','press.zf.com'),[])
 def test_week(self):self.assertIn('ICPS01E',report('2026-08-30'));self.assertNotIn('ICPS01E',report('2026-08-23'))
 def test_no_model(self):self.assertEqual(evaluate()['attempts'],0);self.assertIsNone(evaluate()['model_agreement_all_attempts'])
