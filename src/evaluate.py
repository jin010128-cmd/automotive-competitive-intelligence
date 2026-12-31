"""Fixed, hand-authored regression fixtures; not an independent model benchmark."""
import json,csv
from pathlib import Path
from intelligence import classify
R=Path(__file__).resolve().parents[1]
cases=json.loads((R/'data/eval_cases.json').read_text())
rows=[]
for c in cases:
 naive='实际装车/量产' if any(k in c['text'].lower() for k in ['量产','production']) else classify(c['text'])
 rule=classify(c['text'])
 rows.append({**c,'naive':naive,'rule':rule,'rule_correct':rule==c['expected'],'naive_correct':naive==c['expected']})
out=R/'outputs'/'evaluation.csv'
with out.open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
print('Regression fixtures:',len(rows),'rule matches:',sum(c['rule_correct'] for c in rows),'naive matches:',sum(c['naive_correct'] for c in rows))
