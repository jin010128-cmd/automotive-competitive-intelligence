import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from llm_draft import validate_draft,call
class DraftTests(unittest.TestCase):
 def test_valid_draft_not_verified(self):
  t='该方案已经通过道路测试。';r=validate_draft(dict(stage='道路测试',evidence=t,reason='测试'),t)
  self.assertEqual(r['review_status'],'待人工核验')
 def test_fabricated(self):
  with self.assertRaises(ValueError):validate_draft(dict(stage='订单披露',evidence='已获订单',reason=''), '研发合作')
 def test_wrong_stage(self):
  t='预计量产';
  with self.assertRaises(ValueError):validate_draft(dict(stage='实际装车/量产',evidence=t,reason=''),t)
 def test_consent(self):
  with self.assertRaises(PermissionError):call('public',False)
if __name__=='__main__':unittest.main()
