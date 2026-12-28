#pragma once
#include <stdint.h>
#include <string.h>
#include "Navigation.h"

// 240 x 240, row-major, host-endian RGB565. All drawing stays on the
// caller's framebuffer. The bright pass uses fractional-pixel positions.
namespace prismart {
namespace art {
enum Tint { Ice, Blue, Sky, Mint, Lilac, Amber, Pink, Orange, Violet, Green, Red, Tints };
static const uint8_t rgb[Tints][3] = {
  {193,237,255},{33,137,255},{61,196,255},{36,255,217},{177,117,255},
  {255,182,66},{255,76,135},{255,108,32},{117,126,255},{64,255,149},{255,52,49}
};

inline int cap(int x,int hi) { return x < 0 ? 0 : (x > hi ? hi : x); }
inline uint16_t pack(int r,int g,int b) {
  return uint16_t((r>>3)<<11 | (g>>2)<<5 | (b>>3));
}
inline uint16_t add(uint16_t a,uint16_t b) {
  int r=(a>>11)+(b>>11), g=((a>>5)&63)+((b>>5)&63), blue=(a&31)+(b&31);
  return uint16_t(cap(r,31)<<11 | cap(g,63)<<5 | cap(blue,31));
}
struct Shades {
  uint16_t table[Tints][64];
  Shades() {
    for(int h=0;h<Tints;++h) for(int i=0;i<64;++i) {
      int white=i>48 ? (i-48)*7 : 0;
      int r=rgb[h][0]*i/63+white, g=rgb[h][1]*i/63+white, b=rgb[h][2]*i/63+white;
      table[h][i]=pack(cap(r+3,255),cap(g+2,255),cap(b+3,255));
    }
  }
};
inline const Shades &shades() {
  static const Shades s;
  return s;
}

// One turn = 65536 units. Linear interpolation of a quarter-wave table
// avoids thousands of trigonometric calls on the C3's soft-float CPU.
inline int qsin(int i) {
  static const int16_t lut[]={
    0,402,804,1205,1606,2006,2404,2801,3196,3590,3981,4370,4756,5139,
    5520,5897,6270,6639,7005,7366,7723,8076,8423,8765,9102,9434,9760,
    10080,10394,10702,11003,11297,11585,11866,12140,12406,12665,12916,
    13160,13395,13623,13842,14053,14256,14449,14635,14811,14978,15137,
    15286,15426,15557,15679,15791,15893,15986,16069,16143,16207,16261,
    16305,16340,16364,16379,16384};
  int j=i&63;
  int v=lut[(i&64)?64-j:j];
  return (i&128)?-v:v;
}
inline float sn(int a) {
  int i=(a>>8)&255, v=qsin(i);
  return (v*256+(qsin(i+1)-v)*(a&255))*(1.0f/4194304);
}
inline float cs(int a) { return sn(a+16384); }

// Compact 5 x 7 uppercase numerals and labels, one column per byte.
inline const uint8_t *glyph(char ch) {
  static const uint8_t colon[]={0,0,36,0,0};
  if(ch==':')return colon;
  static const uint8_t letters[][5]={
    {62,81,73,69,62},{0,66,127,64,0},{98,81,73,73,70},{34,65,73,73,54},
    {24,20,18,127,16},{39,69,69,69,57},{62,73,73,73,50},{1,113,9,5,3},
    {54,73,73,73,54},{38,73,73,73,62},
    {126,9,9,9,126},{127,73,73,73,54},{62,65,65,65,34},{127,65,65,34,28},
    {127,73,73,73,65},{127,9,9,9,1},{62,65,73,73,122},{127,8,8,8,127},
    {0,65,127,65,0},{32,64,65,63,1},{127,8,20,34,65},{127,64,64,64,64},
    {127,2,12,2,127},{127,4,8,16,127},{62,65,65,65,62},{127,9,9,9,6},
    {62,65,81,33,94},{127,9,25,41,70},{38,73,73,73,50},{1,1,127,1,1},
    {63,64,64,64,63},{31,32,64,32,31},{63,64,56,64,63},{99,20,8,20,99},
    {7,8,112,8,7},{97,81,73,69,67},{8,8,8,8,8},{67,35,8,98,97},{0,0,0,0,0}
  };
  return letters[ch>='0'&&ch<='9'?ch-'0':ch>='A'&&ch<='Z'?ch-'A'+10:
                 ch=='-'?36:ch=='%'?37:38];
}

// Home can capture its geometry before rasterisation. Keep sub-pixel
// positions and the two palette entries in a blend, even mid-transition.
struct DotFrame {
  struct Point {
    int16_t x,y;              // 1/64 px, relative to the optical centre
    uint16_t size,power;      // 1/4096 px and unscaled light
    uint8_t hue,other,mix;
  };
  enum { Capacity=896 };
  Point dots[Capacity];
  int count,starts[9],nodes;
  char text[16];
  Tint ink;
  int level;
  bool defer;
  void begin(bool captureOnly){
    count=nodes=0;
    text[0]=0;
    defer=captureOnly;
  }
};

struct Canvas {
  uint16_t *px;
  uint32_t now;
  uint32_t codingTime=now;
  uint32_t idleTime=now;
  const Shades &pal;
  int fade;
  float zoom;
  bool daylight;
  // Reserve the Home/Quota footer for type even at maximum tilt.
  int dotBottom=208;
  float viewX=0,viewY=0;
  int yaw=0,pitch=0;
  void view(float x,float y){
    viewX=x;viewY=y;
    yaw=int(x*2840);pitch=int(y*2110);
  }
  int textBoost() const {return daylight?20:0;}
  DotFrame *record=nullptr;
  Canvas(uint16_t *buffer, uint32_t ms, uint32_t age,bool bright=true)
    :px(buffer),now(ms),pal(shades()),daylight(bright) {
    float f=age<420 ? 1.0f-age/420.f : 0.f;
    zoom=1.f-.16f*f*f;
    // Full-output preset: bright cores at panel white, graduated halos.
    fade=(daylight?480:256)-int(155.f*f*f);
    memset(px,0,240*240*sizeof(*px));
  }
  int phase(uint32_t period) const {return int(((now%period)<<16)/period);}

