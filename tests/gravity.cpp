#include <assert.h>
#include <stdio.h>
#include "../CodexPrism/Gravity.h"

struct Rig {
  Gravity g;
  uint32_t now=0;
  const float *axis=nullptr;
  int read(int16_t a,int16_t b,int16_t c,bool tap=false,uint32_t dt=25){
    const int16_t xyz[]={a,b,c};
    now+=dt;
    int focus=g.sample(xyz,axis,now,tap);
    g.tick(now);
    assert(g.x>=-1 && g.x<=1 && g.y>=-1 && g.y<=1);
    return focus;
  }
  int hold(int16_t a,int16_t b,int16_t c,int frames=35,uint32_t dt=25){
    int focus=0;
    for(int i=0;i<frames;++i){
      int step=read(a,b,c,false,dt);
      if(step){
        assert(!focus);
        focus=step;
      }
    }
    return focus;
  }
};

int main(){
  Rig flat;
  assert(flat.hold(0,0,256)==0);
  for(int i=0;i<120;++i){
    assert(!flat.read(i%9-4,3-i%7,254+i%5));
    assert(!flat.g.x && !flat.g.y);
  }
  assert(!flat.read(35,0,254));
  assert(!flat.read(35,0,254));
  float first=flat.g.x;
  assert(first>0 && first<.25f);
  assert(!flat.hold(35,0,254,20));
  assert(flat.g.x>.44f && flat.g.x<.55f && !flat.g.y);
  assert(!flat.hold(0,-45,252));
  assert(flat.g.y<-.6f && !flat.g.x);
  // Crossing the gesture threshold focuses once. A partial return
  // should not release the latch, but a level sample sequence must.
  assert(flat.hold(68,0,247)==0 && flat.g.x==1);
  assert(flat.hold(90,0,240)==-1);
  assert(!flat.hold(42,0,253));
  assert(!flat.hold(90,0,240));
  assert(!flat.hold(0,0,256));
  assert(flat.hold(-90,0,240)==1 && flat.g.x==-1);

  Rig side;
  // A moving start must not set a diagonal zero level.
  assert(!side.hold(0,0,256,20));
  assert(!side.hold(0,256,0));
  assert(!side.hold(30,254,0,20));
  assert(side.g.y>.35f && !side.g.x);
  assert(side.hold(0,240,90,20,65)==-1);
  assert(side.g.x==1 && !side.g.y);
  const float reverse[]={0,-1,0};
  Rig saved;
  saved.axis=reverse;
  assert(!saved.hold(0,0,-256));
  assert(saved.hold(0,90,-240)==1 && saved.g.x==-1);
  const float invalid[][3]={{0,0,1},{0,0,0},{NAN,0,0},{INFINITY,1,0}};
  for(auto entry:invalid){
    Rig fallback;
    fallback.axis=entry;
    assert(!fallback.hold(0,0,256));
    assert(fallback.hold(90,0,240)==-1);
  }

  Rig noise;
  noise.now=0xfffffbe0u;
  assert(!noise.hold(0,0,256));
  assert(!noise.read(256,0,0,false,70));
  assert(!noise.hold(0,0,256,2));
  assert(!noise.g.x);
  assert(!noise.read(256,0,0,true)); // tap and its rebound span millis wrap
  assert(!noise.hold(180,0,183,4));
  assert(!noise.hold(0,0,256,10));
  assert(!noise.g.x && !noise.g.y);
  assert(noise.hold(90,0,240)==-1);
  for(int i=0;i<10;++i){
    assert(!noise.read(0,0,0));
    assert(!noise.read(32000,-30000,800));
  }
  assert(noise.g.x>0 && noise.g.x<.5f);
  noise.g.tick(noise.now+=600);
  assert(!noise.g.x && !noise.g.y);
  assert(!noise.hold(90,0,240)); // disconnected time cannot count as re-centering
  assert(!noise.hold(0,0,256));
  assert(noise.hold(90,0,240)==-1);
  puts("Gravity calibration, parallax, taps, focus, reconnect and rollover passed.");
}
