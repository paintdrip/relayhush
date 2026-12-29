// SPDX-License-Identifier: MIT
// Disposable opt-in synthetic tone room. No ordinary application attaches this object.
// The only observations are at two fixed frequencies, reduced on the fly, never PCM.
#pragma once
#include "rh_fixture_post_apm.h" // use only its strict owned fixture/sentinel verification
#include "modules/audio_processing/include/aec_dump.h"
#include <atomic>
#include <cmath>
namespace rh_reference {
constexpr int N=512;
struct Row {uint32_t first,rate;uint64_t ms;uint32_t flags,n,ch;int32_t values[8];uint32_t last;};
static_assert(sizeof(Row)==64);
struct Band {std::array<double,4> f{};int rate=0,channels=0,flags=-1;};
struct Basis {
  std::array<double,480> r[2],i[2];
  void init(int size){
    for(int k=0;k<2;k++)for(int x=0;x<size;x++){
      const double theta=6.283185307179586*(k?700:400)*x/(size*100.);
      r[k][x]=std::cos(theta)*2./size;i[k][x]=-std::sin(theta)*2./size;
    }
  }
};
struct Lane {
  uint64_t prev_ms=0;unsigned n=0,seq=0;int flags=-1,rate=0,channels=0;std::array<double,8> sum{};
  void clear(){n=0;sum.fill(0);flags=-1;rate=0;channels=0;}
  void append(Row* row,const Band& one,const Band& two){
    if(!row||!one.rate||one.flags<0||two.rate!=one.rate||two.flags!=one.flags||two.channels!=one.channels){clear();return;}
    timespec t{};if(clock_gettime(CLOCK_MONOTONIC,&t)){clear();prev_ms=0;return;}
    const uint64_t now=uint64_t(t.tv_sec)*1000+uint64_t(t.tv_nsec)/1000000;
    if(prev_ms&&(now<prev_ms||now-prev_ms>55))clear(); // never mix pre-stop and reopened frames
    prev_ms=now;
    if(one.flags!=flags||one.rate!=rate||one.channels!=channels){clear();flags=one.flags;rate=one.rate;channels=one.channels;}
    for(int k=0;k<4;k++){sum[k]+=one.f[k];sum[4+k]+=two.f[k];}
    if(++n!=10)return;
    {
      const uint32_t s=++seq;Row& z=row[s%N];__atomic_store_n(&z.last,0u,__ATOMIC_RELEASE);
      z.first=s;z.rate=rate;z.ms=now;
      z.flags=flags;z.n=10;z.ch=channels;
      for(int k=0;k<8;k++)z.values[k]=int32_t(std::clamp(std::round(sum[k]/10.),-65536.,65536.));
      __atomic_store_n(&z.last,s,__ATOMIC_RELEASE);
    }
    clear();
  }
};
class Counts final:public webrtc::AecDump{
  bool mapped_=false;Row* ring_=nullptr;Basis basis_[4];Lane capture_,reverse_;Band in_{},out_{};std::atomic<int> flags_{-1};
  template<class F> Band read(int channels,int frames,F sample) const {
    Band b;const int flags=flags_.load(std::memory_order_relaxed);
    int ix=frames==80?0:frames==160?1:frames==320?2:frames==480?3:-1;
    if(!ring_||flags<0||ix<0||(channels!=1&&channels!=2))return b;
    for(int n=0;n<frames;n++){
      double v=sample(n,0);if(channels==2)v=(v+sample(n,1))*.5;
      if(!std::isfinite(v)||std::abs(v)>32769.)return {};
      for(int k=0;k<2;k++){b.f[2*k]+=v*basis_[ix].r[k][n];b.f[2*k+1]+=v*basis_[ix].i[k][n];}
    }
    b.rate=frames*100;b.channels=channels;b.flags=flags;return b;
  }
  Band inter(const int16_t* v,int ch,int n)const{
    if(!v)return {};return read(ch,n,[&](int i,int c){return double(v[i*ch+c]);});
  }
  Band planar(const webrtc::AudioFrameView<const float>& v)const{
    return read(v.num_channels(),v.samples_per_channel(),[&](int i,int c){return 32768.*v[c][i];});
  }
  Band mono(webrtc::MonoView<const float> v)const{
    return read(1,int(v.size()),[&](int i,int){return 32768.*v[i];});
  }
  void render(const Band& v){Band zero=v;zero.f={};reverse_.append(ring_?ring_+N:nullptr,v,zero);}
 public:
  void init_basis(){for(int k=0;k<4;k++)basis_[k].init(std::array<int,4>{80,160,320,480}[k]);}
#ifdef RH_REFERENCE_MEMORY_SELF_CHECK
  // Only the separate no-device standalone self-check defines this macro. No file or socket.
  explicit Counts(std::array<Row,2*N>& owned):ring_(owned.data()){init_basis();}
#endif
  explicit Counts(int hz){
    if(rh_diag::scope()!=hz)return;
    for(int i=0;i<4;i++){const auto f="render-ref-"+std::to_string(i)+".counts";
      int fd=open(f.c_str(),O_RDWR|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
      if(fd<0){if(errno==EEXIST)continue;return;}
      if(!ftruncate(fd,2*N*sizeof(Row))){
        auto* m=mmap(nullptr,2*N*sizeof(Row),PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
        if(m!=MAP_FAILED)ring_=static_cast<Row*>(m);
      }close(fd);break;
    }
    if(ring_){mapped_=true;init_basis();}
  }
  ~Counts()override{if(mapped_)munmap(ring_,2*N*sizeof(Row));}
  void WriteConfig(const webrtc::InternalAPMConfig& cfg)override{flags_.store((cfg.aec_enabled?1:0)|(cfg.ns_enabled?2:0)|(cfg.agc_enabled?4:0),std::memory_order_relaxed);}
  void WriteInitMessage(const webrtc::ProcessingConfig&,int64_t)override{}
  void AddCaptureStreamInput(const int16_t* p,int c,int n)override{in_=inter(p,c,n);out_={};}
  void AddCaptureStreamOutput(const int16_t* p,int c,int n)override{out_=inter(p,c,n);}
  void AddCaptureStreamInput(const webrtc::AudioFrameView<const float>& v)override{in_=planar(v);out_={};}
  void AddCaptureStreamOutput(const webrtc::AudioFrameView<const float>& v)override{out_=planar(v);}
  void AddCaptureStreamInput(webrtc::MonoView<const float> v)override{in_=mono(v);out_={};}
  void AddCaptureStreamOutput(webrtc::MonoView<const float> v)override{out_=mono(v);}
  void AddAudioProcessingState(const AudioProcessingState&)override{}
  void WriteCaptureStreamMessage()override{capture_.append(ring_,in_,out_);in_={};out_={};}
  // The pinned implementation passes (num_frames, num_channels) on its S16 reverse path.
  // Both S16 capture calls and the planar reverse path instead pass (channels, frames).
  // Reject other dimensions before dereferencing; this never edits the library or media.
  void WriteRenderStreamMessage(const int16_t* p,int frames,int channels)override{render(inter(p,channels,frames));}
  void WriteRenderStreamMessage(const webrtc::AudioFrameView<const float>& v)override{render(planar(v));}
  void WriteRenderStreamMessage(const float* const* p,int c,int n)override{
    if(!p||(c!=1&&c!=2)||!p[0]||(c==2&&!p[1])){reverse_.clear();return;}
    render(read(c,n,[&](int i,int ch){return 32768.*p[ch][i];}));
  }
  void WriteRuntimeSetting(const webrtc::AudioProcessing::RuntimeSetting&)override{}
};
class Builder final:public webrtc::BuiltinAudioProcessingBuilder{
  int hz_;
 public:
  explicit Builder(int hz):hz_(hz){}
  webrtc::scoped_refptr<webrtc::AudioProcessing> Build(const webrtc::Environment& env)override{
    auto p=webrtc::BuiltinAudioProcessingBuilder::Build(env);
    if(p)p->AttachAecDump(std::make_unique<Counts>(hz_));
    return p;
  }
};
inline std::unique_ptr<webrtc::BuiltinAudioProcessingBuilder> builder(){
  const int hz=rh_diag::scope();if(hz)return std::make_unique<Builder>(hz);
  return std::make_unique<webrtc::BuiltinAudioProcessingBuilder>();
}
}
