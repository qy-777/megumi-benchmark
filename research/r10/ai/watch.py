import json,time,datetime,sys,os
from pathlib import Path
import numpy as np
root=Path.cwd()
def status(totals,counts,states):
    folder=root/'status'
    folder.mkdir(parents=True,exist_ok=True)
    tasks=[]
    fleet=folder/'fleet.json'
    eta=next((t.get('eta_s') for t in json.loads(fleet.read_text())['tasks'] if t['id']==92),None) if fleet.exists() else None
    for j,(n,d,s) in enumerate(zip(totals,counts,states)):
        tasks.append(dict(id=31+j,state=s,done=d,total=n,elapsed_s=int(time.time()-start),eta_s=eta if j<2 and d<n else None,failed=0,retries=0))
    p=folder/'ai.tmp'
    p.write_text(json.dumps(dict(updated=datetime.datetime.now().astimezone().isoformat(),tasks=tasks)))
    p.replace(folder/'ai.json')
def read(p):
    data=json.loads(p.read_text())
    assert data['id']==int(p.stem) and data['n']==8388608
    x=np.array(data['rows'][1:])
    assert x.shape==(256,32) and (x[:,18:22].sum(1)==8388608).all()
    assert (x[:,9]>=x[:,4:9].max(1)).all()
    assert (x[::32,12]==x[::32,23]).all()
    if p.stem=='0':
        assert data['rows'][0]==json.load(open('.megumi_runs/first.json'))['rows'][0]
    return x
if __name__=='__main__':
    from audit import read
    start=time.time()
    n=int(sys.argv[1])
    seen=set()
    while True:
        for p in (root/'results/network4').glob('*.json'):
            if p.stem.isdecimal() and p not in seen:
                read(p)
                seen.add(p)
        d=len(seen)
        f=int((root/'transfer/lock.json').exists())
        g=int((root/'transfer/scored.json').exists())
        status([n,n,1,1],[d,d,f,g],['running' if d<n else 'passed']*2+['passed' if v else 'pending' for v in (f,g)])
        if d>=n and g or len(sys.argv)==2:break
        time.sleep(15)





