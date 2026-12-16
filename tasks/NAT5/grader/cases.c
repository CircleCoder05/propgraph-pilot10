#include <ogg/ogg.h>
#include <assert.h>
#include <string.h>
#define POS(b) oggpack_bits(&(b))

#if DUE >= 5
static void header(oggpack_buffer *w,int order,int count,int length) {
 oggpack_write(w,order,1);oggpack_write(w,count,8);oggpack_write(w,length,13);
}
#endif

int main(int argc,char **argv){
#if DUE >= 1
if (!strcmp(argv[1],"R1_F1")) {
unsigned char data[]={255,255};oggpack_buffer b;oggpack_readinit(&b,data,2);oggpack_adv(&b,3);
assert(!oggpack_fence(&b,11)&&oggpack_read(&b,9)==-1&&POS(b)==3);
oggpack_adv(&b,12);assert(oggpack_look(&b,9)==-1&&oggpack_read(&b,8)==255);
oggpack_adv1(&b);assert(POS(b)==11&&oggpack_look1(&b)==-1&&oggpack_read1(&b)==-1&&POS(b)==11);
return 0; }
if (!strcmp(argv[1],"R1_F2")) {
unsigned char data[]={128,1};oggpack_buffer b;oggpackB_readinit(&b,data,2);assert(!oggpack_fence(&b,5));
assert(oggpackB_read1(&b)==1&&oggpack_fence(&b,6)<0&&oggpack_fence(&b,0)<0);
assert(oggpackB_look(&b,5)==-1&&oggpackB_read(&b,5)==-1);oggpackB_adv(&b,4);oggpackB_adv1(&b);
assert(POS(b)==5&&oggpackB_look1(&b)==-1&&oggpackB_read1(&b)==-1);
oggpackB_readinit(&b,data,2);assert(oggpackB_read(&b,8)==128);
return 0; }
#endif
#if DUE >= 2
if (!strcmp(argv[1],"R2_F1")) {
unsigned char x[]={255,0};oggpack_buffer b,c;oggpack_readinit(&b,x,2);oggpack_adv(&b,3);assert(!oggpack_take(&b,7,&c)&&POS(b)==10&&POS(c)==3);
assert(oggpack_read(&c,7)==31&&oggpack_read1(&c)==-1&&POS(b)==10);
return 0; }
if (!strcmp(argv[1],"R2_F2")) {
unsigned char x[]={1};oggpack_buffer b,c;oggpack_readinit(&b,x,1);assert(oggpack_take(&b,9,&c)<0&&oggpack_take(&b,1,&b)<0&&POS(b)==0);
assert(!oggpack_take(&b,0,&c)&&oggpack_read1(&c)==-1&&POS(b)==0);
return 0; }
if (!strcmp(argv[1],"R2_X1")) {
unsigned char x[]={255,255};oggpack_buffer b,c;oggpack_readinit(&b,x,2);oggpack_readinit(&c,x,2);
oggpack_adv(&c,2);oggpack_fence(&b,9);oggpack_adv(&b,4);
assert(oggpack_take(&b,6,&c)<0&&POS(c)==2&&POS(b)==4);
return 0; }
#endif
#if DUE >= 3
if (!strcmp(argv[1],"R3_F1")) {
for(int m=0;m<2;m++){oggpack_buffer w,b;oggpack_writeinit(&w);
assert(!oggpack_put_number(&w,m,0)&&!oggpack_put_number(&w,m,0xabcd)&&POS(w)==25);
assert(oggpack_put_number(&w,m,65536)<0&&POS(w)==25);unsigned n;oggpack_readinit(&b,w.buffer,4);
assert(!oggpack_number(&b,m,&n)&&n==0&&!oggpack_number(&b,m,&n)&&n==0xabcd);oggpack_writeclear(&w);}
return 0; }
if (!strcmp(argv[1],"R3_F2")) {
unsigned char x[]={16,0,255,255,255};oggpack_buffer b;unsigned n=7;oggpack_readinit(&b,x,5);
assert(oggpack_number(&b,0,&n)<0&&n==7&&POS(b)==0);oggpack_adv(&b,16);assert(oggpack_number(&b,0,&n)<0&&POS(b)==16);
return 0; }
if (!strcmp(argv[1],"R3_X1")) {
unsigned char x[]={49,0};oggpack_buffer b,c;unsigned n=77;oggpack_readinit(&b,x,2);assert(!oggpack_take(&b,9,&c));
assert(oggpack_number(&c,0,&n)<0&&n==77&&POS(c)==0&&POS(b)==9);
return 0; }
#endif
#if DUE >= 4
if (!strcmp(argv[1],"R4_F1")) {
unsigned char x[]={34,0};oggpack_buffer b;oggpack_readinit(&b,x,2);int s=5,v[2];assert(!oggpack_steps(&b,0,&s,v,2)&&s==5&&v[0]==6&&v[1]==5);
return 0; }
if (!strcmp(argv[1],"R4_F2")) {
unsigned char x[]={66,0};oggpack_buffer b;oggpack_readinit(&b,x,2);int s=2147483646,v[2]={9,8};assert(oggpack_steps(&b,0,&s,v,2)<0&&s==2147483646&&v[0]==9&&POS(b)==0);
return 0; }
if (!strcmp(argv[1],"R4_X1")) {
unsigned char x[]={2,2};oggpack_buffer b;oggpack_readinit(&b,x,2);int s=8,v[]={7,6};
assert(oggpack_steps(&b,0,&s,v,2)<0&&v[0]==7&&v[1]==6&&POS(b)==0&&s==8);
return 0; }
#endif
#if DUE >= 5
if (!strcmp(argv[1],"R5_F1")) {
oggpack_buffer w,b;oggpack_writeinit(&w);header(&w,0,2,13);oggpack_put_number(&w,0,4);oggpack_put_number(&w,0,1);oggpack_write(&w,0,3);oggpack_write(&w,7,3);
oggpack_readinit(&b,w.buffer,oggpack_bytes(&w));int s=5,v[2];assert(oggpack_cues(&b,&s,v,2)==2&&s==6&&v[0]==7&&POS(b)==35&&oggpack_read(&b,3)==7);oggpack_writeclear(&w);
return 0; }
if (!strcmp(argv[1],"R5_F2")) {
oggpack_buffer w,b;oggpack_writeinit(&w);header(&w,0,1,6);oggpack_put_number(&w,0,2);oggpack_write(&w,1,1);oggpack_readinit(&b,w.buffer,4);
int s=9,v=7;assert(oggpack_cues(&b,&s,&v,0)<0&&oggpack_cues(&b,&s,&v,1)<0&&s==9&&v==7&&POS(b)==0);oggpack_writeclear(&w);
return 0; }
if (!strcmp(argv[1],"R5_X1")) {
oggpack_buffer w,b;oggpack_writeinit(&w);header(&w,1,1,10);oggpack_writealign(&w);oggpack_put_number(&w,1,35);oggpack_readinit(&b,w.buffer,oggpack_bytes(&w));int s=40,v=0;assert(oggpack_cues(&b,&s,&v,1)==1&&s==22&&v==22&&POS(b)==34);oggpack_writeclear(&w);
return 0; }
#endif
#if DUE >= 6
if (!strcmp(argv[1],"R6_F1")) {
oggpack_buffer w;oggpack_writeinit(&w);header(&w,0,1,5);oggpack_put_number(&w,0,6);oggpack_writealign(&w);header(&w,0,0,0);oggpack_writealign(&w);
ogg_packet p={0};p.packet=w.buffer;p.bytes=oggpack_bytes(&w);long a[2];int e[2];assert(oggpack_catalog(&p,7,a,e,2)==2&&a[1]==4&&e[0]==10&&e[1]==10);oggpack_writeclear(&w);
return 0; }
if (!strcmp(argv[1],"R6_F2")) {
ogg_packet p={0};assert(oggpack_catalog(&p,0,NULL,NULL,0)==0);unsigned char bytes[]={0,0,0,1};p.packet=bytes;p.bytes=4;long a[]={9,8};int e[]={7,6};assert(oggpack_catalog(&p,0,a,e,2)<0&&a[0]==9&&e[0]==7);
return 0; }
if (!strcmp(argv[1],"R6_X1")) {
oggpack_buffer w;oggpack_writeinit(&w);header(&w,0,1,6);oggpack_put_number(&w,0,2);oggpack_write(&w,1,1);oggpack_writealign(&w);ogg_packet p={0};p.packet=w.buffer;p.bytes=4;long a=8;int e=7;assert(oggpack_catalog(&p,0,&a,&e,1)<0&&a==8&&e==7);oggpack_writeclear(&w);
return 0; }
#endif
return 2;}
