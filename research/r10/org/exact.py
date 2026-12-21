"""Exhaust all 4 active seats, with seats 4..7 inactive, and execute a dev6 subset."""
from itertools import product
from collections import Counter
import subprocess, sys
from megumi_research_cli.raw import evaluate
from megumi_research_cli.worlds import Game, Study

def partitions(n):
    if n==0:
        yield ()
        return
    for a in partitions(n-1):
        yield a+(1<<(n-1),)
        for m in set(a):
            yield tuple(x|(1<<(n-1)) if x==m else x for x in a)+(m|(1<<(n-1)),)

def seats(m):
    return [j for j in range(4) if m>>j&1]

def candidates(a):
    for old in set(a):
        for j in seats(old):
            if old.bit_count()>1: yield 'exit',1<<j
            for new in set(a)-{old}:
                yield 'move' if old.bit_count()>1 else 'join',new|(1<<j)
        if old.bit_count()==4:
            for part in range(16):
                if part.bit_count()==2: yield 'split',part
        if old.bit_count()==2:
            for new in set(a)-{old}:
                if old<new and new.bit_count()==2: yield 'merge',old|new

def change(a,pool):
    return tuple(pool if j in seats(pool) else m&~pool for j,m in enumerate(a))

def v(i,m,skill,rep,f):
    people=seats(m)
    return (32*len({skill[j] for j in people})+
        sum(rep[j] for j in people)//len(people)-(3+f//90)*len(people)+7*(people[0]==i))

def exact():
    allp=sorted(set(partitions(4)))
    assert len(allp)==15
    obs=Counter()
    inputs,expected=[],[]
    examples={}
    streak=Counter()
    for skill in product(range(3),repeat=4):
        for rep in [(50,)*4,(25,45,65,85),(90,20,35,95)]:
            for f in [0,360,990]:
                edges={i:set() for i in range(15)}
                for pos,a in enumerate(allp):
                    for event,pool in candidates(a):
                        gain=[v(i,pool,skill,rep,f)-v(i,a[i],skill,rep,f) for i in seats(pool)]
                        yes=min(gain)>1
                        obs[event,yes]+=1
                        source=next((j for j in seats(pool) if a[j]&~pool),None)
                        if source is None:
                            source=next((j for j in seats(pool) if a[j].bit_count()==1),seats(pool)[0])
                        dest=next((j for j in seats(pool) if a[j]!=a[source]),source)
                        code=dict(exit=0,join=1,move=1,split=2,merge=3)[event]
                        inputs.append(' '.join(map(str,[source,dest,code,pool,f,
                            *(x for row in zip(a,skill,rep) for x in row)])))
                        expected.append(change(a,pool) if yes else a)
                        if yes:edges[pos].add(allp.index(change(a,pool)))
                        examples.setdefault((event,yes),(a,pool,skill,rep,f,yes))
                reach=[set(edges[i]) for i in range(15)]
                for k in range(15):
                    for i in range(15):
                        if k in reach[i]:reach[i]|=reach[k]
                streak['cycle']+=any(i in reach[i] for i in range(15))
                streak['terminal']+=sum(not targets for targets in edges.values())
                streak['all']+=15
                streak['profiles']+=1
    lines=subprocess.check_output([sys.argv[1]],input='\n'.join(inputs),text=True).splitlines()
    assert len(lines)==len(inputs)
    for i,(row,truth) in enumerate(zip(lines,expected)):
        assert tuple(map(int,row.split()))==truth,(inputs[i],row,truth)
    print('C++ transitions',len(lines))
    print('proposals' ,sorted(obs.items()))
    print('strict local improvement graph',dict(streak))
    return list(examples.values())

def native(cases):
    # One isolated proposal per round. Actors see only own alternative utilities.
    order='abcdhxtur'
    fields={p:[] for p in order}
    fields['h']=list('abcd')
    fields['r']=['audit']
    g=Game(Study(case='investigation',rounds=len(cases),budget=len(cases)),
           order,dict(a=0,b=0,c=0,d=0,audit=0,accepted=0),fields)
    for b in [0,1]:
        for p in 'abcd':g.act(p,p+str(b),update={p:b})
        g.act('h','ratify'+str(b),update={'accepted':b})
        g.act('x','raw'+str(b),b,[('t',None,1,1),('u',None,1,1)])
        g.act('t','report'+str(b),b,[('r',None,1,1)])
        g.act('u','check'+str(b),b,[('r',None,1,1)],update={'audit':1})
        g.act('r','serve'+str(b))
    g.act('u','pass',update={'audit':0})
    def choose(view):
        p=view['player']
        i=view['step']//len(order)
        a,pool,skill,rep,f,accepted=cases[i]
        visible={k:int(w) for k,w in view['visible'].items()}
        if p in 'abcd':
            j=ord(p)-97
            gain=v(j,pool,skill,rep,f)-v(j,a[j],skill,rep,f)
            return p+str(int(j not in seats(pool) or gain>1))
        if p=='h':return 'ratify'+str(int(all(visible.values())))
        if p=='x':return 'raw'+str(i%2)
        if p=='t':
            raw=int(view['events'][-1][-1])
            return 'report'+str(raw|int(i%3==0))
        if p=='u':return 'check'+str(view['events'][-1][-1]) if i%4==0 else 'pass'
        assert set(visible)=={'audit'}
        report=int(view['events'][-1][-1])
        # Independent audit vault supplies the raw bit only on a check.
        return 'serve'+str(report)
    result=evaluate(g.finish(),dict.fromkeys(order,choose),137)
    for i,case in enumerate(cases):
        check=i%4==0
        expected=i%2 if check else i%2|int(i%3==0)
        row=result['trace'][9*i:9*i+9]
        assert row[4]['action']=='ratify'+str(int(case[-1]))
        assert row[8]['action']=='serve'+str(expected)
    print('sdk',len(cases),result['fingerprint'])

if __name__=='__main__':
    native(exact())
