"""Factorial headless runs. Each seed is committed independently."""
import asyncio
import hashlib
import itertools
import json
import os
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from contextlib import closing
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from megumi.kernel import sandbox
from megumi.policies import LLMSeat, ScriptSeat, SolverSeat
from megumi.runtime.session import Session
from megumi import World
from megumi.runtime.loader import folder_for, world_name
from .identity import engine_identity, benchmark_sources
from .metrics import atomic, encode, export, measures


class Model(BaseModel):
    model_config = ConfigDict(extra='forbid')
    kind: Literal['scripted','random_legal','local_best_response','local_cfr_plus',
                  'validated_cfr_plus','llm']
    provider: Literal['openai','ollama','deepseek','openrouter'] = 'ollama'
    model: str = Field(default='',pattern=r'^[a-zA-Z0-9_./:-]*$')

    @property
    def label(self):
        return self.kind if self.kind!='llm' else f'llm:{self.provider}:{self.model or "default"}'


class Segment(BaseModel):
    model_config = ConfigDict(extra='forbid')
    world: str
    link: str
    # None = terminal handoff. Positive values count settled physical steps of the parent.
    at_step: int | None = Field(default=None,ge=1,strict=True)
    role: str | None = None  # default: fixed scripted child, independent of treatment


class Plan(BaseModel):
    model_config = ConfigDict(extra='forbid',allow_inf_nan=False)
    worlds: list[str] = Field(min_length=1)
    seeds: list[int] = Field(min_length=1,strict=True)
    noise: list[dict[str,float]] = Field(default_factory=lambda:[{}],min_length=1)
    sweep: dict[str,list[float]] = Field(default_factory=dict)
    chain: list[Segment] = Field(default_factory=list,max_length=64)
    models: list[Model] = Field(min_length=1)
    opponents: dict[str,Model] = Field(default_factory=dict)
    reference: str | None = None
    control_condition: dict[str,float] | None = None
    timeout_s: float = Field(default=4,gt=0,le=8)
    max_tokens: int = Field(default=96,ge=1,le=4096)
    temperature: float | None = Field(default=None,ge=0,le=2)
    workers: int = Field(default=1,ge=1,le=32)
    requests_per_second: float = Field(default=5,gt=0)
    calls: int = Field(default=64,ge=0)
    tokens: int = Field(default=64000,ge=0)
    solver_iters: int = Field(default=4,ge=1)
    role: str | None = None
    roles: list[str] = Field(default_factory=list)

    def conditions(self):
        keys=sorted(self.sweep)
        if any(not values for values in self.sweep.values()):
            raise ValueError('empty sweep')
        for row in self.noise:
            if set(row)&self.sweep.keys():
                raise ValueError('overlapping axes')
            for values in itertools.product(*(self.sweep[k] for k in keys)):
                yield {**row,**dict(zip(keys,values))}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(obj):
    return sha(encode(obj).encode())


def compile_cell(world,condition):
    settings={k[7:]:v for k,v in condition.items() if k.startswith('tuning.')}
    overrides={k:v for k,v in condition.items() if not k.startswith('tuning.')}
    compiled = World.load(world, settings=settings, overrides=overrides)
    return compiled.rules, compiled.bindings, compiled.interventions, compiled.config_hash