  // Gaussian core + broad halo, indexed by squared distance.
  void dot(float x,float y,float size,Tint hue,int power,Tint other=Ice,int mix=0) {
    // Capture and direct drawing must hit the same falloff bin. Otherwise
    // an unchanged satellite can flicker while a different one morphs.
    const uint16_t fixedSize=uint16_t(size*4096+.5f);
    size=fixedSize/4096.f;
    if(record){
      if(record->count<DotFrame::Capacity){
        // Round towards negative infinity on both sides of the centre.
        // A shift by a whole number of pixels preserves the raster grid.
        record->dots[record->count++]={int16_t(int(x*64+8192)-8192),int16_t(int(y*64+8192)-8192),
            fixedSize,uint16_t(power),uint8_t(hue),uint8_t(other),uint8_t(mix)};
      }
      if(record->defer)return;
    }
    static const uint8_t profile[]={
      255,215,183,156,134,116,101,88,78,69,62,56,51,47,43,40,38,35,33,32,
      30,29,28,27,26,25,24,23,23,22,21,21,20,20,19,19,18,18,17,17,17,16,
      16,15,15,15,14,14,14,13,13,13,13,12,12,12,11,11,11,11,10,10,10,10,
      9,9,9,9,9,8,8,8,8,8,8,7,7,7,7,7,7,6,6,6,6,6,6,6,5,5,5,5,5,5,5,
      5,5,5,4,4,4,4,4,4,4,4,4,4,3,3,3,3,3,3,3,3,3,3,3,3,3,3,3,2,2};
    int light=(power*fade)>>8;
    if(light<5||size<.4f)return;
    if(daylight)size*=1.12f;
    int cx=int(480.5f+x*(4.f*zoom)),cy=int(469.5f+y*(4.f*zoom));
    int rad=int(size*3.22f)+1;
    int left=cap((cx>>2)-rad,239),right=cap((cx>>2)+rad,239);
    int top=cap((cy>>2)-rad,239),bot=cap((cy>>2)+rad,dotBottom);
    int k=int(112.f/(size*size)+.5f);
    const uint16_t *row=pal.table[hue];
    for(int j=top;j<=bot;++j){
      int dy=4*j-cy,dx=4*left-cx,v=dy*dy;
      uint16_t *dst=px+240*j+left;
      for(int i=left;i<=right;++i,++dst,dx+=4){
        unsigned int q=unsigned((dx*dx+v)*k)>>8;
        if(q>=sizeof(profile))continue;
        unsigned int a=(profile[q]*light+512)>>10;
        if(!a)continue;
        if(a>63)a=63;
        uint16_t ink=row[a];
        if(mix){
          const uint16_t b=pal.table[other][a];
          // Red and blue are separated by six bits, enough for Q5.
          int rb=((ink&0xf81f)*(32-mix)+(b&0xf81f)*mix)>>5;
          int g=((ink&0x07e0)*(32-mix)+(b&0x07e0)*mix)>>5;
          ink=(rb&0xf81f)|(g&0x07e0);
        }
        *dst=add(*dst,ink);
      }
    }
  }
  void box(int x,int y,int w,int h,uint16_t c) {
    for(int j=cap(y,240);j<cap(y+h,240);++j)
      for(int i=cap(x,240);i<cap(x+w,240);++i) px[j*240+i]=c;
  }
  // Keep the halo additive, but paint an opaque side and a lit face over
  // it. Otherwise full backlight washes out the step between the two.
  void metricDot(float x,float y,float r,Tint hue,int power){
    const Tint side=hue==Amber?Orange:hue==Mint?Sky:Blue;
    dot(x,y,r,hue,power*2/3);
    // Quarter pixels, on the same grid as dot(). Light from upper left.
    int cx=int(480.5f+x*4*zoom),cy=int(469.5f+y*4*zoom);
    int radius=int(3.6f*r+.5f),rr=radius*radius;
    if(!rr)return;
    int dx=(radius+2)/4,dy=(radius+1)/2;
    int left=cap((cx-2*radius)>>2,239),right=cap((cx+2*radius)>>2,239);
    int top=cap((cy-2*radius)>>2,239),bottom=cap((cy+2*radius)>>2,dotBottom);
    for(int j=top;j<=bottom;j++)for(int i=left;i<=right;i++){
      int u=4*i-cx+dx,v=4*j-cy+dy;
      if(u*u+v*v<=rr){
        int a=u+dx,b=v+dx;
        int q=24*(a*a+b*b)/rr;
        px[j*240+i]=q<5?0xffff:pal.table[hue][cap(74-q,63)];
      }else{
        u-=2*dx;v-=radius;
        if(u*u+v*v<=rr)px[j*240+i]=pal.table[side][v<0?46:33];
      }
    }
  }
  // Cells are painted left-to-right and top-to-bottom. Neighbours cover
  // the seams. Keep the horizontal overhang within the 1px type gutter.
  void typeCell(int x,int y,int w,int h,uint16_t face,Tint rim,int bits,int row){
    if(rim==Tints){box(x,y,w,h,face);return;}
    if(h>=3)box(x+1,y+2,w,h,pal.table[rim][daylight?27:21]);
    box(x+1,y+1,w,h,pal.table[rim][daylight?42:34]);
    box(x,y,w,h,face);
    if(!row||!(bits&(1<<(row-1))))box(x,y,w,1,add(face,pal.table[Ice][13]));
    if(h>=3&&!(bits&(1<<(row+1))))box(x,y+h-1,w,1,pal.table[Ice][54]);
  }
  void typeRun(const char *s,int x,int y,Tint hue,int level,Tint rim=Tints){
    const uint16_t ink=pal.table[hue][cap(level+textBoost(),63)];
    for(;*s;++s,x+=12){
      const uint8_t *g=glyph(*s);
      for(int i=0;i<5;++i)for(int j=0;j<7;++j)
        if(g[i]&(1<<j))typeCell(x+2*i,y+2*j,2,2,ink,rim,g[i],j);
    }
  }
  void label(const char *s,int y,Tint hue,int level=46,Tint rim=Tints) {
    if(record){
      size_t n=cap(int(strlen(s)),int(sizeof(record->text))-1);
      memcpy(record->text,s,n);
      record->text[n]=0;
      record->ink=hue;
      record->level=level;
      if(record->defer)return;
    }
    typeRun(s,121-int(strlen(s))*6,y,hue,level,rim);
  }
  void ray(float x,float y,float a,float b,int n,float size,Tint hue,int power) {
    for(int j=0;j<=n;++j){
      float u=float(j)/n;
      dot(x+(a-x)*u,y+(b-y)*u,size,hue,power);
    }
  }
  void circle(float x,float y,float r,int n,float size,Tint hue,int light){
    for(int i=0;i<n;++i){
      int p=i*65536/n;
      dot(x+cs(p)*r,y+sn(p)*r,size,hue,light);
    }
  }

