import json,csv
from pathlib import Path

def truth(d):
    # Independent parser: split filenames rather than testing lookup suffix.
    out=[]
    for files in d['mirror'].values():
        tags={'-'.join(f[:-4].rsplit('-',3)[1:]) for f in files}
        out.append(''.join(h for h,t in zip('ABCD',d['tags']) if t not in tags))
    return '|'.join(out)

def records(split):
    inputs={d['id']:d for d in map(json.loads,Path(split.removesuffix('_v1')+'.jsonl').read_bytes().splitlines())}
    with open(split+'.csv') as f:
        rows=list(csv.DictReader(f))
    assert len(rows)==4*len(inputs)
    for r in rows:
        r['truth']=truth(inputs[r['id']])
    return rows

def grade(s,ref):
    if s==ref:return 'correct'
    return 'hold' if '?' in s else 'error'

if __name__=='__main__':
    t=records('probe')
    for p in ['summary','raw','cells','brief']:
        for a in ['base','target','generic','rethink'][:1 if p=='raw' else 4]:
            x=[r for r in t if r['packet']==p]
            print(p,a,sum(r[a]==r['truth'] for r in x),sum(r['base']!=r['truth']==r[a] for r in x),sum(int(r[a+'_tokens']) for r in x))
