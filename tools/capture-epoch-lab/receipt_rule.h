// SPDX-License-Identifier: MIT
#pragma once
#include <atomic>
#include <cstdint>
namespace rh_epoch {
struct Decision {bool reopening=false;bool eligible=false;uint64_t elapsed=0;};
class Rule {
 public:
  void callback() noexcept {frames_.fetch_add(1,std::memory_order_relaxed);}
  void confirmed(bool open) noexcept {
    if(open){opened_=true;awaiting_=false;}
    else if(opened_){opened_=false;awaiting_=true;closed_at_=frames_.load(std::memory_order_relaxed);}
  }
  // Control side is serialized on the existing device worker. Never act merely
  // because time elapsed, the app unmuted output, or a source was created.
  Decision before_open() const noexcept {
    if(!awaiting_)return {};
    const auto n=frames_.load(std::memory_order_relaxed)-closed_at_;
    return {true,n>=20,n};  // at least ~200 ms of real 10 ms capture callbacks
  }
 private:
  std::atomic<uint64_t> frames_{0};
  uint64_t closed_at_=0;bool opened_=false;bool awaiting_=false;
};
}
