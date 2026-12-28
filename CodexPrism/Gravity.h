#pragma once
#include <math.h>
#include <stdint.h>

// ADXL full-resolution readings, 256 counts/g. No display or I2C dependency.
struct Gravity {
  float x=0, y=0;
  bool calibrated() const {return samples==35;}

  // A positive lateral tilt points left, as in the original focus gesture.
  int sample(const int16_t raw[3],const float *leftAxis,uint32_t now,bool tapping){
    if(tapping){
      tapTime=now;
      muted=true;
      return 0;
    }
    if(muted && now-tapTime<110)return 0;
    muted=false;
    Vec a={raw[0]/256.f,raw[1]/256.f,raw[2]/256.f};
    float magnitude2=dot(a,a);
    // Reject free fall and impacts before normalizing a vibration into a tilt.
    if(magnitude2<.58f || magnitude2>1.60f)return 0;
    a=unit(a);
    const uint32_t gap=now-lastGood;
    lastGood=now;
    if(samples<35){
      // Restart the level estimate if the device moves during power-up.
      if(gap>250 || dot(a,level)<.997f)samples=0;
      float weight=1.f/++samples;
      level.x+=(a.x-level.x)*weight;
      level.y+=(a.y-level.y)*weight;
      level.z+=(a.z-level.z)*weight;
      if(samples==35)axes(leftAxis);
      return 0;
    }
    Vec delta={a.x-level.x,a.y-level.y,a.z-level.z};
    float lateral=dot(delta,left);
    // Match the original 0.29 low-pass coefficient at 25 ms. Cap the
    // first step after a slow display frame or a sensor reconnect.
    float dt=gap>70 ? 70.f : float(gap);
    float alpha=dt/(60.f+dt);
    horizontal.follow(lateral,alpha);
    vertical.follow(dot(delta,down),alpha);
    x=horizontal.view();
    y=vertical.view();
    // A stale sensor can fade the picture, but cannot re-arm the gesture.
    if(fabsf(horizontal.value)<.11f && fabsf(lateral)<.11f)latched=false;
    if(latched || fabsf(horizontal.value)<.28f || lateral*horizontal.value<=0)return 0;
    latched=true;
    return horizontal.value>0 ? -1 : 1;
  }

  // Called even if the sensor is absent or every sample is rejected.
  void tick(uint32_t now){
    uint32_t elapsed=now-lastTick;
    lastTick=now;
    uint32_t age=now-lastGood;
    if(samples<35 || age<=240)return;
    if(elapsed>age-240)elapsed=age-240;
    float k=age>=950 ? 0.f : 110.f/(110.f+float(elapsed));
    horizontal.decay(k);
    vertical.decay(k);
    x=horizontal.view();
    y=vertical.view();
  }

private:
  struct Vec {float x,y,z;};
  static float dot(Vec a,Vec b){return a.x*b.x+a.y*b.y+a.z*b.z;}
  static Vec unit(Vec a){
    float k=1.f/sqrtf(dot(a,a));
    return {a.x*k,a.y*k,a.z*k};
  }
  static Vec cross(Vec a,Vec b){
    return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};
  }
  void axes(const float *saved){
    level=unit(level);
    // The 50 mm device mounts the board either on its side or flat.
    left=fabsf(level.z)<.55f ? Vec{0,0,1} : Vec{1,0,0};
    if(saved){
      Vec candidate={saved[0],saved[1],saved[2]};
      float m=dot(candidate,candidate);
      if(m>.001f && m<1.e6f){
        candidate=unit(candidate);
        if(fabsf(dot(candidate,level))<.95f)left=candidate;
      }
    }
    down=unit(cross(level,left));
    left=cross(down,level);
  }
  struct Channel {
    float older=0,previous=0,value=0;
    void follow(float next,float alpha){
      // A median of three rejects even a one-frame shock close to 1 g.
      float lo=older<previous?older:previous,hi=older>previous?older:previous;
      float middle=next<lo?lo:next>hi?hi:next;
      older=previous;
      previous=next;
      value+=(middle-value)*alpha;
    }
    void decay(float k){
      value*=k;
      older=previous=value;
    }
    float view() const {
      float v=fabsf(value);
      if(v<=.023f)return 0;
      float strength=v>=.25f ? 1.f : (v-.023f)/(.25f-.023f);
      return value<0 ? -strength : strength;
    }
  };
  Vec level={},left={},down={};
  Channel horizontal,vertical;
  uint32_t lastTick=0,lastGood=0,tapTime=0;
  uint8_t samples=0;
  bool latched=false,muted=false;
};
