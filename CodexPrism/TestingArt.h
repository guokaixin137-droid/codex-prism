#pragma once
#include "DepthArt.h"

namespace prismart {
namespace art {

// Testing A. Q8 world positions and Q6 screen positions. A turn is 65536.
// Keep all trigonometry on the existing C3 sine table, including highlights.
struct VortexFlask : Volume {
  const int t;
  explicit VortexFlask(Canvas& canvas):Volume(canvas),t(phase(12000)){}
  static constexpr int rad(double a){return int(a*10430.37835047+.5);}
  static int smooth(int x){
    x=cap(x,1024);
    return x*x*(3072-2*x)>>20;
  }
  static int glint(int a){
    int v=(4096+sine(a+16384))>>1;
    const int v2=v*v>>12,v4=v2*v2>>12;
    return ((v4*v4>>12)*v4)>>12;
  }

  // Compare depth only in neighbouring 8 px cells. Store the unattenuated
  // strength separately so crossings do not depend on drawing order.
  struct Particle {
    int16_t x,y,z,next;
    uint16_t size,light;
    uint8_t hue,cover;
  };
  struct Scratch {
    int16_t cells[32*32];
    Particle points[DotFrame::Capacity];
  };
  static Scratch& scratch(){
    static Scratch s; // Shared by consecutive renders, not on the loop stack.
    return s;
  }
  int count=0;
  static int cell(int x,int y){return ((x+8192)>>9)+32*((y+8192)>>9);}

  void emit(int x,int y,int z,int size,Tint hue,int power){
    int X=(cy*x+sy*z)>>12,w=(cy*z-sy*x)>>12;
    int Y=(cp*y+sp*w)>>12,Z=(cp*w-sp*y)>>12;
    int lens=(302<<20)/((302<<8)-Z);
    int u=((((cr*X-sr*Y)>>12)*lens+8192)>>14);
    int v=((((sr*X+cr*Y)>>12)*lens+8192)>>14);
    // The surface never crosses the lens or footer at maximum sensor tilt.
    if(abs(u)>=115*64||abs(v)>=99*64||count>=DotFrame::Capacity)return;
    int light=power*(4096+Z*17/156)>>12;
    if(abs(v)>90*64)light=light*smooth((99*64-abs(v))*16/9)>>10;
    if(light<4)return;
    int r=(size*lens+2048)>>12; // Q8 projected radius
    v-=11*64;
    Scratch &s=scratch();
    int bin=cell(u,v);
    Particle& p=s.points[count];
    p.x=u;p.y=v;p.z=Z>>4;p.size=r;p.hue=hue;p.light=light;
    p.next=s.cells[bin];
    p.cover=0;
    if(light>40&&r>=256){
      p.cover=cap(smooth((light-40)*1024/86)>>2,255);
      s.cells[bin]=count;
    }
    ++count;
  }
  void paint(){
    Scratch &s=scratch();
    for(int i=0;i<count;++i){
      const Particle &p=s.points[i];
      const int bin=cell(p.x,p.y);
      int mask=0;
      for(int row=bin-32;row<=bin+32;row+=32)for(int k=row-1;k<=row+1;++k){
        for(int j=s.cells[k];j>=0;j=s.points[j].next){
          const Particle &q=s.points[j];
          int dz=q.z-p.z;
          if(dz<=9*16)continue;
          int dx=p.x-q.x,dy=p.y-q.y,d2=dx*dx+dy*dy;
          int r=cap(83+((q.size*108)>>8),7*64);
          int rr=r*r;
          if(d2>=rr)continue;
          int opacity=((rr-d2)*q.cover/rr)*smooth((dz-9*16)*64/22)>>10;
          if(opacity>mask)mask=opacity;
        }
      }
      int light=p.light*(65536-mask*228)>>16;
      c.dot(p.x/64.f,p.y/64.f,p.size/256.f,Tint(p.hue),light);
    }
  }

