"""V3 research replay: claim-level triage, not autonomous source verification.

The existing V2 classifier is deliberately left unchanged for comparison.
A research editor has scoped each excerpt to a named product/program. The
classifier only sees the snippets, not the reference label or manual fact.
No LLM, company-internal data, live monitoring or approval is simulated as real.
"""
from __future__ import annotations
import argparse, json, csv, re, hashlib, html
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from intelligence import R, STAGES, classify, canonical

SOP, ORDER, ROAD, TECH, COLLAB, UNKNOWN = (
    '实际装车/量产', '订单披露', '道路测试', '技术发布', '研发合作', '待核查')
HIGH = {SOP, ORDER, ROAD}
ASOF = date(2027, 1, 1)
DIRECT = {'跨域计算'}
ADJACENT = {'单域座舱', '单域智驾', '分域组合', '芯片/SoC'}
SCOPES = DIRECT | ADJACENT | {'传感器', '座舱模块/非计算', '并购/软件生态'}
# Order is intentional: corporate/LOI context and negation before milestones.
def norm(text: str) -> str:
    return re.sub(r'\s+', ' ', text.lower().replace('‑','-').replace('–','-').replace('’', "'")).strip()

def triage(text: str) -> tuple[str, str]:
    t = norm(text)
    def m(rx):
        return bool(re.search(rx, t))
    if m(r'letter of intent|\bloi\b|memorandum of understanding|\bmou\b|意向书|备忘录|양해각서|의향서'):
        return UNKNOWN, 'intention_not_order'
    if m(r'agreement to acquire|acquisition agreement|merger agreement|收购协议|并购协议|인수 계약'):
        return UNKNOWN, 'transaction_not_product_stage'
    if m(r'尚未量产|未量产|未进入量产|not yet in (?:mass|series) production|not in production|미양산|양산되지'):
        if m(r'已(?:正式|实现|开始)?量产|has entered mass production|went into series production'):
            return UNKNOWN, 'contradictory_sop'
    if m(r'未(?:获|获得).{0,15}(?:订单|定点)|未通过道路测试|not (?:secured|passed road test)|no (?:order|design win)|미수주'):
        return UNKNOWN, 'negative_claim'
    planned = m(r'预计|计划|即将|未来.{0,10}量产|to become|planned|expected|production[- ]ready|양산을 시작한다고|양산 예정|양산 개발')
    # Actual explicit statements only; broad 'production' token is insufficient.
    actual = m(r'has entered (?:mass|series) production|went into (?:mass|series) production|has entered series production|announced the mass production of|already deployed in mass-produced vehicles|\bdelivers over \d|\bhas (?:developed and )?delivered\b|实现(?:全球首发|首次|正式)?量产|首次大规模装车量产|已(?:实现|正式|开始)?量产|已批量交付|已装车量产|양산에 돌입|양산을 완료')
    order = m(r'已(?:获|获得).{0,32}(?:订单|定点)|获.{0,8}定点|secured.{0,35}(?:design win|business win)|won.{0,20}order|announced an award from|selects.{0,45}as its.{0,24}provider|수주했다|수주를 확보')
    preaward = m(r'预定点|预选|preliminary (?:award|selection)|shortlist|예비 수주')
    if actual and planned and not order:
        return UNKNOWN, 'mixed_actual_and_future_review'
    if actual and order:
        return UNKNOWN, 'mixed_milestones_split_claim'
    if actual:
        return SOP, 'explicit_production_or_delivery'
    if order and not preaward:
        return ORDER, 'explicit_selection_or_business_award'
    if m(r'passed road test|已(?:经)?通过道路测试|完成道路测试|실도로 시험.{0,8}통과'):
        return ROAD, 'explicit_road_test'
    # Exhibition in the future is not an exhibition completed.
    demo = m(r'unveiled|showcase|making its debut|software in the loop|\bdemonstrator\b|is sampling|发布|展示|概念验证|\bpoc\b|送样|공개했다|선보였다')
    if demo:
        return TECH, 'demonstration_or_public_launch'
    if m(r'collaborat|partner|合作|联合研发|共同研发|jointly develop|共同开发|공동\s*개발|협업'):
        return COLLAB, 'development_or_collaboration'
    return UNKNOWN, 'insufficient_explicit_evidence'

def classify_v3(text: str) -> str:
    return triage(text)[0]

