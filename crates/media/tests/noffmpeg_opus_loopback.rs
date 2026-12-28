#![cfg(all(feature = "sfu", target_os = "windows"))]
//! Build-only native candidate: synthetic two-way Opus RTP between two fresh
//! SDK peer connections on the same isolated hosted Windows machine.
//! No external signaling, STUN/TURN server, platform ADM, or physical devices.
use futures_util::StreamExt;
use livekit::webrtc::{
    MediaType,
    audio_frame::AudioFrame,
    audio_source::{AudioSourceOptions, native::NativeAudioSource},
    audio_stream::native::NativeAudioStream,
    audio_track::RtcAudioTrack,
    ice_candidate::IceCandidate,
    media_stream_track::MediaStreamTrack,
    peer_connection::{AnswerOptions, OfferOptions, PeerConnection, PeerConnectionState},
    peer_connection_factory::{
        ContinualGatheringPolicy, IceTransportsType, PeerConnectionFactory, RtcConfiguration,
        native::PeerConnectionFactoryExt,
    },
    rtp_transceiver::{RtpTransceiverDirection, RtpTransceiverInit},
    stats::{IceCandidatePairState, IceCandidateType, RtcStats},
};
use std::{
    collections::HashSet,
    f64::consts::TAU,
    net::Ipv4Addr,
    sync::{
        Arc,
        atomic::{AtomicBool, Ordering},
    },
    time::Duration,
};
use tokio::{
    sync::mpsc,
    time::{sleep, timeout},
};

const RATE: u32 = 48_000;

fn same_host_candidate(sdp: &str, own: &HashSet<Ipv4Addr>) -> bool {
    if sdp.contains(['\r', '\n']) {
        return false;
    }
    let raw = sdp.strip_prefix("a=").unwrap_or(sdp);
    let fields = raw.split_ascii_whitespace().collect::<Vec<_>>();
    fields.len() >= 8
        && fields[0].starts_with("candidate:")
        && fields[1] == "1"
        && fields[2].eq_ignore_ascii_case("udp")
        && fields[6] == "typ"
        && fields[7] == "host"
        && fields[5].parse::<u16>().is_ok_and(|port| port > 0)
        && fields[4]
            .parse::<Ipv4Addr>()
            .is_ok_and(|ip| (ip.is_loopback() || ip.is_private()) && own.contains(&ip))
}

#[test]
fn candidate_whitelist_refuses_other_hosts_relays_and_malformed_sdp() {
    let own = HashSet::from([Ipv4Addr::new(10, 0, 0, 7), Ipv4Addr::LOCALHOST]);
    assert!(same_host_candidate(
        "candidate:1 1 UDP 1 10.0.0.7 4567 typ host",
        &own
    ));
    for rejected in [
        "candidate:1 1 UDP 1 10.0.0.8 4567 typ host",
        "candidate:1 1 UDP 1 8.8.8.8 4567 typ host",
        "candidate:1 1 UDP 1 10.0.0.7 4567 typ relay",
        "candidate:1 1 UDP 1 example.local 4567 typ host",
        "candidate:1 1 TCP 1 10.0.0.7 4567 typ host",
        "candidate:1 1 UDP 1 10.0.0.7 0 typ host",
        "candidate:1 1 UDP 1 10.0.0.7 4567 typ host\na=malicious",
    ] {
        assert!(!same_host_candidate(rejected, &own));
    }
}

struct Candidate {
    mid: String,
    index: i32,
    sdp: String,
}

struct Endpoint {
    pc: PeerConnection,
    source: NativeAudioSource,
    ice: mpsc::Receiver<Candidate>,
    track: mpsc::Receiver<RtcAudioTrack>,
    overflow: Arc<AtomicBool>,
}

impl Drop for Endpoint {
    fn drop(&mut self) {
        self.pc.on_ice_candidate(None);
        self.pc.on_track(None);
        self.pc.close();
    }
}

