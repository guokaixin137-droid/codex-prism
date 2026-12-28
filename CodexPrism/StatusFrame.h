#pragma once
#include <stdio.h>
#include <string.h>
#include "TokenFrame.h"

struct StatusFrame {
  int count=-1;
  char actions[65]={};
  int percent=-1;
  int stale=0;
  char reset[9]={},updated[5]={};
  TokenFrame tokens;
  bool p3=false,p4=false,p5=false,p6=false,p7=false,p8=false,waiting=false;
  int resetSeconds=-1, tokenMonth=0;
  int countdown(uint32_t age) const {
    if(resetSeconds<0)return -1;
    int remaining=resetSeconds-int(age/1000);
    return remaining>0?remaining:0;
  }
  char ended[65]={};
  // Each entry is a physical slot (high three bits) and palette index.
  uint8_t badges[64]={};
  const uint8_t *layout() const {return (p4||p5||p6||p7||p8)?badges:nullptr;}
  int firstWait(int excludePage=-1) const {
    for(int i=0;actions[i];++i)
      if(actions[i]=='W'&&i/8!=excludePage)return i;
    return -1;
  }
  int unreadCount() const {
    int n=0;
    for(const char *p=actions;*p;++p)n+=*p=='D';
    return n;
  }
  int remapFocus(const StatusFrame &old,int focus) const {
    if(focus<0||count<2||focus>=64||focus>=old.count)return -1;
    if(!layout()||!old.layout())return !layout()&&!old.layout()&&count==old.count?focus:-1;
    // A new chat may immediately occupy a retired chat's slot and colour.
    if(eventId&&eventId!=old.eventId&&strlen(ended)==strlen(old.actions)&&ended[focus]!='-')return -1;
    const int start=focus/8*8;
    for(int i=start;i<start+8&&i<count;++i)
      if(badges[i]==old.badges[focus])return i;
    return -1;
  }
  uint32_t eventId=0;
  char result='-';

  static bool validTime(const char *s, bool date){
    if(!strcmp(s,"-"))return true;
    if(strlen(s)!=(date?8:4)||strspn(s,"0123456789")!=strlen(s))return false;
    if(date){
      int month=(s[0]-'0')*10+s[1]-'0',day=(s[2]-'0')*10+s[3]-'0';
      if(month<1||month>12||day<1||day>31)return false;
      s+=4;
    }
    return (s[0]-'0')*10+s[1]-'0'<24 && s[2]<'6';
  }

  bool parse(const char *line) {
    p3=!strncmp(line,"P3 ",3);
    p4=!strncmp(line,"P4 ",3);
    p5=!strncmp(line,"P5 ",3);
    p6=!strncmp(line,"P6 ",3);
    p7=!strncmp(line,"P7 ",3);
    p8=!strncmp(line,"P8 ",3);
    resetSeconds=-1;
    tokenMonth=0;
    if(!p3&&!layout()&&strncmp(line,"P2 ",3))return false;
    line+=3;
    eventId=0;
    result='-';
    ended[0]=0;
    if(p3||layout()){
      // P3 adds a transient result, independent of the number of live jobs.
      const char *start=line;
      while(*line>='0'&&*line<='9'){
        uint32_t digit=*line++-'0';
        if(line-start>10||eventId>(2147483647u-digit)/10)return false;
        eventId=eventId*10+digit;
      }
      if(line==start||*line++!=' ')return false;
      result=*line++;
      if(result!='-'&&result!='D'&&result!='E')return false;
      if(*line++!=' '||(!eventId)!=(result=='-'))return false;
    }
    int at=0;
    if(sscanf(line,"%4d %64s%n",&count,actions,&at)!=2||!at||line[at]!=' ')return false;
    if(count < -1||count>999)return false;
    line+=at+1;
    const int size=count>64?64:count;
    if(count<=0){
      if(strcmp(actions,"-"))return false;
      actions[0]=0;
    }else{
      size_t n=strlen(actions);
      const char *allowed=(p6||p7||p8)?"RHCWTD":(p3||layout())?"RHCWT":"CSTDWHAUR";
      if(n!=size_t(size)||strspn(actions,allowed)!=n)return false;
      // P2's D was a working activity. In P6 it is a retained unread turn.
      if(!p3&&!layout())
        for(size_t i=0;i<n;++i)if(strchr("SDAU",actions[i]))actions[i]='R';
    }
    if(layout()){
      const char *alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
      if(size<=0&&*line++!='-')return false;
      int slots=0,colors=0;
      for(int i=0;i<size;++i){
        if(i%8==0)slots=colors=0;
        const char *p=*line?strchr(alphabet,*line):nullptr;
        if(!p)return false;
        ++line;
        badges[i]=uint8_t(p-alphabet);
        int slot=1<<(badges[i]>>3),color=1<<(badges[i]&7);
        if((slots&slot)||(colors&color))return false;
        slots|=slot;
        colors|=color;
      }
      if(*line++!=' ')return false;
    }
    waiting=strchr(actions,'W')!=nullptr;
    if(p5||p6||p7||p8){
      if((*line!='0'&&*line!='1')||line[1]!=' ')return false;
      if(waiting!=(*line=='1')&&(count<=64||waiting))return false;
      waiting=*line=='1';
      line+=2;
      size_t n=strspn(line,"-DE");
      if(!n||n>64||line[n]!=' ')return false;
      if(n>1||*line!='-'){
        memcpy(ended,line,n);
        ended[n]=0;
        if(!eventId||!strpbrk(ended,"DE")||(result=='D'&&strchr(ended,'E')))return false;
      }
      line+=n+1;
    }
    at=0;
    if(sscanf(line,"%4d %1d %8s %4s %n",&percent,&stale,reset,updated,&at)!=4||!at)return false;
    if(percent < -1||percent>100||stale<0||stale>1)return false;
    if(!validTime(reset,true)||!validTime(updated,false))return false;
    line+=at;
    if(p7||p8){
      // No RTC on the prism. The host refreshes the countdown on every
      // snapshot. Only a month's number is needed for the seven day strip.
      if(!strncmp(line,"-1 ",3))line+=3;
      else{
        size_t digits=strspn(line,"0123456789");
        if(!digits||digits>6||line[digits]!=' '||percent<0||strlen(reset)!=8)return false;
        resetSeconds=0;
        while(digits--)resetSeconds=resetSeconds*10+(*line++-'0');
        ++line;
      }
      size_t digits=strspn(line,"0123456789");
      if(!digits||digits>2||line[digits]!=' ')return false;
      while(digits--)tokenMonth=tokenMonth*10+(*line++-'0');
      if(tokenMonth>12)return false;
      ++line;
    }
    return tokens.parse(line,p8)&&(!(p7||p8)||tokens.valid==(tokenMonth!=0));
  }
};

