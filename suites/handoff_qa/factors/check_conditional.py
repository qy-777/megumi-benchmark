"""Check the frozen predictions before reading grades. Bootstrap entire tasks together."""
from .conditional import *
from .score import rho, export
import numpy as np


def test_contract():
    rows = calibration()
    subset = [x for x in rows if 'rechecked' in x]
    assert len(subset)==60
    # For complete records conditional integration must equal exact per-task routing.
    model = fit(subset,False)['tables']['conditional']
    for k,v in model.items():
        assert np.allclose(v,mean(engine.actual(x,k) for x in subset))
    x = subset[0]
    packet = {k:x[k] for k in ('sender','summary','summary_pull')}
    for a in ('stop','pull'):
        assert transition(packet,'summary',a)==transition(x,'summary',a)
    assert transition(packet,'summary','anchor') is None
    assert transition(dict(packet, pointer=x['pointer']),'schema','pull') is None
    print('PASS paired routing, packet isolation, unavailable branches')


def run():
    frozen=read('conditional_lock')
    assert frozen==build(True)==build(False)
    print('verified',sha(LOCK))
    test_contract()
    assert sha(ROOT/'test.json')==(ROOT/'test.sha256').read_text().strip()
    test=read('test')
    assert [r['id'] for r in test]==read('plan')['test']
    original=read('lock')
    tables=dict(old=original['without'], four=original['forecast'], independent=frozen['tables']['independent'], conditional=frozen['tables']['conditional'])
    keys=sorted(tables['old'])
    y=np.array([[engine.actual(r['atoms'],k)[0] for k in keys] for r in test])
    scores=y.mean(axis=0)
    pred={m:np.array([t[k][0] for k in keys]) for m,t in tables.items()}
    export('conditional_scores.csv',[dict(protocol=k,actual=scores[i],**{m:p[i] for m,p in pred.items()})
                                     for i,k in enumerate(keys)])
    for m,p in pred.items():
        print(m,'rho',round(rho(p.tolist(),scores.tolist()),5),'MAE',round(abs(p-scores).mean(),5))
    for f in (*RAW,'summary','schema'):
        ix=[i for i,k in enumerate(keys) if k.split('/')[0]==f]
        print(f,*(round(p[ix].mean(),4) for p in [*pred.values(),scores]))
    for a in ('stop','pull','anchor','full'):
        i=keys.index('summary/'+a+'/'+a)
        print(a,*(round(p[i],4) for p in [*pred.values(),scores]))
    def ranks(x):
        return (np.argsort(np.argsort(x,kind='stable'),kind='stable')+
                (len(x)-1-np.argsort(np.argsort(-x,kind='stable'),kind='stable')))/2
    fixed=[ranks(p) for p in pred.values()]
    rng=np.random.default_rng(20261215)
    draws=np.array([np.corrcoef([*fixed,ranks(y[rng.integers(len(test),size=len(test))].sum(axis=0))])[-1,:-1]
                    for _ in range(3000)])
    print('paired task bootstrap 95%, fixed fit, delta vs independent and vs four',
          np.quantile(draws[:,3,None]-draws[:,[2,1]], [.025,.975],axis=0))

if __name__=='__main__':run()
