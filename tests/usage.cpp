#include <cassert>
#include <string>
#include "../CodexPrism/StatusFrame.h"
#include "../CodexPrism/TokenArt.h"
using namespace prismart;
using namespace prismart::art;

static const std::string base="P8 0 - 3 DCW AJS 1 - 70 0 01040956 1312 521345 ";
static const std::string totals="0 27282930310102 0 11 20 33 40 286130000 19708050 ";
static const std::string details="0 - 20 30 40 162560000 19610000 0 1 - 3 0 123570000 98050";
static const std::string packet=base+"1 "+totals+details;

static void protocol(){
  StatusFrame s;
  auto &t=s.tokens;
  for(size_t len=0;len<packet.size();len++)assert(!s.parse(packet.substr(0,len).c_str()));
  assert(s.parse(packet.c_str())&&s.p8&&!s.p7&&s.layout()&&s.tokenMonth==1&&t.valid);
  assert(s.countdown(3000)==521342&&s.unreadCount()==1&&s.firstWait()==2&&s.waiting);
  assert(t.week[6]==19708050&&t.inputs[6]==19610000&&t.outputs[6]==98050);
  assert(t.inputs[0]==0&&t.outputs[0]==0&&t.inputs[1]==-1&&t.outputs[2]==-1);
  assert(!s.parse((packet+" ").c_str()));
  assert(!s.parse((packet+"1").c_str()));
  for(auto bad:{"-1","-0","100","9007199254740992","+0","a"}){
    assert(!s.parse((base+"1 "+totals+bad+details.substr(1)).c_str()));
  }
  assert(!s.parse((base+"0 "+totals+details).c_str()));
  assert(!s.parse((base+"1 "+totals+std::string(365,'6')).c_str()));
  assert(s.parse(packet.c_str()));
  assert(s.parse((base+"0 L").c_str())&&t.loading&&!t.valid&&t.inputs[6]==-1);
  assert(s.parse((base+"0 X").c_str())&&!t.loading&&!t.valid&&t.outputs[6]==-1);
  assert(s.parse(packet.c_str()));
  const auto old="P7"+base.substr(2)+"1 "+totals+std::string(365,'5');
  assert(s.parse(old.c_str())&&s.p7&&!s.p8&&t.valid&&t.inputs[6]==-1&&t.outputs[6]==-1);
  std::string longest="P8 2147483647 E 999 "+std::string(64,'D')+
    " AJSbkt2_AJSbkt2_AJSbkt2_AJSbkt2_AJSbkt2_AJSbkt2_AJSbkt2_AJSbkt2_ 1 "+
    std::string(64,'E')+" 100 1 12312359 1234 999999 12 1 25262728293031";
  for(auto num:{" 9007199254740991"," 4503599627370496"," 4503599627370495"})
    for(int i=0;i<7;i++)longest+=num;
  assert(longest.size()+2<768&&s.parse(longest.c_str())&&t.stale&&s.unreadCount()==64);
}

static uint16_t a[240*240],b[240*240];
static void panel(){
  StatusFrame s;
  assert(s.parse(packet.c_str()));
  auto &f=s.tokens;
  for(int i=-1;i<=7;i++){
    Canvas c(a,2218,700),ref(b,2218,700);
    tokenPlanet(c,f,true,i,1);
    int k=i<0||i>=7?6:i;
    planet::total(ref,f.week[k]);
    planet::breakdown(ref,f.inputs[k],65,"INPUT",Sky);
    planet::breakdown(ref,f.outputs[k],175,"OUTPUT",Amber);
    assert(!memcmp(a+33*240,b+33*240,47*240*2));
    for(int y=104;y<125;y++){
      for(int x=0;x<240;x++)if(x<115||x>125)assert(a[y*240+x]==b[y*240+x]);
      for(int x=0;x<15;x++)assert(!a[y*240+x]);
      for(int x=225;x<240;x++)assert(!a[y*240+x]);
    }
    for(int j=129*240;j<143*240;j++)assert(!a[j]);
    memcpy(b,a,sizeof(a));
    for(int badge=0;badge<64;badge++)c.waitingCompass(badge,true);
    for(int j=0;j<240*240;j++)if(b[j])assert(a[j]==b[j]);
    for(int j=228*240;j<240*240;j++)assert(!a[j]);
  }
  f.stale=true;
  Canvas c(a,800,700),ref(b,800,700);
  tokenPlanet(c,f,true,-1,1);
  tokenPlanet(ref,f,true,6,1);
  assert(!memcmp(a,b,158*240*2));
  Canvas offline(a,800,700),idle(b,800,700);
  tokenPlanet(offline,f,false);
  home(idle,"",0,true,-1);
  assert(!memcmp(a,b,sizeof(b)));
  Canvas missing(b,800,700);
  tokenPlanet(missing,TokenFrame(),true);
  assert(memcmp(a,b,sizeof(b)));
}
static void relief(){
  Canvas c(a,2500,700);
  c.quota(100,false,"01040956","1418");
  Canvas plain(b,2500,700);
  // Compare the labels and the two rows below them to an unraised face.
  plain.label("WEEK LEFT",51,Amber,29);
  plain.label("UPDATED",146,Sky,29);
  for(int y:{51,146})for(int j=y;j<y+16;j++)
    assert(!memcmp(a+j*240+72,b+j*240+72,96*2));
  StatusFrame s;
  assert(s.parse(packet.c_str()));
  Canvas panel(a,2500,700),labels(b,2500,700);
  tokenPlanet(panel,s.tokens,true);
  labels.label("TOKENS TODAY",12,Sky,29);
  assert(!memcmp(a+12*240,b+12*240,16*240*2));
  planet::text(labels,"INPUT",36,83,2,labels.pal.table[Sky][49]);
  planet::text(labels,"OUTPUT",140,83,2,labels.pal.table[Amber][49]);
  for(int y=83;y<99;y++)for(int x=0;x<240;x++)
    if(x<110||x>=130)assert(a[y*240+x]==b[y*240+x]);
  // A two-pixel bevel below the 3px digits, including the decimal.
  int edges=0;
  for(int x=15;x<225;x++)if(a[126*240+x]){
    assert(a[126*240+x]==panel.pal.table[Blue][27]);
    assert(a[125*240+x]==panel.pal.table[Blue][42]);
    ++edges;
  }
  assert(edges>35);
  for(auto hue:{Amber,Sky,Ice}){
    Canvas d(a,1000,800);
    d.metricDot(0,-17.25f,3.f,hue,250);
    auto brightness=[](uint16_t p){return (p>>11)+((p>>5)&63)+(p&31);};
    assert(brightness(a[98*240+119])>brightness(a[102*240+121]));
    uint16_t rim=a[103*240+121];
    assert(hue==Amber?(rim>>11)>(rim&31):(rim&31)>(rim>>11));
  }
  // The longest compact reading keeps the original 15px margins.
  for(auto center:{65,175}){
    Canvas d(a,1000,800);
    planet::breakdown(d,888880000,center,"INPUT",Sky);
    for(int y=104;y<129;y++)for(int x=0;x<240;x++)
      if(x<center-50||x>=center+50)assert(!a[y*240+x]);
  }
}
int main(){protocol();panel();relief();}
