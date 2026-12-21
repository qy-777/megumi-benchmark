"""Matched channel twins. Only public X and query observations enter deployment decisions."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import sys,json,hashlib,math,itertools
from pathlib import Path
import numpy as np
from scipy.special import comb
from sklearn.ensemble import ExtraTreesRegressor

here=Path(__file__).parent
root=Path(os.environ.get('BLIND_DIR','results/blind2'))
STATES=np.arange(24)
first=STATES//8
second=(first+1+STATES//4%2)%3
order=np.stack((first,second,3-first-second),axis=1)
def read(path):
    d=json.loads(path.read_text())
    rows=np.asarray(d['rows'],dtype=np.int64)
    assert d['id']==int(path.stem) and rows.shape==(256,217) and d['n']==262144
    assert np.array_equal(rows[:,0],np.arange(len(rows))%4)
    y=rows[:,15:].reshape(len(rows),101,2)[:,d['map']].reshape(len(rows),24,5,5,2)
    assert (y[:,:,0,0]==y[:,:1,0,0]).all()
    assert (y[:,:,2,1]==y[:,:,1,1]).all()
    if d['id']==0 and Path('.megumi_runs/refblind.json').exists():
        ref=json.loads(Path('.megumi_runs/refblind.json').read_text())
        assert d['rows'][0]==ref['rows'][0] and d['map']==ref['map']
    return rows[:,:15],y/(d['n']*500)
def probs(x,active):
    p=x[:,5:8][:,order]/1024.
    if active:
        p[:,:,0]=np.clip(p[:,:,0]+x[:,8:9]/1024*(2*(STATES%2)-1),0,1)
    copy=x[:,9:11][:,STATES//2%2]/1024.
    e=(1-np.prod(1-2*p,axis=-1))/2
    disagreement=(1-copy)*2*e*(1-e)
    adjudicated=copy*e+(1-copy)*e**2+disagreement*x[:,13:14]/1024.
    routes=np.stack([e,*[(1-np.prod(1-2*np.delete(p,i,axis=2),axis=-1))/2 for i in range(3)],adjudicated],-1)
    return p,disagreement,routes

def count(p,n):
    j=np.arange(n+1)
    return comb(n,j)*p[...,None]**j*(1-p[...,None])**(n-j)
def product(p,n):
    law=1.
    for v in p.transpose(2,0,1):
        m=count(v,n)
        law=m if np.isscalar(law) else (law[...,None]*m[:,:,None,:]).reshape(len(p),24,-1)
    return law
def laws(x):
    r=[]
    for active in [False,True]:
        p,d,e=probs(x,active)
        r.append([count(e[:,:,0],8),product(p,2),None,count(d,4),product(e[:,:,1:],1)])
    r[0][2]=r[1][2]=r[1][1]
    for seq in r:
        for v in seq:np.testing.assert_allclose(v.sum(-1),1,atol=1e-12)
    np.testing.assert_allclose(np.ptp(r[0][0],axis=1),0,atol=1e-12)
    return r

def design(x):
    """Structural features for a training-only action-value regression."""
    n=len(x)
    features=[]
    for active in (0,1):
        _,d,r=probs(x,active)
        e=r[...,0]
        for action in range(5):
            err=r[...,action]
            review=d if action==4 else np.zeros_like(d)
            fail=(x[:,11:12]+230*x[:,12:13]/1024)/1024
            inherited=np.zeros_like(err)
            alerts=np.zeros_like(err)
            quality=0
            for layer in range(7):
                bad=fail+(1-fail)*inherited
                flag=bad*(1-err)+(1-bad)*err
                error=bad*err+((bad-inherited)*(1-err)+(1-bad)*err)*55/1024+inherited*(1-err)*145/1024
                valid=layer<x[:,2:3]
                quality+=np.where(valid,1-error,0)
                alerts+=np.where(valid,flag,0)
                final=error if layer==0 else np.where(valid,error,final)
                degree=np.choose(x[:,0:1],[1.,2.-1/x[:,1:2],2.,3.-2/x[:,1:2]])
                inherited=1-(1-error)**degree
            depth=x[:,2:3]
            cost=3+int(action!=0)+review+2*alerts/depth
            proxy=.35*quality/depth+.65*(1-final)
            feat=[proxy,cost,err,review]
            for charged in (0,8,16):
                nodes=x[:,1:2]*depth*x[:,3:4]
                cash=np.floor(nodes*x[:,4:5]/10)-charged
                fraction=np.minimum(1,cash/(nodes*cost))
                estimate=proxy*fraction-.025*(fraction*cost+charged/nodes)
                feat.extend([fraction,estimate])
            features.append(np.stack(np.broadcast_arrays(*feat),axis=-1))
    return np.stack(features,2)
def structure(x):
    f=design(x)
    parts=[]
    for m in range(5):
        i=5 if m in (2,4) else 0
        exposure=0 if not m else 1 if m<=2 else 2
        parts.append(f[:,:,i:i+5,5+exposure*2])
    return np.stack(parts,2)

def regression(x):
    f=design(x)
    add=np.broadcast_to(x[:,None,None,[1,2,3,4,11,12,13]],f.shape[:-1]+(7,))
    return np.concatenate((f,add),-1).reshape(-1,17)
def target(y):
    # One synthetic target row for each (response regime, action).
    return np.concatenate([y[:,:,[0,1,3]].transpose(0,1,3,2),
                           y[:,:,[0,2,4]].transpose(0,1,3,2)],axis=2).reshape(-1,3)
def correct(x,model):
    f=regression(x)
    r=model.predict(f).reshape(len(x),24,10,3)
    # Respect no-charge regime. The other five charge/activation combinations are invalid.
    return np.stack((r[:,:,:5,0],r[:,:,:5,1],r[:,:,5:,1],r[:,:,:5,2],r[:,:,5:,2]),axis=2)
def fit(x,y):
    f=regression(x)
    t=target(y-structure(x))
    # A named, zero-cost intervention is not available. Ignore its dummy target at inference.
    return ExtraTreesRegressor(n_estimators=32,min_samples_leaf=24,random_state=514,n_jobs=1).fit(f,t)

def maxpred(scores):
    """Each column is [forecast value, evaluation value, hit probability, ...]."""
    choice=scores[...,0].argmax(-1)
    return np.take_along_axis(scores,choice[...,None,None],axis=-2).squeeze(-2)
def weighted(law,table):
    # law [families, states, observations], table [families, states, actions, metrics]
    return (law.transpose(0,2,1)@table.reshape(len(table),24,-1)).reshape(len(table),-1,*table.shape[2:])
def stage(x,yhat,halves):
    """Exact marginalization of finite query histories. Outcome labels only score choices."""
    y=halves.mean(-1)
    ll=laws(x)
    n=len(x)
    # World-conditional action accuracy, including ties.
    hit=y>=y.max(axis=-1,keepdims=True)-1e-12
    delta=halves[...,0]-halves[...,1]
    paid=np.broadcast_to(np.array([0,1,1,2,2])[None,None,:,None],y.shape)
    active=np.broadcast_to(np.array([0,0,1,0,1])[None,None,:,None],y.shape)
    table=np.stack((yhat,y,hit,y.max(axis=-1,keepdims=True)-y,delta,paid,active),-1)/24
    decisions={}
    fixed=[]
    no=maxpred(table[:,:,0].sum(1))
    decisions['none']=no
    fixed.append(no)
    rootchoices=[no]
    one=[no]
    private=[no]
    restricted=[no]
    for j,law in enumerate(ll[0]):
        m=2 if j==2 else 1
        marginal=weighted(law,table[:,:,m])
        selected=maxpred(marginal)
        tag=['terminal','trace','named','duplicate','trial'][j]
        decisions[tag]=selected.sum(1)
        mandatory=table[:,:,m,1:,:].copy()
        mandatory[...,2]=(y[:,:,m,1:]>=y[:,:,m,1:].max(-1,keepdims=True)-1e-12)/24
        mandatory[...,3]=(y[:,:,m,1:].max(-1,keepdims=True)-y[:,:,m,1:])/24
        decisions[tag+'_required']=maxpred(weighted(law,mandatory)).sum(1)
        fixed.append(decisions[tag]);one.append(decisions[tag])
        if j==4:
            # One independent binary test of each intervention, default direct on four misses.
            trials=np.array(list(itertools.product([0,1],repeat=4)))
            choose=np.where(trials.min(1)==1,0,1+trials.argmin(1))
            decisions['frequency']=marginal[:,np.arange(16),choose].sum(1)
        continuations=[selected]
        for k,nextlaw in enumerate(ll[int(j==2)]):
            mode=4 if j==2 or k==2 else 3
            pair=(law[:,:,:,None]*nextlaw[:,:,None,:]).reshape(n,24,-1)
            best=maxpred(weighted(pair,table[:,:,mode])).reshape(n,law.shape[-1],nextlaw.shape[-1],-1)
            follow=best.sum(2)
            continuations.append(follow)
            fixed.append(follow.sum(1))
            if k==j:decisions[tag+'2']=fixed[-1]
        rootchoices.append(maxpred(np.stack(continuations,-2)).sum(1))
        if j!=2:
            private.append(maxpred(np.stack([v for idx,v in enumerate(continuations) if idx!=3],-2)).sum(1))
        if j in (0,4):
            restricted.append(maxpred(np.stack([continuations[idx] for idx in [0,1,5]],-2)).sum(1))
    decisions['single']=maxpred(np.stack(one,-2))
    decisions['fixed']=maxpred(np.stack(fixed,-2))
    decisions['adaptive']=maxpred(np.stack(rootchoices,-2))
    decisions['no_named']=maxpred(np.stack(private,-2))
    decisions['trial_plan']=maxpred(np.stack(restricted,-2))
    decisions['post_blind']=maxpred(table[:,:,2].sum(1))
    assert np.all(decisions['adaptive'][:,0]>=decisions['fixed'][:,0]-1e-11)
    # Hindsight menu bound, never used as a deployable choice.
    best=y.max(axis=(2,3)).mean(1)
    contrast=halves.max(axis=(2,3)).mean(1)
    bestmode=y.max(-1).argmax(-1)
    decisions['upper']=np.column_stack((best,best,np.ones(n),np.zeros(n),contrast[:,0]-contrast[:,1],
        np.array([0,1,1,2,2])[bestmode].mean(1),np.array([0,0,1,0,1])[bestmode].mean(1)))
    return decisions



def dataset(n):
    pieces=[read(root/f'{i}.json') for i in range(n)]
    return tuple(np.concatenate(a) for a in zip(*pieces))
def digest(a):
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()
def build():
    x,z=dataset(4)
    train=x[:,0]<2
    valid=x[:,0]==2
    model=fit(x[train],z[train].mean(-1))
    base=structure(x[valid])
    resid=correct(x[valid],model)
    scores=[]
    for factor in [0.,.5,1.]:
        a=stage(x[valid],base+factor*resid,z[valid])
        scores.append(float(a['adaptive'][:,1].mean()))
    chosen=[0.,.5,1.][int(np.argmax(scores))]
    xx=x[x[:,0]==3]
    pred=structure(xx)+chosen*correct(xx,model)
    return model,dict(families=int(train.sum()),valid=scores,blend=chosen,first_prediction=digest(pred),
        tests=[['adaptive','fixed'],['trace','terminal'],['named','trace'],['named','post_blind'],
               ['post_blind','terminal'],['adaptive','single'],['adaptive','trial_plan'],['adaptive','no_named'],
               ['adaptive','none'],['trace','trial'],['trial','frequency'],['trial','terminal'],
               ['duplicate','terminal'],['terminal','none'],['trace_required','terminal_required'],
               ['trace_required','trial_required'],['named_required','trace_required']])
def freeze():
    model,record=build()
    (here/'twins-lock.json').write_text(json.dumps(record,indent=2))
    print(record)
def metrics(arr):
    n=len(arr)
    return dict(mean=arr.mean(0).tolist(),half95=(arr.std(0,ddof=1)*1.96/math.sqrt(n)).tolist(),
                mcse=float(np.sqrt(np.square(arr[:,4]).sum())/(2*n)))
def summary(vals,record):
    methods={k:metrics(v) for k,v in vals.items()}
    diffs={a+'-'+b:metrics(vals[a]-vals[b]) for a,b in record['tests']}
    return dict(n=len(vals['adaptive']),methods=methods,paired=diffs)
def collect(total):
    import time
    model,record=build()
    assert record==json.loads((here/'twins-lock.json').read_text())
    pins=[]
    checks=[]
    values={}
    for i in range(total):
        path=root/f'{i}.json'
        while not path.exists():time.sleep(20)
        checks.append(hashlib.sha256(path.read_bytes()).hexdigest())
        x,z=read(path)
        hidden=x[:,0]==3
        xx=x[hidden]
        pred=structure(xx)+record['blend']*correct(xx,model)
        pins.append(digest(pred))
        res=stage(xx,pred,z[hidden])
        for k,v in res.items():values.setdefault(k,[]).append(v)
        if (i+1)%10==0:print(i+1,flush=True)
    values={k:np.concatenate(v) for k,v in values.items()}

    np.savez_compressed(here/'twins-results.npz',checks=checks,pins=pins,**values)
    (here/'twins-summary.json').write_text(json.dumps(summary(values,record),indent=2))
if __name__=='__main__':
    if sys.argv[1]=='fit':freeze()
    else:collect(int(sys.argv[1]))



