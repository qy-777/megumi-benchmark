"""Construct the role-intervention kernel by replacing only the job protocol."""
from pathlib import Path

s=Path('flow2.cu').read_text()
def edit(old,new):
    global s
    assert s.count(old)==1,old
    s=s.replace(old,new)

edit('OUTAGE,M','OUTAGE,M')
s=s[:s.index("enum {NET")]+'''
enum {NET,ARR,DONE,OK,WAIT,CASH,JOIN,EXIT,SPLIT,MERGE,MOVE,TEAMS,MAXTEAM,
 GET,READ,ACT,OBS,DECODED,ORDERED,PRIVATE,TRACE_HIT,DIVERGE,DELEGATED,
 EARLY,CRISIS,AFTER,LATE,REFUSED,CHANGED,DEV,WORK,REPEAT,PROTECT,LEAK,
 HONESTY,DISTINCT,SAME,HANDOFF,M};
enum {CHAIR,ACQUIRE,EXECUTE,SEPARATE,BALANCED,FLAT_LOG,ROUTE,MIDDLE,NAIVE_LOG,PAIR,PLANS};
'''+s[s.index("struct Row"):]
edit(" int b=id/4,d=id%4;", """ int original=id;
 if(id>=4096){int k=id-4096;id=32*(k/4)+k%4;}
 int b=id/4,d=id%4;""")
edit(' return e;', ''' if(original>=4096){
   Key extra={U(original),0,0,0};
   for(int i=0;i<11;i++){
     int z=e.x[i]+int(word(extra,i)%161)-80;
     e.x[i]=z<0?-z:z>999?1998-z:z;
   }
 }
 return e;''')
edit('F Row simulate(int id,int s,int arm,int horizon){','''
F void permute(int *card,Key k,int offset,bool scramble){
 for(int i=0;i<8;i++)card[i]=i;
 if(scramble)for(int i=7;i>0;i--){
  int j=word(k,offset+i)%(i+1);
  int a=card[i];card[i]=card[j];card[j]=a;
 }
}
F int bestSeat(int mask,int *quality,int fallback){
 int ans=fallback,best=-1;
 for(int j=0;j<8;j++)if((mask>>j&1)&&quality[j]>best){
  best=quality[j];ans=j;
 }
 return ans;
}
// LLR at reliability values from 0.51 to 0.96, nearest 0.01.
F int weight(int q){
 const int table[]={4,8,12,16,20,24,28,32,36,41,45,49,53,58,62,66,71,75,80,85,
 90,94,99,105,110,115,121,127,132,139,145,152,159,166,173,182,190,199,209,220,
 231,244,259,275,294,318};
 int k=(q+5)/10-51;
 return table[k<0?0:low(k,45)];
}
F Row simulate(int id,int s,int arm,int horizon){
 int flags=arm/PLANS,plan=arm%PLANS;
 bool motive=flags&8,delegate=flags&16,protect=flags&32;''')
edit(" for(int t=0;t<horizon;t++){",'''
 int source[8],card[8],coding[8],skillExec[8];
 permute(source,seed,60,flags&1);
 permute(card,seed,70,flags&2);
 for(int j=0;j<8;j++){
   coding[j]=draw(seed,80+j);
   skillExec[j]=draw(seed,90+j);
 }
 for(int t=0;t<horizon;t++){''')
