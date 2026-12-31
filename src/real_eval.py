"""Evaluation harness on independently human-tagged public excerpts. No API by default."""
import argparse,json,time,os
from intelligence import R,classify
from llm_draft import call
def run(consent=False):
 events=json.loads((R/'data/events.json').read_text())
 out=[]
 for e in events:
  for repeat in range(3 if consent else 1):
   t=time.monotonic();row={'id':e['id'],'reference':e['stage'],'source':e['url'],'rule':classify(e['evidence']),'repeat':repeat+1,'model':os.environ.get('CI_MODEL_NAME','not-run') if consent else 'not-run','model_stage':None,'exact_quote':None,'review':None,'latency_s':None,'error':None}
   if consent:
    try:
     d=call(e['evidence'],True);row.update(model_stage=d['stage'],exact_quote=d['evidence'] in e['evidence'],review=d['review_status'],latency_s=round(time.monotonic()-t,3))
    except Exception as ex:row.update(error=type(ex).__name__,latency_s=round(time.monotonic()-t,3))
   out.append(row)
 n=len(out);accepted=[r for r in out if r['model_stage'] is not None]
 return {'status':'live model run' if consent else 'not run: explicit consent and API credentials required','dataset':'curated source snippets, not independent blind evaluation; source titles not sent','cases':len(events),'attempts':n if consent else 0,'validated':len(accepted),'rule_agreement':sum(r['rule']==r['reference'] for r in out)/n,'model_agreement_all_attempts':sum(r['model_stage']==r['reference'] for r in out)/n if consent else None,'false_high_stage_accepted':sum(r['model_stage'] in ['实际装车/量产','订单披露','道路测试'] and r['model_stage']!=r['reference'] for r in accepted) if consent else None,'rows':out}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--consent',action='store_true');a=p.parse_args();d=run(a.consent);(R/'outputs/model_eval.json').write_text(json.dumps(d,ensure_ascii=False,indent=2));print(d['status'])
