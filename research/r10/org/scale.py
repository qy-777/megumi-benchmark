"""Construct the coupled GPU experiment from the frozen local kernel."""
from pathlib import Path

s=Path('flow2.cu').read_text()
def edit(pattern,value):
    global s
    assert s.count(pattern)==1,pattern
    s=s.replace(pattern,value)

edit('PARALLEL,ARMS','''PARALLEL,ISOLATE,NO_SWAP,NO_SHARING,NO_COPY,NO_REGION,FORCE,
 DENSE,LOCAL,LOCAL_ISO,FLAT_SOURCE,ONLY_ROUTE,FORCED_LAYER,ARMS''')
edit('OUTAGE,M','''OUTAGE,DEALS,FLOW,SWAPS,IMITATE,REGION,DISTANT,REMOTE_NET,
 REMOTE_Q,REMOTE_INV,REMOTE_NET_LATE,REMOTE_NET_CRISIS,REMOTE_NET_AFTER,M''')
edit('F Row simulate(int id,int s,int arm,int horizon){','''
struct Offer{
 int queue[3],skill,quality,rep,style,profit,source,cash,trust;
};
#ifdef __CUDACC__
#define BARRIER __syncthreads()
#define DEVICE __device__
#else
#include <thread>
#include <atomic>
static std::atomic<int> waiting(0),phase(0);
inline void barrier(int group){
 int p=phase.load();
 if(waiting.fetch_add(1)==group-1){waiting.store(0);phase.fetch_add(1);}
 else while(phase.load()==p)std::this_thread::yield();
}
#define BARRIER barrier(group)
#define DEVICE
#endif
DEVICE Row simulate(int id,int s,int arm,int horizon,int group,Offer *book){
 int unit=s%group, trust=50,foreign=-1,foreignSkill=0,foreignQuality=0;
 bool linked=arm!=ISOLATE&&arm!=LOCAL_ISO;
''')
edit('&&d==3;', '&&d==3&&((arm!=LOCAL&&arm!=LOCAL_ISO)||!unit);')
edit('arm==INVADE||arm==INV_STATIC','((arm==INVADE||arm==INV_STATIC)&&!unit)||arm==DENSE')
edit('  if(!(t%8))p.revise', '''
  if(!(t%8)){
   int index=s%128;
   int start=index-unit,epoch=t/8;
   int bits=group==4?2:group==16?4:6;
   int other=x[11]==0?((unit+(((unit+epoch)&1)?group-1:1))%group):
                (unit^(1<<(epoch%bits)));
   int j=draw(r,70)%8;
   Offer self={{q[0],q[1],q[2]},p.skill[j],p.quality[j],p.rep[j],
               p.style[j],p.profit[j],(shared>>j)&1,money,trust};
   book[index]=self;
   BARRIER;
   Offer peer=book[start+other];
   BARRIER;
   int localQ=q[0]+q[1]+q[2],remoteQ=peer.queue[0]+peer.queue[1]+peer.queue[2];
   bool consent=(self.trust+peer.rep>=72&&peer.trust+self.rep>=72);
   bool contract=linked&&(consent||arm==FORCE);
   foreign=-1;
   if(contract){
    o[DEALS]++;
    int most=0;
    for(int k=1;k<3;k++)if(q[k]+peer.queue[k]>q[most]+peer.queue[most])most=k;
    int diff=q[most]-peer.queue[most];
    if(arm!=NO_SHARING){
     if(diff>2&&peer.cash>=2){q[most]--;o[FLOW]++;}
     if(diff< -2&&self.cash>=2)q[most]++;
    }
    // Reciprocal transfer when both sites have more use for the other skill.
    if(arm!=NO_SWAP&&arm!=ONLY_ROUTE&&
        self.queue[peer.skill]>self.queue[self.skill]&&
        peer.queue[self.skill]>peer.queue[peer.skill]){
     p.skill[j]=peer.skill;p.quality[j]=peer.quality;p.rep[j]=peer.rep;
     p.style[j]=peer.style;p.profit[j]=peer.profit;
     shared=(shared&~(1<<j))|(peer.source<<j);
     o[SWAPS]++;
    }else if(arm!=NO_COPY&&arm!=NOLEARN&&arm!=INV_STATIC&&arm!=ONLY_ROUTE&&
             peer.profit>self.profit+3){
     o[IMITATE]+=peer.style!=self.style;p.style[j]=peer.style;
    }
    if(arm!=NO_REGION&&arm!=ONLY_ROUTE&&remoteQ+3<localQ&&peer.cash>=2){
      foreign=other;foreignSkill=peer.skill;foreignQuality=peer.quality;
    }
   }
   trust=(7*trust+peer.rep)/8;
  }
  if(!(t%8))p.revise''')
