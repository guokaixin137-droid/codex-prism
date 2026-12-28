#include <cassert>
#include <cstdio>
#include <algorithm>
#include <initializer_list>
#include "../CodexPrism/PrismArt.h"

using namespace prismart::art;
static uint16_t pixels[240*240+2],start[240*240];
static DotFrame dots;

static void draw(int ms,int x,int y){
  Canvas c(pixels+1,ms,1000);
  c.view(x,y);
  dots.begin(false);c.record=&dots;
  c.single('T');
  assert(!strcmp(dots.text,"TESTING")&&dots.ink==Amber);
  assert(pixels[0]==0x1234&&pixels[240*240+1]==0x1234);
  assert(dots.count<DotFrame::Capacity);
  int mint=0,hot=0;
  for(int i=0;i<dots.count;i++){
    const auto &p=dots.dots[i];
    assert(p.x>-109*64&&p.x<109*64&&p.y>-108*64&&p.y<82*64);
    assert(p.size>0&&p.size<6*4096&&p.power<=400);
    mint+=p.hue==Mint;
    hot+=p.hue==Amber||p.hue==Orange;
  }
  assert(mint>=64&&hot>680);
  for(int j=202*240;j<210*240;++j)assert(!c.px[j]);
}
int main(){
  pixels[0]=pixels[240*240+1]=0x1234;
  int peak=0;
  for(int x:{-1,0,1})for(int y:{-1,0,1}){
    draw(0,x,y);
    memcpy(start,pixels+1,sizeof(start));
    for(int i=40;i<12000;i+=40){
      draw(i,x,y);
      peak=std::max(peak,dots.count);
      assert(memcmp(start,pixels+1,200*240*sizeof(uint16_t)));
    }
    draw(12000,x,y);
    assert(!memcmp(start,pixels+1,sizeof(start)));
  }
  // A nearer strand hides much of the rear one, regardless of input order.
  for(int order:{-1,1}){
    Canvas c(pixels+1,0,1000);VortexFlask glass(c);
    auto &s=glass.scratch();
    memset(s.cells,0xff,sizeof(s.cells));
    dots.begin(true);c.record=&dots;
    glass.emit(0,0,order*32*256,512,Amber,138);
    glass.emit(0,0,-order*32*256,512,Amber,138);
    glass.paint();
    const auto &front=dots.dots[order<0],&back=dots.dots[order>0];
    assert(front.size>back.size&&front.power>back.power*6);
  }
  printf("Testing A: 2700 tilted frames, 12 s loop, occlusion and footer passed, peak %d/%d.\n",peak,DotFrame::Capacity);
}
