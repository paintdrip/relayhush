//! Receiver-local gain policy. Stream audio remains separately selected; no sender controls.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct ParticipantMix {
    pub voice_gain: u8,
    pub voice_muted: bool,
    pub stream_gain: u8,
    pub stream_muted: bool,
}
impl Default for ParticipantMix {
    fn default() -> Self {
        Self {
            voice_gain: 100,
            voice_muted: false,
            stream_gain: 100,
            stream_muted: false,
        }
    }
}
// The SDK's positive subscription operation always queues a signaling request.
// A settled positive edge is not another subscribe on a local fader edit.
#[cfg(any(feature = "sfu", test))]
pub(crate) fn needs_positive_subscription(wanted: bool, attached: bool) -> bool {
    !wanted || !attached
}

impl ParticipantMix {
    #[cfg(any(feature = "sfu", test))]
    pub(crate) fn changed_lane(self, next: Self, stream: bool) -> bool {
        if stream {
            (self.stream_gain, self.stream_muted) != (next.stream_gain, next.stream_muted)
        } else {
            (self.voice_gain, self.voice_muted) != (next.voice_gain, next.voice_muted)
        }
    }
    pub fn checked(self) -> Self {
        Self {
            voice_gain: self.voice_gain.min(100),
            stream_gain: self.stream_gain.min(100),
            ..self
        }
    }
    pub fn effective(self, stream: bool, deafened: bool) -> u8 {
        let mix = self.checked();
        let (gain, muted) = if stream {
            (mix.stream_gain, mix.stream_muted)
        } else {
            (mix.voice_gain, mix.voice_muted)
        };
        if deafened || muted || (!participant_gain_supported() && gain != 100) {
            0
        } else {
            gain
        }
    }
    pub fn supported(self) -> bool {
        let mix = self.checked();
        participant_gain_supported()
            || ((mix.voice_muted || matches!(mix.voice_gain, 0 | 100))
                && (mix.stream_muted || matches!(mix.stream_gain, 0 | 100)))
    }
}
/// True only if Cargo compiled the reviewed upstream remote-track bridge in a private staged source tree.
pub const fn participant_gain_supported() -> bool {
    cfg!(all(feature = "sfu", relayhush_pinned_track_gain))
}
#[cfg(feature = "sfu")]
pub(crate) fn apply_remote_gain(
    track: &livekit::webrtc::audio_track::RtcAudioTrack,
    gain: u8,
) -> bool {
    #[cfg(relayhush_pinned_track_gain)]
    {
        track.set_remote_playout_gain(gain.min(100))
    }
    #[cfg(not(relayhush_pinned_track_gain))]
    {
        let _ = track;
        matches!(gain, 0 | 100)
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn one_changed_gain_or_mute_only_updates_its_own_playout_lane() {
        let start = ParticipantMix::default();
        for (next, stream) in [
            (
                ParticipantMix {
                    voice_gain: 41,
                    ..start
                },
                false,
            ),
            (
                ParticipantMix {
                    voice_muted: true,
                    ..start
                },
                false,
            ),
            (
                ParticipantMix {
                    stream_gain: 61,
                    ..start
                },
                true,
            ),
            (
                ParticipantMix {
                    stream_muted: true,
                    ..start
                },
                true,
            ),
        ] {
            assert!(start.changed_lane(next, stream));
            assert!(!start.changed_lane(next, !stream));
            assert!(!next.changed_lane(next, stream));
        }
        assert!(!needs_positive_subscription(true, true));
        assert!(needs_positive_subscription(true, false));
    }
    #[test]
    fn independent_lanes_and_global_deafen_restore_preferences() {
        let mix = ParticipantMix {
            voice_gain: 37,
            voice_muted: true,
            stream_gain: 101,
            stream_muted: false,
        }
        .checked();
        assert_eq!(mix.voice_gain, 37);
        assert_eq!(mix.stream_gain, 100);
        assert!(
            mix.supported(),
            "muting a saved non-default gain remains supported"
        );
        assert_eq!(mix.effective(false, false), 0);
        assert_eq!(mix.effective(true, false), 100);
        assert_eq!(mix.effective(true, true), 0);
        assert_eq!(mix.effective(true, false), 100);
        let restored = ParticipantMix {
            voice_muted: false,
            ..mix
        };
        assert_eq!(
            restored.effective(false, false),
            if participant_gain_supported() { 37 } else { 0 }
        );
        assert_eq!(
            ParticipantMix {
                voice_gain: 0,
                ..ParticipantMix::default()
            }
            .effective(false, false),
            0
        );
    }
}
