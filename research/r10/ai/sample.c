#define main oldmain
#include "grid.cu"
#undef main
int main(void){
 for(U k=0;k<64;k++)for(U c=0;c<C;c++){
  int z[N];
  trial(mix(0xf0000000U+k),mix(c*65536U+60000),c,z);
  printf("%u,%u",k,c);
  for(int j=0;j<N;j++)printf(",%d",z[j]);
  printf("\n");
 }
}
