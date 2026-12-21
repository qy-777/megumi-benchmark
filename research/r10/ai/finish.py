"""One call after fleet collection. Only touch owned evidence."""
from pathlib import Path
import json,sys,time,hashlib,subprocess,traceback,os,tempfile,shutil
from datetime import datetime
HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
sys.path.insert(0,str(HERE))
os.chdir(REPO)
FILES=['replication.json','replication.npz','twins-summary.json','twins-results.npz']

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def git(*args):
    return subprocess.check_output(['git',*args],cwd=REPO,text=True).strip()

def status(base,**record):
    target=base/'ai_final.json'
    tmp=target.with_suffix('.tmp')
    tmp.write_text(json.dumps(dict(updated=datetime.now().astimezone().isoformat(),**record),indent=2),encoding='utf-8')
    tmp.replace(target)

def report(folder,sample):
    x=json.loads((folder/'replication.json').read_text())
    tests=json.loads((HERE/'freeze.json').read_text())['tests']
    blind=json.loads((folder/'twins-summary.json').read_text())
    cross=json.loads((HERE.parent/'cross/scored.json').read_text())
    head='流程检查，不能用作正式结果' if sample else '独立复验与匹配盲验'
    lines=[f'# {head}', '',f"任务网复验 {x['policy4'][0]:,} 个留出世界，盲验 {blind['n']:,} 个匹配族，每族 24 个孪生世界。± 为按独立世界或匹配族配对的 95% 正态区间半宽。", '',
           '## 任务网','', '| 路线或对比 | 净效用或效用差 |','|---|---:|']
    for key in ['policy4','policy1','policy8','policy13','25-24','4-25','4-26','13-8','13-11','20-21','opportunity']:
        _,m,e=x[key]
        lines.append(f'| {key} | {m:.6f} ± {e:.6f} |')
    lines+=['','### 训练触发的反转检验','','| 比较 | 切分 | 左侧差 | 右侧差 | 校正后同向复现 |','|---|---|---:|---:|---|']
    for i,t in enumerate(tests):
        if not t['reversal']:continue
        v=[x[f'test{i}{s}'][1:] for s in 'LR']
        ok=all(m*a>0 and abs(m)>1.58*e for (m,e),a in zip(v,t['train']))
        left,right=[f'{m:+.6f} ± {e:.6f}' for m,e in v]
        lines.append(f"| {t['left']}−{t['right']} | {t['feature']} ≤ {t['threshold']} | {left} | {right} | {'是' if ok else '否'} |")

    lines+=['','## 匹配盲验','', '首要对比 adaptive−fixed 比较两套完整方案，包含首次选择、提前停止与条件改问，不能单独归因于改问。trace−terminal 衡量同价分层测量。named−post_blind 在同样已引发反应的条件下衡量利用计数的价值。post_blind−terminal 衡量实名触发而不利用观测的净效应。其余对比为次要或探索性，区间未对全表调整。', '',
            '| 方法或差值 | 实现效用 | 选中最佳行动概率 | 平均购买次数 |', '|---|---:|---:|---:|']
    for key,d in {**blind['methods'],**blind['paired']}.items():
        m,e=d['mean'],d['half95']
        lines.append(f'| {key} | {m[1]:.6f} ± {e[1]:.6f} | {m[2]:.6f} ± {e[2]:.6f} | {m[5]:.4f} |')
    lines+=['','## 跨域冻结确认','','各目标只与其自身训练最优固定动作比较。任务网目标复用首批 8,192 个留出世界，未在后续独立复验集评分。组织校准为独立单任务，不能把其效用直接加到任务网。','',
            '| 训练域 | 留出域 | 配对效用差 |','|---|---|---:|']
    for row in cross:
        if 'ai' in (row['source'],row['target']):
            m,e=row['delta']
            lines.append(f"| {row['source']} | {row['target']} | {m:+.6f} ± {e:.6f} |")
    lines+=['','[任务网规则与复算](README.md) · [匹配盲验](BLIND.md) · [跨域校准](../cross/README.md)','']
    (folder/'FINAL.md').write_text('\n'.join(lines),encoding='utf-8')

def run(base,sample):
    import numpy as np
    root=base/'results'
    for key,n in [('network4',34 if sample else 8500),('blind2',4 if sample else 800)]:
        ids={int(p.stem) for p in (root/key).glob('*.json') if p.stem.isdecimal()}
        missing=set(range(n))-ids
        if missing:raise ValueError(f'{key} missing {len(missing)} shards')
    if sample:
        folder=base/'ai_smoke'
        folder.mkdir(exist_ok=True)
    else:
        if git('branch','--show-current')!='research/r10ai':raise RuntimeError('Unexpected branch')
        folder=HERE
        for _ in range(30):
            if all((folder/name).is_file() for name in FILES):break
            time.sleep(2)
    if sample or not all((folder/name).is_file() for name in FILES):
        import handoff
        with tempfile.TemporaryDirectory(dir=base) as t:
            temp=Path(t)
            handoff.raw(root,temp,sample,compare_archive=False)
            for f in FILES:shutil.copy2(temp/f,folder/f)

    with np.load(folder/'replication.npz') as f:
        assert len(f['hashes'])==(2 if sample else 8468)
        assert all(digest(root/f'network4/{i}.json')==v for i,v in enumerate(f['hashes'],32))
    with np.load(folder/'twins-results.npz') as f:
        assert len(f['checks'])==(4 if sample else 800)
        assert all(digest(root/f'blind2/{i}.json')==v for i,v in enumerate(f['checks']))
    with np.load(folder/'panel.npz' if not sample else HERE/'panel.npz') as z:
        for j,chunk in enumerate(z['worlds'].reshape(32,1024,57)):
            np.testing.assert_array_equal(chunk,json.loads((root/f'network4/{j}.json').read_text())['rows'])
    subprocess.run([sys.executable,'-I',str(HERE/'handoff.py')]+(['--sample'] if sample else []),check=True)
    report(folder,sample)
    files=FILES+['FINAL.md']
    sha={name:digest(folder/name) for name in files}
    if not sample:
        paths=['research/r10/ai/'+name for name in files]
        git('add','--',*paths)
        if git('diff','--cached','--name-only','--',*paths):
            git('commit','--only','-m','Archive validated independent graph and blind challenge results','--',*paths)
        shutil.copy2(folder/'FINAL.md',base/'ai_final.md')
    return dict(commit=git('rev-parse','HEAD'),sha256=sha,report=str(folder/'FINAL.md'))

if __name__=='__main__':
    base=Path(sys.argv[1]).resolve(strict=True)
    sample='--sample' in sys.argv
    result=base/'ai_smoke' if sample else base
    result.mkdir(exist_ok=True)
    try:
        status(result,state='running')
        data=run(base,sample)
        status(result,state='sample' if sample else 'passed',**data)
    except BaseException as exc:
        status(result,state='failed',error=repr(exc),trace=traceback.format_exc())
        raise


