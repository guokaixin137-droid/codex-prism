#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>
#include "../CodexPrism/StatusFrame.h"
#include "../CodexPrism/HomeMotion.h"

int main(){
  using namespace prismart::art;
  StatusFrame s;
  ResultNotice result;
  const std::string done="P3 2147483647 D 0 - 98 0 11221143 1045 X";
  const char *error="P3 14 E 0 - 98 0 11221143 1045 X";
  for(size_t i=0;i<done.size();i++)assert(!s.parse(done.substr(0,i).c_str()));
  for(auto bad:{"P3 -1 E","P3 0 D","P3 1 -","P3 2147483648 D","P3 1 X","P3 2E","P3 1 DD"})
    assert(!s.parse((std::string(bad)+" 0 - -1 0 - - X").c_str()));
  assert(!s.parse("P3 0 - 1 D -1 0 - - X")); // results are never active tasks
  assert(!s.parse("P3 0 - 1 S -1 0 - - X"));
  assert(s.parse(done.c_str())&&s.p3&&!s.count&&s.eventId==2147483647);
  result.receive(s,100,true);
  assert(result.full&&result.kind=='D');
  result.receive(s,2100,true);
  assert(s.parse("P3 0 - 0 - 98 0 11221143 1045 X"));
  result.receive(s,2150,true);
  result.tick(3699,true);
  assert(result.full&&result.kind=='D');
  result.tick(3700,true);
  assert(!result.full&&result.kind=='-');
  assert(s.parse(done.c_str()));
  result.receive(s,3750,true);
  assert(result.kind=='-');
  assert(s.parse(error));
  result.receive(s,3800,true);
  assert(result.full&&result.kind=='E');
  assert(s.parse("P3 0 - 1 W -1 0 - - L"));
  result.receive(s,4300,true);
  assert(!result.full&&result.kind=='-'&&s.actions[0]=='W');
  assert(s.parse("P3 16 D 5 RHCWT -1 0 - - L"));
  result.receive(s,5100,true);
  assert(!result.full&&result.kind=='D'&&s.count==5);
  result.tick(5160,false);
  assert(result.kind=='-');
  assert(s.parse("P3 17 E 0 - -1 0 - - X"));
  result.receive(s,5400,false);
  result.receive(s,5800,true);
  assert(result.kind=='-');
  assert(s.parse("P3 18 D 0 - -1 0 - - X"));
  result.receive(s,0xffffff80u,true);
  result.tick(100,true);
  assert(result.full);
  result.tick(3500,true);
  assert(!result.full);
  assert(!strcmp(Canvas::caption('D'),"DONE")&&!strcmp(Canvas::caption('W'),"QUESTION"));
  assert(!strcmp(Canvas::caption('E'),"ERROR")&&!strcmp(Canvas::caption('H'),"THINKING"));
  static uint16_t px[240*240];
  for(char kind:{'D','E'}){
    Canvas c(px,2000,500);
    c.resultBadge(kind,1800);
    int lit=0;
    for(int i=0;i<240*240;++i)if(px[i]){
      ++lit;
      assert(i%240>=188&&i/240<56);
    }
    assert(lit>100);
  }
  puts("P3 results, expiry, badges, waiting, interruptions and replay suppression passed.");
}
