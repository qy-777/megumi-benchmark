"""Two-step Bayesian diagnosis on exchangeable three-stage channels."""
import itertools,math,json
from pathlib import Path
import numpy as np
from scipy.stats import binom

# Emitter, relay, decoder. Permutations are endpoint-equivalent before probes.
def solve(low,high,react,horizon,mask=7,probe_cost=8):
    hidden=np.array(list(itertools.permutations([high,low,low/2])))
    prior=np.full(6,1/6)
    def rates(active):
        p=hidden.copy()
        if active:
            p[:,0]=np.clip(p[:,0]-react,0,1)
        return p
    def end(p):
        return (1+(1-2*p).prod(-1))/2
    def utility(active):
        p=rates(active)
        # Fixed four-unit route includes baseline + one stage of repair.
        return np.column_stack([end(p)]+[end(p*np.delete(np.eye(3),i,0).sum(0))-.03 for i in range(3)])
    def channels(active):
        p=rates(active)
        # Same-worker trace of expression, relay or decode, plus full-path control.
        vals=[*p.T,1-end(p)]
        for j,q in enumerate(vals):
            if j<3 and not mask>>j&1:continue
            obs=binom.pmf(np.arange(5)[:,None],4,q)
            yield j,np.vstack([np.full(6,125/1024),obs*(899/1024)])
    U0=utility(False)
    U1=utility(True)
    np.testing.assert_allclose(U0[:,0],U0[0,0],atol=1e-14)
    no=float((prior@U0).max())
    # A probe occupies eight budget units. Convert using the network tariff
    # of .18 per six units per job averaged over all future jobs.
    cost=.03*probe_cost/horizon
    def stop(q):
        return (q@U1).max(-1)
    choices=[]
    for first,law in channels(True):
        posterior=law*prior
        prob=posterior.sum(1)
        np.testing.assert_allclose(prob.sum(),1)
        immediate=stop(posterior)
        follow=[immediate]
        for _,second in channels(True):
            joint=posterior[:,None,:]*second
            follow.append(stop(joint).sum(1)-cost*prob)
        cont=np.max(follow,axis=0)
        choices.append((first,float(immediate.sum()-cost),float(cont.sum()-cost),
                        float(prob[cont>immediate+1e-13].sum())))
    ix=int(np.argmax([c[2] for c in choices]))
    j,once,twice,reuse=choices[ix]
    greedy=max(choices,key=lambda t:t[1])
    oracle=max(prior@U0.max(1),prior@U1.max(1)-cost)
    opt=max(no,twice)
    assert oracle+1e-12>=opt>=no
    return dict(low=low,high=high,react=react,horizon=horizon,mask=mask,
                passive=no,one=max(no,greedy[1]),adaptive=opt,oracle=oracle,
                first=j if twice>no else -1,follow=reuse if twice>no else 0,
                random_one=np.mean([c[1] for c in choices]),control=choices[-1][1],
                forced_gain=twice-no,greedy_first=greedy[0])

def main(out=None):
    panel=[]
    for low,high,r in itertools.product((.03,.09,.14),(.19,.33,.48),(-.25,0,.25)):
        for h in (4,8,16,32,64,128):
            row=solve(low,high,r,h)
            row['minimal_masks']=[]
            for size in range(4):
                matches=[m for m in range(8) if m.bit_count()==size and
                         solve(low,high,r,h,m)['adaptive']>=row['adaptive']-1e-12]
                if matches:
                    row['minimal_masks']=matches
                    break
            panel.append(row)
    out=out or Path(__file__).with_name('diagnosis.json')
    out.write_text(json.dumps(panel,indent=2))
    print(len(panel),sum(d['first']>=0 for d in panel),
          sum(d['adaptive']>d['one']+1e-10 for d in panel),
          max(d['adaptive']-d['one'] for d in panel))
if __name__=='__main__':main()