  void prompt(float scale,float y) {
    int pulse=phase(1940);
    float d=scale>.85f ? 2.4f : 1.74f;
    ray(-20*scale,y-13*scale,-5*scale,y,5,d,Ice,244);
    ray(-5*scale,y,-20*scale,y+13*scale,5,d,Ice,244);
    ray(4*scale,y+13*scale,21*scale,y+13*scale,6,d*.91f,Ice,180+int(68*cs(pulse)));
  }

  void sphere(bool hub,float arrival=0) {
    const uint8_t rows[]={4,8,12,16,19,21,21,19,16,12,8,4};
    const uint8_t compact[]={4,8,10,12,10,8,4};
    int lanes=hub?7:12;
    float lift=-cs(phase(hub?2890:4800));
    float r=(hub?30.f:80.f)*(1.f+.061f*lift)+arrival*2.55f;
    float bob=-2.2f*lift;
    int tilt=2550+int(3080*sn(phase(14310)))-pitch;
    int roll=4650+int(1850*sn(phase(12810)));
    float ca=cs(tilt),sa=sn(tilt),cr=cs(roll),sr=sn(roll);
    int spin=phase(hub?6700:9870)-yaw, pulse=phase(3780);
    for(int row=0;row<lanes;++row){
      int n=hub?compact[row]:rows[row];
      int lat=(2*row+1-lanes)*16384/lanes;
      float band=r*cs(lat),py=r*sn(lat);
      int wave=int(1230*sn(phase(7400)+lat*2));
      for(int j=0;j<n;++j){
        int lon=spin+wave+(2*j+(row&1))*32768/n;
        float x=band*cs(lon),z=band*sn(lon);
        float y=py*ca-z*sa;
        z=py*sa+z*ca;
        float x1=x*cr-y*sr, y1=x*sr+y*cr;
        float perspective=440.f/(440.f-z);
        float depth=.5f+.5f*z/r;
        float glint=.5f+.5f*cs(lon+lat*2-pulse);
        glint*=glint;glint*=glint;glint*=glint;
        float size=(hub?1.34f:1.94f)+depth*(hub?.81f:1.14f)+glint*.34f;
        int power=76+int(201*depth*depth+glint*40.f+lift*10.f+arrival*55.f);
        float zone=hub?15.f:26.f;
        if(x1*x1+y1*y1<zone*zone){
          size*=.6f; power/=5;
        }
        Tint hue=hub?(row%3?Blue:Sky):
          (row==1||(row==2&&j%2))?Mint:
          (row==10||(row==9&&j%2))?Lilac:
          ((row+3*j)%4==0?Sky:Blue);
        dot(x1*perspective,y1*perspective+bob,size,hue,power);
      }
    }
    prompt(hub?.62f:1.f,bob);
  }

