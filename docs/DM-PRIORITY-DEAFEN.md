# Personal-call priority deafen

The existing peer guard only revoked the outgoing RTC track while an HTTP
request could block the serialized Worker. That did not immediately stop the
listener's incoming playback or release the active microphone device. Deafen
must hide both paths independently of HTTP, while restore must not reopen an
old peer/lease/epoch or implicitly unmute.

`direct_policy::PriorityDeafen` latches the request's epoch before enqueue.
`MicIntent` owns the native I/O guard for the **current** PeerSession only:
a clone of its own connection/factory bound to a non-reused session serial and
the existing exclusive process media lease. The independent 20 ms safety
worker disables the stale outgoing track, disables the current peer receiver
tracks and stops both platform playout and recording. Native I/O enable and
guard changes use the same session-scoped lock; a new request racing a native
enable is rechecked and fails closed. Registration is removed before the
session releases its ADM. No system-wide mute, other device, unrelated account,
or microphone open is introduced. Deafen, stop and authorization expiry block
local playback/capture even while serialized HTTP is slow. Native driver
latency is not guaranteed instantaneous.

Only a current explicit restore with fresh authenticated route/lease and
matching peer/consent generation may clear the latch. A later safety command
invalidates a queued restore; clearing deafen retains muted microphone and
saved local participant mix. Stale safety requests may fail closed but cannot
resume audio or emit a success cue. Native feedback still requires the
existing confirmed current-session state transition.

Test-first: pure direct-policy regression added for latch, stale restore,
fresh restore and permanent stop; prior code had no priority latch. Hosted
`dm-priority-deafen-lab.yml` builds actual staged native workers and reuses the
existing private authenticated Relayhush + TURN relay-only namespace lab,
independent Pulse endpoints and distinct spectral tones. Its test-only
loopback HTTP relay briefly holds a genuine authenticated route response; it
requires both directions of real audio silent and A's virtual microphone
source-output absent **before** response/worker state/feedback, B capture
unchanged, then exact confirmed feedback, remote-only playout on undeafen,
explicit re-unmute, participant gain regression and friendship revoke. No
host network/media, physical devices or binary artifacts. Ordinary app
signaling and SDP/TURN restrictions are unchanged.

[Actual isolated TURN run 52293827307](https://github.com/paintdrip/relayhush/actions/runs/52293827307/job/161723636481) passed on source `a15d40b601976f22fae4040a3a26a83b2d560ecc`. The two independent output monitors had collected a complete one-second silence measurement before the real held server reply and ordinary worker confirmation; A's capture was closed while B still captured. The measurement ended 1263 ms after detecting the artificial hold; **that is not a deafen latency benchmark**. Exactly one corresponding feedback transition then followed. On explicit undeafen only playback returned; a separate mic action restored duplex. Revoking friendship silenced both endpoints again. Test tones, virtual Linux devices and a private network, not a physical headset/WAN claim.

Pinned upstream native ADM semantics: [libwebrtc factory
API](https://github.com/livekit/rust-sdks/blob/ae1248c55a7c42d5f0abc403f87a3b35e1ef3bb6/libwebrtc/src/peer_connection_factory.rs)
and [AdmProxy worker-thread platform mode switching](https://github.com/livekit/rust-sdks/blob/ae1248c55a7c42d5f0abc403f87a3b35e1ef3bb6/webrtc-sys/src/adm_proxy.cpp).
