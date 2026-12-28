#![cfg(feature = "sfu")]
//! Explicit custom SDK experiment only. Raw encoder/decoder capability inventory
//! does not prove codec transport, linked library absence or redistribution clearance.
use livekit::webrtc::{
    MediaType, peer_connection_factory::PeerConnectionFactory, rtp_sender::VideoEncoderBackend,
    video_codec::VideoCodec,
};

#[test]
#[ignore = "requires separately provenance-checked custom no-FFmpeg SDK; stock SDK must not satisfy this gate"]
fn custom_sdk_raw_vp8_and_opus_without_h26x() {
    assert!(
        std::hint::black_box(relayhush_media::VP8_ONLY_SCREEN),
        "the VP8-only app policy must be enabled"
    );
    let factory = PeerConnectionFactory::default();
    for backend in [VideoEncoderBackend::Software, VideoEncoderBackend::Auto] {
        let codecs = factory.video_encoder_codecs(backend);
        assert!(
            codecs.contains(&VideoCodec::VP8),
            "raw VP8 encoder required"
        );
        assert!(
            !codecs.contains(&VideoCodec::H264) && !codecs.contains(&VideoCodec::H265),
            "raw H264/H265 encoder still advertised"
        );
        println!("NOFFMPEG_CANDIDATE_RAW_ENCODERS_{backend:?}: {codecs:?}");
    }
    let video = factory
        .get_rtp_receiver_capabilities(MediaType::Video)
        .codecs;
    assert!(
        video
            .iter()
            .any(|c| c.mime_type.eq_ignore_ascii_case("video/vp8")),
        "VP8 decoder required"
    );
    assert!(
        !video
            .iter()
            .any(|c| ["video/h264", "video/h265", "video/hevc"]
                .iter()
                .any(|name| c.mime_type.eq_ignore_ascii_case(name))),
        "H264/H265 receiver codec still advertised"
    );
    let send = factory.get_rtp_sender_capabilities(MediaType::Audio).codecs;
    let receive = factory
        .get_rtp_receiver_capabilities(MediaType::Audio)
        .codecs;
    assert!(
        send.iter()
            .any(|c| c.mime_type.eq_ignore_ascii_case("audio/opus")),
        "Opus audio sender required"
    );
    assert!(
        receive
            .iter()
            .any(|c| c.mime_type.eq_ignore_ascii_case("audio/opus")),
        "Opus audio receiver required"
    );
    assert!(
        send.iter()
            .chain(receive.iter())
            .all(|codec| !codec.mime_type.eq_ignore_ascii_case("audio/g722")),
        "G.722 sender or receiver still advertised"
    );
    println!("NOFFMPEG_CANDIDATE_G722_NOT_ADVERTISED");
    println!(
        "NOFFMPEG_CANDIDATE_CAPABILITIES_VERIFIED (raw VP8 software/auto encoder, VP8 decoder, Opus sender/receiver; no raw H264/H265; pre-encoded passthrough not assessed)"
    );
}
