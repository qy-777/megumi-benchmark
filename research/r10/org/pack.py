"""Validate integer totals before constructing a compact, reusable parameter panel."""
import hashlib
import json
import numpy as np
from pathlib import Path
import sys
from monitor import check,validate,root

def compact(y,n,size):
    # y is aggregate integer totals across n seats-of-eight.
    t=n*2048
    rates=dict()
    def put(key,v):
        rates[key]=v
    for j,name in enumerate('join exit split merger move'.split()):
        put(name,y[0,6+j]/n)
    for j,name in [(11,'groups'),(12,'largest'),(1,'arrivals'),(2,'served'),
                   (4,'queue'),(5,'spent'),(13,'referrals'),(37,'cashout')]:
        put(name,y[0,j]/t)
    for j,name in [(14,'overrides'),(28,'message_change'),(31,'duplicate')]:
        put(name,y[0,j]/max(1,y[0,13]))
    for arm in [0,2,4,5,8,10,11,12,13,14,15,24,27,28,29]:
        for col,key in [(3,'ok'),(16,'lie'),(17,'check'),(18,'caught'),(33,'deter')]:
            if col==3 and arm in [0,2,4,5,8,10,11]:
                put(key+str(arm),y[arm,col]/max(1,y[arm,2]))
            elif col!=3 and arm in [11,12,13,14,24,28,29]:
                put(key+str(arm),y[arm,col]/t)
    put('blocked',y[5,15]/max(y[5,13],1))
    for arm in [0,15,27]:
        for col,key,den in [(22,'end',n*8),(34,'area',t*6),(35,'present',n),
                            (21,'switch',n),(36,'leader',n)]:
            put(key+str(arm),y[arm,col]/den)
    for arm in [0,17,18,19,25,26]:
        for j,k,span in [(24,'shock',256),(25,'after',256),(26,'late',512)]:
            put(k+str(arm),y[arm,j]/(n*span*100))
        put('backlog'+str(arm),y[arm,4]/t)
    if size>8:
        for j,key in enumerate('deals flow swaps imitation region remotechanges'.split()):
            put(key,y[0,38+j]/n)
        for arm in [0,18,39,40,32]:
            for j,key,span in [(47,'remote_late',512),(48,'remote_crisis',256),
                               (49,'remote_after',256),(45,'remote_queue',2048)]:
                put(key+str(arm),y[arm,j]/((n-n*8//size)*span*(100 if j!=45 else 1)))
        put('remote_invader',y[15,46]/((n-n*8//size)*8))
        put('dense',y[38,22]/(n*8))
        # An isolated local shock cannot affect unexposed units.
        # Remote calm in isolated networks is invariant across local shocks by design.
    b=size//8
    reps=n//b
    delta=(y[:,0]-y[0,0])/reps
    se=np.sqrt(np.maximum(0,y[:,-2]/reps-delta**2)/(reps-1))/(b*204800)
    put('max_se',se.max())
    return rates

def cpu(out,path,count,reference):
    rows=np.loadtxt(path,delimiter=',',dtype=np.int64,max_rows=count*11).reshape(count,11,-1)
    assert np.all(rows[:,:,0]==np.arange(count)[:,None])
    assert np.array_equal(rows[:,0,2],reference)
    y=rows[:,:,3:]
    assert np.all(y[:,:,0]==y[:,:,23:27].sum(axis=2))
    assert np.all(y[:,:,6:11].sum(axis=2)==y[:,:,38:42].sum(axis=2))
    out['cpu_net']=y[:,:,0]/(64*204800)
    out['cpu_counts']=y[:,:,[38,39,40,41,42,43]]/64
    out['cpu_arm']=rows[0,:,1]

def build(count,path,target,only=False):
    output={}
    digest=hashlib.sha256()
    witness=[]
    for slot,size in enumerate([8] if only else [8,32,128,512]):
        metrics=[];nets=[];config=[];isolate=[]
        for i in range(count):
            job=i if not slot else i*3+slot-1
            family='scale' if slot else 'flow2'
            z=json.loads((root/'results'/family/f'{job}.json').read_bytes())
            digest.update(json.dumps(z,sort_keys=True,separators=(',',':')).encode())
            y=(check if slot else validate)(z,job)
            if not slot:witness.append(y[0,-1])
            else:isolate.append(y[32,:38])
            metrics.append(compact(y,z['n'],size))
            nets.append(y[:,0])
            config.append(z['x'])
        if slot:
            assert np.array_equal(config,output['x'])
            if slot>1:assert np.array_equal(isolate,isolated)
            else:isolated=np.array(isolate)
        else:
            output['x']=np.array(config)
            if count%32==0:
                block=output['x'].reshape(-1,8,4,12)
                assert np.array_equal(block[:,0],block[:,7])
        output[f'net{size}']=np.array(nets)
        output[f'keys{size}']=np.array(list(metrics[0]))
        output[f'm{size}']=np.asarray([list(r.values()) for r in metrics],dtype=np.float32)
    cpu(output,path,count,np.array(witness))
    output['digest']=np.array(digest.hexdigest())
    np.savez_compressed(target,**output)
    print('canonical shard SHA256',digest.hexdigest())

if __name__=='__main__':
    build(int(sys.argv[1]),sys.argv[2],sys.argv[3],len(sys.argv)>4)
