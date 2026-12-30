// SPDX-License-Identifier: MIT
// A-only irreversible synthetic path guard. Never inserted in a member or release build.
#pragma once
#include "rh_fixture_post_apm.h"
#include "api/audio/audio_processing_statistics.h"
#include "api/make_ref_counted.h"
#include "modules/audio_processing/include/aec_dump.h"
#include <atomic>
#include <mutex>
namespace rh_same {
using A=webrtc::AudioProcessing;
using Inner=webrtc::scoped_refptr<A>;
using Conf=webrtc::StreamConfig;
constexpr unsigned cap=512;
struct Row {uint32_t first,rate;uint64_t ms;uint32_t flags,n,samples,changed,fields[9],analog,delay,last;};
static_assert(sizeof(Row)==80);
struct Values {double tone[6]{},err=0,actual=0,stock=0;uint32_t cnt=0,changed=0;bool valid=true;};
inline bool supported(const Conf& f){return (f.num_channels()==1||f.num_channels()==2)&&(f.sample_rate_hz()==8000||f.sample_rate_hz()==16000||f.sample_rate_hz()==32000||f.sample_rate_hz()==48000)&&f.num_frames()==size_t(f.sample_rate_hz()/100);}
inline double band(const float* v,size_t n,int rate,Values& s){rh_diag::Metrics m{};if(!rh_diag::band(v,n,rate,400,m)){s.valid=false;return 0;}return m.squared_tone;}
class Meter {
 Row* rows_=nullptr;bool mapped_=false;unsigned seq_=0,n_=0;int rate_=-1;uint64_t prev_=0;Values sum_{};
 void clear(){n_=0;rate_=-1;sum_={};}
 public:
 Meter(){
  if(rh_diag::scope()!=400)return;
  for(unsigned i=0;i<4;i++){const auto f="zero-decay-apm-"+std::to_string(i)+".counts";
   int fd=open(f.c_str(),O_RDWR|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
   if(fd<0){if(errno==EEXIST)continue;return;}
   if(!ftruncate(fd,cap*sizeof(Row))){void* mem=mmap(nullptr,cap*sizeof(Row),PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);if(mem!=MAP_FAILED){rows_=static_cast<Row*>(mem);mapped_=true;}}
   close(fd);break;
  }
 }
#ifdef RH_SHADOW_MEMORY_CHECK
 explicit Meter(std::array<Row,cap>& owned):rows_(owned.data()){}
#endif
 ~Meter(){if(mapped_)munmap(rows_,cap*sizeof(Row));}
 bool ready()const{return rows_!=nullptr;}
 void append(const Values& v,int rate,unsigned flags,unsigned analog,unsigned delay){
  timespec t{};if(!rows_||!v.valid||v.cnt!=unsigned(rate)/100||flags!=7||clock_gettime(CLOCK_MONOTONIC,&t)){clear();prev_=0;return;}
  auto now=uint64_t(t.tv_sec)*1000+uint64_t(t.tv_nsec)/1000000;if(rate!=rate_||(prev_&&(now<prev_||now-prev_>55)))clear();prev_=now;rate_=rate;
  for(int k=0;k<6;k++)sum_.tone[k]+=v.tone[k];sum_.err+=v.err;sum_.actual+=v.actual;sum_.stock+=v.stock;sum_.cnt+=v.cnt;sum_.changed+=v.changed;
  if(++n_!=10)return;
  auto rounded=[](double v){return uint32_t(std::clamp(std::round(std::sqrt(v)),0.,92000.));};
  unsigned s=++seq_;auto& r=rows_[s%cap];__atomic_store_n(&r.last,0u,__ATOMIC_RELEASE);r.first=s;r.rate=rate;r.ms=now;r.flags=flags;r.n=n_;r.samples=sum_.cnt;r.changed=sum_.changed;
  for(int k=0;k<6;k++)r.fields[k]=rounded(sum_.tone[k]/10.);
  r.fields[6]=rounded(sum_.err/sum_.cnt);r.fields[7]=rounded(sum_.actual/sum_.cnt);r.fields[8]=rounded(sum_.stock/sum_.cnt);
  r.analog=analog;r.delay=delay;__atomic_store_n(&r.last,s,__ATOMIC_RELEASE);clear();
 }
};
class Compared : public A {
 Inner real_;std::array<Inner,3> mirror_;std::unique_ptr<Meter> meter_;
 std::atomic<bool> healthy_{true};std::atomic<int> flags_{0},analog_{256},delay_{501};
 // Only constructed on the opt-in A fixture. All four models must observe the
 // same order, not just the same samples. There is no wrapper on ordinary B.
 std::mutex ordered_,shadow_;
 template<class F> void sync(F&& f){std::lock_guard<std::mutex> l(shadow_);for(auto& p:mirror_)f(p);}
 void configure(const Config& cfg){
  std::lock_guard<std::mutex> l(shadow_);
  for(unsigned j=0;j<3;j++){auto c=cfg; // All three keep the actual software NS and gain settings.
   if(j==2)c.echo_canceller.enabled=false;
   c.echo_canceller.export_linear_aec_output=j==0&&cfg.echo_canceller.enabled;
   mirror_[j]->ApplyConfig(c);
  }
  flags_=(cfg.echo_canceller.enabled?1:0)|(cfg.noise_suppression.enabled?2:0)|(cfg.gain_controller1.enabled?4:0);
 }
 static Inner plain(const webrtc::Environment& e,unsigned variant){
  webrtc::BuiltinAudioProcessingBuilder b;
  if(variant>2)return nullptr;
  if(variant<2){
   webrtc::EchoCanceller3Config ec;
   auto multi=webrtc::EchoCanceller3Config::CreateDefaultMultichannelConfig();
   if(variant==0)ec.filter.export_linear_aec_output=multi.filter.export_linear_aec_output=true;
   else{
    // Bounded synthetic shadow only. Keep both native AEC configurations;
    // zero both model decays, not the linear canceller, NS, or adaptive gain.
    ec.ep_strength.default_len=ec.ep_strength.nearend_len=0.f;
    multi.ep_strength.default_len=multi.ep_strength.nearend_len=0.f;
   }
   if(!webrtc::EchoCanceller3Config::Validate(&ec)||!webrtc::EchoCanceller3Config::Validate(&multi))return nullptr;
   b.SetEchoCancellerConfig(ec,multi);
  }
  return b.Build(e);
 }
 template<class In,class Out,class Alternate,class Primary> int forward(const Conf& i,const Conf& o,In&& input,Out&& output,Alternate&& alternate,Primary&& primary){
   if(!healthy_||!meter_->ready()||!supported(i)||!supported(o)||i.num_channels()!=1||o.num_channels()!=1||i.sample_rate_hz()!=o.sample_rate_hz()){
    healthy_=false;return primary();
   }
   Values v;std::array<float,480> unit{},stock{};
   auto n=i.num_frames();for(size_t k=0;k<n;k++)unit[k]=input(k);
   v.tone[0]=band(unit.data(),n,i.sample_rate_hz(),v);
   {
    std::lock_guard<std::mutex> l(shadow_);
    for(int j=0;j<3;j++){
     if(alternate(mirror_[j],unit)){healthy_=false;break;}
     v.tone[j==0?2:j==1?4:5]=band(unit.data(),n,o.sample_rate_hz(),v);
     if(j==0){stock=unit;if(flags_.load()==7){
       std::array<std::array<float,160>,1> li{};
       if(!mirror_[0]->GetLinearAecOutput(li)){healthy_=false;break;}
       for(float& x:li[0])x*=32768.f;v.tone[3]=band(li[0].data(),160,16000,v);
     }}
    }
   }
   int rc=primary();if(rc||!healthy_)return rc;
   for(size_t k=0;k<n;k++){auto b=stock[k];auto a=output(k);unit[k]=a;
    v.err+=(a-b)*double(a-b);v.actual+=a*double(a);v.stock+=b*double(b);v.changed+=a!=b;
   }
   v.cnt=unsigned(n);v.tone[1]=band(unit.data(),n,o.sample_rate_hz(),v);
   meter_->append(v,i.sample_rate_hz(),flags_,analog_,delay_);return rc;
 }
 public:
 Compared(Inner p,const webrtc::Environment& e,std::unique_ptr<Meter> m):real_(std::move(p)),meter_(std::move(m)){
  if(!meter_->ready()){healthy_=false;return;}
  for(int j=0;j<3;j++){mirror_[j]=plain(e,j);if(!mirror_[j]){healthy_=false;return;}}
  configure(real_->GetConfig());
 }
 void ApplyConfig(const Config& c)override{std::lock_guard<std::mutex> order(ordered_);real_->ApplyConfig(c);if(healthy_)configure(c);}
 Config GetConfig()const override{return real_->GetConfig();}
 int Initialize()override{std::lock_guard<std::mutex> order(ordered_);int x=real_->Initialize();if(healthy_)sync([&](Inner& p){if(p->Initialize()!=x)healthy_=false;});return x;}
 int Initialize(const webrtc::ProcessingConfig& c)override{std::lock_guard<std::mutex> order(ordered_);int x=real_->Initialize(c);if(healthy_)sync([&](Inner& p){if(p->Initialize(c)!=x)healthy_=false;});return x;}
 int proc_sample_rate_hz()const override{return real_->proc_sample_rate_hz();}
 int proc_split_sample_rate_hz()const override{return real_->proc_split_sample_rate_hz();}
 size_t num_input_channels()const override{return real_->num_input_channels();}
 size_t num_proc_channels()const override{return real_->num_proc_channels();}
 size_t num_output_channels()const override{return real_->num_output_channels();}
 size_t num_reverse_channels()const override{return real_->num_reverse_channels();}
 void set_output_will_be_muted(bool v)override{std::lock_guard<std::mutex> order(ordered_);real_->set_output_will_be_muted(v);if(healthy_)sync([&](Inner& p){p->set_output_will_be_muted(v);});}
 bool get_output_will_be_muted()override{return real_->get_output_will_be_muted();}
 void SetRuntimeSetting(RuntimeSetting s)override{std::lock_guard<std::mutex> order(ordered_);real_->SetRuntimeSetting(s);if(healthy_)sync([&](Inner& p){p->SetRuntimeSetting(s);});}
 bool PostRuntimeSetting(RuntimeSetting s)override{std::lock_guard<std::mutex> order(ordered_);bool x=real_->PostRuntimeSetting(s);if(healthy_)sync([&](Inner& p){if(p->PostRuntimeSetting(s)!=x)healthy_=false;});return x;}
 int ProcessStream(const int16_t* src,const Conf& i,const Conf& o,int16_t* dst)override{std::lock_guard<std::mutex> order(ordered_);
  auto primary=[&]{return real_->ProcessStream(src,i,o,dst);};if(!src||!dst){healthy_=false;return primary();}
  return forward(i,o,[&](size_t k){return float(src[k]);},[&](size_t k){return float(dst[k]);},
    [&](Inner& p,std::array<float,480>& v){std::array<int16_t,480> buffer{};int rc=p->ProcessStream(src,i,o,buffer.data());if(!rc)for(size_t k=0;k<o.num_frames();k++)v[k]=buffer[k];return rc;},primary);
 }
 int ProcessStream(const float* const* src,const Conf& i,const Conf& o,float* const* dst)override{std::lock_guard<std::mutex> order(ordered_);
  auto primary=[&]{return real_->ProcessStream(src,i,o,dst);};if(!src||!dst||!src[0]||!dst[0]){healthy_=false;return primary();}
  return forward(i,o,[&](size_t k){return 32768.f*src[0][k];},[&](size_t k){return 32768.f*dst[0][k];},
    [&](Inner& p,std::array<float,480>& v){float* out[]={v.data()};int rc=p->ProcessStream(src,i,o,out);if(!rc)for(size_t k=0;k<o.num_frames();k++)v[k]*=32768.f;return rc;},primary);
 }
 int ProcessReverseStream(const int16_t* src,const Conf& i,const Conf& o,int16_t* dst)override{std::lock_guard<std::mutex> order(ordered_);
  if(!supported(i)||!supported(o)||!src||!dst)healthy_=false;
  if(healthy_)sync([&](Inner& p){std::array<int16_t,960> d{};if(p->ProcessReverseStream(src,i,o,d.data()))healthy_=false;});
  return real_->ProcessReverseStream(src,i,o,dst);
 }
 int ProcessReverseStream(const float* const* src,const Conf& i,const Conf& o,float* const* dst)override{std::lock_guard<std::mutex> order(ordered_);
  if(!supported(i)||!supported(o)||!src||!dst)healthy_=false;
  if(healthy_)sync([&](Inner& p){std::array<std::array<float,480>,2> d{};float* v[]={d[0].data(),d[1].data()};if(p->ProcessReverseStream(src,i,o,v))healthy_=false;});
  return real_->ProcessReverseStream(src,i,o,dst);
 }
 int AnalyzeReverseStream(const float* const* src,const Conf& c)override{std::lock_guard<std::mutex> order(ordered_);
  if(!supported(c)||!src)healthy_=false;
  if(healthy_)sync([&](Inner& p){if(p->AnalyzeReverseStream(src,c))healthy_=false;});
  return real_->AnalyzeReverseStream(src,c);
 }
 bool GetLinearAecOutput(std::span<std::array<float,160>> v)const override{return real_->GetLinearAecOutput(v);}
 void set_stream_analog_level(int v)override{std::lock_guard<std::mutex> order(ordered_);analog_=(v>=0&&v<=255)?v:256;real_->set_stream_analog_level(v);if(healthy_)sync([&](Inner& p){p->set_stream_analog_level(v);});}
 int recommended_stream_analog_level()const override{return real_->recommended_stream_analog_level();}
 int set_stream_delay_ms(int v)override{std::lock_guard<std::mutex> order(ordered_);delay_=(v>=0&&v<=500)?v:501;int x=real_->set_stream_delay_ms(v);if(healthy_)sync([&](Inner& p){if(p->set_stream_delay_ms(v)!=x)healthy_=false;});return x;}
 int stream_delay_ms()const override{return real_->stream_delay_ms();}
 void set_stream_key_pressed(bool v)override{std::lock_guard<std::mutex> order(ordered_);real_->set_stream_key_pressed(v);if(healthy_)sync([&](Inner& p){p->set_stream_key_pressed(v);});}
 bool CreateAndAttachAecDump(absl::string_view f,int64_t n,webrtc::TaskQueueBase* q)override{return real_->CreateAndAttachAecDump(f,n,q);}
 bool CreateAndAttachAecDump(FILE* f,int64_t n,webrtc::TaskQueueBase* q)override{return real_->CreateAndAttachAecDump(f,n,q);}
 void AttachAecDump(std::unique_ptr<webrtc::AecDump> d)override{real_->AttachAecDump(std::move(d));}
 void DetachAecDump()override{real_->DetachAecDump();}
 webrtc::AudioProcessingStats GetStatistics()override{return real_->GetStatistics();}
 webrtc::AudioProcessingStats GetStatistics(bool r)override{return real_->GetStatistics(r);}
};
class Builder final:public webrtc::BuiltinAudioProcessingBuilder{
 Inner Build(const webrtc::Environment& e)override{auto p=webrtc::BuiltinAudioProcessingBuilder::Build(e);if(!p||rh_diag::scope()!=400)return p;
   auto m=std::make_unique<Meter>();if(!m->ready())return p;
   return webrtc::make_ref_counted<Compared>(std::move(p),e,std::move(m));}
};
inline std::unique_ptr<webrtc::BuiltinAudioProcessingBuilder> builder(){
 if(rh_diag::scope()==400)return std::make_unique<Builder>();return std::make_unique<webrtc::BuiltinAudioProcessingBuilder>();
}
}
