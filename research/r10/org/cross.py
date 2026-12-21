"""Deterministic crossed effects over all combinations, no pseudo-replication."""
import csv
from pathlib import Path
import numpy as np
import sys

factors='expression privacy common load specialization recharge temptation wire decode congestion attention'.split()
arms='base blind audit static staticcheck trace notrace empty bonus0 bonus20 principal worker veto invade invstatic dedup expert'.split()
features='net gross lies taskquality checks signed decisive overrides private manager staff bonus styles served backlog'.split()

def extract(path,target,n=2048):
    raw=np.loadtxt(path,dtype=np.int64,delimiter=',',max_rows=n*68).reshape(n,4,17,-1)
    assert np.all(raw[:,:,:,0]==np.arange(n)[:,None,None])
    assert np.all(raw[:,:,:,1]==np.arange(4)[None,:,None])
    assert np.all(raw[:,:,:,2]==[0,12,11,13,14,24,28,34,32,33,35,36,5,15,27,8,10])
    y=raw[:,:,:,3:]
    assert np.array_equal(y[:,:,:,0],y[:,:,:,23:27].sum(-1))
    assert np.all(y[:,:,:,40]==y[:,:,:,41]+y[:,:,:,42])
    assert np.all(y[:,:,:,38]>=y[:,:,:,39])
    assert np.all(y[:,:,10,13]==y[:,:,10,38])
    assert not y[:,:,11,38].any()
    assert not y[:,:,7,18].any()
    assert np.array_equal(y[:,:,:,1],np.repeat(y[:,:,:1,1],17,axis=2))
    t=64*2048
    measures=[y[...,0]/(100*t),(y[...,0]+6*y[...,5])/(100*t),
              y[...,16]/t,y[...,3]/np.maximum(1,y[...,2]),y[...,17]/t,
              y[...,38]/t,y[...,39]/t,y[...,43]/t,y[...,40]/t,y[...,41]/t,
              y[...,42]/t,y[...,44]/t,y[...,22]/512,y[...,2]/t,y[...,4]/t]
    np.savez_compressed(target,y=np.asarray(measures,dtype=np.float32))

def report(path,target):
    vals=np.load(path)['y']
    assert vals.shape==(15,2048,4,17)
    signs=((np.arange(2048)[:,None]>>np.arange(11))&1)*2-1
    with open(target,'w',newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow('world metric comparison factor mean low high interaction_min interaction_max'.split())
        for d,world in enumerate([1,2,5,6]):
            for j,name in enumerate(features):
                a=dict(zip(arms,vals[j,:,d].T.astype(float)))
                effects=dict(base=a['base'],cost=a['empty']-a['blind'],
                    deterrence=a['trace']-a['empty'],
                    correction=a['notrace']-a['empty'],
                    total=a['audit']-a['blind'],
                    strategic_did=(a['audit']-a['blind'])-(a['staticcheck']-a['static']),
                    bonus=a['bonus20']-a['bonus0'],
                    planning=a['principal']-a['worker'],
                    dedup=a['dedup']-a['base'],expert=a['expert']-a['base'],
                    invasion=a['invade']-a['invstatic'])
                for key,v in effects.items():
                    def emit(k,mu,lo,hi,mn,mx):
                        w.writerow([world,name,key,k,*[round(float(z),9) for z in (mu,lo,hi,mn,mx)]])
                    emit('all',v.mean(),v.min(),v.max(),0,0)
                    for h,label in enumerate(factors):
                        lo=v[signs[:,h]<0];hi=v[signs[:,h]>0]
                        delta=hi-lo
                        emit(label,delta.mean(),lo.mean(),hi.mean(),delta.min(),delta.max())

if __name__=='__main__':
    if len(sys.argv)==3:report(*sys.argv[1:])
    else:extract(*sys.argv[1:3],int(sys.argv[3]))
