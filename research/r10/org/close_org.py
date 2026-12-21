"""Unattended local close. No remote calls, credentials, or model access."""
import argparse,csv,hashlib,json,os,shutil,subprocess,sys,time,traceback
from pathlib import Path
import numpy as np

src=Path(__file__).resolve().parent
def read(folder,name):
    with (folder/name).open(encoding='utf8') as f:return list(csv.DictReader(f))

def summary(folder):
    main=read(folder,'effects.csv')
    role=read(folder,'role_effects.csv')
    cases=read(folder,'role_cases.csv')
    tails=read(folder,'tails.csv')
    factor=read(folder,'factorial.csv')
    assert len(cases)==24
    lines=['# R10 组织研究自动核验','',
        '公共收益按八人单元每期除以 100，私人计分保留原单位。配对区间的单位是参数块，每组 128 块。判断局限于合成任务、既定候选图和规则。详见 METHODS.md。','']
    def section(title):
        lines.extend(['## '+title,'','| 域 | 规模 | 检验 | 对照 | 均差 | 95% 配对区间 |',
                  '|---|---|---|---|---:|---:|'])
    def row(r,k):
        lines.append('| {} | {} | {} | {} | {:+.5f} | [{:+.5f}, {:+.5f}] |'.format(
            r['world'],r.get('size','8'),r['split'],k,*[float(r[n]) for n in ('mean','low','high')]))
    section('四个问题')
    wanted={('1','vs_base','fixed'):'冻结分区减内生',
        ('2','vs_base','veto'):'否决减基准',('5','mechanism','share_learning'):'学习对入侵末期占比的影响',
        ('6','recovery','late'):'冲击减平静，后期',
        ('6','recovery','late_heal_did'):'核验对后期缺口的双重差'}
    for r in main:
        key=r['world'],r['group'],r['contrast']
        if key in wanted:row(r,wanted[key])
    lines.extend(['','负的冻结差意味着该比较下内生组队产出更高。否决是权限干预，不能把改判比例解释为完整控制权。学习比较按全体路径计算，含灭绝。后期缺口持续仅表示窗口内滞后。',''])
    section('八人训练规则迁移')
    for r in main:
        if r['group']=='rf_vs' and r['contrast'] in ['trainfixed','dedup','expert','load']:
            row(r,'选择器减 '+r['contrast'])
    lines.append('')
    section('强对照及期末可获益偏离')
    for r in main:
        if (r['group'],r['contrast']) in [('terminal_deviation','base'),('cpu_vs_base','matchpost'),
                ('cpu_contrast','shared_vs_independent')]:
            row(r,r['group']+' / '+r['contrast'])
    lines.append('')
    section('调查、解释与执行分开相对集中')
    for r in role:
        if r['metric']=='public' or (r['metric'],r['contrast']) in [
            ('conflict','all'),('rf_minus','trainfixed'),('separate_minus','flat'),('separate_minus','route')]:
            row(r,r['metric']+' / '+r['contrast'])
    lines.extend(['','level 为分开减集中。各开关为该差的高水平减低水平。conflict 为角色计分与单位产出方向相反的格子比例。',''])
    for k in ['found','reproduced','transferred']:
        lines.append(f"- {k} {sum(int(r[k]) for r in cases)} / {len(cases)}")
    lines.extend(['','按极端择例复测与外推分别记录，不能把未找到的反转当作方向稳定的证明。','',
        '## 正交实验','','| 域 | 对照 | 主效应 | 低 | 高 |','|---|---|---:|---:|---:|'])
    for r in factor:
        if r['metric']=='net' and r['factor']=='all' and r['comparison'] in [
             'cost','deterrence','correction','strategic_did','planning','bonus']:
            lines.append('| '+' | '.join(r[k] for k in ('world','comparison','mean','low','high'))+' |')
    lines.extend(['','正交表低高为格子极值，不是区间估计。所有选择、尾部复测、反转编号及失败记录保留在同目录 CSV。'])
    (folder/'SUMMARY.md').write_text('\n'.join(lines)+'\n','utf8')
    return dict(cases=len(cases),tails=len(tails),effects=len(main),factorial=len(factor))

def write(path,content):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(content,ensure_ascii=False,indent=2)+'\n','utf8')
    tmp.replace(path)

def transfer(root,folder):
    for d in (1,2,5,6):
        with np.load(folder/f'transfer/org{d}.npz') as actual,np.load(root/f'transfer/org{d}.npz') as original:
            assert set(actual.files)==set(original.files)
            assert all(np.array_equal(actual[k],original[k]) for k in actual.files)
            assert actual['Y'].shape==(12288,4)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw',type=Path,required=True)
    parser.add_argument('--aux',type=Path,required=True)
    args=parser.parse_args()
    root=args.raw.resolve()
    folder=root/'org-final'
    folder.mkdir(exist_ok=True)
    success=folder/'success.json'
    error=folder/'failed.json'
    if success.exists():
        print('already verified',success)
        return
    if error.exists():error.rename(folder/('failure-'+str(time.time_ns())+'.json'))
    try:
        with (folder/'close.log').open('ab') as log:
            subprocess.run([sys.executable,'-I','-u',str(src/'audit.py'),str(folder),
                          '--raw',str(root),'--aux',str(args.aux.resolve()),'--wait'],
                           check=True,stdout=log,stderr=subprocess.STDOUT)
        stats=summary(folder)
        assert stats['tails']==32
        transfer(root,folder)
        published=['panel.npz','roles.npz','crossed.npz','audit.json','SUMMARY.md',
                   'tails.csv','role_cases.csv']
        for name in published:
            tmp=src/(name+'.new')
            shutil.copyfile(folder/name,tmp)
            tmp.replace(src/name)
        def git(*args):
            return subprocess.check_output(['git',*args],cwd=src,text=True).strip()
        if git('branch','--show-current')!='research/r10org':
            raise RuntimeError('unexpected worktree branch')
        git('add','-f','--',*published)
        if git('diff','--cached','--name-only','--',*published):
            git('commit','-m','Archive verified R10 role and organization panels','--',*published)
        write(success,dict(status='ok',revision=git('rev-parse','HEAD'),shards=20992,
             transfer_rows=49152,**stats,hashes=json.loads((folder/'audit.json').read_bytes())))
    except BaseException:
        write(error,dict(status='failed',reason=traceback.format_exc(),log='close.log'))
        raise

if __name__=='__main__':main()
