// SPDX-License-Identifier: MIT
#include "route_state.h"
// No audio device is opened: controlled edges here prove the counting rule and disk collector.
int main() {
  rh_route::State s; s.bind(0);
  s.event(3,0,0);s.event(5,11,0);s.event(6,7,0);
  for(unsigned i=0;i<23;i++)s.rule.callback();
  s.event(3,0,0);auto before=s.rule.snapshot();
  for(unsigned i=0;i<5;i++)s.rule.callback();
  s.event(7,11,before);s.event(4,0,0);s.event(8,7,0);s.event(3,0,0);s.event(5,11,s.rule.snapshot());
}