fn endpoint(factory: &PeerConnectionFactory, own: HashSet<Ipv4Addr>, name: &str) -> Endpoint {
    let mut cfg = RtcConfiguration::default();
    cfg.ice_servers.clear();
    cfg.ice_transport_type = IceTransportsType::All;
    cfg.continual_gathering_policy = ContinualGatheringPolicy::GatherOnce;
    let pc = factory
        .create_peer_connection(cfg)
        .unwrap_or_else(|_| panic!("native peer creation"));
    let source = NativeAudioSource::new(AudioSourceOptions::default(), RATE, 1, 100);
    let local = factory.create_audio_track(name, source.clone());
    let transceiver = pc
        .add_transceiver(
            MediaStreamTrack::Audio(local),
            RtpTransceiverInit {
                direction: RtpTransceiverDirection::SendRecv,
                stream_ids: vec![name.into()],
                send_encodings: vec![],
            },
        )
        .unwrap_or_else(|_| panic!("synthetic audio transceiver"));
    let opus = factory
        .get_rtp_sender_capabilities(MediaType::Audio)
        .codecs
        .into_iter()
        .filter(|codec| codec.mime_type.eq_ignore_ascii_case("audio/opus"))
        .collect::<Vec<_>>();
    assert!(!opus.is_empty(), "native Opus required");
    transceiver
        .set_codec_preferences(opus)
        .unwrap_or_else(|_| panic!("explicit Opus preference"));
    let (ice_tx, ice) = mpsc::channel(32);
    let (track_tx, track) = mpsc::channel(4);
    let overflow = Arc::new(AtomicBool::new(false));
    let c_overflow = overflow.clone();
    pc.on_ice_candidate(Some(Box::new(move |candidate| {
        let sdp = candidate.candidate();
        if same_host_candidate(&sdp, &own)
            && ice_tx
                .try_send(Candidate {
                    mid: candidate.sdp_mid(),
                    index: candidate.sdp_mline_index(),
                    sdp,
                })
                .is_err()
        {
            c_overflow.store(true, Ordering::Release);
        }
    })));
    let t_overflow = overflow.clone();
    pc.on_track(Some(Box::new(move |event| {
        if let MediaStreamTrack::Audio(track) = event.track {
            if track_tx.try_send(track).is_err() {
                t_overflow.store(true, Ordering::Release);
            }
        }
    })));
    Endpoint {
        pc,
        source,
        ice,
        track,
        overflow,
    }
}

fn check_description_candidates(description: &str, own: &HashSet<Ipv4Addr>) {
    assert!(
        description
            .lines()
            .filter(|line| line.starts_with("a=candidate:"))
            .all(|line| same_host_candidate(line, own)),
        "no embedded non-local ICE candidate"
    );
}

async fn forward(peer: &PeerConnection, candidate: Candidate) {
    let parsed = IceCandidate::parse(&candidate.mid, candidate.index, &candidate.sdp)
        .unwrap_or_else(|_| panic!("local candidate parse"));
    peer.add_ice_candidate(parsed)
        .await
        .unwrap_or_else(|_| panic!("local candidate delivery"));
}

async fn establish(a: &mut Endpoint, b: &mut Endpoint, own: &HashSet<Ipv4Addr>) {
    let options = OfferOptions {
        offer_to_receive_audio: None,
        offer_to_receive_video: None,
        ..Default::default()
    };
    let offer =
        a.pc.create_offer(options)
            .await
            .unwrap_or_else(|_| panic!("offer"));
    check_description_candidates(&offer.to_string(), own);
    a.pc.set_local_description(offer.clone())
        .await
        .unwrap_or_else(|_| panic!("local offer"));
    b.pc.set_remote_description(offer)
        .await
        .unwrap_or_else(|_| panic!("remote offer"));
    let answer =
        b.pc.create_answer(AnswerOptions::default())
            .await
            .unwrap_or_else(|_| panic!("answer"));
    check_description_candidates(&answer.to_string(), own);
    b.pc.set_local_description(answer.clone())
        .await
        .unwrap_or_else(|_| panic!("local answer"));
    a.pc.set_remote_description(answer)
        .await
        .unwrap_or_else(|_| panic!("remote answer"));
    loop {
        assert!(
            !a.overflow.load(Ordering::Acquire) && !b.overflow.load(Ordering::Acquire),
            "bounded callback queues"
        );
        if a.pc.connection_state() == PeerConnectionState::Connected
            && b.pc.connection_state() == PeerConnectionState::Connected
        {
            break;
        }
        assert!(
            !matches!(
                a.pc.connection_state(),
                PeerConnectionState::Failed | PeerConnectionState::Closed
            ) && !matches!(
                b.pc.connection_state(),
                PeerConnectionState::Failed | PeerConnectionState::Closed
            ),
            "local ICE failed"
        );
        tokio::select! {
            candidate = a.ice.recv() => forward(&b.pc, candidate.expect("local ICE channel")).await,
            candidate = b.ice.recv() => forward(&a.pc, candidate.expect("local ICE channel")).await,
            _ = sleep(Duration::from_millis(25)) => {},
        }
    }
}

