"""python -m suites.handoff_qa.atomic.reproduce. No model calls. Python 3.11+."""
from pathlib import Path
import gzip,io,itertools,csv,sys,json,statistics,math,hashlib
ROOT=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def load(part):return json.loads((ROOT/Path(part+'.json')).read_bytes())
def options():
    for first in ('pointer','top3','top6','summary','schema'):
        actions=['stop','pull','anchor','full']+(['audit'] if first=='pointer' else [])
        for a,b in itertools.product(actions,repeat=2):
            yield first,a,b
rules=list(options())
def action(rule,need,engine):
    first=rule[0]
    if not engine:return rule[1+need]
    from megumi.kernel import Bindings, InfoSet, ResourceVec, run
    def info(h,i,t):return InfoSet((h[0].observations[0,1],) if t and i else (),i,t)
    def policy(view,mask,ctx):
        a=first if view.actor==0 else rule[1+view.observations[0]]
        assert mask[a]
        return {a:1.}
    def transport(x,h,acts,shock,i,j,layer,rng):
        return {need if layer=='in' else acts[i]:1.}
    initial=('pointer','top3','top6','summary','schema')
    choices=('stop','pull','anchor','full','audit')
    costs={k:ResourceVec((int(k in ('summary','schema','audit')),int(k not in ('stop','audit')))) for k in initial+choices}
    costs['audit']=ResourceVec((1,1))
    b=Bindings.standard(actions=initial+choices,actors=(0,1),pairs=((0,1),),rounds=2,resource_dim=2,
         cost_table=costs,discovery_p={(0,1):1.},values={},value=lambda *a:'message',
         active_actors=lambda c:(c.t,),info=info,channel=transport,policy=policy,
         meta={'actor_budgets':{0:(1,1),1:(int(first=='pointer'),1)},'actor_spaces':{0:initial,1:choices}})
    h=run(b,seed=8642)
    assert h[0].actions[0]==first and h[1].actions[1]==rule[1+need]
    return h[1].actions[1]
def empirical(row):
    return [int(row['result']==s) for s in ('correct','error','hold')]+[row['tokens'],1]
def sumcost(old,v):
    return v[:3]+[v[i]+old[i] for i in (3,4)]
def avg(rows):return list(map(statistics.mean,zip(*rows)))
def predict(engine=False):
    data=load('cal')
    assert len(data)==36
    # Estimate absolute accuracy from independent recipient probes, conditional on evidence recall.
    rows=[x['atoms'] for x in data]
    assert all(set(x)=={'sender','pointer','top3','top6','sufficient','partial','full'} for x in rows)
    rates={k:avg([empirical(x[k]) for x in rows]) for k in rows[0]}
    def model(x,first,a):
        actor=x.get(first,x['sender'])
        start=empirical(actor)
        if first in ('summary','schema'):
            # No calibrated end-to-end replies. Null transfer prior: preserve sender performance.
            start=sumcost(start,start[:3]+[rates['partial'][3],1])
        if a=='stop':return start
        if a=='full':return sumcost(start,empirical(x['full']))
        if a=='audit':return sumcost(start,sumcost(empirical(x['sender']),rates['partial']))
        if first in ('summary','schema'):return sumcost(start,rates['top6'])
        dest=rates[('pointer','partial','sufficient')[actor['recall']]]
        # Estimate second read cost from the observed per-character increment, no accuracy bonus for anchoring.
        chars=actor['chars']+int(a=='anchor')*actor['anchor_chars']
        scale=(rates['full'][3]-rates['sufficient'][3])/max(1,statistics.mean(r['full']['chars']-r['sufficient']['chars'] for r in rows))
        fee=rates['sufficient'][3]+scale*(chars-statistics.mean(r['sufficient']['chars'] for r in rows))
        return sumcost(start,dest[:3]+[fee,1])
    table={}
    for rule in rules:
        choices=[action(rule,i,engine) for i in (0,1)]
        table['/'.join(rule)]=avg([model(x,rule[0],choices[x.get(rule[0],x['sender'])['need']]) for x in rows])
    limit=.75*rates['full'][3]
    order=ranking(table,limit)
    return dict(rates=rates,forecast=table,limit=limit,ranking=order,choice=order[0],
                hashes={k:hashlib.sha256(gzip.decompress((ROOT/(k+".source.gz")).read_bytes())).hexdigest() if k.endswith(".py") else sha(ROOT/k) for k in ('collect_features.py','atoms.py','reproduce.py','cal.json','probe.json')})
