"""Offline matched-family replay plus independent belief-normalized recursion."""
import tempfile,zipfile,sys,hashlib,json
from pathlib import Path
import twins as tw
import numpy as np

def archive():
    with zipfile.ZipFile(tw.here/'blind-panel.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
        for i in range(4):
            p=tw.root/f'{i}.json'
            z.write(p,p.name)

def normalized(x,pred,actual):
    channels=tw.laws(x[None,:])
    def recurse(q,paid,named):
        m=0 if not paid else 2*paid-1+int(named)
        a=q@pred[:,m]
        act=a.argmax()
        best=(a[act],q@actual[:,m,act])
        if paid==2:return best
        for j,law in enumerate(channels[int(named)]):
            val=np.zeros(2)
            for obs in law[0].T:
                joint=obs*q
                prob=joint.sum()
                if prob>0:val+=prob*np.array(recurse(joint/prob,paid+1,named or j==2))
            if val[0]>best[0]+1e-12:best=tuple(val)
        return best
    return recurse(np.full(24,1/24),0,False)

def panel():
    rec=json.loads((tw.here/'twins-lock.json').read_text())
    with tempfile.TemporaryDirectory() as t:
        tw.root=Path(t)
        with zipfile.ZipFile(tw.here/'blind-panel.zip') as z:
            for i in range(4):
                name=f'{i}.json'
                (tw.root/name).write_bytes(z.read(name))
        model,verified=tw.build()
        assert verified==rec
        x,z=tw.dataset(4)
        m=x[:,0]==3
        xx=x[m]
        predicted=tw.structure(xx)+rec['blend']*tw.correct(xx,model)
        assert tw.digest(predicted)==rec['first_prediction']
        s=tw.stage(xx,predicted,z[m])
        # Alter every realized score. The forecast selected by each policy must not move.
        alt=tw.stage(xx,predicted,1-z[m])
        for name in s:
            if name!='upper':np.testing.assert_array_equal(s[name][:,0],alt[name][:,0])
        for k in range(10):
            expected=normalized(xx[k],predicted[k],z[m][k].mean(-1))
            np.testing.assert_allclose(s['adaptive'][k,:2],expected,atol=1e-10)
        print('Verified training lock, 10 independent posterior trees and score-label isolation.')
        return rec,s

def full(rec,s):
    with np.load(tw.here/'twins-results.npz') as panel:
        assert len(panel['checks'])==800
        data={k:panel[k] for k in s}
        assert all(v.shape==(51200,7) for v in data.values())
        for k in s:np.testing.assert_allclose(data[k][:256],s[k],atol=1e-12)
        expected=json.loads((tw.here/'twins-summary.json').read_text())
        assert tw.summary(data,rec)==expected
        print('Verified 800-shard summary.')

if __name__=='__main__':
    if 'save' in sys.argv:archive()
    rec,s=panel()
    if 'full' in sys.argv:full(rec,s)
    else:print({name:np.round(v.mean(0)[:3],5).tolist() for name,v in s.items()})

