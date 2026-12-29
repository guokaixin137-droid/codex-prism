#pragma once
#include "PrismArt.h"
#include "TokenFrame.h"

namespace prismart {
namespace planet {
using namespace art;

// At most 7 glyphs. Round before choosing the final suffix, including
// the transition from 999.995M to 1.00B. No float formatting on the C3.
inline void compact(char (&out)[8],uint64_t n,bool weekly) {
  const char units[]=" KMBTPE";
  uint64_t unit=1;
  int index=0;
  while(n/unit>=1000){unit*=1000;++index;}
  if(index && index<6 && n>=unit*1000-unit/200){
    unit*=1000;
    ++index;
  }
  unsigned scale=!index?1:(weekly&&n<unit*10-unit/2000?1000:100);
  uint64_t step=unit/scale;
  unsigned value=unsigned(n/step+(n%step>=(step+1)/2));
  unsigned whole=value/scale;
  char *p=out;
  if(whole>=100)*p++='0'+whole/100;
  if(whole>=10)*p++='0'+whole/10%10;
  *p++='0'+whole%10;
  if(index){
    *p++='.';
    while((scale/=10)>0)*p++='0'+value/scale%10;
    *p++=units[index];
  }
  *p=0;
}

inline int width(const char *s,int scale) {
  int w=-scale;
  for(;*s;++s)w+=(*s=='.'?2:6)*scale;
  return w;
}
inline const uint8_t *numberGlyph(char ch){
  // No diagonal slash through the zero on the small data panel.
  static const uint8_t zero[]={62,65,65,65,62};
  static const uint8_t one[]={68,66,127,64,64};
  return ch=='0'?zero:ch=='1'?one:glyph(ch);
}
inline void text(Canvas &c,const char *s,int x,int y,int scale,uint16_t ink,bool narrow=false,Tint rim=Tints){
  for(;*s;++s){
    if(*s=='.'){
      c.typeCell(x,y+6*scale,scale,scale,ink,rim,64,6);
      x+=2*scale;
    }else{
      auto bits=scale==3?numberGlyph(*s):glyph(*s);
      for(int i=0;i<5;i++){
        int dx=scale*i-(narrow?i/2:0);
        int w=scale-(narrow?i%2:0);
        for(int j=0;j<7;j++)if(bits[i]&(1<<j))c.typeCell(x+dx,y+scale*j,w,scale,ink,rim,bits[i],j);
      }
      x+=6*scale-(narrow?2:0);
    }
  }
}

// Use the same luminous dot matrix as the weekly percentage. The fixed
// seven-row grid stays legible without moving the readings during tilt.
inline void total(Canvas &c,int64_t n){
  char s[8]="--";
  if(n>=0)compact(s,uint64_t(n),false);
  const int columns=width(s,1);
  const float step=columns>34?5.32f:columns>28?6.02f:6.45f;
  float x=-(columns-1)*step*.5f;
  const float y=56.f-117.25f;
  for(const char *p=s;*p;++p){
    if(*p=='.'){
      c.metricDot(x,y+16.2f,2.52f,Ice,250);
      x+=2*step;
      continue;
    }
    const bool unit=*p>='A';
    const auto *bits=numberGlyph(*p);
    for(int i=0;i<5;i++)for(int j=0;j<7;j++)if(bits[i]&(1<<j)){
      if(n<0)c.dot(x+i*step,y+(j-3)*5.4f,2.25f,Violet,147);
      else c.metricDot(x+i*step,y+(j-3)*5.4f,unit?2.06f:2.25f,unit?Ice:Sky,unit?202:259);
    }
    x+=6*step;
  }
}

// A 7-glyph reading like 123.45M uses slightly narrower inner columns.
inline void breakdown(Canvas &c,int64_t n,int center,const char *label,Tint hue){
  char value[8]="--";
  if(n>=0)compact(value,uint64_t(n),false);
  const auto &ink=c.pal.table;
  text(c,label,center-width(label,2)/2,83,2,ink[hue][c.daylight?49:36]);
  const bool narrow=strlen(value)==7;
  int w=width(value,3)-(narrow?12:0);
  // Centre the ink and its one-pixel rim together so 123.45M still
  // clears the separator and the outside margin on either side.
  int footprint=w+(n>=0?1:0);
  text(c,value,center-footprint/2,104,3,ink[Ice][63],narrow,n<0?Tints:Blue);
}

inline void summary(Canvas &c,const TokenFrame *data,int pick,int month){
  const int index=pick<0?6:pick;
  if(data&&(pick>=0||data->stale)){
    const int day=data->day[index];
    // Seven days can straddle a single month boundary, including New Year.
    if(day>data->day[6])month=month==1?12:month-1;
    if(month>=1&&month<=12){
      char date[]="00-00 TOKENS";
      date[0]+=(month/10);date[1]+=(month%10);
      date[3]+=(day/10);date[4]+=(day%10);
      c.label(date,12,Mint,29);
    }else{
      char date[]="DAY 00";
      date[4]+=(day/10);date[5]+=(day%10);
      c.label(date,12,Mint,29);
    }
  }else c.label(data?"TOKENS TODAY":"TOKENS",12,Sky,29);
  total(c,data?int64_t(data->week[index]):-1);
  breakdown(c,data?data->inputs[index]:-1,65,"INPUT",Sky);
  breakdown(c,data?data->outputs[index]:-1,175,"OUTPUT",Amber);
  for(int j=-4;j<=4;j++)
    c.dot(0,104-117.25f+4.5f*j,1.17f,Sky,85-j*j*4);
}

inline void trend(Canvas &c,const TokenFrame &f,int pick=-1){
  uint64_t sum=0,peak=0;
  for(int i=0;i<7;i++){
    sum+=f.week[i];
    if(f.week[i]>peak)peak=f.week[i];
  }
  char value[8];
  compact(value,sum,true);
  const auto &ink=c.pal.table;
  int y[7];
  for(int i=0;i<7;i++){
    y[i]=199-(peak?int(32.f*float(f.week[i])/float(peak)+.5f):0);
    char date[]={char('0'+f.day[i]/10),char('0'+f.day[i]%10),0};
    text(c,date,13+32*i,209,2,i==pick?pack(67,255,201):i==6?pack(255,208,72):ink[Ice][c.daylight?63:54]);
  }
  // Monotone interpolation through the samples, dashed for today.
  for(int k=0;k<6;k++){
    for(int j=0;j<32;j++){
      int x=24+32*k+j,u=j*j*(96-2*j);
      int top=(y[k]*(32768-u)+y[k+1]*u+16384)>>15;
      for(int b=top;b<=200;++b)c.px[b*240+x]=ink[Blue][(201-b)*12/34];
      if(k<5||j%8<5)c.box(x,top-1,1,3,ink[Sky][c.daylight?63:55]);
    }
  }
  for(int i=0;i<7;i++){
    int x=24+32*i;
    for(int yy=y[i]+4;yy<=200;yy+=3)c.box(x,yy,1,2,ink[i==6?Amber:Sky][28]);
    if(i==pick){
      for(int b=162;b<=200;b+=3)c.box(x,b,1,1,ink[Mint][52]);
      float pulse=.5f+.5f*sn(c.phase(1100));
      c.circle(x-120,y[i]-117.25f,6+pulse,13,1.48f,Mint,140);
      c.box(x-11,225,22,2,pack(67,255,201));
    }
    if(i==pick||(i==6&&pick<0)){
      c.metricDot(x-120,y[i]-117.25f,4.6f,i==pick?Mint:Amber,268);
      if(i!=pick)c.box(x-1,y[i]-2,3,5,pack(255,239,146));
    }else{
      c.dot(x-120,y[i]-117.25f,2.8f,Sky,245);
      c.box(x-2,y[i]-2,5,5,ink[Ice][63]);
    }
  }
  // A selected peak can cast a glow above the chart. Reserve the totals row.
  c.box(0,141,240,17,0);
  const bool warn=f.stale;
  text(c,warn?"7D STALE":"7D TOKENS",14,143,2,ink[warn?Amber:Sky][warn?63:c.daylight?49:36]);
  text(c,value,226-width(value,2),143,2,ink[Ice][63],false,Blue);
}
} // namespace planet

inline void tokenPlanet(art::Canvas &c,const TokenFrame &f,bool online,int pick=-1,int month=0){
  using namespace art;
  if(!online){home(c,"",0,false,-1);return;}
  const bool available=f.valid;
  if(pick<0||pick>=7)pick=-1;
  const float zoom=c.zoom;
  c.zoom=1.f;
  planet::summary(c,available?&f:nullptr,pick,month);
  if(available)planet::trend(c,f,pick);
  else c.label(f.loading?"SYNCING":"NO DATA",171,Amber,54);
  c.zoom=zoom;
}
} // namespace prismart
