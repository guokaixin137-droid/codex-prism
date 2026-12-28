#include <cassert>
#include <cstdio>
#include <string>
#include "../CodexPrism/HomeMotion.h"
#include "../CodexPrism/StatusFrame.h"

using namespace prismart;
using namespace prismart::art;
static uint16_t px[240*240],ref[240*240];
static HomeMotion motion;
static DotFrame dots;
static StatusFrame packet(const char *body){
  StatusFrame s;
  assert(s.parse((std::string("P6 ")+body+" 70 0 11251143 1045 X").c_str()));
  assert(s.p6&&!s.p5&&s.layout());
  return s;
}

static void verifyProtocol(){
  StatusFrame s;
  const std::string wire="P6 0 - 2 DW Ap 1 - 70 0 11251143 1045 X";
  for(size_t n=0;n<wire.size();++n)assert(!s.parse(wire.substr(0,n).c_str()));
  assert(!s.parse(("P5"+wire.substr(2)).c_str()));
  assert(s.parse("P2 1 D 70 0 11251143 1045 X")&&s.actions[0]=='R');
  assert(!s.parse("P6 0 - 1 E A 0 - 70 0 11251143 1045 X"));
  assert(!s.parse("P6 0 - 1 D A 1 - 70 0 11251143 1045 X"));
  assert(s.parse(wire.c_str())&&s.actions[0]=='D'&&s.waiting&&s.unreadCount()==1);
  auto a=packet("0 - 3 CHT Apa 0 -");
  auto b=packet("0 - 3 CDT Apa 0 -");
  auto c=packet("0 - 2 CD Ap 0 -");
  assert(b.remapFocus(a,1)==1&&c.remapFocus(b,1)==1);
  auto swapped=packet("33 E 3 CHT Apa 0 -E-");
  assert(swapped.remapFocus(a,1)==-1&&swapped.remapFocus(swapped,1)==1);
  auto err=packet("88 E 2 CD Ap 0 --E");
  HomeEvents e;
  e.accept(b,err,120,true,true,-1,-1);
  auto peers=e.peers(300,true,-1);
  assert(peers&&peers[3]=='E'&&!peers[5]&&!e.corner);
}

static void retained(){
  auto a=packet("0 - 3 CHT Apa 0 -");
  auto b=packet("0 - 3 CDD Apa 0 -");
  auto c=packet("0 - 2 CD Ap 0 -");
  auto d=packet("0 - 1 D p 0 -");
  auto empty=packet("0 - 0 - - 0 -");
  HomeEvents e;
  auto show=[&](const StatusFrame &s,uint32_t t){
    Canvas x(px,t,2000);
    motion.draw(x,s.actions,s.count,true,-1,s.layout(),e.peers(t,true,-1));
    if(!motion.active()){
      Canvas y(ref,t,2000);
      dots.begin(false);y.record=&dots;
      home(y,s.actions,s.count,true,-1,s.layout());
      assert(!memcmp(px,ref,sizeof(px)));
    }
  };
  show(a,0);
  e.accept(a,b,200,true,true,-1,-1);
  show(b,200);assert(motion.active());
  show(b,800);assert(!motion.active());
  assert(!strcmp(dots.text,"TASKS 3")&&dots.nodes==8);
  assert(dots.dots[dots.starts[5]].hue==Lilac);
  assert(dots.dots[dots.starts[6]-1].hue==Green);
  motion.reset(); // leave Home, receive on another tab, come back later
  e.accept(b,b,3000,false,true,-1,-1);
  show(b,93000);
  assert(!motion.active()&&!strcmp(dots.text,"TASKS 3")&&e.kind=='-');
  e.accept(b,c,94000,true,true,-1,-1);
  show(c,94000);assert(motion.active());
  show(c,94500);assert(!motion.active()&&!strcmp(dots.text,"TASKS 2"));
  assert(dots.starts[3]==dots.starts[4]);
  e.accept(c,d,95000,true,true,-1,-1);
  show(d,95000);assert(motion.active());
  show(d,191000);assert(!motion.active()&&!strcmp(dots.text,"DONE"));
  e.accept(d,empty,192000,true,true,-1,-1);
  show(empty,192000);show(empty,193000);
  assert(e.kind=='-'&&!motion.active()&&!strcmp(dots.text,"CODEX"));
}

static void volume(){
  int peak=0;
  for(auto codes:{"TTTTTTTT","RRRRRRRR","DDDDDDDD","WWWWWWWW","HDWTCWDR","CT","DD"}){
    auto s=packet((std::string("0 - ")+std::to_string(strlen(codes))+" "+codes+
      (strlen(codes)==2?" wk ":" AJSbkt2_ ")+(strchr(codes,'W')?"1 -":"0 -")).c_str());
    for(int t=0;t<22000;t+=71){
      Canvas c(px,t,2000);
      c.view(t%2?1:-1,t%3?1:-1);
      dots.begin(false);c.record=&dots;
      home(c,s.actions,s.count,true,t%s.count,s.layout());
      if(dots.count>peak)peak=dots.count;
      assert(dots.nodes==8&&dots.count<DotFrame::Capacity);
      for(int k=0;k<dots.count;++k){
        auto &p=dots.dots[k];
        assert(p.x>-119*64&&p.x<119*64&&p.y>-116*64&&p.y<90*64);
      }
      for(int k=228*240;k<240*240;++k)assert(!px[k]);
    }
  }
  printf("P6 receipts, no replay, focus, promotion and volume passed (%d/%d particles).\n",peak,DotFrame::Capacity);
}
int main(){verifyProtocol();retained();volume();}