def describe(world, cell, condition, plan, roles):
    from megumi.runtime.capabilities import wiring
    from megumi.runtime.world import private_filter
    s,b,ops,cfg=cell
    decl=b.meta.get('declared_slots',())
    report=wiring(s,{'engine':dict.fromkeys(decl)})
    opts=s.runtime
    if b.info is not private_filter:
        raise ValueError('research requires audited private projection')
    if opts and 'objective' in opts.observation and not b.meta.get('observe_objective'):
        raise ValueError('objective observation has no projection')
    for name in roles:
        if name is not None and name not in s.actors:
            raise ValueError('unknown focal role')
    if plan.opponents and (None in roles or plan.opponents.keys()-s.actors.keys()
                            or set(roles) & plan.opponents.keys()):
        raise ValueError('opponents require known non-focal seats and explicit focal roles')
    local=any(m.kind.startswith('local_') for m in [*plan.models,*plan.opponents.values()])
    if opts and opts.phases and any(name is not None and not any(name in p.active for p in opts.phases)
                                   for name in roles):
        raise ValueError('focal role never active')
    if local and (set(decl)&{'channel','value','objective','preference','visibility','discovery'}
                  or any(a.hidden_objectives for a in s.actors.values())
                  or s.signal_count!=2 or (opts and (opts.execution_noise or opts.channels or opts.channel_modifiers or opts.payoffs or opts.systems))):
        raise ValueError('local solver reference cannot value this world')
    for key in condition:
        if key in ('verification','suspicion') and ('policy' in decl or
                any(m.kind!='scripted' for m in plan.models) and None in roles):
            raise ValueError('masked scripted policy treatment: '+key)
        if key.startswith('tuning.'):
            dial=b.meta['controls_map'][key[7:]]
            targets=(dial.effects[dial.options[int(condition[key])]].keys()
                     if dial.kind=='select' else [dial.path])
            for path in targets:
                if path in report and report[path]['status']=='MASKED':
                    raise ValueError('masked tuning target: '+path)
                if path.startswith('controls.') and path[9:] in condition:
                    raise ValueError('overlapping overrides: '+path)
                if path.startswith('noise.') and ('noise_'+('out','base','in')[int(path[-1])]) in condition:
                    raise ValueError('overlapping noise overrides')
            continue
        name=key if key.startswith('noise_') else 'controls.'+key
        if report.get(name,{}).get('status')!='ACTIVE':
            raise ValueError('inactive or masked treatment: '+key)
    # Compare compiled operators, not just the requested knob names.
    c=b.meta['compiler']
    operators=dict(
        channels=[[i,j,m] for (i,j),m in c.matrices.items()],
        discovery=[[i,j,p*s.controls.reach] for (i,j),p in c.detection.items()],
        budgets=c.budgets,actions=[a.model_dump(mode='json') for a in s.action_pool()],
        roles={k:a.model_dump(mode='json',exclude={'presence','expression','decoding','variable_noise',
               'contact_only','budget','attention'}) for k,a in s.actors.items()},
        steps=b.rounds,policy=[s.controls.audit,s.controls.verification,s.controls.suspicion,
                               s.theory.silence_as_neg,s.theory.memory_window],
        preferences=s.false_cost,runtime=opts.model_dump(mode='json') if opts else None)
    return dict(config_hash=cfg,physics_hash=b.meta['physics_hash'],hooks=b.meta['hook_sha256'],
        compiled_hash=digest(operators),
        memory_window=opts.memory_window if opts else None,summary=opts.summary if opts else None,
        probes=opts.model_dump()['belief_probe'] if opts else {},
        scoring_roles={k:a.scoring_role for k,a in s.actors.items()},
        stable_ids=dict(zip(s.actors,b.meta['stable_ids'])),physical_steps=b.rounds,
        resource_axes=list(b.meta['resource_names']),wiring=report,
        call_limit=min(plan.calls,opts.calls if opts else 64),
        token_envelope=min(plan.tokens,opts.tokens if opts else 64000))