  void idle();
  static Tint identity(uint8_t badge){
    static const Tint palette[]={Mint,Lilac,Amber,Sky,Pink,Green,Orange,Violet};
    return palette[badge&7];
  }
  static Tint tint(char code){
    switch(code){
      case 'C':return Mint; case 'H':return Sky; case 'T':return Amber;
      case 'D':return Green; case 'W':return Amber; case 'E':return Red;
      default:return Ice;
    }
  }
  static const char *caption(char code){
    switch(code){
      case 'C':return "CODING"; case 'H':return "THINKING"; case 'T':return "TESTING";
      case 'D':return "DONE"; case 'W':return "QUESTION"; case 'E':return "ERROR";
      default:return "WORKING";
    }
  }

  void symbol(char code,float x,float y,float s,int light,Tint hue=Tints){
    Tint color=(hue==Tints||code=='W')?tint(code):hue;
    auto line=[&](int a,int b,int c,int d,int n){
      ray(x+s*a,y+s*b,x+s*c,y+s*d,n,1.63f*s,color,light);
    };
    switch(code) {
      case 'C':
        line(-8,-7,-15,0,3); line(-15,0,-8,7,3);
        line(4,-10,-4,10,6);
        line(8,-7,15,0,3); line(15,0,8,7,3); break;
      case 'T':
        line(-6,-11,6,-11,3); line(-3,-11,-3,-3,2); line(3,-11,3,-3,2);
        line(-3,-3,-10,10,4); line(3,-3,10,10,4); line(-10,10,10,10,6);
        line(-5,4,5,4,3); break;
      case 'D':
        line(-10,0,-3,7,4);line(-3,7,11,-8,7);break;
      case 'W':
        for(int i=0;i<=11;i++){
          int a=33600+i*3400;
          dot(x+7*s*cs(a),y+s*(-5+6*sn(a)),1.65f*s,color,light);
        }
        line(6,-2,0,3,3);line(0,3,0,5,1);
        dot(x,y+11*s,2.36f*s,color,light);break;
      case 'E':
        line(-9,-9,9,9,8);line(-9,9,9,-9,8);break;
      case 'H':
        for(int i=-1;i<=1;++i)
          dot(x+9*s*i,y-2*s*sn(phase(1600)-i*10480),2.44f*s,color,light);
        break;
      default:{
        // Multitask Working: the two crossings pass at different depths.
        int head=phase(2900);
        for(int k=0;k<27;++k){
          int a=head-65536*k/27;
          float f=k<6?(6-k)/6.f:0;
          float z=cs(a);
          dot(x+14.6f*s*sn(a),y+7.2f*s*sn(2*a),
              s*(1.46f+.8f*f+.18f*z),k==0?Ice:color,int(light*(.64f+.22f*z+.38f*f)));
        }
        break;
      }
    }
  }

