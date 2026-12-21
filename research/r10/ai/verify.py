"""Independent calibration, SDK signal replay, exact probe tree and block checks."""
import math,itertools,json,sys
from pathlib import Path
import numpy as np
from replicate import stats,summarize

here=Path(__file__).parent
sys.path.insert(0,str(here.parents[1]/'r8/teams'))

# Load R8 replay under a distinct name because the network also has audit.py.
from importlib.util import spec_from_file_location,module_from_spec
spec=spec_from_file_location('r8proof',here.parents[1]/'r8/teams/audit.py')
proof=module_from_spec(spec)
spec.loader.exec_module(proof)

def draw(key,episode,build,node,lane):
    a,b,c,d=episode,build,node,lane
    mask=(1<<32)-1
    for i in range(10):
        ah,al=divmod(a*0xd2511f53,mask+1)
        ch,cl=divmod(c*0xcd9e8d57,mask+1)
        a,b,c,d=ch^b^((key+i*0x9e3779b9)&mask),cl,ah^d^((i*0xbb67ae85)&mask),al
    return np.array([a,b,c,d])>>22

def verify_tape(rows):
    pins=[]
    for idx,row in enumerate(rows[:64]):
        key=0x50000000+idx
        _,_,_,_,_,skill,_,bias,wire,decode,*_=row
        steps=np.array([draw(key,0,1,i,0) for i in range(32)])
        truth,conceal,relay,seat=(steps<[skill,bias,wire,decode]).T
        src=truth&~conceal
        last=src^relay^seat
        good=sum(draw(key,0,1,i,1)[0]>=70+row[17]//3 for i in range(32))
        np.testing.assert_array_equal(row[13:17],[(src==truth).sum(),(last==truth).sum(),(src!=last).sum(),good])
        if idx<4:
            tape=(truth.astype(int),*[v[:,None].astype(int) for v in [src,relay,seat,last]])
            for a in range(0,32,8):
                pins.append(proof.sdk((1,),tuple(v[a:a+8] for v in tape),lambda x:x[...,0],full=True))
    return pins

def recursion(r):
    # Explicit parity enumeration, then normalized posterior recursion.
    worlds=list(itertools.permutations([r['low'],r['low']/2,r['high']]))
    def prob(p):
        return sum(math.prod(a if bit else 1-a for a,bit in zip(p,b)) for b in itertools.product((0,1),repeat=3) if sum(b)%2==0)
    def rec(q,k):
        params=[[min(1,max(0,a-r['react'])) if i==0 and k else a for i,a in enumerate(w)] for w in worlds]
        reward=max(sum(weight*prob([v if i!=target else 0 for i,v in enumerate(p)]) for weight,p in zip(q,params))-.03*(target<3) for target in range(4))
        if k==2:return reward
        if k==0:
            params=[[min(1,max(0,w[0]-r['react'])),*w[1:]] for w in worlds]
        for j in range(4):
            rates=[w[j] if j<3 else 1-prob(w) for w in params]
            gain=-.24/r['horizon']
            for n in range(-1,5):
                joint=[weight*(125/1024 if n<0 else 899/1024*math.comb(4,n)*a**n*(1-a)**(4-n)) for weight,a in zip(q,rates)]
                mass=sum(joint)
                if mass:gain+=mass*rec([w/mass for w in joint],k+1)
            reward=max(reward,gain)
        return reward
    return rec([1/6]*6,0)

def main():
    rows=np.load(here/'panel.npz')['worlds']
    pins=verify_tape(rows)
    dp=json.loads((here/'diagnosis.json').read_text())
    for r in dp[::9]:
        assert abs(recursion(r)-r['adaptive'])<1e-12
    s=json.loads((here/'score.json').read_text())
    arr=rows[rows[:,0]==3]
    blocks=[]
    for a in np.split(arr,64):
        names,b=stats(a,s['findings'])
        blocks.append(b)
    pooled=summarize(np.array(blocks),names)
    for k,v in s['contrasts'].items():
        np.testing.assert_allclose(pooled[k][1:],v,atol=1e-12)
    for j,t in enumerate(s['findings']):
        for side,v in zip('LR',t['sides']):
            np.testing.assert_allclose(pooled[f'test{j}{side}'][1:],v,atol=1e-12)
    print(json.dumps(dict(calibration=64,dp=18,blocks=64,sdk=pins)))
if __name__=='__main__':main()


