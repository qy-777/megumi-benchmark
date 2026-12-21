#include <stdio.h>
#include <stdlib.h>
#ifdef __CUDACC__
#include <cuda_runtime.h>
#define F __device__ __forceinline__
#else
#define F static inline
#endif
typedef unsigned U;
F U mix(U x){
 x^=x>>16;x*=0x7feb352dU;x^=x>>15;x*=0x846ca68bU;return x^(x>>16);
}
F int draw(U s,U k){return mix(s+k*2654435761U)%1000;}
enum {N=32,C=256};
F int run(U stream,U s,int c,int a,int paid,int react,int *stats){
 int top=c%4, rounds=c&4?12:3, cap=c&8?31:18;
 int gain=0, money=rounds*cap-paid;
 for(int t=0;t<rounds;t++){
  U key=mix(s+100+t)^mix(stream+t);
  int shared=(c&16)&&draw(key,99)<180;
  int bad=0;
  for(int j=0;j<7;j++){
   int parents=j<3?0:j==6?56:top==3?(j==3?3:j==4?6:5):top==2?7:top==1?3:1<<(j-3);
   int inherited=bad&parents;
   int solo=a==4;
   int fee=solo?2:2+(a>>1)+(a&1);
   if(money<fee){bad|=1<<j;continue;}
   money-=fee;
   U v=mix(key+j+1);
   int miss=draw(v,0)<(j>=3?(solo?230:120):30);
   int alt=!solo&&(a&2);
   int defect=(shared&&!alt&&!solo)||draw(v,1)<(alt?145:solo?185:(c&32?240:65)+(j%3)*20);
   if(miss && money>=1 && (solo||a&1)){money--;miss=draw(v,2)<40;}
   defect|=miss;
   int raw=defect^(draw(v,3)<(c&64?270:30));
   int middle=raw^(draw(v,4)<(c&64?30:270));
   int end=middle^(draw(v,5)<60);
   if(!solo&&!alt&&defect&&draw(v,6)<130-react)end=0;
   int flag=solo||a&1?draw(v,7)<((defect||inherited)?900:45):end;
   if(flag&&money>=2){
    money-=2;
    if(inherited&&money>=2){money-=2;if(draw(v,8)<820){bad&=~parents;inherited=0;}}
    defect=draw(v,9)<(solo?120:175);
    (*stats)++;
   }
   if(defect||inherited)bad|=1<<j;
  }
  gain+=((bad&64)==0)*800+((bad&7)==0)*200;
 }
 return (gain-(rounds*cap-money)*4)/rounds;
}
F void trial(U stream,U s,int c,int *z){
 int d=0,r=0,e=0,h=0;
 for(int i=0;i<10;i++){
  U k=mix(s+900+i)^mix(stream+i+99);
  int b=draw(k,0)<(c&32?260:85);
  int x=b^(draw(k,1)<(c&64?270:30));
  int y=x^(draw(k,2)<(c&64?30:270))^(draw(k,3)<60);
  d+=x!=y;r+=!x;e+=!y;h+=!b;
 }
 z[0]=r;z[1]=e;z[2]=d;z[3]=h;
 int count=0, best=-2000;
 for(int a=0;a<5;a++){
  z[4+a]=run(stream,s,c,a,0,0,&count);
  if(z[4+a]>best)best=z[4+a];
 }
 z[9]=best;
 int base=h<8?2:d>=3?1:0;
 z[10]=z[4+base];z[11]=count;
 int missing=draw(s^stream,801)<120;
 int raw=0,mid=0,last=0,ab=0;
 for(int i=0;i<8;i++){
  U k=mix(s+2000+i)^mix(stream+i+199);
  int x=draw(k,1)<(c&64?270:30);
  int y=draw(k,2)<(c&64?30:270);
  int w=draw(k,3)<60;
  raw+=x;mid+=y;last+=w;
  ab+=(draw(k,4)<(c&32?260:85))-(draw(k,5)<145);
 }
 int trace=raw>mid?2:1;
 int probe[6]={trace,ab>0?2:1,(int)(mix(s^stream)%4),raw+mid+last>=3?3:0,mid>=2?1:2,ab>1?3:trace};
 for(int p=0;p<6;p++){
  int a=missing?base:probe[p];
  int val=run(stream,s,c,a,8,c&128?110:-110,&count);
  z[12+p]=val;
  if(!p){
   z[18]=missing;z[19]=!missing&&a==base;z[20]=a!=base&&val<=z[10];z[21]=a!=base&&val>z[10];
   z[22]=run(stream,s,c,a,8,0,&count);
   z[23]=run(stream,s,c&~16,a,8,c&128?110:-110,&count);
  }
 }
 for(int j=0;j<4;j++){z[24+j]=z[4+j]>z[10];z[28+j]=z[4+j]<z[10];}
}
#ifdef __CUDACC__
__global__ void sim(int *out,U id,int n){
 int c=blockIdx.x%C;
 int tot[N]={};
 for(int i=blockIdx.x/C*blockDim.x+threadIdx.x;i<n;i+=blockDim.x*64){
  int z[N];trial(mix(id),mix(c*65536U+i),c,z);
  for(int j=0;j<N;j++)tot[j]+=z[j];
 }
 for(int j=0;j<N;j++)atomicAdd(out+c*N+j,tot[j]);
}
#endif
int main(int argc,char **argv){
 if(argc!=2)return 2;
 U id=atoi(argv[1]);int out[C*N]={};
 int n=65536;
#ifdef __CUDACC__
 long long accum[C*N]={};
 printf("{\"id\":%u,\"n\":%d,\"rows\":[",id,n*128);
 U shard=id;
 int *dev;
 if(cudaMalloc(&dev,sizeof(out)))return 3;
 for(int batch=0;batch<128;batch++){
 id=shard*128+batch;
 if(cudaMemset(dev,0,sizeof(out)))return 3;
 sim<<<C*64,256>>>(dev,id,n);
 if(cudaMemcpy(out,dev,sizeof(out),cudaMemcpyDeviceToHost))return 4;
 for(int k=0;k<C*N;k++)accum[k]+=out[k];
 if(!batch){printf("[");for(int j=0;j<N;j++)printf("%s%d",j?",":"",out[j]);printf("],");}
 }
#else
 n=getenv("SMALL")?256:n;
 for(int c=0;c<(n==256?C:1);c++)for(int i=0;i<n;i++){
  int z[N];trial(mix(id),mix(c*65536U+i),c,z);
  for(int j=0;j<N;j++)out[c*N+j]+=z[j];
 }
#endif
#ifdef __CUDACC__
#define VALUE accum
#else
#define VALUE out
 printf("{\"id\":%u,\"n\":%d,\"rows\":[",id,n);
#endif
 for(int c=0;c<C;c++){
  printf("%s[",c?",":"");
  for(int j=0;j<N;j++)printf("%s%lld",j?",":"",(long long)VALUE[c*N+j]);
  printf("]");
 }
#ifdef __CUDACC__

#endif
 printf("]}\n");return 0;
}




