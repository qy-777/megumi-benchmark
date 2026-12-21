"""One-shot, read-only archive verification or isolated reanalysis. No network or polling."""
from pathlib import Path
import argparse,hashlib,json,os,shutil,subprocess,sys,tempfile
from importlib.metadata import version

if not __debug__:
    raise RuntimeError('Run without -O. Evidence verification requires assertions.')
os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
HERE=Path(__file__).resolve().parent
if sys.flags.isolated:
    # Historical -I invocation. Resolve local modules from the script directory.
    raise SystemExit(subprocess.call([sys.executable, "-E", "-s", __file__, *sys.argv[1:]]))
import numpy as np
import twins,replicate,replay,diagnosis

def run(script,*args):
    result=subprocess.run([sys.executable,str(HERE/script),*map(str,args)],check=True,
                          stdout=subprocess.PIPE,text=True)
    print(script, 'OK',flush=True)
    return result.stdout

def check_versions():
    print(sys.version)
    for package in ('megumi-engine','numpy','scikit-learn','scipy','joblib','threadpoolctl'):
        print(package,version(package))
    assert version('megumi-engine')=='2.0.0rc24.dev6'

def raw(root,out,sample,compare_archive=True):
    a=34 if sample else 8500
    b=4 if sample else 800
    for name,n in [('network4',a),('blind2',b)]:
        missing=[j for j in range(n) if not (root/name/f'{j}.json').is_file()]
        if missing:raise FileNotFoundError(f'{name} missing {len(missing)} shards, first IDs {missing[:10]}')
    net=root/'network4'
    with np.load(HERE/'panel.npz') as z:
        check=z['worlds'].reshape(32,1024,57)
        for j,chunk in enumerate(check):
            item=json.loads((net/f'{j}.json').read_text())
            assert item['id']==j and item['n']==16384
            np.testing.assert_array_equal(chunk,np.array(item['rows']))
    shutil.copy2(HERE/'freeze.json',out)
    shutil.copy2(HERE/'twins-lock.json',out)
    replicate.source=net
    replicate.out=out
    replicate.collect(a)
    twins.here=out
    twins.root=root/'blind2'
    twins.collect(b)
    if sample or not compare_archive:
        return
    for file in ['replication.npz','twins-results.npz']:
        with np.load(HERE/file) as orig,np.load(out/file) as current:
            assert orig.files==current.files
            for key in orig.files:
                if orig[key].dtype.kind=='f':
                    np.testing.assert_allclose(orig[key],current[key],rtol=1e-12,atol=1e-12)
                else:
                    np.testing.assert_array_equal(orig[key],current[key])

    for name in ['replication.json','twins-summary.json']:
        replay.compare(replay.load(HERE/name),replay.load(out/name))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sample',action='store_true',help='test only; do not assert complete replication')
    p.add_argument('--raw',type=Path,help='results directory containing network4 and blind2')
    p.add_argument('--out',type=Path,help='new directory for raw reanalysis')
    p.add_argument('--statistics',action='store_true',help='skip SDK checks')
    args=p.parse_args()
    if bool(args.raw)!=bool(args.out):p.error('--raw and --out must be supplied together')
    if not args.statistics:check_versions()
    inputs=HERE.parent/'cross/calibration'
    with tempfile.TemporaryDirectory() as td:
        temp=Path(td)
        # Child processes never inherit the active research workspace as a data source.
        if not args.statistics:
            run('check.py')
            assert json.loads(run('verify.py'))==replay.load(HERE/'verified.json')
        run('replay.py',inputs)
        run('blind_check.py',*(() if args.sample else ('full',)))
        diagnosis.main(temp/'diagnosis.json')
        replay.compare(replay.load(temp/'diagnosis.json'),replay.load(HERE/'diagnosis.json'))
    if not args.sample:
        assert (HERE/'replication.npz').exists()
        with np.load(HERE/'replication.npz') as r:
            assert len(set(r['hashes']))==8468
    if args.raw:
        root=args.raw.resolve(strict=True)
        out=args.out.resolve()
        out.mkdir(parents=True,exist_ok=False)
        raw(root,out,args.sample)
    if args.statistics:
        print('AI and transfer statistics passed.')
        return
    print('Sample only passed.' if args.sample else 'Full archived R10 AI and transfer verification passed.')

if __name__=='__main__':main()


