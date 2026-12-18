import json
import sqlite3
from hashlib import sha256

import pytest
from megumi_benchmark.runner import run, compile_plan
from tests.fixtures import pair
from tests.test_benchmark_m2 import world, save


@pytest.mark.parametrize('returning',[False,True])
def test_chain_resume_and_archive(tmp_path,returning):
    a,b=pair(tmp_path,back=returning)
    segment=dict(link='talk',world=str(b))
    if returning:
        segment['at_step']=1
    plan=dict(worlds=[str(a)],seeds=[73,74],models=['scripted','local_cfr_plus'],
              chain=[segment],role='a',workers=2)
    out=tmp_path/'out'
    assert run(plan,out,stop_after=1)==1
    assert run(plan,out,mode='resume')==4
    assert run(plan,out,mode='report')==4
    assert run(plan,out,mode='verify')==4
    rows=[json.loads(line) for line in (out/'episodes.jsonl').read_text('utf8').splitlines()]
    assert len({r['case_id'] for r in rows})==4
    for rec in rows:
        assert rec['segments'][0]['version']==3
        assert rec['segments'][0]['transfers'][0]['direction']=='enter'
        if returning:
            assert rec['bundle']['transfers'][0]['direction']=='return'
        assert rec['metrics']['segment.1.world.a.preference'] is not None
    for name,digest in json.loads((out/'sha256.json').read_text('utf8')).items():
        assert sha256((out/name).read_bytes()).hexdigest()==digest
    assert (out/'audit_pack.md').stat().st_size<30000


def test_factorial_role_pairs_and_inactive_axes(tmp_path):
    folder,data=world(tmp_path)
    plan=dict(worlds=[str(folder)],seeds=[3,4],models=['local_cfr_plus','scripted'],
              roles=['a','b'],sweep={'noise_base':[.5,1.], 'visibility':[.2,.9]})
    out=tmp_path/'out'
    assert run(plan,out)==32
    result=json.loads((out/'summary.json').read_text('utf8'))
    focus=[r for r in result['statistics'] if r['metric']=='world.a.preference']
    assert {r['role'] for r in focus}=={'a','b'}
    assert len(focus)==16 and all(r['paired_n']==2 for r in focus)
    for axis in ['noise_base','unwired','audit']:
        data['edges'][0]['noise']=[None,.9,None]
        save(folder,data)
        with pytest.raises(ValueError):
            compile_plan(dict(plan,sweep={axis:[0,1]}))


def test_do_not_pair_missing_cases_or_accept_tampering(tmp_path):
    folder,_=world(tmp_path)
    plan=dict(worlds=[str(folder)],seeds=[1,2],models=['local_cfr_plus','scripted'])
    out=tmp_path/'results'
    run(plan,out,stop_after=3)
    rows=json.loads((out/'summary.json').read_text('utf8'))['statistics']
    row=next(r for r in rows if r['model']=='scripted' and r['metric']=='world.a.preference')
    assert row['paired_n']==1 and row['delta_local_cfr_plus'] is None and row['paired_se'] is None
    with pytest.raises(ValueError,match='incomplete archive'):
        run(plan,out,mode='verify')
    assert run(plan,out,mode='resume')==4
    (out/'metrics.csv').write_bytes(b'changed')
    with pytest.raises(ValueError,match='checksum'):
        run(plan,out,mode='verify')
    with sqlite3.connect(out/'checkpoint.sqlite') as db:
        db.execute("UPDATE cases SET hash='tampered'")
    with pytest.raises(ValueError,match='integrity'):
        run(plan,out,mode='resume')


def test_research_rejects_stale_event_fields_and_solver_mislabel(tmp_path):
    folder,_=world(tmp_path,execution_noise=.25)
    plan=dict(worlds=[str(folder)],seeds=[1],models=['local_cfr_plus'])
    with pytest.raises(ValueError,match='cannot value'):
        compile_plan(plan)
    for option in ['max_bundle','simultaneous_typo']:
        (folder/'manifest.json').write_text(json.dumps({'engine':{'events':{option:2}}}),'utf8')
        with pytest.raises(ValueError,match='unsupported engine.events'):
            compile_plan(dict(plan,models=['scripted']))


def test_paired_se_and_axis_units(tmp_path):
    from megumi_benchmark.metrics import export
    (tmp_path/'run_manifest.json').write_text('{}','utf8')
    rows=[dict(world='w',case_id=str(i),noise='{}',role='b',seed=seed,model=model,
               metrics={'k':value}) for i,(model,seed,value) in enumerate([
               ('scripted',3,10),('scripted',5,9),('local_cfr_plus',5,6),('local_cfr_plus',3,9)])]
    export(tmp_path,{'plan':{'seeds':[3,5]},'digest':'test','count':4},rows)
    stats=json.loads((tmp_path/'summary.json').read_text('utf8'))['statistics']
    row=next(r for r in stats if r['model']=='scripted')
    assert row['delta_local_cfr_plus']==2 and row['paired_se']==1


def test_receipts_are_private_and_windowed(tmp_path):
    from megumi_benchmark import make
    folder,_=world(tmp_path,memory_window=1)
    (folder/'manifest.json').write_text(json.dumps({'events':{'receipt_visible':True}}))
    env=make(folder,'a')
    env.reset(11)
    obs,*_=env.step('talk')
    assert len(obs['receipts'])==1 and obs['receipts'][0][:2]==(0,1)
    assert not obs['observations']
    env.close()


def test_offline_verification_does_not_infer_or_archive_secrets(tmp_path,monkeypatch):
    import httpx
    folder,_=world(tmp_path)
    key = "sk-" + "offline-fixture-" + tmp_path.name
    monkeypatch.setenv('OPENAI_API_KEY',key)
    seen=[]
    def answer(request):
        seen.append(request)
        content=json.dumps({'actions':['idle'],'rationale':'private rationale'})
        return httpx.Response(200,json={'choices':[{'message':{'content':content}}]})
    out=tmp_path/'archive'
    plan=dict(worlds=[str(folder)],seeds=[1],role='a',requests_per_second=500,
              models=[dict(kind='llm',provider='openai')])
    run(plan,out,transport=httpx.MockTransport(answer))
    assert len(seen)==2
    monkeypatch.delenv('OPENAI_API_KEY')
    assert run(plan,out,mode='verify')==1
    for file in out.iterdir():
        assert key.encode() not in file.read_bytes()
        assert b'private rationale' not in file.read_bytes()
