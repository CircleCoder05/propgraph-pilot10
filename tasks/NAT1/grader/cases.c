#include "tinyexpr.h"
#include <math.h>
#include <string.h>
#include <assert.h>
static int calls;
static double probe(double a){++calls;return a*a;}
static double tick(void){return ++calls;}
static double add3(double a,double b,double c){return a+b+c;}
static double x,y,z;
static te_variable vars[]={{"x",&x,0,0},{"y",&y,0,0},{"z",&z,0,0},
 {"tick",tick,TE_FUNCTION0,0},{"sum",add3,TE_FUNCTION3,0}};
static te_expr *parse(const char *s){te_expr *p=te_compile(s,vars,5,0);assert(p);return p;}

#if DUE >= 5
typedef struct {int count; const double *ptr[20]; double values[20];} logbook;
static void record(const double *p, double value, void *user){
 logbook *b=user; int i=b->count++; b->ptr[i]=p;b->values[i]=value;
 if(p==&x)y=19;
}
#endif

int main(int argc,char **argv){
#if DUE >= 1
if (!strcmp(argv[1],"R1_F1")) {
te_expr *p=parse("choose(x,choose(y,tick,9),tick+10)");
x=0; assert(te_eval(p)==11 && calls==1);
x=-1;y=1;assert(te_eval(p)==2 && calls==2);
x=NAN;assert(te_eval(p)==13 && calls==3);te_free(p);
return 0; }
if (!strcmp(argv[1],"R1_F2")) {
int err=0;assert(!te_compile("choose(1,4,missing)",0,0,&err)&&err);
assert(!te_compile("choose(1,4)",0,0,&err));
te_variable v={"choose",add3,TE_FUNCTION3,0};
te_expr *p=te_compile("choose(0,2,4)",&v,1,0);assert(p && te_eval(p)==6);te_free(p);
assert(te_interp("choose(1,4,2)+1",&err)==5 && !err);
te_variable probes[]={{"probe",probe,TE_FUNCTION1|TE_FLAG_PURE,0},{"x",&x,0,0}};
p=te_compile("probe(choose(2-2,probe(8),probe(3))+1)",probes,2,&err);
assert(p&&calls==2&&te_eval(p)==100&&te_eval(p)==100&&calls==2);te_free(p);
p=te_compile("choose(x,probe(3),probe(4))",probes,2,&err);
assert(p&&calls==2);x=1;assert(te_eval(p)==9&&calls==3);te_free(p);
return 0; }
#endif
#if DUE >= 2
if (!strcmp(argv[1],"R2_F1")) {
te_expr *p=parse("sum(tick,y,x+tick)");x=y=NAN;te_result r=te_checked(p);
assert(r.missing==&y && isnan(r.value) && calls==1);y=4;r=te_checked(p);
assert(r.missing==&x && calls==2);te_free(p);
return 0; }
if (!strcmp(argv[1],"R2_F2")) {
te_expr *p=parse("sqrt(-1)+tick");te_result r=te_checked(p);
assert(isnan(r.value)&&!r.missing&&calls==1);te_free(p);
p=parse("x+tick");x=NAN;assert(isnan(te_eval(p))&&calls==2);te_free(p);
return 0; }
if (!strcmp(argv[1],"R2_X1")) {
te_expr *p=parse("choose(x,y,tick)");x=0;y=NAN;
te_result r=te_checked(p);assert(r.value==1&&!r.missing&&calls==1);
x=1;r=te_checked(p);assert(r.missing==&y&&calls==1);te_free(p);
return 0; }
#endif
#if DUE >= 3
if (!strcmp(argv[1],"R3_F1")) {
te_expr *p=parse("rescue(x,rescue(y,tick))");x=y=NAN;assert(te_eval(p)==1);y=7;assert(te_checked(p).value==7&&calls==1);te_free(p);
return 0; }
if (!strcmp(argv[1],"R3_F2")) {
te_expr *p=parse("rescue(sum(tick,x,tick),y)");x=y=NAN;te_result r=te_checked(p);
assert(r.missing==&y&&calls==1);x=1;r=te_checked(p);assert(!r.missing&&r.value==6&&calls==3);te_free(p);
return 0; }
if (!strcmp(argv[1],"R3_X1")) {
te_expr *p=parse("rescue(sqrt(x),tick)");x=-1;te_result r=te_checked(p);
assert(!r.missing&&isnan(r.value)&&calls==0);x=NAN;r=te_checked(p);assert(!r.missing&&r.value==1);te_free(p);
return 0; }
#endif
#if DUE >= 4
if (!strcmp(argv[1],"R4_F1")) {
te_expr *p=parse("x+y");x=2;y=3;te_binding b[]={{&x,7},{&x,9}};
assert(te_with(p,b,2).value==12&&x==2);y=4;assert(te_with(p,0,0).value==6);te_free(p);
return 0; }
if (!strcmp(argv[1],"R4_F2")) {
te_expr *p=parse("x*y");x=2;y=3;te_binding b[]={{&x,NAN}};
te_result r=te_with(p,b,1);assert(r.missing==&x&&isnan(r.value)&&x==2);te_free(p);
return 0; }
if (!strcmp(argv[1],"R4_X1")) {
te_expr *p=parse("rescue(x+y,z)");x=1;y=2;z=3;
te_binding b[]={{&x,NAN},{&z,99}};te_result r=te_with(p,b,2);
assert(!r.missing&&r.value==99&&te_eval(p)==3);te_free(p);
return 0; }
#endif
#if DUE >= 5
if (!strcmp(argv[1],"R5_F1")) {
te_expr *p=parse("sum(x,y,x)+tick");x=1;y=2;logbook b={0};
te_result r=te_monitor(p,0,0,record,&b);assert(r.value==22&&calls==1&&b.count==3&&b.ptr[1]==&y&&b.values[1]==19);te_free(p);
return 0; }
if (!strcmp(argv[1],"R5_F2")) {
te_expr *p=parse("x+y");x=2;y=1;logbook b={0};te_binding t={&x,9};
assert(te_monitor(p,&t,1,record,&b).value==28&&b.values[0]==9&&x==2);
assert(te_monitor(p,0,0,0,0).value==21);te_free(p);
return 0; }
if (!strcmp(argv[1],"R5_X1")) {
te_expr *p=parse("rescue(y+z,tick)");y=NAN;z=2;logbook b={0};
te_result r=te_monitor(p,0,0,record,&b);assert(!r.missing&&r.value==1&&b.count==1&&b.ptr[0]==&y&&isnan(b.values[0]));te_free(p);
return 0; }
#endif
#if DUE >= 6
if (!strcmp(argv[1],"R6_F1")) {
te_expr *p=parse("x+tick");te_binding a={&x,NAN},b={&x,3};te_row rows[]={{&a,1},{&b,1},{&a,1},{&a,1},{&b,1}};te_result o[5]={0};o[4].value=88;
assert(te_sweep(p,rows,5,o,2,0,0)==4&&o[4].value==88&&o[1].value==4&&calls==1);
assert(te_sweep(p,rows,5,o,0,0,0)==5&&calls==3);te_free(p);
return 0; }
if (!strcmp(argv[1],"R6_F2")) {
te_expr *p=parse("tick");te_row rows[]={{0,0},{0,2}};te_result o[2]={0};
assert(te_sweep(p,rows,2,o,0,0,0)==-1&&calls==0);
assert(te_sweep(p,0,0,0,2,0,0)==0&&te_sweep(p,rows,1,o,-1,0,0)==-1);te_free(p);
return 0; }
if (!strcmp(argv[1],"R6_F3")) {
te_expr *p=parse("x+y");te_binding a={&x,NAN};te_row rows[]={{&a,1},{0,0}};te_result o[2]={0};logbook book={0};x=4;y=1;
assert(te_sweep(p,rows,2,o,0,record,&book)==2&&book.count==3);
assert(o[0].missing==&x&&o[1].value==23&&isnan(book.values[0])&&book.values[1]==4);te_free(p);
return 0; }
if (!strcmp(argv[1],"R6_X1")) {
te_expr *p=parse("sqrt(x)");
te_binding absent={&x,NAN},negative={&x,-4},valid={&x,9};
te_row rows[]={{&absent,1},{&negative,1},{&absent,1},{&absent,1},{&valid,1}};
te_result out[5]={0};out[4].value=31;
assert(te_sweep(p,rows,5,out,2,0,0)==4);
assert(!out[1].missing && isnan(out[1].value) && out[4].value==31);
te_free(p);
return 0; }
#endif
return 2;}