async fn feed(source: NativeAudioSource, frequency: f64) {
    for i in 0..400 {
        let samples = (0..480)
            .map(|j| {
                let phase = TAU * frequency * f64::from(i * 480 + j) / f64::from(RATE);
                (phase.sin() * 9000.0) as i16
            })
            .collect::<Vec<_>>();
        let frame = AudioFrame {
            data: samples.into(),
            sample_rate: RATE,
            num_channels: 1,
            samples_per_channel: 480,
        };
        timeout(Duration::from_secs(3), source.capture_frame(&frame))
            .await
            .expect("synthetic capture deadline")
            .unwrap_or_else(|_| panic!("capture frame"));
        sleep(Duration::from_millis(10)).await;
    }
}

fn power(samples: &[i16], frequency: f64) -> f64 {
    let (a, b) = samples
        .iter()
        .enumerate()
        .fold((0., 0.), |(a, b), (i, sample)| {
            let p = TAU * frequency * i as f64 / f64::from(RATE);
            (
                a + f64::from(*sample) * p.cos(),
                b + f64::from(*sample) * p.sin(),
            )
        });
    a * a + b * b
}

async fn decoded_frequency(mut stream: NativeAudioStream, expected: f64, own: f64) {
    let mut pcm = Vec::new();
    while pcm.len() < 24_000 {
        let frame = stream.next().await.expect("decoded remote PCM");
        assert_eq!(frame.sample_rate, RATE);
        assert_eq!(frame.num_channels, 1);
        if pcm.is_empty() && frame.data.iter().all(|sample| sample.unsigned_abs() < 50) {
            continue;
        }
        pcm.extend_from_slice(&frame.data);
    }
    let desired = power(&pcm, expected);
    assert!(
        desired > 1e10 && desired > power(&pcm, own) * 10.,
        "remote not own tone"
    );
}

fn verify_stats(stats: &[RtcStats], own: &HashSet<Ipv4Addr>) {
    let codecs = stats
        .iter()
        .filter_map(|stat| match stat {
            RtcStats::Codec(c)
                if c.codec.mime_type.eq_ignore_ascii_case("audio/opus") && !c.rtc.id.is_empty() =>
            {
                Some(c.rtc.id.as_str())
            }
            _ => None,
        })
        .collect::<HashSet<_>>();
    let mut outbound = false;
    let mut inbound = false;
    for stat in stats {
        match stat {
            RtcStats::OutboundRtp(r)
                if r.stream.kind == "audio"
                    && r.sent.packets_sent > 0
                    && r.sent.bytes_sent > 0
                    && codecs.contains(r.stream.codec_id.as_str()) =>
            {
                outbound = true
            }
            RtcStats::InboundRtp(r)
                if r.stream.kind == "audio"
                    && r.received.packets_received > 0
                    && r.inbound.bytes_received > 0
                    && codecs.contains(r.stream.codec_id.as_str()) =>
            {
                inbound = true
            }
            _ => {}
        }
    }
    assert!(outbound && inbound, "actual compressed Opus RTP both ways");
    let pair_id = stats
        .iter()
        .find_map(|s| match s {
            RtcStats::Transport(t) if !t.transport.selected_candidate_pair_id.is_empty() => {
                Some(t.transport.selected_candidate_pair_id.as_str())
            }
            _ => None,
        })
        .expect("actual selected ICE pair");
    let pair = stats
        .iter()
        .find_map(|s| match s {
            RtcStats::CandidatePair(p) if p.rtc.id == pair_id => Some(&p.candidate_pair),
            _ => None,
        })
        .expect("selected pair details");
    assert_eq!(pair.state, Some(IceCandidatePairState::Succeeded));
    let local = stats
        .iter()
        .find_map(|s| match s {
            RtcStats::LocalCandidate(c) if c.rtc.id == pair.local_candidate_id => {
                Some(&c.local_candidate)
            }
            _ => None,
        })
        .expect("local host ICE stats");
    let remote = stats
        .iter()
        .find_map(|s| match s {
            RtcStats::RemoteCandidate(c) if c.rtc.id == pair.remote_candidate_id => {
                Some(&c.remote_candidate)
            }
            _ => None,
        })
        .expect("remote host ICE stats");
    for candidate in [local, remote] {
        assert_eq!(candidate.candidate_type, Some(IceCandidateType::Host));
        assert!(
            candidate
                .address
                .parse::<Ipv4Addr>()
                .is_ok_and(|ip| own.contains(&ip)),
            "selected candidate belongs to this hosted machine"
        );
    }
}

