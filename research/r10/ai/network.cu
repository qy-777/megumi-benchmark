#include <stdio.h>
#include <stdlib.h>
#ifdef __CUDACC__
#include <cuda_runtime.h>
#define F __host__ __device__ inline
#else
#define F static inline
#endif
typedef unsigned U;
typedef unsigned long long L;
typedef struct {U x,y,z,w;} Quad;
// Philox4x32-10. Counter fields never packed by hashing.
F Quad rng(U key,U episode,U build,U node,U lane){
 U a=episode,b=build,c=node,d=lane,h=0;
 for(int i=0;i<10;i++){
  L l=0xd2511f53ULL*a,r=0xcd9e8d57ULL*c;
  a=(U)(r>>32)^b^key;b=(U)r;c=(U)(l>>32)^d^h;d=(U)l;
  key+=0x9e3779b9U;h+=0xbb67ae85U;
 }
 Quad out={a,b,c,d};return out;
}
enum {W=1024,S=16384,P=27,M=12,K=P+M,D=18};
typedef struct {
 int g,width,depth,life,cap,skill,alt,bias,wire,decode,shock,react,mode;
 int x,y,dis,ver,comp;
} World;
F int hit(U u,int p){return (int)(u>>22)<(p<0?0:p>1024?1024:p);}
F World setup(U id){
 Quad a=rng(id,0,0,0,0),b=rng(id,0,0,0,1),d=rng(id,0,0,0,2);
 World w;
 w.g=id%4;w.width=3+a.x%5+(w.g==3);w.depth=3+a.y%5+(w.g==3);
 w.life=4+a.z%21;w.cap=4+a.w%5;
 w.skill=30+b.x%340;w.alt=40+b.y%300;
 w.bias=20+b.z%520;w.wire=5+b.w%340;
 w.decode=10+d.x%290;w.shock=d.y%380;
 w.react=(int)(d.z%801)-400;w.mode=d.w%3;
 w.comp=20+(a.x>>8)%260;
 w.x=w.y=w.dis=w.ver=0;
 for(int i=0;i<32;i++){
  Quad r=rng(id,0,1,i,0);
  int bad=hit(r.x,w.skill);
  int first=bad&&!hit(r.y,w.bias);
  int last=first^hit(r.z,w.wire)^hit(r.w,w.decode);
  w.x+=first==bad;w.y+=last==bad;w.dis+=first!=last;
  w.ver+=!hit(rng(id,0,1,i,1).x,70+w.comp/3);
 }
 return w;
}
F U parents(int g,int j,int l,int width,U random){
 U self=1U<<j,next=1U<<((j+1)%width),hub=1U<<(l%width);
 if(g==0)return self;
 if(g==1)return self|hub;
 if(g==2)return self|next;
 return self|next|(1U<<(random%width));
}
F int arg3(int a,int b,int c){return a>=b&&a>=c?0:b>=c?1:2;}
typedef struct {int miss,same,changes,repair,rollback,paid,exhaust,adapt,spend;} Stats;
// Myopic value of a Bernoulli observation under an independent Beta prior.
// Utility proxy is improvement in layer fidelity over a 20 percent threshold.
F int mx(int a,int b){return a>b?a:b;}
F int value(int a,int n,int other){
 int now=1024*a/n;
 int yes=1024*(a+1)/(n+1),no=1024*a/(n+1);
 return (a*mx(yes,other)+(n-a)*mx(no,other))/n-mx(now,other);
}
F int simulate(U id,U ep,World w,int policy,Stats *st){
 int total=0,nodes=w.width*w.depth;
 int base=w.y+3<w.x?1:w.x<28?2:0;
 int route=base,publicity=0,privateMask=0;
 int A=1,B=1,C=1,na=2,nb=2,nc=2;
 int wins=0,tests=0;
 for(int t=1;t<=w.life;t++){
  Quad q=rng(id,ep,t,100,0);
  int cash=w.cap*nodes, start=cash, shock=hit(q.x,w.shock);
  int old=route;
  if(policy<8)route=policy;
  if(policy>=24)route=4;
  if(policy==8)route=base;
  // 9 trace, 10 random, 11 direct A/B, 12 myopic, 13 sequential VOI
  // 14..17 paired removals, 18 passive learned counts, 19 paid hybrid
  int adaptive=policy>=13&&policy<=17;
  int uncertain=tests<2||abs(wins*2-tests)*abs(wins*2-tests)<4*tests;
  int probe=(policy>=9&&policy<=17)||policy==19;
  if(adaptive)probe=uncertain&&(w.life-t+1)*nodes>(8+tests)*3;
  if(policy==12)probe=t==1;
  if(policy==19)probe=t<=3;
  if(policy>=20&&policy<=23){
   int a=1024*A/na,b=1024*B/nb,c=1024*C/nc;
   int x=value(A,na,mx(205,mx(b,c)));
   int y=value(B,nb,mx(205,mx(a,c)));
   int z=value(C,nc,mx(205,mx(a,b)));
   probe=mx(x,mx(y,z))*(w.life-t+1)*nodes>8192;
   if(policy>=22)probe=t<=2;
  }
  if(probe){
   cash-=8;st->paid++;
   int subject=q.y%w.width;
   if(policy!=14){publicity=3;privateMask|=1<<subject;}
   if(hit(q.z,125)){st->miss++;}
   else{
    int a=0,b=0,c=0,ab=0;
    for(int i=0;i<4;i++){
     Quad r=rng(id,ep,t,101+i,0);
     // Known defective canary, logged after expression, relay and decode.
     int first=!hit(r.x,w.bias-(privateMask>>subject&1)*w.react);
     int second=first^hit(r.y,w.wire);
     int last=second^hit(r.z,w.decode);
     a+=!first;b+=first!=second;c+=last!=second;
     ab+=hit(r.w,w.skill+shock*300)-hit(rng(id,ep,t,101+i,1).x,w.alt);
    }
    A+=a;B+=b;C+=c;na+=4;nb+=4;nc+=4;
    if(policy==10||policy==21||policy==23)route=q.w%4;
    else if(policy==20||policy==22){
     int x=1024*A/na,y=1024*B/nb,z=1024*C/nc;
     route=mx(x,mx(y,z))>205?5+arg3(x,y,z):base;
    }
    else if(policy==11)route=ab>0?2:0;
    else if(policy==12)route=5+arg3(a,b,c);
    else if(policy==9)route=5+arg3(A,B,C);
    else {
     int top=arg3(100*A/na,100*B/nb,100*C/nc);
     int risk=top==0?A*100/na:top==1?B*100/nb:C*100/nc;
     route=ab>1?2:risk>24?5+top:base;
    }
    if(route==old)st->same++;else st->changes++;
   }
  }
  if(policy==18&&t>1)route=5+arg3(100*A/na,100*B/nb,100*C/nc);
  int solo=route==4,alt=route<4&&(route&2),verify=route<4&&(route&1);
  U prev=0;
  int good=0,detected=0,inspected=0;

  for(int l=0;l<w.depth;l++){
   U next=0;
   for(int j=0;j<w.width;j++){
    int k=l*w.width+j;
    Quad r=rng(id,ep,t,k,0),v=rng(id,ep,t,k,1),u=rng(id,ep,t,k,2);
    U dep=parents(w.g,j,l,w.width,u.x);
    int inherited=(prev&dep)!=0;
    int fee=solo?(policy==24?2:3):3+!!alt+!!verify+(route>=5);
    int active=route;
    if(cash<fee&&!solo){fee=3;active=0;}
    if(cash<fee){next|=1U<<j;st->exhaust++;continue;}
    cash-=fee;
    int expert=active==2||active==3;
    int audit=active==1||active==3;
    int shared=shock&&!expert&&!solo&&policy!=15;
    // One worker handles one lane per stage. The solo handles all lanes.
    int load=l*(solo?w.width:1);
    int excess=load>6?load-6:0;
    int pressure=policy==24||policy==25?120:policy==26?0:excess*14;
    int compressed=l>0&&hit(r.w,w.comp+pressure);
    if(compressed&&(audit||solo)&&cash>0){cash--;compressed=hit(v.w,45+((policy==24||policy==25)?0:pressure/2));}
    int skill=solo?130:expert?w.alt:w.skill+(j%3-1)*45;
    int flaw=compressed||hit(r.x,skill+shared*360);
    int observed=(privateMask>>j&1)?2:publicity>0;
    int bias=w.bias-observed*w.react/2;
    if(observed&&flaw)st->adapt++;
    int first=flaw&&!hit(r.y,bias);
    int middle=first^hit(r.z,w.wire+shared*150);
    int last=middle^hit(v.x,w.decode);
    if(w.mode==1&&shared)middle=last=0;
    if(w.mode==2&&observed&&hit(u.y,230))last=1;
    int flag=last;
    if(active==5)flag=flaw^(first^last);
    if(active==6)flag=first^(middle^last);
    if(active==7)flag=middle;
    if(solo||audit)flag=(flaw||inherited)^hit(v.y,70+w.comp/3);
    if(flag&&cash>=2){
     cash-=2;st->repair++;inspected++;
     detected+=flaw||inherited;
     // Public postmortem reveals the inspected chain, including false positives.
     if(policy!=16&&policy<20){
      A+=first!=flaw;B+=middle!=first;C+=last!=middle;na++;nb++;nc++;
     }
     if(policy!=14){privateMask|=1<<j;publicity=2;}
     if(inherited&&cash>=3&&policy!=17){
      cash-=3;st->rollback++;
      if(!hit(u.z,180))inherited=0;
     }
     flaw=hit(v.z,solo?115:expert?w.alt/2:w.skill/2);
    }
    int wrong=flaw||inherited;
    next|=(U)wrong<<j;good+=!wrong;
   }
   prev=next;
  }
  int delivered=0;
  for(int j=0;j<w.width;j++)delivered+=!(prev>>j&1);
  total+=400*good/nodes+600*delivered/w.width-180*(start-cash)/(6*nodes);
  st->spend+=start-cash;
  if(probe){tests++;wins+=2*detected>inspected;}
  if(publicity>0)publicity--;
  if(t%4==0)privateMask=0;
 }
 return total/w.life;
}
F void trial2(U id,U ep,World w,int *out){
 int best=-999;
 for(int p=0;p<P;p++){
  Stats st={0};
  int y=simulate(id,ep,w,p,&st);
  out[p]=y;if(y>best)best=y;
  if(p==13){
   out[P]=st.miss;out[P+1]=st.same;out[P+2]=st.changes;
   out[P+3]=st.repair;out[P+4]=st.rollback;out[P+5]=st.paid;
   out[P+6]=st.exhaust;out[P+7]=st.adapt;out[P+8]=st.spend;
   out[P+9]=st.changes>0&&y<=out[8];
   out[P+10]=st.changes>0&&y>out[8];
  }
 }
 out[P+11]=best;
}
#ifdef __CUDACC__
__global__ void network(int *out,U shard){
 int c=blockIdx.x%W;
 U id=shard*W+c+0x50000000U;
 World w=setup(id);
 int tot[K]={0};
 for(int i=(blockIdx.x/W)*blockDim.x+threadIdx.x;i<S;i+=16*blockDim.x){
  int y[K];trial2(id,i+1,w,y);
  for(int j=0;j<K;j++)tot[j]+=y[j];
 }
 for(int j=0;j<K;j++)atomicAdd(out+c*K+j,tot[j]);
}
#endif
int main(int argc,char **argv){
 if(argc!=2)return 2;
 U shard=atoi(argv[1]);
 Quad test=rng(0,0,0,0,0);
 if(test.x!=0x6627e8d5U||test.y!=0xe169c58dU||test.z!=0xbc57ac4cU||test.w!=0x9b00dbd8U)return 6;
 int out[W*K]={0};
#ifdef __CUDACC__
 int *dev;
 if(cudaMalloc(&dev,sizeof(out)))return 3;
 if(cudaMemset(dev,0,sizeof(out)))return 3;
 network<<<W*16,128>>>(dev,shard);
 if(cudaMemcpy(out,dev,sizeof(out),cudaMemcpyDeviceToHost))return 4;
 cudaFree(dev);
#else
 for(int c=0;c<(getenv("ALL")?W:1);c++){
  World w=setup(shard*W+c+0x50000000U);
  for(int i=1;i<=S;i++){
   int y[K];trial2(shard*W+c+0x50000000U,i,w,y);
   for(int j=0;j<K;j++)out[c*K+j]+=y[j];
  }
 }
#endif
 printf("{\"id\":%u,\"n\":%d,\"rows\":[",shard,S);
 for(int c=0;c<W;c++){
  World w=setup(shard*W+c+0x50000000U);
  int fields[]={w.g,w.width,w.depth,w.life,w.cap,w.skill,w.alt,w.bias,w.wire,w.decode,w.shock,w.react,w.mode,w.x,w.y,w.dis,w.ver,w.comp};
  printf("%s[",c?",":"");
  for(int j=0;j<18;j++)printf("%d,",fields[j]);
  for(int j=0;j<K;j++)printf("%d%s",out[c*K+j],j==K-1?"]":",");
 }
 printf("]}\n");
 return 0;
}



