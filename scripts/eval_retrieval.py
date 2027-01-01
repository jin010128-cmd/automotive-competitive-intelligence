"""Same immutable questions, expected IDs and task fixture on either code root."""
import argparse,json,sys,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--out',required=True);a=p.parse_args()
root=Path(a.root).resolve();sys.path.insert(0,str(root))
from workbench.store import Store
from workbench.hub import Hub
from workbench.agent import Agent
gold=json.loads((Path(__file__).resolve().parents[1]/'data/retrieval_gold_v7.json').read_text())
out=[]
with tempfile.TemporaryDirectory() as tmp:
 h=Hub(Path(tmp),test=True);s=h.base[0];semi=h.open(h.create({'preset':'semi','examples':True})['id'])[0]
 for space,q,g in gold:
  st=s if space=='auto' else semi;e=st.info()['epoch'];t=st.create_task({'title':'评估','question':q},e)
  if space=='auto':
   for sid in ('v2/E07','v2/E08'):st.attach(t['id'],sid,e)
   # Only questions 14 and 15 intentionally have rejected material; other questions use neutral links.
   if q in ('当前任务已关联证据','德赛西威与博世对比'):
    l=next(x for x in st.links(t['id']) if x['id']=='v2/E08')
    st.review(t['id'],l['id'],{'disposition':'reject','note':'本任务不适用','reviewer':'评估'},l['revision'],e)
  r=Agent(st).start(t['id'],{'question':q},e);assert r['status']=='completed',r
  got={x['id'] for x in r['steps'][0]['result']['rows']};expected=set(g)
  out.append(dict(space=space,question=q,expected=sorted(expected),actual=sorted(got),hit=sorted(got&expected),missed=sorted(expected-got),extra=sorted(got-expected)))
summary={k:sum(len(x[k]) for x in out) for k in ('hit','missed','extra')}
summary['exact']=sum(not x['missed'] and not x['extra'] for x in out)
Path(a.out).write_text(json.dumps({'summary':summary,'questions':out},ensure_ascii=False,indent=2)+'\n')
print(summary)
