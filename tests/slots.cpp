#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>
#include "../CodexPrism/StatusFrame.h"
#include "../CodexPrism/HomeMotion.h"

using namespace prismart::art;
using prismart::HomeMotion;
static uint16_t px[240*240],ref[240*240];
static HomeMotion motion;
static DotFrame dots;

static void packetTests(){
  StatusFrame s,other;
  const std::string packet="P4 0 - 3 CHT Apa 90 0 01040956 1320 X";
  for(size_t n=0;n<packet.size();++n)assert(!s.parse(packet.substr(0,n).c_str()));
  assert(s.parse(packet.c_str())&&s.p4&&s.count==3&&s.percent==90);
  assert(s.layout()[0]==0&&s.layout()[1]==41&&s.layout()[2]==26);
  assert(other.parse("P4 22 D 2 TH ap 90 0 01040956 1320 X"));
  assert(other.remapFocus(s,0)==-1&&other.remapFocus(s,2)==0&&other.remapFocus(s,1)==1);
  assert(other.eventId==22&&other.result=='D');
  for(auto bad:{"0 - Z","1 D A","1 W ?","1 T AA","2 TT AB","2 TT AI","2 TT A","3 TTT App"})
    assert(!s.parse((std::string("P4 0 - ")+bad+" 90 0 01040956 1320 X").c_str()));
  assert(s.parse("P4 0 - 0 - - -1 0 - - L")&&!s.count);
  assert(s.parse("P4 0 - -1 - - -1 0 - - X")&&s.count==-1);
  assert(s.parse("P4 0 - 1 W - -1 0 - - X")&&s.layout()[0]==62);
  std::string big="P4 0 - 999 "+std::string(64,'T')+" ";
  for(int i=0;i<8;++i)big+="AJSbkt2_";
  assert(s.parse((big+" -1 0 - - X").c_str())&&s.layout()[63]==63);
  assert(s.parse("P3 0 - 3 CHT 90 0 01040956 1320 X")&&!s.layout());
  assert(s.parse("P2 3 CST 90 0 01040956 1320 X")&&!s.layout()&&s.actions[1]=='R');
}

static void compareIdle(){
  for(int t=0;t<16000;t+=25){
    Canvas c(px,t,600),repeat(ref,t+16000,600);
    dots.begin(false);c.record=&dots;
    prismart::home(c,"",0,true,-1);
    prismart::home(repeat,"",0,true,-1);
    assert(!memcmp(px,ref,sizeof(px))&&dots.count<DotFrame::Capacity);
    assert(!strcmp(dots.text,"CODEX"));
    int tips=0,bar=0,lattice=0;
    for(int i=0;i<dots.count;i++){
      const auto &p=dots.dots[i];
      if(p.hue==Blue&&p.power>4)++lattice;
      if(p.hue!=Ice)continue;
      ++tips;
      if(!t&&p.x>-10*64){
        assert(p.y>7*64&&p.y<20*64);
        ++bar;
      }
    }
    assert(tips==11);
    if(!t)assert(bar==4&&lattice>100);
    if(t==8000)assert(!lattice);
    for(int i=207*240;i<211*240;i++)assert(!px[i]);
  }
}

static void branch(int t,const char *actions,const uint8_t *badges,bool active){
  int count=int(strlen(actions));
  Canvas c(px,t,1000),plain(ref,t,1000);
  motion.draw(c,actions,count,true,-1,badges);
  prismart::home(plain,actions,count,true,-1,badges);
  assert(motion.active()==active);
  // Only a lower branch changes. The top node must match a direct render.
  assert(!memcmp(px,ref,active?240*70*2:sizeof(px)));
}

int main(){
  packetTests();
  compareIdle();
  const uint8_t abc[]={0,41,26},cba[]={26,41,0},ac[]={0,26},adc[]={0,35,26},aec[]={0,36,26};
  branch(800,"CHT",abc,false);
  memcpy(ref,px,sizeof(px));
  Canvas reordered(px,800,1000);
  motion.draw(reordered,"THC",3,true,-1,cba);
  assert(!memcmp(px,ref,sizeof(px))&&!motion.changes);
  branch(900,"CWT",abc,true);
  branch(1110,"CWT",abc,true);
  branch(1360,"CWT",abc,false);
  branch(1500,"CT",ac,true);
  branch(1540,"CT",ac,true);
  branch(1620,"CTT",adc,true);
  branch(2080,"CTT",adc,false);
  branch(2210,"CTT",aec,true);
  branch(2670,"CTT",aec,false);
  assert(motion.changes==4);
  const uint8_t all[]={0,9,18,27,36,45,54,63};
  for(int t=0;t<14000;t+=47){
    Canvas c(px,t,1000);
    dots.begin(false);c.record=&dots;
    prismart::home(c,"TTTTTTTT",8,true,(t/47)%8,all);
    assert(dots.nodes==8&&dots.count<DotFrame::Capacity);
    for(int j=0;j<8;++j){
      assert(dots.starts[j+1]-dots.starts[j]>65);
      assert(dots.dots[dots.starts[j]].hue==Canvas::identity(all[j]));
    }
    for(int i=228*240;i<240*240;++i)assert(!px[i]);
    memcpy(ref,px,sizeof(px));
    prismart::mirrorFrame(px);prismart::mirrorFrame(px);
    assert(!memcmp(px,ref,sizeof(px)));
  }
  puts("P4 parsing and focus, 640 V2 frames, fixed slots, local changes and 8-node capacity passed.");
}
