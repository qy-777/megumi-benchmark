#define main run_flow_main
#include "flow2.cu"
#undef main

// Exercise the production coalition transition. Find one key for every
// four-seat initiator, partner, move type and random subset.
int main(){
 Key table[4][4][4][16]={};
 int seen=0;
 for(U n=1;seen<1024;n++){
  Key k={n,0,0,8};
  int i=draw(k,1)%8,j=draw(k,2)%8,e=draw(k,3)%4,b=word(k,64)%16;
  if(i>3||j>3)continue;
  Key &cell=table[i][j][e][b];
  if(!cell.id){cell=k;seen++;}
 }
 Pop p={};int i,j,e,b,f;
 while(scanf("%d%d%d%d%d",&i,&j,&e,&b,&f)==5){
  for(int h=0;h<8;h++){
   p.team[h]=1<<h;
   if(h<4&&scanf("%d%d%d",&p.team[h],&p.skill[h],&p.rep[h])!=3)return 1;
  }
  Row out={};
  p.revise(table[i][j][e][b],f,out.v,false);
  printf("%d %d %d %d\n",p.team[0],p.team[1],p.team[2],p.team[3]);
 }
}
