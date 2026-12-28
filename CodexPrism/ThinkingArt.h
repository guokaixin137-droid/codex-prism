#pragma once
#include "DepthArt.h"

namespace prismart {
namespace art {

// Three skewed orbits deliver a pulse to the core every four seconds.
// Q4 positions keep the small arcs smooth through parallax and projection.
struct AtomicThought : Volume {
  const int clock,beat,breath,core;
  explicit AtomicThought(Canvas& canvas):Volume(canvas),
    clock(phase(12000)),beat(phase(4000)),breath(128-cosR(beat,128)),
    core(15+breath/52){}
  static int squared(int x){return x*x;}
  static int envelope(int age,int span){
    int d=cap(span-abs(age),span)*256/span;
    return d*d*(768-2*d)>>16;
  }
  // Foreshortening and the occlusion of rear paths are view-dependent.
  void light(P p,int size,Tint hue,int strength,bool strand=true){
    int x=(cy*p.x+sy*p.z)>>12,z=(cy*p.z-sy*p.x)>>12;
    int y=(cp*p.y+sp*z)>>12,depth=(cp*z-sp*p.y)>>12;
    int u=(cr*x-sr*y)>>12,v=(sr*x+cr*y)>>12;
    int scale=(345<<12)/(345-(depth>>4));
    int nx=(u*scale)>>12,ny=(v*scale)>>12;
    if(strand){
      int d=squared(nx>>4)+squared(ny>>4);
      int a=cap((d-squared(core-3))*256/(16*core),256);
      int cut=depth<0?246:180;
      strength=strength*(256-(cut*(256-a)>>8))>>8;
    }
    int k=cap(250+depth/7,385),r=cap(252+depth/15,342);
    c.dot(nx/16.f,ny/16.f-9,size*r/2560.f,hue,strength*k>>8);
  }
  void orbit(int j){
    // Cache each plane's pose once for its 108 particles and the spark.
    const int plane=j*65536/3,dt=beat-2000-10700*j;
    const int dip=sinR(cap(dt,15000)*32768/15000,11*16);
    const int angle=plane+sinR(clock*2+plane,1300);
    const int ca=sine(angle+16384),sa=sine(angle);
    const int height=29*16+cosR(beat+plane,5*16);
    auto knot=[&](int a)->P{
      int r=76*16+sinR(2*a+3*clock,67)-dip;
      int x=cosR(a,r),y=sinR(a,height);
      int z=sinR(a,49*16)+sinR(2*a+plane,6*16);
      return {((ca*x+2048)>>12)-((sa*y+2048)>>12),
              ((sa*x+2048)>>12)+((ca*y+2048)>>12),z};
    };
    Tint h=j==0?Lilac:j==1?Sky:Mint;
    int spin=j*21845+(j==1?3:2)*clock+sinR(beat-j*9100,3000);
    int fire=envelope(beat-7800-j*10700,7690);
    const int n=108;
    for(int i=0;i<n;i++){
      int a=spin-i*65536/n;
      int tail=cap(9-i,9);
      int lightness=81+tail*5+fire/8;
      light(knot(a),14+tail*2/3+(i==0?4:0),i==0?Ice:h,lightness);
    }
    // Stagger three sparks on curved paths from the orbit to the core.
    if(dt<0||dt>21900)return;
    for(int i=0;i<15;i++){
      int u=dt-i*475;
      if(u<0||u>15000)continue;
      int linear=u*1024/15000;
      int f=linear*linear*(3072-2*linear)>>20;
      int a=spin+(f*9);
      P p=knot(a);
      int arc=sinR(f*32,8*16);
      p={p.x*(1024-f)>>10,(p.y*(1024-f)>>10)-arc,p.z*(1024-f)>>10};
      int alpha=cap(u/7,256)*cap((15000-u)/8,256)>>8;
      light(p,28-i,i==0?Ice:h,(177-i*10)*alpha>>8,false);
    }
  }
  void nucleus(){
    // Equal area bands, with fewer points near each pole.
    int hit=envelope(beat-16600,5100)+envelope(beat-27300,5100)+envelope(beat-38000,5100);
    const int lat[]={-80,-53,-26,0,26,53,80},n[]={5,8,11,12,11,8,5};
    const int radius=(core+hit/96)*16;
    for(int row=0;row<7;row++){
      int b=lat[row]*16384/90;
      int r=cosR(b,radius),y=sinR(b,radius);
      for(int k=0;k<n[row];k++){
        int a=3*clock+k*65536/n[row]+row*20723;
        int x=cosR(a,r),z=sinR(a,r);
        int glint=cosR(a+row*1710-2*beat,45);
        light({x,y,z},17,(row==1&&k%2)?Sky:Blue,
              100+glint+hit/6,false);
      }
    }
    c.dot(0,-9,6.f+breath/75.f,Blue,54+hit/6);
    c.dot(0,-9,3.24f+breath/170.f+hit/150.f,Ice,143+breath/4+hit/4);
    if(beat>38000&&beat<60400){
      int age=beat-38000;
      int r=18*16+age*16/485;
      int glow=sinR(age*32768/22400,91);
      for(int j=0;j<52;j++){
        int a=j*65536/52;
        light({cosR(a,r),sinR(a,r),0},15,Sky,glow,false);
      }
    }
  }
  void draw(){
    pose(sinR(clock,2220),sinR(2*clock,1840),-1290+sinR(clock,2400));
    for(int j=0;j<3;j++)orbit(j);
    nucleus();
  }
};

inline void Volume::think(){AtomicThought(c).draw();}

} // namespace art
} // namespace prismart
