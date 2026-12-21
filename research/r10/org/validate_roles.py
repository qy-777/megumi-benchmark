import numpy as np
import json,subprocess,sys
from status import root

def validate_roles(z,i,n,exe=None):
    assert z['id']==i and z['n']==n and z['h']==2048
    rows=np.asarray(z['rows'],np.int64)
    assert rows.shape==(640,40)
    y=rows.reshape(64,10,40)
    assert np.all(y[:,:,1]>=y[:,:,2]) and np.all(y[:,:,2]>=y[:,:,3])
    assert np.all(y[:,:,0]==y[:,:,23:27].sum(2))
    assert np.all(y[:,:,19]==y[:,:,13:16].sum(2))
    assert np.all(y[:,:,5]>=2*y[:,:,2])
    assert np.array_equal(y[np.arange(64)^1,8,0],y[:,8,0])
    assert not y[:,[0,4,6],32].any()
    for bit,col in [(8,34),(16,22),(32,32)]:
        assert not y[np.arange(64)&bit==0,:,col].any()
    assert not y[:,[0,4,6],37].any()
    assert not y[:,[0,4,6],35].any()
    # Crisis cannot change paths before the onset.
    assert np.array_equal(y[::8,:,23],y[4::8,:,23])
    assert np.array_equal(y[np.arange(64)^4,:,23],y[:,:,23])
    # No resource gains in the absence of a shock.
    for f in [0,4]:
        ix=np.arange(64)&4==f
        assert np.all(y[ix,:,1]==y[f,0,1])
    if exe:
        cpu=json.loads(subprocess.check_output([exe,str(i)]))
        assert z['x']==cpu['x']
        assert np.array_equal(np.array(cpu['rows'])[:,-1],rows[:,-1])
    return y

if __name__=='__main__':
    for i in [0,4096]:
        z=json.loads((root/f'results/roles2/{i}.json').read_bytes())
        validate_roles(z,i,z['n'],sys.argv[1])
        print(i,'checked',z['n'])


