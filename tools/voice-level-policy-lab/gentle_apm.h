// SPDX-License-Identifier: MIT
// One public-interface policy: upstream re-applies strong software NS when the sender is published.
// Let the vendor processor do all I/O, audio math, echo cancellation, gain, timing and statistics.
#pragma once
#include "api/audio/builtin_audio_processing_builder.h"
#include "api/audio/audio_processing_statistics.h"
#include "api/make_ref_counted.h"
#include "modules/audio_processing/include/aec_dump.h"

namespace rh_speech {
class SoftNoisePolicy : public webrtc::AudioProcessing {
 public:
  explicit SoftNoisePolicy(webrtc::scoped_refptr<webrtc::AudioProcessing> inner) : inner_(std::move(inner)) {}
  void ApplyConfig(const Config& requested) override {
    auto effective=requested;
    if(effective.noise_suppression.enabled)
      effective.noise_suppression.level=Config::NoiseSuppression::kLow;
    inner_->ApplyConfig(effective);
  }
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
  int ProcessStream(const int16_t* src,const webrtc::StreamConfig& i,const webrtc::StreamConfig& o,int16_t* dst) override {return inner_->ProcessStream(src,i,o,dst);}
  int ProcessStream(const float* const* src,const webrtc::StreamConfig& i,const webrtc::StreamConfig& o,float* const* dst) override {return inner_->ProcessStream(src,i,o,dst);}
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
  webrtc::scoped_refptr<webrtc::AudioProcessing> inner_;
};
class Builder final : public webrtc::AudioProcessingBuilderInterface {
 public:
  webrtc::scoped_refptr<webrtc::AudioProcessing> Build(const webrtc::Environment& e) override {
    auto p=webrtc::BuiltinAudioProcessingBuilder().Build(e);
    if(!p)return nullptr;
    return webrtc::make_ref_counted<SoftNoisePolicy>(std::move(p));
  }
};
}
