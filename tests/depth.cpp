// Exercise the actual RGB565 animation paths without an ESP32 or LCD.
#include <assert.h>
#include <stdio.h>
#include "../CodexPrism/PrismArt.h"

int main(){
  using namespace prismart::art;
  static uint16_t memory[240*240+2],previous[240*240];
  auto *image=memory+1;
  memory[0]=memory[240*240+1]=0x1234;
  Canvas first(image,0,1000);
  Volume v(first);
  // With identical input sizes, the closer point projects further out
  // and is brighter than the point behind the centre plane.
  v.spark({38,0,-64},25,Sky,130);
  v.spark({38,0,64},25,Sky,130);
  int near=0,far=0;
  for(int x=145;x<181;++x){
    int green=(image[108*240+x]>>5)&63;
    (x<158?far:near)+=green;
  }
  assert(far>0&&near>far*2);
  const char *states[]={"R","H","C","T","D","W","E",
                        "CR","CWT","CHTR","CHTRW","CHTRWH","CHTRWHC","CHTRWHCT"};
  for(auto state:states){
    int n=int(strlen(state));
    for(int i=0;i<90;++i){
      const int focus=(n==1||i%2==0)?-1:(i/2)%n;
      Canvas c(image,811+i*263,800,i<60);
      prismart::home(c,state,n,true,focus);
      assert(memory[0]==0x1234&&memory[240*240+1]==0x1234);
      if(i)assert(memcmp(previous,image,210*240*sizeof(*image)));
      memcpy(previous,image,sizeof(previous));
      int lit=0;
      for(int y=0;y<210;++y)for(int x=0;x<240;++x){
        uint16_t p=image[y*240+x];
        if((p>>11)<9&&((p>>5)&63)<18&&(p&31)<9)continue;
        ++lit;
        assert(x>0&&x<239&&y>0&&y<209);
      }
      assert(lit>80);
      for(int j=228*240;j<240*240;++j)assert(!image[j]);
    }
  }
  puts("Perspective, movement, display bounds and footer checks passed.");
}
