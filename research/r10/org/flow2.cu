#include <stdio.h>
#include <stdlib.h>
#ifdef __CUDACC__
#define F __host__ __device__ inline
#else
#define F inline
#endif
#ifndef N
#define N 32768
#endif
#ifndef H
#define H 1024
#endif
typedef unsigned U;

// Random123 Philox4x32-10, all-zero key; domains in counter coordinates.
struct Key{U id, sample, tick, lane;};
F U word(Key k,U c){
 U a=k.id,b=k.sample,h=k.tick,d=64*k.lane+c/4,u=0,v=0;
 for(int round=0;round<10;round++){
   unsigned long long z=0xD2511F53ull*a,w=0xCD9E8D57ull*h;
   a=U(w>>32)^b^u;b=U(w);h=U(z>>32)^d^v;d=U(z);
   u+=0x9E3779B9u;v+=0xBB67AE85u;
 }
 return c%4==0?a:c%4==1?b:c%4==2?h:d;
}
F int draw(Key k,U c){return (word(k,c)*1000ull)>>32;}
F int size8(int m){int n=0;for(;m;m&=m-1)n++;return n;}
F int first(int m){int i=0;while(!(m&1)){m>>=1;i++;}return i;}
F int low(int a,int b){return a<b?a:b;}
enum {BASE,FIX,FLAT,LAYER,DELEG,VETO,DOUBLE,SHIFT,DEDUP,LOAD,EXPERT,
 AUDIT,BLIND,STATIC,STATICCHECK,INVADE,NOLEARN,HEAL,CALM,CALMHEAL,
 SERIAL,BROAD,JOINT,QUIET,TRACE,NO_SHOCK_FIXED,STABILIZE,INV_STATIC,NO_TRACE,FREEZE_TRACE,NO_SIGN,PARALLEL,ARMS};
enum {NET,ARR,DONE,OK,WAIT,CASH,JOIN,EXIT,SPLIT,MERGE,MOVE,TEAMS,MAXTEAM,
 REFER,OVERRIDE,VETOED,LIED,CHECK,CAUGHT,FIRSTQ,LASTQ,SWITCH,INVEND,
 EARLY,CRISIS,AFTER,LATE,REFUSED,PIVOT,DEV,WORK,REPEAT,AGE,REACT,INVAREA,PERSISTS,LEAD,OUTAGE,M};
