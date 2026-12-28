//! Logical-point layout policy, independent of egui and device state.

pub fn sidebar_width(viewport_width: f32, open: bool) -> f32 {
    if open {
        (viewport_width * 0.23).clamp(208.0, 248.0)
    } else {
        0.0
    }
}

pub fn content_gutter(width: f32) -> i8 {
    if width < 880.0 { 12 } else { 20 }
}
pub fn inline_composer(width: f32) -> bool {
    width >= 420.0
}
pub fn message_measure(width: f32) -> f32 {
    width.clamp(1.0, 720.0)
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum SettingsPage {
    Account,
    Voice,
    Screen,
    Updates,
}

/// The explicit button always closes. Esc belongs to a focused top-level settings
/// window only; a rebinding widget must receive its own cancel key first.
pub fn dismiss_settings(clicked: bool, escape: bool, binding: bool, foreground: bool) -> bool {
    clicked || (escape && !binding && foreground)
}

pub fn capture_cleanup_required(previous: SettingsPage, current: SettingsPage, open: bool) -> bool {
    !open || (previous == SettingsPage::Screen && current != SettingsPage::Screen)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn compact_navigation_leaves_room_for_conversation() {
        assert_eq!(sidebar_width(760.0, true), 208.0);
        assert_eq!(sidebar_width(1180.0, true), 248.0);
        assert_eq!(sidebar_width(1920.0, true), 248.0);
    }

    #[test]
    fn leaving_screen_settings_cleans_up_only_when_needed() {
        use SettingsPage::*;
        assert!(capture_cleanup_required(Screen, Voice, true));
        assert!(capture_cleanup_required(Screen, Screen, false));
        assert!(!capture_cleanup_required(Screen, Screen, true));
        assert!(!capture_cleanup_required(Voice, Screen, true));
        assert!(!capture_cleanup_required(Voice, Updates, true));
        assert!(capture_cleanup_required(Account, Account, false));
    }

    #[test]
    fn closing_settings_is_explicit_and_never_steals_a_key_binding_cancel() {
        assert!(dismiss_settings(false, true, false, true));
        assert!(dismiss_settings(true, false, true, false));
        assert!(!dismiss_settings(false, true, true, true));
        assert!(!dismiss_settings(false, true, false, false));
        assert!(!dismiss_settings(false, false, false, true));
    }

    #[test]
    fn collapsed_navigation_releases_all_width() {
        assert_eq!(sidebar_width(760.0, false), 0.0);
        assert_eq!(sidebar_width(1180.0, false), 0.0);
    }
}