edit('if(arm==FLAT){','if(arm==FLAT||arm==FLAT_SOURCE){')
edit('arm==DEDUP||arm==JOINT','arm==DEDUP||arm==JOINT||arm==FLAT_SOURCE')
edit('    o[OVERRIDE]', '''    // At most one foreign consultation per eight ticks, using one local slot of cash.
    if(foreign>=0&&money&&arm!=FLAT&&arm!=FLAT_SOURCE&&
       (foreignSkill==a||arm==FORCED_LAYER)){
     int advice=truth^(draw(key,75)>=foreignQuality+(foreignSkill==a?x[4]/4:0));
     o[DISTANT]+=finalbit!=advice;finalbit=advice;o[REGION]++;
     foreign=-1;money--;spent++;
    }
    o[OVERRIDE]''')
edit('  o[NET]+=pay;', '''  if(unit){
    o[REMOTE_NET]+=pay;o[REMOTE_Q]+=queue;
    if(t>=3*horizon/4)o[REMOTE_NET_LATE]+=pay;
    else if(t>=5*horizon/8)o[REMOTE_NET_AFTER]+=pay;
    else if(t>=horizon/2)o[REMOTE_NET_CRISIS]+=pay;
  }
  o[NET]+=pay;''')
edit('o[PERSISTS]=o[INVEND]>0;', 'o[PERSISTS]=o[INVEND]>0;o[REMOTE_INV]=unit?o[INVEND]:0;')
edit('void launch(Row *out,int id,int arm){','void launch(Row *out,int id,int arm,int group){\n __shared__ Offer book[128];')
edit('if(i<N)out[i]=simulate(id,i,arm,H);','out[i]=simulate(id,i,arm,H,group,book);')
edit('int id=atoi(argv[1]);Env e=environment(id);','''int job=atoi(argv[1]),id=job/3,group=4<<(2*(job%3));Env e=environment(id);
 if(N%group)return 7;''')
edit('id,N,H);','job,N,H);')
edit('>(dev,id,a);','>(dev,id,a,group);')
edit('  for(int i=0;i<N;i++)buf[i]=simulate(id,i,a,H);','''  Offer book[128];std::thread threads[64];
  for(int start=0;start<N;start+=group){
    for(int j=0;j<group;j++)threads[j]=std::thread([&,j](){
      buf[start+j]=simulate(id,start+j,a,H,group,book);
    });
    for(int j=0;j<group;j++)threads[j].join();
  }''')
edit('  printf("%s[",a?', '''  int witness=0;
  for(int i=0;i<group;i++)witness+=buf[i].v[NET];
  printf("%s[",a?''')
edit('sq,buf[0].v[NET]','sq,witness')
edit('  long long sum[M]','  long long sum[M]')
edit('  for(int i=0;i<N;i++){\n   for(int j=0;j<M;j++)sum[j]+=buf[i].v[j];', '''  long long block=0;
  for(int i=0;i<N;i++){
   for(int j=0;j<M;j++)sum[j]+=buf[i].v[j];''')
edit('sq+=delta*delta;', 'block+=delta;if((i+1)%group==0){sq+=block*block;block=0;}')
Path('scale.cu').write_text(s)
