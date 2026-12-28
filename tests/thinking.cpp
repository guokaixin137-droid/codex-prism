#include <cassert>
#include <cstdio>
#include "../CodexPrism/PrismArt.h"
using namespace prismart::art;

static uint16_t pixels[240*240],first[240*240];
static DotFrame dots;
static void draw(uint32_t ms,int x=0,int y=0){
  Canvas c(pixels,ms,900);
  c.view(x,y);
  dots.begin(false);
  c.record=&dots;
  c.single('H');
  assert(!strcmp(dots.text,"THINKING")&&dots.count<DotFrame::Capacity);
}

int main(){
  draw(0);
  memcpy(first,pixels,sizeof(first));
  const int base=dots.count;
  // Three separate elliptical strands, in screen order at rest.
  const Tint colors[]={Lilac,Sky,Mint};
  for(int i=0;i<3;++i){
    int start=i*108;
    assert(dots.dots[start].hue==Ice);
    assert(dots.dots[start+1].hue==colors[i]);
  }
  draw(12000);
  assert(!memcmp(first,pixels,sizeof(first)));
  draw(4000);
  assert(memcmp(first,pixels,sizeof(first)));
  draw(0,1,-1);
  assert(memcmp(first,pixels,sizeof(first)));

  for(int cycle=0;cycle<3;++cycle){
    // Each handoff contributes a short trail, followed by just one wave.
    for(int j=0;j<3;++j){
      // Sample after the previous orbit's last tail particle has faded.
      draw(4000*cycle+845+j*653);
      assert(dots.count>base);
      const int head=(j+1)*108;
      assert(dots.dots[head].hue==Ice&&dots.dots[head+1].hue==colors[j]);
    }
    draw(4000*cycle+3100);
    assert(dots.count==base+52);
    for(int i=base;i<dots.count;++i)assert(dots.dots[i].hue==Sky);
    draw(4000*cycle+3900);
    assert(dots.count==base);
  }
  for(int t=0;t<12000;t+=40){
    draw(t,t/40%2?1:-1,t/80%2?1:-1);
    for(int k=200*240;k<210*240;++k)assert(pixels[k]==0);
  }
  puts("Thinking B orbits, handoffs, pulses, tilt and 12 s loop passed.");
}
