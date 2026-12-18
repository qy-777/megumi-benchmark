import json
import math
import sqlite3
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
import yaml

from megumi_benchmark import make
from megumi.runtime.loader import load
from megumi_benchmark.metrics import stats
from megumi_benchmark.runner import compile_plan, run
from megumi.runtime.contracts import probe_loss
from megumi.kernel.events import check_bundle, normalize_events
from megumi.kernel.guards import ContractViolation
from megumi.replay.bundle import history_fingerprint, replay_bundle, import_bundle
from megumi.kernel.rng import STAGE_VERIFY, STAGE_EXECUTION, STAGE_OBJECTIVE, for_world
from megumi.policies import HumanSeat, ScriptSeat
from megumi.runtime.session import Session


def world(tmp_path, slot=1, **runtime):
    folder=tmp_path/'tiny'
    folder.mkdir(exist_ok=True)
    data=dict(rounds=2,actors=dict(
        a=dict(budget=dict(cash=0,slot=slot),scoring_role='environment'),
        b=dict(budget=dict(cash=0,slot=0))),
        edges=[dict(source='a',target='b',detection=1)],
        noise=[1,1,1],controls=dict(verification=0,visibility=1,audit=0),
        actions=[dict(id='talk',cost=dict(slot=1),signal=1),
                 dict(id='pay',cost=dict(cash=1),signal=0)],runtime=runtime)
    save(folder,data)
    return folder,data


def save(folder,data):
    (folder/'world.yaml').write_text(yaml.safe_dump(data,sort_keys=False),'utf8')


@pytest.mark.parametrize('slot',[0,1,2,4])
def test_hard_resource_not_count(tmp_path,slot):
    folder,_=world(tmp_path,slot)
    env=make(folder,role='a')
    obs,info=env.reset()
    assert info['resources']==('cash','slot') and obs['budget']==(0,slot)
    assert set(env.legal_actions())=={('idle',)}|{('talk',)*n for n in range(1,slot+1)}
    with pytest.raises(ValueError,match='legal menu'):
        env.step(['talk']*(slot+1))
    b=env.bindings
    model=b.meta['action_model']
    def submit(items):
        events=normalize_events(items,0,t=0,b=b,H_t=(),model=model)
        check_bundle(b,events,env.game.line.budgets[0],0,0,model)
    with pytest.raises(ContractViolation,match='budget'):
        submit([dict(action_id='talk',cost=[0,0])]*(slot+1))
    with pytest.raises(ContractViolation):
        submit(['idle','idle'])
    obs,reward,done,_,_=env.step(['talk']*slot if slot else 'idle')
    assert not done and obs['budget']==(0,0) and env.legal_actions()==(('idle',),)
    assert env.step('idle')[2]
    assert len(reward)==2
    history=replay_bundle(import_bundle(env.replay()),b,config_hash=env.digest)
    assert history_fingerprint(history)==history_fingerprint(env.game.line.history)


def test_reject_unfunded_signal(tmp_path):
    folder,data=world(tmp_path)
    data['actions'][0]['cost']['slot']=0
    save(folder,data)
    with pytest.raises(ValueError,match='positive resource'):
        load(folder)


def test_stable_coordinates(tmp_path):
    folder,data=world(tmp_path)
    _,b,_,_=load(folder)
    data['actors']={'c':dict(budget=0),**data['actors']}
    save(folder,data)
    _,other,_,_=load(folder)
    stages=[STAGE_VERIFY,STAGE_EXECUTION,STAGE_OBJECTIVE]
    assert stages==[10,11,12]
    coords={for_world(b,42).seed_for(0,x,0,1) for x in stages}
    assert len(coords)==3 and coords=={for_world(other,42).seed_for(0,x,1,2) for x in stages}