  // A finished peer must not displace the remaining live tasks.
  void resultBadge(char kind,uint32_t age){
    int fadeIn=cap(int(age)*256/180,256);
    int fadeOut=cap((3600-int(age))*256/420,256);
    int light=fadeIn*fadeOut>>8;
    int sweep=phase(1530);
    for(int i=0;i<32;++i){
      int a=i*2048;
      dot(94+17*cs(a),-93+17*sn(a),1.24f,tint(kind),
          ((134+int(58*cs(a-sweep)))*light)>>8);
    }
    symbol(kind,94,-93,1.03f,light);
  }

  void network(const char *actions,int n,int focus,const uint8_t *badges=nullptr,
               const char *retiring=nullptr) {
    int wobble=phase(8780),sweep=phase(1910),flow=phase(2400);
    // Pulse on arrival only. Waiting and completed nodes send no packets.
    float arrival=0;
    if(badges)for(int i=0;i<n;++i){
      if(actions[i]=='W'||actions[i]=='D')continue;
      float p=.5f+.5f*cs(flow+(badges[i]>>3)*40503);
      p*=p;p*=p;p*=p;p*=p;
      if(p>arrival)arrival=p;
    }
    sphere(true,arrival);
    // P2/P3 use an evenly distributed formation. P4 records branches in
    // physical order, including empty ranges for unoccupied positions.
    int axis=phase(13330),tilt=5300+int(1240*sn(phase(6900)));
    float ux=cs(axis),uy=sn(axis),incline=sn(tilt),foreshorten=1-cs(tilt);
    int start=n<=1?0:n==2?-2380:(n&1)?-16384:-16384+32768/n;
    float scale=n>6?.74f:n>4?.82f:n==2?1.f:.95f;
    int bySlot[8]={-1,-1,-1,-1,-1,-1,-1,-1};
    if(retiring)for(int i=0;i<8;++i)if(retiring[i])bySlot[i]=-2;
    if(badges)for(int i=0;i<n;++i)bySlot[badges[i]>>3]=i;
    const int slots=badges?8:n;
    for(int j=0;j<slots;++j){
      if(record)record->starts[j]=record->count;
      int index=badges?bySlot[j]:j;
      if(index==-1)continue;
      bool ended=index==-2;
      char code=ended?retiring[j]:actions[index];
      bool parked=ended||code=='D', active=!parked&&code!='W';
      Tint hue=badges&&!ended?identity(badges[index]):tint(code);
      bool selected=index==focus, other=focus>=0&&!selected&&!ended;
      int a=badges?-16384+j*8192:start-j*65536/n+int(1230*sn(wobble)+230*sn(phase(3820)+j*13030));
      float ca=cs(a),sa=sn(a);
      float x,y,z,x3,y3,lens;
      if(badges){
        // Stagger the satellites without ever exchanging physical seats.
        int beat=phase(7400)+j*25032;
        z=parked?0:22.f*sn(beat);
        lens=298.f/(298.f-z);
        x=ca*79.f+z*viewX*.095f+(parked?0:1.45f*cs(beat));
        y=sa*72.f-8+z*viewY*.078f+(parked?0:2.f*sn(phase(5560)+j*31120));
        x3=x/lens;y3=(y+8)/lens;
        scale=(bySlot[(j+7)&7]!=-1||bySlot[(j+1)&7]!=-1)?.82f:.97f;
      }else{
        float reach=n==4?82.f:n==2?73.f:78.f;
        float along=ca*ux+sa*uy;
        z=reach*along*incline;
        x3=(ca-ux*along*foreshorten)*reach;
        y3=(sa-uy*along*foreshorten)*reach*.89f;
        lens=298.f/(298.f-z);
        x=x3*lens;y=y3*lens-8;
      }
      float s=scale*lens*(selected?1.09f:1.f);
      // The lower seat shares its margin with the caption. Reserve the
      // focus orbit's whole path at maximum tilt, even with an empty neighbour.
      if(badges&&j==4){
        y-=3.f;
        y3=(y+8)/lens;
        float limit=(89.f-y)/(selected?29.f:25.5f);
        if(s>limit)s=limit;
      }
      int light=(other?110:223)+int(z*.89f);
      // A return pulse travels along a twisted 3D arc. Start and finish
      // at fixed radii so the trail stays clear of both glyphs.
      int head=(flow+j*40503)&65535;
      int twist=(parked?0:phase(6610))+j*25032;
      float side=10.f+3.f*cs(twist);
      for(int i=0;i<(active?18:12);++i){
        int q=i<12?i*65536/11:head-(i-12)*3700;
        if(q<0)continue;
        float v=q/65536.f,u=.706f-.423f*v,bend=sn(q/2);
        float rise=34.f*bend*sn(twist+q/2);
        float depth=u*z+rise,f=298.f/(298.f-depth);
        float r=i<12?1.22f:3.14f-(i-12)*.38f;
        int power=i<12?(active?light*2/5:light/4):light*(18-i)/6;
        if(i>=12)power=power*cap((q<32768?q:65536-q)/32,256)/256;
        dot((x3*u-sa*side*bend)*f+viewX*rise*.16f,
            (y3*u+ca*side*bend)*f-8*u+viewY*rise*.12f,
            r*f,i==12?Ice:hue,int(power*(1+depth*.008f)));
      }

      // Project a precessing ring in its own tilted plane, independently
      // from the node's screen-facing symbol. The near arc catches the light.
      const int count=badges||n<=6?34:26;
      int roll=a+(parked?0:phase(12820)+yaw);
      int lean=parked?2500:5380+int(1590*sn(phase(8240)+j*22100))+pitch/3;
      float ax=cs(roll),ay=sn(roll),ct=cs(lean),st=sn(lean);
      float radius=(23.6f+(parked?0:.58f*sn(phase(2600)+j*10540)))*s;
      for(int i=0;i<count;++i){
        int w=i*65536/count;
        float u=cs(w),v=sn(w);
        float flare=.5f+.5f*cs(w+roll-sweep-j*20310);
        flare*=flare;flare*=flare;
        if(parked)flare=.16f;
        if(code=='W')flare=.55f+.45f*sn(sweep);
        float rim=radius/(1-v*st*.10f);
        dot(x+rim*(u*ax-v*ct*ay),y+rim*(u*ay+v*ct*ax),
            (1.52f+.86f*flare+v*(parked?.12f:.45f))*s,hue,
            int(light*((parked?.66f:.54f)+.46f*flare+v*(parked?.09f:.27f))));
      }
      if(active&&badges){
        // Two sparse latitude bands share the equator's tilted axis. The
        // poles drift in opposite directions. Leave the symbol unobscured.
        const int spin=phase(6450)+j*13050;
        const int band=scale<.9f?7:9;
        for(int k=0;k<2*band;++k){
          const int sign=k<band?1:-1;
          int w=sign*spin+(k%band)*65536/band;
          float u=.79f*cs(w),v=.79f*sn(w),h=.61f*sign;
          float across=v*ct-h*st,depth=v*st+h*ct;
          float rim=radius/(1-depth*.08f);
          float clear=cap(int(620*(u*u+across*across-.37f)),256)/256.f;
          dot(x+rim*(u*ax-across*ay),y+rim*(u*ay+across*ax),
              (1.20f+.35f*depth)*s,hue,int(light*clear*(.39f+.24f*depth)));
        }
      }
      if(code=='W'){
        float pulse=.5f+.5f*sn(phase(2160));
        circle(x,y,(16.8f+1.6f*pulse)*s,18,(1.05f+.48f*pulse)*s,Amber,int(34+113*pulse));
      }
      if(selected) {
        for(int i=0;i<10;++i){
          int point=sweep-i*960;
          dot(x+29*s*cs(point),y+29*s*sn(point),1.6f*s,hue,220-i*16);
        }
      }
      symbol(code,x,y,s*(parked?1.22f:1.f),light+20,code=='D'?Green:hue);
    }
    if(record){
      record->starts[slots]=record->count;
      record->nodes=slots;
    }
  }

