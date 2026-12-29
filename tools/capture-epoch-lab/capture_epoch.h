// SPDX-License-Identifier: MIT
// Disposable lab. The only capture observation is an invocation count, never a sample.
#pragma once
#include "receipt_rule.h"
#include <algorithm>
#include <cstdio>
#include <memory>
#include <mutex>
#include "api/audio/builtin_audio_processing_builder.h"
#include "api/audio/audio_processing_statistics.h"
#include "api/make_ref_counted.h"
#include "modules/audio_processing/include/aec_dump.h"

namespace rh_epoch {
using Audio=webrtc::AudioProcessing;
using Inner=webrtc::scoped_refptr<Audio>;
struct State {
  explicit State(bool trial):trial_(trial){}
  Rule rule;
  void bind(const std::shared_ptr<Inner>& handle) {
    std::lock_guard<std::mutex> lock(bind_mutex_);current_=handle;
  }
  bool before_start(){
    auto d=rule.before_open();if(!d.reopening)return true;
    const bool attempt=trial_&&d.eligible;
    bool ok=true;
    if(attempt){
      std::shared_ptr<Inner> held;
      {std::lock_guard<std::mutex> lock(bind_mutex_);held=current_.lock();}
      ok=held&&*held&&(*held)->Initialize()==0;
    }
    std::fprintf(stderr,"RH_MIC_EPOCH %04u %u %u\n",
       static_cast<unsigned>(std::min<uint64_t>(d.elapsed,9999)),attempt?1u:0u,ok?1u:0u);
    std::fflush(stderr);return ok;
  }
 private:
  const bool trial_;std::mutex bind_mutex_;std::weak_ptr<Inner> current_;
};
class Counted : public Audio {
 public:
  Counted(Inner p,std::shared_ptr<State> state,std::shared_ptr<Inner> lifetime)
    :inner_(std::move(p)),state_(std::move(state)),lifetime_(std::move(lifetime)){}
  void ApplyConfig(const Config& cfg) override {inner_->ApplyConfig(cfg);}
  Config GetConfig() const override { return inner_->GetConfig(); }
  int Initialize() override { return inner_->Initialize(); }
  int Initialize(const webrtc::ProcessingConfig& c) override { return inner_->Initialize(c); }
  int proc_sample_rate_hz() const override {return inner_->proc_sample_rate_hz();}
  int proc_split_sample_rate_hz() const override {return inner_->proc_split_sample_rate_hz();}
  size_t num_input_channels() const override {return inner_->num_input_channels();}
  size_t num_proc_channels() const override {return inner_->num_proc_channels();}
  size_t num_output_channels() const override {return inner_->num_output_channels();}
  size_t num_reverse_channels() const override {return inner_->num_reverse_channels();}
  void set_output_will_be_muted(bool v) override {inner_->set_output_will_be_muted(v);}
  bool get_output_will_be_muted() override {return inner_->get_output_will_be_muted();}
  void SetRuntimeSetting(RuntimeSetting s) override {inner_->SetRuntimeSetting(s);}
  bool PostRuntimeSetting(RuntimeSetting s) override {return inner_->PostRuntimeSetting(s);}
  int ProcessStream(const int16_t* src,const webrtc::StreamConfig& i,const webrtc::StreamConfig& o,int16_t* dst) override {state_->rule.callback();return inner_->ProcessStream(src,i,o,dst);}
  int ProcessStream(const float* const* src,const webrtc::StreamConfig& i,const webrtc::StreamConfig& o,float* const* dst) override {state_->rule.callback();return inner_->ProcessStream(src,i,o,dst);}
  int ProcessReverseStream(const int16_t* src,const webrtc::StreamConfig& i,const webrtc::StreamConfig& o,int16_t* dst) override {return inner_->ProcessReverseStream(src,i,o,dst);}
  int ProcessReverseStream(const float* const* src,const webrtc::StreamConfig& i,const webrtc::StreamConfig& o,float* const* dst) override {return inner_->ProcessReverseStream(src,i,o,dst);}
  int AnalyzeReverseStream(const float* const* src,const webrtc::StreamConfig& c) override {return inner_->AnalyzeReverseStream(src,c);}
  bool GetLinearAecOutput(std::span<std::array<float,160>> v) const override {return inner_->GetLinearAecOutput(v);}
  void set_stream_analog_level(int v) override {inner_->set_stream_analog_level(v);}
  int recommended_stream_analog_level() const override {return inner_->recommended_stream_analog_level();}
  int set_stream_delay_ms(int v) override {return inner_->set_stream_delay_ms(v);}
  int stream_delay_ms() const override {return inner_->stream_delay_ms();}
  void set_stream_key_pressed(bool v) override {inner_->set_stream_key_pressed(v);}
  bool CreateAndAttachAecDump(absl::string_view f,int64_t n,webrtc::TaskQueueBase* q) override {return inner_->CreateAndAttachAecDump(f,n,q);}
  bool CreateAndAttachAecDump(FILE* f,int64_t n,webrtc::TaskQueueBase* q) override {return inner_->CreateAndAttachAecDump(f,n,q);}
  void AttachAecDump(std::unique_ptr<webrtc::AecDump> d) override {inner_->AttachAecDump(std::move(d));}
  void DetachAecDump() override {inner_->DetachAecDump();}
  webrtc::AudioProcessingStats GetStatistics() override {return inner_->GetStatistics();}
  webrtc::AudioProcessingStats GetStatistics(bool r) override {return inner_->GetStatistics(r);}
 private:
  Inner inner_;
  std::shared_ptr<State> state_;
  // Weak control-side access cannot extend the factory's audio engine lifetime.
  std::shared_ptr<Inner> lifetime_;
};
class Builder final : public webrtc::AudioProcessingBuilderInterface {
 public:
  explicit Builder(std::shared_ptr<State> state):state_(std::move(state)){}
  Inner Build(const webrtc::Environment& env) override {
    auto p=webrtc::BuiltinAudioProcessingBuilder().Build(env);if(!p)return nullptr;
    auto held=std::make_shared<Inner>(p);state_->bind(held);
    return webrtc::make_ref_counted<Counted>(std::move(p),state_,std::move(held));
  }
 private:std::shared_ptr<State> state_;
};
}
