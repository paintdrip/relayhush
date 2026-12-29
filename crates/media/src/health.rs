//! Extract only reported/usable sender measurements. This module has no synthetic fallback.
use crate::{MediaHealth, TrackHealth};
use livekit::webrtc::stats::{QualityLimitationReason, RtcStats};
use std::time::Instant;

#[derive(Default, Clone)]
pub(crate) struct HealthSampler {
    audio: Option<Counter>,
    screen: Option<Counter>,
    transport: Option<(String, i64)>,
}
#[derive(Clone)]
struct Counter {
    id: String,
    timestamp: i64,
    bytes: u64,
    observed: Instant,
}

fn positive(value: f64) -> Option<f64> {
    (value.is_finite() && value > 0.0).then_some(value)
}
fn fraction(value: f64) -> Option<f64> {
    (value.is_finite() && (0.0..=1.0).contains(&value)).then_some(value)
}
fn bps(value: f64) -> Option<u64> {
    positive(value)
        .filter(|v| *v <= u64::MAX as f64)
        .map(|v| v as u64)
}

fn sample_track(
    report: &[RtcStats],
    kind: &str,
    previous: &mut Option<Counter>,
    now: Instant,
) -> TrackHealth {
    let Some(outbound) = report
        .iter()
        .filter_map(|stat| match stat {
            RtcStats::OutboundRtp(row)
                if row.stream.kind == kind && !row.rtc.id.is_empty() && row.rtc.timestamp > 0 =>
            {
                Some(row)
            }
            _ => None,
        })
        .max_by_key(|row| row.sent.packets_sent)
    else {
        return TrackHealth::default();
    };
    if previous.as_ref().is_some_and(|prior| {
        prior.id == outbound.rtc.id && prior.timestamp >= outbound.rtc.timestamp
    }) {
        return TrackHealth::default();
    }
    let bitrate_bps = previous.as_ref().and_then(|prior| {
        let elapsed = now.checked_duration_since(prior.observed)?.as_secs_f64();
        if prior.id != outbound.rtc.id || elapsed < 0.25 {
            return None;
        }
        let bytes = outbound.sent.bytes_sent.checked_sub(prior.bytes)?;
        let measured = (bytes as f64 * 8.0) / elapsed;
        (measured.is_finite() && measured <= u64::MAX as f64).then_some(measured.round() as u64)
    });
    *previous = Some(Counter {
        id: outbound.rtc.id.clone(),
        timestamp: outbound.rtc.timestamp,
        bytes: outbound.sent.bytes_sent,
        observed: now,
    });
    let mut health = TrackHealth {
        bitrate_bps,
        bytes_sent: Some(outbound.sent.bytes_sent),
        packets_sent: Some(outbound.sent.packets_sent),
        ..Default::default()
    };
    // Match the RTCP remote report to this exact outbound stream; don't mix participants.
    if let Some(remote) = report.iter().find_map(|stat| match stat {
        RtcStats::RemoteInboundRtp(row)
            if row.remote_inbound.local_id == outbound.rtc.id
                && row.remote_inbound.round_trip_time_measurements > 0 =>
        {
            Some(row)
        }
        _ => None,
    }) {
        health.loss_fraction = fraction(remote.remote_inbound.fraction_lost);
        health.rtt_ms = positive(remote.remote_inbound.round_trip_time).map(|v| v * 1000.0);
        health.jitter_ms = positive(remote.received.jitter).map(|v| v * 1000.0);
    }
    if kind == "audio" {
        if let Some(source) = report.iter().find_map(|stat| match stat {
            RtcStats::MediaSource(row)
                if row.rtc.id == outbound.outbound.media_source_id
                    && row.source.kind == "audio"
                    && row.audio.total_samples_duration > 0.0 =>
            {
                Some(row)
            }
            _ => None,
        }) {
            health.audio_level = fraction(source.audio.audio_level);
        }
    } else {
        let implementation = &outbound.outbound.encoder_implementation;
        if !implementation.is_empty() {
            health.encoder_implementation = Some(implementation.clone());
            // Power efficiency is separate from hardware proof; false is also the SDK
            // default. Only unambiguous reported implementation names identify hardware.
            let name = implementation.to_ascii_lowercase();
            if outbound.outbound.power_efficient_encoder {
                health.encoder_power_efficient = Some(true);
            }
            if [
                "nvenc",
                "nvidia",
                "vaapi",
                "videotoolbox",
                "mediacodec",
                "jetson",
                "hardware",
                "qsv",
                "amf",
            ]
            .iter()
            .any(|needle| name.contains(needle))
            {
                health.encoder_hardware = Some(true);
            } else if ["libvpx", "libaom", "openh264", "software"]
                .iter()
                .any(|needle| name.contains(needle))
            {
                health.encoder_hardware = Some(false);
            }
        }
        health.encoder_cpu_limited = match outbound.outbound.quality_limitation_reason {
            QualityLimitationReason::Cpu => Some(true),
            QualityLimitationReason::Bandwidth | QualityLimitationReason::Other => Some(false),
            // None is also serde's missing/default value; don't claim it was reported.
            QualityLimitationReason::None => None,
        };
        health.encoded_width =
            (outbound.outbound.frame_width > 0).then_some(outbound.outbound.frame_width);
        health.encoded_height =
            (outbound.outbound.frame_height > 0).then_some(outbound.outbound.frame_height);
        health.encoded_fps = positive(outbound.outbound.frames_per_second);
    }
    health
}
impl HealthSampler {
    pub(crate) fn sample(
        &mut self,
        audio: &[RtcStats],
        screen: &[RtcStats],
        publisher: &[RtcStats],
        now: Instant,
    ) -> MediaHealth {
        let mut health = MediaHealth {
            audio: sample_track(audio, "audio", &mut self.audio, now),
            screen: sample_track(screen, "video", &mut self.screen, now),
            ..Default::default()
        };
        let selected = publisher.iter().find_map(|stat| match stat {
            RtcStats::Transport(row) if !row.transport.selected_candidate_pair_id.is_empty() => {
                Some(&row.transport.selected_candidate_pair_id)
            }
            _ => None,
        });
        if let Some(pair) = publisher.iter().find_map(|stat| match stat {
            RtcStats::CandidatePair(row)
                if Some(&row.rtc.id) == selected && row.rtc.timestamp > 0 =>
            {
                Some(row)
            }
            _ => None,
        }) {
            let stale = self
                .transport
                .as_ref()
                .is_some_and(|(id, time)| id == &pair.rtc.id && *time >= pair.rtc.timestamp);
            if !stale {
                self.transport = Some((pair.rtc.id.clone(), pair.rtc.timestamp));
                health.available_outgoing_bps = bps(pair.candidate_pair.available_outgoing_bitrate);
                health.transport_rtt_ms =
                    positive(pair.candidate_pair.current_round_trip_time).map(|v| v * 1000.0);
            }
        }
        health
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use livekit::webrtc::stats::{OutboundRtpStats, RemoteInboundRtpStats};
    use std::time::Duration;
    fn row(timestamp: i64, bytes: u64) -> RtcStats {
        let mut row = OutboundRtpStats::default();
        row.rtc.id = "local-audio".into();
        row.rtc.timestamp = timestamp;
        row.stream.kind = "audio".into();
        row.sent.bytes_sent = bytes;
        RtcStats::OutboundRtp(row)
    }
    #[test]
    fn measured_bitrate_uses_counter_delta_and_unknown_or_stale_stats_are_absent() {
        let now = Instant::now();
        let mut sampler = HealthSampler::default();
        assert_eq!(
            sampler
                .sample(&[row(1, 1000)], &[], &[], now)
                .audio
                .bitrate_bps,
            None
        );
        let sample = sampler.sample(&[row(2, 2000)], &[], &[], now + Duration::from_secs(1));
        assert_eq!(sample.audio.bitrate_bps, Some(8000));
        assert_eq!(sample.audio.loss_fraction, None);
        assert_eq!(
            sampler
                .sample(&[row(2, 2000)], &[], &[], now + Duration::from_secs(2))
                .audio,
            TrackHealth::default()
        );
        assert_eq!(
            sampler
                .sample(&[row(3, 10)], &[], &[], now + Duration::from_secs(3))
                .audio
                .bitrate_bps,
            None
        );
    }
    #[test]
    fn loss_and_rtt_require_a_correlated_remote_report() {
        let mut remote = RemoteInboundRtpStats::default();
        remote.remote_inbound.local_id = "other".into();
        remote.remote_inbound.round_trip_time_measurements = 3;
        remote.remote_inbound.round_trip_time = 0.08;
        remote.remote_inbound.fraction_lost = 0.02;
        let now = Instant::now();
        let mut sampler = HealthSampler::default();
        assert_eq!(
            sampler
                .sample(
                    &[row(1, 1000), RtcStats::RemoteInboundRtp(remote.clone())],
                    &[],
                    &[],
                    now
                )
                .audio
                .rtt_ms,
            None
        );
        remote.remote_inbound.local_id = "local-audio".into();
        let health = sampler.sample(
            &[row(2, 2000), RtcStats::RemoteInboundRtp(remote)],
            &[],
            &[],
            now + Duration::from_secs(1),
        );
        assert_eq!(health.audio.rtt_ms, Some(80.0));
        assert_eq!(health.audio.loss_fraction, Some(0.02));
    }
}
