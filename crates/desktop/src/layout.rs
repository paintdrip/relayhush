//! Logical-point layout policy, independent of egui and device state.

pub fn sidebar_width(viewport_width: f32, open: bool) -> f32 {
    if open {
        (viewport_width * 0.28).clamp(224.0, 280.0)
    } else {
        0.0
    }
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
    fn collapsed_navigation_releases_all_width() {
        assert_eq!(sidebar_width(760.0, false), 0.0);
        assert_eq!(sidebar_width(1180.0, false), 0.0);
    }
}
