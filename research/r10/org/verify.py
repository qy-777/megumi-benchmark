from status import root,status
import json, subprocess,sys,time
import numpy as np
from pathlib import Path

def validate(z,i,exe=None):
    assert i==z['id'] and z['n']==32768 and z['h']==2048
    y=np.array(z['rows'],dtype=np.int64)
    assert y.shape==(32,40),y.shape
    assert np.all(y[:,0]==y[:,23:27].sum(1))
    assert np.all(y[:,1]>=y[:,2]) and np.all(y[:,2]>=y[:,3])
    assert np.all(y[:,3]==y[:,20])
    assert np.all(y[:,5]>=2*y[:,2])
    assert not y[1,6:11].any()
    assert not y[2,14] and not y[23,16]
    assert not y[13,33] and not y[14,33]
    assert y[0,23]==y[18,23]==y[17,23]==y[19,23]
    assert np.all(y[:,1]==y[0,1]) if i%4!=3 else y[0,1]>=y[18,1]
    if exe:
        check=json.loads(subprocess.check_output([exe,str(i)]))
        assert check['x']==z['x']
        assert np.array_equal(np.array(check['rows'])[:,-1],y[:,-1])
    return y

if __name__=='__main__':
    seen=set()
    while True:
        for f in (root/'results/flow2').glob('*.json'):
            if not f.stem.isdigit():continue
            i=int(f.stem)
            if i in seen or i>=4096:continue
            try: z=json.loads(f.read_bytes())
            except json.JSONDecodeError:continue
            validate(z,i,sys.argv[1] if i<8 or i%64<4 else None)
            seen.add(i)
        counts=[sum(i%4==d for i in seen) for d in range(4)]
        print(counts,flush=True)
        status('计算与配对复核' if len(seen)<4096 else '分片验收完成',counts=counts)
        if len(seen)==4096 or len(sys.argv)>2:break
        time.sleep(30)

