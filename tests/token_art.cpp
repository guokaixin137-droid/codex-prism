// Desktop checks for the same 240x240 RGB565 renderer used by the prism.
#include <assert.h>
#include <string.h>
#include "../CodexPrism/TokenArt.h"

namespace {
void expect(uint64_t n,bool weekly,const char *text){
  char value[8]={};
  prismart::planet::compact(value,n,weekly);
  assert(!strcmp(value,text));
  assert(prismart::planet::width(value,3)<=112);
}
}

int main(){
  expect(0,false,"0");
  expect(999,false,"999");
  expect(1000,false,"1.00K");
  expect(999994,false,"999.99K");
  expect(999995,false,"1.00M");
  expect(166319310,false,"166.32M");
  expect(1298109329,true,"1.298B");
  expect(9999999999ULL,true,"10.00B");
  expect(UINT64_MAX,false,"18.45E");
  static uint16_t frame[240*240+2];
  frame[0]=frame[240*240+1]=0xbabe;
  TokenFrame f;
  for(int i=0;i<7;i++)f.day[i]=22+i;
  for(int k=0;k<60;k++){
    prismart::art::Canvas c(frame+1,UINT32_MAX-881*k,47*k,k%2==0);
    const float zoom=c.zoom;
    f.valid=k>=3;
    f.loading=k==1;
    f.stale=k==4;
    if(k>4)f.week[k%7]=k*123456789ULL;
    prismart::tokenPlanet(c,f,k!=0);
    assert(c.zoom==zoom);
    assert(frame[0]==0xbabe && frame[240*240+1]==0xbabe);
    for(int i=228*240;i<240*240;i++)assert(c.px[i]==0);
    if(f.valid){
      // The bright dot matrix has a cyan core, even on a zero day.
      int bright=0,gold=0;
      for(int y=36;y<76;y++)for(int x=14;x<226;x++){
        uint16_t p=c.px[y*240+x];
        bright+=(p&31)>24&&((p>>5)&63)>40;
      }
      for(int y=167;y<=199;y++)gold+=c.px[y*240+216]==prismart::art::pack(255,239,146);
      assert(bright>=16 && gold>=3);
    }
  }
}
