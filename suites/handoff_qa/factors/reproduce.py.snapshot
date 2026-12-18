"""Python 3.11+. Run python trials/factors/reproduce.py from a checkout. No API."""
import subprocess,sys,statistics as st,random,csv
from forecast import ROOT,read,sha
if not __debug__:raise SystemExit('Assertions required')
expected=(ROOT/'test.sha256').read_text().strip()
if sha(ROOT/'test.json')!=expected:raise ValueError('test checksum')
args=[sys.executable,'-B',str(ROOT/'score.py')]
if '--engine' in sys.argv:args.append('--engine')
result=subprocess.run(args,check=True,stdout=subprocess.PIPE)
print(result.stdout.decode().strip())
# Supplementary contrasts. Resample question IDs, never treat cells as independent.
design={
    'long_minus_short': ('12_', '4_'),
    'dense_minus_sparse': ('_3_', '_1_'),
    'right_minus_wrong': ('_right_', '_wrong_'),
    'high_minus_low_if_right': ('_right_high','_right_low'),
    'high_minus_low_if_wrong': ('_wrong_high','_wrong_low'),
    'wrong_minus_neutral': ('_wrong_','_none_none'),
}
def effect(row,pattern):
    return st.mean(v['result']=='correct' for k,v in row['cells'].items() if pattern in k)
rng=random.Random(7634)
with (ROOT/'contrasts.csv').open('w',newline='') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow(['contrast','difference_pp','task_bootstrap_025','task_bootstrap_975'])
    for name,(a,b) in design.items():
        delta=[100*(effect(r,a)-effect(r,b)) for r in read('cal')]
        boot=sorted(sum(rng.choices(delta,k=len(delta)))/len(delta) for _ in range(2000))
        w.writerow([name,st.mean(delta),boot[49],boot[1949]])
print('PASS: paired contrasts')
unique={}
for split in ('cal','test'):
    for task in read(split):
        for group in ('cells','atoms'):
            for x in task.get(group,{}).values():
                unique[x['hash']]=x
print('Unique calls',len(unique),'peak USD',sum(x['tokens']+3*x['out'] for x in unique.values())*.30e-6)
with (ROOT/'results.csv').open() as f:
    rows=list(csv.DictReader(f))
for name in ('summary','schema','pointer','top3','top6'):
    group=[r for r in rows if r['protocol'].split('/')[0]==name]
    print(name,'mean predicted/observed',*(round(st.mean(float(r[k]) for r in group),5)
          for k in ('forecast','measured')))
