import json,argparse
from datetime import date,timedelta
from intelligence import R,build
def report(end):
 end=date.fromisoformat(end);start=end-timedelta(days=6)
 events=build(json.loads((R/'data/events.json').read_text()))['events']
 hits=[e for e in events if start<=date.fromisoformat(e['date'])<=end]
 lines=['# 竞争情报周报｜'+str(start)+' 至 '+str(end),'','历史样本重放，非实时全市场监控。','',f'已人工整理登记事件 {len(hits)} 条；未发现样本不代表市场无变化。']
 for e in hits:
  lines+=['',f"## {e['company']}｜{e['product']}｜{e['stage']}",e['fact'],f"证据：[{e['publisher']}]({e['url']})。",f"限制：{e['caveat']}",f"建议：{e['action']}"]
 lines+=['','## 下周待验证','销售：客户覆盖、RFQ时点；工程：方案范围及量产条件；采购：核心器件与成本。未确认数据不得进入正式商务模型。']
 return '\n'.join(lines)+'\n'
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--end',default='2026-08-30');a=p.parse_args();(R/'outputs'/('weekly_'+a.end+'.md')).write_text(report(a.end))
