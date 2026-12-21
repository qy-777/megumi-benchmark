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
enum {FAMILIES=256,STATES=24,ARMS=25,EP=262144,ROWS=FAMILIES*STATES};
typedef struct{
 int graph,width,depth,horizon,limit,low,mid,high,delta,copy0,copy1,defect,burst,tool;
} Frame;
F Frame frame(U key){
 Quad a=rng(key,0,0,0,0),b=rng(key,0,0,0,1),c=rng(key,0,0,0,2),d=rng(key,0,0,0,3);
 int type=key%4;
 Frame f={type,3+(int)(a.x%4)+(type==3),3+(int)(a.y%4)+(type==3),
    2+(int)(a.z%12),36+(int)(a.w%23),
    12+(int)(b.x%60),85+(int)(b.y%90),190+(int)(b.z%200),
    64+(int)(b.w%210),10+(int)(c.x%190),620+(int)(c.y%380),
    100+(int)(c.z%500),10+(int)(c.w%340),10+(int)(d.x%160)};
 return f;
}
F int event(U u,int p){return (int)(u>>22)<p;}
F int clip(int x){return x<0?0:x>1024?1024:x;}
F int getrate(Frame f,int j){return j==0?f.low:j==1?f.mid:f.high;}
F U getdraw(Quad q,int j){return j==0?q.x:j==1?q.y:q.z;}
// Random tape indexed by error rank, yielding identical unassisted terminal bits.
F int endpoint(Quad q,int i,int j,int k,int a,int b,int c,int repair){
 return ((repair!=1)&&event(getdraw(q,i),a))^
        ((repair!=2)&&event(getdraw(q,j),b))^
        ((repair!=3)&&event(getdraw(q,k),c));
}
F int episode(U key,Frame f,int state,int arm,int ep){
 int perm=state/4,i=perm/2,j=(i+1+perm%2)%3,k=3-i-j;
 int duplicate=(state&2)?f.copy1:f.copy0;
 int menu=arm/5,act=arm%5,charged=menu?menu>2?16:8:0;
 int reaction=(menu==2||menu==4)?(state&1?f.delta:-f.delta):0;
 int a=clip(getrate(f,i)+reaction),b=getrate(f,j),c=getrate(f,k);
 int nodes=f.width*f.depth;
 int start=f.horizon*nodes*f.limit/10;
 int cash=start-charged;
 int sum=0;
 for(int t=1;t<=f.horizon;t++){
  U prev=0;
  int good=0;
  int common=event(rng(key,ep,t,100,0).x,f.burst);
  for(int l=0;l<f.depth;l++){
   U next=0;
   for(int h=0;h<f.width;h++){
    int node=l*f.width+h;
    int fee=3+(act>0);
    if(cash<fee){next|=1U<<h;continue;}
    cash-=fee;
    Quad x=rng(key,ep,t,node,0),y=rng(key,ep,t,node,1);
    U dep=1U<<h;
    if(f.graph==1)dep|=1U<<(l%f.width);
    if(f.graph>=2)dep|=1U<<((h+1)%f.width);
    if(f.graph==3)dep|=1U<<(y.y%f.width);
    int inherited=(prev&dep)!=0;
    int bad=inherited||event(x.w,f.defect+common*230);
    int err=endpoint(x,i,j,k,a,b,c,act);
    if(act==4&&!event(y.x,duplicate)){
     Quad other=rng(key,ep,t,node,2);
     int err2=endpoint(other,i,j,k,a,b,c,0);
     if(err!=err2&&cash>0){cash--;err=event(y.z,f.tool);}
    }
    int alert=bad^err;
    if(alert&&cash>=2){
     cash-=2;
     bad=event(y.w,inherited?145:55);
    }
    good+=!bad;
    next|=(U)bad<<h;
   }
   prev=next;
  }
  int delivered=0;
  for(int h=0;h<f.width;h++)delivered+=!(prev>>h&1);
  sum+=350*good/nodes+650*delivered/f.width;
 }
 return (sum-(start-cash)*25/nodes)/f.horizon;
}
F U history(U key,Frame f,int state){
 int perm=state/4,i=perm/2,j=(i+1+perm%2)%3,k=3-i-j;
 U bits=0;
 for(int n=0;n<32;n++){
  Quad x=rng(key,0,1,n,0);
  bits|=(U)endpoint(x,i,j,k,getrate(f,i),getrate(f,j),getrate(f,k),0)<<n;
 }
 return bits;
}
// Collapse algebraically identical treatments before launching. Independently
// rerun the untreated arm for every twin to check the matching condition.
int signature(int state,int arm){
 int p=state/4,i=p/2,j=(i+1+p%2)%3,k=3-i-j;
 int action=arm%5,m=arm/5;
 if(!arm)return -state-1;
 int spent=m==0?0:m<=2?1:2;
 int change=(m==2||m==4)&&action!=1?1+i*2+(state&1):0;
 int dropped=action==1?1+i:action==2?1+j:action==3?1+k:0;
 int copy=action==4?1+((state>>1)&1):0;
 return ((spent*7+change)*4+dropped)*3+copy;
}
enum {UNIQUE=101};
int canonical(int *map,int *rep){
 int n=0;
 for(int t=0;t<STATES*ARMS;t++){
  int sig=signature(t/ARMS,t%ARMS),r=0;
  while(r<n&&sig!=signature(rep[r]/ARMS,rep[r]%ARMS))r++;
  if(r==n){
   if(n>=UNIQUE)return -1;
   rep[n++]=t;
  }
  map[t]=r;
 }
 return n;
}
#ifdef __CUDACC__
__constant__ int compact[UNIQUE];
__global__ void blind(int *out,U shard){
 int task=blockIdx.x%(FAMILIES*UNIQUE),t=compact[task%UNIQUE];
 U key=0x60000000U+shard*FAMILIES+task/UNIQUE;
 Frame f=frame(key);
 int subtotal[2]={0,0};
 for(int ep=blockIdx.x/(FAMILIES*UNIQUE)*blockDim.x+threadIdx.x;ep<EP;ep+=blockDim.x*8){
  subtotal[ep&1]+=episode(key,f,t/ARMS,t%ARMS,ep+1);
 }
 for(int j=0;j<2;j++)atomicAdd(out+2*task+j,subtotal[j]);
}
#endif
int main(int argc,char **argv){
 if(argc!=2)return 2;
 U shard=atoi(argv[1]);
 int rep[UNIQUE],map[STATES*ARMS],out[FAMILIES*UNIQUE*2]={0};
 if(canonical(map,rep)!=UNIQUE)return 6;
#ifdef __CUDACC__
 int *dev;
 if(cudaMalloc(&dev,sizeof(out)))return 3;
 if(cudaMemset(dev,0,sizeof(out)))return 4;
 if(cudaMemcpyToSymbol(compact,rep,sizeof(rep)))return 7;
 blind<<<FAMILIES*UNIQUE*8,128>>>(dev,shard);
 if(cudaMemcpy(out,dev,sizeof(out),cudaMemcpyDeviceToHost))return 5;
 cudaFree(dev);
#else
 for(int r=0;r<(getenv("ALL")?FAMILIES:1);r++){
  U key=0x60000000U+shard*FAMILIES+r;
  Frame f=frame(key);
  for(int t=0;t<STATES*ARMS;t++)
   for(int e=1;e<=8;e++)
    if(episode(key,f,t/ARMS,t%ARMS,e)!=episode(key,f,rep[map[t]]/ARMS,rep[map[t]]%ARMS,e))return 8;
  for(int u=0;u<UNIQUE;u++)
   for(int e=0;e<EP;e++)out[2*(r*UNIQUE+u)+(e&1)]+=episode(key,f,rep[u]/ARMS,rep[u]%ARMS,e+1);
 }
#endif
 printf("{\"id\":%u,\"n\":%d,\"map\":[",shard,EP);
 for(int j=0;j<STATES*ARMS;j++)printf("%s%d",j?",":"",map[j]);
 printf("],\"rows\":[");
 for(int r=0;r<FAMILIES;r++){
  U key=0x60000000U+shard*FAMILIES+r;
  Frame f=frame(key);
  int fields[]={f.graph,f.width,f.depth,f.horizon,f.limit,f.low,f.mid,f.high,f.delta,f.copy0,f.copy1,f.defect,f.burst,f.tool};
  printf("%s[",r?",":"");
  for(int j=0;j<14;j++)printf("%d,",fields[j]);
  U h=history(key,f,0);
  for(int s=1;s<STATES;s++)if(history(key,f,s)!=h)return 9;
  printf("%u,",h);
  for(int j=0;j<2*UNIQUE;j++)printf("%d%s",out[2*UNIQUE*r+j],j==2*UNIQUE-1?"]":",");
 }
 printf("]}\n");
 return 0;
}


