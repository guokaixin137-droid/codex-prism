#pragma once
#include "TokenArt.h"
#include "StatusFrame.h"

namespace prismart {

// Only a successfully parsed status frame resets the clock. Neither a tap
// nor a USB control/diagnostic message implies fresh data.
struct SyncDisplay {
  enum Phase { Boot, Live, Quiet, Lost };
  enum { GraceMs=15000, LostMs=60000, FadeMs=640 };
  Phase phase=Boot;
  uint32_t lastSync=0;
  bool online() const {return phase==Live;}
  const char *name() const {
    return phase==Live?"live":phase==Boot?"boot":phase==Quiet?"quiet":"lost";
  }

  void tick(uint32_t now){
    // Latch Lost so an unplugged board cannot show an old snapshot again
    // when millis() rolls over. Stop counting once the fade has settled.
    uint32_t age=now-lastSync;
    if(phase!=Lost){
      if(age>=LostMs)phase=Lost;
      else if(age>=GraceMs)phase=Quiet;
    }
    uint32_t elapsed=now-prev;
    prev=now;
    if(online()){
      level+=elapsed>FadeMs-level?FadeMs-level:elapsed;
    }else{
      if(phase==Quiet&&elapsed>age-GraceMs)elapsed=age-GraceMs;
      level-=elapsed>level?level:elapsed;
    }
  }
  void accept(uint32_t now){
    tick(now);
    lastSync=now;
    phase=Live;
  }

  // Opacity in [0,32]. Reverse an interrupted fade from its current point.
  int opacity() const {
    int x=int(level)*256/FadeMs;
    return (x*x*(768-2*x)+(1<<18))>>19;
  }

  // Data screens dissolve into V2 without an extra 115 KiB framebuffer.
  // Home uses its own particle morph. The selected tab never changes here.
  void panel(art::Canvas &c,int page,const StatusFrame &s,const DataTilt &browse) const {
    const int alpha=opacity();
    if(alpha){
      if(page==Navigation::Quota)
        c.quota(s.percent,s.stale,s.reset,s.updated,
                browse.countdown?s.countdown(c.now-lastSync):-1);
      else tokenPlanet(c,s.tokens,true,browse.day,s.tokenMonth);
      if(alpha==32)return;
      for(int i=0;i<228*240;++i){
        const uint16_t p=c.px[i];
        c.px[i]=(((p&0xf81f)*alpha>>5)&0xf81f)|(((p&0x07e0)*alpha>>5)&0x07e0);
      }
    }
    const int fade=c.fade;
    c.fade=fade*(32-alpha)/32;
    c.idle();
    c.fade=fade;
    // Let the previous metric caption recede before the idle label appears.
    if(alpha<16)c.label("CODEX",211,art::Ice,(48+c.textBoost())*(16-alpha)/16-c.textBoost());
  }

  void indicator(art::Canvas &c) const {
    using namespace art;
    if(phase==Boot||phase==Live)return;
    const int x=182,y=231;
    if(phase==Quiet){
      // Warm, slow pulse beside the tab strip, below the text and tilt area.
      int light=35+int(8*sn(c.phase(3600)));
      for(int j=-4;j<=4;++j)for(int i=-4;i<=4;++i){
        int r=i*i+j*j;
        if(r<=16)c.box(x+i,y+j,1,1,c.pal.table[Amber][r<4?light:light*(19-r)/60]);
      }
      return;
    }
    // A slashed plug in the same footprint as a single tab marker.
    uint16_t amber=c.pal.table[Amber][47];
    for(int d=-3;d<=3;d+=6)c.box(x+d-1,y-8,2,5,amber);
    c.box(x-6,y-4,12,2,amber);
    c.box(x-5,y-2,2,5,amber);
    c.box(x+3,y-2,2,5,amber);
    c.box(x-4,y+2,8,2,amber);
    c.box(x-1,y+4,2,3,amber);
    for(int i=-7;i<=7;++i)c.box(x+i-2,y-i-2,5,4,0);
    for(int i=-7;i<=7;++i)c.box(x+i-1,y-i-1,2,2,c.pal.table[Amber][57]);
  }
private:
  uint32_t prev=0,level=0;
};
} // namespace prismart
