"""Supplementary, independent CPU control. Keep the precommitted GPU source untouched."""
from pathlib import Path
import subprocess,sys,json
import numpy as np

here=Path(__file__).parent
def replace(code,token,value):
    assert code.count(token)==1,token
    return code.replace(token,value)
def build():
    # Clone policy 9 with a random stage on the same probes as 9.
    # Clone 20 with random stage substitution on exactly the same EVSI triggers.
    s=(here/'network.cu').read_text().split('F void trial2')[0]
    s=replace(s,'int policy,Stats *st){','''int arm,Stats *st){
 int policy=arm==27?9:arm==28?20:arm;''')
    s=replace(s,'if(route==old)st->same++;','''if(arm==27||(arm==28&&route>=5))route=5+q.w%3;
    if(route==old)st->same++;''')
    s+="""
int main(void){
 int list[]={9,27,20,28,8,13};
 for(int i=0;i<2048;i++){
  U id=0x79000003U+4*i;
  World w=setup(id);
  printf("%u",id);
  int v[6]={0},probes[6]={0};
  for(int t=1;t<=256;t++){
   for(int j=0;j<6;j++){
    Stats st={0};
    v[j]+=simulate(id,t,w,list[j],&st);
    probes[j]=st.paid;
   }
   if(probes[0]!=probes[1]||probes[2]!=probes[3])return 9;
  }
  for(int j=0;j<6;j++)printf(",%d",v[j]);
  printf("\\n");
 }
 return 0;
}
"""
    path=Path('.megumi_runs/shadow.c')
    path.write_text(s)
    exe=path.with_suffix('.exe')
    subprocess.run([sys.executable,'-m','ziglang','cc',str(path),'-O3','-o',str(exe)],check=True)
    with (here/'shadow.csv').open('wb') as f:
        subprocess.run([str(exe)],stdout=f,check=True)
def check():
    a=np.loadtxt(here/'shadow.csv',delimiter=',')
    assert a.shape==(2048,7)
    for k in (1,3,5):
        v=(a[:,k]-a[:,k+1])/256000
        print(k,v.mean(),1.96*v.std(ddof=1)/len(v)**.5)
if __name__=='__main__':
    if 'build' in sys.argv:build()
    check()

