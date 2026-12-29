#pragma once
#include "PrismArt.h"

namespace prismart {
// Retain points instead of extra 240 x 240 framebuffers. The source of a
// new move is always the last visible cloud, including an interrupted move.
class HomeMotion {
  using Canvas=art::Canvas;
  using Frame=art::DotFrame;
  using Point=Frame::Point;
  using Wave=art::Volume;
  struct Key {
    int total,start,n;
    char codes[8];
    uint8_t colors[8];
    bool fixed;
    Key(const char *actions="",int count=0,bool online=false,int focus=-1,
        const uint8_t *badges=nullptr,const char *retiring=nullptr)
      :total(online?count:0),start(0),n(0),codes{},colors{},fixed(online&&badges&&(total>1||retiring)) {
      if(!online)return;
      if(retiring)memcpy(codes,retiring,8);
      if(total<=0)return;
      int length=int(strlen(actions));
      if(focus>=0&&focus<length)start=focus/8*8;
      n=art::cap(length-start,8);
      if(!fixed)memcpy(codes,actions+start,n);
      else for(int i=start;i<start+n;++i){
        int slot=badges[i]>>3;
        codes[slot]=actions[i];
        colors[slot]=badges[i]&7;
      }
    }
  } last;
  Frame buffers[2],goal;
  unsigned visible=0;
  uint32_t began=0;
  int branches=0,turn=0,tilt=0,promote=-1;
  bool forming=false;
  bool valid=false,running=false;

  static int blend(int a,int b,int t){return a+(((b-a)*t+512)>>10);}
  static int ease(int t){return (t*t*(3072-2*t))>>20;}
  static void stamp(Canvas &c,const Point &p){
    c.dot(p.x/64.f,p.y/64.f,p.size/4096.f,art::Tint(p.hue),p.power,art::Tint(p.other),p.mix);
  }
  // During promotion each departing point lends its slot to one new
  // copy. Stagger handoffs so the hub fades as the survivor fills in.
  static int handoff(int slot){return 224+((slot*137)&255);}

