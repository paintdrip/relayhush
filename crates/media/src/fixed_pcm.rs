//! An externally paced 10 ms source. The existing OS microphone uses the ADM, not this helper.
use livekit::webrtc::audio_source::{AudioSourceOptions, native::NativeAudioSource};

pub(crate) fn source<const CHANNELS: u32>() -> NativeAudioSource {
    const { assert!(CHANNELS == 1 || CHANNELS == 2) };
    // These sources supply exactly 480 samples/channel at 48 kHz. LiveKit's
    // documented zero-buffer path delivers each complete frame to the sinks.
    // No second timed queue is needed behind our bounded, consent-scoped producer.
    NativeAudioSource::new(AudioSourceOptions::default(), 48_000, CHANNELS, 0)
}
