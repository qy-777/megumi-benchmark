"""Generate a full 2^11 validation design under common environmental tapes."""
from pathlib import Path
s=Path("flow2.cu").read_text().split('#ifdef __CUDACC__\n__global__')[0]
def edit(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)

edit("PARALLEL,ARMS","PARALLEL,BONUS0,BONUS20,EMPTY,PRINCIPAL,WORKER,ARMS")
edit("OUTAGE,M","OUTAGE,RIGHT,REAL,PRIVATE,MANAGER,STAFF,FINAL_OVERRIDE,BONUSES,M")
edit("F Env environment(int id){","""int cell=0;
F Env environment(int id){""")
edit(" e.x[11]=(b%8==6?2:e.x[11]%2);",""" for(int j=0;j<11;j++)e.x[j]=((cell>>j)&1)?900:100;
 e.x[11]=0;""")
edit("   int finalbit=msg;","   int finalbit=msg,proposed=msg,chief=0,judgeDecision=0;")
edit("    finalbit=senior?judge:report;","""    if(arm==PRINCIPAL)senior=true;
    if(arm==WORKER)senior=false;
    chief=senior;proposed=report;judgeDecision=judge;
    o[RIGHT]+=senior;
    finalbit=senior?judge:report;""")
edit("arm==AUDIT||arm==STATICCHECK","arm==EMPTY||arm==AUDIT||arm==STATICCHECK")
edit("if(arm!=NO_TRACE)trace=4;","if(arm!=NO_TRACE&&arm!=EMPTY)trace=4;")
edit("if(arm!=TRACE&&arm!=FREEZE_TRACE)","if(arm!=TRACE&&arm!=FREEZE_TRACE&&arm!=EMPTY)")
edit("   p.profit[i]+=ok*20-8+lie*(x[6]/50);","""   int bonus=lie*(arm==BONUS0?0:arm==BONUS20?20:(x[6]/50));
   int take=ok*20-8+bonus-(inspect&&lie&&arm!=TRACE&&arm!=FREEZE_TRACE&&arm!=EMPTY?40:0);
   p.profit[i]+=ok*20-8+bonus;
   o[BONUSES]+=bonus;
   o[PRIVATE]+=take;
   o[i==boss?MANAGER:STAFF]+=take;
   o[REAL]+=chief&&finalbit==judgeDecision&&judgeDecision!=proposed;
   o[FINAL_OVERRIDE]+=!local&&finalbit!=proposed;""")
s+='''
int main(int argc,char **argv){
 int arms[]={BASE,BLIND,AUDIT,STATIC,STATICCHECK,TRACE,NO_TRACE,EMPTY,
             BONUS0,BONUS20,PRINCIPAL,WORKER,VETO,INVADE,INV_STATIC,DEDUP,EXPERT};
 if(argc!=3)return 1;
 for(cell=atoi(argv[1]);cell<atoi(argv[2]);cell++){
  for(int domain=0;domain<4;domain++){
   for(int arm:arms){
    long long totals[M]={};
    for(int j=0;j<N;j++){
     Row out=simulate(100000+domain,j,arm,H);
     for(int k=0;k<M;k++)totals[k]+=out.v[k];
    }
    printf("%d,%d,%d",cell,domain,arm);
    for(int j=0;j<M;j++)printf(",%lld",totals[j]);
    puts("");
   }
  }
  fflush(stdout);
 }
 return 0;
}
'''
Path("factor.cpp").write_text(s)
