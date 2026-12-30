// Fixed synthetic input only; no file, stream, microphone, recording or networking code.
#include "api/audio/builtin_audio_processing_builder.h"
#include "api/environment/environment_factory.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <vector>
namespace {
constexpr double tau=6.283185307179586;
using F=std::array<int16_t,480>;using A=webrtc::AudioProcessing;
double tone(unsigned hz,double t,double amp){return amp*(.75+.25*std::sin(tau*5*t))*std::sin(tau*hz*t);}
int16_t sample(double x){return int16_t(std::clamp(std::lround(x),-32768L,32767L));}
struct Band {
 int n=0;double re=0,im=0;
 void frame(const F& y,std::vector<double>& v){
  for(unsigned j=0;j<480;j++){const double t=(n*480+j)/48000.;re+=y[j]*std::cos(tau*400*t);im+=y[j]*std::sin(tau*400*t);}
  if(++n==10){v.push_back(std::hypot(re,im)*2./4800);re=im=0;n=0;}
 }
};
double med(std::vector<double> v){std::sort(v.begin(),v.end());return (v[(v.size()-1)/2]+v[v.size()/2])*.5;}
}
extern "C" __attribute__((visibility("default"))) int synthetic_case(int shape,int policy,int strength,const int16_t* speech,int n,const int16_t* far_speech,int far_n,int16_t* original,int16_t* result,int capacity,double* ratios){
 if(shape<0||shape>8||policy<0||policy>4||(strength!=100&&strength!=25)||!speech||!far_speech||far_n<48000||far_n>235200||!original||!result||!ratios||n<48000||n>235200||capacity!=480*((int(2.5*48000)+n+479)/480))return -1;
 auto env=webrtc::CreateEnvironment();
 webrtc::BuiltinAudioProcessingBuilder builder;
 if(policy>=3) {
  webrtc::EchoCanceller3Config ec;
  if(policy==3)ec.echo_audibility.use_stationarity_properties=true;
  if(policy==4)ec.suppressor.dominant_nearend_detection.use_unbounded_echo_spectrum=false;
  if(!webrtc::EchoCanceller3Config::Validate(&ec))return -7;
  builder.SetEchoCancellerConfig(ec,std::nullopt);
 }
 auto p=builder.Build(env);if(!p)return -2;
 auto cfg=p->GetConfig();cfg.echo_canceller.enabled=policy!=2;cfg.noise_suppression.enabled=policy!=1;
 cfg.noise_suppression.level=A::Config::NoiseSuppression::kHigh;cfg.gain_controller1.enabled=true;cfg.gain_controller1.mode=A::Config::GainController1::kAdaptiveAnalog;p->ApplyConfig(cfg);
 const auto actual=p->GetConfig();if(actual.echo_canceller.enabled!=(policy!=2)||actual.noise_suppression.enabled!=(policy!=1)||!actual.gain_controller1.enabled)return -3;
 webrtc::StreamConfig format(48000,1);F in{},out{},far{},scratch{};std::array<F,6> delay{};
 uint32_t rand=0x5D1F6B89u;double filtered=0;Band old,now;std::vector<double> baseline,justbefore;double e_in=0,e_out=0,early_in=0,early_out=0;
 constexpr int at=2300;const int duration=capacity/480;
 for(int k=0;k<at+duration;k++){
  for(int j=0;j<480;j++){
   const double t=double(k*480+j)/48000.;const int ix=(k-at)*480+j-60000;
   const double word=(ix>=0&&ix<n)?speech[ix]*double(strength)/100.:0.;
   if(shape==4||shape>=5){
    rand=1664525u*rand+1013904223u;filtered=.78*filtered+.22*(double(rand>>8)/8388608.-1.);
    const double fword=ix>=0&&ix<far_n?far_speech[ix]:0.;
    const double delayed=delay[k%6][j];
    if(shape==4){far[j]=sample(7000*filtered+word);in[j]=sample(.35*delayed);}
    if(shape==5){far[j]=sample(900*filtered+fword);in[j]=sample(word+.35*delayed);}
    if(shape==6){far[j]=0;in[j]=sample(word+1300*filtered);}
    if(shape==7){far[j]=sample(6500*filtered+fword);in[j]=sample(.35*delayed);}
    if(shape==8){far[j]=sample(6500*filtered+fword);in[j]=sample(6300*std::tanh(.7*delayed/6300));}
    delay[k%6][j]=far[j];continue;
   }
   in[j]=sample((shape?tone(400,t,8000):0)+word);
   double r=0;
   if(shape){
    r=tone(700,t+.00061,2700)+tone(900,t+.00147,3200)+2100*std::sin(tau*1300*(t+.00271));
    double s=0;if(shape==2)s=(k<1500?.005682:(((k/10)%2)?-.001684:.001684));if(shape==3)s=.012;
    r+=s*tone(400,t-.027,8000); // carrier only, never the invented near speech
   }
   far[j]=sample(r);
  }
  if(p->ProcessReverseStream(far.data(),format,format,scratch.data()))return -4;
  if(shape==7&&k>=at-150&&k<at)continue; // actual missing forward callbacks, not synthetic silence
  p->set_stream_analog_level(255);if(p->set_stream_delay_ms(60)||p->ProcessStream(in.data(),format,format,out.data()))return -5;
  if(k>=1400&&k<1500)old.frame(out,baseline);
  if((shape==7?(k>=at-250&&k<at-150):(k>=at-100&&k<at)))now.frame(out,justbefore);
  if(k>=at){const int offset=(k-at)*480;
   for(int j=0;j<480;j++){original[offset+j]=in[j];result[offset+j]=out[j];e_in+=double(in[j])*in[j];e_out+=double(out[j])*out[j];if(k<at+25){early_in+=double(in[j])*in[j];early_out+=double(out[j])*out[j];}}
  }
 }
 if(baseline.size()!=10||justbefore.size()!=10||e_in<=0)return -6;
 ratios[0]=med(baseline);ratios[1]=med(justbefore);ratios[2]=std::sqrt(e_out/e_in);ratios[3]=early_in>0?std::sqrt(early_out/early_in):-1.;return 0;
}
