"""Build offline mirror scenarios from real PyPI releases, Python 3.13."""
import json,random,re
from pathlib import Path
from hashlib import sha256
from collections import Counter
import sys
def build(folder):
    packages=[]
    for p in sorted(folder.glob('*.json'),key=lambda p:sha256(p.name.encode()).digest()):
        if p.name=='lock.json':continue
        data=json.loads(p.read_bytes())
        versions={v:sorted(files) for v,files in data.items() if re.fullmatch(r'\d+\.\d+\.\d+',v) and len(files)>=12}
        if len(versions)<12:continue
        rng=random.Random('mirror2026_'+p.stem)
        batch=[]
        for _ in range(60):
            vs=sorted(rng.sample(sorted(versions),5),key=lambda k:tuple(map(int,k.split('.'))))
            index={v:{f.rsplit('-',3)[1]+'-'+f.rsplit('-',3)[2]+'-'+f.rsplit('-',3)[3][:-4]:f for f in versions[v]} for v in vs}
            shared=sorted(t for t,n in Counter(t for v in vs for t in index[v]).items() if n>=3)
            if len(shared)<4:continue
            tags=rng.sample(shared,4)
            # Partial private mirror. Sample inventory without checking the resulting answer.
            mirror={}
            for v,x in index.items():
                files=[f for t,f in x.items() if t in tags and rng.random()<.84]
                other=[f for t,f in x.items() if t not in tags]
                mirror[v]=sorted(files+rng.sample(other,min(len(other),14-len(files))))
            batch.append(dict(package=p.stem,id=p.stem+'_'+str(len(batch)),tags=tags,mirror=mirror))
            if len(batch)==4:break
        if len(batch)==4:packages.extend(batch)
        if len(packages)==96:break
    assert len(packages)==96
    return packages
if __name__=='__main__':
    rows=build(Path(sys.argv[1]))
    for name,part in [('probe',rows[:12]),('cal',rows[12:44]),('test',rows[44:])]:
        Path(name+'.jsonl').write_bytes(''.join(json.dumps(x)+'\n' for x in part).encode())
        print(name,len(part),sorted({x['package'] for x in part}))
