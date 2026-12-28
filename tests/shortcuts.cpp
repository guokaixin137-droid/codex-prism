#include <cassert>
#include <cstdio>
#include <string>
#include "../CodexPrism/StatusFrame.h"
#include "../CodexPrism/Gravity.h"
#include "../CodexPrism/HomeMotion.h"
#include "../CodexPrism/TokenArt.h"
using namespace prismart;
using namespace prismart::art;
static uint16_t a[240*240+2],b[240*240];
static HomeMotion motion;

static void protocol(){
  StatusFrame s;
  const std::string base="P7 0 - 9 DRHTCHCWW AJSbkt2_A 1 - 70 0 01040956 1312 ";
  const std::string week="0 27282930310102 1 2 3 4 5 6 7 "+std::string(365,'5');
  std::string sample=base+"521345 1 "+week;
  for(size_t len=0;len<sample.size();++len)assert(!s.parse(sample.substr(0,len).c_str()));
  assert(s.parse(sample.c_str())&&s.p7&&s.layout()&&s.tokenMonth==1&&s.tokens.valid);
  assert(s.unreadCount()==1&&s.waiting&&s.firstWait()==7&&s.firstWait(0)==8);
  assert(s.countdown(3000)==521342&&s.countdown(521345000)==0);
  for(auto bad:{"-2 1 ","1234567 1 ","60 0 ","1 13 ","1 1x ","2 +1 "})
    assert(!s.parse((base+bad+week).c_str()));
  assert(!s.parse((base+"-1 1 L").c_str()));
  assert(s.parse((base+"-1 0 L").c_str())&&s.countdown(0)==-1);
  assert(s.parse("P6 0 - 1 W A 1 - 50 0 01040956 1312 X")&&!s.p7&&s.tokenMonth==0);
  const std::string limit="P7 2147483647 E 999 "+std::string(64,'D')+
    " AJSbkt2_AJSbkt2_AJSbkt2_AJSbkt2_AJSbkt2_AJSbkt2_AJSbkt2_AJSbkt2_ 1 "+
    std::string(64,'E')+" 100 1 12312359 1234 999999 12 1 25262728293031 "+
    "9007199254740991 9007199254740991 9007199254740991 9007199254740991 "
    "9007199254740991 9007199254740991 9007199254740991 "+std::string(365,'7');
  assert(limit.size()+2<768&&s.parse(limit.c_str())&&s.unreadCount()==64);
}

static void singleTaps(){
  Navigation n;
  n.tilt(-1,11,1000);assert(n.focus==10);
  n.tap(1200);assert(n.page==Navigation::Planet&&n.focus==-1);
  n.tilt(1,11,1390);assert(n.focus==-1);
  n.tap(1400);assert(n.page==Navigation::Quota);
  n.tap(1600);assert(n.page==Navigation::Home&&n.focus==-1);
  n.tilt(-1,11,2000);assert(n.focus==10);
  n.tick(6499);assert(n.focus==10);
  n.tick(6500);assert(n.focus==-1);

  // Mask the impact, keep deliberate tilt browsing, and clear a stale
  // date selection or countdown the instant the next page is chosen.
  DataTilt t;
  auto update=[&](uint32_t now){
    n.tick(now);
    t.update(n.page,.6f,0,now,n.recentImpact(now));
  };
  n.tap(7000);update(7000);update(7110);assert(t.day==-1);
  update(7150);update(7250);assert(t.day==5&&!t.countdown);
  n.tap(7280);update(7280);assert(t.day==-1&&!t.countdown);
  update(7430);update(7530);assert(t.day==-1&&t.countdown);
  n.tap(7560);update(7560);assert(t.day==-1&&!t.countdown);
}

static void gesture(){
  DataTilt t;
  const int Q=Navigation::Quota,P=Navigation::Planet;
  t.update(Q,.29f,.27f,0);
  t.update(Q,.29f,.27f,400);assert(!t.countdown);
  t.update(Q,0,-.5f,1000);t.update(Q,0,-.5f,1099);assert(!t.countdown);
  t.update(Q,0,-.5f,1100);assert(t.countdown);
  t.update(Q,0,0,1449);assert(t.countdown);
  t.update(Q,0,0,1450);assert(!t.countdown);
  t.update(P,.62f,0,2000);t.update(P,.62f,0,2100);assert(t.day==5);
  t.update(P,.62f,0,2999);assert(t.day==5);
  for(int i=1;i<=7;++i){
    t.update(P,.62f,0,2100+i*900);
    assert(t.day==(i<5?5-i:0));
  }
  t.update(P,0,0,8450);t.update(P,-.62f,0,8520);t.update(P,-.62f,0,8620);
  assert(t.day==1);
  t.update(P,0,0,8970);assert(t.day==-1);
  t.update(P,-1,0,9100);t.update(P,-1,0,9200);assert(t.day==0);
  t.update(P,-1,0,10100);assert(t.day==1);
  t.update(P,-1,0,10200,true);assert(t.day==-1);
  t.update(Q,.8f,0,0xffffffd0u);t.update(Q,.8f,0,60);assert(t.countdown);
  t.update(0,0,0,300);assert(!t.countdown&&t.day==-1);
  // Real accelerometer units, about seven degrees left, then level.
  Gravity g;
  for(int i=0;i<92;++i){
    bool tilt=i>=38&&i<=55;
    int16_t counts[]={int16_t(tilt?32:0),0,int16_t(tilt?254:256)};
    assert(g.sample(counts,nullptr,25*i,false)==0);
    g.tick(25*i);t.update(P,g.x,g.y,25*i);
    if(i==54)assert(t.day==5);
  }
  assert(t.day==-1);
}

static void render(){
  char text[10]={};
  Canvas::remaining(text,6*86400+19*3600);assert(!strcmp(text,"6D 19H"));
  Canvas::remaining(text,3605);assert(!strcmp(text,"1H 00M"));
  Canvas::remaining(text,3599);assert(!strcmp(text,"59M 59S"));
  Canvas::remaining(text,0);assert(!strcmp(text,"0M 00S"));
  a[0]=a[240*240+1]=0xace0;
  TokenFrame f;f.valid=true;
  for(int i=0;i<7;++i){f.day[i]=(26+i)%31+1;f.week[i]=i*100023;}
  for(int i=0;i<7;++i){
    Canvas c(a+1,i*211,2000),ref(b,i*211,2000);
    tokenPlanet(c,f,true,i,1);
    planet::trend(ref,f);
    const char *dates[]={"12-27 TOKENS","12-28 TOKENS","12-29 TOKENS","12-30 TOKENS",
                         "12-31 TOKENS","01-01 TOKENS","01-02 TOKENS"};
    ref.label(dates[i],12,Mint,29);
    assert(!memcmp(c.px+12*240,b+12*240,16*240*2));
    assert(!memcmp(a+1+143*240,b+143*240,14*240*2));
    assert(a[1+225*240+24+32*i]==pack(67,255,201));
    c.waitingCompass(41);
    for(int j=228*240;j<240*240;++j)assert(!c.px[j]);
  }
  for(int i=0;i<8;++i){
    Canvas c(a+1,2400,600);
    const uint8_t seats[]={0,9,18,27,36,45,54,63};
    motion.draw(c,"WWWWWWWW",8,true,i,seats);
    c.waitingCompass(seats[7-i]);
    for(int j=228*240;j<240*240;++j)assert(!c.px[j]);
  }
  assert(a[0]==0xace0&&a[240*240+1]==0xace0);
}
int main(){
  protocol();singleTaps();gesture();render();
  puts("P7 protocol, single taps, waiting compass, tilt focus, calendar and artwork passed.");
}
