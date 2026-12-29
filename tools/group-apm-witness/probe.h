// Disposable Linux fixture ONLY. The production workspace never contains or links this hook.
#pragma once
#include "rh_fixture_band.h"
#include "api/audio/builtin_audio_processing_builder.h"
#include "modules/audio_processing/audio_buffer.h"
#include <algorithm>
#include <array>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <memory>
#include <string>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>
namespace rh_diag {
struct Rec { uint32_t first, rate; uint64_t wall_ms; uint32_t rms, band, count, last; };
static_assert(sizeof(Rec)==32);
static constexpr size_t cap=512;
inline bool owned(const char* path,uid_t uid,bool dir){struct stat s{};
  return !lstat(path,&s)&&s.st_uid==uid&&!(s.st_mode&0077)&&(dir?S_ISDIR(s.st_mode):S_ISREG(s.st_mode));}
inline int scope(){
  char path[128]{};const uid_t uid=geteuid();
  if(!uid||uid!=getuid()||!getcwd(path,sizeof(path)))return 0;
  std::string d=path;const std::string start="/tmp/rhgui-";
  if(d.size()!=start.size()+10||d.compare(0,start.size(),start)!=0||d[d.size()-2]!='/'||
      (d.back()!='a'&&d.back()!='b'))return 0;
  for(size_t i=start.size();i<start.size()+8;i++){const char c=d[i];if(!((c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='_'))return 0;}
  if(!owned(d.c_str(),uid,true)||!owned(d.substr(0,d.size()-2).c_str(),uid,true))return 0;
  const char* pulse=std::getenv("PULSE_SERVER");const char* xdg=std::getenv("XDG_RUNTIME_DIR");
  if(!pulse||!xdg||d!=xdg||"unix:"+d+"/pulse.sock"!=pulse)return 0;
  struct stat sock{};if(lstat("pulse.sock",&sock)||!S_ISSOCK(sock.st_mode)||sock.st_uid!=uid)return 0;
  int fd=open("allow-only-synthetic-post-apm",O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
  if(fd<0)return 0;
  struct stat s{};char v[2]{};bool good=!fstat(fd,&s)&&S_ISREG(s.st_mode)&&s.st_nlink==1&&s.st_uid==uid&&
    !(s.st_mode&0077)&&s.st_size==1&&read(fd,v,2)==1&&v[0]=='1';close(fd);
  return good?(d.back()=='a'?400:700):0;
}
class Probe final:public webrtc::CustomProcessing{
  int hz_,rate_=0; Rec* ring_=nullptr; uint32_t seq_=0,n_=0; double power_=0,tone_=0;
 public:
  explicit Probe(int hz):hz_(hz){
    for(int i=0;i<4;i++){const std::string file="post-apm-"+std::to_string(i)+".counts";
      int fd=open(file.c_str(),O_RDWR|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
      if(fd<0){if(errno==EEXIST)continue;return;}
      if(!ftruncate(fd,cap*sizeof(Rec))){void* mem=mmap(nullptr,cap*sizeof(Rec),PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
        if(mem!=MAP_FAILED)ring_=static_cast<Rec*>(mem);}
      close(fd);return;}
  }
  ~Probe()override{if(ring_)munmap(ring_,cap*sizeof(Rec));}
  void Initialize(int rate,int channels)override{rate_=(channels==1?rate:0);n_=0;power_=tone_=0;}
  void Process(webrtc::AudioBuffer* unmodified)override{
    // Do not write, copy, enqueue, record or forward any audio. The only output is a bounded ring of aggregate counts.
    const webrtc::AudioBuffer* b=unmodified; Metrics m{};
    if(!ring_||!b||b->num_channels()!=1||!band(b->channels_const()[0],b->num_frames(),rate_,hz_,m)){
      n_=0;power_=tone_=0;return;}
    power_+=m.power;tone_+=m.squared_tone;if(++n_!=10)return;
    timespec t{};if(!clock_gettime(CLOCK_MONOTONIC,&t)){
      const uint32_t s=++seq_;Rec& row=ring_[s%cap];
      __atomic_store_n(&row.last,0u,__ATOMIC_RELEASE);row.first=s;row.rate=uint32_t(rate_);row.count=n_;
      row.wall_ms=uint64_t(t.tv_sec)*1000u+uint64_t(t.tv_nsec)/1000000u;
      row.rms=static_cast<uint32_t>(std::min(65536.,std::round(std::sqrt(power_/n_))));
      row.band=static_cast<uint32_t>(std::min(131072.,std::round(std::sqrt(tone_/n_))));
      __atomic_store_n(&row.last,s,__ATOMIC_RELEASE);}
    n_=0;power_=tone_=0;
  }
  std::string ToString()const override{return "Private fixed synthetic tone counts";}
};
inline std::unique_ptr<webrtc::BuiltinAudioProcessingBuilder> builder(){
  auto p=std::make_unique<webrtc::BuiltinAudioProcessingBuilder>();int hz=scope();
  if(hz){p->SetCapturePostProcessing(std::make_unique<Probe>(hz));}
  return p;
}
}
