//! A viewer's presentation is local UI state, not permission to capture or subscribe.
use relayhush_platform::CaptureTarget;

#[derive(Default, Debug, Copy, Clone, PartialEq, Eq)]
pub(super) enum ScreenSourceTab {
    #[default]
    Applications,
    Monitors,
}
impl ScreenSourceTab {
    pub(super) fn accepts(self, target: CaptureTarget) -> bool {
        matches!(
            (self, target),
            (Self::Applications, CaptureTarget::Window(_))
                | (Self::Monitors, CaptureTarget::Monitor(_))
        )
    }
}
#[derive(Debug, Clone, PartialEq, Eq)]
pub(super) struct ScreenFocus {
    pub(super) track: String,
    pub(super) session: u64,
    pub(super) owner: Option<i64>,
    pub(super) fullscreen_owned: bool,
    pub(super) ended: bool,
}
impl ScreenFocus {
    pub(super) fn new(
        track: String,
        session: u64,
        owner: Option<i64>,
        fullscreen_owned: bool,
    ) -> Self {
        Self {
            track,
            session,
            owner,
            fullscreen_owned,
            ended: false,
        }
    }
    pub(super) fn matches(&self, session: Option<u64>, track: &str) -> bool {
        !self.ended && session == Some(self.session) && self.track == track
    }
    pub(super) fn permits_stream_mix(&self, session: u64, owner: i64, stream: bool) -> bool {
        !self.ended && stream && self.session == session && self.owner == Some(owner)
    }
    pub(super) fn escape(&self, native_fullscreen: bool) -> ScreenEscape {
        if self.fullscreen_owned && native_fullscreen {
            ScreenEscape::Windowed
        } else {
            ScreenEscape::Conversation
        }
    }
}
#[derive(Debug, Copy, Clone, PartialEq, Eq)]
pub(super) enum ScreenEscape {
    Windowed,
    Conversation,
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn source_tabs_never_accept_the_other_kind_or_invent_camera_support() {
        assert!(ScreenSourceTab::Applications.accepts(CaptureTarget::Window(7)));
        assert!(!ScreenSourceTab::Applications.accepts(CaptureTarget::Monitor(7)));
        assert!(ScreenSourceTab::Monitors.accepts(CaptureTarget::Monitor(7)));
        assert!(!ScreenSourceTab::Monitors.accepts(CaptureTarget::Window(7)));
    }
    #[test]
    fn viewer_escape_first_restores_window_then_returns_to_same_call() {
        let mut focus = ScreenFocus::new("screen-a".into(), 1, Some(4), true);
        assert_eq!(focus.escape(true), ScreenEscape::Windowed);
        focus.fullscreen_owned = false;
        assert_eq!(focus.escape(false), ScreenEscape::Conversation);
        assert_eq!(focus.escape(true), ScreenEscape::Conversation); // external fullscreen isn't ours
    }
    #[test]
    fn current_view_and_receiver_mix_cannot_follow_another_track_user_or_session() {
        let mut focus = ScreenFocus::new("current".into(), 2, Some(8), false);
        assert!(focus.matches(Some(2), "current"));
        assert!(!focus.matches(Some(2), "stale"));
        assert!(!focus.matches(Some(3), "current"));
        assert!(focus.permits_stream_mix(2, 8, true));
        assert!(!focus.permits_stream_mix(2, 8, false));
        assert!(!focus.permits_stream_mix(2, 9, true));
        assert!(!focus.permits_stream_mix(3, 8, true));
        focus.ended = true;
        assert!(!focus.matches(Some(2), "current"));
        assert!(!focus.permits_stream_mix(2, 8, true));
    }
}
