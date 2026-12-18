"""Offline audit: python score.py [--engine]. Run from any directory."""
from .forecast import *
import csv,random,io
def ranks(values):
    return [sum((x<y)+.5*(x==y) for x in values) for y in values]
def rho(a,b):return st.correlation(ranks(a),ranks(b))
def export(name,rows):
    with __import__('io').StringIO() as f:
        w=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
        assert f.getvalue()==(ROOT/name).read_text("utf8")
def run():
    verify()
    cfg=read('lock')
    if '--engine' in sys.argv:assert cfg==config(True)
    test=read('test')
    plan=read('plan')
    assert len(test)==120 and [r['id'] for r in test]==plan['test']
    ids=[v for split in plan.values() for i in split for v in i.split('__')[1].split('_')]
    assert len(set(ids))==len(ids)
    print('lock',sha(ROOT/'lock.json'),'test',sha(ROOT/'test.json'))
    cells=[]
    for k in read('cal')[0]['cells']:
        records=[x['cells'][k] for x in read('cal')]
        cells.append(dict(condition=k,n=len(records),correct=sum(ok['result']=='correct' for ok in records),
            wrong_copy=sum(ok['copied_wrong'] for ok in records),
            mean_input=st.mean(input_n(x) for x in records)))
    export('effects.csv',cells)
    for part in ('cal','test'):
        calls=[x for r in read(part) for key in ('atoms','cells') for x in r.get(key,{}).values()]
        print(part,len(calls),'calls',sum(x['tokens'] for x in calls),'tokens',
              round(sum(x['tokens']+3*x['out'] for x in calls)*.30e-6,5),'USD',
              sum(x['stop']!='stop' for x in calls),'truncated')
    keys=cfg['order']
    observations=[[engine.actual(row['atoms'],k) for row in test] for k in keys]
    actual=[mean(xs) for xs in observations]
    y=[x[0] for x in actual]
    x=[cfg['forecast'][k][0] for k in keys]
    old=[cfg['without'][k][0] for k in keys]
    pr=[89.5-v for v in ranks(x)]
    ar=[89.5-v for v in ranks(y)]
    export('results.csv',[dict(protocol=k,forecast=x[i],measured=y[i],predicted_rank=pr[i],actual_rank=ar[i],
        correct=sum(v[0] for v in observations[i]),error=sum(v[1] for v in observations[i]),hold=sum(v[2] for v in observations[i]),
        tokens=sum(v[3] for v in observations[i]),turns=actual[i][4],without_factors=old[i]) for i,k in enumerate(keys)])
    print('choice',keys[0],x[0],y[0],ar[0])
    print('Spearman accuracy',rho(x,y),'without factors',rho(old,y),'MAE',st.mean(abs(i-j) for i,j in zip(x,y)))
    print('Spearman tokens',rho([cfg['forecast'][k][3] for k in keys],[v[3] for v in actual]))
    # Resample tasks together across protocols, keeping the prediction fixed.
    rng=random.Random(91271)
    boot=[]
    for _ in range(1000):
        take=rng.choices(range(len(test)),k=len(test))
        boot.append(rho(x,[sum(v[j][0] for j in take) for v in observations]))
    print('paired task bootstrap 95%',sorted(boot)[24],sorted(boot)[974])
    for k in ('summary/stop/stop','full','schema/stop/stop','masked','summary/pull/pull','schema/stop/pull',keys[0]):
        a=[engine.actual(r['atoms'],k) for r in test]
        w=sum(v[0]>u[0] for v,u in zip(observations[0],a))
        l=sum(v[0]<u[0] for v,u in zip(observations[0],a))
        p=min(1,2*sum(math.comb(w+l,j) for j in range(min(w,l)+1))/2**(w+l))
        print(k,*map(sum,zip(*a)),w,l,p)
    print('PASS: integrity and replay')
if __name__=='__main__':run()
