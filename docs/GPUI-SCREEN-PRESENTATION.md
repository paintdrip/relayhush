# GPUI screen chooser and enlarged viewer

The chooser is a dedicated native dialog-like workbench surface with bounded
source tiles rather than an unfiltered list. Only Windows-supported window and
monitor variants are shown, in **Applications** and **Entire screen** tabs.
The Windows adapter caps the combined enumeration at 512, binds original WGC
items and reads each actual nonempty DisplayName; each monitor represents that
single monitor. A selected window requires the actual WinRT secondary-window
isolation capability (the verified Windows 11 24H2/build 26100+ route); on a host
without it the window start is refused instead of widening capture to a monitor.
The tile icon/name is available from enumeration; the **one explicitly clicked
source** alone can display a real local preview in its tile. Other tiles have a
neutral icon, not synthetic thumbnails or undisclosed background capture. No
camera tab exists because this implementation has no camera source. Stop the
current preview before choosing a different source or quality. Cancel/Escape
releases unpublished capture; the explicit Share action alone requests
publication. Changing tabs does not change capture consent. If a selected source
closes, the existing capture worker revokes it; the UI exposes its real state.

The supported software quality choices remain Automatic, 480p15 and 720p30.
Process audio is off at initial publication. Once the source is actually live,
use the existing **Application sound** chooser to authorize an exact process
and its children. Nothing falls back to system-wide sound. This intentionally
keeps the existing two-step capture/process permission boundary instead of
pretending audio is enabled before a share can authorize it.

A live advertised remote screen has an author-labelled action in the connected
call grid. Click to open its viewer, with an aspect-preserving image and the
still-active call dock. Choose another advertised stream to replace the exact
view permit; a stale frame, receiver drop or delayed cleanup must never cancel
or display the replacement's old generation. Track arrival polls current consent
before and after every SDK lookup; an unavailable track does not hold the call
control worker for the full ten-second timeout after viewing is revoked. Fullscreen is native GPUI window
fullscreen; Escape first returns to windowed viewing, then returns to the
conversation without ending the call. Stop watching returns to the chooser.
A vanished/failed source shows an unavailable state and releases its image.
If a source still exists, selecting its action again is an explicit retry.
The viewer's sound buttons act on an exact separate published app-audio track;
where the native member gain bridge is supported, its gain/mute row controls
only this author's receiver-local stream lane, not voice or other listeners.
This preserves the existing sound opt-in even when video viewing ends.

Verification: `cargo test -p relayhush-desktop -p relayhush-media --locked --features relayhush-desktop/gpui-shell`
checks the presentation state and lock-free intent tests without a native SFU;
`python -B -m unittest discover -s scripts -p 'test_gpui_screen_presentation.py'`
checks the scoped source/cleanup paths. The actual isolated two-peer media test
now additionally checks a new selection while an old view permit is revoked,
old receiver dropped, and delayed cleanup performed; it still needs real
native SDK and isolated synthetic media execution, not just the default tests.
Also rerun the `gpui_mix_fixture.py` actual received frame/independent-sound
fixture and Windows captured-window/monitor and fullscreen acceptance; visually
inspect both themes and narrow layouts. No fixture result substitutes for
physical capture consent, DPI, WAN or native package acceptance.

References: [GPUI Window 0.3.0 API](https://docs.rs/gpui/0.3.0/gpui/struct.Window.html),
[GPUI accessibility](https://gpui.rs/docs/app/accessibility/),
[Windows Graphics Capture](https://learn.microsoft.com/en-us/windows/apps/develop/media-authoring-processing/screen-capture),
[Windows capture interop](https://learn.microsoft.com/en-us/windows/win32/api/windows.graphics.capture.interop/nn-windows-graphics-capture-interop-igraphicscaptureiteminterop),
[LiveKit track subscription](https://docs.livekit.io/transport/media/subscribe/).

### Rapid close and explicit reopen of the same stream

SDK 0.15.0's [set_subscribed implementation](https://docs.rs/livekit/0.15.0/src/livekit/room/publication/remote.rs.html#338)
clears its local track on unsubscribe; the [signaling callback](https://docs.rs/livekit/0.15.0/src/livekit/room/participant/remote_participant.rs.html#428)
dispatches asynchronous subscription updates. A desired-subscription bit is
not an acknowledgement. On an explicit reopen of the *same* recently released
live participant SID and screen track SID, recovery is limited to four timed
subscription actions within the original ten-second attach deadline. This
never runs on a first selection or a different source, stops on a valid
attachment or consent revocation, and uses the exact selected publication.
The old local track is still disabled and unsubscribed on release. A new
participant lease with the same account identity is not the previous source;
disconnect and unpublish invalidate the exact selection. Frame validation
uses the retained participant handle and O(1) publication lookup rather
than scanning the room. No old frame is reused; decoding starts in a fresh
bounded SDK stream. See the [authorized media lab](AUTHORIZED-TWO-PEER-MEDIA-LAB.md)
for the current live repair verification status.

The non-SFU test build exercises the same public-to-crate asynchronous
repair wrapper as the native caller: an already present track triggers no
repair, and the actual production reassert/detach schedule followed by
revocation rejects a late track without resuming it. Verify with
`cargo test --locked -p relayhush-media --no-default-features --lib screen_wait`
and `cargo clippy --workspace --all-targets --locked -- -D warnings`. This
addresses the unused-wrapper lint in [PR18 ordinary CI](https://github.com/paintdrip/relayhush/actions/runs/53243600803/job/164884322045)
without weakening any lint or changing production timing/permissions. The
offline regression is not hosted native transport evidence.
