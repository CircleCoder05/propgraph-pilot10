#include <meshoptimizer.h>
#include <cassert>
#include <cstring>
#include <initializer_list>
static void eq(unsigned *data,std::initializer_list<unsigned> expected) {
    for(unsigned item:expected) assert(*data++==item);
}
#define feed(data,count) meshopt_stripFeed(&state,out,data,count)
#define drain(cap,data,count) meshopt_stripDrain(&state,out,cap,data,count,&used)
#define encode(data,count) size_t size=meshopt_encodeIndexSequence(bytes,sizeof bytes,data,count); assert(size)
#define page(cap,count,offset) meshopt_stripPage(&state,out,cap,bytes,size,count,offset,&used)
int main(int argc,char **argv) {
  meshopt_StripState state={};
  meshopt_VertexCacheStatistics stats={};
  unsigned out[48]={};
  unsigned char bytes[128];
  size_t used=42;

#if DUE >= 1
  if (!strcmp(argv[1],"R1_F1")) {
    unsigned data[]={4,5,6,7}; assert(feed(data,2)==0); assert(feed(data,0)==0); assert(feed(data+2,2)==6); eq(out,{4,5,6,6,5,7});
    return 0;
  }
  if (!strcmp(argv[1],"R1_F2")) {
    unsigned data[]={1,1,2,3,99,4,5,6}; state.restart=99; assert(feed(data,8)==6); eq(out,{2,1,3,4,5,6}); assert(meshopt_unstripify(out,data,8,99)==6); eq(out,{2,1,3,4,5,6});
    return 0;
  }
#endif

#if DUE >= 2
  if (!strcmp(argv[1],"R2_F1")) {
    unsigned data[]={1,2,3,4}; assert(drain(4,data,4)==3 && used==3); eq(out,{1,2,3,0}); assert(drain(3,data+3,1)==3); eq(out,{3,2,4});
    return 0;
  }
  if (!strcmp(argv[1],"R2_F2")) {
    unsigned data[]={2,3,4}; assert(meshopt_stripDrain(&state,NULL,0,data,3,&used)==0 && used==2); assert(drain(2,data+2,1)==0 && used==0); assert(feed(data+2,1)==3);
    return 0;
  }
  if (!strcmp(argv[1],"R2_X1")) {
    unsigned data[]={1,2,3,3,4,5}; assert(drain(3,data,6)==3 && used==5); assert(drain(3,data+5,1)==3); eq(out,{4,3,5});
    return 0;
  }
#endif

#if DUE >= 3
  if (!strcmp(argv[1],"R3_F1")) {
    state.limit=4; unsigned data[]={1,2,3,4}; assert(drain(3,data,4)==size_t(-1) && used==0 && out[0]==0); assert(feed(data,3)==3); eq(out,{1,2,3});
    return 0;
  }
  if (!strcmp(argv[1],"R3_F2")) {
    state.limit=4; unsigned data[]={2,9,0,1,3}; assert(feed(data,1)==0); assert(feed(data+1,1)==size_t(-1)); assert(feed(data+2,2)==3); eq(out,{2,0,1});
    return 0;
  }
  if (!strcmp(argv[1],"R3_X1")) {
    state.restart=99; state.limit=4; unsigned data[]={2,99,1,2,3}; assert(feed(data,5)==3); eq(out,{1,2,3});
    return 0;
  }
#endif

#if DUE >= 4
  if (!strcmp(argv[1],"R4_F1")) {
    state.base=-2; unsigned data[]={4,5,6}; assert(feed(data,1)==0); assert(feed(data+1,2)==3); eq(out,{2,3,4});
    return 0;
  }
  if (!strcmp(argv[1],"R4_F2")) {
    state.base=2; unsigned data[]={1,2,3,~0u}; assert(drain(5,data,4)==size_t(-1) && !used && !out[0]); state.base=-2; assert(feed(data,1)==size_t(-1));
    return 0;
  }
  if (!strcmp(argv[1],"R4_X1")) {
    state.base=2; state.limit=5; unsigned data[]={1,2,3}; assert(feed(data,3)==size_t(-1)); state.base=-1; state.limit=3; assert(feed(data,3)==3); eq(out,{0,1,2});
    return 0;
  }
#endif

#if DUE >= 5
  if (!strcmp(argv[1],"R5_F1")) {
    unsigned data[]={8,4,5,6,7}; encode(data,5); assert(page(4,5,1)==3 && used==3); eq(out,{4,5,6}); assert(page(3,5,4)==3 && used==1); eq(out,{6,5,7});
    return 0;
  }
  if (!strcmp(argv[1],"R5_F2")) {
    unsigned data[]={1,2,3}; encode(data,3); assert(page(5,3,4)==size_t(-1) && !used); bytes[0]=0; assert(page(5,3,0)==size_t(-1) && !used && !out[0]); assert(feed(data,3)==3);
    return 0;
  }
  if (!strcmp(argv[1],"R5_X1")) {
    state.base=7; unsigned data[]={1,2,3}; encode(data,3); assert(page(3,3,0)==3); eq(out,{8,9,10});
    return 0;
  }
#endif

#if DUE >= 6
  if (!strcmp(argv[1],"R6_F1")) {
    unsigned data[]={0,1,2,3}; assert(meshopt_stripCache(&state,data,4,4,3,&stats)); assert(stats.vertices_transformed==4 && stats.acmr==2 && stats.atvr==1); assert(feed(data,4)==6);
    return 0;
  }
  if (!strcmp(argv[1],"R6_F2")) {
    unsigned data[]={0,1,4}; stats.vertices_transformed=22; assert(!meshopt_stripCache(&state,data,3,4,3,&stats)); assert(!meshopt_stripCache(&state,data,3,5,2,&stats)); assert(stats.vertices_transformed==22);
    return 0;
  }
  if (!strcmp(argv[1],"R6_X1")) {
    unsigned data[]={1,2,3,4}; assert(feed(data,2)==0); assert(meshopt_stripCache(&state,data+2,2,5,3,&stats)); assert(stats.vertices_transformed==4 && stats.acmr==2); assert(feed(data+2,2)==6); eq(out,{1,2,3,3,2,4});
    return 0;
  }
#endif
  return 2;
}
