// Disposable Linux fixture. Counts only our private generated carrier at the actual APM input/output.
// No AEC protobuf, no file/stream recorder, no worker queue, no retained/replayed samples.
#pragma once
#include "rh_fixture_post_apm.h" // narrow non-root private-socket scope; do NOT install its post-processor here
#include "modules/audio_processing/include/aec_dump.h"
#include <atomic>
namespace rh_pair {
inline char mode(){
  if(!rh_diag::scope())return 0;
  int fd=open("apm-filter-comparison",O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
  if(fd<0)return 0;
  struct stat s{};char v[2]={};bool ok=!fstat(fd,&s)&&S_ISREG(s.st_mode)&&s.st_uid==getuid()&&s.st_nlink==1&&
      !(s.st_mode&0077)&&s.st_size==1&&read(fd,v,2)==1&&(v[0]=='S'||v[0]=='A'||v[0]=='N');close(fd);
  return ok?v[0]:0;
}
struct Record{uint32_t first,rate;uint64_t ms;uint32_t ir,it,orr,ot,flags,n,valid,last;};
static_assert(sizeof(Record)==48);
class Counts final:public webrtc::AecDump{
  Record* ring_=nullptr;int hz_;std::atomic<int> flags_{-1};
  struct Scalar{double power=0,tone=0;uint32_t rate=0;int flags=-1;};
  Scalar in_{},out_{};double sum_[4]{};uint32_t n_=0,seq_=0;int active_flags_=-1;uint32_t active_rate_=0;
  void reset(){n_=0;for(auto& x:sum_)x=0;active_flags_=-1;active_rate_=0;}
  // Recorded app uses the pinned AudioTransport's 10ms interleaved S16 path.
  // Never guess a float scale, handle other sources or invent evidence if its API changes.
  Scalar step(const int16_t* x,int channels,int frames){
    Scalar r{};const int flags=flags_.load(std::memory_order_relaxed);
    if(!ring_||flags<0||!x||channels!=1||(frames!=80&&frames!=160&&frames!=320&&frames!=480))return r;
    const double k=2.*std::cos(6.283185307179586*hz_/(frames*100.));double a=0,b=0,e=0;
    for(int i=0;i<frames;++i){const double v=x[i];const double c=v+k*a-b;b=a;a=c;e+=v*v;}
    r.power=e/frames;r.tone=4.*std::max(0.,a*a+b*b-k*a*b)/(double(frames)*frames);
    r.rate=uint32_t(frames*100);r.flags=flags;return r;
  }
 public:
  explicit Counts(int hz):hz_(hz){
    if(rh_diag::scope()!=hz||!mode())return;
    for(int i=0;i<4;i++){const auto f="pair-apm-"+std::to_string(i)+".counts";
      int fd=open(f.c_str(),O_RDWR|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
      if(fd<0){if(errno==EEXIST)continue;return;}
      if(!ftruncate(fd,rh_diag::cap*sizeof(Record))){
        void* m=mmap(nullptr,rh_diag::cap*sizeof(Record),PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
        if(m!=MAP_FAILED)ring_=static_cast<Record*>(m);
      }close(fd);return;}
  }
  ~Counts()override{if(ring_)munmap(ring_,rh_diag::cap*sizeof(Record));}
  void WriteConfig(const webrtc::InternalAPMConfig& cfg)override{
    // Do not touch the free-form experiment/configuration strings.
    flags_.store((cfg.aec_enabled?1:0)|(cfg.ns_enabled?2:0)|(cfg.agc_enabled?4:0),std::memory_order_relaxed);
  }
  void WriteInitMessage(const webrtc::ProcessingConfig&,int64_t)override{}
  // Capture calls follow the upstream capture lock and pair input/output within the same ProcessStream call.
  void AddCaptureStreamInput(const int16_t* v,int c,int n)override{in_=step(v,c,n);out_={};}
  void AddCaptureStreamOutput(const int16_t* v,int c,int n)override{out_=step(v,c,n);}
  void AddCaptureStreamInput(const webrtc::AudioFrameView<const float>&)override{in_={};out_={};}
  void AddCaptureStreamOutput(const webrtc::AudioFrameView<const float>&)override{out_={};}
  void AddCaptureStreamInput(webrtc::MonoView<const float>)override{in_={};out_={};}
  void AddCaptureStreamOutput(webrtc::MonoView<const float>)override{out_={};}
  void AddAudioProcessingState(const AudioProcessingState&)override{}
  void WriteRenderStreamMessage(const int16_t*,int,int)override{}
  void WriteRenderStreamMessage(const webrtc::AudioFrameView<const float>&)override{}
  void WriteRenderStreamMessage(const float* const*,int,int)override{}
  void WriteRuntimeSetting(const webrtc::AudioProcessing::RuntimeSetting&)override{}
  void WriteCaptureStreamMessage()override{
    if(!ring_||!in_.rate||out_.rate!=in_.rate||in_.flags<0||out_.flags!=in_.flags){reset();in_={};out_={};return;}
    if(active_flags_!=in_.flags||active_rate_!=in_.rate){reset();active_flags_=in_.flags;active_rate_=in_.rate;}
    sum_[0]+=in_.power;sum_[1]+=in_.tone;sum_[2]+=out_.power;sum_[3]+=out_.tone;in_={};out_={};
    if(++n_!=10)return;
    timespec t{};if(!clock_gettime(CLOCK_MONOTONIC,&t)){
      const uint32_t seq=++seq_;Record& z=ring_[seq%rh_diag::cap];__atomic_store_n(&z.last,0u,__ATOMIC_RELEASE);
      auto level=[&](size_t i){return static_cast<uint32_t>(std::min(65536.,std::round(std::sqrt(sum_[i]/10.))));};
      z.first=seq;z.rate=active_rate_;z.ms=uint64_t(t.tv_sec)*1000u+uint64_t(t.tv_nsec)/1000000u;
      z.ir=level(0);z.it=level(1);z.orr=level(2);z.ot=level(3);z.n=10;z.flags=uint32_t(active_flags_);z.valid=1;
      __atomic_store_n(&z.last,seq,__ATOMIC_RELEASE);
    }reset();
  }
};
class Builder final:public webrtc::BuiltinAudioProcessingBuilder{
  int hz_;
 public:
  explicit Builder(int hz):hz_(hz){}
  webrtc::scoped_refptr<webrtc::AudioProcessing> Build(const webrtc::Environment& env)override{
    auto p=webrtc::BuiltinAudioProcessingBuilder::Build(env);
    if(p){p->AttachAecDump(std::make_unique<Counts>(hz_));}
    return p;
  }
};
inline std::unique_ptr<webrtc::BuiltinAudioProcessingBuilder> builder(){
  const int hz=rh_diag::scope();
  if(hz&&mode()){return std::make_unique<Builder>(hz);}
  return std::make_unique<webrtc::BuiltinAudioProcessingBuilder>();
}
} // namespace rh_pair
