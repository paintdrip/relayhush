// SPDX-License-Identifier: MIT
// Device-free calibration with invented signals. Emits no PCM and never creates a dump.
#include "capture_epoch.h"
#include "api/environment/environment_factory.h"
#include <algorithm>
#include <array>
#include <cstdlib>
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

struct Native {
  std::shared_ptr<rh_epoch::State> state;
  Ptr p;
  explicit Native(const webrtc::Environment& env,bool trial):state(std::make_shared<rh_epoch::State>(trial)),p(rh_epoch::Builder(state).Build(env)){}
  bool config(){
    A::Config cfg;cfg.echo_canceller.enabled=true;cfg.noise_suppression.enabled=true;
    cfg.noise_suppression.level=A::Config::NoiseSuppression::kHigh;
    cfg.gain_controller1.enabled=false;cfg.gain_controller2.enabled=false;cfg.high_pass_filter.enabled=false;
    p->ApplyConfig(cfg);
    const auto c=p->GetConfig();return c.echo_canceller.enabled&&c.noise_suppression.enabled&&
      c.noise_suppression.level==cfg.noise_suppression.level&&!c.gain_controller1.enabled&&!c.gain_controller2.enabled;
  }
};
struct Receipt{double early,late;};
class Session{
public:
 Session(const webrtc::Environment& env,bool trial,int offset):native(env,trial),p(native.p),t0(offset*0.00037){
   if(!p||!native.config()||!native.state->before_start())std::exit(2);native.state->rule.confirmed(true);
 }
 Receipt segment(int frames,bool microphone,bool render,bool b_voice,bool c_full,bool zeros){
   std::vector<double> levels;Frame f{},n{},out{},reverse{};
   for(int block=0;block<frames;++block,++elapsed){
    for(int i=0;i<480;++i){
      double t=(elapsed*480+i)/48000.0+t0;
      auto src=[&](double hz,double amplitude,double shift){
        auto x=t+shift;return amplitude*(.75+.25*std::sin(2*pi*5*x))*std::sin(2*pi*hz*x);
      };
      n[i]=microphone?int16_t(src(400,8000.,0)):0;
      auto b=b_voice?src(700,3710.,.00061):0.;
      // Independent virtual sources: no render signal is mixed into the near microphone.
      auto c=src(900,c_full?7380.:2952.,.00147);
      auto stream=(c_full?5000.:1750.)*std::sin(2*pi*1300*(t+.00271));
      f[i]=render?int16_t(b+c+stream):0;
    }
    out=n;reverse=f;
    if((render||zeros)&&p->ProcessReverseStream(reverse.data(),format,format,reverse.data()))std::exit(3);
    if((microphone||zeros)&&(p->set_stream_delay_ms(60)||p->ProcessStream(out.data(),format,format,out.data())))std::exit(4);
    if(microphone){Energy e;e.add(n,out);levels.push_back(e.gain());}
   }
   if(!microphone)return {0.,0.};
   auto mid=[&](int from,int to){std::vector<double> sub(levels.begin()+from,levels.begin()+to);std::sort(sub.begin(),sub.end());return sub[sub.size()/2];};
   return {mid(25,225),mid(frames-200,frames)};
 }
 void stop(){native.state->rule.confirmed(false);}
 void reopen(){if(!native.state->before_start()||!native.config())std::exit(5);native.state->rule.confirmed(true);}
private:Native native;Ptr p;double t0;webrtc::StreamConfig format{48000,1};int elapsed=0;
};
bool trial(const webrtc::Environment& env,bool reset,bool zeros,int offset){
 Session s(env,reset,offset);s.segment(1500,true,true,true,true,zeros);
 auto base=s.segment(1000,true,true,true,false,zeros).late;
 double min_local=10,max_local=0,min_remote=10,max_remote=0;
 for(int k=0;k<3;++k){
  s.stop();s.segment(350,false,false,false,false,zeros);s.segment(350,false,true,true,false,zeros);
  s.reopen();auto a=s.segment(850,true,true,true,false,zeros);
  min_local=std::min(min_local,std::min(a.early,a.late)/base);max_local=std::max(max_local,std::max(a.early,a.late)/base);
  auto b=s.segment(550,true,true,false,false,zeros);auto c=s.segment(850,true,true,true,false,zeros);
  for(double v:{b.early,b.late,c.early,c.late}){min_remote=std::min(min_remote,v/base);max_remote=std::max(max_remote,v/base);}
 }
 std::printf("UPSTREAM_REOPEN_NUMERIC trial=%d zeros=%d phase=%d base=%.3f near_min=%.3f near_max=%.3f far_min=%.3f far_max=%.3f\n",reset,zeros,offset,base,min_local,max_local,min_remote,max_remote);
 if(!reset&&zeros)return max_local>2.;
 return min_local>=.85&&max_local<=1.35&&min_remote>=.80&&max_remote<=1.35;
}
bool echo_resume(const webrtc::Environment& env,bool reset,bool shifted,bool zeros){
 Native native(env,reset);auto p=native.p;if(!p||!native.config()||!native.state->before_start())std::exit(2);native.state->rule.confirmed(true);
 webrtc::StreamConfig format(48000,1);std::array<Frame,14> delayed{};uint32_t rand=0x5d1f6b89u;
 double state=0;Frame far{},near{},out{},reverse{};int elapsed=0;
 Energy mature{},early{},quarter{},second{},late{};
 auto run=[&](int count,bool mic,bool listen,int delay,bool check){
  for(int b=0;b<count;++b,++elapsed){
   Frame back=delayed[(elapsed+delayed.size()-delay)%delayed.size()];
   for(size_t i=0;i<far.size();++i){
     auto t=double(elapsed*480+i)/48000.;state=.72*state+.28*white(rand);
     far[i]=listen?int16_t((6500.+cbrt(std::abs(std::sin(2*pi*2.7*t)))*5000.)*state):0;
     near[i]=mic?int16_t(.46*back[i]):0;
   }
   delayed[elapsed%delayed.size()]=far;reverse=far;out=near;
   if((listen||zeros)&&p->ProcessReverseStream(reverse.data(),format,format,reverse.data()))std::exit(3);
   if((mic||zeros)&&(p->set_stream_delay_ms(10*delay)||p->ProcessStream(out.data(),format,format,out.data())))std::exit(4);
   if(mic&&check){
     if(b<25)early.add(near,out);
     else if(b<75)quarter.add(near,out);
     else if(b<200)second.add(near,out);
     if(b>=500)late.add(near,out);
   }else if(mic&&b>=count-200)mature.add(near,out);
  }
 };
 run(1200,true,true,6,false);native.state->rule.confirmed(false);run(300,false,false,6,false);run(400,false,true,6,false);
 if(!native.state->before_start()||!native.config())std::exit(5);native.state->rule.confirmed(true);
 run(700,true,true,shifted?9:6,true);
 std::printf("UPSTREAM_REOPEN_ECHO trial=%d changed=%d zeros=%d first_250ms=%.5f next_500ms=%.5f next_1250ms=%.5f settled=%.5f\n",reset,shifted,zeros,early.gain(),quarter.gain(),second.gain(),late.gain());
 // On genuinely paused hardware, leave its well-trained echo path untouched.
 return mature.gain()<.01&&late.gain()<.01&&(!reset||(early.gain()<(zeros?.12:.005)&&quarter.gain()<.1&&second.gain()<.1));
}
}
int main(){
 auto env=webrtc::CreateEnvironment();bool ok=true;
 for(bool zero:{false,true})for(int off:{0,3})for(bool reset:{false,true})ok=trial(env,reset,zero,off)&&ok;
 for(bool zero:{false,true})for(bool shift:{false,true})for(bool reset:{false,true})ok=echo_resume(env,reset,shift,zero)&&ok;
 if(!ok)return error("REOPEN_CONFIGURATION_OR_NUMERIC_GUARD");
 std::puts("SDK_REOPEN_POSITIVE_AND_NEGATIVE_CONTROLS_PASS");return 0;
}
