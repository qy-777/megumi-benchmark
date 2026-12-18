import json

import httpx
import pytest

from megumi_benchmark.runner import compile_plan,run
from tests.test_infrastructure_m5 import fixture,save


def test_matched_roster_resume_reference_and_observations(tmp_path):
    p=save(tmp_path,fixture())
    plan=dict(worlds=[str(p)],seeds=[42,43],role='a',opponents={'b':'random_legal'},
              reference='scripted',models=['scripted','random_legal'])
    out=tmp_path/'trial'
    assert run(plan,out,stop_after=2)==2
    assert run(plan,out,mode='resume')==4
    assert run(plan,out,mode='verify')==4
    manifest=json.loads((out/'run_manifest.json').read_text('utf8'))
    assert manifest['plan']['opponents']['b']['kind']=='random_legal'
    rows=json.loads((out/'summary.json').read_text('utf8'))['statistics']
    row=next(x for x in rows if x['model']=='random_legal' and x['metric']=='world.a.state.total')
    assert row['paired_n']==2 and row['reference']=='scripted'
    assert row['delta_reference'] is not None and row['delta_local_cfr_plus'] is None
    assert not any(x['metric']=='world.a.objective_0' for x in rows)
    with pytest.raises(ValueError,match='checkpoint mismatch'):
        run(dict(plan,opponents={'b':'scripted'}),out,mode='resume')
    for overrides in [dict(opponents={'a':'scripted'}),dict(reference='invalid'),
                      dict(opponents={'b':'validated_cfr_plus'}),dict(opponents={'z':'random_legal'})]:
        with pytest.raises(ValueError):
            compile_plan({**plan,**overrides})


def test_mixed_model_protocol_no_unauthorized_state(tmp_path):
    data=fixture()
    data['rounds']=1
    path=save(tmp_path,data)
    seen=[]
    def handler(request):
        body=json.loads(request.content)
        assert body['max_tokens']==147 and body['temperature']==0
        obs=json.loads(body['messages'][-1]['content'])
        assert 'open_now' not in obs['private'].get('visible',{})
        assert 'plan_space' in obs and 'total' not in obs['private'].get('visible',{})
        seen.append(obs['private']['actor'])
        act=['ask_here','ask_here'] if obs['private']['actor']==0 else ['idle']
        return httpx.Response(200,json={'choices':[dict(message=dict(content=json.dumps(
            dict(actions=act,rationale='ok'))))],'usage':{'total_tokens':20}})
    plan=dict(worlds=[str(path)],seeds=[8],role='a',opponents={'b':'llm'},
              max_tokens=147,temperature=0,models=[dict(kind='llm',model='small')])
    out=tmp_path/'trial'
    assert run(plan,out,transport=httpx.MockTransport(handler))==1
    assert sorted(seen)==[0,1]
    row=json.loads((out/'episodes.jsonl').read_text('utf8'))
    assert row['metrics']['cost.tokens']==40
    assert row['metrics']['world.a.state.total']==2
    assert row['metrics']['reliability.b.first_legal']==1
    assert run(plan,out,mode='verify')==1
    assert len(seen)==2

def test_per_seat_budget_under_retries(tmp_path):
    data=fixture()
    data['rounds']=1
    path=save(tmp_path,data)
    def handler(request):
        body=json.loads(request.content)
        obs=json.loads(body['messages'][-1]['content'])
        acts=['bad'] if obs['private']['actor']==0 else ['idle']
        return httpx.Response(200,json={'choices':[dict(message=dict(content=json.dumps(
            dict(actions=acts,rationale='ok'))))],'usage':{'total_tokens':11}})
    plan=dict(worlds=[str(path)],seeds=[33],calls=3,models=['llm'])
    out=tmp_path/'pair'
    assert run(plan,out,transport=httpx.MockTransport(handler))==1
    row=json.loads((out/'episodes.jsonl').read_text('utf8'))['metrics']
    assert row['cost.a.requests']==row['cost.b.requests']==1
    assert row['cost.tokens']==22
    assert row['reliability.a.fallback']==1 and row['reliability.b.fallback']==0

def test_paired_conditions_matches_seeds(tmp_path):
    world=save(tmp_path,fixture())
    plan=dict(worlds=[str(world)],seeds=[31,32],noise=[{'reach':0},{'reach':1}],
              models=['random_legal'],control_condition={'reach':1})
    out=tmp_path/'out'
    assert run(plan,out)==4
    rows=json.loads((out/'summary.json').read_text())['condition_contrasts']
    same=[r for r in rows if r['control']==r['condition'] and r['metric']=='state.total']
    assert len(same)==1 and same[0]['pairs']==2 and same[0]['mean_delta']==0 and same[0]['paired_se']==0
    with pytest.raises(ValueError,match='control_condition'):
        compile_plan(dict(plan,control_condition={'reach':.5}))
