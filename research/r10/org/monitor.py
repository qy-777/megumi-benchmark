from validate_roles import validate_roles
from verify import root, status, json, np, validate, sys, time, subprocess

def check(z,i,exe=None):
    assert z['id']==i and z['n']==65536 and z['h']==2048
    y=np.asarray(z['rows'],dtype=np.int64)
    assert y.shape==(44,52)
    assert not y[32,38:44].any()
    assert not y[33,40] and not y[34,39] and not y[35,41] and not y[36,42]
    assert not (y[:,40]%2).any() and not (y[:,38]%2).any()
    assert y[39,23]==y[0,23]
    assert not y[40,38:44].any()
    assert np.all(y[:,0]==y[:,23:27].sum(1))
    assert np.all(y[:,1]>=y[:,2]) and np.all(y[:,2]>=y[:,3])
    assert np.all(y[:,3]==y[:,20]) and np.all(y[:,5]>=2*y[:,2])
    assert not y[1,6:11].any()
    assert not y[2,14] and not y[23,16]
    assert not y[13,33] and not y[14,33]
    assert y[0,23]==y[18,23]==y[17,23]==y[19,23]
    assert np.all(y[:,1]==y[0,1]) if i//3%4!=3 else y[0,1]>=y[18,1]
    if exe:
        witness=json.loads(subprocess.check_output([exe,str(i)]))
        assert witness['x']==z['x']
        assert np.array_equal(np.array(witness['rows'])[:,-1],y[:,-1])
    return y

if __name__=='__main__':
    seen=set()
    while True:
        for family,limit in [('flow2',4096),('scale',12288),('roles2',4608)]:
            large=family=='scale'
            for f in (root/'results'/family).glob('*.json'):
                if not f.stem.isdigit():continue
                i=int(f.stem)
                if (family,i) in seen or i>=limit:continue
                try: z=json.loads(f.read_bytes())
                except json.JSONDecodeError:continue
                cpu=sys.argv[2] if large and i%768==0 else (
                    sys.argv[1] if not large and (i<8 or i%64<4) else None)
                if family=='roles2':
                    validate_roles(z,i,4096,sys.argv[3] if i%128==0 else None)
                else:
                    (check if large else validate)(z,i,cpu)
                seen.add((family,i))
        counts=[sum((i//3 if family=='scale' else i)%4==d for family,i in seen) for d in range(4)]
        print(counts,flush=True)
        status('计算与配对复核' if len(seen)<20992 else '分片验收完成',20992,counts)
        if len(seen)==20992 or len(sys.argv)>4:break
        time.sleep(45)
