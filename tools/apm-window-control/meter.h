// SPDX-License-Identifier: MIT
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <vector>
namespace measure {
constexpr double pi=3.14159265358979323846;
struct Meter {
  explicit Meter(unsigned hz) {
    for(unsigned i=0;i<4800;i++){const auto a=2*pi*hz*i/48000.;cosine[i]=std::cos(a);sine[i]=std::sin(a);}
  }
  std::array<double,4800> sine{},cosine{};double x=0,y=0;unsigned offset=0;
  bool block(const std::array<int16_t,480>& frame,double& value){
    for(auto sample:frame){x+=sample*cosine[offset];y+=sample*sine[offset];++offset;}
    if(offset!=4800)return false;value=2.*std::hypot(x,y)/4800.;offset=0;x=y=0;return true;
  }
};
inline double median(std::vector<double> v){
  std::sort(v.begin(),v.end());const auto n=v.size();return (v[(n-1)/2]+v[n/2])*.5;
}
}
