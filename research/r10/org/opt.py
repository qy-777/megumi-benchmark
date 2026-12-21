"""Generate extra CPU treatments as a patch of the frozen local transition."""
from pathlib import Path
s=Path('flow2.cu').read_text().split('#ifdef __CUDACC__\n__global__')[0]

def edit(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)

edit('PARALLEL,ARMS','''PARALLEL,FILTER,POST,INDEP,ASSIGN,DIRECT,MATCHPOST,OPEN,
 MATCHFILTER,STATICREP,ARMS''')
edit('OUTAGE,M','OUTAGE,Q0,Q1,Q2,Q3,AVAILABLE,GAIN,M')
edit('F Row simulate','''
// One-step public likelihood. Raw accuracy is in thousandths. The unknown
// style is marginalized under its initial prevalence (a potentially wrong prior).
F int posterior(int report,int judge,int rp,int jp,bool repeat,double flip,double lie){
 double odds[2]={};
 double r=rp*.001,j=jp*.001;
 for(int truth=0;truth<=1;truth++){
   double both=repeat?low(rp,jp)*.001:r*j;
   double mass=truth==judge?j:1-j;
   double correct=truth==judge?both:r-both;
   double pos=truth?correct:mass-correct;
   pos+=(mass-pos)*lie;
   pos=pos*(1-flip)+(mass-pos)*flip;
   odds[truth]=report?pos:mass-pos;
 }
 return odds[1]>odds[0];
}
F int eligible(int owner,int graph,const Pop &p){
 int m=p.team[owner],boss=first(m);
 if(graph==1)m&=(1<<owner)|(1<<boss)|(1<<((owner+1)%8));
 if(graph==2)m&=(1<<owner)|(1<<boss)|(1<<(owner^4));
 return m;
}
F int opportunity(const Pop &p,int pool,int f){
 int gain=1000;
 for(int i=0;i<8;i++)if(pool>>i&1){
  Pop b=p;
  gain=low(gain,b.value(i,pool,f)-b.value(i,b.team[i],f));
 }
 return gain;
}
F Row simulate''')
edit('  if(!(t%8))p.revise(r,x[9],o,arm==FIX||arm==NO_SHOCK_FIXED||arm==STABILIZE);','''
  if(!(t%8)){
   int start=p.team[0];int total=0;
   for(int j=JOIN;j<=MOVE;j++)total-=o[j];
   p.revise(r,x[9],o,arm==FIX);
   for(int j=JOIN;j<=MOVE;j++)total+=o[j];
   o[Q0+4*t/horizon]+=total;
  }''')
edit('   if(i<0)continue;', '''
   if(arm>=ASSIGN&&arm<=MATCHFILTER){
    if(arm==OPEN)mask=255;
    int m2=0,second=0;
    if(l==0&&money>=4){
     int left[3]={q[0],q[1],q[2]};left[a]--;
     Key next={U(id),U(s),U(t+1),2};
     second=draw(next,10)%3;
     for(int j=0;j<3;j++)if(left[j]>left[second])second=j;
     if(left[second])m2=arm==OPEN?255:eligible(draw(next,11)%8,x[11],p);
    }
    best=-1;i=-1;
    for(int j=0;j<8;j++)if((mask&~busy)>>j&1){
      int quality=p.quality[j]+(p.skill[j]==a?x[4]/4:0);
      int extra=0;
      for(int k=0;k<8;k++)if(k!=j&&(m2>>k&1)){
        int score=p.quality[k]+(p.skill[k]==second?x[4]/4:0);
        if(score>extra)extra=score;
      }
      if(quality+extra>best){best=quality+extra;i=j;}
    }
   }
   if(i<0)continue;''')
edit('arm==DELEG||!attention', 'arm==DELEG||arm==DIRECT||!attention')
edit('    o[OVERRIDE]', '''
    if(arm==POST||arm==INDEP||arm==FILTER||arm==MATCHFILTER||arm==MATCHPOST||arm==OPEN){
     double flip=.5*(1-(1-.002*(x[0]/6))*(1-.002*(x[7]/5+shock*180))*(1-.002*(x[8]/6)));
     double prior=(d==2||trace)?0:x[6]*x[6]*.000001;
     int rp=p.quality[i]+(p.skill[i]==a?x[4]/4:0);
     int jp=p.quality[boss]+(p.skill[boss]==a?x[4]/4:0);
     if(repeat&&(arm==FILTER||arm==MATCHFILTER)){
      double reliability=.5+(rp*.001-.5)*(1-2*flip)*(1-prior);
      finalbit=reliability>jp*.001?report:judge;
     }else finalbit=posterior(report,judge,rp,jp,repeat&&arm!=INDEP,flip,prior);
    }
    o[OVERRIDE]''')
edit('   if(arm==SERIAL&&!local)break;', '   if(arm==STATICREP)p.rep[i]=50;')
edit(' o[PERSISTS]=o[INVEND]>0;', '''
 // Exhaust the distinct candidate pools reachable via the proposal protocol.
 bool seen[256]={};
 for(int j=0;j<8;j++){
   int a=p.team[j];seen[1<<j]=true;
   for(int k=0;k<8;k++)if(p.team[k]!=a){
    seen[(1<<j)|p.team[k]]=true;
    if(size8(a)>=2&&size8(p.team[k])>=2)seen[a|p.team[k]]=true;
   }
   if(j==first(a)&&size8(a)>=4)
    for(int m=(a-1)&a;m;m=(m-1)&a)if(size8(m)>=2&&size8(a^m)>=2)seen[m]=true;
 }
 for(int m=1;m<256;m++)if(seen[m]){
   int improvement=opportunity(p,m,x[9]);
   if(improvement>1){o[AVAILABLE]=1;if(o[GAIN]<improvement)o[GAIN]=improvement;}
 }
 o[PERSISTS]=o[INVEND]>0;''')
s+='''
int main(int argc,char** argv){
 if(argc!=3)return 1;
 int arms[]={BASE,EXPERT,FILTER,POST,INDEP,ASSIGN,DIRECT,MATCHPOST,OPEN,MATCHFILTER,STATICREP};
 for(int id=atoi(argv[1]);id<atoi(argv[2]);id++){
  long long sum[11][M]={},squares[11]={};int witness=0;
  for(int t=0;t<N;t++){
    int baseline=0;
    for(int a=0;a<11;a++){
      Row out=simulate(id,t,arms[a],H);
      if(!a)baseline=out.v[NET];
      if(!t&&!a)witness=baseline;
      long long diff=out.v[NET]-baseline;
      squares[a]+=diff*diff;
      for(int j=0;j<M;j++)sum[a][j]+=out.v[j];
    }
  }
  for(int a=0;a<11;a++){
    printf("%d,%d,%d",id,arms[a],witness);
    for(int j=0;j<M;j++)printf(",%lld",sum[a][j]);
    printf(",%lld\\n",squares[a]);
  }
  fflush(stdout);
 }
 return 0;
}
'''
Path('opt.cpp').write_text(s)