def ranking(t,limit):
    return sorted(t,key=lambda k:(t[k][3]>limit,-t[k][0],t[k][1],t[k][3],k))
def check():
    cfg=load('lock')
    assert cfg==predict()
    return cfg
def actual(x,k):
    if k=='full':return empirical(x[k])
    if k=='masked':return sumcost(empirical(x['sender']),empirical(x[k]))
    f,no,yes=k.split('/')
    a=yes if x[f]['need'] else no
    start=empirical(x[f])
    if f in ('summary','schema'):start=sumcost(empirical(x['sender']),start)
    if a=='stop':return start
    if a=='audit':return sumcost(start,sumcost(empirical(x['audit']),empirical(x['rechecked'])))
    return sumcost(start,empirical(x['full' if a=='full' else f+'_'+a]))
def test():
    cfg=check()
    assert sha(ROOT/'test.json')==(ROOT/'test.sha256').read_text().strip()
    print('SHA256',sha(ROOT/'lock.json'),sha(ROOT/'test.json'))
    used=set()
    for part,n in [('probe',15),('cal',36),('test',60)]:
        rows=load(part)
        assert len(rows)==n
        for r in rows:
            ids=set(r['id'].split('__')[1].split('_'))
            assert not ids&used
            used.update(ids)
        t=sum(x['tokens'] for r in rows for x in r['atoms'].values())
        o=sum(x['out'] for r in rows for x in r['atoms'].values())
        print(part,t,'tokens',sum(len(r['atoms']) for r in rows),'calls',round((t+3*o)*.30/1e6,5),'USD peak uncached')
    est=cfg['forecast']
    cases=[x['atoms'] for x in rows]
    allrows={k:[actual(x,k) for x in cases] for k in list(est)+['full','masked']}
    observed={k:avg(allrows[k]) for k in est}
    order=ranking(observed,cfg['limit'])
    def midrank(t):
        values={k:(v[3]>cfg['limit'],-v[0],v[1],v[3]) for k,v in t.items()}
        return [sum((x<v)+.5*(x==v) for x in values.values()) for v in values.values()]
    print('Spearman (ties averaged)',statistics.correlation(midrank(est),midrank(observed)))
    win=cfg['choice']
    print('choice',win,'rank',order.index(win)+1,'of',len(order))
    print('protocol,correct,error,hold,tokens,mean_turns,prior_accuracy,p_vs_choice')
    for k in ['summary/stop/stop','full','schema/stop/stop','masked','summary/pull/pull','schema/stop/pull','pointer/pull/pull',win]:
        z=allrows[k]
        a,b=([int(x[0]>y[0]) for x,y in zip(i,j)] for i,j in ((z,allrows[win]),(allrows[win],z)))
        n=sum(a)+sum(b)
        p=min(1,2*sum(math.comb(n,i) for i in range(min(sum(a),sum(b))+1))/2**n)
        print(k,*list(map(sum,zip(*z)))[:4],round(avg(z)[4],3),round(est.get(k,cfg['rates']['full'] if k=='full' else cfg['rates']['sender'])[0],3),round(p,6),sep=',')
    with io.StringIO() as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(['protocol','forecast_rank','observed_rank','prediction','accuracy','error','hold','mean_tokens','mean_calls'])
        for k in cfg['ranking']:w.writerow([k,cfg['ranking'].index(k)+1,order.index(k)+1,est[k][0],*observed[k]])
        assert f.getvalue()==(ROOT/'ranks.csv').read_text()
    print('PASS')
if __name__=='__main__':
    assert predict(True)==check()
    test()
