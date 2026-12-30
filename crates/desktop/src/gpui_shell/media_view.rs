//! At most one current authorized frame. No frame or slider edit is written to disk.
use std::sync::Arc;
#[cfg(feature = "voice")]
#[derive(Debug, Copy, Clone)]
pub(super) enum HudControl {
    Visible,
    HideWhenSharing,
}
#[cfg(feature = "voice")]
impl HudControl {
    pub(super) fn toggle(self, p: &mut relayhush_desktop::Preferences) {
        let local = match self {
            Self::Visible => &mut p.hud_enabled,
            Self::HideWhenSharing => &mut p.hud_hide_during_share,
        };
        *local = !*local;
    }
}
#[cfg(all(test, feature = "voice"))]
#[test]
fn overlay_controls_cannot_enable_capture_or_disable_each_other() {
    let mut p = relayhush_desktop::Preferences::default();
    assert!(!p.hud_enabled && p.hud_hide_during_share);
    HudControl::Visible.toggle(&mut p);
    assert!(p.hud_enabled && p.hud_hide_during_share);
    HudControl::HideWhenSharing.toggle(&mut p);
    assert!(p.hud_enabled && !p.hud_hide_during_share);
    HudControl::Visible.toggle(&mut p);
    let d = relayhush_desktop::Preferences::default();
    assert!(!p.hud_enabled && !p.hud_hide_during_share);
    assert_eq!(p.push_to_talk, d.push_to_talk);
    assert_eq!((p.hud_x, p.hud_y), (d.hud_x, d.hud_y));
}
#[cfg(feature = "voice")]
#[derive(Debug, Copy, Clone, PartialEq, Eq)]
pub(super) enum MemberQuality {
    Adaptive,
    Economy,
    Balanced,
}
#[cfg(feature = "voice")]
impl MemberQuality {
    pub(super) const ALL: [Self; 3] = [Self::Adaptive, Self::Economy, Self::Balanced];
    pub(super) fn transport(self) -> relayhush_media::ScreenProfile {
        use relayhush_media::ScreenProfile;
        match self {
            Self::Adaptive => ScreenProfile::Auto,
            Self::Economy => ScreenProfile::P480_15,
            Self::Balanced => ScreenProfile::P720_30,
        }
    }
    pub(super) fn capture_720(self) -> bool {
        self != Self::Economy
    }
}
#[cfg(all(test, feature = "voice"))]
#[test]
fn member_quality_choices_only_offer_the_reviewed_transmission_profiles() {
    use relayhush_media::ScreenProfile;
    assert_eq!(
        MemberQuality::ALL.map(MemberQuality::transport),
        [
            ScreenProfile::Auto,
            ScreenProfile::P480_15,
            ScreenProfile::P720_30
        ]
    );
    assert!(MemberQuality::Adaptive.capture_720());
    assert!(!MemberQuality::Economy.capture_720());
}

#[derive(Default)]
pub(super) struct Preview {
    generation: Option<u64>,
    current: Option<Arc<gpui::RenderImage>>,
}
impl Preview {
    pub(super) fn update(
        &mut self,
        generation: Option<u64>,
        frame: Option<relayhush_platform::Frame>,
    ) {
        if self.generation != generation || generation.is_none() {
            self.current = None;
            self.generation = generation;
        }
        let (Some(_), Some(mut frame)) = (generation, frame) else {
            return;
        };
        let (w, h) = (frame.width, frame.height);
        if w == 0
            || w > 1920
            || h == 0
            || h > 1080
            || frame.bgra.len() != w as usize * h as usize * 4
        {
            self.current = None;
            return;
        }
        for pix in frame.bgra.as_chunks_mut::<4>().0.iter_mut() {
            pix[3] = 255;
        }
        self.current = image::RgbaImage::from_raw(w, h, frame.bgra)
            .map(|p| Arc::new(gpui::RenderImage::new(vec![image::Frame::new(p)])));
    }
    pub(super) fn image(&self) -> Option<Arc<gpui::RenderImage>> {
        self.current.clone()
    }
}
pub(super) fn gain_from_pointer(x: f32, left: f32, width: f32) -> Option<u8> {
    if !x.is_finite() || !left.is_finite() || !width.is_finite() || width <= 0. {
        return None;
    }
    Some((((x - left) / width).clamp(0., 1.) * 100.).round() as u8)
}