def source_hash(row):
    body = {key:row[key] for key in ('id','date','url','publisher','company','role','target','scope','fragments','fact','boundary','verification')}
    return hashlib.sha256(json.dumps(body,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

def validate_claims(rows):
    ids, keys = set(),set()
    for row in rows:
        for field in ('id','date','publisher','company','role','target','scope','lang','url','fragments','reference','fact','boundary','verification'):
            if not row.get(field): raise ValueError(f'missing {field}')
        key=(canonical(row['url']),row['company'],row['target'],row['scope'])
        if row['id'] in ids or key in keys: raise ValueError('duplicate claim')
        if not re.fullmatch(r'P\d{2,}',row['id']): raise ValueError('claim ID')
        if date.fromisoformat(row['date'])>ASOF: raise ValueError('future source')
        if row['scope'] not in SCOPES or row['reference'] not in STAGES or row['lang'] not in {'zh','en','ko'}:
            raise ValueError('unknown enum')
        if not isinstance(row['fragments'],list) or not all(isinstance(x,str) and 0<len(x.strip())<=180 for x in row['fragments']):
            raise ValueError('short evidence required')
        ids.add(row['id']);keys.add(key)
    return rows

def replay(rows):
    result=[]
    for row in validate_claims(rows):
        excerpt=' | '.join(row['fragments'])
        baseline=classify(excerpt)
        naive=SOP if any(w in norm(excerpt) for w in ('量产','production','양산')) else baseline
        predicted,reason=triage(excerpt)
        result.append({'id':row['id'],'url':row['url'],'lang':row['lang'],'target':row['target'],'scope':row['scope'],
                       'reference':row['reference'],'keyword':naive,'v2':baseline,'v3':predicted,'rule':reason,
                       'v2_correct':baseline==row['reference'],'v3_correct':predicted==row['reference']})
    return result

def metrics(rows, key):
    n=len(rows)
    high=sum(r[key] in HIGH for r in rows)
    wrong_high=sum(r[key] in HIGH and r[key]!=r['reference'] for r in rows)
    actual=sum(r['reference']==SOP for r in rows)
    false_sop=sum(r[key]==SOP and r['reference']!=SOP for r in rows)
    return {'n':n,'correct':sum(r[key]==r['reference'] for r in rows),'accuracy':sum(r[key]==r['reference'] for r in rows)/n if n else None,
            'high_predictions':high,'wrong_high':wrong_high,'wrong_high_share':wrong_high/high if high else None,
            'false_sop':false_sop,'non_sop_reference':n-actual,
            'false_sop_rate':false_sop/(n-actual) if n>actual else None,
            'sop_detected':sum(r[key]==SOP and r['reference']==SOP for r in rows),'sop_reference':actual,
            'pending_predictions':sum(r[key]==UNKNOWN for r in rows)}

# Business queue: priorities are fictional scenario design assumptions, not actual
# customer/company priorities. No event can enter the commercial model automatically.
def queue_item(row):
    stage,reason=triage(' | '.join(row['fragments']))
    relevance='direct' if row['scope'] in DIRECT else 'adjacent' if row['scope'] in ADJACENT else 'separate'
    priority='P1' if relevance=='direct' else 'P2' if relevance=='adjacent' else 'P3'
    owner='产品+工程' if relevance=='direct' else '销售+产品' if stage in HIGH else '市场研究'
    due=(ASOF+timedelta(days={'P1':3,'P2':7,'P3':14}[priority])).isoformat()
    return {'claim_id':row['id'],'source_sha256':source_hash(row),'url':row['url'],'published_date':row['date'],
            'review_created':ASOF.isoformat(),'target':row['target'],'scope':row['scope'],'source_role':row['role'],
            'draft_stage':stage,'rule_reason':reason,'relevance':relevance,'priority':priority,'suggested_owner':owner,
            'suggested_due':due,'fact_summary_unapproved':row['fact'],'boundary':row['boundary'],
            'verification_question':row['verification'],'status':'pending','commercial_handoff':'BLOCKED'}

def apply_review(item, review):
    """Explicit reviewer action bound to the exact claim version. Not a login or
    an enterprise audit system: the alias is operator-supplied, not authenticated."""
    if review.get('claim_id')!=item['claim_id'] or review.get('source_sha256')!=item['source_sha256']:
        raise ValueError('stale or wrong claim')
    if not all(isinstance(review.get(k),str) and review[k].strip() for k in ('reviewer','reviewed_on','decision','reason')):
        raise ValueError('missing reviewer, date, decision or reason')
    if not ASOF<=date.fromisoformat(review['reviewed_on']):
        raise ValueError('review date precedes queue')
    decision=review['decision']
    if decision not in ('approve_for_monitoring','request_evidence','reject'):
        raise ValueError('invalid decision')
    out={**item,'reviewer':review['reviewer'],'reviewed_on':review['reviewed_on'],'review_reason':review['reason'],
         'status':decision}
    if decision=='approve_for_monitoring':
        if review.get('confirmed_stage') not in STAGES or not review.get('confirmed_scope')==item['scope']:
            raise ValueError('explicit stage and scope confirmation required')
        # High-stage upgrade must be queued as new evidence, not just a reviewer override.
        if review['confirmed_stage'] in HIGH and review['confirmed_stage']!=item['draft_stage']:
            raise ValueError('high-stage change requires fresh claim/evidence version')
        out['confirmed_stage']=review['confirmed_stage']
        out['commercial_handoff']='VERIFY_ONLY' if item['relevance']=='direct' else 'MONITOR_ONLY'
    return out

def write_csv(path, rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def render_queue(data, queue, summary, path):
    esc=lambda value:html.escape(str(value),quote=True)
    overall=summary["overall"]
    metric_rows="".join(f"<tr><th>{esc(name)}</th><td>{m['correct']}/{m['n']}</td><td>{m['false_sop']}/{m['non_sop_reference']}</td><td>{m['sop_detected']}/{m['sop_reference']}</td><td>{m['pending_predictions']}</td></tr>" for name,m in overall.items())
    by_id={r['id']:r for r in data}
    table_rows=[]
    for q in sorted(queue,key=lambda x:(x['priority'],x['claim_id'])):
        raw=by_id[q['claim_id']]
        cells=[q['claim_id']+' / '+q['priority'],q['published_date'],q['target'],q['scope']+' / '+q['source_role'],
               q['draft_stage'],q['fact_summary_unapproved'],q['boundary'],q['verification_question'],q['suggested_owner']+' / '+q['suggested_due']]
        table_rows.append('<tr data-priority="'+esc(q['priority'])+'">' + ''.join('<td>'+esc(c)+'</td>' for c in cells)
                          + '<td><a href="'+esc(q['url'])+'" target="_blank" rel="noopener noreferrer">'+esc(raw['publisher'])+'</a><p>'+esc(' | '.join(raw['fragments']))+'</p></td><td>待审核 / BLOCKED</td></tr>')
    page='''<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>证据审核队列 · 汽车电子竞争情报</title>
<style>body{margin:0;background:#f3f6f7;color:#183545;font:14px/1.55 system-ui,"Microsoft YaHei",sans-serif}header{background:#163945;color:white;padding:23px max(20px,calc((100vw - 1450px)/2))}header a{color:#ccf4eb}header h1{margin:0 0 5px;font-size:26px}main{max-width:1450px;margin:auto;padding:20px}.panel{background:white;border:1px solid #d8e3e6;border-radius:8px;padding:16px;margin-bottom:14px}.cards{display:flex;gap:16px;flex-wrap:wrap}.card{flex:1;min-width:150px}.card b{display:block;font-size:26px}table{border-collapse:collapse;width:100%;font-size:13px}td,th{padding:9px;vertical-align:top;border-bottom:1px solid #dbe7e9;text-align:left}th{background:#edf3f5;color:#285464;white-space:nowrap}.scroll{overflow:auto}#queue td{min-width:100px}#queue td:nth-child(3),#queue td:nth-child(6),#queue td:nth-child(7),#queue td:nth-child(8),#queue td:nth-child(10){min-width:190px}.muted{color:#60767e}.warning{border-left:4px solid #a66b20;background:#fff5e6;padding:10px}a{color:#117971}input,select{padding:8px;border:1px solid #baccd0;border-radius:5px;color:#183545;font:inherit}h2{margin:0 0 9px;font-size:18px}p{margin:6px 0}</style>
<header><h1>公开证据审核队列</h1><p>汽车电子竞争情报 · V3 回放 | <a href="index.html">返回原事件工作台</a></p></header>
<main><div class="panel cards"><div class="card"><b>__CLAIMS__</b>业务主张</div><div class="card"><b>__SOURCES__</b>独立来源页面</div><div class="card"><b>__DIRECT__</b>直接研究优先项（假设）</div><div class="card"><b>0</b>已审批 / 商业模型输入</div></div>
<div class="panel"><h2>来源短证据复盘</h2><div class="scroll"><table><thead><tr><th>规则</th><th>与参考一致</th><th>非SOP误升SOP</th><th>识别实际量产/交付</th><th>待核查</th></tr></thead><tbody>__METRICS__</tbody></table></div><p class="warning">定向难例、同一AI辅助编辑者标注与开发；不是盲测或大模型准确率。短段已从官方页面摘取，但未独立核实企业内部事实。V3 不自动写入 V2 正式登记库。</p></div>
<div class="panel"><h2>待核实的业务行动</h2><p>示范任务：舱驾融合 / 中央计算。优先级与负责人是设计假设，不是企业实际分配。所有行都待人工评审，不能作为收入、成本、订单量或份额输入。</p>
<label>优先级 <select id="priority"><option value="">全部</option><option>P1</option><option>P2</option><option>P3</option></select></label> <label>搜索 <input id="search" placeholder="产品、来源或验证问题"></label> <span id="count" class="muted" aria-live="polite"></span>
<div class="scroll"><table id="queue"><thead><tr><th>ID / 优先级</th><th>公告日</th><th>产品 / 项目</th><th>范围 / 角色</th><th>规则草稿</th><th>事实转述</th><th>不能由此推断</th><th>核实问题</th><th>建议角色 / 日期</th><th>来源 / 短证据</th><th>审核状态</th></tr></thead><tbody>__QUEUE__</tbody></table></div>
<p class="muted">页面仅供查阅和筛选。审批通过本地 Python 工具提交，保留来源版本哈希；实际访谈及API评测尚未进行。</p></div></main>
<script>const sel=document.getElementById('priority'),search=document.getElementById('search'),rows=[...document.querySelectorAll('#queue tbody tr')];function filter(){let n=0;for(const r of rows){r.hidden=!!((sel.value&&r.dataset.priority!==sel.value)||!r.textContent.toLowerCase().includes(search.value.toLowerCase()));if(!r.hidden)n++}document.getElementById('count').textContent=n+' 条'}sel.addEventListener('change',filter);search.addEventListener('input',filter);filter();</script></html>'''
    for token,value in [('__CLAIMS__',summary['claims']),('__SOURCES__',summary['unique_sources']),('__DIRECT__',summary['queue_priorities'].get('P1',0)),('__METRICS__',metric_rows),('__QUEUE__',''.join(table_rows))]:
        page=page.replace(token,str(value))
    path.write_text(page,encoding='utf-8')

def apply_review_batch(queue,reviews):
    requested={}
    known={q['claim_id'] for q in queue}
    for review in reviews:
        claim_id=review.get('claim_id')
        if claim_id not in known or claim_id in requested:
            raise ValueError('unknown or duplicate review')
        requested[claim_id]=review
    return [apply_review(q,requested[q['claim_id']]) if q['claim_id'] in requested else q for q in queue]

def main():
    data=json.loads((R/'data/public_claims_v3.json').read_text())
    rows=replay(data)
    methods=['keyword','v2','v3']
    summary={'as_of':ASOF.isoformat(),'claims':len(rows),'unique_sources':len({canonical(x['url']) for x in data}),
        'languages':dict(Counter(r['lang'] for r in rows)),'reference_counts':dict(Counter(r['reference'] for r in rows)),
        'design':'retrospective purposeful challenge set, AI-assisted same editor labels and writes rules; not blind, not representative',
        'llm_status':'not run; no authorized API configuration',
        'overall':{m:metrics(rows,m) for m in methods},
        'by_language':{l:{m:metrics([r for r in rows if r['lang']==l],m) for m in methods}
                       for l in sorted({r['lang'] for r in rows})}}
    out=R/'outputs';out.mkdir(exist_ok=True)
    write_csv(out/'public_claim_replay.csv', rows)
    queue=[queue_item(r) for r in data]
    write_csv(out/'review_queue_v3.csv',queue)
    summary['queue_priorities']=dict(Counter(q['priority'] for q in queue))
    summary['approved']=sum(q['status']=='approve_for_monitoring' for q in queue)
    render_queue(data,queue,summary,R/'docs/evidence_review.html')
    (out/'public_claim_metrics.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    return summary
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--review-file',type=Path,help='Local JSON array; not for publication')
    args=p.parse_args()
    if args.review_file:
        data=validate_claims(json.loads((R/'data/public_claims_v3.json').read_text()))
        reviews=json.loads(args.review_file.read_text())
        reviewed=apply_review_batch([queue_item(r) for r in data],reviews)
        dest=R/'local_reviews'/'reviewed_queue.json'
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(json.dumps(reviewed,ensure_ascii=False,indent=2))
        print('Local approval records written:',dest,'No finance assumptions exported')
    else:
        main()