#[tokio::test]
#[ignore = "only exact isolated Windows hosted SDK build with explicit local IP allowlist"]
async fn custom_sdk_same_host_opus_rtp() {
    assert!(matches!(
        std::env::var("GITHUB_ACTIONS").as_deref(),
        Ok("true")
    ));
    assert!(matches!(
        std::env::var("RUNNER_ENVIRONMENT").as_deref(),
        Ok("github-hosted")
    ));
    assert!(matches!(
        std::env::var("GITHUB_REF").as_deref(),
        Ok("refs/heads/media-native-sdk-20261228" | "refs/heads/media-native-final-20261228")
    ));
    let own = std::env::var("RELAYHUSH_CANDIDATE_LOCAL_IPS")
        .expect("explicit host IPv4 allowlist")
        .split(',')
        .map(|ip| ip.parse::<Ipv4Addr>().expect("valid host IPv4"))
        .collect::<HashSet<_>>();
    assert!(
        !own.is_empty() && own.iter().all(|ip| ip.is_private() || ip.is_loopback()),
        "private same-host candidates only"
    );
    let factory = PeerConnectionFactory::default();
    assert!(!factory.is_platform_adm_active(), "synthetic ADM only");
    let mut a = endpoint(&factory, own.clone(), "synthetic-a");
    let mut b = endpoint(&factory, own.clone(), "synthetic-b");
    timeout(Duration::from_secs(40), establish(&mut a, &mut b, &own))
        .await
        .expect("private local connection deadline");
    let (at, bt) = timeout(Duration::from_secs(10), async {
        tokio::join!(a.track.recv(), b.track.recv())
    })
    .await
    .expect("remote track deadline");
    let a_stream = NativeAudioStream::new(at.expect("remote A stream"), RATE as i32, 1);
    let b_stream = NativeAudioStream::new(bt.expect("remote B stream"), RATE as i32, 1);
    timeout(Duration::from_secs(20), async {
        tokio::join!(
            feed(a.source.clone(), 400.),
            feed(b.source.clone(), 700.),
            decoded_frequency(a_stream, 700., 400.),
            decoded_frequency(b_stream, 400., 700.)
        );
    })
    .await
    .expect("decoded two-way synthetic RTP deadline");
    let (ar, br) = timeout(Duration::from_secs(10), async {
        tokio::join!(a.pc.get_stats(), b.pc.get_stats())
    })
    .await
    .expect("bounded actual peer stats");
    verify_stats(&ar.unwrap_or_else(|_| panic!("peer A stats")), &own);
    verify_stats(&br.unwrap_or_else(|_| panic!("peer B stats")), &own);
    assert!(
        !factory.is_platform_adm_active(),
        "no physical audio device engaged"
    );
    println!(
        "NOFFMPEG_CANDIDATE_ACTUAL_OPUS_RTP_VERIFIED: two fresh native peer connections, same-host private selected ICE, correlated Opus RTP and distinct decoded PCM both ways; no platform ADM, external service, P2P authorization or WAN proof"
    );
}
