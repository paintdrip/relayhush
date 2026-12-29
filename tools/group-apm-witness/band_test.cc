#include "band.h"
#include <array>
#include <cassert>
#include <limits>
int main(){for(int rate:{8000,16000,32000,48000})for(int hz:{400,700}){
  std::array<float,480> s{};for(int i=0;i<rate/100;i++)s[i]=1000.f*std::sin(6.283185307179586*hz*i/rate);
  const auto original=s;rh_diag::Metrics m{};assert(rh_diag::band(s.data(),rate/100,rate,hz,m));
  assert(std::abs(std::sqrt(m.squared_tone)-1000)<.1&&std::abs(std::sqrt(m.power)-707.1)<.1&&s==original);
  assert(rh_diag::band(s.data(),rate/100,rate,hz==700?400:700,m)&&m.squared_tone<.01);
  assert(!rh_diag::band(s.data(),rate/100-1,rate,hz,m));s[2]=std::numeric_limits<float>::quiet_NaN();
  assert(!rh_diag::band(s.data(),rate/100,rate,hz,m));}}
