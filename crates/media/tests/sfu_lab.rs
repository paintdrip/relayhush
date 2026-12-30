#![cfg(feature = "sfu")]
//! Real SFU transport test with generated isolated PCM, not physical devices or performance.
#[path = "../src/fixed_pcm.rs"]
mod fixed_pcm;

use futures_util::{FutureExt, StreamExt};
use livekit::{
    prelude::*,
    webrtc::{
        audio_frame::AudioFrame, audio_source::native::NativeAudioSource,
        audio_stream::native::NativeAudioStream,
    },
};
use std::{f64::consts::TAU, time::Duration};

const SAMPLE_RATE: u32 = 48_000;

async fn publish(room: &Room, name: &str) -> (NativeAudioSource, LocalAudioTrack) {
    let source = fixed_pcm::source::<1>();
    let track = LocalAudioTrack::create_audio_track(name, RtcAudioSource::Native(source.clone()));
    room.local_participant()
        .publish_track(
            LocalTrack::Audio(track.clone()),
            TrackPublishOptions {
                source: TrackSource::Microphone,
                dtx: false,
                // Diagnostic mode requests ordinary Opus (not the RED wrapper),
                // so the correlated RTC codec stats prove compressed media.
                red: false,
                ..Default::default()
            },
        )
        .await
        .expect("publish actual audio track");
    (source, track)
}
async fn stream(
    events: &mut tokio::sync::mpsc::UnboundedReceiver<RoomEvent>,
    expected_peer: &str,
) -> (NativeAudioStream, RemoteAudioTrack) {
    tokio::time::timeout(Duration::from_secs(20), async {
        loop {
            match events.recv().await.expect("room event channel") {
                RoomEvent::TrackSubscribed {
                    track: RemoteTrack::Audio(track),
                    participant,
                    ..
                } => {
                    assert_eq!(
                        participant.identity().as_str(),
                        expected_peer,
                        "unexpected SFU peer identity"
                    );
                    return (
                        NativeAudioStream::new(track.rtc_track(), SAMPLE_RATE as i32, 1),
                        track,
                    );
                }
                RoomEvent::Disconnected { .. } => panic!("room closed before subscribing"),
                _ => {}
            }
        }
    })
    .await
    .expect("subscribe to remote WebRTC audio")
}
async fn feed(source: NativeAudioSource, frequency: f64) {
    for i in 0..250 {
        let data = (0..480)
            .map(|j| {
                let phase = TAU * frequency * f64::from(i * 480 + j) / f64::from(SAMPLE_RATE);
                (phase.sin() * 9000.0) as i16
            })
            .collect::<Vec<_>>();
        let frame = AudioFrame {
            data: data.into(),
            sample_rate: SAMPLE_RATE,
            num_channels: 1,
            samples_per_channel: 480,
        };
        tokio::time::timeout(Duration::from_secs(3), source.capture_frame(&frame))
            .await
            .expect("capture did not stall")
            .expect("capture PCM");
        tokio::time::sleep(Duration::from_millis(10)).await;
    }
}
fn spectral_power(samples: &[i16], frequency: f64) -> f64 {
    let (a, b) = samples
        .iter()
        .enumerate()
        .fold((0., 0.), |(a, b), (i, sample)| {
            let p = TAU * frequency * i as f64 / f64::from(SAMPLE_RATE);
            (
                a + f64::from(*sample) * p.cos(),
                b + f64::from(*sample) * p.sin(),
            )
        });
    a * a + b * b
}
async fn expect_frequency(mut stream: NativeAudioStream, expected: f64, other: f64) {
    let samples = tokio::time::timeout(Duration::from_secs(12), async {
        let mut samples = Vec::new();
        while samples.len() < 24_000 {
            let frame = stream.next().await.expect("remote PCM frame");
            // Skip initial silence before active sender packets.
            if samples.is_empty() && frame.data.iter().all(|s| s.unsigned_abs() < 50) {
                continue;
            }
            samples.extend_from_slice(&frame.data);
        }
        samples
    })
    .await
    .expect("receive actual decoded samples");
    let expected_power = spectral_power(&samples, expected);
    let other_power = spectral_power(&samples, other);
    assert!(
        expected_power > 1e10 && expected_power > other_power * 10.0,
        "expected {expected} Hz, expected_power={expected_power}, unexpected_power={other_power}"
    );
}

