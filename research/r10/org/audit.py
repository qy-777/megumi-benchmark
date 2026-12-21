"""Standalone offline replay, or recovery from integer shard files. No server required."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import numpy as np

src=Path(__file__).resolve().parent
families={'flow2':(4096,32768),'scale':(12288,65536),'roles2':(4608,4096)}
panels=('panel.npz','crossed.npz','roles.npz')
cli=argparse.ArgumentParser(description=__doc__)
cli.add_argument('out',type=Path,help='new or reusable output directory')
cli.add_argument('--raw',type=Path,help='parent of results/{flow2,scale,roles2}')
cli.add_argument('--aux',type=Path,help='existing opt.csv and factor.csv directory; otherwise build both')
cli.add_argument('--fill',action='store_true',help='run local nvcc jobs for missing shards only')
cli.add_argument('--wait',action='store_true',help='wait until workers have completed all shard files')
cli.add_argument('--panels',type=Path,default=src,help='path to compact panels for offline analysis')
cli.add_argument('--statistics',action='store_true',help='skip SDK and native witnesses')
args=cli.parse_args()
if args.statistics and (args.fill or args.wait or (args.raw and not args.aux)):cli.error('offline statistics need complete inputs')
out=args.out.resolve()
if out==src:cli.error('choose a separate output directory')
out.mkdir(exist_ok=True,parents=True)
scratch=out/'build'
scratch.mkdir(exist_ok=True)
if (args.fill or args.wait or args.aux) and not args.raw:cli.error('use --raw')
if args.fill and args.wait:cli.error('choose --fill or --wait')
if args.raw:os.environ['R10_RESULTS_ROOT']=str(args.raw.resolve())

def run(cmd,cwd=src,target=None):
    print(time.strftime('%H:%M:%S'),*map(str,cmd),flush=True)
    if target is None:
        subprocess.run(cmd,check=True,cwd=cwd)
    else:
        tmp=target.with_suffix(target.suffix+'.part')
        with tmp.open('wb') as f:subprocess.run(cmd,cwd=cwd,stdout=f,check=True)
        tmp.replace(target)

def python(name,*args):
    run([sys.executable,str(src/name),*args],cwd=scratch)

def compile_cpu(source,name,n=1,threads=False):
    dest=scratch/(name+'.exe')
    run([sys.executable,'-m','ziglang','c++' if threads else 'cc','-O3',
         '-x','c++','-DN='+str(n),'-DH=2048',source,'-o',str(dest)],cwd=scratch)
    return dest

def compare_npz(path,ref):
    with np.load(path) as x,np.load(ref) as y:
        assert set(x.files)==set(y.files)
        for name in x.files:
            assert np.array_equal(x[name],y[name]),(name,path,ref)

def ensure_shards():
    root=args.raw.resolve()/'results'
    for family,(count,n) in families.items():
        folder=root/family
        if args.fill:folder.mkdir(exist_ok=True,parents=True)
        exe=scratch/(family+'.exe')
        ready=False
        for i in range(count):
            target=folder/(str(i)+'.json')
            if target.is_file():continue
            if args.wait:
                print('waiting for',target,flush=True)
                while not target.is_file():time.sleep(60)
            elif args.fill:
                if not ready:
                    run(['nvcc','-O3','-std=c++17','-DN='+str(n),'-DH=2048',
                         family+'.cu','-o',str(exe)],cwd=scratch)
                    ready=True
                run([str(exe),str(i)],target=target)
            else:raise FileNotFoundError(target)
    return root

def verify_witnesses(root):
    for family,indices,n in [('flow2',sorted(set(range(8))|{i for i in range(4096) if i%64<4}),1),
           ('scale',range(0,12288,768),4),('roles2',range(0,4608,128),1)]:
        exe=compile_cpu(family+'.cu','cpu_'+family,n,family=='scale')
        for i in indices:
            gpu=json.loads((root/family/(str(i)+'.json')).read_bytes())
            cpu=json.loads(subprocess.check_output([str(exe),str(i)]))
            assert cpu['x']==gpu['x']
            assert [r[-1] for r in cpu['rows']]==[r[-1] for r in gpu['rows']],(family,i)

if not args.statistics:
    for name in ['flow2.cu','bridge.cpp']:shutil.copyfile(src/name,scratch/name)
    for name in ['scale.py','roles.py','opt.py','factor.py']:python(name)
    bridge=compile_cpu('bridge.cpp','bridge')
    run([sys.executable,'-I',str(src/'exact.py'),str(bridge)],target=out/'exact.txt')
    assert (out/'exact.txt').read_text('utf8')==(src/'exact.txt').read_text('utf8')
base=args.panels.resolve()
if args.raw:
    aux=args.aux.resolve() if args.aux else scratch
    if not args.aux:
        for name,count in [('opt',4096),('factor',2048)]:
            exe=compile_cpu(name+'.cpp',name,64)
            run([str(exe),'0',str(count)],target=aux/(name+'.csv'))
    root=ensure_shards()
    if not args.statistics:verify_witnesses(root)
    python('pack.py','4096',aux/'opt.csv',out/'panel.npz')
    python('cross.py',aux/'factor.csv',out/'crossed.npz','2048')
    python('boundary.py','pack',out/'roles.npz','4096')
    for name in panels:
        if (base/name).exists():compare_npz(out/name,base/name)
    base=out
python('report.py',base/'panel.npz',out)
python('cross.py',base/'crossed.npz',out/'factorial.csv')
python('boundary.py',base/'roles.npz',out)
python('transfer.py',out/'transfer')
files=['exact.txt','effects.csv','selectors.csv','tails.csv','factorial.csv',
       'role_effects.csv','role_cases.csv','role_choices.csv']
if args.statistics:files.remove("exact.txt")
signatures={f:hashlib.sha256((out/f).read_bytes().replace(b'\r\n',b'\n')).hexdigest() for f in files}
for name in panels:
    with np.load(base/name) as panel:
        digest=hashlib.sha256()
        for key in sorted(panel.files):
            val=panel[key]
            digest.update(str((key,val.dtype.str,val.shape)).encode()+val.tobytes())
        signatures[name]=digest.hexdigest()
(out/'audit.json').write_text(json.dumps(signatures,indent=2,sort_keys=True)+'\n','utf8')
if (src/'audit.json').is_file():
    prior=json.loads((src/'audit.json').read_bytes())
    if args.statistics:prior.pop("exact.txt")
    assert prior==signatures,{k for k in prior if prior[k]!=signatures.get(k)}
print('verified',out)
