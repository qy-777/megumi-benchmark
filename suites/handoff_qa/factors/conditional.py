"""Offline replacement for the immutable historical forecast. No test outcomes read."""
import hashlib, json, sys
from functools import lru_cache
from .forecast import ROOT, read, sha, engine, mean, mix

OLD = ROOT.parent / 'atomic'
LOCK = ROOT / 'conditional_lock.json'
RAW = ('pointer', 'top3', 'top6')


def calibration():
    plan = read('plan')
    current = read('cal')
    assert [r['id'] for r in current] == plan['cal']
    assert sha(OLD/'test.json') == (OLD/'test.sha256').read_text().strip()
    rows = current + [r for name in ('cal','probe','test')
                      for r in json.loads((OLD/(name+'.json')).read_bytes())]
    ids = [s for k in [r['id'] for r in rows]+plan['test']
           for s in k.split('__')[1].split('_')]
    assert len(set(ids)) == len(ids)
    return [r['atoms'] for r in rows]


def transition(x, family, move):
    # Only take the response measured with this exact delivered packet.
    if family not in x:
        return None
    start = engine.empirical(x[family])
    if family not in RAW:
        start = engine.sumcost(engine.empirical(x['sender']), start)
    if move == 'stop':
        return start
    if move == 'audit':
        assert family == 'pointer'
        if 'rechecked' not in x:
            return None
        end = engine.sumcost(engine.empirical(x['audit']), engine.empirical(x['rechecked']))
    else:
        key = 'full' if move == 'full' else family+'_'+move
        if key not in x:
            return None
        end = engine.empirical(x[key])
    return engine.sumcost(start, end)


def fit(rows, use_engine):
    counts = {}
    @lru_cache(None)
    def branch(f, a, need):
        observations = [v for x in rows if f in x and (need is None or x[f]['need']==need)
                        if (v:=transition(x,f,a)) is not None]
        if not observations:
            raise ValueError(f'Unidentified transition {f}/{a}/{need}')
        counts[f'{f}/{a}/{need}'] = len(observations)
        return mean(observations)

    tables = {'independent':{}, 'conditional':{}}
    for rule in engine.rules:
        f = rule[0]
        moves = [engine.action(rule,i,use_engine) for i in (0,1)]
        n = branch(f,'stop',None)
        p = sum(x[f]['need'] for x in rows if f in x)/counts[f'{f}/stop/None']
        for mode, table in tables.items():
            values = [branch(f,a,i if mode=='conditional' else None) for i,a in enumerate(moves)]
            table['/'.join(rule)] = mix(*values,p)
    for table in tables.values():
        assert len(table)==89 and all(abs(sum(v[:3])-1)<1e-10 for v in table.values())
    return dict(tables=tables, counts=counts)


def build(use_engine=False):
    files = [ROOT/'plan.json', ROOT/'cal.json', Path(__file__), ROOT/'forecast.py',
             OLD/'reproduce.py', OLD/'atoms.py', OLD/'cal.json', OLD/'probe.json', OLD/'test.json']
    return dict(files={p.relative_to(ROOT.parent).as_posix():sha(p) for p in files},
                **fit(calibration(), use_engine))


from pathlib import Path
