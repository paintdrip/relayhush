//! Logical-point layout policy, independent of egui and device state.

pub fn sidebar_width(viewport_width: f32, open: bool) -> f32 {
    if open {
        (viewport_width * 0.28).clamp(224.0, 280.0)
    } else {
        0.0
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum SettingsPage {
    Account,
    Voice,
    Screen,
    Updates,
}

pub fn capture_cleanup_required(previous: SettingsPage, current: SettingsPage, open: bool) -> bool {
    !open || (previous == SettingsPage::Screen && current != SettingsPage::Screen)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn compact_navigation_leaves_room_for_conversation() {
        assert_eq!(sidebar_width(760.0, true), 224.0);
        assert_eq!(sidebar_width(1180.0, true), 280.0);
        assert_eq!(sidebar_width(1920.0, true), 280.0);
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
    fn collapsed_navigation_releases_all_width() {
        assert_eq!(sidebar_width(760.0, false), 0.0);
        assert_eq!(sidebar_width(1180.0, false), 0.0);
    }
}
