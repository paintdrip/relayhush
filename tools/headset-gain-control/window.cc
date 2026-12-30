// SPDX-License-Identifier: MIT
#include "meter.h"
#include "api/audio/builtin_audio_processing_builder.h"
#include "api/audio/audio_processing.h"
#include "api/environment/environment_factory.h"
#include <cstdio>
#include <cstdlib>

namespace {
using A=webrtc::AudioProcessing;
using Frame=std::array<int16_t,480>;
constexpr double pi=measure::pi;
void require(bool ok,const char* why){if(!ok){std::printf("FAIL_APM_WINDOW_CONTROL_%s\n",why);std::exit(2);}}
double tone(double hz,double t,double amp){return amp*(.75+.25*std::sin(2*pi*5*t))*std::sin(2*pi*hz*t);}
void meter_controls(){
  for(unsigned own:{400u,700u})for(bool foreign:{false,true}){
    measure::Meter m(own);std::vector<double> rows;
    for(unsigned step=0;step<100;step++){
      Frame f{};for(unsigned i=0;i<480;i++){
        double t=(step*480+i)/48000.;f[i]=int16_t(tone(foreign?(own==400?700:400):own,t,.75*8000));
      }
      double result=0;if(m.block(f,result))rows.push_back(result);
    }
    require(rows.size()==10,"METER_WINDOW_COUNT");double med=measure::median(rows);
    require(foreign?med<20:(med>4495&&med<4505),"METER_KNOWN_SOURCE");
  }
}
// These two reference controls have exactly equal magnitudes per 100-ms slice;
// sign changes only the relation of one window to the next.
void phase_controls() {
  for(unsigned hz:{400u,700u}){
    measure::Meter a(hz),b(hz);double dot0=0,dot1=0,base=0,mean_phase=0;unsigned periods=0;
    for(int k=0;k<100;k++){
      Frame p{},q{};int sign=k/10%2?-1:1;
      for(unsigned i=0;i<480;i++){
        double t=double(k*480+i)/48000.;p[i]=int16_t(tone(hz,t-.027,96.));q[i]=int16_t(sign*p[i]);
        dot0+=double(p[i])*p[i];dot1+=double(p[i])*q[i];base+=double(q[i])*q[i];
      }
      double x=0,y=0;bool aa=a.block(p,x),bb=b.block(q,y);require(aa==bb&&(!aa||std::abs(x-y)<1.e-6),"PHASE_SAME_TEN_MAGNITUDES");
      if(aa){require(dot0>0&&std::abs(dot0-base)<.001*base,"PHASE_ENERGY");mean_phase+=dot1/std::sqrt(dot0*base);++periods;dot0=dot1=base=0;}
    }
    require(periods==10&&std::abs(mean_phase/periods)<.01,"PHASE_RELATION_CONTROL");
  }
}
struct Run {
  int members;unsigned hz;int adaptive;bool drop_reverse;int reference;int analog=255;unsigned frame=0;double baseline=0;
  webrtc::StreamConfig format{48000,1};
  webrtc::scoped_refptr<A> p;A::Config cfg;measure::Meter capture,external;
  Run(const webrtc::Environment& e,int group,unsigned f,int agc,int ref,bool drop)
   :members(group),hz(f),adaptive(agc),drop_reverse(drop),reference(ref),
    p(webrtc::BuiltinAudioProcessingBuilder().Build(e)),capture(f),external(f){
    require(bool(p),"BUILD");cfg=p->GetConfig();cfg.echo_canceller.enabled=false;cfg.noise_suppression.enabled=true;
    cfg.noise_suppression.level=A::Config::NoiseSuppression::kHigh;cfg.gain_controller1.enabled=agc!=0;
    cfg.gain_controller1.mode=agc==2?A::Config::GainController1::kFixedDigital:A::Config::GainController1::kAdaptiveAnalog;apply();
  }
  void apply(){
    p->ApplyConfig(cfg);auto c=p->GetConfig();
    require(!c.echo_canceller.enabled&&c.noise_suppression.enabled&&c.noise_suppression.level==cfg.noise_suppression.level&&c.gain_controller1.enabled==(adaptive!=0)&&c.gain_controller1.mode==cfg.gain_controller1.mode,"CONFIG");
  }
  void segment(const char* label,int blocks,bool mic,bool remote,bool hear,int c_level,bool measure=false) {
    std::vector<double> outbands,srcbands;Frame near{},far{},out{},reverse{};
    const auto other=hz==400?700:400;
    const bool render=hear&&(remote||members==3||reference!=0);
    for(int step=0;step<blocks;step++,frame++){
      for(unsigned i=0;i<480;i++){
        const double t=double(frame*480+i)/48000.;
        near[i]=int16_t(tone(hz,t,8000));
        auto f=(remote?tone(other,t+.00061,3710):0.);
        if(members==3){f+=tone(900,t+.00147,7380*c_level/100.);f+=5000*c_level/100.*std::sin(2*pi*1300*(t+.00271));}
        if(reference&&mic){
          const double amplitude=(reference==1?.00083:.012)*8000.;
          const double sign=reference==3&&((frame/10)%2)?-1.:1.;
          f+=sign*tone(hz,t-.027,amplitude);
        }
        far[i]=hear?int16_t(f):0;
      }
      if(hear&&(!drop_reverse||render))require(p->ProcessReverseStream(far.data(),format,format,reverse.data())==0,"REVERSE");
      if(!mic)continue; // actual stopped device: never pass zero near frames
      p->set_stream_analog_level(analog);require(p->set_stream_delay_ms(60)==0,"DELAY");
      require(p->ProcessStream(near.data(),format,format,out.data())==0,"CAPTURE");
      if(measure&&step>=blocks-100){
        double v=0;if(capture.block(out,v))outbands.push_back(v);
        if(external.block(near,v))srcbands.push_back(v);
      }
    }
    if(!measure)return;
    require(outbands.size()==10&&srcbands.size()==10&&std::abs(measure::median(srcbands)-5999.)<3.,"EXACT_TEN_SOURCE_BANDS");
    if(!baseline){baseline=measure::median(outbands);require(baseline>=40,"NO_PUBLISHER_BASELINE");}
    double lo=*std::min_element(outbands.begin(),outbands.end())/baseline,mid=measure::median(outbands)/baseline,hi=*std::max_element(outbands.begin(),outbands.end())/baseline;
    auto outside=std::count_if(outbands.begin(),outbands.end(),[&](double v){return v/baseline<.65||v/baseline>1.45;});
    std::printf("APM_WINDOWS members=%d near=%u adaptive=%d reference=%d reverse_when_empty=%d stage=%s baseline=%.0f ratio=%.3f/%.3f/%.3f outside_065_145=%ld\n",members,hz,adaptive,reference,!drop_reverse,label,baseline,lo,mid,hi,(long)outside);
  }
  void go(){
    segment("baseline",1000,true,true,true,100,true);
    segment("remote_unpublishes",250,true,false,true,100,true);
    segment("remote_stays_quiet",450,true,false,true,100,true);
    segment("remote_returns",250,true,true,true,100,true);
    segment("own_stop",300,false,false,false,40);segment("listen_no_mic",300,false,true,true,40);
    apply();segment("own_explicit_resume",100,true,true,true,40,true);segment("own_resume_second",100,true,true,true,40,true);
    segment("own_later",650,true,true,true,40,true);
    segment("other_mic_while_mixed",250,true,false,true,40,true);
  }
};
}
int main(){
  meter_controls();phase_controls();auto env=webrtc::CreateEnvironment();
  for(int n:{2,3})for(unsigned f:{400u,700u})for(int agc:{0,1,2})for(int ref:{0,1,2,3}){
    for(bool drop:{false,true}){if(drop&&(n==3||ref))continue;Run(env,n,f,agc,ref,drop).go();}
  }
  std::puts("HEADSET_GAIN_WINDOW_CONTROL_COMPLETE no_device_no_release");
}
