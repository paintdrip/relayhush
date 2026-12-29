// SPDX-License-Identifier: MIT
// Non-shipping: file exists only in an explicitly opted-in, runner-owned virtual device room.
#pragma once
#include <algorithm>
#include <atomic>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <memory>
#include <mutex>
#include <string>
#include <sys/stat.h>
#include <unistd.h>

namespace rh_route {
constexpr const char* sentinel = "allow-ephemeral-device-route";
constexpr unsigned bound = 192;
inline bool owned(const struct stat& st, mode_t kind, mode_t mode) {
  return (st.st_mode&S_IFMT)==kind && st.st_uid==getuid() && (st.st_mode&0777)==mode;
}
inline int open_file() {
  const char* runtime=std::getenv("XDG_RUNTIME_DIR");
  const char* server=std::getenv("PULSE_SERVER");
  if(!runtime||!server||getuid()==0||getuid()!=geteuid())return -1;
  const std::string dir(runtime);
  if(dir.size()!=21||dir.compare(0,11,"/tmp/rhgui-")!=0||dir[19]!='/'||
      dir[20]<'a'||dir[20]>'c'||std::string(server)!="unix:"+dir+"/pulse.sock")return -1;
  for(size_t i=11;i<19;++i){
    const char c=dir[i];
    if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'))return -1;
  }
  constexpr int directory=O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC;
  int p=open("/tmp",directory);
  if(p<0)return -1;
  int r=openat(p,dir.substr(5,14).c_str(),directory);close(p);
  struct stat st{};
  if(r<0)return -1;
  if(fstat(r,&st)!=0||!owned(st,S_IFDIR,0700)){close(r);return -1;}
  int role=openat(r,dir.c_str()+20,directory);close(r);
  if(role<0)return -1;
  if(fstat(role,&st)!=0||!owned(st,S_IFDIR,0700)||
     fstatat(role,"pulse.sock",&st,AT_SYMLINK_NOFOLLOW)!=0||!S_ISSOCK(st.st_mode)||st.st_uid!=getuid()){
    close(role);return -1;
  }
  int gate=openat(role,sentinel,O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC);
  if(gate<0){close(role);return -1;}
  char c=0;
  bool allowed=fstat(gate,&st)==0&&owned(st,S_IFREG,0600)&&st.st_nlink==1&&st.st_size==1&&read(gate,&c,1)==1&&c=='1';
  close(gate);if(!allowed){close(role);return -1;}
  for(unsigned i=0;i<4;i++){
    char leaf[]="device-route-0.bin";leaf[13]=static_cast<char>('0'+i);
    int f=openat(role,leaf,O_EXCL|O_CREAT|O_WRONLY|O_NOFOLLOW|O_CLOEXEC,0600);
    if(f>=0){close(role);return f;}
    if(errno!=EEXIST){close(role);return -1;}
  }
  int exhausted=openat(role,"device-route-overflow",O_EXCL|O_CREAT|O_WRONLY|O_NOFOLLOW|O_CLOEXEC,0600);
  if(exhausted>=0)close(exhausted);
  close(role);return -1;
}
struct Counter {
  std::atomic<uint64_t> captures{0};
  void callback() noexcept {captures.fetch_add(1,std::memory_order_relaxed);}
  uint64_t snapshot() const noexcept {return captures.load(std::memory_order_relaxed);}
};
struct State {
  Counter rule;
  State():fd_(open_file()){ event(1,0,0); }
  State(const State&)=delete;
  ~State(){if(fd_>=0)close(fd_);}
  template<class T> void bind(const T&) {event(2,0,0);}
  void event(unsigned tag,unsigned flags,uint64_t before) {
    std::lock_guard<std::mutex> guard(mu_);
    if(tag==9)closed_=false;
    const bool now=flags&8;
    if((tag==6||tag==8)&&flags==7){closed_=true;base_=rule.snapshot();}
    unsigned n=0;
    if((tag==5||tag==7)&&flags==11&&closed_) {
      flags|=16;
      n=static_cast<unsigned>(std::min<uint64_t>(before>=base_?before-base_:0,9999));
    }
    if(now)closed_=false;
    if(fd_<0||seq_>=bound)return;
    ++seq_;
    unsigned char b[8]={static_cast<unsigned char>(tag),static_cast<unsigned char>(flags),static_cast<unsigned char>(n),
       static_cast<unsigned char>(n>>8),static_cast<unsigned char>(seq_),static_cast<unsigned char>(seq_>>8),0,0};
    ssize_t wrote;do {wrote=write(fd_,b,sizeof(b));}while(wrote<0&&errno==EINTR);
    if(wrote!=static_cast<ssize_t>(sizeof(b))){close(fd_);fd_=-1;}
  }
 private:
  int fd_;unsigned seq_=0;uint64_t base_=0;bool closed_=false;std::mutex mu_;
};
}