// Result events are consumed even off Home, so a later tap or retry
// cannot replay them. Never turn disappearing jobs into successes.
struct ResultNotice {
  enum { Duration=3600 };
  uint32_t seen=0,since=0;
  char kind='-';
  bool full=false;
  void clear(){kind='-';full=false;}
  void receive(const StatusFrame &s,uint32_t now,bool home){
    if(!home||s.count<0||(full&&s.count>0)||(!full&&s.count==0))clear();
    if(!s.eventId||s.eventId==seen)return;
    seen=s.eventId;
    if(!home||s.count<0)return;
    since=now;
    kind=s.result;
    full=!s.count;
  }
  void tick(uint32_t now,bool visible){
    if(!visible||now-since>=Duration)clear();
  }
};

// An outcome belongs to the previous acknowledged list. Resolve it before
// replacing that list. Only vacant sites can host a retiring node.
struct HomeEvents : ResultNotice {
  enum { Hold=1250, Return=460 };
  char marks[8]={};
  int group=-1;
  bool corner=false;
  void accept(const StatusFrame &old,const StatusFrame &next,uint32_t now,
              bool home,bool live,int previousFocus,int focus){
    bool fresh=next.eventId&&next.eventId!=seen;
    receive(next,now,home);
    if(kind=='-'){group=-1;corner=false;return;}
    if(!fresh)return;
    group=-1;
    corner=!full;
    if(!live||!((old.p5&&next.p5)||(old.p6&&next.p6)||(old.p7&&next.p7)||(old.p8&&next.p8))||old.count<2||
       !next.ended[0]||strlen(next.ended)!=strlen(old.actions))return;
    int page=previousFocus<0?0:previousFocus/8;
    if(page>=8||page!=(focus<0?0:focus/8))return;
    int occupied=0;
    for(int i=page*8;i<page*8+8&&next.actions[i];++i)
      occupied|=1<<(next.badges[i]>>3);
    bool missing=false,hasError=false;
    memset(marks,0,sizeof(marks));
    for(int i=0;next.ended[i];++i){
      if(next.ended[i]=='-')continue;
      int slot=old.badges[i]>>3;
      if(i/8!=page||(occupied&(1<<slot))){missing=true;continue;}
      marks[slot]=next.ended[i];
      hasError|=marks[slot]=='E';
      group=page;
    }
    corner=!full&&(missing||group<0||(kind=='E'&&!hasError));
  }
  const char *peers(uint32_t now,bool visible,int focus){
    tick(now,visible);
    if(kind=='-'||group!=(focus<0?0:focus/8)||now-since>=Hold+Return)group=-1;
    if(group<0)return nullptr;
    // Keep the hub in place while the former markers retract into it.
    if(now-since>=Hold)memset(marks,0,sizeof(marks));
    return marks;
  }
};