  // The original three moving streams for the WORKING state.
  void thinking(){
    int theta=phase(7360), shift=phase(5330), lean=int(2340*sn(phase(8110)))-3440;
    float co=cs(lean),si=sn(lean);
    for(int j=0;j<3;++j)for(int k=0;k<54;++k){
      int u=(shift+65536*k/54)&65535;
      float f=u/65536.f;
      int a=theta+21845*j+u*4/5-yaw;
      float r=9+85*f,x=r*cs(a),z=r*sn(a);
      float y=z*(.49f+.14f*viewY)+sn(u*4/5+11640)*29;
      float depth=1.f+z*.0022f;
      dot((x*co-y*si)*depth,(y*co+x*si)*depth,1.8f+cs(a+j*8945)*.62f,
          f<.08f?Ice:(j==0?Sky:j==1?Lilac:Mint),int((222-146*f)*depth));
    }
  }

  void single(char code);

  static void remaining(char (&out)[10],int seconds){
    int unit=seconds>=86400?86400:seconds>=3600?3600:60;
    int first=cap(seconds/unit,99);
    int second=seconds%unit/(unit==86400?3600:unit==3600?60:1);
    int k=0;
    if(first>=10)out[k++]='0'+first/10;
    out[k++]='0'+first%10;
    out[k++]=unit==86400?'D':unit==3600?'H':'M';
    out[k++]=' ';
    out[k++]='0'+second/10;
    out[k++]='0'+second%10;
    out[k++]=unit==86400?'H':unit==3600?'M':'S';
    out[k]=0;
  }

