#include <cassert>
#include <cstdio>
#include <initializer_list>
#include "../CodexPrism/SyncDisplay.h"
#include "../CodexPrism/HomeMotion.h"

using namespace prismart;
using namespace prismart::art;
static uint16_t pixels[240*240+2], expected[240*240];
static HomeMotion motion;

static void checkClock(uint32_t start){
  SyncDisplay link;
  assert(!link.online()&&link.phase==SyncDisplay::Boot&&link.opacity()==0);
  link.tick(14999);assert(link.phase==SyncDisplay::Boot);
  link.tick(15000);assert(link.phase==SyncDisplay::Quiet);
  link.tick(60000);assert(link.phase==SyncDisplay::Lost);
  link.accept(start);
  link.tick(start+640);assert(link.online()&&link.opacity()==32);
  link.accept(start+2000);
  start+=2000;
  link.tick(start+14999);assert(link.online()&&link.opacity()==32);
  link.tick(start+15000);assert(link.phase==SyncDisplay::Quiet&&link.opacity()==32);
  link.tick(start+15320);assert(link.opacity()==16);
  link.accept(start+15320);assert(link.online()&&link.opacity()==16);
  link.tick(start+15640);assert(link.opacity()==32);
  start+=15320;
  link.tick(start+59999);assert(link.phase==SyncDisplay::Quiet&&link.opacity()==0);
  link.tick(start+60000);assert(link.phase==SyncDisplay::Lost);
  link.tick(start+100);assert(link.phase==SyncDisplay::Lost&&link.opacity()==0);
  link.accept(start+101);assert(link.opacity()==0&&link.online());
  link.tick(start+741);assert(link.opacity()==32);
}

static void display(){
  SyncDisplay link;
  DataTilt tilt;
  StatusFrame s;
  assert(s.parse("P8 0 - 1 W A 1 - 72 0 01051200 1330 2000 1 0 01020304050607 1 2 3 4 5 6 7 0 1 2 3 4 5 6 1 1 1 1 1 1 1"));
  link.accept(1000);
  pixels[0]=pixels[240*240+1]=0xace0;
  for(uint32_t t:{2000,15999,16000,16160,16320,16640,60999,61000,63000,63200,63640}){
    if(t==63000)link.accept(t);
    link.tick(t);
    for(int p:{Navigation::Planet,Navigation::Quota}){
      Canvas screen(pixels+1,t,1000),ref(expected,t,1000);
      link.panel(screen,p,s,tilt);
      if(link.opacity()==32){
        if(p==Navigation::Planet)tokenPlanet(ref,s.tokens,true,-1,s.tokenMonth);
        else ref.quota(s.percent,s.stale,s.reset,s.updated);
      }else if(!link.opacity())home(ref,"",0,true,-1);
      if(!link.opacity()||link.opacity()==32)
        assert(!memcmp(screen.px,expected,sizeof(expected)));
      int lit=0;
      for(int i=0;i<210*240;++i)if(screen.px[i])++lit;
      assert(lit>80);
      screen.navigation(p);
      memcpy(expected,screen.px,sizeof(expected));
      link.indicator(screen);
      int delta=0;
      for(int i=0;i<240*240;++i)if(screen.px[i]!=expected[i]){
        assert(i%240>=170&&i%240<195&&i/240>=220);
        ++delta;
      }
      if(link.online())assert(!delta);
      else if(link.phase==SyncDisplay::Quiet)assert(delta>5&&delta<55);
      else assert(delta>55);
      assert(pixels[0]==0xace0&&pixels[240*240+1]==0xace0);
    }
  }
}

static void transitions(){
  Navigation nav;
  auto draw=[](int ms,bool online,const char *code){
    Canvas c(pixels+1,ms,2000);
    motion.draw(c,code,strlen(code),online,-1);
  };
  draw(10,true,"C");
  draw(15010,false,"C");assert(motion.active());
  draw(15800,false,"C");assert(!motion.active());
  Canvas idle(expected,15800,2000);
  home(idle,"",0,true,-1);
  assert(!memcmp(pixels+1,expected,sizeof(expected)));
  draw(61000,false,"C");assert(!motion.active());
  draw(62000,true,"CTW");assert(motion.active());
  draw(62800,true,"CTW");assert(!motion.active());
  motion.reset();
  draw(63000,true,"");
  draw(79000,false,"");assert(!motion.active());
  draw(81000,true,"");assert(!motion.active());
  nav.tap(81100);
  nav.tick(150000);assert(nav.page==Navigation::Planet);
  nav.tap(151000);nav.tick(160000);assert(nav.page==Navigation::Quota);
}

int main(){
  checkClock(1000);checkClock(0xffffdb40u);
  display();transitions();
  puts("Sync grace, quiet/lost indicators, retained tabs, fades, reconnect and rollover passed.");
}
