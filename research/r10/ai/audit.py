import sys,json
from pathlib import Path
import numpy as np

root=Path.cwd()
def read(p):
    d=json.loads(p.read_text())
    assert d['n']==16384 and d['id']==int(p.stem)
    x=np.array(d['rows'],dtype=np.int32)
    assert x.shape==(1024,57)
    assert np.array_equal(x[:,0],np.arange(1024)%4)
    assert (x[:,45:48].sum(1)==x[:,50]).all()
    assert (x[:,56]>=x[:,18:45].max(1)).all()
    assert (x[:,53]<=16384*x[:,1]*x[:,2]*x[:,3]*x[:,4]).all()
    if not d['id']:
        assert d['rows'][0]==json.load(open('.megumi_runs/ref3.json'))['rows'][0]
    return x
if __name__=='__main__':
    x=read(root/'results/network4/0.json')
    x=x[x[:,0]<2]
    y=x[:,18:45]/16384
    print(y.mean(0),np.bincount(y.argmax(1)))
    print((x[:,45:]/16384).mean(0))



