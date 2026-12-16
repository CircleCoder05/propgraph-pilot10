#include "MidiFile.h"
#include <cassert>
#include <cstring>
using namespace smf;
static void port(MidiFile& f,int t,int tick,int p){f.addMetaEvent(t,tick,0x21,std::string(1,char(p)));}

int main(int argc,char **argv){
#if DUE >= 1
if (!strcmp(argv[1],"R1_F1")) {
MidiFile f;port(f,0,0,3);f.addMetaEvent(0,1,33,"xx");f.addController(0,2,5,7,12);
assert(f[0][0].portNumber()==3&&f[0][1].portNumber()==-1&&f.endpoint(0,2)==53);
assert(f.endpoint(0,0)==-1&&f.endpoint(-1,1)==-1&&f.endpoint(0,9)==-1);
return 0; }
if (!strcmp(argv[1],"R1_F2")) {
MidiFile f;f.addTrack();port(f,0,0,5);f.addNoteOn(1,2,1,60,70);f.addNoteOn(0,3,1,62,80);
f.joinTracks();assert(f.endpoint(0,1)==1&&f.endpoint(0,2)==81);f.splitTracks();
assert(f.getTrackCount()==2&&f[1][0].getP1()==60);
return 0; }
#endif
#if DUE >= 2
if (!strcmp(argv[1],"R2_F1")) {
MidiFile f;auto a=f.addNoteOn(0,5,1,60,80);auto b=f.addController(0,8,1,7,1);auto c=f.addNoteOff(0,10,1,60);
f.deltaTicks();assert(f.reroute(1,3,5,10)==2&&a->getChannel()==3&&b->getChannel()==3&&c->getChannel()==1&&f.isDeltaTicks()&&b->tick==3);
return 0; }
if (!strcmp(argv[1],"R2_F2")) {
MidiFile f;auto p=f.addNoteOn(0,4,0,60,40);assert(f.reroute(0,16,0,9)==-1&&f.reroute(0,4,5,4)==-1&&p->getChannel()==0&&f.reroute(0,0,0,8)==0);
return 0; }
if (!strcmp(argv[1],"R2_X1")) {
MidiFile f;port(f,0,1,5);auto a=f.addNoteOn(0,3,1,60,55);port(f,0,4,6);auto b=f.addNoteOn(0,5,1,62,45);
assert(f.reroute(81,4,3,8)==1&&a->getChannel()==4&&b->getChannel()==1);
return 0; }
#endif
#if DUE >= 3
if (!strcmp(argv[1],"R3_F1")) {
MidiFile f;auto a=f.addNoteOn(0,5,1,60,80);auto b=f.addNoteOn(0,8,2,60,80);
assert(f.applyRoutes({{1,2,0,10},{2,1,0,10}})==2&&a->getChannel()==2&&b->getChannel()==1);
return 0; }
if (!strcmp(argv[1],"R3_F2")) {
MidiFile f;auto a=f.addNoteOn(0,1,2,60,55);assert(f.applyRoutes({{2,4,0,3},{1,18,0,5}})==-1&&a->getChannel()==2);
assert(!f.applyRoutes({{2,2,0,4},{2,7,0,4}})&&a->getChannel()==2);
return 0; }
if (!strcmp(argv[1],"R3_X1")) {
MidiFile f;auto a=f.addController(0,5,2,7,12);auto b=f.addNoteOn(0,9,2,60,55);f.deltaTicks();
assert(f.applyRoutes({{2,7,8,9},{2,4,9,10}})==1&&b->getChannel()==4&&a->getChannel()==2&&b->tick==4&&f.isDeltaTicks());
return 0; }
#endif
#if DUE >= 4
if (!strcmp(argv[1],"R4_F1")) {
MidiFile f;f.addTrack();auto a=f.addNoteOn(0,9,1,61,60);f.addNoteOn(1,2,2,64,70);f.addNoteOn(1,9,2,65,80);
std::vector<MidiFile::RouteImpact> v;assert(f.previewRoutes({{1,4,0,10},{2,5,0,10}},v));
assert(v.size()==3&&v[0].tick==2&&v[1].source==1&&v[2].target==5&&a->getChannel()==1);
return 0; }
if (!strcmp(argv[1],"R4_F2")) {
MidiFile f;std::vector<MidiFile::RouteImpact> v={{99,1,2}};assert(!f.previewRoutes({{0,22,1,2}},v)&&v[0].tick==99);assert(f.previewRoutes({},v)&&v.empty());
return 0; }
if (!strcmp(argv[1],"R4_X1")) {
MidiFile f;f.addNoteOn(0,5,1,64,75);std::vector<MidiFile::RouteImpact> v;
assert(f.previewRoutes({{1,2,0,8},{2,3,0,9}},v)&&v.size()==1&&v[0].source==1&&v[0].target==2);
return 0; }
#endif
#if DUE >= 5
if (!strcmp(argv[1],"R5_F1")) {
MidiFile f;auto a=f.addNoteOn(0,3,1,70,80);std::vector<MidiFile::RouteRule> r={{1,2,0,9}};
f.addText(0,4,"ok");assert(f.commitRoutes(r,{{3,1,4}})==-2&&a->getChannel()==1);assert(f.commitRoutes(r,{{3,1,2}})==1&&a==&f[0][0]&&a->getChannel()==2);
return 0; }
if (!strcmp(argv[1],"R5_F2")) {
MidiFile f;f.addNoteOn(0,3,1,70,80);assert(f.commitRoutes({{1,20,0,5}}, {})==-1);assert(f.commitRoutes({{1,3,0,7}}, {})==-2&&f.endpoint(0,0)==1);
return 0; }
if (!strcmp(argv[1],"R5_X1")) {
MidiFile f;f.addTrack();f.addNoteOn(0,4,2,70,80);f.addNoteOn(1,4,1,71,70);
assert(f.commitRoutes({{2,3,0,9},{1,3,0,9}},{{4,2,3},{4,1,3}})==2);
return 0; }
#endif
#if DUE >= 6
if (!strcmp(argv[1],"R6_F1")) {
MidiFile f;f.addNoteOn(0,10,1,60,72);f.addNoteOn(0,19,2,63,78);int p=9;
assert(f.routeBudget({{1,4,0,30},{2,4,0,30}},10,1,p)==-2&&p==10&&f.endpoint(0,0)==1);
return 0; }
if (!strcmp(argv[1],"R6_F2")) {
MidiFile f;f.addNoteOn(0,9,1,60,72);f.addNoteOn(0,10,1,60,72);int p=8;
assert(f.routeBudget({},0,1,p)==-1&&p==8);assert(f.routeBudget({{1,4,0,30}},10,1,p)==2&&p==-1);
return 0; }
if (!strcmp(argv[1],"R6_X1")) {
MidiFile f;port(f,0,0,1);f.addNoteOn(0,1,1,60,72);port(f,0,2,2);f.addNoteOn(0,3,1,63,78);int p;
assert(f.routeBudget({{17,4,0,9},{33,4,0,9}},10,1,p)==2&&p==-1);
return 0; }
#endif
return 2;}
