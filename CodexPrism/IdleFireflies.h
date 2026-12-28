#pragma once
#include "PrismArt.h"

// V2. Eleven fireflies form a luminous relief, then drift apart.
// Model space uses positive Z toward the viewer. One turn = 65536 units.
namespace prismart {
namespace art {
namespace fireflies {
struct Vec {
  float x,y,z;
  Vec operator+(Vec v) const {return {x+v.x,y+v.y,z+v.z};}
  Vec operator*(float f) const {return {x*f,y*f,z*f};}
};
inline float sat(float f){return f<0?0:f>1?1:f;}
inline float soft(float f){f=sat(f);return f*f*(3-2*f);}
inline float square(float f){return f*f;}
inline float bell(float f){return square(square(sat(f)));}
struct Fly {Vec p;float f;};
struct Pose {
  float ca,sa,cb,sb,cr,sr;
  Pose(int a,int b,int r):ca(cs(a)),sa(sn(a)),cb(cs(b)),sb(sn(b)),cr(cs(r)),sr(sn(r)){}
  Vec rotate(Vec p)const{
    float x=ca*p.x+sa*p.z,z=ca*p.z-sa*p.x,y=p.y*cb-z*sb;
    return {cr*x-sr*y,cr*y+sr*x,cb*z+sb*p.y};
  }
};
inline Vec mix(Vec a,Vec b,float f){return a*(1-f)+b*f;}
inline Vec glyphPoint(int i){
  const float u=i<=6?i/6.f:(i-7)/3.f;
  return {i<=6?-62+43*(1-__builtin_fabsf(2*u-1)):6+58*u,
          i<=6?76*u-38:38,i<=6?16+8*sn(int(32768*u)):21-9*u};
}
inline Fly track(int t,int i){
  // The eleven lights keep the same identity even while they swim out of formation.
  static const Vec home[]={{-60,-48,-17},{-24,-45,20},{-76,-6,47},{-6,3,-35},{-50,36,-62},{-13,53,32},{-77,54,-5},
                            {24,-29,-43},{63,-53,44},{67,13,-9},{44,47,38}};
  int a=i*25033;
  float f=soft((.34f-cs(t+16700-i*859))*.997f);
  Vec loose=home[i]+Vec{12*sn(t+a)+8*sn(2*t+3*a),12*cs(2*t+3*a)+3*sn(3*t-a),31*sn(t+2*a)};
  const float breath=1+.041f*sn(3*t-14440);
  Vec p=mix(loose,glyphPoint(i)*breath,f);
  float k=4*f*(1-f);
  p=p+Vec{15*sn(a-t),13*cs(a+t),44*cs(a-2*t)}*k;
  return {p,f};
}
struct Frame {
  Canvas &c;
  const Pose view;
  explicit Frame(Canvas &canvas):c(canvas),view(c.yaw,c.pitch,0){}
  // Stream points into the existing HomeMotion recorder instead of
  // reserving another 21 KiB of 3D vertices on the C3.
  void emit(Vec p,float size,Tint ink,float power){
    if(power<3||size<.4f)return;
    if(c.yaw||c.pitch)p=view.rotate(p);
    float lens=344/(344-p.z);
    float x=p.x*lens,y=p.y*lens;
    float fade=soft((111-__builtin_fabsf(x))/14)*soft((93-__builtin_fabsf(y))/16);
    float light=sat((p.z+120)/220);
    c.dot(x,y-10,size*lens,ink,int(fade*power*(.37f+1.01f*light)));
  }
  void generate(int t) {
    const Pose body(int(5100*sn(t*2+16800)-480),int(3850+880*cs(2*t-18000)),int(-140+470*sn(t+7000)));
    float b=sn(3*t-14440);
    const Vec drift={0,-3+3*b,12*sn(2*t-16500)};
    auto world=[&](Vec p,float amount){
      return mix(p,body.rotate(p),.18f+.82f*amount)+drift;
    };
    // Distant glints across several depth planes. Near ones drift quicker.
    for(int j=0;j<66;j++){
      int a=j*25033;
      float key=bell(.5f+.5f*cs(3*t+a));
      float back=sn(a*2+7600);
      float z=85*back-42;
      float radius=1-z/350;
      float x=90*sn(a)+9*sn(t-a),y=74*cs(3*a+4200)+6*cs(2*t+a);
      float room=soft((x*x+1.25f*y*y-1300)/2800);
      emit({x*radius,y*radius,z},1+.63f*key,j%6?Sky:Mint,room*(33+63*key));
    }
    Fly home[11];
    for(int i=0;i<11;i++)home[i]=track(t,i);
    // A fine rear edge, perspective struts and three runs of brighter beads.
    for(int i=0;i<11;i++){
      float f=home[i].f;
      Tint h=i<7?Sky:Mint;
      float amp=soft((f-.39f)*1.68f);
      if(amp<.004f)continue;
      for(int k=0;k<=8;k++){
        float v=k/8.f;
        Vec p=home[i].p+Vec{0,0,-32*v*amp};
        emit(world(p,f),1.14f+(k==8?.61f:0),k==8?Lilac:Blue,amp*(k==8?116:64+20*cs(t*4-k*4000-1100*i)));
      }
      if(i==6||i==10)continue;
      float joint=soft((f*home[i+1].f-.56f)*2.27f);
      if(joint*132<3)continue;
      for(int k=1;k<8;k++){
        float ratio=k/8.f;
        Vec p=mix(home[i].p,home[i+1].p,ratio);
        float glint=bell(.5f+.5f*cs(4*t-i*6350-int(ratio*6350)));
        emit(world(p,f),1.45f+.24f*glint,h,joint*(79+53*glint));
        emit(world(p+Vec{0,0,-32*joint},f),1.25f,i<7?Violet:Blue,joint*84);
        if(k%2==0)for(int row=1;row<=4;row++){
          float v=row*.2f;
          emit(world(p+Vec{0,0,-32*v*joint},f),1.f,Blue,joint*(26+15*(1-v)));
        }
      }
    }
    // Small elastic tri-filament tails. Each tip follows its own earlier 3D path.
    for(int i=0;i<11;i++){
      int a=i*25033;
      auto fly=home[i];float f=fly.f;
      float breathe=.5f+.5f*cs(3*t-1740*i);
      Tint h=i<7?Sky:Mint;
      Vec p=world(fly.p,f);
      const float ux=cs(t+a),uy=sn(t+a);
      for(int k=1;k<22;k++){
        float v=k/22.f;
        float light=(1-f)*square(1-v);
        if(135*light<3)break;
        Fly old=track(t-216*k,i);
        float wave=sn(5*t+3*a-k*1310)*v;
        auto tail=world(old.p,old.f)+Vec{21*v*ux+wave*4,16*v*uy+wave*5,-22*v};
        emit(tail,1.79f-.9f*v,h,135*light);
        if(k%2==0)for(int j=-1;j<=1;j+=2){
          float w=j*5*sn(32768*k/22);
          emit(tail+Vec{w*uy,-w*ux,-3},1.17f,i%3?Mint:Lilac,light*115);
        }
      }
      float pulse=bell(.5f+.5f*cs(4*t-i*6350));
      emit(p,3.4f+.49f*breathe+.37f*pulse-.54f*f,h,131+26*breathe+28*pulse-19*f);
      emit(p,1.67f+.41f*breathe,Ice,181+27*pulse);
    }
  }
};
} // namespace fireflies

inline void Canvas::idle(){
  // Start each idle session with the prompt assembled, as in the V2 study.
  uint32_t ms=(idleTime%16000+4550)%16000;
  fireflies::Frame(*this).generate(int((ms<<16)/16000));
}

} // namespace art
} // namespace prismart
