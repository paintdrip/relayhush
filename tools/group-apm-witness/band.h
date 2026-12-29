#pragma once
#include <cmath>
#include <cstddef>
#include <cstdint>
// Two accumulated magnitudes for one known, mono, virtual 10-ms input.
// No sample buffer is kept; the function cannot change its input.
namespace rh_diag {
struct Metrics { double power; double squared_tone; };
inline bool band(const float* x, size_t n, int rate, int hz, Metrics& out) {
  if (!x || (rate!=8000 && rate!=16000 && rate!=32000 && rate!=48000) ||
      n!=static_cast<size_t>(rate/100) || (hz!=400 && hz!=700)) return false;
  const double k=2.*std::cos(6.283185307179586*hz/rate);
  double a=0,b=0,e=0;
  for(size_t i=0;i<n;++i){const double v=x[i];if(!std::isfinite(v)||std::abs(v)>131072.)return false;
    const double cur=v+k*a-b;b=a;a=cur;e+=v*v;}
  out={e/n,4.*std::fmax(0.,a*a+b*b-k*a*b)/(double(n)*n)};return true;
}
}
