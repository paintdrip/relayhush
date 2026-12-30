// SPDX-License-Identifier: MIT
// Optional algorithms for known generated samples only. Not a member capability.
#pragma once
#include <speex/speex_echo.h>
#include <speex/speex_preprocess.h>
#include "api/field_trials_view.h"
#include <array>
#include <cstdint>
#include <memory>

class HeadsetTrial final : public webrtc::FieldTrialsView {
public:
  std::string Lookup(absl::string_view key) const override {
    return key=="WebRTC-Aec3TransparentModeHmm" ? "Enabled" : "";
  }
  std::unique_ptr<webrtc::FieldTrialsView> CreateCopy() const override {
    return std::make_unique<HeadsetTrial>();
  }
};

class Alternative {
  using Echo = std::unique_ptr<SpeexEchoState, decltype(&speex_echo_state_destroy)>;
  using Post = std::unique_ptr<SpeexPreprocessState, decltype(&speex_preprocess_state_destroy)>;
  Echo echo_{nullptr, speex_echo_state_destroy};
  Post post_{nullptr, speex_preprocess_state_destroy};
  std::array<int16_t, 480> cleaned_{};
  bool simultaneous_ = false;
public:
  bool open(int policy) {
    if (policy <= 5 || policy == 10) return true;
    simultaneous_ = policy >= 8;
    echo_.reset(speex_echo_state_init(480, 7680)); // 10-ms native frame, fixed 160-ms tail.
    int rate = 48000, actual = 0;
    if (!echo_ || speex_echo_ctl(echo_.get(), SPEEX_ECHO_SET_SAMPLING_RATE, &rate)
        || speex_echo_ctl(echo_.get(), SPEEX_ECHO_GET_SAMPLING_RATE, &actual) || actual != rate) return false;
    if (policy == 7 || policy == 9) {
      post_.reset(speex_preprocess_state_init(480, rate));
      int zero=0, agc=-1, dereverb=-1, noise=-1;
      // The Xiph spectral processor's gain must remain enabled for residual echo.
      // Set its independent noise floor attenuation to 0 dB; native high NS remains on.
      if (!post_ || speex_preprocess_ctl(post_.get(), SPEEX_PREPROCESS_SET_NOISE_SUPPRESS, &zero)
          || speex_preprocess_ctl(post_.get(), SPEEX_PREPROCESS_GET_NOISE_SUPPRESS, &noise)
          || speex_preprocess_ctl(post_.get(), SPEEX_PREPROCESS_SET_ECHO_STATE, echo_.get())
          || speex_preprocess_ctl(post_.get(), SPEEX_PREPROCESS_GET_AGC, &agc)
          || speex_preprocess_ctl(post_.get(), SPEEX_PREPROCESS_GET_DEREVERB, &dereverb)
          || noise || agc || dereverb) return false;
    }
    return true;
  }
  void render(const int16_t* far) {
    if (echo_ && !simultaneous_) speex_echo_playback(echo_.get(), far);
  }
  const int16_t* capture(const int16_t* near, const int16_t* far) {
    if (!echo_) return near;
    if (simultaneous_) speex_echo_cancellation(echo_.get(), near, far, cleaned_.data());
    else speex_echo_capture(echo_.get(), near, cleaned_.data());
    if (post_) speex_preprocess_run(post_.get(), cleaned_.data());
    return cleaned_.data();
  }
};