/// Correlate actual packet counters with a negotiated audio/opus codec id.
/// Source/sink PCM alone is not sufficient proof of encoded RTP.
fn require_opus_stats(report: &[livekit::webrtc::stats::RtcStats], outbound: bool) {
    use livekit::webrtc::stats::RtcStats;
    let codec_ids: std::collections::HashSet<&str> = report
        .iter()
        .filter_map(|stat| match stat {
            RtcStats::Codec(codec)
                if codec.codec.mime_type.eq_ignore_ascii_case("audio/opus")
                    && !codec.rtc.id.is_empty() =>
            {
                Some(codec.rtc.id.as_str())
            }
            _ => None,
        })
        .collect();
    let actual = report.iter().any(|stat| match stat {
        RtcStats::OutboundRtp(rtp) if outbound => {
            rtp.stream.kind == "audio"
                && rtp.sent.packets_sent > 0
                && rtp.sent.bytes_sent > 0
                && codec_ids.contains(rtp.stream.codec_id.as_str())
        }
        RtcStats::InboundRtp(rtp) if !outbound => {
            rtp.stream.kind == "audio"
                && rtp.received.packets_received > 0
                && rtp.inbound.bytes_received > 0
                && codec_ids.contains(rtp.stream.codec_id.as_str())
        }
        _ => false,
    });
    assert!(
        actual,
        "codec stats prove audio/opus with positive correlated RTP counters"
    );
}

// The SDK's Room::connect encompasses both signaling and the peer connection wait.
// Never propagate SDK error strings into test output: even their Debug may contain secrets.
fn connect_failure(error: &livekit::RoomError) -> &'static str {
    use livekit::RoomError;
    use livekit::rtc_engine::EngineError;
    match error {
        RoomError::Engine(EngineError::Connection(reason))
            if reason == "wait_pc_connection timed out" =>
        {
            "FAIL_PEER_CONNECTION_TIMEOUT"
        }
        RoomError::Engine(EngineError::Connection(_)) => "FAIL_PEER_CONNECTION_OTHER",
        RoomError::Engine(EngineError::Signal(_)) => "FAIL_SDK_SIGNAL",
        RoomError::Engine(EngineError::Rtc(_)) | RoomError::Rtc(_) => "FAIL_SDK_RTC",
        RoomError::Engine(EngineError::Internal(_)) | RoomError::Internal(_) => "FAIL_SDK_INTERNAL",
        _ => "FAIL_SDK_ROOM",
    }
}

#[test]
fn connect_failure_is_sanitized_and_distinguishes_peer_connection_timeout() {
    use livekit::RoomError;
    use livekit::rtc_engine::EngineError;
    let error = RoomError::Engine(EngineError::Connection(
        "wait_pc_connection timed out".into(),
    ));
    assert_eq!(connect_failure(&error), "FAIL_PEER_CONNECTION_TIMEOUT");
    let error = RoomError::Engine(EngineError::Connection("private token value".into()));
    assert_eq!(connect_failure(&error), "FAIL_PEER_CONNECTION_OTHER");
    let error = RoomError::Internal("private room".into());
    assert_eq!(connect_failure(&error), "FAIL_SDK_INTERNAL");
}

