"""Offline evidence replay. Writes to a temporary directory only."""
from pathlib import Path
import tempfile,json,sys,subprocess,shutil
import numpy as np
import discover
import replicate
import shadow

here=Path(__file__).resolve().parent
def compare(a,b):
    if isinstance(a,dict):
        assert a.keys()==b.keys()
        for k in a:compare(a[k],b[k])
    elif isinstance(a,list):
        assert len(a)==len(b)
        for x,y in zip(a,b):compare(x,y)
    elif isinstance(a,float):np.testing.assert_allclose(a,b,rtol=1e-12,atol=1e-13)
    else:assert a==b,(a,b)
def load(f):return json.loads(f.read_text())

def main():
    with tempfile.TemporaryDirectory() as work:
        work=Path(work)
        discover.root=work
        discover.source=work/'results'
        discover.out=work
        base=work/'transfer'
        base.mkdir()
        discover.fit()
        discover.score()
        for k in ['freeze.json','score.json']:
            compare(load(work/k),load(here/k))
        cross=here.parent/'cross'
        if len(sys.argv)>1:
            for p in Path(sys.argv[1]).glob('org*.npz'):shutil.copy2(p,base)
        else:
            subprocess.run([sys.executable,str(here.parent/'org/transfer.py'),str(base)],check=True)
        for arg in ['fit','score']:
            subprocess.run([sys.executable,str(cross/'transfer.py'),str(base),arg],check=True)
        for k in ['lock.json','scored.json']:
            compare(load(base/k),load(cross/k))
        shadow.check()
        if not (here/'replication.npz').exists():
            print('Frozen panel and transfer scores verified. Independent replication unavailable.')
            return
        with np.load(here/'replication.npz') as f:
            assert len(f['hashes'])==8500-32
            assert f['blocks'].shape[0]==2*len(f['hashes'])
            compare(replicate.summarize(f['blocks'],f['names']),load(here/'replication.json'))
    print('All archived world statistics and transfer locks reproduced.')
if __name__=='__main__':main()


