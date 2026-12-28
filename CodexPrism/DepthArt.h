#pragma once
#include <stdlib.h>
#include "PrismArt.h"

namespace prismart {
namespace art {

// Positions in model space, with +Z towards the viewer. Keep rotations
// in Q12 until projection, since the C3 has no floating-point unit.
struct Volume {
  struct P { int x,y,z; };
  Canvas &c;
  int cy,sy,cp,sp,cr,sr;
  explicit Volume(Canvas &canvas):c(canvas){pose(0,0,0);}
  static int sine(int angle){
    int i=(angle>>8)&255, v=qsin(i);
    return (v*256+(qsin(i+1)-v)*(angle&255))>>10;
  }
  static int sinR(int angle,int r){return (sine(angle)*r+2048)>>12;}
  static int cosR(int angle,int r){return sinR(angle+16384,r);}
  int phase(int period) const {return c.phase(period);}
  int sway(int period,int size,int start=0) const {return sinR(phase(period)+start,size);}
  void pose(int yaw,int pitch,int roll){
    yaw+=c.yaw;pitch+=c.pitch;
    cy=sine(yaw+16384);sy=sine(yaw);
    cp=sine(pitch+16384);sp=sine(pitch);
    cr=sine(roll+16384);sr=sine(roll);
  }
  void spark(P p,int size,Tint hue,int power,int offsetY=0){
    // x,y,z below are in sixteenths of a pixel. A near particle has
    // a larger footprint, a brighter core and a longer on-screen path.
    int x=(cy*p.x+sy*p.z)>>8,z=(cy*p.z-sy*p.x)>>8;
    int y=(cp*p.y+((sp*z)>>4))>>8;
    int depth=(cp*z-sp*16*p.y)>>12;
    int u=(cr*x-sr*y)>>12,v=(sr*x+cr*y)>>12;
    int perspective=(345<<12)/(345-(depth>>4));
    int brightness=cap(256+(depth>>3),405);
    int radius=cap(256+(depth>>4),350);
    c.dot((u*perspective)*(1.f/65536),(v*perspective)*(1.f/65536)+(offsetY-9),
          size*radius*(1.f/2560),hue,(power*brightness)>>8);
  }
  static P lerp(P a,P b,int i,int n){
    return {a.x+(b.x-a.x)*i/n,a.y+(b.y-a.y)*i/n,a.z+(b.z-a.z)*i/n};
  }
  void line(P a,P b,int n,int size,Tint h,int light){
    for(int i=0;i<=n;++i)spark(lerp(a,b,i,n),size,h,light);
  }
  void latitude(int y,int r,int n,int size,Tint h,int power){
    for(int i=0;i<n;++i){
      int a=i*65536/n;
      spark({cosR(a,r),y,sinR(a,r)},size,h,power);
    }
  }
  void code();
  void test();
  void think();

  // A tilted halo with two luminous fronts and a second, offset rim.
  // The rear rim always travels farther away than the centre mark.
  void signal(char code){
    bool success=code=='D',question=code=='W';
    Tint hue=c.tint(code),edge=success?Mint:question?Orange:Pink;
    int sweep=phase(success?2090:question?3900:2750);
    int breath=sway(question?2930:1970,3);
    pose(sway(5500,3150),2860+sway(3700,1590),sway(4600,2430));
    for(int j=0;j<2;++j){
      int n=j?80:108;
      for(int i=0;i<n;++i){
        int a=65536*i/n;
        int tail=cap(20-(((j?-sweep:sweep)-a)&65535)/480,20);
        int r=(j?84:73)+breath+sinR(2*a+sweep,3);
        int z=sinR(2*a+sweep,j?19:12)-(j?21:0);
        spark({cosR(a,r),sinR(a,r),z},(j?13:19)+tail/2,
              tail>18?Ice:j?edge:hue,(j?81:144)+tail*5);
      }
    }
    if(success){
      // A small burst of sparks rises through the back of the shell.
      for(int i=0;i<42;++i){
        int u=(phase(2490)+i*25033)&65535,a=i*21570+sweep/3;
        int r=52+sinR(u/2,22);
        spark({cosR(a,r),72-u*155/65536,sinR(a,r)-24},
              14+i%4,edge,43+sinR(u/2,108));
      }
    }
    pose(sway(4310,2250),-930+sway(3760,900),sway(5410,630));
    if(question){
      // Open hook, curved stem and a detached, breathing dot.
      for(int i=0;i<=29;++i){
        int a=34100+i*1350;
        spark({cosR(a,24),-20+sinR(a,20),16+sinR(a,9)},34,Amber,179);
      }
      line({19,-6,23},{0,9,27},7,34,Amber,163);
      line({0,9,27},{0,15,26},2,33,Amber,158);
      spark({0,35,26},58+sway(1540,9),Amber,249);
    }else if(success){
      const P p[]={{-38,-1,6},{-12,24,22},{38,-28,7}};
      for(int j=0;j<2;j++){
        int n=j?20:10;
        for(int i=j;i<=n;++i){
          int k=i+j*10;
          P q=lerp(p[j],p[j+1],i,n);
          int glint=cap(7-abs(k-phase(1550)*42/65536+5),7);
          spark({q.x,q.y+3,q.z-11},25,Mint,102);
          spark(q,36+glint,glint>5?Ice:Green,173+glint*10);
        }
      }
    }else{
      for(int side=-1;side<=1;side+=2){
        for(int i=0;i<=16;++i){
          int y=4*i-32;
          spark({side*y,y,23-y*y/56},35,Red,181+breath*8);
        }
      }
    }
  }
};

inline void Canvas::single(char code){
  Volume v(*this);
  switch(code){
    case 'C':v.code();break;
    case 'T':v.test();break;
    case 'H':v.think();break;
    case 'D':case 'W':case 'E':v.signal(code);break;
    default:thinking();break;
  }
  label(caption(code),211,tint(code));
}
} // namespace art
} // namespace prismart

#include "CodingArt.h"
#include "ThinkingArt.h"
#include "TestingArt.h"
