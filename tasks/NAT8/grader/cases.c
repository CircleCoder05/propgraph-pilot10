#include <zlib.h>
#include <assert.h>
#include <string.h>
static gzFile file;
static char buf[80];
static void fixture(const char *data, unsigned size) {
    gzFile writer=gzopen("fixture.gz","wb");
    assert(writer && gzwrite(writer,data,size)==(int)size && gzclose(writer)==Z_OK);
    file=gzopen("fixture.gz","rb");
    assert(file && gzbuffer(file,8)==0);
}
#define open_data(data) fixture(data,sizeof(data)-1)
#define sep(byte) assert(gzseparator(file,byte)==Z_OK)
#define esc(byte) assert(gzescape(file,byte)==Z_OK)
#define line(length,want) assert(gzgets(file,buf,length)==buf && !strcmp(buf,want))
int main(int argc,char **argv) {
  int done=9;

#if DUE >= 1
  if (!strcmp(argv[1],"R1_F1")) {
    open_data("a\nb|tail"); sep('|'); line(3,"a\n"); line(8,"b|"); line(8,"tail"); assert(!gzgets(file,buf,8)); assert(gzrewind(file)==0); line(8,"a\nb|");
    return 0;
  }
  if (!strcmp(argv[1],"R1_F2")) {
    open_data("x;y\nz"); sep(';'); assert(gzseparator(file,256)==Z_STREAM_ERROR); line(5,"x;"); assert(gzread(file,buf,3)==3 && !memcmp(buf,"y\nz",3)); assert(gzseparator(NULL,0)==Z_STREAM_ERROR);
    return 0;
  }
#endif

#if DUE >= 2
  if (!strcmp(argv[1],"R2_F1")) {
    open_data("abc\n\nrest"); assert(gzgetc(file)=='a'); assert(gzskiprecords(file,2)==2); assert(gztell(file)==5); line(10,"rest");
    return 0;
  }
  if (!strcmp(argv[1],"R2_F2")) {
    open_data("tail"); assert(gzskiprecords(file,-1)==-1); assert(gzskiprecords(file,0)==0); assert(gztell(file)==0); assert(gzskiprecords(file,4)==1); assert(gzskiprecords(file,1)==0);
    return 0;
  }
  if (!strcmp(argv[1],"R2_X1")) {
    open_data("x\ny|rest|"); sep('|'); assert(gzskiprecords(file,1)==1); assert(gztell(file)==4); line(8,"rest|");
    return 0;
  }
#endif

#if DUE >= 3
  if (!strcmp(argv[1],"R3_F1")) {
    open_data("a!|b!!|c|"); sep('|'); esc('!'); line(3,"a!"); line(12,"|b!!|"); line(8,"c|");
    return 0;
  }
  if (!strcmp(argv[1],"R3_F2")) {
    open_data("a!|b|"); sep('|'); esc('!'); assert(gzescape(file,'|')==Z_STREAM_ERROR); assert(gzseparator(file,'!')==Z_STREAM_ERROR); line(3,"a!"); assert(gzseek(file,2,SEEK_SET)==2); line(4,"|"); esc(-1); assert(gzrewind(file)==0); line(8,"a!|");
    return 0;
  }
  if (!strcmp(argv[1],"R3_X1")) {
    open_data("abc!\ndef\nend"); esc('!'); line(5,"abc!"); assert(gzskiprecords(file,1)==1); line(8,"end");
    return 0;
  }
#endif

#if DUE >= 4
  if (!strcmp(argv[1],"R4_F1")) {
    open_data("a\0b\nz"); memset(buf,42,20); assert(gzfragment(file,buf,6,&done)==4 && done && buf[4]==42 && !memcmp(buf,"a\0b\n",4)); assert(gzfragment(file,buf,5,&done)==1 && !done);
    return 0;
  }
  if (!strcmp(argv[1],"R4_F2")) {
    open_data("ab\n"); assert(gzfragment(file,buf,0,&done)==-1 && done==9 && !gztell(file)); assert(gzfragment(file,buf,2,&done)==2 && !done); assert(gzfragment(file,buf,1,&done)==1 && done); assert(gzfragment(file,buf,1,&done)==0 && !done);
    return 0;
  }
  if (!strcmp(argv[1],"R4_X1")) {
    open_data("a!\nb\n"); esc('!'); assert(gzfragment(file,buf,3,&done)==3 && !done); line(8,"b\n");
    return 0;
  }
#endif

#if DUE >= 5
  if (!strcmp(argv[1],"R5_F1")) {
    open_data("abc\n\nlast"); assert(gzrecordat(file,2)==5); line(9,"last"); assert(gzrecordat(file,1)==4); line(9,"\n"); assert(gzrecordat(file,0)==0);
    return 0;
  }
  if (!strcmp(argv[1],"R5_F2")) {
    open_data("a\n"); assert(gzgetc(file)=='a'); assert(gzrecordat(file,-1)==-1 && gztell(file)==1); assert(gzrecordat(file,1)==-1 && gzeof(file));
    return 0;
  }
  if (!strcmp(argv[1],"R5_X1")) {
    open_data("a!\nb\nnext\n"); esc('!'); assert(gzrecordat(file,1)==5); line(9,"next\n");
    return 0;
  }
#endif

#if DUE >= 6
  if (!strcmp(argv[1],"R6_F1")) {
    open_data("z\nx\0z\nx\0y\n"); assert(gzfindrecord(file,0,"x\0y",3)==6 && gztell(file)==6); assert(gzread(file,buf,3)==3 && !memcmp(buf,"x\0y",3));
    return 0;
  }
  if (!strcmp(argv[1],"R6_F2")) {
    open_data("m\nno\nm\n"); assert(gzfindrecord(file,1,"m",1)==5); assert(gzfindrecord(file,0,NULL,2)==-1 && gztell(file)==5); assert(gzfindrecord(file,0,"m\nn",3)==-1 && gzeof(file));
    return 0;
  }
  if (!strcmp(argv[1],"R6_X1")) {
    open_data("a!\nb\nmore"); esc('!'); assert(gzfindrecord(file,0,"a!\nb",4)==0); line(9,"a!\nb\n");
    return 0;
  }
#endif
  return 2;
}