struct Row {int v[M];};
struct Env{int x[12];};
F Env environment(int id){
 int b=id/4,d=id%4;
 Key key={U((b%8==7?b-7:b)*4+d),0,0,0};
 Env e;
 for(int i=0;i<12;i++)e.x[i]=draw(key,i);
 e.x[11]=(b%8==6?2:e.x[11]%2);
 return e;
}
struct Pop{
 int skill[8],quality[8],rep[8],team[8],style[8],profit[8];
 F int value(int i,int mask,int friction){
   int cover=0,trust=0,n=size8(mask);
   for(int j=0;j<8;j++)if(mask>>j&1){
    cover|=1<<skill[j];trust+=rep[j];
   }
   return 32*size8(cover)+trust/n-(3+friction/90)*n+((i==first(mask))?7:0);
 }
 F void revise(Key r,int f,int *o,bool freeze){
  int i=draw(r,1)%8,j=draw(r,2)%8,a=team[i],b=team[j],k=draw(r,3)%4;
  int part=1<<i,dest=0,event=EXIT;
  if(k==1){
    if(a==b)return;
    dest=b;event=size8(a)==1?JOIN:MOVE;
  }
  if(k==2){
    if(size8(a)<4)return;
    part=(word(r,64)&a)|part;
    if(size8(part)<2||size8(a^part)<2)return;
    event=SPLIT;
  }
  if(k==3){
    if(a==b||size8(a)<2||size8(b)<2)return;
    part=a;dest=b;event=MERGE;
  }
  int pool=part|dest;
  if(pool==a)return;
  int gain=10000;
  for(int h=0;h<8;h++)if(pool>>h&1)
    gain=low(gain,value(h,pool,f)-value(h,team[h],f));
  if(gain<=1){o[REFUSED]++;return;}
  o[DEV]+=gain;
  if(freeze)return;
  o[event]++;
  for(int h=0;h<8;h++)if(pool>>h&1)team[h]=pool;else if(a>>h&1)team[h]=a^part;
 }
};
F int signal(Key key,int i,int truth,int domain,int shared,int strength,const Pop &p){
 int noise=draw(key,20+(shared>>i&1?8:i));
 return truth^(noise>=p.quality[i]+(p.skill[i]==domain?strength:0));
}
F Row simulate(int id,int s,int arm,int horizon){
 Env env=environment(id);int *x=env.x,d=id%4;
 Key seed={U(id),U(s),0,1};
 Pop p;Row z={};int *o=z.v;
 int q[3]={},money=12,trace=0,shared=0,load[8]={};
 for(int i=0;i<8;i++){
  p.skill[i]=draw(seed,10+i)%3;p.quality[i]=510+draw(seed,20+i)/5;
  p.rep[i]=50;p.team[i]=d==0?(1<<i):d==1?255:(i<4?15:240);
  p.style[i]=d==2?0:(draw(seed,30+i)<x[6]);p.profit[i]=0;
  if(draw(seed,40+i)<x[2])shared|=1<<i;
 }
 for(int t=0;t<horizon;t++){
  Key r={U(id),U(s),U(t+1),0};
  bool shock=t>=horizon/2&&t<5*horizon/8&&arm!=CALM&&arm!=CALMHEAL&&arm!=NO_SHOCK_FIXED&&d==3;
  bool heal=(arm==HEAL||arm==CALMHEAL)&&t>=5*horizon/8;
  if(t==horizon/4&&(arm==INVADE||arm==INV_STATIC))p.style[0]=1;
  if(!(t%8))p.revise(r,x[9],o,arm==FIX||arm==NO_SHOCK_FIXED||arm==STABILIZE);
  if(t>=horizon/4)for(int j=0;j<8;j++)o[INVAREA]+=p.style[j];
  int groups=0,big=0;
  for(int i=0;i<8;i++){
   groups+=first(p.team[i])==i;
   int n=size8(p.team[i]);if(n>big)big=n;
   if(!(t%16))load[i]/=2;
  }
  o[AGE]+=groups==1;o[TEAMS]+=groups;o[MAXTEAM]+=big;
  int pay=0,busy=0,attention=1+(x[10]>500),spent=0;
  money=low(24,money+2+(draw(r,4)<x[5])+(!shock&&draw(r,5)<x[5]));
  for(int i=0;i<3;i++)if(draw(r,6+i)<250+x[3]/2+(shock?200:0)){
    q[i]++;o[ARR]++;
  }
  for(int l=0;l<(arm==DOUBLE?4:2)&&money>=2;l++){
   Key key={U(id),U(s),U(t+1),U(l+1)};
   int a=draw(key,10)%3;
   for(int j=0;j<3;j++)if(q[j]>q[a])a=j;
   if(!q[a])break;
   int owner=draw(key,11)%8,mask=p.team[owner],boss=first(mask);
   if(x[11]==1)mask&=(1<<owner)|(1<<boss)|(1<<((owner+1)%8));
   if(x[11]==2)mask&=(1<<owner)|(1<<boss)|(1<<(owner^4));
   int best=-100000,i=-1;
   for(int j=0;j<8;j++)if((mask&~busy)>>j&1){
    int score=arm==LOAD?-load[j]*1000+p.rep[j]:
     (arm==EXPERT||arm==JOINT)?p.quality[j]+(p.skill[j]==a?x[4]/4:0)-(arm==JOINT?load[j]*8:0):
     p.rep[j]+(p.skill[j]==a?35:0);
    if(score>best){best=score;i=j;}
   }
   if(i<0)continue;
   busy|=1<<i;load[i]++;q[a]--;o[DONE]++;money-=2;spent+=2;
   int truth=draw(key,12)<500;
   int raw=signal(key,i,truth,a,shared,x[4]/4,p);
   bool respond=arm!=STATIC&&arm!=STATICCHECK&&arm!=FREEZE_TRACE;
   bool tempted=p.style[i]&&!raw&&draw(key,13)<x[6];
   o[REACT]+=tempted&&trace&&respond&&arm!=QUIET;
   bool lie=arm!=QUIET&&p.style[i]&&(!respond||!trace)&&raw==0&&draw(key,13)<x[6];
   int msg=raw|lie;o[LIED]+=lie;o[FIRSTQ]+=raw==truth;
   bool local=i==boss||arm==NO_SIGN||draw(key,14)<x[1]||arm==DELEG||!attention;
   int finalbit=msg;
   if(!local){
    attention--;o[REFER]++;
    int report=msg^(draw(key,15)<x[0]/6)^(draw(key,16)<x[7]/5+shock*180)^(draw(key,17)<x[8]/6);
    if(arm==LAYER)report^=draw(key,18)<x[7]/5;
    if(arm==PARALLEL&&!(busy>>boss&1))attention++;
    int judge=signal(key,boss,truth,a,shared,x[4]/4,p);
    bool repeat=(shared>>i&1)&&(shared>>boss&1);o[REPEAT]+=repeat;
    bool senior=p.quality[boss]+(p.skill[boss]==a?x[4]/4:0)>=
                p.quality[i]+(p.skill[i]==a?x[4]/4:0)-x[7]/5;
    if(arm==SHIFT)senior=p.skill[boss]==a&&p.skill[i]!=a;
    if(arm==VETO){senior=judge==0;o[VETOED]+=senior&&report;}
    if(arm==FLAT){senior=false;report=msg;}
    finalbit=senior?judge:report;
    if(arm==BROAD||((arm==DEDUP||arm==JOINT)&&repeat)){
     int alt=-1,score=-1;
     for(int j=0;j<8;j++)if((mask&~busy)>>j&1&&j!=boss&&!(shared>>j&1)){
      int y=p.quality[j]+(p.skill[j]==a?x[4]/4:0);
      if(score<y){score=y;alt=j;}
     }
     if(alt>=0&&money){
      int extra=signal(key,alt,truth,a,shared,x[4]/4,p);
      busy|=1<<alt;spent++;money--;
      finalbit=arm==BROAD?(extra+report+judge>=2):extra;
     }
    }
    o[OVERRIDE]+=finalbit!=report;o[PIVOT]+=finalbit!=msg;
   }
   bool want=arm==AUDIT||arm==STATICCHECK||arm==TRACE||arm==NO_TRACE||arm==FREEZE_TRACE||heal;
   bool inspect=(want||((arm!=BLIND&&arm!=STATIC)&&draw(key,19)<100))&&money;
   if(inspect){
    o[CHECK]++;spent++;money--;if(arm!=NO_TRACE)trace=4;
    if(arm!=TRACE&&arm!=FREEZE_TRACE){
     o[CAUGHT]+=lie;finalbit=raw;
     if(lie){p.rep[i]/=2;p.profit[i]-=40;money=low(24,money+1);}
    }
   }
   int ok=finalbit==truth;
   pay+=ok?100:-50;o[OK]+=ok;
   o[LASTQ]+=ok;
   p.profit[i]+=ok*20-8+lie*(x[6]/50);
   p.rep[i]=(7*p.rep[i]+100*ok)/8;
   if(arm==SERIAL&&!local)break;
  }
  if(trace)trace--;
  if(t%16==15){
   int i=draw(r,50)%8,j=draw(r,51)%8;
   if(arm!=NOLEARN&&arm!=INV_STATIC&&p.profit[i]+2<p.profit[j]){
    o[SWITCH]+=p.style[i]!=p.style[j];p.style[i]=p.style[j];
   }
   for(int h=0;h<8;h++)p.profit[h]/=2;
  }
  o[OUTAGE]+=money<2;
  int queue=q[0]+q[1]+q[2];o[WAIT]+=queue;o[CASH]+=spent;o[WORK]+=size8(busy);
  pay-=spent*6+low(queue,50);
  o[NET]+=pay;o[t<horizon/2?EARLY:t<5*horizon/8?CRISIS:t<3*horizon/4?AFTER:LATE]+=pay;
 }
 for(int i=0;i<8;i++){
  o[INVEND]+=p.style[i];o[LEAD]+=p.style[i]&&(first(p.team[i])==i);
 }
 o[PERSISTS]=o[INVEND]>0;
 return z;
}

