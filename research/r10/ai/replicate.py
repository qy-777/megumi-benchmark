"""Stream independent replication worlds. Store raw-input SHA256 and block sums."""
from pathlib import Path
from time import sleep
import hashlib,sys,json
import numpy as np
from discover import source,out,read,labels,menu

def stats(a,tests):
    # Exact integer sums and squared sums by shard. Never square an int32.
    x=a[:,[1,2,3,4,13,14,15,16]]
    y=a[:,18:45].astype(np.int64)
    d=a[:,45:56].astype(np.int64)
    pairs=[(25,24),(4,25),(4,26),(20,21),(22,23),(13,8),(13,11),(9,10)]
    cols={f'policy{i}':v for i,v in enumerate(y.T)}
    cols.update({f'process{i}':v for i,v in enumerate(d.T)})
    cols.update({f'{i}-{j}':y[:,i]-y[:,j] for i,j in pairs})
    cols['opportunity']=y[:,menu].max(1)-y[:,4]
    for i,t in enumerate(tests):
        j=labels.index(t['feature'])
        mask=x[:,j]<=t['threshold']
        diff=y[:,t['left']]-y[:,t['right']]
        cols[f'test{i}L']=diff[mask]
        cols[f'test{i}R']=diff[~mask]
    return list(cols),np.array([[len(v),v.sum(),v@v] for v in cols.values()],np.int64)

def summarize(blocks,names):
    # Convert before pooling squares; individual 128-world block bounds fit int64.
    n,total,square=blocks.astype(float).sum(0).T
    mean=total/n
    sem=np.sqrt(np.maximum(0,square-total*mean)/((n-1)*n))
    scale=np.array([16384 if s.startswith('process') else 16384000 for s in names])
    return {k:[int(m),u,v] for k,m,u,v in zip(names,n,mean/scale,1.96*sem/scale)}

def collect(stop):
    tests=json.loads((out/'freeze.json').read_text())['tests']
    chunks=[];hashes=[]
    for i in range(32,stop):
        p=source/f'{i}.json'
        while not p.exists():sleep(15)
        a=read(p)
        hashes.append(hashlib.sha256(p.read_bytes()).hexdigest())
        for half in np.split(a[a[:,0]==3],2):
            names,b=stats(half,tests)
            chunks.append(b)
        if (i+1)%100==0:print(i+1,flush=True)
    file=out/'replication.npz'
    np.savez_compressed(file,names=names,blocks=chunks,hashes=hashes)
    with np.load(file) as f:
        r=summarize(f['blocks'],f['names'])
    (out/'replication.json').write_text(json.dumps(r,indent=2))
if __name__=='__main__':
    collect(int(sys.argv[1]))


