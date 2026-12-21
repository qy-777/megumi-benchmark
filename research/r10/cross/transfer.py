"""Freeze action predictions before holdout scores. Use only shared calibration features."""
from pathlib import Path
import sys,json,hashlib
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.linear_model import Ridge
from sklearn.tree import DecisionTreeRegressor

base=Path(sys.argv[1])
domains=['ai','org1','org2','org5','org6']
def graph():
    a=np.concatenate([json.loads((base.parent/f'results/network4/{i}.json').read_text())['rows']
                      for i in range(32)]) if (base.parent/'results/network4/0.json').exists() else np.load(Path(__file__).parents[1]/'ai/panel.npz')['worlds']
    X=np.column_stack((a[:,13:17]/32,a[:,4]/8,a[:,3]/24))
    np.savez_compressed(base/'ai.npz',X=X,Y=a[:,18:22]/16384000,topology=a[:,0],
        seed=np.arange(len(a)),split=np.array(['train','train','valid','hidden'])[a[:,0]])

def get(d,s):
    with np.load(base/(d+'.npz')) as f:
        mask=f['split']==s
        return f['X'][mask],f['Y'][mask]
def values(y,p):
    return y[np.arange(len(y)),p]
def digest(a):
    return hashlib.sha256(a.tobytes()).hexdigest()

def fit():
    graph()
    records={}
    for d in domains:
        x,y=get(d,'train')
        xv,yv=get(d,'valid')
        fixed=int(y.mean(0).argmax())
        models=[Ridge(1.),DecisionTreeRegressor(max_depth=2,min_samples_leaf=80,random_state=7),
                ExtraTreesRegressor(n_estimators=120,min_samples_leaf=40,random_state=7,n_jobs=1)]
        scores=[yv[:,fixed].mean()]
        for m in models:
            m.fit(x,y)
            scores.append(values(yv,m.predict(xv).argmax(1)).mean())
        winner=int(np.argmax(scores))
        chosen=models[winner-1] if winner else None
        stumps=[]
        for j in range(6):
            for cut in np.unique(x[:,j]) if j<5 else [.25,.5,.75]:
                mask=x[:,j]<=cut
                if min(mask.sum(),(~mask).sum())<100:continue
                l,r=[int(y[b].mean(0).argmax()) for b in (mask,~mask)]
                if l!=r:stumps.append((values(y,np.where(mask,l,r)).mean(),j,float(cut),l,r))
        stump=max(stumps) if stumps else (0,0,.5,fixed,fixed)
        records[d]=dict(fixed=fixed,valid=scores,winner=winner,stump=stump,pins={})
        for target in domains:
            with np.load(base/(target+'.npz')) as f:
                xx=f['X'][f['split']=='hidden']
            _,j,t,l,r=stump
            scores_h=chosen.predict(xx) if chosen else np.tile(y.mean(0),(len(xx),1))
            pred=np.column_stack([scores_h,np.where(xx[:,j]<=t,l,r)])
            records[d]['pins'][target]=digest(pred)
            np.save(base/f'{d}-{target}.npy',pred)
    (base/'lock.json').write_text(json.dumps(records,indent=2))

def ci(delta):
    return [delta.mean(),1.96*delta.std(ddof=1)/len(delta)**.5]

def score():
    records=json.loads((base/'lock.json').read_text())
    rows=[]
    for target in domains:
        x,y=get(target,'hidden')
        fixed=records[target]['fixed']
        for d in domains:
            p=np.load(base/f'{d}-{target}.npy')
            assert digest(p)==records[d]['pins'][target]
            v=values(y,p[:,:4].argmax(1))
            w=values(y,p[:,4].astype(int))
            _,j,t,l,r=records[d]['stump']
            mask=x[:,j]<=t
            sides=[ci((y[:,l]-y[:,r])[b]) if b.sum()>1 else None for b in (mask,~mask)]
            rows.append(dict(source=d,target=target,fixed=fixed,base=y[:,fixed].mean(),
                utility=v.mean(),delta=ci(v-y[:,fixed]),upper=y.max(1).mean(),
                split_delta=ci(w-y[:,fixed]),left_right=sides,
                rmse=np.mean((p[:,:4]-y)**2)**.5))
    (base/'scored.json').write_text(json.dumps(rows,indent=2))

if __name__=='__main__':
    {'fit':fit,'score':score}[sys.argv[2]]()


