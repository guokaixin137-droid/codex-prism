#include <Arduino.h>
#include <SPI.h>
#include <Wire.h>
#include <Preferences.h>
#include <Adafruit_ST7789.h>
#include "Hardware.h"
#include "Navigation.h"
#include "Gravity.h"
#include "StatusFrame.h"
#include "HomeMotion.h"
#include "TokenArt.h"

namespace {
using prismboard::Board;
Adafruit_ST7789 tft(&SPI,Board::cs,Board::dc,Board::rst);
uint16_t* pixels=nullptr;
Navigation nav;
DataTilt browse;
prismart::HomeMotion motion;
prismart::art::CodingClock coding;
StatusFrame status;
HomeEvents outcome;
Gravity gravity;
constexpr bool daylight=true;  // Fixed at the brightest preset, including after reboot.
uint32_t lastFrame=0, lastSync=0, lastHello=0, frames=0;
uint8_t deviceId=0;
bool sensorOK=false, synced=false, rotate180=Board::rotate180, mirror=Board::mirror;
uint32_t noticeAt=0;
const char *notice=nullptr;
float leftAxis[3]={};
bool hasAxis=false;
uint32_t tapsPhysical=0;
bool isOnline(uint32_t now){return synced&&now-lastSync<=8500;}

bool readMotion(uint8_t reg,uint8_t* dst,size_t count){
  Wire.beginTransmission(Board::motionAddress);
  Wire.write(reg);
  if(Wire.endTransmission(false)!=0||Wire.requestFrom(Board::motionAddress,count)!=count)return false;
  while(count--)*dst++=Wire.read();
  return true;
}
bool configureMotion(){
  if(!Board::motion)return false;
  static bool busReady=false;
  if(!busReady){
    busReady=Wire.begin(Board::sda,Board::scl,Board::i2cHz);
    if(!busReady)return false;
    Wire.setTimeOut(15);
  }
  if(!readMotion(0,&deviceId,1)||(deviceId!=0xe5&&deviceId!=0xe6))return false;
  // Use the aquarium's 3-axis single-tap latch.
  const uint8_t settings[][2]={{0x2d,0},{0x2c,0x0c},{0x31,0x0b},{0x1d,32},
    {0x21,55},{0x2a,7},{0x2e,0x40},{0x2d,8}};
  for(auto &p:settings){
    Wire.beginTransmission(Board::motionAddress);Wire.write(p,2);
    if(Wire.endTransmission())return false;
  }
  uint8_t event;
  return readMotion(0x30,&event,1);
}

void readTilt(uint32_t now) {
  static uint32_t last=0;
  if(now-last<25)return;
  last=now;
  uint8_t raw[6];
  if(!readMotion(0x32,raw,sizeof(raw)))return;
  int16_t counts[3];
  for(int i=0;i<3;++i)counts[i]=int16_t(raw[2*i]|(raw[2*i+1]<<8));
  int direction=gravity.sample(counts,hasAxis?leftAxis:nullptr,now,nav.recentImpact(now));
  if(direction&&nav.page==Navigation::Home&&isOnline(now))
    nav.tilt(direction,strlen(status.actions),now);
}

void controls(uint32_t now){
  static uint32_t polled=0,retry=0,pressedAt=0;
  static bool pressed=false;
  const bool down=digitalRead(Board::button)==LOW;
  if(down&&!pressed)pressedAt=now;
  if(!down&&pressed){
    if(now-pressedAt>=900){
      nav.suppressImpact(now);
      if(now-pressedAt>=4500){
        notice="MAX LIGHT";
      }else if(now-pressedAt>=2500){
        rotate180=!rotate180;
        tft.setRotation(rotate180?2:0);
        tft.fillScreen(0);
        notice=rotate180?"ROT 180":"ROT 0";
      }else{
        mirror=!mirror;
        notice=mirror?"MIRROR ON":"MIRROR OFF";
      }
      noticeAt=now;
      Preferences p;
      if(p.begin(Board::settings(),false)){
        p.putBool("flip",rotate180);p.putBool("glassMirror",mirror);
        p.end();
      }
    }else if(now-pressedAt>=40)nav.tap(now);
    else nav.suppressImpact(now);
  }
  pressed=down;
  if(Board::motion&&!sensorOK&&now-retry>4000){retry=now;sensorOK=configureMotion();}
  if(sensorOK&&now-polled>=6){
    polled=now;
    uint8_t flags;
    if(!readMotion(0x30,&flags,1))sensorOK=false;
    else if((flags&0x40)&&now>750&&!down){
      nav.tap(now);++tapsPhysical;
    }
    if(!down)readTilt(now);
  }
  nav.tick(now);
}

void report(uint32_t now){
  bool online=isOnline(now);
  const char *mode=!online?"offline":status.count<0?"missing":
    status.count==0?"idle":status.count==1?"single":"multi";
  // Keep the legacy diagnostic keys. No tap waits for a second gesture.
  Serial.printf("PRISM frames=%lu sensor=%02X ready=%u page=%u auto=0 taps=0 hits=%lu online=%u chats=%d home=%s week=%d reset=%s updated=%s token=%u today=%llu heap=%u mirror=%u rot=%u day=%u morph=%u changes=%lu proto=%u result=%c action=%c badge=%d wait=%d peers=%d vx=%d vy=%d level=%d light=MAX unread=%d focus=%d guided=0 pick=%d countdown=%d left=%d month=%d input=%lld output=%lld\n",
   (unsigned long)frames,deviceId,sensorOK,nav.page,(unsigned long)tapsPhysical,
   online,status.count,mode,status.percent,status.reset,status.updated,online&&status.tokens.valid,
   (unsigned long long)(online&&status.tokens.valid?status.tokens.week[6]:0),ESP.getFreeHeap(),mirror,rotate180?180:0,daylight,
   motion.active(),(unsigned long)motion.changes,status.p8?8:status.p7?7:status.p6?6:status.p5?5:status.p4?4:status.p3?3:2,outcome.kind,
   online&&status.count==1?status.actions[0]:'-',
   online&&status.layout()&&status.count>0?int(status.badges[0]):-1,
   int(online&&status.waiting),int(outcome.group>=0),int(100*gravity.x),int(100*gravity.y),int(gravity.calibrated()),
   online?status.unreadCount():0,nav.focus,browse.day,int(browse.countdown),
   online?status.countdown(now-lastSync):-1,online?status.tokenMonth:0,
   (long long)(online&&status.tokens.valid?status.tokens.inputs[6]:-1),
   (long long)(online&&status.tokens.valid?status.tokens.outputs[6]:-1));
}
void onLine(const char* line,uint32_t now){
  // Diagnostic events use the same recognizer as physical taps.
  if(!strcmp(line,"KNOCK")){nav.tap(now);return;}
  if(!strcmp(line,"STATUS")){
    nav.tick(now);
    report(now);
    return;
  }
  StatusFrame next;
  if(!next.parse(line))return;
  int previousFocus=nav.focus;
  nav.focus=next.remapFocus(status,nav.focus);
  outcome.accept(status,next,now,nav.page==Navigation::Home,isOnline(now),previousFocus,nav.focus);
  status=next;lastSync=now;synced=true;
  Serial.println(status.p8?"P8 OK":status.p7?"P7 OK":status.p6?"P6 OK":status.p5?"P5 OK":status.p4?"P4 OK":status.p3?"P3 OK":"P2 OK");
}
void pumpUSB(uint32_t now){
  static char buffer[768];
  static unsigned used=0;
  static bool discard=false;
  for(int i=0;i<sizeof(buffer)&&Serial.available()>0;++i){
    int b=Serial.read();
    if(b=='\n'){
      buffer[used]=0;
      if(used&&!discard)onLine(buffer,now);
      used=0;discard=false;
    }else if(b!='\r'){
      if(b<32||b>126||used>=sizeof(buffer)-1)discard=true;
      else if(!discard)buffer[used++]=char(b);
    }
  }
  if(now-lastHello>=2000){
    lastHello=now;
    Serial.println("CODEXPRISM/8 READY");
    Serial.println("CODEXPRISM/7 READY");
    Serial.println("CODEXPRISM/6 READY");
    Serial.println("CODEXPRISM/5 READY");
    Serial.println("CODEXPRISM/4 READY");
    Serial.println("CODEXPRISM/3 READY");
    Serial.println("CODEXPRISM/2 READY");
    report(now);
  }
}
}

