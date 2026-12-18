"""The calibration path never opens test.json. Runtime policy sees one bit only."""
import hashlib,json,sys,math,statistics as st
from pathlib import Path
ROOT=Path(__file__).resolve().parent
from suites.handoff_qa.atomic import reproduce as engine
def sha(p):
    import gzip
    data = gzip.decompress(p.with_suffix('.py.source.gz').read_bytes()) if p.suffix=='.py' else p.read_bytes()
    return hashlib.sha256(data.replace(b'\r\n',b'\n')).hexdigest()
def read(k):return json.loads((ROOT/(k+'.json')).read_bytes())
def obs(x):return [float(x['result']==s) for s in ('correct','error','hold')]+[float(x['need'])]
def mean(xs):return list(map(st.mean,zip(*xs)))
def mix(a,b,t):return [x*(1-t)+y*t for x,y in zip(a,b)]
def clip(t):return max(0,min(1,t))
def input_n(x):return x['tokens']-x['out']

def estimate(use_engine=False,factors=True):
    samples=read('cal')
    features=read('features')
    assert len(samples)==64 and [r['id'] for r in samples]==read('plan')['cal']
    table={k:mean(obs(r['cells'][k]) for r in samples) for k in samples[0]['cells']}
    lens={n:st.mean(input_n(x) for r in samples for k,x in r['cells'].items() if k.startswith(str(n)+'_')) for n in (4,12)}
    def cell(length,density,prior='none',confidence='none'):
        # Bilinear interpolation in log length and fraction of query-related text.
        size=clip(math.log(max(length,1)/lens[4])/math.log(lens[12]/lens[4]))
        def level(n,h):
            return table[f'{n}_{h}_{prior}_{confidence}']
        def level_n(n):
            return mix(level(n,1),level(n,3),clip((density-.25)/.5))
        return mix(level_n(4),level_n(12),size)
    rows=[r['atoms'] for r in samples]
    rates={k:mean(obs(x[k]) for x in rows) for k in rows[0]}
    lengths={k:st.mean(input_n(x[k]) for x in rows) for k in rows[0]}
    per_char=(lengths['full']-lengths['sufficient'])/st.mean(x['full']['chars']-x['sufficient']['chars'] for x in rows)
    overhead=st.mean(x['partial']['tokens'] for x in rows)
    def channel(length,recall,kind,conf,density):
        if not factors:return rates[('pointer','partial','sufficient')[recall]]
        def apply(k):
            return cell(length,density,kind,k) if kind!='none' else cell(length,density)
        v=apply(conf) if conf in ('high','low') else mix(apply('low'),apply('high'),.5)
        # Partial evidence: apply the measured coverage penalty on the probability
        # of a correct answer. Do not infer a missing answer from a model's request.
        if recall<2:
            low=rates[('pointer','partial')[recall]]
            p=v[0]*min(1,low[0]/max(rates['sufficient'][0],1e-9))
            u=low[1]/max(1-low[0],1e-9)
            v=[p,(1-p)*u,(1-p)*(1-u),low[3]]
        return v
    def state(r,f):
        x=r['atoms']
        if f in x:return obs(x[f]),x[f]['tokens'],1
        feat=features[r['id']]
        size=overhead+feat[f]*per_char
        recall=feat['cited'] if f=='schema' else (2 if feat['answer_present'] else feat['cited'])
        answer=x['sender']['result']
        kind={'correct':'right','error':'wrong','hold':'none'}[answer]
        v=channel(size,recall,kind,feat['conf'],.25)
        return v,x['sender']['tokens']+size,2
    def result(r,f,a,s):
        x=r['atoms']
        v,fee,turns=s
        if a=='stop':return v[:3]+[fee,turns]
        if a=='full':return obs(x['full'])[:3]+[fee+x['full']['tokens'],turns+1]
        if a=='audit':
            meta=features[r['id']]
            size=overhead+meta['masked']*per_char
            z=channel(size,meta['cited'],'none','none',.25)
            return z[:3]+[fee+x['sender']['tokens']+size,turns+2]
        # Four requested snippets. For generated packets use the recipient
        # recall profile from the title-index condition, with no gold query.
        raw=f in x
        d=x[f] if raw else x['pointer']
        chars=d['chars']+(0 if raw else features[r['id']][f])
        if a=='anchor':chars+=d['anchor_chars']
        size=overhead+chars*per_char
        recall=d['recall'] if raw else max(d['recall'],features[r['id']]['cited'])
        density=.75 if f in ('top3','top6') else .5
        def calc(kind):return channel(size,recall,kind,'medium',density)
        if a=='anchor':
            # Average over draft outcomes; actual draft correctness is never visible to the policy.
            parts=[calc(k) for k in ('right','wrong','none')]
            z=[sum(v[i]*parts[i][j] for i in range(3)) for j in range(3)]
        elif not raw:
            kind={'correct':'right','error':'wrong','hold':'none'}[x['sender']['result']]
            z=channel(size,recall,kind,features[r['id']]['conf'],density)
        else:z=calc('none')
        return z[:3]+[fee+size,turns+1]
    cache={}
    estimates={}
    for rule in engine.rules:
        f=rule[0]
        moves=[engine.action(rule,i,use_engine) for i in (0,1)]
        scores=[]
        for r in samples:
            key=(f,r['id'])
            if key not in cache:cache[key]=state(r,f)
            s=cache[key]
            scores.append(mix(*[result(r,f,a,s) for a in moves],s[0][3]))
        estimates['/'.join(rule)]=mean(scores)
    assert len(estimates)==89
    for v in estimates.values():assert abs(sum(v[:3])-1)<1e-8 and min(v)>=0
    return estimates

def config(use_engine=False):
    pred=estimate(use_engine)
    return dict(primary='Spearman correct rate, average ranks, all 89',target=.75,
      forecast=pred,without=estimate(False,False),
      order=sorted(pred,key=lambda k:(-pred[k][0],pred[k][1],pred[k][3],k)),
      # The original forecast locked plan.json on Windows before LF normalization.
      files={p.name:(hashlib.sha256(p.read_text().replace('\n','\r\n').encode()).hexdigest() if p.name=='plan.json' else sha(p)) for p in [*(ROOT/k for k in ['cal.json','features.json','plan.json',
        'forecast.py','collect_new.py','features.py','score.py']),ROOT.parent/'atomic'/'atoms.py',
        ROOT.parent/'atomic'/'reproduce.py',ROOT.parent/'search'/'collect_hops.py']})
def verify():
    if config()!=read('lock'):raise ValueError('calibration or scripts changed')