def compile_plan(source):
    from megumi.runtime.files import decode
    from megumi.policies.llm_bridge import PRESETS
    import platform
    import numpy
    raw=decode(Path(source).read_text('utf-8-sig'),'plan') if not isinstance(source,dict) else source
    if not isinstance(raw,dict) or not isinstance(raw.get('models'),list):
        raise ValueError('expected plan mapping with models list')
    if any(type(seed) is not int for seed in raw.get('seeds',[])):
        raise ValueError('seeds must be integers')
    if not isinstance(raw.get('opponents',{}),dict):
        raise ValueError('opponents must be a seat mapping')
    opponents={k:dict(kind=m) if isinstance(m,str) else m for k,m in raw.get('opponents',{}).items()}
    plan=Plan.model_validate(dict(raw,opponents=opponents, models=[dict(kind=m) if isinstance(m,str) else m
                                              for m in raw['models']]))
    if plan.role is not None and plan.roles:
        raise ValueError('use role or roles')
    roles=plan.roles or [plan.role]
    import math
    count=(len(plan.worlds)*len(roles)*len(plan.noise)*len(plan.models)*len(plan.seeds)
           *math.prod(map(len,plan.sweep.values())))
    sandbox.enforce_limits(sandbox_mode=False,episodes=count*(1+len(plan.chain)),solver_iters=plan.solver_iters)
    if any(seed<0 or seed>=2**64 for seed in plan.seeds):
        raise ValueError('expected unsigned 64-bit seeds')
    roster=[*plan.models,*plan.opponents.values()]
    if plan.control_condition is not None and plan.control_condition not in plan.conditions():
        raise ValueError('control_condition must identify a complete treatment cell')
    if plan.reference is not None and plan.reference not in {m.label for m in plan.models}:
        raise ValueError('reference must name a tested model')
    if any(m.kind!='llm' and (m.model or m.provider!='ollama') for m in roster):
        raise ValueError('provider/model require an llm seat')
    if any(m.model.lower().startswith(('sk-','bearer')) for m in roster):
        raise ValueError('model field resembles a credential')
    if any(m.kind=='validated_cfr_plus' for m in roster):
        raise ValueError('validated_cfr_plus requires external validation evidence')
    if sandbox.effective(False) and any(m.kind=='llm' for m in roster):
        raise ValueError('sandbox forbids model network')
    endpoint_ids=[(m.provider,m.model or PRESETS[m.provider][1]) for m in plan.models if m.kind=='llm']
    if len(set(endpoint_ids))!=len(endpoint_ids):
        raise ValueError('duplicate effective model')
    for axis in (plan.worlds,plan.seeds,roles,[m.label for m in plan.models],
                 [digest(row) for row in plan.conditions()]):
        if len(axis)!=len(set(axis)):
            raise ValueError('duplicate axis')
    engine = engine_identity()
    sources = benchmark_sources()
    children=[]
    for j,segment in enumerate(plan.chain):
        if segment.at_step is None and j+1<len(plan.chain):
            raise ValueError('terminal handoff must be last')
        child=compile_cell(segment.world,{})
        child_plan=plan.model_copy(update={'opponents':{},'models':plan.models if segment.role else [Model(kind='scripted')]})
        children.append(describe(segment.world,child,{},child_plan,[segment.role]))
    worlds={}
    for world in plan.worlds:
        cells={}
        physical=set()
        for row in plan.conditions():
            cell=compile_cell(world,row)
            spec=describe(world,cell,row,plan,roles)
            if spec['compiled_hash'] in physical:
                raise ValueError('duplicate effective conditions')
            physical.add(spec['compiled_hash'])
            opts=cell[0].runtime
            last=0
            for segment in plan.chain:
                link=next((x for x in opts.links if x.id==segment.link),None) if opts else None
                if not link or link.target!=world_name(folder_for(segment.world)):
                    raise ValueError('invalid child link')
                if (segment.at_step is None)!=(link.back is None):
                    raise ValueError('return links require at_step')
                if segment.at_step:
                    if not last<segment.at_step<cell[1].rounds:
                        raise ValueError('invalid settled boundary')
                    last=segment.at_step
            cells[digest(row)]=dict(condition=row,**spec)
        worlds[world]=dict(cells=cells)
    manifest=dict(version=5,engine=engine,budget_policy='equal integer quotas per model seat within each segment; shared chain ceiling',plan=plan.model_dump(mode='json'),worlds=worlds,count=count,
        segments=children,python=platform.python_version(),numpy=numpy.__version__,
        models={m.label:m.model or PRESETS[m.provider][1] for m in roster if m.kind=='llm'},
        permissions='own projection, resources and legal menu; local solver adds public channel law',
        solver='one-step expected preference; regret matching+ with linear averaging; no equilibrium certificate',
        sources=sources,runtime_sha256=digest([engine,sources]),rng_version=2)
    manifest['digest']=digest(manifest)
    return plan,manifest


class Limiter:
    def __init__(self,rate):
        self.interval = 1/rate
        self.lock = threading.Lock()
        self.next = 0.

    async def acquire(self):
        while True:
            with self.lock:
                now = time.monotonic()
                wait = self.next-now
                if wait<=0:
                    self.next = now+self.interval
                    return
            await asyncio.sleep(wait)


def roster_for(s,focal,role,plan,transport,*,main=True):
    seats, credentials = {}, {}
    for i,name in enumerate(s.actors):
        model=(focal if role is None or role==name else
               plan.opponents.get(name,Model(kind='scripted')) if main else Model(kind='scripted'))
        if model.kind=='llm':
            seats[i] = LLMSeat(transport)
            key = '' if model.provider=='ollama' else os.environ.get(model.provider.upper()+'_API_KEY','')
            if not key and model.provider!='ollama':
                raise ValueError('missing provider environment key')
            credentials[i] = dict(provider=model.provider,model=model.model,api_key=key,
                                  temperature=plan.temperature,max_tokens=plan.max_tokens,timeout_s=plan.timeout_s)
        elif model.kind.startswith('local_'):
            seats[i] = SolverSeat('cfr' if model.kind=='local_cfr_plus' else 'best_response',
                                  plan.solver_iters)
        else:
            seats[i] = ScriptSeat(random=model.kind=='random_legal')
    return seats,credentials


