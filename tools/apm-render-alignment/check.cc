// SPDX-License-Identifier: MIT
#include "time_align.h"
#include <cstdio>
int main() {
 using namespace rh_timing;
 History h;
 for(int k=1;k<=253;k++){
  Frame in{};in.fill(int16_t(k));h.advance(in.data());
  // 150 frames elapse without any simulated capture reads, but playout never stops.
  if(k>=50&&k<200)continue;
  for(unsigned ms : {0u,20u,60u,100u,179u}){
   const auto fixed=h.at(ms), margin=h.at(ms>30?ms-30:0);
   if(!fixed||!margin)return 1;
   int earlier=k-int(ms/10),reserved=k-int((ms>30?ms-30:0)/10);
   for(unsigned j=0;j<480;j++)if(fixed[j]!=(earlier>0?earlier:0)||margin[j]!=(reserved>0?reserved:0))return 2;
  }
 }
 if(h.at(180)!=nullptr||h.at(1000)!=nullptr)return 3;
 std::puts("SYNTHETIC_CAUSAL_RENDER_HISTORY known_impulses=253 stop_without_capture=150 wrong_delay_fails_closed");
}
