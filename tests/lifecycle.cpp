#include <cassert>
#include <cstdio>
#include <string>
#include "../CodexPrism/HomeMotion.h"
#include "../CodexPrism/StatusFrame.h"
#include "../CodexPrism/TokenArt.h"

using namespace prismart;
using namespace prismart::art;
static uint16_t px[240*240],ref[240*240];
static HomeMotion motion;
static DotFrame dots;

static StatusFrame packet(const char *body){
  StatusFrame s;
  assert(s.parse((std::string("P5 ")+body+" 70 0 11251143 1045 X").c_str()));
  return s;
}

static void events(){
  StatusFrame s;
  const std::string sample="P5 13 E 1 W p 1 D-E 70 0 11251143 1045 X";
  for(size_t n=0;n<sample.size();++n)assert(!s.parse(sample.substr(0,n).c_str()));
  for(auto bad:{"0 - 1 W A 0 -","0 - 1 C A 1 -","0 - 2 TW Ap 1 D-",
               "3 D 1 W p 1 -E","4 E 1 W p 1 Z","0 - 0 - - 2 -","4 E 0 - - 0 --"})
    assert(!s.parse((std::string("P5 ")+bad+" -1 0 - - X").c_str()));
  std::string big="P5 2147483647 E 999 "+std::string(64,'T')+" ";
  for(int i=0;i<8;i++)big+="AJSbkt2_";
  big+=" 1 "+std::string(64,'E')+" 100 1 12122355 1234 1 24252627282930 ";
  for(int i=0;i<7;++i)big+="9007199254740991 ";
  big+=std::string(365,'7');
  assert(big.size()<767&&s.parse(big.c_str())&&s.waiting&&s.tokens.valid);
  auto a=packet("0 - 3 CHT Apa 0 -");
  auto b=packet("13 E 1 W p 1 D-E");
  assert(a.p5&&!a.waiting&&b.waiting&&b.layout()[0]==41);
  HomeEvents e;
  e.accept(a,b,100,true,true,-1,-1);
  assert(!e.full&&!e.corner);
  auto p=e.peers(110,true,-1);
  assert(p&&p[0]=='D'&&p[3]=='E'&&!p[5]);
  e.accept(b,b,700,true,true,-1,-1);
  assert(e.since==100&&e.peers(1349,true,-1)[3]=='E');
  assert(e.peers(1350,true,-1)&&!e.marks[3]);
  assert(!e.peers(1810,true,-1));
  auto c=packet("14 D 0 - - 0 DDD");
  e.accept(a,c,2000,true,true,-1,-1);
  assert(e.full&&e.peers(2100,true,-1)[5]=='D');
  assert(!e.peers(3750,true,-1)&&e.full);
  assert(!e.peers(5600,true,-1)&&!e.full);
  auto d=packet("15 E 2 CW Ap 1 E--");
  e.accept(a,d,6500,true,true,-1,-1);
  assert(e.corner&&!e.peers(6500,true,-1)); // occupied again
  e.accept(a,b,7300,false,true,-1,-1);
  e.accept(a,b,7500,true,true,-1,-1);
  assert(!e.peers(7750,true,-1)&&e.kind=='-');
  e.accept(a,c,8000,true,true,-1,-1);
  e.accept(c,b,8100,true,true,-1,-1);
  assert(!e.full&&e.corner&&!e.peers(8110,true,-1));
  auto cancelled=packet("0 - 1 H p 0 -");
  HomeEvents quiet;
  quiet.accept(a,cancelled,123,true,true,-1,-1);
  assert(!quiet.peers(200,true,-1)&&quiet.kind=='-');
}

static void play(){
  auto a=packet("0 - 3 CHT Apa 0 -");
  auto b=packet("13 E 1 W p 1 D-E");
  HomeEvents e;
  for(int i=0;i<4400;i+=25){
    if(i==1000)e.accept(a,b,i,true,true,-1,-1);
    auto &s=i<1000?a:b;
    Canvas c(px,i,1000);
    auto p=e.peers(i,true,-1);
    motion.draw(c,s.actions,s.count,true,-1,s.layout(),p);
    if(i==1800){
      assert(!motion.active());
      Canvas test(ref,i,1000);
      dots.begin(false);test.record=&dots;
      home(test,s.actions,s.count,true,-1,s.layout(),p);
      assert(!memcmp(px,ref,sizeof(px)));
      assert(dots.dots[dots.starts[0]].hue==Green&&dots.dots[dots.starts[3]].hue==Red);
      assert(dots.dots[dots.starts[5]].hue==Lilac&&!strcmp(dots.text,"QUESTION"));
    }
    if(i==2400||i==3000)assert(motion.active());
    if(i>3600){
      Canvas test(ref,i,1000);test.single('W');
      assert(!motion.active()&&!memcmp(px,ref,sizeof(px)));
    }
  }
  assert(motion.changes==3);
  // Full groups retire concurrently, including at clock rollover.
  auto all=packet("0 - 8 WWWWWWWW AJSbkt2_ 1 -");
  auto empty=packet("22 E 0 - - 0 DEDEDEDE");
  motion.reset();
  for(int i=0;i<6200;i+=37){
    uint32_t now=0xfffffa00u+i;
    if(i==999)e.accept(all,empty,now,true,true,-1,-1);
    auto &s=i<999?all:empty;
    Canvas c(px,now,1500);
    auto p=e.peers(now,true,-1);
    if(e.full&&!p)motion.draw(c,"E",1,true,-1);
    else motion.draw(c,s.actions,s.count,true,-1,s.layout(),p);
    assert(!c.record);
    int lit=0;
    for(int k=0;k<209*240;++k)lit+=(px[k]!=0);
    assert(lit>100);
  }
}
static void optics(){
  TokenFrame tf;tf.valid=true;
  for(int i=0;i<7;++i){tf.day[i]=i+1;tf.week[i]=(i+1)*450220;}
  for(auto code:{"","R","H","C","T","W","D","E","CHTW","quota","tokens"}){
    const uint8_t badges[]={0,41,26,11};
    auto draw=[&](Canvas &c){
      if(!strcmp(code,"tokens"))tokenPlanet(c,tf,true);
      else if(!strcmp(code,"quota"))c.quota(70,false,"01040956","1320");
      else home(c,code,strlen(code),true,-1,badges);
    };
    for(int t=0;t<10000;t+=101){
      Canvas a(px,t,1000),b(ref,t,1000);
      b.view((t%2)?1:-1,(t%3)?1:-1);
      draw(a);draw(b);
      if(!strcmp(code,"tokens"))assert(!memcmp(px,ref,sizeof(px)));
      else assert(memcmp(px,ref,sizeof(px)));
      assert(!memcmp(px+210*240,ref+210*240,30*240*2));
    }
  }
  Canvas c(px,1420,700);
  c.waitingLight();
  int lit=0;
  for(int i=0;i<240*240;++i)if(px[i]){assert(i%240>=205&&i/240<35);++lit;}
  assert(lit>70);
  Canvas a(px,1420,700),b(ref,1420,700,false);
  a.idle();b.idle();
  int full=0,soft=0;
  for(int i=0;i<240*240;++i){full+=(px[i]>>5)&63;soft+=(ref[i]>>5)&63;}
  assert(full>soft);
}
int main(){
  events();play();optics();
  puts("P5, matched outcomes, return and promotion, 8 peers, tilt, brightness and waiting beacon passed.");
}