  void rim(int y,int r,int n,Tint hue,int size,int base,int shine,int shift=0){
    for(int k=0;k<n;++k){
      int a=k*65536/n;
      int key=glint(a-rad(2.64)-shift)+glint(a-rad(.29)-shift)*72/100;
      int light=((base+((shine*key)>>12))*(3441+sinR(a,1352))+2048)>>12;
      emit(cosR(a,r*256),y*256,sinR(a,r*256),size+((54*key)>>12),hue,light);
    }
  }
  void glass(){
    rim(-69,23,43,Amber,474,101,70,sinR(2*t,rad(.2)));
    rim(-64,21,34,Orange,379,94,40);
    rim(55,62,108,Amber,451,105,67,cosR(2*t,rad(.23)));
    rim(50,65,76,Orange,330,45,43);
    // The curved shoulder and rolled foot of the lathed profile sampled
    // at 6.5 px (glass ribs) and 3.09 px (silhouette). No runtime pow().
    static const uint16_t ribs[]={
      4096,4096,4096,4096,4096,4096,4096,4562,5606,6742,
      7934,9168,10436,11731,13050,14391,15751,16842,16399};
    static const uint16_t edge[]={
      4096,4096,4096,4096,4096,4096,4096,4096,4096,4096,
      4096,4096,4096,4096,4244,4690,5180,5696,6231,6780,
      7342,7914,8496,9086,9683,10288,10899,11516,12139,12766,
      13399,14036,14678,15324,15974,16575,16869,16748,16317};
    for(int j=0;j<12;++j){
      const int a=j*65536/12+t,shine=glint(a-rad(.46))+glint(a-rad(2.76));
      const int base=24+((36*shine)>>12)+sinR(a,11);
      for(int k=0;k<19;++k){
        int h=-63*256+k*1664,r=ribs[k];
        int dim=cap((h-9*256)*49/(18*256),49);
        emit(cosR(a,r),h,sinR(a,r),302+((46*shine)>>12),Amber,(base*(100-dim)+50)/100);
      }
    }
    for(int s=-1;s<=1;s+=2){
      int a=(s<0?32768:0)+s*(rad(.13)-sinR(t,rad(.16)));
      for(int k=0;k<39;++k){
        int h=-63*256+(k*309*256+50)/100,r=edge[k];
        emit(cosR(a,r),h,sinR(a,r),453,Amber,119+cosR(k*rad(.31)-3*t,47));
        if(k%3==0){
          int key=glint(2*t+h*rad(.064)/256+s*rad(1));
          emit(91*r*s/100,h,r*2/5,389,Ice,82*key>>12);
        }
      }
    }
  }

  void swirl(){
    for(int i=0;i<177;++i){
      int a=i*204472/177-4*t;
      int r=10*256+19*smooth(i*5120/177)/4+23*256*i/177;
      int y=16*256+33*256*i/177+cosR(a+2*t,4*256)-sinR(i*32768/177,9*256);
      int light=(110+((62*glint(a+5*t+i*rad(3)/177))>>12))*(2949+sinR(a,1147))>>12;
      emit(cosR(a,r),y,sinR(a,r),425+82*i/177,i<82?Amber:Orange,light);
    }
    for(int i=0;i<64;++i){
      int a=i*1024,r=33*256+sinR(3*a+2*t,512);
      emit(cosR(a,r),9*256+cosR(a-3*t,1024),sinR(a,r),389,Mint,63+(56*glint(a+3*t)>>12));
    }
    for(int i=0;i<31;++i){
      int f=(i*27591+t*(2+i%4))&65535,a=i*rad(2.4)+4*t;
      int r=13*256+34*smooth(f>>6)/4;
      emit(cosR(a,r),12*256+((37*f)>>8),sinR(a,r),397+i%3*90,i%3?Amber:Mint,sinR(f/2,121));
    }
  }
  void bubbles(){
    for(int i=0;i<13;++i){
      int f=(i*40503+t*(3+i%3))&65535;
      int a=5*t+i*rad(2.4)+int((uint32_t(f)*rad(5.5))>>16);
      int r=8*256+4*smooth((25559-f)*3/64);
      int x=cosR(a,r),z=sinR(a,r),y=38*256-f/2;
      int fade=smooth(f*10/64)*smooth((65536-f)*6/64)>>10;
      int size=371+(i%4)*113;
      emit(x,y,z,size,i%4?Mint:Ice,155*fade>>10);
      if(i%3==0)emit(x-141,y-141,z,size*47/100,Ice,145*fade>>10);
    }
  }
  void draw(){
    static_assert(261+228+104+177+64+31+18<=DotFrame::Capacity,"Flask needs more transition points");
    memset(scratch().cells,0xff,sizeof(scratch().cells));count=0;
    pose(sinR(t,rad(.11)),rad(.303)+cosR(2*t,rad(.094)),sinR(2*t+rad(.28),rad(.14)));
    glass();swirl();bubbles();
    paint();
  }
};
inline void Volume::test(){VortexFlask(c).draw();}

} // namespace art
} // namespace prismart