void setup(){
  Serial.setRxBufferSize(1024);
  Serial.setTxBufferSize(1024);
  Serial.begin(115200);
  pinMode(Board::button,INPUT_PULLUP);
  pixels=static_cast<uint16_t*>(malloc(240*240*2));
  Preferences p;
  if(Board::importAquarium&&p.begin("aquarium",true)){
    rotate180=p.getBool("flipped",rotate180);
    if(p.getBytesLength("leftAxis")==sizeof(leftAxis))
      hasAxis=p.getBytes("leftAxis",leftAxis,sizeof(leftAxis))==sizeof(leftAxis);
    p.end();
  }
  if(p.begin(Board::settings(),true)){
    rotate180=p.getBool("flip",rotate180);
    mirror=p.getBool("glassMirror",mirror);p.end();
  }
  sensorOK=configureMotion();
  SPI.begin(Board::sck,-1,Board::mosi,Board::cs);
  tft.init(Board::width,Board::height);
  tft.setSPISpeed(Board::spiHz);
  tft.setRotation(rotate180?2:0);tft.fillScreen(0);
  if(!pixels){
    tft.setCursor(55,150);tft.setTextColor(0xf800);tft.print("FRAME BUFFER ERROR");
  }
}

void loop(){
  uint32_t now=millis();
  controls(now);pumpUSB(now);
  if(!pixels){delay(50);return;}
  if(now-lastFrame<40){delay(1);return;}
  lastFrame=now;
  bool online=isOnline(now);
  prismart::art::Canvas c(pixels,now,now-nav.pageSince,daylight);
  gravity.tick(now);
  c.view(gravity.x,gravity.y);
  browse.update(nav.page,gravity.x,gravity.y,now,
                !online||!sensorOK||nav.recentImpact(now));
  const char *peers=outcome.peers(now,online&&nav.page==Navigation::Home,nav.focus);
  c.codingTime=coding.tick(now,online&&!peers&&!outcome.full&&status.count==1&&status.actions[0]=='C');
  // The 2 s status poll must not restart the 16 s idle animation.
  static uint32_t idleSince=0;
  static bool wasIdle=false;
  bool idle=online&&!peers&&!outcome.full&&status.count==0;
  if(idle&&!wasIdle)idleSince=now;
  wasIdle=idle;
  c.idleTime=now-idleSince;
  if(nav.page!=Navigation::Home)motion.reset();
  switch(nav.page){
    case Navigation::Quota:
      c.quota(online?status.percent:-1,status.stale,status.reset,status.updated,
              online&&browse.countdown?status.countdown(now-lastSync):-1);
      break;
    case Navigation::Planet:
      prismart::tokenPlanet(c,status.tokens,online,browse.day,status.tokenMonth);
      break;
    default:
      if(outcome.full&&!peers){
        char mark[]={outcome.kind,0};
        motion.draw(c,mark,1,true,-1);
      }else{
        motion.draw(c,status.actions,status.count,online,nav.focus,status.layout(),peers);
        if(outcome.kind!='-'&&outcome.corner)c.resultBadge(outcome.kind,now-outcome.since);
      }
      break;
  }
  if(online&&status.waiting){
    int skip=nav.page==Navigation::Home?(nav.focus<0?0:nav.focus/8):-1;
    int target=status.firstWait(skip);
    if(target>=0&&status.layout())c.waitingCompass(status.badges[target],nav.page==Navigation::Planet);
    else if(target>=0||status.firstWait()<0)c.waitingLight();
  }
  c.navigation(nav.page);
  if(notice&&now-noticeAt<1600){
    c.box(0,0,240,25,0);c.label(notice,5,prismart::art::Ice,63);
  }else{
    notice=nullptr;
  }
  if(mirror)prismart::mirrorFrame(pixels);
  tft.drawRGBBitmap(0,prismboard::top,pixels,240,240);
  ++frames;
  delay(1);
}