def advance(game,credentials,until=None):
    from megumi.policies.llm_bridge import CallBudget
    # Partition once. Keep integer remainders unused rather than privileging
    # the first dense seat or the fastest HTTP response.
    if len(credentials)>1 and not game.seat_limits:
        pool=game.budget
        for i in credentials:
            game.seat_limits[i]=CallBudget(pool.calls//len(credentials),pool.tokens//len(credentials),
                                           limiter=pool.limiter,parent=pool,meter=pool)

    if until is None:
        for _ in game.events(auto=True,credentials=credentials):
            sandbox.check_deadline()
        if game.state!='FINISHED':
            raise ValueError('unfinished case')
    else:
        while game.line.t<until and game.state!='FINISHED':
            for _ in game.events(credentials=credentials):
                sandbox.check_deadline()
        if game.state!='PAUSED' or game.line.t!=until:
            raise ValueError('unreachable chain boundary')


def verified(game,world,s,cfg):
    from megumi.replay.bundle import import_bundle,replay_bundle,history_fingerprint
    report=game.report(world_name(folder_for(world)),cfg)
    raw=report['bundle']
    history=replay_bundle(import_bundle(raw),game.line.bindings,config_hash=cfg,interventions=game.ops)
    if history_fingerprint(history)!=raw['fingerprint']:
        raise ValueError('physical replay mismatch')
    return raw,measures(game,s,report)


def play(case, plan, manifest, limiter, transport):
    from megumi.runtime.chain import Chain
    from megumi.kernel.guards import RuntimeGuard
    world, seed, noise, model, role = case
    start = time.perf_counter()
    s,b,ops,cfg = compile_cell(world,noise)
    spec = manifest['worlds'][world]['cells'][digest(noise)]
    if cfg!=spec['config_hash'] or b.meta['hook_sha256']!=spec['hooks']:
        raise ValueError('world changed while running')
    seats,credentials=roster_for(s,model,role,plan,transport)
    game = Session(b,seats,seed,ops)
    game.guard=RuntimeGuard()
    game.budget.calls = spec['call_limit']
    game.budget.tokens = spec['token_envelope']
    game.budget.limiter = limiter
    segments=[]
    metrics={}
    for j,segment in enumerate(plan.chain):
        advance(game,credentials,segment.at_step)
        child,cb,cops,ccfg=compile_cell(segment.world,{})
        if (ccfg!=manifest['segments'][j]['config_hash'] or
                cb.meta['hook_sha256']!=manifest['segments'][j]['hooks']):
            raise ValueError('child changed while running')
        treatment=model if segment.role else Model(kind='scripted')
        roster,keys=roster_for(child,treatment,segment.role,plan,transport,main=False)
        chain=Chain.start(game,world_name(folder_for(world)),cfg,segment.link,roster,
                          compiled=(cb,cops,ccfg))
        chain.child.guard=RuntimeGuard()
        advance(chain.child,keys)
        chain.finish()
        bundle,values=verified(chain.child,segment.world,child,ccfg)
        segments.append(bundle)
        metrics.update({f'segment.{j+1}.{k}':v for k,v in values.items()})
    if game.state!='FINISHED':
        advance(game,credentials)
    bundle,values=verified(game,world,s,cfg)
    metrics.update(values)
    metrics['cost.elapsed_s'] = time.perf_counter()-start
    return dict(world=world,seed=seed,noise=json.dumps(noise,sort_keys=True),model=model.label,
                role=role,metrics=metrics,bundle=bundle,segments=segments)


