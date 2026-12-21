"""Learn on fresh-world sample. Stream held-out scores and archive sufficient statistics."""
import json,sys,hashlib
from pathlib import Path
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.tree import DecisionTreeRegressor
from sklearn.linear_model import Ridge
from audit import read,root

out=Path(__file__).parent
source=root/'results/network4'
labels='width depth life capacity first final disagree verified'.split()
# Exclude counterfactual mechanisms, free solo and alternate pressure functions.
menu=[*range(14),*range(18,24)]
def xy(a):
    return a[:,[1,2,3,4,13,14,15,16]],a[:,18:45]/16384000.
def groups():
    if not (source/'0.json').exists():
        yield np.load(Path(__file__).with_name('panel.npz'))['worlds']
        return
    for i in range(32):
        yield read(source/f'{i}.json')
def va(y,p):
    return y[np.arange(len(y)),p]
def hash_array(x):
    return hashlib.sha256(x.tobytes()).hexdigest()
def fit():
    arr=np.concatenate(list(groups()))
    x,y=xy(arr[arr[:,0]<2])
    xv,yv=xy(arr[arr[:,0]==2])
    xx=xy(arr[arr[:,0]==3])[0]
    fixed=int(menu[y[:,menu].mean(0).argmax()])
    models=[Ridge(alpha=1),DecisionTreeRegressor(max_depth=3,min_samples_leaf=80,random_state=9),
        ExtraTreesRegressor(n_estimators=80,min_samples_leaf=64,random_state=9,n_jobs=1)]
    def actions(m,features):
        return np.array(menu)[m.predict(features).argmax(1)]
    scores=[yv[:,fixed].mean()]
    for m in models:
        m.fit(x,y[:,menu])
        scores.append(va(yv,actions(m,xv)).mean())
    win=int(np.argmax(scores))
    pred=models[win-1].predict(xx) if win else np.tile(y[:,menu].mean(0),(len(xx),1))
    # Automatically search for the best threshold and its signed conditional effect.
    tests=[]
    pairs=[(4,1),(4,3),(1,3),(13,8),(13,11),(20,21),(9,10),(20,22),(13,14),(13,15),(13,16),(13,17)]
    for left,right in pairs:
        diff=y[:,left]-y[:,right]
        candidates=[]
        for j in range(x.shape[1]):
            for t in np.unique(x[:,j]):
                m=x[:,j]<=t
                if min(m.sum(),(~m).sum())<len(x)//10:continue
                a,b=diff[m].mean(),diff[~m].mean()
                candidates.append((min(abs(a),abs(b))*(1 if a*b<0 else -1),j,int(t),a,b))
        margin,j,t,a,b=max(candidates)
        tests.append(dict(left=left,right=right,feature=labels[j],threshold=t,train=[a,b],reversal=bool(margin>0)))
    record=dict(menu=menu,fixed=fixed,validation=scores,winner=win,tests=tests,prediction=hash_array(pred))
    (out/'freeze.json').write_text(json.dumps(record,indent=2))
    np.save(root/'transfer/network.npy',pred)

def ci(v):
    return [float(v.mean()),float(v.std(ddof=1)*1.96/len(v)**.5)]

def report(arr,snapshot=True):
    rec=json.loads((out/'freeze.json').read_text())
    x,y=xy(arr)
    if snapshot:
        pred=np.load(root/'transfer/network.npy')
        assert hash_array(pred)==rec['prediction']
        picked=va(y,np.array(menu)[pred.argmax(1)])
    else:
        assert rec['winner']==0
        picked=y[:,rec['fixed']]
    results=dict(count=len(arr),means=y.mean(0).tolist(),adaptation=ci(picked-y[:,rec['fixed']]),
        chosen=ci(picked),opportunity=ci(y[:,menu].max(1)-picked),findings=[],
        diagnostics=(arr[:,45:56].mean(0)/16384).tolist(),
        contrasts={f'{a}-{b}':ci(y[:,a]-y[:,b]) for a,b in [(25,24),(4,25),(4,26),(20,21),(22,23),(13,8),(13,11),(9,10)]})
    for test in rec['tests']:
        m=x[:,labels.index(test['feature'])]<=test['threshold']
        v=y[:,test['left']]-y[:,test['right']]
        sides=[ci(v[z]) for z in (m,~m)]
        success=test['reversal'] and all(s*t>0 and abs(s)>err*1.58 for (s,err),t in zip(sides,test['train']))
        results['findings'].append(dict(test,sides=sides,counts=[int(m.sum()),int((~m).sum())],confirmed=bool(success)))
    return results

def score():
    a=np.concatenate(list(groups()))
    np.savez_compressed(out/'panel.npz',worlds=a)
    (out/'score.json').write_text(json.dumps(report(a[a[:,0]==3]),indent=2))

if __name__=='__main__':
    {'fit':fit,'score':score}[sys.argv[1]]()


