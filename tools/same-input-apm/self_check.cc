// SPDX-License-Identifier: MIT
#define RH_SHADOW_MEMORY_CHECK 1
#include "rh_fixture_same_input.h"
#include "api/environment/environment_factory.h"
#include <chrono>
#include <barrier>
#include <thread>
namespace {
using namespace rh_same;
void require(bool v,const char* why){if(!v){std::printf("FAIL_SAME_INPUT_%s\n",why);std::exit(2);}}
Inner build(bool memory,const webrtc::Environment& e,std::array<Row,cap>& rows){
 if(!memory)return builder()->Build(e);
 auto p=webrtc::BuiltinAudioProcessingBuilder().Build(e);
 return webrtc::make_ref_counted<Compared>(std::move(p),e,std::make_unique<Meter>(rows));
}
void verify_zero_decay_column(){
 auto env=webrtc::CreateEnvironment();
 for(bool stereo:{false,true}){
  webrtc::BuiltinAudioProcessingBuilder alt_builder;
  webrtc::EchoCanceller3Config ec;
  auto multichannel=webrtc::EchoCanceller3Config::CreateDefaultMultichannelConfig();
  ec.ep_strength.default_len=ec.ep_strength.nearend_len=0.f;
  multichannel.ep_strength.default_len=multichannel.ep_strength.nearend_len=0.f;
  alt_builder.SetEchoCancellerConfig(ec,multichannel);
  auto independent=alt_builder.Build(env);std::array<Row,cap> rows{};auto use=build(true,env,rows);
  auto cfg=use->GetConfig();cfg.echo_canceller.enabled=true;cfg.noise_suppression.enabled=true;
  cfg.noise_suppression.level=A::Config::NoiseSuppression::kHigh;cfg.gain_controller1.enabled=true;
  cfg.gain_controller1.mode=A::Config::GainController1::kAdaptiveAnalog;
  independent->ApplyConfig(cfg);use->ApplyConfig(cfg);
  Conf mic(48000,1),spk(48000,stereo?2:1);double sum=0;unsigned seen=0,different=0;
  auto wave=[](double t,double hz,double a){return a*(.75+.25*std::sin(6.283185307179586*5*t))*std::sin(6.283185307179586*hz*t);};
  for(unsigned j=0;j<2400;j++){
   std::array<int16_t,960> r{},scratch_r{};std::array<int16_t,480> m{},ordinary{},expect{};std::array<float,480> fv{};
   for(unsigned k=0;k<480;k++){
    const double t=double(j*480+k)/48000.;const double near=wave(t,400,8000.);
    m[k]=int16_t(std::lround(near));
    const double c=j<1500?.005682:((j/10)%2?-.001684:.001684);
    r[(stereo?2:1)*k]=int16_t(std::lround(wave(t+.00061,700,2700.)+wave(t+.00147,900,3200.)+2100.*std::sin(6.283185307179586*1300*(t+.00271))+c*wave(t-.027,400,8000.)));
    if(stereo)r[2*k+1]=int16_t(std::lround(wave(t,1120,2200.)+wave(t,1540,1700.)+c*wave(t-.015,400,7000.)));
   }
   require(!independent->ProcessReverseStream(r.data(),spk,spk,scratch_r.data())&&!use->ProcessReverseStream(r.data(),spk,spk,scratch_r.data()),"ORACLE_RENDER");
   independent->set_stream_analog_level(255);use->set_stream_analog_level(255);
   require(!independent->set_stream_delay_ms(60)&&!use->set_stream_delay_ms(60),"ORACLE_DELAY");
   require(!independent->ProcessStream(m.data(),mic,mic,expect.data())&&!use->ProcessStream(m.data(),mic,mic,ordinary.data()),"ORACLE_CAPTURE");
   for(size_t k=0;k<480;k++)fv[k]=expect[k];Values value;sum+=band(fv.data(),480,48000,value);require(value.valid,"ORACLE_BAND");
   if(j%10==9){
    auto&rj=rows[(j/10+1)%cap];const unsigned measured=unsigned(std::lround(std::sqrt(sum/10)));sum=0;
    require(rj.last==j/10+1 && rj.first==rj.last,"ORACLE_INTERVAL");
    require(rj.fields[4]==measured,"ZERO_DECAY_SHADOW_MUST_EQUAL_INDEPENDENT_10FRAME_BAND");
    require(rj.changed==0&&rj.fields[1]==rj.fields[2],"ORACLE_PRIMARY_UNCHANGED");
    different+=rj.fields[4]!=rj.fields[1];++seen;
   }
  }
  require(seen==240&&different>1,"ORACLE_CONTRAST");
  std::printf("GPUI_ZERO_MODEL_DECAY_COLUMN stereo=%d rows=%u real_samples=%u equals_independently_configured_native=1 distinct_from_stock_rows=%u no_output_substitution\n",int(stereo),seen,2400*480,different);
 }
}
void real_concurrent(){
 auto e=webrtc::CreateEnvironment();std::array<Row,cap> rows{};auto use=build(true,e,rows);
 auto cfg=use->GetConfig();cfg.echo_canceller.enabled=true;cfg.noise_suppression.enabled=true;
 cfg.noise_suppression.level=A::Config::NoiseSuppression::kHigh;cfg.gain_controller1.enabled=true;
 cfg.gain_controller1.mode=A::Config::GainController1::kAdaptiveAnalog;use->ApplyConfig(cfg);
 Conf mic(48000,1),spk(48000,2);constexpr unsigned n=415;std::barrier rendezvous(2);auto start=std::chrono::steady_clock::now();
 std::thread render([&]{uint32_t rand=32311;for(unsigned j=0;j<n;j++){
  std::array<int16_t,960> r{};for(unsigned k=0;k<480;k++){
   double a=6.283185307179586*(j*480+k)/48000.;rand=rand*1664525u+1013904223u;
   r[2*k]=int16_t(4600*std::sin(700*a)+110*std::sin(400*a));r[2*k+1]=int16_t(4200*std::sin(1030*a)+2800*(double(rand>>8)/8388608.-1.));}
  rendezvous.arrive_and_wait();require(!use->ProcessReverseStream(r.data(),spk,spk,r.data()),"SIMULTANEOUS_REVERSE");rendezvous.arrive_and_wait();
 }});
 for(unsigned j=0;j<n;j++){
  std::array<int16_t,480> m{};for(unsigned k=0;k<480;k++){double a=6.283185307179586*(j*480+k)/48000.;m[k]=int16_t(6000*std::sin(400*a)+700*std::sin(1030*a));}
  use->set_stream_analog_level(212);require(!use->set_stream_delay_ms(30+(j%17)),"SIMULTANEOUS_DELAY");
  rendezvous.arrive_and_wait();require(!use->ProcessStream(m.data(),mic,mic,m.data()),"SIMULTANEOUS_CAPTURE");rendezvous.arrive_and_wait();
  std::this_thread::sleep_until(start+std::chrono::milliseconds(10*(j+1)));
 }
 render.join();unsigned seen=0;for(auto& r:rows)if(r.first&&r.first==r.last){
  require(r.flags==7&&r.fields[0]>=5995&&r.fields[0]<=6005&&r.analog==212,"SIMULTANEOUS_CONTROL");
  require(!r.changed&&!r.fields[6]&&r.fields[1]==r.fields[2],"SIMULTANEOUS_MODEL_ORDER");++seen;
 }
 require(seen>=32,"SIMULTANEOUS_COMPLETE");std::printf("GPUI_SAME_INPUT_TWO_CALLBACK_THREADS rows=%u real_samples=%u shadow_equal=1 no_output_substitution\n",seen,n*480);
}
}
int main(int argc,char** argv){
 using namespace rh_same;require(argc==3,"TWO_PUBLIC_ARGUMENTS");
 if(std::string(argv[1])=="memory"&&std::string(argv[2])=="zero-decay"){verify_zero_decay_column();return 0;}
 if(std::string(argv[1])=="memory"&&std::string(argv[2])=="two-threads"){real_concurrent();return 0;}
 bool memory=std::string(argv[1])=="memory";const std::string mode(argv[2]);
 bool stereo=mode=="stereo-float"||mode=="stereo-s16",floats=mode=="float"||mode=="stereo-float";
 require((memory||std::string(argv[1])=="gated")&&(floats||mode=="s16"||mode=="stereo-s16"),"PUBLIC_MODES");
 auto e=webrtc::CreateEnvironment();std::array<Row,cap> rows{};auto use=build(memory,e,rows),base=webrtc::BuiltinAudioProcessingBuilder().Build(e);
 require(use&&base,"FACTORIES");
 auto cfg=base->GetConfig();cfg.echo_canceller.enabled=true;cfg.noise_suppression.enabled=true;cfg.noise_suppression.level=A::Config::NoiseSuppression::kHigh;
 cfg.gain_controller1.enabled=true;cfg.gain_controller1.mode=A::Config::GainController1::kAdaptiveAnalog;
 use->ApplyConfig(cfg);base->ApplyConfig(cfg);
 Conf mic(48000,1),spk(48000,2);auto t=std::chrono::steady_clock::now();unsigned long count=0;
 std::array<std::array<int16_t,960>,6> history{};uint32_t rand=918231;
 for(unsigned j=0;j<(stereo?525u:135u);j++){
  std::array<int16_t,480> m{};std::array<int16_t,960> r{};
  for(unsigned k=0;k<480;k++){double a=6.283185307179586*(j*480+k)/48000.;
   m[k]=int16_t(std::lround(6000*std::sin(400*a)+1400*std::sin(1100*a)));
   r[k*2]=r[k*2+1]=int16_t(std::lround(4000*std::sin(700*a)+60*std::sin(400*a)));
   if(stereo){
    rand=rand*1664525u+1013904223u;double l=(double(rand>>8)/8388608.-1.);
    rand=rand*1664525u+1013904223u;double h=(double(rand>>8)/8388608.-1.);
    r[k*2]=int16_t(std::lround(l*3200+3800*std::sin(700*a)+80*std::sin(400*a)));
    r[k*2+1]=int16_t(std::lround(h*3200+3700*std::sin(940*a)+2100*std::sin(1500*a)));
    m[k]=int16_t(m[k]+std::lround(.19*history[j%6][k*2]+.32*history[j%6][k*2+1]));
   }
  }
  history[j%6]=r;
  if(floats){
   std::array<float,480> f{},l{},rr{};for(int k=0;k<480;k++){f[k]=m[k]/32768.f;l[k]=r[k*2]/32768.f;rr[k]=r[k*2+1]/32768.f;}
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
   require((stereo?(r.fields[0]>=5700&&r.fields[0]<=6300):(r.fields[0]>=5998&&r.fields[0]<=6002))&&r.n==10&&r.samples==4800&&r.flags==7&&r.analog==212&&r.delay==40,"UNITS_AND_CAUSAL_INPUT");
   require(r.changed==0&&r.fields[6]==0&&r.fields[1]==r.fields[2],"STOCK_MIRROR_NOT_IDENTICAL");
   require(r.fields[3]>0,"NO_LINEAR_RESIDUAL");differ+=r.fields[4]!=r.fields[5];++seen;
  }
  require(seen>=(stereo?41u:7u)&&differ>=1,"NO_REAL_FILTER_DISTINCTION");
  std::printf("GPUI_SAME_INPUT_NATIVE_CONTROL %s rows=%u real_samples=%lu shadow_equal=1 no_output_substitution\n",mode.c_str(),seen,count);
 }
}