/// The value is confirmed by the active media session (or a pointer preview).
/// Never claim an unacknowledged second change or send a no-op at a boundary.
#[derive(Clone, Copy)]
pub(super) struct GainReading {
    pub(super) level: u8,
    pub(super) pending: bool,
}
impl GainReading {
    pub(super) fn at_value(self, value: f64) -> Option<u8> {
        if self.pending
            || !value.is_finite()
            || !(0.0..=100.0).contains(&value)
            || value.fract() != 0.
        {
            return None;
        }
        let v = value as u8;
        (v != self.level).then_some(v)
    }
    pub(super) fn key(self, key: &str) -> Option<u8> {
        if self.pending {
            return None;
        }
        let n = match key {
            "left" | "down" => self.level.saturating_sub(1),
            "right" | "up" => self.level.saturating_add(1).min(100),
            "pageup" => self.level.saturating_add(10).min(100),
            "pagedown" => self.level.saturating_sub(10),
            "home" => 0,
            "end" => 100,
            _ => return None,
        };
        (n != self.level).then_some(n)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn image_expires_before_a_different_or_revoked_capture_generation_can_paint() {
        let mut view = Preview::default();
        let make = || relayhush_platform::Frame::new(1, 1, vec![0x11, 0x33, 0x88, 0]).unwrap();
        view.update(Some(4), Some(make()));
        assert_eq!(
            view.image().unwrap().as_bytes(0).unwrap(),
            &[0x11, 0x33, 0x88, 255]
        );
        view.update(Some(4), None);
        assert!(view.image().is_some());
        view.update(Some(5), None);
        assert!(view.image().is_none());
        view.update(None, Some(make()));
        assert!(view.image().is_none());
    }
    #[test]
    fn pending_slider_never_claims_an_edit_and_limits_do_not_resend() {
        let settled = GainReading {
            level: 40,
            pending: false,
        };
        let applying = GainReading {
            pending: true,
            ..settled
        };
        for key in [
            "left", "right", "up", "down", "pageup", "pagedown", "home", "end",
        ] {
            assert_eq!(applying.key(key), None);
        }
        assert_eq!(settled.key("right"), Some(41));
        assert_eq!(settled.key("pagedown"), Some(30));
        assert_eq!(settled.key("home"), Some(0));
        assert_eq!(settled.key("escape"), None);
        assert_eq!(
            GainReading {
                level: 0,
                ..settled
            }
            .key("left"),
            None
        );
        assert_eq!(
            GainReading {
                level: 100,
                ..settled
            }
            .key("end"),
            None
        );
    }
    #[test]
    fn native_range_action_only_accepts_a_finite_exact_supported_percentage() {
        let v = GainReading {
            level: 40,
            pending: false,
        };
        assert_eq!(v.at_value(41.), Some(41));
        for n in [40., f64::NAN, f64::INFINITY, -1., 101., 40.2] {
            assert_eq!(v.at_value(n), None);
        }
        assert_eq!(GainReading { pending: true, ..v }.at_value(41.), None);
    }
    #[test]
    fn slider_bounds_are_in_logical_pixels_and_never_overshoot() {
        for (x, w, v) in [
            (0., 100., 0),
            (140., 100., 40),
            (350., 100., 100),
            (124.99, 50., 50),
        ] {
            assert_eq!(gain_from_pointer(x, 100., w), Some(v));
        }
        assert_eq!(gain_from_pointer(1., 0., 0.), None);
        assert_eq!(gain_from_pointer(f32::NAN, 0., 10.), None);
    }
}