  void quota(int pct,bool stale,const char *reset,const char *updated,int seconds=-1){
    bool valid=pct>=0&&pct<=100;
    Tint main=Amber,edge=Orange;
    char value[5]={};
    int len=0;
    if(valid) {
      if(pct==100)value[len++]='1';
      if(pct>=10)value[len++]=char('0'+(pct/10)%10);
      value[len++]=char('0'+pct%10);
      value[len++]='%';
    }else {
      value[len++]='-';value[len++]='-';
    }
    float pitch=len==4?6.f:len==3?7.5f:8.4f;
    for(int k=0;k<len;++k){
      const uint8_t *bits=glyph(value[k]);
      bool unit=value[k]=='%';
      for(int x=0;x<5;++x)for(int y=0;y<7;++y)if(bits[x]&(1<<y)){
        float offset=(k-(len-1)*.5f)*6.7f*pitch;
        float cx=offset+(x-2)*pitch*(unit?.88f:1);
        float cy=(y-3)*pitch*(unit?.90f:1.12f)+(unit?4.f:0.f)-8;
        float r=pitch*(daylight?.47f:.41f);
        if(unit)r*=.80f;
        if(valid)metricDot(cx,cy,r,unit?Ice:main,270);
        else dot(cx,cy,r,Violet,154);
      }
    }
    for(int i=0;i<100;++i){
      int a=(i-25)*65536/100;
      bool on=valid&&i<pct;
      float z=sn(a+phase(9200))*4;
      dot(cs(a)*87+viewX*z,sn(a)*87-8+viewY*z,on?2.25f:1.3f,on?(i%4?edge:main):Violet,
          on?194+int(36*sn(phase(2730)-i*2610)):62);
    }
    for(int j=0;j<18;++j){
      int a=phase(4660)-j*866;
      dot(96*cs(a)-viewX*5,96*sn(a)-8-viewY*cs(a)*4,2.52f-j*.084f,valid?Sky:Violet,225-12*j);
    }
    if(valid&&pct>0){
      int a=(pct-26)*65536/100;
      float z=sn(a+phase(9200))*4;
      metricDot(cs(a)*87+viewX*z,sn(a)*87-8+viewY*z,4.65f,main,260);
    }
    label("WEEK LEFT",51,main,29);
    if(!valid){label("NO DATA",158,Violet);return;}
    if(seconds>=0&&strlen(reset)==8){
      char left[10];
      remaining(left,seconds);
      label("RESET IN",146,Sky,29);
      label(left,164,Ice,59,Blue);
    }else if(strlen(updated)==4){
      char stamp[]="00:00";
      memcpy(stamp,updated,2);memcpy(stamp+3,updated+2,2);
      label(stale?"STALE":"UPDATED",146,stale?Amber:Sky,stale?43:29);
      label(stamp,164,Ice,59,Blue);
    }else if(stale)label("STALE",158,Amber);
    if(stale&&seconds>=0)label("STALE",211,Amber,54);
    else if(strlen(reset)==8){
      char stamp[]="00-00 00:00";
      memcpy(stamp,reset,2);memcpy(stamp+3,reset+2,2);
      memcpy(stamp+6,reset+4,2);memcpy(stamp+9,reset+6,2);
      typeRun("RESET",19,211,Ice,25);
      typeRun(stamp,91,211,Ice,51,Blue);
    }else label("RESET --",211,Ice,25);
  }

