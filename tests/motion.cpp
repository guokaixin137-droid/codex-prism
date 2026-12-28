#include <assert.h>
#include <stdio.h>
#include <initializer_list>
#include "../CodexPrism/HomeMotion.h"

using prismart::art::Canvas;
using prismart::HomeMotion;
static HomeMotion motion;
static uint16_t frame[240*240],plain[240*240],before[240*240];

static void draw(uint32_t now,const char *actions,int focus=-1,bool online=true){
  Canvas c(frame,now,1000);
  int n=actions?int(strlen(actions)):-1;
  if(!actions)actions="";
  motion.draw(c,actions,n,online,focus);
  assert(!c.record);
  Canvas reference(plain,now,1000);
  prismart::home(reference,actions,n,online,focus);
  if(!motion.active())assert(!memcmp(frame,plain,sizeof(frame)));
  int lit=0;
  for(int j=0;j<210*240;++j)if(frame[j]&0xe71c)++lit;
  assert(lit>80);
  for(int j=228*240;j<240*240;++j)assert(!frame[j]);
}

// A single Testing scene and a full group each nearly fill a point
// buffer. Interrupt every sampled frame, including the hub handoff.
static void checkHandoff(const char *from,const char *to){
  static HomeMotion interrupted;
  const uint8_t seats[]={0,9,18,27,36,45,54,63};
  const uint8_t *src=strlen(from)==1?seats+1:seats;
  const uint8_t *dst=strlen(to)==1?seats+1:seats;
  motion.reset();
  Canvas first(frame,960,1000);
  motion.draw(first,from,strlen(from),true,-1,src);
  memcpy(before,frame,sizeof(frame));
  for(int age=0;age<=HomeMotion::Duration;age+=20){
    const unsigned now=1000+age;
    Canvas c(frame,now,1000);
    motion.draw(c,to,strlen(to),true,-1,dst);
    if(!age)assert(!memcmp(before,frame,sizeof(frame)));
    if(age==HomeMotion::Duration){
      Canvas reference(plain,now,1000);
      prismart::home(reference,to,strlen(to),true,-1,dst);
      assert(!motion.active()&&!memcmp(frame,plain,sizeof(frame)));
      break;
    }
    assert(motion.active());
    interrupted=motion;
    Canvas next(plain,now+20,1000);
    interrupted.draw(next,"R",1,true,-1,seats);
    assert(interrupted.active()&&!memcmp(frame,plain,sizeof(frame)));
  }
}

int main(){
  draw(10,"");
  draw(110,"");
  assert(!motion.active()&&motion.changes==0);
  draw(250,"C");
  assert(motion.active());
  draw(590,"C");
  assert(memcmp(frame,plain,sizeof(frame))&&motion.changes==1);
  // Interrupted moves must start at the displayed frame, even if the
  // next target has a completely different number of points.
  const char *targets[]={"D","H","CWT","T","TTTTTTTT","R",""};
  uint32_t now=590;
  for(auto target:targets){
    memcpy(before,frame,sizeof(frame));
    now+=56;
    draw(now,target);
    assert(motion.active()&&!memcmp(before,frame,sizeof(frame)));
    draw(now+=235,target);
  }
  draw(now+HomeMotion::Duration-236,"");
  assert(motion.active());
  draw(now+HomeMotion::Duration-235,"");
  assert(!motion.active()&&motion.changes==8);
  motion.reset();
  // A change on another tab is never replayed on return.
  draw(5000,"CWT");
  assert(!motion.active());
  draw(5100,"CHT");
  draw(5280,"CHT");
  assert(motion.active()&&memcmp(frame,plain,sizeof(frame)));
  // The top code branch remains in place; only the lower-left node moves.
  int delta=0;
  for(int j=0;j<78*240;++j)if(frame[j]!=plain[j])++delta;
  assert(delta<20);
  draw(5560,"CHT");
  assert(!motion.active()&&motion.changes==9);
  draw(5600,"CHT",1);
  assert(!motion.active()&&motion.changes==9);
  draw(5750,"CHT",0);
  draw(5810,"CHT");
  assert(!motion.active()&&motion.changes==9);
  draw(6000,"CHTRTWCHW");
  draw(6800,"CHTRTWCHT");
  assert(!motion.active()&&motion.changes==10);
  draw(6900,"CHTRTWCHT",8);
  assert(motion.active()&&motion.changes==11);
  motion.reset();
  draw(0xffffff00u,"T");
  draw(0xffffff80u,"T",-1,false);
  draw(100,"T",-1,false);
  assert(motion.active());
  draw(700,"T",-1,false);
  assert(!motion.active());
  draw(800,nullptr);
  assert(motion.active());
  draw(1650,nullptr);
  assert(!motion.active());
  const char *states[]={"C","D","T","H","W","R","E","",
                        "CR","CHT","CHTW","TTTTTTTT","WWWWWWWW","TTWWTTWW"};
  now=4000;
  for(int cycle=0;cycle<4;++cycle)for(auto state:states){
    for(int age=0;age<=850;age+=50)draw(now+age,state);
    assert(!motion.active());
    now+=900;
  }
  for(auto group:{"TT","TTTTTTTT","DT","WWWWWWWW"}){
    checkHandoff(group,"T");
    checkHandoff("T",group);
  }
  printf("Home morph, interrupts, isolated branches, USB loss, rollover and tab return passed (%zu bytes).\n",sizeof(motion));
}