#[tokio::test]
#[ignore = "requires isolated local self-hosted LiveKit SFU and two signed development participant tokens"]
async fn actual_duplex_pcm_over_sfu() {
    let url = std::env::var("RELAYHUSH_LAB_URL").expect("set lab URL");
    let a = std::env::var("RELAYHUSH_LAB_TOKEN_A").expect("set lab token A");
    let b = std::env::var("RELAYHUSH_LAB_TOKEN_B").expect("set lab token B");
    let mut options = RoomOptions::default();
    options.join_retries = 0; // one attempt; preserve first observed failure category
    options.connect_timeout = Duration::from_secs(10);
    let ((a_room, mut a_events), (b_room, mut b_events)) = tokio::try_join!(
        Room::connect(&url, &a, options.clone()),
        Room::connect(&url, &b, options)
    )
    .unwrap_or_else(|error| panic!("SFU_LAB_{}", connect_failure(&error)));
    let a_identity = a_room.local_participant().identity();
    let b_identity = b_room.local_participant().identity();
    assert_ne!(a_identity, b_identity, "two distinct local SFU identities");
    let ((a_source, a_track), (b_source, b_track)) =
        tokio::join!(publish(&a_room, "test-a"), publish(&b_room, "test-b"));
    let ((a_receive, a_remote_track), (b_receive, b_remote_track)) = tokio::join!(
        stream(&mut a_events, b_identity.as_str()),
        stream(&mut b_events, a_identity.as_str())
    );
    tokio::join!(
        feed(a_source, 400.),
        feed(b_source, 700.),
        expect_frequency(a_receive, 700., 400.),
        expect_frequency(b_receive, 400., 700.)
    );
    let stats = tokio::time::timeout(Duration::from_secs(8), async {
        tokio::try_join!(
            a_track.get_stats(),
            b_track.get_stats(),
            a_remote_track.get_stats(),
            b_remote_track.get_stats()
        )
    })
    .await
    .expect("get actual RTP stats before deadline")
    .expect("get actual RTP stats");
    require_opus_stats(&stats.0, true);
    require_opus_stats(&stats.1, true);
    require_opus_stats(&stats.2, false);
    require_opus_stats(&stats.3, false);
    // Fixed non-secret proof marker consumed by the isolated lab harness; an older
    // test binary without it must not be reported as compressed RTP verification.
    println!("SFU_LAB_OPUS_STATS_VERIFIED");
    tokio::time::timeout(Duration::from_secs(8), async {
        tokio::try_join!(a_room.close(), b_room.close())
    })
    .await
    .expect("close both clients within deadline")
    .expect("close both clients");
}

#[tokio::test]
async fn native_pcm_source_reaches_native_track_sink() {
    let source = fixed_pcm::source::<1>();
    let local =
        LocalAudioTrack::create_audio_track("native-lab", RtcAudioSource::Native(source.clone()));
    let sink = NativeAudioStream::new(local.rtc_track(), SAMPLE_RATE as i32, 1);
    tokio::join!(feed(source, 400.), expect_frequency(sink, 400., 700.));
}

#[tokio::test]
async fn native_video_source_reaches_bounded_native_track_sink() {
    use livekit::webrtc::{
        native::yuv_helper::{argb_to_i420, i420_to_argb},
        video_frame::{I420Buffer, VideoFrame, VideoRotation},
        video_source::{RtcVideoSource, VideoResolution, native::NativeVideoSource},
        video_stream::native::{NativeVideoStream, NativeVideoStreamOptions},
    };
    let (width, height) = (64, 64);
    let source = NativeVideoSource::new(VideoResolution { width, height }, true);
    let track = LocalVideoTrack::create_video_track(
        "native-video-lab",
        RtcVideoSource::Native(source.clone()),
    );
    let mut sink = NativeVideoStream::with_options(
        track.rtc_track(),
        NativeVideoStreamOptions {
            queue_size_frames: Some(1),
        },
    );
    let input = [20, 30, 200, 255].repeat((width * height) as usize);
    let send = async {
        for i in 0..15 {
            let mut buffer = I420Buffer::new(width, height);
            let (sy, su, sv) = buffer.strides();
            let (y, u, v) = buffer.data_mut();
            argb_to_i420(
                &input,
                width * 4,
                y,
                sy,
                u,
                su,
                v,
                sv,
                width as i32,
                height as i32,
            );
            let mut frame = VideoFrame::new(VideoRotation::VideoRotation0, buffer);
            frame.timestamp_us = i * 33_333;
            source.capture_frame(&frame);
            tokio::time::sleep(Duration::from_millis(34)).await;
        }
    };
    let receive = async {
        tokio::time::timeout(Duration::from_secs(5), async {
            loop {
                let frame = sink.next().await.expect("native decoded frame");
                let buffer = frame.buffer.as_i420().expect("I420 video source buffer");
                let (sy, su, sv) = buffer.strides();
                let (y, u, v) = buffer.data();
                let mut out = vec![0; (width * height * 4) as usize];
                i420_to_argb(
                    y,
                    sy,
                    u,
                    su,
                    v,
                    sv,
                    &mut out,
                    width * 4,
                    width as i32,
                    height as i32,
                );
                if out[2] > 170 && out[0] < 60 && out[1] < 65 {
                    return;
                }
            }
        })
        .await
        .expect("native red screen frame reached bounded sink with correct BGRA byte order");
    };
    tokio::join!(send, receive);
}

