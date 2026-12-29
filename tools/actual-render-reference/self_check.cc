// SPDX-License-Identifier: MIT
// No device: ordinary native ProcessStream of artificial fixed 400/700 Hz frames.
#define RH_REFERENCE_MEMORY_SELF_CHECK 1
#include "rh_fixture_render_reference.h"
#include "api/environment/environment_factory.h"
#include <chrono>
#include <thread>
namespace {
using A=webrtc::AudioProcessing;
void verify(bool ok,const char* why){if(!ok){std::printf("FAIL_RENDER_REFERENCE_CONTROL_%s\n",why);std::exit(2);}}
double mag(const rh_reference::Row& r,int idx){return std::hypot(double(r.values[idx]),double(r.values[idx+1]));}
void numbers(const std::array<rh_reference::Row,2*rh_reference::N>& a,bool alternate){
  int checked=0;double phase=0;
  for(unsigned i=4;i<=13;i++){
    auto& x=a[i];auto& r=a[rh_reference::N+i];
    verify(x.first==i&&r.first==i&&x.last==i&&r.last==i&&x.flags==7&&r.flags==7&&x.rate==48000&&r.rate==48000,"DOC_CALLBACK_OR_UNITS");
    if(std::abs(mag(r,0)-72)>=2)std::printf("GPUI_CONTROL_BAD_AMPLITUDE sequence=%u own=%.1f other=%.1f\n",i,mag(r,0),mag(r,2));
    verify(std::abs(mag(x,0)-6000)<2&&std::abs(mag(r,0)-72)<2&&std::abs(mag(r,2)-4000)<2,"API_BAND_UNITS");
    verify(x.ch==1&&r.ch==1&&x.n==10&&r.n==10&&mag(x,2)<2,"CHANNELS_AND_BANDS");
    phase+=(double(x.values[0])*r.values[0]+double(x.values[1])*r.values[1])/(mag(x,0)*mag(r,0));++checked;
  }
  verify(checked==10&&(alternate?std::abs(phase)<.02:phase>9.98),"EQUAL_AMPLITUDE_DIFFERENT_PHASE");
  std::printf("GPUI_REFERENCE_STANDALONE n=10 input=6000 reverse_own=72 reverse_other=4000 alternating=%d phase_ppm=%d\n",alternate,int(std::round(std::abs(phase)*100000)));
}
}
int main(int argc,char** argv){
  verify(argc==3,"TWO_PUBLIC_ARGS");const bool memory=std::string(argv[1])=="memory";const bool alt=std::string(argv[2])=="alternate";
  verify((memory||std::string(argv[1])=="gated")&&(alt||std::string(argv[2])=="coherent"),"KNOWN_MODES");
  auto env=webrtc::CreateEnvironment();std::array<rh_reference::Row,2*rh_reference::N> rows{};
  auto a=memory?webrtc::BuiltinAudioProcessingBuilder().Build(env):rh_reference::builder()->Build(env);verify(bool(a),"CREATE");
  if(memory)a->AttachAecDump(std::make_unique<rh_reference::Counts>(rows));
  auto cfg=a->GetConfig();cfg.echo_canceller.enabled=true;cfg.noise_suppression.enabled=true;
  cfg.noise_suppression.level=A::Config::NoiseSuppression::kHigh;cfg.gain_controller1.enabled=true;
  cfg.gain_controller1.mode=A::Config::GainController1::kAdaptiveAnalog;a->ApplyConfig(cfg);
  webrtc::StreamConfig format(48000,1);std::array<int16_t,480> near{},far{},output{};
  // The actual SDK only reports the final config after processing its first frame.
  // Stabilize both tracks, then use a genuine quiet gap to start both 100-ms groups afresh.
  verify(a->ProcessReverseStream(far.data(),format,format,output.data())==0,"INITIAL_REVERSE");
  a->set_stream_analog_level(255);verify(a->set_stream_delay_ms(40)==0,"INITIAL_DELAY");
  verify(a->ProcessStream(near.data(),format,format,output.data())==0,"INITIAL_CAPTURE");
  std::this_thread::sleep_for(std::chrono::milliseconds(100));
  auto t=std::chrono::steady_clock::now();
  for(unsigned j=0;j<145;j++){
    const int sign=alt&&(j/10)%2?-1:1;
    for(unsigned k=0;k<480;k++){
      double angle=6.283185307179586*(j*480+k)/48000.;near[k]=int16_t(std::lround(6000*std::sin(400*angle)));
      far[k]=int16_t(std::lround(sign*72*std::sin(400*angle)+4000*std::sin(700*angle)));
    }
    verify(a->ProcessReverseStream(far.data(),format,format,output.data())==0,"NATIVE_REVERSE");
    a->set_stream_analog_level(255);verify(a->set_stream_delay_ms(40)==0,"DELAY");
    verify(a->ProcessStream(near.data(),format,format,output.data())==0,"NATIVE_CAPTURE");
    std::this_thread::sleep_until(t+std::chrono::milliseconds(10*(j+1)));
  }
  a->DetachAecDump();if(memory)numbers(rows,alt);
  return 0;
}
