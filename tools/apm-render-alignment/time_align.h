// SPDX-License-Identifier: MIT
// Disposable generated far-end history, advanced by every render callback. No capture is synthesized.
#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
namespace rh_timing {
using Frame=std::array<int16_t,480>;
class History {
 std::array<Frame,18> past_{};
 unsigned next_=0;
public:
 void advance(const int16_t* render){std::copy_n(render,480,past_[next_].begin());next_=(next_+1)%past_.size();}
 const int16_t* at(unsigned ms)const{
  if(ms>=past_.size()*10)return nullptr;
  return past_[(next_+2*past_.size()-1-ms/10)%past_.size()].data();
 }
};
}