def test_phase_private_probe_and_resume(tmp_path):
    folder,data=world(tmp_path,2,dialogue=True,memory_window=0,
        phases=[dict(id='first',active=['a']),dict(id='reply',active=['b'])],
        initial_state={'truth':1},belief_probe=dict(p=dict(metric='brier',state='truth')))
    data['actors']['a']['hidden_objectives']=[dict(id='x',prompt='owner-only',payoff_state='truth')]
    save(folder,data)
    _,b,ops,cfg=load(folder)
    roster={0:HumanSeat(),1:HumanSeat()}
    game=Session(b,roster,17,ops)
    def advance(**kwargs):
        return list(game.events(auto=True,**kwargs))[-1]
    assert advance()['info']['private_goal']=='owner-only'
    for t in range(2):
        obs=advance(actions={0:['talk']},texts={0:f'secret{t}'},beliefs={0:{'p':.75}})['info']
        assert obs['phase']=='reply' and obs['logical_round']==t
        assert 'owner-only' not in str(obs) and 'truth' not in str(obs)
        assert len(obs['messages'])==1 and obs['messages'][0]['text']==f'secret{t}'
        assert all(rec[0]>=2*t for rec in obs['observations'])
        advance(actions={1:['idle']})
    assert game.private_payoff(0,game.line.history)==1
    assert game.state=='FINISHED' and len(game.line.history)==4
    bundle=game.report('tiny',cfg)['bundle']
    assert 'owner-only' not in str(bundle)
    assert bundle['analysis'][0][2]['p']==('brier',.75,.0625)
    before=bundle['fingerprint']
    del bundle['analysis']
    assert history_fingerprint(replay_bundle(import_bundle(bundle),b))==before
    takeover=Session.resume(bundle,2,{0:HumanSeat(),1:ScriptSeat()},bindings=b,config_hash=cfg)
    assert history_fingerprint(takeover.line.history)==history_fingerprint(game.line.history[:2])
    assert list(takeover.events(auto=True))[-1]['event']=='waiting'
    list(takeover.events({0:['idle']},auto=True))
    assert takeover.state=='FINISHED' and history_fingerprint(takeover.line.history)!=before
    assert history_fingerprint(game.line.history)==before


def test_execution_and_dynamic_schedule(tmp_path):
    folder,_=world(tmp_path,1,execution_noise=1)
    _,b,ops,cfg=load(folder)
    game=Session(b,{0:HumanSeat(),1:ScriptSeat()},1,ops,active_actors=lambda ctx:(ctx.t,))
    list(game.events({0:['talk']},auto=True))
    record=game.line.history[0].decision_meta[0]
    assert record['intent']==('talk',) and record['actual']==('idle',) and record['trembled']
    assert game.line.budgets[0].values==(0,1)
    assert set(game.line.history[1].decision_meta)=={1}


def test_probe_and_tail():
    assert probe_loss('brier',.25,1)==.5625
    assert probe_loss('log_loss',[.25,.75],1)==-math.log(.75)
    assert probe_loss('mae',3,5)==2
    assert probe_loss('brier',None,1) is None
    assert stats([1,2,3,None])==dict(n=3,mean=2,variance=1,cvar10=1)
    assert stats(range(15))['cvar10']==pytest.approx(1/3)


def test_resume_and_plan_drift(tmp_path):
    folder,_=world(tmp_path)
    plan=dict(worlds=[str(folder)],seeds=[1,2],noise=[{},dict(noise_base=.1)],
              models=['scripted','random_legal','local_best_response','local_cfr_plus'],
              solver_iters=1,workers=2)
    out=tmp_path/'samples'
    assert run(plan,out,stop_after=3)==3
    assert run(plan,out,mode='resume')==16
    assert run(plan,out,mode='report')==16
    with sqlite3.connect(out/'checkpoint.sqlite') as conn:
        assert conn.execute('select count(distinct id) from cases').fetchone()==(16,)
        for payload, in conn.execute('select payload from cases'):
            m=json.loads(payload)['metrics']
            assert m['world.player_mean.preference']==m['world.b.preference']
    assert (out/'audit_pack.md').stat().st_size<30000
    with pytest.raises(ValueError,match='checkpoint mismatch'):
        run(dict(plan,calls=0),out,mode='resume')
    with pytest.raises(ValueError,match='validation evidence'):
        compile_plan(dict(plan,models=['validated_cfr_plus']))


def test_mock_transport_shared_budget(tmp_path):
    folder,_=world(tmp_path)
    out=tmp_path/'out'
    calls=[]
    def reply(request):
        calls.append(request)
        return httpx.Response(200,json={'choices':[{'message':{'content':'{}'}}],
                                        'usage':{'total_tokens':7}})
    plan=dict(worlds=[str(folder)],seeds=[1],models=[dict(kind='llm')],calls=3,
              role='a',requests_per_second=500)
    assert run(plan,out,transport=httpx.MockTransport(reply))==1
    assert len(calls)==3
    metrics={x['metric']:x['mean'] for x in json.loads((out/'summary.json').read_text())['statistics']}
    assert metrics['cost.tokens']==21 and metrics['reliability.first_legal']==0
    assert metrics['reliability.fallback_rate']==1


