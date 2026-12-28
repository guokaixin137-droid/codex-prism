#pragma once
#include "DepthArt.h"

namespace prismart {
namespace art {

// Illustrative snippets only. No file names or code are read from chats.
static const char* const codeLines[][3]={
  {"let x = 0","x += 1","draw(x)"},
  {"if (idle) {","  glow()","}"},
  {"move(2, 4)","spin(0.5)","render()"},
  {"let p = {","  z: 80","}"},
  {"let n = 6","n *= 2","spawn(n)"},
  {"open()","write(42)","close()"},
  {"const f =","  x =>","  x * x"},
  {"if (done) {","  save()","}"},
  {"let v = 8","v *= 0.9","step(v)"},
  {"let a = 3","let b = 4","add(a, b)"}
};
struct CodingClock {
  enum { Period=5000, Count=sizeof(codeLines)/sizeof(codeLines[0]) };
  uint32_t origin=0;
  int next=0;
  bool active=false;
  // Restart typing on entry, but keep rotating examples through short jobs.
  // This clock never changes the transition, navigation or tilt timestamps.
  uint32_t tick(uint32_t now,bool coding){
    if(!coding){active=false;return now;}
    if(!active){origin=now-next*Period;active=true;}
    uint32_t elapsed=now-origin;
    next=(elapsed/Period+1)%Count;
    return elapsed;
  }
};

inline const uint8_t* codeGlyph(char ch){
  static const char letters[]="abcdefghijklmnopqrstuvwxyz0123456789(){}=+*>.,:";
  static const uint8_t rows[][7]={
    {0,0,14,1,15,17,15},{16,16,30,17,17,17,30},{0,0,15,16,16,16,15},
    {1,1,15,17,17,17,15},{0,0,14,17,31,16,14},{6,8,8,30,8,8,8},
    {0,0,15,17,15,1,14},{16,16,30,17,17,17,17},{4,0,12,4,4,4,14},
    {2,0,6,2,2,18,12},{16,16,18,20,24,20,18},{12,4,4,4,4,4,14},
    {0,0,26,21,21,17,17},{0,0,30,17,17,17,17},{0,0,14,17,17,17,14},
    {0,0,30,17,30,16,16},{0,0,15,17,15,1,1},{0,0,22,25,16,16,16},
    {0,0,15,16,14,1,30},{0,8,30,8,8,8,6},{0,0,17,17,17,19,13},
    {0,0,17,17,17,10,4},{0,0,17,17,21,21,10},{0,0,17,10,4,10,17},
    {0,0,17,17,15,1,14},{0,0,31,2,4,8,31},
    {14,17,19,21,25,17,14},{4,12,4,4,4,4,14},{14,17,1,2,4,8,31},
    {30,1,1,14,1,1,30},{2,6,10,18,31,2,2},{31,16,16,30,1,1,30},
    {14,16,16,30,17,17,14},{31,1,2,4,8,8,8},{14,17,17,14,17,17,14},{14,17,17,15,1,1,14},
    {2,4,8,8,8,4,2},{8,4,2,2,2,4,8},
    {7,4,4,24,4,4,7},{28,4,4,3,4,4,28},
    {0,0,31,0,31,0,0},{0,4,4,31,4,4,0},{0,4,21,14,21,4,0},
    {0,16,8,4,8,16,0},{0,0,0,0,0,0,4},{0,0,0,0,0,4,8},{0,0,4,0,0,4,0}
  };
  static_assert(sizeof(rows)/sizeof(rows[0])==sizeof(letters)-1,"code font");
  const char* p=strchr(letters,ch);
  return ch&&p?rows[p-letters]:nullptr;
}

inline Tint codeInk(const char* p){
  if(*p>='a'&&*p<='z'){
    const char* end=p+1;
    while(*end>='a'&&*end<='z')++end;
    if(*end=='(')return Green;
    if(!strncmp(p,"let ",4)||!strncmp(p,"if ",3)||!strncmp(p,"const ",6))return Sky;
  }
  if((*p>='0'&&*p<='9')||*p=='.')return Amber;
  return strchr("=+*>",*p)?Mint:Ice;
}

inline void Volume::code(){
  // The angle brackets wrap toward the prism, the slash sits further
  // forward. Tilt the whole solid about its own centre above the text.
  pose(835+sway(7500,3546)-c.yaw/3,-2710-c.pitch/2,sway(9200,350));
  const int sweep=phase(2450);
  for(int side=-1;side<=1;++side){
    for(int i=-8;i<=8;++i){
      int k=abs(i);
      int x=side?side*(61-(23*k+4)/8):-11*i/8;
      int y=(side?21:27)*i/8;
      int z=side?10-2*k:18-k;
      int pulse=cap(9-abs((sweep>>10)-32-i*2-side*12),9);
      spark({x,y,z-22},16,Blue,88,-54);
      if(i%2==0)for(int j=1;j<=4;++j)spark({x,y,z-4*j},12,Blue,48,-54);
      spark({x,y,z},25+pulse/2,pulse>7?Ice:side?Sky:Mint,138+pulse*7,-54);
    }
  }

  const char* const* lines=codeLines[(c.codingTime/CodingClock::Period)%CodingClock::Count];
  int ms=c.codingTime%CodingClock::Period;
  // 20 ticks per letter, 8 for a space, 45 for a line break. Normalize
  // so even the longest example rests for over 1.4 s before scattering.
  int width=0,ticks=2*45-20;
  for(int row=0;row<3;++row){
    int n=0;
    while(lines[row][n])ticks+=lines[row][n++]==' '?8:20;
    if(n>width)width=n;
  }
  int pitch=cap(180*64/width,18*64);
  int left=-(width*pitch)/2+pitch/6;
  int at=0,cursorX=left-3*64,cursorY=-4*64;
  // Q6 screen positions. The three baselines lie on slightly different
  // depth planes, limiting parallax so the 5x7 glyphs stay legible.
  for(int row=0;row<3;++row){
    int depth=(row-1)*10;
    int y=(row*32-4)*64-c.pitch*depth/163;
    int scale=1024+2*depth;
    Tint hue=Ice;
    for(int col=0;lines[row][col];++col){
      const char* p=lines[row]+col;
      if(*p==' '){at+=8;continue;}
      int age=ms-250-2400*at/ticks;
      at+=20;
      if(age<-100)continue;
      if(!col||*p<'a'||*p>'z'||p[-1]<'a'||p[-1]>'z')hue=codeInk(p);
      auto rows=codeGlyph(*p);
      if(!rows)continue;
      int x=((left+col*pitch)*scale>>10)+c.yaw*depth/163;
      cursorX=x+pitch-2*64;cursorY=y;
      int appear=cap((age+100)*256/100,256);
      int strength=(116+cap((150-age)/4,45))*appear>>8;
      for(int v=0;v<7;++v)for(int u=0;u<5;++u)if(rows[v]&(16>>u)){
        int seed=(col*71+u*23+v*43+row*31)&127;
        if(strength<4)continue;
        int px=x+u*pitch/6;
        int py=y+(v-3)*188;
        if(appear<256){
          int distance=256-appear;
          px+=((seed-64)*distance>>5)-(px*distance>>11);
          py+=distance*2-(py*distance>>11);
        }
        // A ragged wave travels across the three lines. Even the last
        // spark is gone before the next five-second snippet begins.
        int ageOut=ms-4075-row*70-col*11-(seed&63);
        if(ageOut<=0){c.dot(px/64.f,py/64.f,1.42f,hue,strength);continue;}
        if(ageOut>=550)continue;
        int t=ageOut*256/550,arc=t*(256-t)>>6,travel=t+(arc>>3);
        int angle=seed*25033;
        int z=sinR(angle,68);
        int lens=(345<<8)/(345-z);
        int drift=(cosR(angle,(25+seed%14)*64)*lens>>8)+c.yaw*z/256-px/3;
        int rise=((14+row*10+((seed*29)&31))*lens>>2)+c.pitch*z/256;
        int curl=cosR(angle*3,6*64);
        int dx=(drift*travel+curl*arc)>>8,dy=-(rise*travel>>8);
        // A brief bright edge, then fading embers. Near ones carry a
        // short trail. Use absolute time so skipped frames never jitter.
        int light=strength+((93+z)*arc>>8);
        light=light*(256-(t*t>>8))>>8;
        if(light<4)continue;
        if(z>0&&t>8){
          int tail=cap(t,22);
          c.dot((px+dx-(drift*tail>>8))/64.f,(py+dy+(rise*tail>>8))/64.f,
                1.12f,hue,light*arc>>9);
        }
        float size=1.42f+((28+z)*arc>>8)/128.f;
        c.dot((px+dx)/64.f,(py+dy)/64.f,size,hue,light);
      }
    }
    at+=45;
  }
  int blink=ms<2650?148:91+cosR((ms-2650)*77,67);
  int light=blink*cap(4375-ms,300)/300;
  if(light>0)for(int j=-3;j<=3;++j)
    c.dot(cursorX/64.f,cursorY/64.f+j*3,1.52f,Mint,light);
}

} // namespace art
} // namespace prismart
