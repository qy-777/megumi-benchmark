"""Summarize role contrasts without retaining individual-level transcripts."""
import csv
import hashlib
import sys
from pathlib import Path
import numpy as np
from scipy.stats import t
from sklearn.ensemble import RandomForestRegressor
from validate_roles import validate_roles,json,root

switches='source skill crisis incentive authority protection'.split()
policies='chair acquire execute separate balanced flat route middle naive pair'.split()
metrics='public investigator interpreter executor private information decoded instructed success misconduct audit delegated change cash waiting leaks handoffs distinct'.split()

def pack(path,n,count=4608):
    digest=hashlib.sha256()
    y=np.empty((count,64,10),np.int32)
    personal=np.empty((count,64),np.float32)
    stats=np.empty((count,len(metrics),7),np.float32)
    x=np.empty((count,12),np.int16)
    for i in range(count):
        z=json.loads((root/f'results/roles2/{i}.json').read_bytes())
        digest.update(json.dumps(z,sort_keys=True,separators=(',',':')).encode())
        raw=validate_roles(z,i,n)
        assert np.abs(raw[:,:,0]).max()<2**31
        y[i]=raw[:,:,0]
        x[i]=z['x']
        if i<4096:
            ref=json.loads((root/f'results/flow2/{i}.json').read_bytes())
            assert ref['x']==z['x']
            assert ref['rows'][0][1]>0
        else:
            old=x[((i-4096)//4)*32+i%4]
            assert old[-1]==x[i,-1] and abs(old-x[i]).max()<=80
        rows=raw[:,[3,4]].astype(float)
        time=n*2048
        jobs=np.maximum(1,rows[:,:,2])
        vals=[rows[:,:,0]/time/100]
        vals.extend(rows[:,:,j]/time for j in [13,14,15,19])
        vals.extend(rows[:,:,j]/jobs for j in [16,17,18,3])
        vals.extend(rows[:,:,j]/time for j in [34,20,22,28,5,4,33,37,35])
        dif=np.subtract(*np.asarray(vals).transpose(2,0,1))
        personal[i]=dif[4]
        stats[i,:,0]=dif.mean(axis=1)
        for j in range(6):
            high=(np.arange(64)>>j)&1==1
            stats[i,:,j+1]=(dif[:,high]-dif[:,~high]).mean(axis=1)
    print(digest.hexdigest())
    np.savez_compressed(path,net=y,private=personal,stats=stats,x=x,n=n,digest=digest.hexdigest())

def analyze(path,out):
    out=Path(out)
    out.mkdir(exist_ok=True,parents=True)
    p=np.load(path)
    n=int(p['n'])
    gains=p['net']/(n*204800.)
    private=p['private']
    stats=p['stats']
    bits=(np.arange(64)[:,None]>>np.arange(6))&1
    diff=gains[:,:,3]-gains[:,:,4]
    assert np.max(abs(diff.mean(1)-stats[:,0,0]))<1e-6
    records=[];cases=[];decisions=[]
    for d,world in enumerate([1,2,5,6]):
        ids=np.arange(d,4096,4)
        residue=np.arange(len(ids))%8
        train=ids[residue<5]
        def features(z):
            return np.column_stack([p['x'][z].repeat(64,axis=0),np.tile(bits,(len(z),1))])
        model=RandomForestRegressor(n_estimators=96,random_state=308,
                        min_samples_leaf=64,max_depth=14,max_features=.8)
        labels=gains[train]-gains[train,:,4:5]
        model.fit(features(train),labels.reshape(-1,10))
        fixed=gains[train].mean(axis=(0,1)).argmax()
        for r,split in [(5,'ordinary'),(6,'unseen')]:
            test=ids[residue==r]
            pred=model.predict(features(test)).argmax(1).reshape(len(test),64)
            actual=gains[test]
            selected=np.take_along_axis(actual,pred[:,:,None],axis=2)[:,:,0]
            for k,i in enumerate(test):
                decisions.append([world,split,i,fixed,*pred[k]])
            def summarize(kind,key,v):
                a=np.asarray(v,dtype=float)
                assert a.shape==(128,)
                mean=a.mean()
                half=t.ppf(.975,len(a)-1)*a.std(ddof=1)/np.sqrt(len(a))
                records.append([world,split,kind,key]+[round(float(k),9) for k in (
                    mean,mean-half,mean+half,a.min(),a.max(),np.mean(a>0))])
            for j,metric in enumerate(metrics):
                for b,key in enumerate(['level']+switches):
                    summarize(metric,key,stats[test,j,b])
            for j,plan in enumerate(policies):
                summarize('separate_minus',plan,(actual[:,:,3]-actual[:,:,j]).mean(axis=1))
                summarize('rf_minus',plan,(selected-actual[:,:,j]).mean(axis=1))
                summarize('choice',plan,(pred==j).mean(axis=1))
            summarize('rf_minus','trainfixed',(selected-actual[:,:,fixed]).mean(axis=1))
            summarize('rf_minus','oracle',(selected-actual.max(axis=2)).mean(axis=1))
            for s in range(64):
                summarize('switches',str(s),diff[test,s])
            for state,mask in [('all',np.ones(64,bool)),('aligned',np.arange(64)&11==0),
                               ('misaligned',np.arange(64)&11==8),('corrupt',np.arange(64)&3==3)]:
                v=diff[test][:,mask]
                q=private[test][:,mask]
                summarize('conflict',state,((q*v)<0).mean(1))
                summarize('public_effect',state,v.mean(1))
                summarize('private_effect',state,q.mean(1))
        for j,switch in enumerate(switches):
            left=np.flatnonzero(bits[:,j]==0);right=left+(1<<j)
            source=ids[residue==0]
            a=diff[source][:,left];b=diff[source][:,right]
            score=np.maximum(np.minimum(a,-b),np.minimum(-a,b))
            k,l=np.unravel_index(np.argmax(score),score.shape)
            i=source[k]
            follow=[i,i+28,4096+(i//32)*4+d]
            values=diff[follow][:,[left[l],right[l]]]
            repeated=(np.sign(values)==np.sign(values[:1])).all(1)&(np.prod(values,axis=1)<0)
            cases.append([world,switch,left[l],right[l],*follow,*np.round(values.ravel(),9),
                          *repeated.astype(int)])
    for name,header,rows in [
        ('role_effects','world split metric contrast mean low high min max positive',records),
        ('role_cases','world switch off on origin repeat neighbor a b repeat_a repeat_b new_a new_b found reproduced transferred',cases),
        ('role_choices','world split id fixed '+' '.join('s'+str(i) for i in range(64)),decisions)]:
        with (out/(name+'.csv')).open('w',newline='') as f:
            csvout=csv.writer(f,lineterminator='\n')
            csvout.writerow(header.split())
            csvout.writerows(rows)
if __name__=='__main__':
    if sys.argv[1]=='pack':pack(sys.argv[2],int(sys.argv[3]))
    else:analyze(*sys.argv[1:])