edit('&&arm!=CALM&&arm!=CALMHEAL&&arm!=NO_SHOCK_FIXED&&d==3;','&&(flags&4);')
s=s[:s.index("  bool heal=")]+'''
  if(t==horizon/4&&d==2)p.style[0]=1;
  if(!(t%8))p.revise(r,x[9],o,false);
'''+s[s.index("  int groups=0,big=0;"):]
edit('  o[AGE]+=groups==1;','  ')
edit('l<(arm==DOUBLE?4:2)','l<2')
s=s[:s.index("   int best=-100000")]+'''
   int available=mask&~busy;
   if(!available)continue;
   int subject[8],language[8],manual[8],overall[8];
   for(int j=0;j<8;j++){
    int c=card[j];
    subject[j]=p.quality[c]+(p.skill[c]==a?x[4]/4:0);
    language[j]=coding[c];
    manual[j]=skillExec[c];
    overall[j]=2*(subject[j]-500)+language[j]+manual[j];
   }
   int chair=available>>boss&1?boss:first(available);
   int expert=bestSeat(available,subject,chair);
   int generalist=bestSeat(available,overall,chair);
   int collector=chair,reader=chair,operatorSeat=chair;
   if(plan==ACQUIRE||plan==SEPARATE||plan==ROUTE||plan==PAIR)collector=expert;
   if(plan==MIDDLE||plan==SEPARATE||plan==PAIR)
    reader=bestSeat(available&~(1<<collector),language,collector);
   if(plan==EXECUTE||plan==SEPARATE)
    operatorSeat=bestSeat(available&~(1<<collector)&~(1<<reader),manual,reader);
   if(plan==PAIR)operatorSeat=reader;
   if(plan==BALANCED)collector=reader=operatorSeat=generalist;
   if(plan==ROUTE)reader=operatorSeat=expert;
   bool flat=plan==FLAT_LOG||plan==NAIVE_LOG;
   if(flat){
    collector=expert;reader=operatorSeat=bestSeat(available,manual,expert);
   }
   // Shared stage capacity: only the execution seat is locked for later jobs.
   busy|=1<<operatorSeat;q[a]--;o[DONE]++;money-=2;spent+=2;
   int truth=draw(key,12)<500;
   int transitions=(collector!=reader)+(reader!=operatorSeat);
   bool sealed=protect&&money&&transitions;
   if(sealed){money--;spent++;o[PROTECT]++;}
   o[HANDOFF]+=transitions;
   o[SAME]+=transitions==0;
   o[DISTINCT]+=transitions==2&&collector!=operatorSeat;
   int raw=signal(key,collector,truth,a,shared,x[4]/4,p);
   int firstSeen=0,ballot=0,used=0,remaining=available,duplicates=0,probe=0;
   bool anySource=false;
   // The first observation always belongs to the investigator. The next
   // two use public skill labels. Other staff may withhold private evidence.
   for(int k=0;k<3&&remaining;k++){
    int j=k==0?collector:bestSeat(remaining,subject,collector);
    remaining^=1<<j;
    bool common=(shared>>source[j])&1;
    if(k>0&&(!attention||(draw(key,100+j)<x[1]&&!sealed)))continue;
    if(k>0)attention--;
    int bit=signal(key,j,truth,a,shared,x[4]/4,p);
    bool overlap=anySource&&common;
    duplicates+=overlap;
    bool include=true;
    if(overlap&&plan!=NAIVE_LOG){
     if(plan==FLAT_LOG&&subject[j]>probe){
       ballot-=used;
     }else include=false;
    }
    if(!include)continue;
    // Expression then transmission then individual decoding. Self-read is free of link noise.
    if(j!=reader){
     int e=draw(key,110+j)<x[0]/6;
     int f=draw(key,120+j)<(x[7]/5+shock*180)/(sealed?3:1);
     int g=draw(key,130+j)<x[8]*(1000-coding[reader])/3000;
     bit^=e^f^g;
    }
    if(k==0)firstSeen=bit;
    int vote=(bit?1:-1)*weight(subject[j]);
    if(common){used=vote;probe=subject[j];anySource=true;}
    ballot+=vote;
   }
   o[REPEAT]+=duplicates;
   int estimate=ballot==0?firstSeen:ballot>0;
   int bribe=x[6]/25;
   bool temptation=motive&&!trace&&p.style[reader]&&estimate==0&&bribe>8;
   int order=estimate|temptation;
   if(reader!=operatorSeat){
    order^=draw(key,140)<(x[7]/5+shock*180)/(sealed?3:1);
    if(!sealed&&draw(key,141)<x[1])o[LEAK]++;
   }
   int own=signal(key,operatorSeat,truth,a,shared,x[4]/4,p);
   bool intervene=delegate&&(subject[operatorSeat]>subject[reader]||
                       (motive&&p.style[operatorSeat]&&bribe>12&&!trace));
   int intent=intervene?own:order;
   bool deviate=intervene&&motive&&!trace&&p.style[operatorSeat]&&!intent&&bribe>12;
   intent|=deviate;
   o[DIVERGE]+=intent!=order;
   o[DELEGATED]+=intervene;
   bool audit=money&&draw(key,19)<100;
   if(audit){
    money--;spent++;trace=4;
    if(temptation||deviate){o[TRACE_HIT]++;intent=estimate;}
   }
   int finalbit=intent^(draw(key,142)<(1000-skillExec[operatorSeat])/6);
   int ok=truth==finalbit;
   int acquirePay=20*(raw==truth)-8;
   int readPay=20*(estimate==truth)-8+temptation*(bribe-40*audit);
   int actPay=20*ok-8+deviate*(bribe-40*audit);
   o[GET]+=acquirePay;o[READ]+=readPay;o[ACT]+=actPay;
   o[PRIVATE]+=acquirePay+readPay+actPay;
   o[OBS]+=raw==truth;o[DECODED]+=estimate==truth;o[ORDERED]+=order==truth;
   o[HONESTY]+=temptation+deviate;
   o[CHANGED]+=finalbit!=order;
   p.profit[collector]+=acquirePay;p.profit[reader]+=readPay;p.profit[operatorSeat]+=actPay;
   p.rep[operatorSeat]=(7*p.rep[operatorSeat]+100*ok)/8;
   pay+=ok?100:-50;o[OK]+=ok;
  }
'''+s[s.index("  if(trace)trace--;"):]
edit('arm!=NOLEARN&&arm!=INV_STATIC&&','')
edit('o[SWITCH]+=p.style[i]!=p.style[j];','')
edit('  o[OUTAGE]+=money<2;','')
s=s[:s.index(" for(int i=0;i<8;i++){\n  o[INVEND]")]+s[s.index(' return z;'):]
edit('for(int a=0;a<ARMS;a++){','for(int a=0;a<64*PLANS;a++){')
edit('   if(!a)base[i]=buf[i].v[NET];','   if(a%PLANS==0)base[i]=buf[i].v[NET];')
Path('roles.cu').write_text(s)

edit(" if(i<N)out[i]=simulate(id,i,arm,H);",
     " if(i<N)out[blockIdx.y*N+i]=simulate(id,i,arm+int(blockIdx.y),H);")
edit(" Row *buf=(Row*)malloc(N*sizeof(Row));",
     " const int batch=40; Row *storage=(Row*)malloc(batch*N*sizeof(Row));")
edit("cudaMalloc(&dev,N*sizeof(Row))","cudaMalloc(&dev,batch*N*sizeof(Row))")
edit(''' for(int a=0;a<64*PLANS;a++){
#ifdef __CUDACC__
  launch<<<(N+127)/128,128>>>(dev,id,a);
  TRY(cudaMemcpy(buf,dev,N*sizeof(Row),cudaMemcpyDeviceToHost));''',
''' for(int a=0;a<64*PLANS;a++){
  Row *buf=storage+(a%batch)*N;
#ifdef __CUDACC__
  if(a%batch==0){
   dim3 grid((N+127)/128,batch);
   launch<<<grid,128>>>(dev,id,a);
   TRY(cudaMemcpy(storage,dev,batch*N*sizeof(Row),cudaMemcpyDeviceToHost));
  }''')
edit("free(buf);","free(storage);")
Path("roles2.cu").write_text(s)
