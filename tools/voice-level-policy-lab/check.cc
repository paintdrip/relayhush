// SPDX-License-Identifier: MIT
// Device-free calibration with invented signals. Emits no PCM and never creates a dump.
#include "gentle_apm.h"
#include "api/environment/environment_factory.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <vector>
namespace {
using A=webrtc::AudioProcessing;
using Frame=std::array<int16_t,480>;
using Ptr=webrtc::scoped_refptr<A>;
constexpr double pi=3.14159265358979323846;
struct Energy {
  double in=0,out=0;
  void add(const Frame& x,const Frame& y) {
    for(size_t i=0;i<x.size();++i){in+=double(x[i])*x[i];out+=double(y[i])*y[i];}
  }
  double gain() const { return in>0?std::sqrt(out/in):-1; }
};
int error(const char* x){std::printf("FAIL_FIXED_LEVEL_%s\n",x);return 1;}
uint32_t next(uint32_t& s){s=1664525u*s+1013904223u;return s;}
double white(uint32_t& s){return double(next(s)>>8)/8388608.-1.;}
Ptr build(const webrtc::Environment& env,bool candidate){
  if(candidate)return rh_speech::Builder().Build(env);
  return webrtc::BuiltinAudioProcessingBuilder().Build(env);
}
bool config(Ptr p,bool echo,bool noise,bool candidate){
  A::Config cfg;cfg.echo_canceller.enabled=echo;cfg.noise_suppression.enabled=noise;
  cfg.noise_suppression.level=A::Config::NoiseSuppression::kHigh;
  cfg.gain_controller1.enabled=false;cfg.gain_controller2.enabled=false;cfg.high_pass_filter.enabled=false;
  p->ApplyConfig(cfg);
  const auto seen=p->GetConfig();const auto wanted=(candidate&&noise)?A::Config::NoiseSuppression::kLow:cfg.noise_suppression.level;
  return seen.echo_canceller.enabled==echo&&seen.noise_suppression.enabled==noise&&seen.noise_suppression.level==wanted
      &&!seen.gain_controller1.enabled&&!seen.gain_controller2.enabled;
}
double calibration(const webrtc::Environment& env,bool candidate,bool echo,bool noise,bool echo_fixture){
  auto p=build(env,candidate);if(!p||!config(p,echo,noise,candidate))return -1;
  webrtc::StreamConfig format(48000,1);Frame far{},near{},out{},far_out{};
  std::array<Frame,6> delay{};uint32_t random=0x5d1f6b89u;double last=0;Energy m;
  for(int b=0;b<1400;++b){
    for(size_t i=0;i<far.size();++i){
      double w=white(random);
      if(echo_fixture){
        const double t=double(b*480+i)/48000.;
        last=.74*last+.26*w;
        far[i]=int16_t((6500.+cbrt(std::abs(std::sin(2*pi*2.7*t)))*5000.)*last);
        near[i]=int16_t(.46*delay[b%delay.size()][i]);
      }else{far[i]=0;near[i]=int16_t(2900*w);}
    }
    delay[b%delay.size()]=far;
    // Actual ADM uses a mutable AudioFrame in-place; with every modifier off the
    // pinned implementation may leave that exact frame unchanged, not copy into an unrelated buffer.
    out=near;far_out=far;
    if(p->ProcessReverseStream(far_out.data(),format,format,far_out.data())!=0||p->set_stream_delay_ms(60)!=0||
       p->ProcessStream(out.data(),format,format,out.data())!=0)return -1;
    if(b>=1100)m.add(near,out);
  }
  return m.gain();
}
}
int main(){
  auto env=webrtc::CreateEnvironment();
  auto p=build(env,true);if(!p)return error("BUILD");
  // A disabled filter stays disabled; LiveKit can reapply its request after a mic republish.
  if(!config(p,true,false,true)||!config(p,true,true,true)||!config(p,false,false,true)||!config(p,true,true,true))
    return error("EFFECTIVE_CONFIGURATION");
  const auto n0=calibration(env,false,false,false,false),nh=calibration(env,false,false,true,false);
  const auto nl=calibration(env,true,false,true,false),e0=calibration(env,false,false,false,true);
  const auto e1=calibration(env,true,true,false,true);
  std::printf("FIXED_LEVEL_CALIBRATION noise_ns_off=%.4f high=%.4f gentle=%.4f echo_aec_off=%.4f echo_aec_on=%.4f\n",n0,nh,nl,e0,e1);
  // Predetermined values: measurable stationary-noise reduction >=3 dB, echo reduction >=10 dB.
  if(!(n0>.8&&e0>.8&&nh>0&&nl>0&&nh<nl&&nl/n0<=.708&&e1>=0&&e1/e0<=.316))return error("NOISE_OR_ECHO");
  std::puts("FIXED_LEVEL_SYNTHETIC_ATTENUATION_AND_ECHO_PASS no_device_no_audio_export");
}
