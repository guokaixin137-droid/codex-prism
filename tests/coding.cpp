#include <cassert>
#include <cstdio>
#include "../CodexPrism/PrismArt.h"

using namespace prismart::art;
static uint16_t pixels[240*240];
static DotFrame dots;

static void draw(uint32_t ms,int vx=0,int vy=0){
  Canvas c(pixels,ms,1000);
  c.view(vx,vy);
  dots.begin(false);
  c.record=&dots;
  c.single('C');
  assert(dots.count<DotFrame::Capacity&&!strcmp(dots.text,"CODING"));
}
static int count(int top,int bottom){
  int n=0;
  for(int j=top*240;j<bottom*240;++j)n+=pixels[j]!=0;
  return n;
}

int main(){
  CodingClock clock;
  assert(clock.tick(0xfffffff0u,true)==0);
  assert(clock.tick(0x10u,true)==32);
  clock.tick(37,false);
  assert(clock.tick(39,true)==5000);
  assert(clock.tick(5200,true)==10161);
  clock.tick(5300,false);
  assert(clock.tick(5500,true)==15000);

  for(int k=0;k<CodingClock::Count;++k){
    for(auto line:codeLines[k])for(;*line;++line)assert(*line==' '||codeGlyph(*line));
    int base=k*CodingClock::Period;
    draw(base+100);
    assert(count(130,200)==0); // Neither of the lower lines has started.
    draw(base+2650);
    int typed=dots.count;
    for(int row=0;row<3;++row)assert(count(100+32*row,126+32*row)>25);
    if(!k){
      bool ink[Tints]={};
      for(int i=0;i<dots.count;++i)if(dots.dots[i].y>-20*64)ink[dots.dots[i].hue]=true;
      assert(ink[Sky]&&ink[Ice]&&ink[Amber]&&ink[Mint]&&ink[Green]);
    }
    // Only the outgoing glyphs emit additional trails. Their brightest
    // points rise between the lines, then clear before the next example.
    draw(base+4020);
    assert(dots.count<=typed+7);
    draw(base+4400);
    assert(dots.count>typed+25);
    int sparks=0,trails=0;
    for(int i=0;i<dots.count;++i){
      auto p=dots.dots[i];
      if(p.y<0)continue;
      if(p.power>=140&&p.size>1.65f*4096)++sparks;
      if(p.size==uint16_t(1.12f*4096+.5f))++trails;
    }
    assert(sparks>3&&trails>6);
    draw(base+4950);
    assert(count(100,208)==0);
  }
  int peak=0;
  for(int i=0;i<50000;i+=40){
    draw(i,(i/40%2)?1:-1,(i/80%2)?1:-1);
    if(dots.count>peak)peak=dots.count;
    for(int n=0;n<dots.count;n++){
      auto p=dots.dots[n];
      assert(p.x>-114*64&&p.x<114*64&&p.y>-109*64&&p.y<85*64);
    }
    assert(!count(0,2)&&!count(206,211)&&!count(228,240));
  }
  printf("Coding clock, typography, colour, 10 snippets, 1250 tilted frames passed. Peak %d dots.\n",peak);
}