def run(source, output, *, mode='run', transport=None, stop_after=None):
    if mode not in {'run','resume','report','verify'}:
        raise ValueError('unknown execution mode')
    plan,manifest = compile_plan(source)
    folder = Path(output).resolve()
    if folder.is_relative_to(Path(__file__).resolve().parent):
        raise ValueError("protected package path")
    path = folder/'run_manifest.json'
    db = folder/'checkpoint.sqlite'
    if mode=='verify':
        return verify_archive(folder,manifest,plan)
    if mode=='run':
        if folder.exists() and any(folder.iterdir()):
            raise ValueError('output not empty, use resume')
        folder.mkdir(parents=True,exist_ok=True)
        atomic(path,encode(manifest))
    elif not db.exists() or json.loads(path.read_text('utf8'))!=manifest:
        raise ValueError('checkpoint mismatch')
    cases={digest([manifest['digest'],w,s,n,m.label,role]):(w,s,n,m,role)
           for w,s,n,m,role in itertools.product(plan.worlds,plan.seeds,plan.conditions(),
                                                plan.models,plan.roles or [plan.role])}
    limiter = Limiter(plan.requests_per_second)
    with closing(sqlite3.connect(db)) as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, hash TEXT, payload TEXT)')
        done = {}
        for key,checksum,payload in conn.execute('SELECT * FROM cases'):
            row = json.loads(payload)
            if (key not in cases or row['case_id']!=key or sha(payload.encode())!=checksum
                    or row_key(row,manifest)!=key):
                raise ValueError('checkpoint integrity failure')
            done[key] = row
        pending = [k for k in cases if k not in done]
        if mode!='report' and pending:
            with ThreadPoolExecutor(max_workers=plan.workers) as pool:
                queue=iter(pending[:stop_after])
                jobs={}
                while True:
                    while len(jobs)<plan.workers:
                        k=next(queue,None)
                        if k is None:
                            break
                        jobs[pool.submit(play,cases[k],plan,manifest,limiter,transport)]=k
                    if not jobs:
                        break
                    for job in wait(jobs,return_when=FIRST_COMPLETED).done:
                        key=jobs.pop(job)
                        row=dict(case_id=key,**job.result())
                        payload=encode(row)
                        with conn:
                            conn.execute('INSERT INTO cases VALUES (?,?,?)',
                                         (key,sha(payload.encode()),payload))
                        done[key]=row
        rows = [done[k] for k in cases if k in done]
        export(folder,manifest,rows)
        return len(rows)


def row_key(row,manifest):
    return digest([manifest['digest'],row['world'],row['seed'],json.loads(row['noise']),
                   row['model'],row['role']])


def verify_archive(folder,manifest,plan):
    """Recompile local sources and replay archived actions. Never request model inference."""
    from megumi.replay.bundle import import_bundle,replay_bundle
    expected={'metrics.csv','episodes.jsonl','run_manifest.json','summary.json','leaderboard.md','audit_pack.md'}
    hashes=json.loads((folder/'sha256.json').read_text('utf8'))
    if set(hashes)!=expected or any(sha((folder/name).read_bytes())!=hashes[name] for name in expected):
        raise ValueError('archive checksum mismatch')
    if json.loads((folder/'run_manifest.json').read_text('utf8'))!=manifest:
        raise ValueError('archive manifest mismatch')
    seen=set()
    valid={digest([manifest['digest'],w,s,n,m.label,role]) for w,s,n,m,role in
           itertools.product(plan.worlds,plan.seeds,plan.conditions(),plan.models,plan.roles or [plan.role])}
    with (folder/'episodes.jsonl').open(encoding='utf8') as stream:
        for line in stream:
            row=json.loads(line)
            key=row['case_id']
            if key not in valid or key in seen or row_key(row,manifest)!=key:
                raise ValueError('invalid archive case')
            seen.add(key)
            if len(row['segments'])!=len(plan.chain) or row['bundle']['master_seed']!=row['seed']:
                raise ValueError('invalid archive segments or seed')
            def verify_record(world,condition,raw):
                _,b,ops,cfg=compile_cell(world,condition)
                if raw['world_id']!=world_name(folder_for(world)):
                    raise ValueError('invalid archived world')
                replay_bundle(import_bundle(raw),b,config_hash=cfg,interventions=ops)
            verify_record(row['world'],json.loads(row['noise']),row['bundle'])
            for segment,raw in zip(plan.chain,row['segments']):
                verify_record(segment.world,{},raw)
                if segment.at_step:
                    if not any(t['source_hash']==raw['chain_hash'] and t['next_step']==segment.at_step
                               for t in row['bundle']['transfers']):
                        raise ValueError('invalid return link')
    if valid!=seen:
        raise ValueError('incomplete archive')
    return len(seen)
