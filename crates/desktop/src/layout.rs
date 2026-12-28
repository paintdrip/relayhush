//! Logical-point layout policy, independent of egui and device state.

pub fn sidebar_width(viewport_width: f32, open: bool) -> f32 {
    if open {
        (viewport_width * 0.24).clamp(224.0, 264.0)
    } else {
        0.0
    }
}

pub fn content_gutter(width: f32) -> i8 {
    if width < 880.0 { 16 } else { 24 }
}
pub fn settings_size(width: f32, height: f32) -> (f32, f32) {
    (
        (width - 48.0).clamp(360.0, 920.0),
        (height - 72.0).clamp(240.0, 680.0),
    )
}
pub fn inline_composer(width: f32) -> bool {
    width >= 420.0
}
/// Reserve the actual two-row bounded editor, send action (when stacked),
/// shortcut/error label, frame padding/stroke, and surrounding layout spacing.
pub fn composer_editor_height(text_row_height: f32) -> f32 {
    (2.0 * text_row_height + 8.0).max(36.0)
}
pub fn composer_reserve(inline: bool, text_row_height: f32, spacing: f32) -> f32 {
    composer_editor_height(text_row_height)
        + if inline { 0.0 } else { 34.0 + spacing }
        + text_row_height
        + 12.0 // frame vertical inner margin
        + 4.0  // room for the visible focus stroke
        + 6.0 * spacing
        + 12.0 // final breathing room above the call strip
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
        assert_eq!(sidebar_width(760.0, true), 224.0);
        assert_eq!(sidebar_width(1180.0, true), 264.0);
        assert_eq!(sidebar_width(1920.0, true), 264.0);
    }

    #[test]
    fn settings_bounds_leave_the_window_chrome_visible_at_supported_widths() {
        for (width, height) in [(760.0, 520.0), (1000.0, 700.0), (1600.0, 900.0)] {
            let (w, h) = settings_size(width, height);
            assert!(w <= width - 48.0 && h <= height - 72.0);
            assert!((712.0..=920.0).contains(&w) && h <= 680.0);
        }
    }

    #[test]
    fn reserve_covers_actual_frame_and_grows_with_font_size() {
        let inline = composer_reserve(true, 17.0, 5.0);
        assert!(inline >= 117.0);
        assert!(composer_reserve(false, 17.0, 5.0) >= inline + 39.0);
        assert!(composer_reserve(true, 22.0, 6.0) > inline);
        assert_eq!(composer_editor_height(17.0), 42.0);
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
