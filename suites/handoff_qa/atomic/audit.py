"""Paired diagnostics. Run with python -m suites.handoff_qa.atomic.audit."""
import io
import statistics as st
from collections import Counter
from .reproduce import ROOT, check,load,actual,csv,Path,math

def rho(a,b):
    def ranks(v):return [sum((x<y)+.5*(x==y) for x in v) for y in v]
    return st.correlation(ranks(a),ranks(b))

def paired(x,y):
    w=sum(a and not b for a,b in zip(x,y))
    l=sum(b and not a for a,b in zip(x,y))
    return w,l,min(1,2*sum(math.comb(w+l,i) for i in range(min(w,l)+1))/2**(w+l))

cfg=check()
rows=load('test')
rank=list(csv.DictReader((ROOT/'ranks.csv').open()))
for i,k in [(0,'accuracy'),(3,'mean_tokens'),(4,'mean_calls')]:
    pred=[cfg['forecast'][r['protocol']][i] for r in rank]
    observed=[float(r[k]) for r in rank]
    print('Spearman',k,rho(pred,observed))
choice=cfg['choice']
routes=['summary/stop/stop','full','schema/stop/stop','masked','summary/pull/pull','schema/stop/pull','pointer/pull/pull',choice]
data={}
for name in routes:
    data[name]=[actual(r['atoms'],name) for r in rows]
for name in routes:
    seq=data[name]
    cost=sum(x[3] for x in seq)
    wins,losses,p=paired([x[0] for x in data[choice]],[x[0] for x in seq])
    print(name,'avg_tokens',round(cost/len(seq),2),'choice advantage vs arm (wins losses exact_p)',wins,losses,p)
with io.StringIO() as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow(['id','need','retrieved_doc_ids','sender','summary','full','schema','masked','always_ask','ask_if_needed','request_first','chosen','chosen_tokens','chosen_turns'])
    for i,r in enumerate(rows):
        x=r['atoms']['top3']
        w.writerow([r['id'],x['need'],' '.join(x['pull']) if x['need'] else '',r['atoms']['sender']['result'],
            *[('correct','error','hold')[data[k][i][:3].index(1)] for k in routes],*data[choice][i][3:]])
    assert f.getvalue()==(ROOT/'cases.csv').read_text()
print('Schema visible -> masked',Counter((r['atoms']['schema']['result'],r['atoms']['masked']['result']) for r in rows))
print('Initial -> chosen',Counter((r['atoms']['top3']['result'],r['atoms']['top3_pull' if r['atoms']['top3']['need'] else 'top3']['result']) for r in rows))