def test_no_server_sdk_cli(tmp_path):
    folder,_=world(tmp_path)
    plan=tmp_path/'plan.yaml'
    plan.write_text(yaml.safe_dump(dict(worlds=[str(folder)],seeds=[1],models=['scripted'])))
    cmd="""import sys,runpy
sys.modules['fastapi']=None
from megumi_benchmark import make
env=make(sys.argv[1],role='b')
env.reset()
while env.legal_actions():
    env.step('idle')
env.close()
sys.argv=['benchmark','run',sys.argv[2],'--output',sys.argv[3]]
runpy.run_module('megumi_benchmark',run_name='__main__')
assert 'apps.studio.server.app' not in sys.modules and 'desktop' not in sys.modules"""
    subprocess.run([sys.executable,'-c',cmd,str(folder),str(plan),str(tmp_path/'out')],check=True)


def test_interactive_parity(tmp_path):
    from megumi import World
    path, _ = world(tmp_path)
    interactive_world = World.load(path)
    role = next(iter(interactive_world.rules.actors))
    sdk = make(path, role)
    sdk.reset(39)
    interactive = interactive_world.session(39, seats={role: HumanSeat()})
    while sdk.legal_actions():
        ids = sdk.legal_actions()[0]
        sdk.step(ids)
        list(interactive.events({0:ids}))
    assert sdk.replay()['fingerprint'] == interactive_world.export(interactive).to_dict()['fingerprint']


def test_named_fractional_budget_and_mutex(tmp_path):
    folder,data=world(tmp_path,.3,mutex=[['talk','pay']])
    data['actors']['a']['budget']['cash']=1
    data['actions'][0]['cost']['slot']=.1
    save(folder,data)
    env=make(folder,'a')
    env.reset()
    assert ('pay',) in env.legal_actions()
    assert ('talk','pay') not in env.legal_actions()
    assert ('talk',)*3 in env.legal_actions()
    assert ('talk',)*4 not in env.legal_actions()
    assert env.step(['talk']*3)[0]['budget']==(1,0)


def test_noise_and_environment_control(tmp_path):
    folder,data=world(tmp_path)
    data['actors']['a'].update(send=1)
    save(folder,data)
    states=[]
    for q in (0,1):
        env=make(folder,'b',overrides={'noise_in':q})
        env.reset()
        obs=env.step('idle')[0]
        states.append(obs['observations'][0][-1])
    assert states==[0,1]


def test_owner_only_model_inputs_and_missing_probe(tmp_path):
    folder,data=world(tmp_path,1,dialogue=True,memory_window=1,initial_state={'truth':1},
                     belief_probe={'p':dict(metric='brier',state='truth')})
    data['actors']['a']['hidden_objectives']=[dict(id='x',prompt='private goal')]
    data['edges'][0]['disclosure']=0
    save(folder,data)
    calls=[]
    def answer(request):
        prompt=json.loads(json.loads(request.content)['messages'][-1]['content'])
        calls.append(prompt['private'])
        a=prompt['private']['actor']
        out=dict(actions=['talk' if not a and not prompt['private']['turn'] else 'idle'],
                 rationale='ok',utterance='secret' if not a else 'hello')
        return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps(out)}}]})
    plan=dict(worlds=[str(folder)],seeds=[3],models=[dict(kind='llm')],requests_per_second=500)
    run(plan,tmp_path/'mini',transport=httpx.MockTransport(answer))
    other=[x for x in calls if x['actor']==1]
    assert any(x.get('private_goal')=='private goal' for x in calls if x['actor']==0)
    assert len(other)==2 and other[1]['messages'][0]['text'] is None
    assert all(x not in str(other) for x in ('private goal','secret','truth'))
    stats=json.loads((tmp_path/'mini'/'summary.json').read_text())['statistics']
    assert next(r for r in stats if r['metric']=='information.p.brier')['mean'] is None
