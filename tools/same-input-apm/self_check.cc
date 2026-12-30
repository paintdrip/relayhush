// SPDX-License-Identifier: MIT
#define RH_SHADOW_MEMORY_CHECK 1
#include "rh_fixture_same_input.h"
#include "api/environment/environment_factory.h"
#include <chrono>
#include <thread>
namespace {
using namespace rh_same;
void require(bool v,const char* why){if(!v){std::printf("FAIL_SAME_INPUT_%s\n",why);std::exit(2);}}
Inner build(bool memory,const webrtc::Environment& e,std::array<Row,cap>& rows){
 if(!memory)return builder()->Build(e);
 auto p=webrtc::BuiltinAudioProcessingBuilder().Build(e);
 return webrtc::make_ref_counted<Compared>(std::move(p),e,std::make_unique<Meter>(rows));
}
}
int main(int argc,char** argv){
 using namespace rh_same;require(argc==3,"TWO_PUBLIC_ARGUMENTS");
 bool memory=std::string(argv[1])=="memory",floats=std::string(argv[2])=="float";
 require((memory||std::string(argv[1])=="gated")&&(floats||std::string(argv[2])=="s16"),"PUBLIC_MODES");
 auto e=webrtc::CreateEnvironment();std::array<Row,cap> rows{};auto use=build(memory,e,rows),base=webrtc::BuiltinAudioProcessingBuilder().Build(e);
 require(use&&base,"FACTORIES");
 auto cfg=base->GetConfig();cfg.echo_canceller.enabled=true;cfg.noise_suppression.enabled=true;cfg.noise_suppression.level=A::Config::NoiseSuppression::kHigh;
 cfg.gain_controller1.enabled=true;cfg.gain_controller1.mode=A::Config::GainController1::kAdaptiveAnalog;
 use->ApplyConfig(cfg);base->ApplyConfig(cfg);
 Conf mic(48000,1),spk(48000,2);auto t=std::chrono::steady_clock::now();unsigned long count=0;
 for(unsigned j=0;j<135;j++){
  std::array<int16_t,480> m{};std::array<int16_t,960> r{};
  for(unsigned k=0;k<480;k++){double a=6.283185307179586*(j*480+k)/48000.;
   m[k]=int16_t(std::lround(6000*std::sin(400*a)+1400*std::sin(1100*a)));
   r[k*2]=r[k*2+1]=int16_t(std::lround(4000*std::sin(700*a)+60*std::sin(400*a)));}
  if(floats){
   std::array<float,480> f{},l{},rr{};for(int k=0;k<480;k++){f[k]=m[k]/32768.f;l[k]=rr[k]=r[k*2]/32768.f;}
   auto f0=f,l0=l,rr0=rr;float* v[]={f.data()},*v0[]={f0.data()},*w[]={l.data(),rr.data()},*w0[]={l0.data(),rr0.data()};
   require(!use->ProcessReverseStream(w,spk,spk,w)&&!base->ProcessReverseStream(w0,spk,spk,w0)&&l==l0&&rr==rr0,"FLOAT_OWNED_REVERSE");
   use->set_stream_analog_level(212);base->set_stream_analog_level(212);require(!use->set_stream_delay_ms(40)&&!base->set_stream_delay_ms(40),"FLOAT_DELAY");
   require(!use->ProcessStream(v,mic,mic,v)&&!base->ProcessStream(v0,mic,mic,v0)&&f==f0,"FLOAT_REAL_OUTPUT_CHANGED");
  }else{
   auto m0=m;auto r0=r;require(!use->ProcessReverseStream(r.data(),spk,spk,r.data())&&!base->ProcessReverseStream(r0.data(),spk,spk,r0.data())&&r==r0,"S16_OWNED_REVERSE");
   use->set_stream_analog_level(212);base->set_stream_analog_level(212);require(!use->set_stream_delay_ms(40)&&!base->set_stream_delay_ms(40),"S16_DELAY");
   require(!use->ProcessStream(m.data(),mic,mic,m.data())&&!base->ProcessStream(m0.data(),mic,mic,m0.data())&&m==m0,"S16_REAL_OUTPUT_CHANGED");
  }
  count+=480;std::this_thread::sleep_until(t+std::chrono::milliseconds(10*(j+1)));
 }
 if(memory){
  unsigned seen=0,differ=0;for(auto& r:rows)if(r.first&&r.first==r.last){
   require(r.fields[0]>=5998&&r.fields[0]<=6002&&r.n==10&&r.samples==4800&&r.flags==7&&r.analog==212&&r.delay==40,"UNITS_AND_CAUSAL_INPUT");
   require(r.changed==0&&r.fields[6]==0&&r.fields[1]==r.fields[2],"STOCK_MIRROR_NOT_IDENTICAL");
   require(r.fields[3]>0,"NO_LINEAR_RESIDUAL");differ+=r.fields[4]!=r.fields[5];++seen;
  }
  require(seen>=7&&differ>=1,"NO_REAL_FILTER_DISTINCTION");
  std::printf("GPUI_SAME_INPUT_NATIVE_CONTROL %s rows=%u real_samples=%lu shadow_equal=1 no_output_substitution\n",floats?"float":"s16",seen,count);
 }
}
