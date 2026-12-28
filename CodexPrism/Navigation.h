#pragma once
#include <stdint.h>

struct Navigation {
  // The enum order is shared by single taps and the footer indicators.
  enum : uint8_t { Home, Planet, Quota, Pages };
  enum { Debounce=85, Settle=150 };
  uint8_t page=Home;
  uint32_t pageSince=0;
  int focus=-1;
  uint32_t focusAt=0;

  void selectPage(unsigned p,uint32_t now) {
    page=p%Pages;
    pageSince=now;
    focus=-1;
  }
  void tap(uint32_t now) {
    // Ignore the case rebound without delaying an independent tap.
    if(settling&&now-lastImpact<Debounce)return;
    selectPage(page+1,now);
    suppressImpact(now);
  }
  // BOOT can also trip the accelerometer on release, even after a long
  // press that only changed a setting. Consume that vibration as well.
  void suppressImpact(uint32_t now) {
    lastImpact=now;
    settling=true;
  }
  bool recentImpact(uint32_t now) const {
    return settling&&now-lastImpact<Settle;
  }
  void tilt(int direction,int count,uint32_t now) {
    if(page!=Home||count<2)return;
    focus=(focus<0||focus>=count)?(direction>0?0:count-1):(focus+direction+count)%count;
    focusAt=now;
  }
  void tick(uint32_t now) {
    if(focus>=0&&now-focusAt>=4500)focus=-1;
    if(!recentImpact(now))settling=false;
  }
private:
  uint32_t lastImpact=0;
  bool settling=false;
};

// Normalized, calibrated gravity input. A gentle data gesture is separate
// from the stronger, one-step tilt used to focus a task on Home.
struct DataTilt {
  enum { Settle=100, Repeat=900, Release=350 };
  int day=-1;
  bool countdown=false;
  void update(uint8_t tab,float x,float y,uint32_t now,bool blocked=false){
    if(page!=tab||blocked||tab==Navigation::Home){
      page=tab;
      clear();
      if(blocked||tab==Navigation::Home)return;
    }
    const float ax=x<0?-x:x,ay=y<0?-y:y;
    const bool quota=tab==Navigation::Quota;
    float strength=quota&&ay>ax?ay:ax;
    int sign=quota?1:x>0?-1:1;
    if(strength<(candidate==sign?.18f:.34f)){
      candidate=0;
      if(now-lastHeld>=Release)clear();
      return;
    }
    lastHeld=now;
    if(candidate!=sign){candidate=sign;since=now;return;}
    if(now-since<Settle)return;
    if(quota){countdown=true;return;}
    if(sign==direction&&now-lastStep<Repeat)return;
    direction=sign;
    lastStep=now;
    if(day<0)day=sign>0?0:5;
    else if(day+sign>=0&&day+sign<7)day+=sign;
  }
private:
  uint8_t page=Navigation::Home;
  int candidate=0,direction=0;
  uint32_t since=0,lastStep=0,lastHeld=0;
  void clear(){day=-1;countdown=false;candidate=direction=0;}
};