#ifdef __CUDACC__
__global__ void launch(Row *out,int id,int arm){
 int i=blockDim.x*blockIdx.x+threadIdx.x;
 if(i<N)out[i]=simulate(id,i,arm,H);
}
#define TRY(a) if((a)!=cudaSuccess)return 2
#endif
int main(int argc,char **argv){
 if(argc!=2)return 1;
 Key zero={};
 if(word(zero,0)!=0x6627e8d5u||word(zero,1)!=0xe169c58du||
    word(zero,2)!=0xbc57ac4cu||word(zero,3)!=0x9b00dbd8u)return 3;
 int id=atoi(argv[1]);Env e=environment(id);
 Row *buf=(Row*)malloc(N*sizeof(Row));
#ifdef __CUDACC__
 Row *dev;TRY(cudaMalloc(&dev,N*sizeof(Row)));
#endif
 printf("{\"id\":%d,\"n\":%d,\"h\":%d,\"x\":[",id,N,H);
 for(int j=0;j<12;j++)printf("%s%d",j?",":"",e.x[j]);
 printf("],\"rows\":[");
 int *base=(int*)malloc(N*sizeof(int));
 for(int a=0;a<ARMS;a++){
#ifdef __CUDACC__
  launch<<<(N+127)/128,128>>>(dev,id,a);
  TRY(cudaMemcpy(buf,dev,N*sizeof(Row),cudaMemcpyDeviceToHost));
#else
  for(int i=0;i<N;i++)buf[i]=simulate(id,i,a,H);
#endif
  long long sum[M]={},sq=0;
  for(int i=0;i<N;i++){
   for(int j=0;j<M;j++)sum[j]+=buf[i].v[j];
   if(!a)base[i]=buf[i].v[NET];
   long long delta=buf[i].v[NET]-base[i];sq+=delta*delta;
  }
  printf("%s[",a?",":"");
  for(int j=0;j<M;j++)printf("%lld,",sum[j]);
  printf("%lld,%d]",sq,buf[0].v[NET]);
 }
 puts("]}");
#ifdef __CUDACC__
 TRY(cudaFree(dev));
#endif
 free(base);
 free(buf);
 return 0;
}