  // A coloured arc points at the corresponding chat's physical seat.
  // The usage page leaves this corner free when a chat needs attention.
  void waitingCompass(uint8_t badge,bool usage=false){
    float scale=zoom;
    zoom=1.f;
    const int slot=badge>>3,a=slot*8192-16384;
    // Keep even the downward-pointing halo above the daily amount.
    const int bottom=dotBottom;
    if(usage&&dotBottom>29)dotBottom=29;
    const float x=usage?-100:-98,y=usage?-102:-96,r=usage?9:12,f=.5f+.5f*sn(phase(2160));
    for(int j=0;j<8;++j){
      int u=j*8192-16384;
      if(j!=slot)dot(x+r*cs(u),y+r*sn(u),1.25f,Sky,79);
    }
    for(int j=-4;j<=4;++j){
      int u=a+j*990;
      dot(x+r*cs(u),y+r*sn(u),1.85f,identity(badge),157-12*(j<0?-j:j));
    }
    dot(x+r*cs(a),y+r*sn(a),2.2f,identity(badge),202);
    dot(x,y,3.1f+1.7f*f,Orange,120+int(f*56));
    dot(x,y,2.9f,Amber,234);
    dotBottom=bottom;
    zoom=scale;
  }

  void waitingLight(){
    float pulse=.5f+.5f*sn(phase(2160));
    float scale=zoom;
    zoom=1.f;
    circle(101,-99,6.5f+pulse*2.f,14,1.17f,Amber,int(44+95*pulse));
    dot(101,-99,3.7f+1.1f*pulse,Orange,145+int(56*pulse));
    dot(101,-99,2.8f,Amber,190);
    zoom=scale;
  }
  void navigation(int page) {
    for(int i=0;i<Navigation::Pages;++i) {
      bool current=i==page;
      int center=120+(i-1)*26;
      int half=current?11:7;
      box(center-half,231,2*half,current?4:3,pal.table[current?Sky:Violet][current?63:(daylight?33:15)]);
    }
  }
};
} // namespace art

inline void home(art::Canvas &c,const char *actions,int total,bool online,int focus,
                 const uint8_t *badges=nullptr,const char *retiring=nullptr){
  using namespace art;
  if(!online||total<0){
    c.sphere(false);
    c.label(online?"NO DATA":"USB WAIT",211,Violet);
  }else if(!total&&!retiring){
    c.idle();
    c.label("CODEX",211,Ice,48);
  }else if(total==1&&!retiring){
    c.single(actions[0]);
  }else{
    // Only a physical tilt changes groups. Keep the overview stable at rest.
    int available=int(strlen(actions));
    if(focus>=available)focus=-1;
    int start=focus<0?0:(focus/8)*8;
    c.network(actions+start,cap(available-start,8),focus<0?-1:focus-start,
              badges?badges+start:nullptr,retiring);
    if(total==1)focus=0;
    if(focus>=0)c.label(c.caption(actions[focus]),211,
        badges&&actions[focus]!='W'?c.identity(badges[focus]):c.tint(actions[focus]));
    else{
      char msg[14]="TASKS ";
      int j=6;
      int count=cap(total,999);
      if(count>=100)msg[j++]=char('0'+count/100);
      if(count>=10)msg[j++]=char('0'+(count/10)%10);
      msg[j++]=char('0'+count%10);
      c.label(msg,211,Ice);
    }
  }
}

inline void mirrorFrame(uint16_t* pixels){
  for(int y=0;y<240;++y){
    uint16_t* row=pixels+240*y;
    for(int x=0;x<120;++x){
      uint16_t a=row[x];row[x]=row[239-x];row[239-x]=a;
    }
  }
}
} // namespace prismart

#include "DepthArt.h"
#include "IdleFireflies.h"
