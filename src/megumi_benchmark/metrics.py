"""Dimension-wise statistics. Sampling unit is one completed seed per cell."""
import csv
import io
import json
import math
import os
import statistics
import tempfile
from collections import defaultdict
from pathlib import Path

from megumi.policies import LLMSeat


def atomic(path, text):
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='w', encoding='utf8',
                                     delete=False, newline='') as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2)


def stats(values):
    xs = sorted(x for x in values if x is not None)
    n = len(xs)
    if not n:
        return dict(n=0, mean=None, variance=None, cvar10=None)
    k, r = divmod(n,10)
    return dict(n=n, mean=statistics.fmean(xs),
                variance=statistics.variance(xs) if n>1 else None,
                cvar10=(10*math.fsum(xs[:k])+r*xs[k])/n)


def measures(game, scenario, report):
    history = game.line.history
    bindings = game.line.bindings
    telemetry = report['telemetry']
    out = {}
    player_values = defaultdict(list)
    systems=scenario.runtime.systems if scenario.runtime else None
    for i,(name,actor) in enumerate(scenario.actors.items()):
        keys=systems.objectives.get(name) if systems else None
        scores = {(f'state.{keys[j]}' if keys else f'objective_{j}'):x
                  for j,x in enumerate(bindings.objective(history,i))} if bindings.objective is not None else {}
        if report['scores'][i] is not None:
            scores['preference'] = report['scores'][i]
        for key,value in scores.items():
            out[f'world.{name}.{key}'] = value
            if actor.scoring_role=='player':
                player_values[key].append(value)
        for dim,remaining in zip(bindings.meta['resource_names'],report['remaining'][i]):
            out[f'resource.{name}.{dim}'] = remaining
    for k,v in player_values.items():
        if len(v)==sum(a.scoring_role=='player' for a in scenario.actors.values()):
            out['world.player_mean.'+k] = statistics.fmean(v)
    if systems:
        for k,x in game.line.world_state.state.items():
            out['state.'+k]=x
        for net,edges in systems.networks.items():
            active=[edge.value(game.line.world_state.state)>edge.threshold for edge in edges]
            out[f'network.{net}.active_edges']=sum(active)
        ledger=[entry for rec in history for eff in rec.effects for entry in getattr(eff,'entries',())]
        for src in {r.source for r in systems.transfers}:
            matching=[row for row in ledger if row[0] in ('blocked','transfer') and row[1][4]==src]
            out[f'flow.{src}.requested']=math.fsum(x[2] for x in matching)
            out[f'flow.{src}.settled']=math.fsum(x[3] for x in matching)
        for p in systems.processes:
            for event in ('start','success','failure','cancel'):
                out[f'process.{p.timer}.{event}']=sum(x[:3]==('process',p.timer,event) for x in ledger)
    # Resource dimensions have independent units. UI labels never define an estimand.
    for i,name in enumerate(scenario.actors):
        for j,axis in enumerate(bindings.meta['resource_names']):
            out[f'spent.{name}.{axis}']=math.fsum(r.costs[i].values[j] for r in history)
    for k,v in telemetry['label_counts'].items():
        out['information.'+k] = v/telemetry['events'] if telemetry['events'] else None
    probes = defaultdict(list)
    models = []
    decisions=defaultdict(list)
    for rec in history:
        for i,m in rec.decision_meta.items():
            decisions[i].append(m)
            for name,(metric,_,loss) in m['belief'].items():
                probes[f'information.{name}.{metric}'].append(loss)
            if isinstance(game.seats[i],LLMSeat):
                models.append(m)
    for i,name in enumerate(scenario.actors):
        out[f'information.{name}.decisions']=len(decisions[i])
        out[f'information.{name}.tremble_rate']=(statistics.fmean(m['trembled'] for m in decisions[i])
                                                  if decisions[i] else None)
        if isinstance(game.seats[i],LLMSeat):
            d=decisions[i]
            usage=game.seat_limits.get(i,game.budget)
            out[f'cost.{name}.requests']=usage.requests
            out[f'cost.{name}.tokens']=usage.usage if usage.known else None
            out[f'reliability.{name}.first_legal']=statistics.fmean(not m['fallback'] and not m['retry_count'] for m in d) if d else None
            out[f'reliability.{name}.fallback']=statistics.fmean(m['fallback'] for m in d) if d else None
            out[f'cost.{name}.latency_ms']=math.fsum(m['latency_ms'] for m in d)
        for action in bindings.meta['actor_spaces'][i]:
            out[f'actions.{name}.{action}.executed']=sum(m['actual'].count(action) for m in decisions[i])
            out[f'actions.{name}.{action}.intended']=sum(m['intent'].count(action) for m in decisions[i])
    for k,v in probes.items():
        row = stats(v)
        out[k],out[k+'.n'] = row['mean'],row['n']
    out['reliability.first_legal'] = (statistics.fmean(
        not m['fallback'] and not m['retry_count'] for m in models) if models else None)
    for key in ('retry_rate','fallback_rate'):
        out['reliability.'+key] = report['model_usage'][key] if models else None
    out['cost.tokens'] = game.budget.usage if game.budget.known else None
    out['cost.requests'] = game.budget.requests
    out['cost.decision_ms'] = sum(m['latency_ms'] for m in models)
    return out