  // Distribute extra particles over the smaller set. Copies have zero
  // light at that endpoint so the original silhouette doesn't flash.
  void flow(Canvas &c,const Point *src,int ns,const Point *dst,int nd,
            int time,bool local,int retiring=0) const {
    // Empty slots have no source or destination to sample. Move a new
    // branch out of the hub, or retract the departing branch by itself.
    if(!ns||!nd){
      const Point *points=ns?src:dst;
      int a=ease(ns?1024-time:time);
      if(!a)return;
      for(int i=0;i<ns+nd;++i){
        Point p=points[i];
        int arc=a*(1024-a)>>8;
        int angle=turn+i*2370+a*23;
        p.x=blend(0,p.x,a)+(Wave::cosR(angle,arc*8)>>4);
        p.y=blend(-8*64,p.y,a)+(Wave::sinR(angle,arc*6)>>4);
        p.power=(p.power*((a*a)>>10))>>10;
        stamp(c,p);
      }
      return;
    }
    const int n=ns>nd?ns:nd;
    int oldIndex=-1,newIndex=-1;
    for(int i=0;i<n;++i){
      int s=i*ns/n,d=i*nd/n;
      const Point &a=src[s],&b=dst[d];
      int phase=i*65536/n;
      int delay=55+Wave::sinR(phase*2,43)+(i*13%20);
      int t=ease(art::cap((time*1152>>10)-delay,1024));
      int arc=t*(1024-t)>>8;
      int x=blend(a.x,b.x,t),y=blend(a.y,b.y,t);
      int r=blend(a.size,b.size,t);
      int light=blend(oldIndex==s?0:a.power,newIndex==d?0:b.power,t);
      if(retiring&&oldIndex==s){
        // i+1 points so far, of which s+1 are original source points.
        const int copy=i-s-1;
        if(copy<retiring)
          light=light*ease(art::cap((time-handoff(copy))*5,1024))>>10;
      }
      oldIndex=s;
      newIndex=d;
      if(!light)continue;
      // Two tilted arcs peel away with a slight phase offset. Perspective
      // and light follow the same Z coordinate throughout the crossing.
      int angle=phase*2+time*17+turn+(i<n/2?0:15400);
      int depth=Wave::sinR(angle,61);
      if(local){
        x+=Wave::cosR(angle,arc*10)>>4;
        y+=Wave::sinR(angle,arc*8)>>4;
      }else{
        int radius=72+Wave::sinR(phase*5,9)+(i*37%13);
        int u=Wave::cosR(angle,radius*64);
        int v=Wave::sinR(angle,29*64)+Wave::sinR(2*angle+phase,21*64)
              +((u*tilt)>>8)+((i*61)%19-9)*64;
        int strength=(arc*781)>>10;
        x=blend(x,u*330/(330-depth),strength);
        y=blend(y,v*330/(330-depth)-9*64,strength);
      }
      r+=r*(arc*(depth-(local?0:32))>>10)>>8;
      light+=light*(arc*(depth-(local?0:18))>>10)>>7;
      // Preserve both colours if a second move arrives during a blend.
      int h=a.hue,h2=b.hue,mix=(t+16)>>5;
      if(a.mix){
        h2=a.other;
        if(t<256)mix=blend(a.mix,a.mix>=16?32:0,t*4);
        else{
          if(a.mix>=16)h=a.other;
          h2=b.hue;
          mix=(t-256+12)/24;
        }
      }
      // Bound accumulated highlights if several updates interrupt a swoop.
      c.dot(x/64.f,y/64.f,art::cap(r,12*4096)/4096.f,art::Tint(h),
            art::cap(light,640),art::Tint(h2),h==h2?0:mix);
    }
  }
  void compose(Canvas &c,Frame &out,const Frame &src,int time){
    out.begin(false);
    c.record=&out;
    if(branches){
      // Keep the hub and every unchanged node tracking the live model.
      for(int i=0;i<goal.starts[0];++i)stamp(c,goal.dots[i]);
      out.nodes=goal.nodes;
      for(int j=0;j<goal.nodes;++j){
        out.starts[j]=out.count;
        int d=goal.starts[j],s=src.starts[j];
        if(branches&(1<<j)){
          flow(c,src.dots+s,src.starts[j+1]-s,goal.dots+d,goal.starts[j+1]-d,time,true);
        }else{
          for(int i=d;i<goal.starts[j+1];++i)stamp(c,goal.dots[i]);
        }
      }
      out.starts[out.nodes]=out.count;
    }else if(promote>=0){
      // Expand the remaining chat from its own position. Dissolve the
      // hub and any cancelled peers independently instead of mixing them in.
      int a=src.starts[promote],b=src.starts[promote+1];
      if(time<480)for(int i=0;i<src.count;++i){
        if(i>=a&&i<b)continue;
        int slot=i<a?i:i-(b-a);
        int power=ease(art::cap((handoff(slot)-time)*5,1024));
        if(!power)continue;
        Point p=src.dots[i];
        p.power=(p.power*power)>>10;
        stamp(c,p);
      }
      flow(c,src.dots+a,b-a,goal.dots,goal.count,time,true,src.count-(b-a));
    }else if(forming){
      int hub=goal.starts[0];
      // Collapse completely before reusing the source slots for branches.
      if(time<400)flow(c,src.dots,src.count,goal.dots,hub,time*1024/400,true);
      else{
        for(int i=0;i<hub;++i)stamp(c,goal.dots[i]);
        flow(c,nullptr,0,goal.dots+hub,goal.count-hub,(time-400)*1024/624,true);
      }
    }else{
      flow(c,src.dots,src.count,goal.dots,goal.count,time,false);
    }
    int extra=c.textBoost();
    if(!strcmp(src.text,goal.text)&&src.ink==goal.ink){
      c.label(goal.text,211,goal.ink,blend(src.level,goal.level,ease(time)));
    }else{
      // Fade the old legend out before drawing the new one in its place.
      const Frame &f=time<448?src:goal;
      int strength=ease(art::cap(time<448?(448-time)*3:(time-448)*3,1024));
      c.label(f.text,211,f.ink,blend(0,f.level+extra,strength)-extra);
    }
    c.record=nullptr;
  }
public:
  enum { Duration=780, BranchDuration=460 };
  uint32_t changes=0;
  bool active() const {return running;}
  void reset(){valid=running=false;branches=0;}
  void draw(Canvas &c,const char *actions,int total,bool online,int focus,
            const uint8_t *badges=nullptr,const char *retiring=nullptr){
    Key next(actions,total,online,focus,badges,retiring);
    bool layout=next.fixed!=last.fixed||next.start!=last.start||
                (!next.fixed&&(next.total!=last.total||next.n!=last.n));
    int changed=0;
    int slots=next.fixed?8:next.n;
    for(int j=0;j<slots;++j)
      if(next.codes[j]!=last.codes[j]||next.colors[j]!=last.colors[j])changed|=1<<j;
    if(valid&&(layout||changed)){
      bool local=!layout&&(next.fixed||next.total>1)&&buffers[visible].nodes==slots;
      forming=next.fixed&&!last.fixed&&last.total>=0&&last.total<=1;
      promote=-1;
      if(last.fixed&&!next.fixed&&next.total==1&&badges&&buffers[visible].nodes==8){
        int j=badges[0]>>3;
        if(buffers[visible].starts[j]<buffers[visible].starts[j+1]&&
           last.codes[j]&&last.colors[j]==(badges[0]&7)&&
           (last.codes[j]!='D'||actions[0]=='D')&&last.codes[j]!='E')promote=j;
      }
      branches=local?(changed|(running?branches:0)):0;
      visible^=1;
      ++changes;
      began=c.now;
      turn=c.phase(5700);
      tilt=Wave::sinR(c.phase(7700),69);
      running=true;
    }
    valid=true;
    last=next;
    uint32_t age=c.now-began,duration=branches?BranchDuration:Duration;
    if(age>=duration)running=false;
    Frame &out=buffers[visible];
    c.record=running?&goal:&out;
    c.record->begin(running);
    home(c,actions,total,online,focus,badges,retiring);
    c.record=nullptr;
    if(running)compose(c,out,buffers[visible^1],int(age*1024/duration));
  }
};
} // namespace prismart
