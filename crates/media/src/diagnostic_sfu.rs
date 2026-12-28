//! Device-free production VoiceSession extensions, available only to the isolated diagnostic entry.
use super::*;
use livekit::webrtc::{audio_stream::native::NativeAudioStream, stats::RtcStats};

pub struct DiagnosticMicReceiver {
    stream: NativeAudioStream,
    signals: Arc<Signals>,
}
impl DiagnosticMicReceiver {
    /// Real decoded remote PCM, never local stimulus or device capture.
    pub async fn next_pcm(&mut self) -> Option<Vec<i16>> {
        if self.signals.revoked() {
            return None;
        }
        let frame = tokio::time::timeout(Duration::from_millis(1500), self.stream.next())
            .await
            .ok()
            .flatten()?;
        if self.signals.revoked() {
            return None;
        }
        Some(frame.data.into_owned())
    }
}
#[derive(Debug, Clone, Copy, Default)]
pub struct DiagnosticTransportProof {
    pub opus_sent: u64,
    pub opus_received: u64,
    pub vp8_sent: u64,
    pub vp8_received: u64,
    pub local_ice_dtls: bool,
}
fn codec_packets(report: &[RtcStats], codec: &str, kind: &str, outbound: bool) -> u64 {
    let ids: std::collections::HashSet<_> = report
        .iter()
        .filter_map(|stat| match stat {
            RtcStats::Codec(c)
                if c.codec.mime_type.eq_ignore_ascii_case(codec) && !c.rtc.id.is_empty() =>
            {
                Some(c.rtc.id.as_str())
            }
            _ => None,
        })
        .collect();
    report
        .iter()
        .filter_map(|stat| match stat {
            RtcStats::OutboundRtp(v)
                if outbound
                    && v.stream.kind == kind
                    && v.sent.bytes_sent > 0
                    && ids.contains(v.stream.codec_id.as_str()) =>
            {
                Some(v.sent.packets_sent)
            }
            RtcStats::InboundRtp(v)
                if !outbound
                    && v.stream.kind == kind
                    && v.inbound.bytes_received > 0
                    && ids.contains(v.stream.codec_id.as_str()) =>
            {
                Some(v.received.packets_received)
            }
            _ => None,
        })
        .sum()
}
fn local_pair(report: &[RtcStats], proof: &crate::diagnostic::LocalIsolation) -> bool {
    use livekit::webrtc::stats::{DtlsTransportState, IceCandidatePairState};
    let selected: Vec<_> = report
        .iter()
        .filter_map(|stat| match stat {
            RtcStats::Transport(t)
                if !t.transport.selected_candidate_pair_id.is_empty()
                    && t.transport.dtls_state == Some(DtlsTransportState::Connected)
                    && !t.transport.srtp_cipher.is_empty() =>
            {
                Some(t.transport.selected_candidate_pair_id.as_str())
            }
            _ => None,
        })
        .collect();
    !selected.is_empty()
        && selected.iter().all(|selected| {
            let Some(pair) = report.iter().find_map(|s| match s {
                RtcStats::CandidatePair(p)
                    if p.rtc.id.as_str() == *selected
                        && p.candidate_pair.state == Some(IceCandidatePairState::Succeeded)
                        && p.candidate_pair.nominated
                        && p.candidate_pair.bytes_sent > 0
                        && p.candidate_pair.bytes_received > 0 =>
                {
                    Some(&p.candidate_pair)
                }
                _ => None,
            }) else {
                return false;
            };
            let local = report.iter().find_map(|s| match s {
                RtcStats::LocalCandidate(c) if c.rtc.id == pair.local_candidate_id => {
                    Some(c.local_candidate.address.as_str())
                }
                _ => None,
            });
            let remote = report.iter().find_map(|s| match s {
                RtcStats::RemoteCandidate(c) if c.rtc.id == pair.remote_candidate_id => {
                    Some(c.remote_candidate.address.as_str())
                }
                _ => None,
            });
            local.is_some_and(|v| proof.permits_candidate(v))
                && remote.is_some_and(|v| proof.permits_candidate(v))
        })
}
impl VoiceSession {
    pub async fn push_isolated_diagnostic_pcm(
        &self,
        permit: UnmutePermit,
        samples: &[i16],
    ) -> Result<bool, MediaError> {
        if self.audio.is_some() || samples.len() != 480 || self.signals.revoked() {
            return Err(MediaError::MicrophoneBlocked);
        }
        let (source, flight) = {
            let state = self.state.lock().unwrap_or_else(|e| e.into_inner());
            if !state.gate.can_transmit()
                || !state.gate.permit_is_current(permit)
                || !state.signals.microphone.accepts(permit.0)
            {
                return Err(MediaError::MicrophoneBlocked);
            }
            let (current, source, flight) = state
                .diagnostic_mic
                .as_ref()
                .ok_or(MediaError::MicrophoneBlocked)?;
            if *current != permit {
                return Err(MediaError::MicrophoneBlocked);
            }
            if flight
                .compare_exchange(false, true, Ordering::AcqRel, Ordering::Acquire)
                .is_err()
            {
                return Ok(false);
            }
            (source.clone(), PcmFlight(flight.clone()))
        };
        let _flight = flight;
        if self.signals.revoked() || !self.signals.microphone.accepts(permit.0) {
            return Err(MediaError::MicrophoneBlocked);
        }
        let frame = AudioFrame {
            data: std::borrow::Cow::Borrowed(samples),
            sample_rate: 48_000,
            num_channels: 1,
            samples_per_channel: 480,
        };
        tokio::time::timeout(Duration::from_millis(150), source.capture_frame(&frame))
            .await
            .map_err(|_| MediaError::DeviceOperation)?
            .map_err(|_| MediaError::DeviceOperation)?;
        if self.signals.revoked() || !self.signals.microphone.accepts(permit.0) {
            return Err(MediaError::MicrophoneBlocked);
        }
        Ok(true)
    }
    pub fn isolated_diagnostic_remote_microphone(
        &self,
        identity: &str,
    ) -> Result<Option<DiagnosticMicReceiver>, MediaError> {
        if self.audio.is_some() || self.signals.revoked() {
            return Err(MediaError::NotConnected);
        }
        let state = self.state.lock().unwrap_or_else(|e| e.into_inner());
        if !state.gate.can_receive() {
            return Err(MediaError::NotConnected);
        }
        let track = self
            .room
            .remote_participants()
            .into_iter()
            .find(|(id, _)| id.as_str() == identity)
            .and_then(|(_, p)| {
                p.track_publications().into_values().find_map(|publi| {
                    if publi.source() == TrackSource::Microphone {
                        match publi.track() {
                            Some(RemoteTrack::Audio(t)) => Some(t),
                            _ => None,
                        }
                    } else {
                        None
                    }
                })
            });
        Ok(track.map(|track| DiagnosticMicReceiver {
            stream: NativeAudioStream::new(track.rtc_track(), 48_000, 1),
            signals: self.signals.clone(),
        }))
    }
    pub async fn isolated_diagnostic_transport_proof(
        &self,
        proof: &crate::diagnostic::LocalIsolation,
    ) -> Result<DiagnosticTransportProof, MediaError> {
        if self.audio.is_some() || !self.is_connected() {
            return Err(MediaError::NotConnected);
        }
        proof.recheck()?;
        let stats = tokio::time::timeout(Duration::from_secs(3), self.room.get_stats())
            .await
            .map_err(|_| MediaError::ConnectionFailed)?
            .map_err(|_| MediaError::ConnectionFailed)?;
        // The pinned LiveKit default is a single peer connection, so the subscriber
        // report is empty and inbound RTP resides in the publisher report. Do not
        // change the ordinary RTC configuration just to make stats easier to test.
        let incoming = if stats.subscriber_stats.is_empty() {
            &stats.publisher_stats
        } else {
            &stats.subscriber_stats
        };
        Ok(DiagnosticTransportProof {
            opus_sent: codec_packets(&stats.publisher_stats, "audio/opus", "audio", true),
            opus_received: codec_packets(incoming, "audio/opus", "audio", false),
            vp8_sent: codec_packets(&stats.publisher_stats, "video/VP8", "video", true),
            vp8_received: codec_packets(incoming, "video/VP8", "video", false),
            local_ice_dtls: local_pair(&stats.publisher_stats, proof)
                && (stats.subscriber_stats.is_empty()
                    || local_pair(&stats.subscriber_stats, proof)),
        })
    }
}
