"""Retrospective. Use atomic outcome estimates wherever identified, conditional costs throughout."""
from conditional import build, RAW, transition, calibration
from transfer import old, load, fit
from score import ROOT, engine, rho, sha, read, st, export

def run():
    locked = load(old,'lock')
    limit = locked['limit']
    conditional = build(True)
    assert conditional == read('conditional_lock')
    table = conditional['tables']['conditional']
    rows = [r['atoms'] for d in (old,ROOT) for r in load(d,'cal')]
    atomic = fit(rows)
    history = calibration()
    hybrid = {}
    for rule in engine.rules:
        f = rule[0]
        k = '/'.join(rule)
        out = list(table[k])
        if f in RAW:
            scores = [0.,0.,0.]
            for i in (0,1):
                move = engine.action(rule,i,True)
                group = [x for x in rows if x[f]['need']==i]
                if move in ('pull','stop','full'):
                    for x in group:
                        probe = ('pointer','partial','sufficient')[x[f]['recall']]
                        key = dict(stop=f,full='full',pull=probe)[move]
                        for j,v in enumerate(engine.empirical(x[key])[:3]):
                            scores[j] += v/len(rows)
                else:
                    # Use conditional branch estimates only for unmeasured actions.
                    observed = [v for x in history if x[f]['need']==i
                                and (v:=transition(x,f,move)) is not None]
                    for j,v in enumerate(engine.avg(observed)[:3]):
                        scores[j] += v*len(group)/len(rows)
            out[:3] = [round(v,14) for v in scores]
        hybrid[k]=out
        assert abs(sum(out[:3])-1)<1e-10
        if k in atomic: assert abs(out[0]-atomic[k][0])<1e-10
    models = dict(original=locked['forecast'],conditional=table,hybrid=hybrid)
    print('Token ceiling',limit)
    picks=[]
    for label,model in models.items():
        assert len(model)==89
        win=engine.ranking(model,limit)[0]
        print(label,win,model[win])
        picks.append(win)
    assert set(picks)=={locked['choice']}
    result=[]
    for folder in (old,ROOT):
        assert sha(folder/'test.json')==(folder/'test.sha256').read_text().strip()
        data=load(folder,'test')
        def total(k):
            return list(map(sum,zip(*(engine.actual(r['atoms'],k) for r in data))))
        full=total('full')
        for k in dict.fromkeys(picks+['top3/pull/pull','summary/stop/stop','full']):
            c,e,h,t,n=total(k)
            print(len(data),k,c,e,h,t,round(n/len(data),3),round(100*(t/full[3]-1),2),'%')
        for k in table:
            c,e,h,t,n=total(k)
            result.append(dict(batch=folder.name,protocol=k,correct=c,error=e,hold=h,tokens=t,turns=n/len(data),
                        **{m:v[k][0] for m,v in models.items()}))
        print('summary ratio',total('summary/stop/stop')[3]/total(picks[0])[3],
              'saving vs fixed',1-total(picks[0])[3]/total('top3/pull/pull')[3])
        print('matched grade categories vs fixed',sum(engine.actual(r['atoms'],picks[0])[:3]==engine.actual(r['atoms'],'top3/pull/pull')[:3] for r in data))
        print('hybrid rho',rho([v[0] for v in hybrid.values()],[total(k)[0] for k in hybrid]))
    export('policy_review.csv',result)
    print('PASS')
if __name__=='__main__':run()
