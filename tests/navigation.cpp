// Run with a host C++11 compiler. No board or external dependencies.
#include <assert.h>
#include <string>
#include "../CodexPrism/Navigation.h"
#include "../CodexPrism/StatusFrame.h"
#include "../CodexPrism/PrismArt.h"
int main(){
  static_assert(Navigation::Home==0 && Navigation::Planet==1 && Navigation::Quota==2,
                "Page order: Home, Token usage, weekly quota");
  Navigation n;
  n.tap(0);assert(n.page==Navigation::Planet&&n.pageSince==0);
  n.tap(84);assert(n.page==Navigation::Planet&&n.pageSince==0);
  n.tap(85);assert(n.page==Navigation::Quota&&n.pageSince==85);
  n.tap(270);assert(n.page==Navigation::Home&&n.pageSince==270);
  n.tick(900);assert(n.page==Navigation::Home&&!n.recentImpact(900));
  // BOOT's own vibration and the sensor event from the same hit must not
  // advance the page twice. A settings press must not advance it at all.
  n.tap(1200);n.tap(1200);n.tap(1220);assert(n.page==Navigation::Planet);
  n.suppressImpact(2400);n.tap(2410);assert(n.page==Navigation::Planet);
  n.tap(2600);assert(n.page==Navigation::Quota);
  n.tap(2800);assert(n.page==Navigation::Home);
  n.tilt(-1,3,78000);assert(n.focus==2);
  n.tilt(1,3,79000);assert(n.focus==0);
  n.tick(83500);assert(n.focus==-1);
  n.tilt(-1,1,85410);assert(n.focus==-1);
  Navigation wrap;
  wrap.selectPage(Navigation::Quota,0xffffff00u);
  wrap.tap(0xfffffff0u);assert(wrap.page==Navigation::Home);
  wrap.tap(25);assert(wrap.page==Navigation::Home&&wrap.recentImpact(25));
  wrap.tap(69);assert(wrap.page==Navigation::Planet);
  wrap.tick(219);assert(!wrap.recentImpact(219));
  for(unsigned page=0;page<Navigation::Pages;++page){
    Navigation pinned;
    uint32_t start=0xfffffc00u;
    pinned.selectPage(page,start);
    for(uint32_t ms=0;ms<=90000;ms+=40){
      pinned.tick(start+ms);
      assert(pinned.page==page&&pinned.pageSince==start);
    }
    // Three fast taps cycle back to the starting page from any tab.
    for(unsigned step=1;step<=3;step++){
      uint32_t at=start+90400+step*180;
      pinned.tap(at);
      assert(pinned.page==(page+step)%Navigation::Pages&&pinned.pageSince==at);
    }
    pinned.tick(start+91800);assert(pinned.page==page);
  }

  StatusFrame state;
  assert(state.parse("P2 3 CST 95 0 01040956 1307 X"));
  assert(state.count==3&&state.percent==95&&!state.tokens.valid&& !strcmp(state.actions,"CRT"));
  assert(state.parse("P2 4 SDAU 95 0 01040956 1307 X")&&!strcmp(state.actions,"RRRR"));
  assert(state.parse("P2 0 - -1 0 - - L")&&state.tokens.loading);
  assert(state.parse("P2 -1 - -1 0 - - X"));
  assert(state.parse("P2 9 CTWHUADRS 82 1 12312359 2330 X"));
  assert(!state.parse("P2 2 C 88 0 - - X"));
  assert(!state.parse("P2 4 AAXC 88 0 - - X"));
  assert(!state.parse("P2 1 C 101 0 - - L"));
  assert(!state.parse("P2 1 C 32 0 - - X blah"));
  assert(!state.parse("P2 1 C 32 0 01202442 0138 L"));
  assert(!state.parse("P2 1 C 32 0 01202342 1362 L"));
  std::string valid="P2 1 C 93 0 01040956 1311 0 26272829303101 11 1 2 0 4 5 12345678900 ";
  valid+=std::string(365,'6');
  assert(state.parse(valid.c_str())&&state.tokens.valid&&!state.tokens.stale);
  assert(state.tokens.week[6]==12345678900ULL&&state.tokens.inputs[6]==-1&&state.tokens.day[6]==1);
  for(size_t i=0;i<valid.size();++i)assert(!state.parse(valid.substr(0,i).c_str()));
  assert(!state.parse((valid+"0").c_str()));
  valid.back()='8';assert(!state.parse(valid.c_str()));
  static uint16_t a[240*240],b[240*240];
  prismart::art::Canvas c(a,2000,900);
  prismart::home(c,"C",1,true,-1);
  prismart::art::Canvas d(b,2000,900);
  d.single('C');assert(!memcmp(a,b,sizeof(a)));
  prismart::mirrorFrame(a);
  for(int j=0;j<240;j++)for(int i=0;i<240;i++)assert(a[240*j+i]==b[240*j+239-i]);
  prismart::mirrorFrame(a);assert(!memcmp(a,b,sizeof(a)));
  puts("Instant single taps, rebound, rollover, pinned pages, mirror and P2 parser passed.");
}
