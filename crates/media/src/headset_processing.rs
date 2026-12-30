//! The supported member uses the exact staged device factory. The stock
//! developer SDK has no such bridge and cannot certify the headset profile.
use livekit::webrtc::peer_connection_factory::PeerConnectionFactory;

pub(crate) fn headset_processing_verified(factory: &PeerConnectionFactory) -> bool {
    #[cfg(relayhush_pinned_track_gain)]
    {
        use livekit::webrtc::peer_connection_factory::native::PeerConnectionFactoryExt;
        // APM present; software and hardware AEC off; NS and AGC active.
        let flags = factory.headset_processing_flags();
        eprintln!("RELAYHUSH_HEADSET_PROCESSING flags={flags}");
        flags == 31
    }
    #[cfg(not(relayhush_pinned_track_gain))]
    {
        let _ = factory;
        false
    }
}
