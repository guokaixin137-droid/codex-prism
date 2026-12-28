#pragma once
#include <stdint.h>
#include <string.h>

struct TokenFrame {
  bool valid=false, stale=false, loading=false;
  uint64_t week[7]={};
  uint8_t day[7]={};
  int64_t inputs[7], outputs[7];

  TokenFrame(){clearDetails();}
  void clearDetails(){
    for(int i=0;i<7;i++)inputs[i]=outputs[i]=-1;
  }

  static bool number(const char *&p,uint64_t &value){
    if(*p<'0'||*p>'9')return false;
    value=0;
    do{
      value=value*10+(*p++-'0');
      if(value>9007199254740991ULL)return false;
    }while(*p>='0'&&*p<='9');
    return true;
  }

  // X = missing, L = loading. P8 replaces the legacy brightness strip
  // with seven inputs then seven outputs. A dash is unknown, never zero.
  bool parse(const char *p,bool details=false) {
    valid=loading=stale=false;
    clearDetails();
    if(!strcmp(p,"X")||!strcmp(p,"L")){
      loading=(*p=='L');
      return true;
    }
    if((*p!='0'&&*p!='1')||p[1]!=' ')return false;
    stale=*p=='1';
    p+=2;
    for(int i=0;i<7;++i,p+=2){
      if(*p<'0'||*p>'3'||p[1]<'0'||p[1]>'9')return false;
      day[i]=10*(p[0]-'0')+(p[1]-'0');
      if(day[i]<1||day[i]>31)return false;
      if(i && day[i]!=day[i-1]+1 && !(day[i-1]>=28&&day[i]==1))return false;
    }
    if(*p++!=' ')return false;
    for(auto &value:week)if(!number(p,value)||*p++!=' ')return false;
    if(details){
      for(int i=0;i<14;i++){
        if(i&&*p++!=' ')return false;
        if(*p=='-'){++p;continue;}
        uint64_t value;
        if(!number(p,value)||value>week[i%7])return false;
        (i<7?inputs:outputs)[i%7]=int64_t(value);
      }
      for(int i=0;i<7;i++){
        if(inputs[i]>=0&&outputs[i]>=0&&uint64_t(inputs[i]+outputs[i])!=week[i])return false;
      }
    }else{
      for(int i=0;i<365;i++,p++)if(*p<'0'||*p>'7')return false;
    }
    if(*p)return false;
    valid=true;
    return true;
  }
};
