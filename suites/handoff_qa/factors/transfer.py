"""Offline only. Fit on single calls. Cross-fit target difficulty on disjoint full-read calls."""
import json
from .forecast import ROOT,engine,sha,read,mean,mix,st
from .score import rho,export
old=ROOT.parent/'atomic'
def load(folder,name):
    return json.loads((folder/(name+'.json')).read_bytes())

def fit(rows):
    assert all(set(x)==set('sender pointer top3 top6 full partial sufficient'.split()) for x in rows)
    routes={}
    for rule in engine.rules:
        f,a,b=rule
        if f not in ('pointer','top3','top6') or a==b or not {a,b}<= {'stop','full','pull'}:continue
        choices=[engine.action(rule,i,True) for i in (0,1)]
        def payoff(x):
            first=x[f]
            m=choices[first['need']]
            # A retrieval is approximated by a standalone probe of equal support count.
            key={'stop':f,'full':'full','pull':('pointer','partial','sufficient')[first['recall']]}[m]
            return int(x[key]['result']=='correct')
        routes['/'.join(rule)]=[st.mean(payoff(x) for x in rows if ok is None or (x['full']['result']=='correct')==ok)
                                for ok in (None,False,True)]
    assert len(routes)==18
    return routes

def run():
    sources=[old,ROOT]
    cal=[r for d in sources for r in load(d,'cal')]
    model=fit([r['atoms'] for r in cal])
    seen={s for r in cal for s in r['id'].split('__')[1].split('_')}
    records=[]
    for folder in sources:
        assert sha(folder/'test.json')==(folder/'test.sha256').read_text().strip()
        data=load(folder,'test')
        for r in data:
            for s in r['id'].split('__')[1].split('_'):
                assert s not in seen
                seen.add(s)
        # No adaptation and two-way cross-fit, only opposite fold full grades for adaptation.
        folds=[data[i::2] for i in range(2)]
        for i in (0,1):
            p=st.mean(x['atoms']['full']['result']=='correct' for x in folds[1-i])
            for k,(base,lo,hi) in model.items():
                records.append(dict(batch=folder.name,fold=i,protocol=k,anchor=p,raw=base,
                    adjusted=lo*(1-p)+hi*p,actual=st.mean(engine.actual(x['atoms'],k)[0] for x in folds[i])))
        for group in ('all','pull','no_pull'):
            keys=[k for k in model if group=='all' or ('pull' in k)==(group=='pull')]
            def col(c):return [st.mean(r[c] for r in records if r['batch']==folder.name and r['protocol']==k) for k in keys]
            y=col('actual')
            for c in ['raw','adjusted']:
                print(folder.name,group,len(keys),c,'rho',round(rho(col(c),y),5),'MAE',round(st.mean(abs(a-b) for a,b in zip(col(c),y)),5))
    export('transfer.csv',records)
    x=load(old,'lock')['forecast']
    assert sha(old/'lock.json')==(old/'verification.log').read_text().split()[1]
    for i in (0,3,4):
        print('atomic locked 89',i,rho([v[i] for v in x.values()],[st.mean(engine.actual(r['atoms'],k)[i] for r in load(old,'test')) for k in x]))
if __name__=='__main__':
    run()
    print('PASS')