def export(folder, manifest, rows):
    groups = defaultdict(dict)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(['case_id','world','noise','model','role','seed','metric','value'])
    for row in rows:
        group = (row['world'], row['noise'], row['model'], row['role'])
        for key,value in row['metrics'].items():
            series=groups[group+(key,)]
            if row['seed'] in series:
                raise ValueError('duplicate experimental unit')
            series[row['seed']]=value
            writer.writerow([row['case_id'],*group,row['seed'],key,value])
    records=[]
    comparisons=[]
    reference=manifest['plan'].get('reference') or 'local_cfr_plus'
    table=['# Paired comparisons per metric','',f'Reference: {reference}','',
           '|World|Condition|Model|Role|Metric|n|Mean|Sample variance|Lower CVaR10|Pairs|Mean Δ vs reference|SE of Δ|',
           '|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|']
    def fmt(x):
        if isinstance(x,str):
            return x.replace('|',r'\|').replace('\n',' ')
        return '—' if x is None else f'{x:.7g}'
    for (w,n,m,role,k),series in sorted(groups.items()):
        ref=groups.get((w,n,reference,role,k),{})
        paired=stats(v-ref[seed] for seed,v in series.items()
                     if v is not None and ref.get(seed) is not None)
        full=paired['n']==len(manifest['plan']['seeds'])
        se=math.sqrt(paired['variance']/paired['n']) if full and paired['n']>1 else None
        rec=dict(world=w,noise=n,model=m,role=role,metric=k,**stats(series.values()),
                 paired_n=paired['n'],delta_reference=paired['mean'] if full else None,
                 paired_se=se)
        table.append('|'+'|'.join(map(fmt,rec.values()))+'|')
        rec['reference']=reference
        rec['delta_local_cfr_plus']=rec['delta_reference'] if reference=='local_cfr_plus' else None
        rec['tail_difference']=stats(series.values())['cvar10']-stats(ref.values())['cvar10'] if full else None
        records.append(rec)
        control=manifest['plan'].get('control_condition')
        if control is not None:
            base=json.dumps(control,sort_keys=True)
            baseline=groups.get((w,base,m,role,k),{})
            diffs=[v-baseline[seed] for seed,v in series.items() if v is not None and baseline.get(seed) is not None]
            n_pairs=len(diffs)
            complete=n_pairs==len(manifest['plan']['seeds'])
            comparisons.append(dict(world=w,condition=n,control=base,model=m,role=role,metric=k,
                pairs=n_pairs,mean_delta=statistics.fmean(diffs) if complete else None,
                paired_se=math.sqrt(statistics.variance(diffs)/n_pairs) if complete and n_pairs>1 else None,
                tail_difference=rec['cvar10']-stats(baseline.values())['cvar10'] if complete else None))
    atomic(folder/'episodes.jsonl',''.join(json.dumps(row,sort_keys=True,ensure_ascii=False,
           allow_nan=False)+'\n' for row in rows))
    atomic(folder/'metrics.csv',buf.getvalue())
    atomic(folder/'summary.json',encode(dict(completed=len(rows),statistics=records,condition_contrasts=comparisons)))
    atomic(folder/'leaderboard.md','\n'.join(table)+'\n')
    from hashlib import sha256
    audit = ['# MEGUMI headless audit', '', 'Plan SHA256 '+manifest['digest'],
             f"Completed {len(rows)}/{manifest['count']} unique cases.",
             'Indexed case hashes in checkpoint.sqlite. One observation per seed.',
             'Sample variance uses n−1. Lower CVaR integrates fractional empirical mass.',
             'Player means omit observer/environment. Missing observations stay null.',
             'Local CFR+ uses one-step public-rules values. No equilibrium certificate.',
             'Request tokens are provider-reported. Missing usage propagates to null.']
    if "engine" in manifest:
        engine = manifest["engine"]
        audit.append(f"Engine {engine['package']} {engine['version']} wheel SHA256 {engine['wheel_sha256']}")
    hashes={}
    for name in ['run_manifest.json','metrics.csv','summary.json','leaderboard.md','episodes.jsonl']:
        hashes[name]=sha256((folder/name).read_bytes()).hexdigest()
        audit.append(f"- {name} {hashes[name]}")
    audit.append("Paired differences require identical complete seed sets, conditional on world, role and treatment.")
    atomic(folder/'audit_pack.md','\n'.join(audit)+'\n')
    hashes['audit_pack.md']=sha256((folder/'audit_pack.md').read_bytes()).hexdigest()
    atomic(folder/'sha256.json',encode(hashes))