#[tokio::test]
async fn fixed_external_source_accepts_only_one_complete_10ms_frame_per_call() {
    // Real SDK, supported direct source only. No output device or microphone.
    let source = fixed_pcm::source::<2>();
    assert_eq!((source.sample_rate(), source.num_channels()), (48_000, 2));
    for per_channel in [240, 480, 960] {
        let data = vec![0_i16; 2 * per_channel];
        let frame = AudioFrame {
            data: data.into(),
            sample_rate: 48_000,
            num_channels: 2,
            samples_per_channel: per_channel as u32,
        };
        let observed = source
            .capture_frame(&frame)
            .now_or_never()
            .expect("direct fixed-frame receipt must be synchronous");
        assert_eq!(observed.is_ok(), per_channel == 480);
    }
}

#[tokio::test]
async fn native_app_audio_stereo_source_preserves_distinct_channels() {
    let source = fixed_pcm::source::<2>();
    let track = LocalAudioTrack::create_audio_track(
        "native-stereo-app-lab",
        RtcAudioSource::Native(source.clone()),
    );
    let mut sink = NativeAudioStream::new(track.rtc_track(), 48_000, 2);
    let feed = async {
        for i in 0..100 {
            let mut data = Vec::with_capacity(960);
            for j in 0..480 {
                let time = f64::from(i * 480 + j) / 48_000.;
                data.push((9000. * (TAU * 400. * time).sin()) as i16);
                data.push((9000. * (TAU * 700. * time).sin()) as i16);
            }
            relayhush_media::validate_app_audio_pcm(&data).expect("exact app audio frame");
            let frame = AudioFrame {
                data: data.into(),
                sample_rate: 48_000,
                num_channels: 2,
                samples_per_channel: 480,
            };
            tokio::time::timeout(Duration::from_secs(2), source.capture_frame(&frame))
                .await
                .expect("stereo frame not stalled")
                .expect("stereo capture");
            tokio::time::sleep(Duration::from_millis(10)).await;
        }
    };
    let receive = async {
        let (mut left, mut right) = (Vec::new(), Vec::new());
        tokio::time::timeout(Duration::from_secs(5), async {
            while left.len() < 12_000 {
                let frame = sink.next().await.expect("native stereo PCM");
                assert_eq!(frame.num_channels, 2);
                if left.is_empty() && frame.data.iter().all(|sample| sample.unsigned_abs() < 50) {
                    continue;
                }
                for i in (0..frame.data.len().saturating_sub(1)).step_by(2) {
                    left.push(frame.data[i]);
                    right.push(frame.data[i + 1]);
                }
            }
        })
        .await
        .expect("receive independent stereo PCM");
        assert!(spectral_power(&left, 400.) > 10. * spectral_power(&left, 700.));
        assert!(spectral_power(&right, 700.) > 10. * spectral_power(&right, 400.));
    };
    tokio::join!(feed, receive);
}

#[test]
fn native_encoder_runtime_reports_software_baseline() {
    use livekit::webrtc::rtp_sender::VideoEncoderBackend;
    let reported: Vec<_> = VideoEncoderBackend::list_available().into_iter().collect();
    assert!(reported.contains(&VideoEncoderBackend::Software));
    assert!(reported.contains(&VideoEncoderBackend::Auto));
    eprintln!("runtime encoder capability list (not negotiated encoder): {reported:?}");
}
