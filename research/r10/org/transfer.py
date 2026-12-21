"""Matched one-job interventions after public, scored calibration jobs."""
import numpy as np
from pathlib import Path
import sys

def sample(domain, split, n=4096):
    seed=1000000*domain+split*100000
    r=np.random.default_rng(seed)
    def param(a=0,b=1):
        return r.uniform(a,b,(n,1))
    def u():
        return r.random((n,33))
    graph=r.integers(0,2,(n,1)) if split<2 else np.full((n,1),2)
    cash=r.integers(0,5,(n,1))
    time=param()
    truth=u()<.5
    expertise=param(.52,.95)
    duplication=param()
    quality=param(.55,.92)
    shock=(domain==6)*(time<.38)
    common=u()
    first=truth^(common>expertise)
    # Expression, route, decoding. Corruption can cancel upstream errors.
    express=first^((u()<param(0,.2))|((domain==5)&~first&(u()<param())))
    wire=express^(u()<param(0,.2)+.18*shock)
    final=wire^(u()<param(0,.15))
    alt=truth^(np.where(u()<duplication,common,u())>quality)
    if domain==1:
        final=np.where((graph==0)&(u()<.4),first,final)
    if domain==2:
        final=final&alt
    if split==2:
        final=np.where(u()<.3,alt,final)
    verified=first^(u()<param(0,.08))
    def rate(a):
        return a[:,:-1].mean(1)
    X=np.column_stack([rate(first==truth),rate(final==truth),rate(first!=final),
                       rate(verified==truth),cash/4,time])
    outcomes=[]
    for action,(bit,cost) in enumerate(zip((final,verified,alt,
                      (verified.astype(int)+alt+final>=2)),(0,1,1,2))):
        can=cash[:,0]>=cost
        result=np.where(can,bit[:,-1],final[:,-1])
        outcomes.append(np.where(result==truth[:,-1],1.,-.5)-.06*cost*can)
    return dict(X=X,Y=np.column_stack(outcomes),seed=np.arange(n)+seed,
        topology=graph.ravel(),split=np.repeat(('train','valid','hidden')[split],n))

if __name__=='__main__':
    out=Path(sys.argv[1])
    out.mkdir(exist_ok=True,parents=True)
    for d in [1,2,5,6]:
        parts=[sample(d,i) for i in range(3)]
        np.savez_compressed(out/f'org{d}.npz',**{k:np.concatenate([p[k] for p in parts]) for k in parts[0]})
