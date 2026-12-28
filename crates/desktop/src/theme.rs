//! Shared native Relayhush visual tokens and small interaction policies.
use eframe::egui::{self, Color32, CornerRadius, FontId, RichText, Stroke, Vec2};

#[derive(Clone, Copy)]
pub struct Palette {
    pub bg: Color32,
    pub rail: Color32,
    pub panel: Color32,
    pub raised: Color32,
    pub border: Color32,
    pub divider: Color32,
    pub text: Color32,
    pub muted: Color32,
    pub accent: Color32,
    pub accent_text: Color32,
    pub primary_fill: Color32,
    pub brand: Color32,
    pub olive: Color32,
    pub selected: Color32,
    pub danger: Color32,
}
impl Palette {
    pub fn from_dark(dark: bool) -> Self {
        if dark {
            Self {
                bg: rgb(40, 40, 40),        // dark0
                rail: rgb(50, 48, 47),      // dark0_soft
                panel: rgb(60, 56, 54),     // dark1
                raised: rgb(80, 73, 69),    // dark2
                border: rgb(146, 131, 116), // gray
                divider: rgb(80, 73, 69),
                text: rgb(235, 219, 178),  // light1
                muted: rgb(213, 196, 161), // light2
                accent: rgb(250, 189, 47), // bright yellow, text/focus
                accent_text: rgb(40, 40, 40),
                primary_fill: rgb(215, 153, 33), // neutral yellow
                brand: rgb(214, 93, 14),         // neutral orange
                olive: rgb(184, 187, 38),        // bright green
                selected: rgb(69, 64, 51),
                danger: rgb(255, 168, 154), // accessible on dark2
            }
        } else {
            Self {
                bg: rgb(251, 241, 199),   // light0
                rail: rgb(235, 219, 178), // light1
                panel: rgb(235, 219, 178),
                raised: rgb(242, 229, 188),
                border: rgb(124, 111, 100),
                divider: rgb(213, 196, 161),
                text: rgb(60, 56, 54),
                muted: rgb(80, 73, 69),
                accent: rgb(124, 54, 0), // deep amber/orange, text/focus
                accent_text: rgb(40, 40, 40),
                primary_fill: rgb(215, 153, 33),
                brand: rgb(214, 93, 14),
                olive: rgb(89, 92, 8),
                selected: rgb(213, 196, 161),
                danger: rgb(157, 0, 6),
            }
        }
    }
    pub fn get(ui: &egui::Ui) -> Self {
        Self::from_dark(ui.visuals().dark_mode)
    }
}
const fn rgb(r: u8, g: u8, b: u8) -> Color32 {
    Color32::from_rgb(r, g, b)
}

pub fn install(ctx: &egui::Context, dark: bool) {
    let p = Palette::from_dark(dark);
    let mut style = (*ctx.style()).clone();
    let mut v = if dark {
        egui::Visuals::dark()
    } else {
        egui::Visuals::light()
    };
    v.panel_fill = p.bg;
    v.window_fill = p.panel;
    v.window_stroke = Stroke::new(1.0_f32, p.border);
    v.window_corner_radius = CornerRadius::same(4);
    v.window_shadow = egui::epaint::Shadow::NONE;
    v.popup_shadow = egui::epaint::Shadow::NONE;
    v.extreme_bg_color = p.rail;
    v.faint_bg_color = p.panel;
    v.override_text_color = Some(p.text);
    v.selection.bg_fill = p.selected;
    v.selection.stroke = Stroke::new(1.4_f32, p.accent);
    v.hyperlink_color = p.accent;
    v.code_bg_color = p.rail;
    v.warn_fg_color = p.accent;
    v.text_cursor.stroke = Stroke::new(1.7_f32, p.accent);
    v.error_fg_color = p.danger;
    for w in [
        &mut v.widgets.noninteractive,
        &mut v.widgets.inactive,
        &mut v.widgets.hovered,
        &mut v.widgets.active,
        &mut v.widgets.open,
    ] {
        w.corner_radius = CornerRadius::same(4);
        w.fg_stroke = Stroke::new(1.0_f32, p.text);
        w.bg_stroke = Stroke::new(1.0_f32, p.border);
        w.bg_fill = p.raised;
        w.weak_bg_fill = p.raised;
        w.expansion = 0.0;
    }
    v.widgets.noninteractive.bg_fill = p.panel;
    v.widgets.noninteractive.bg_stroke = Stroke::new(1.0_f32, p.divider);
    v.widgets.noninteractive.weak_bg_fill = p.panel;
    v.widgets.noninteractive.fg_stroke = Stroke::new(1.0_f32, p.muted);
    v.widgets.hovered.bg_fill = p.selected;
    v.widgets.hovered.weak_bg_fill = p.selected;
    v.widgets.hovered.bg_stroke = Stroke::new(1.0_f32, p.accent);
    v.widgets.active.bg_fill = p.selected;
    v.widgets.active.weak_bg_fill = p.selected;
    v.widgets.active.bg_stroke = Stroke::new(1.5_f32, p.accent);
    style.visuals = v;
    style.animation_time = crate::motion::interaction_seconds(crate::motion::reduced(ctx));
    style.spacing.item_spacing = Vec2::new(8.0, 5.0);
    style.spacing.button_padding = Vec2::new(10.0, 5.0);
    style.spacing.interact_size.y = 30.0;
    style.spacing.indent = 12.0;
    style
        .text_styles
        .insert(egui::TextStyle::Small, FontId::proportional(12.0));
    style
        .text_styles
        .insert(egui::TextStyle::Body, FontId::proportional(14.0));
    style
        .text_styles
        .insert(egui::TextStyle::Button, FontId::proportional(14.0));
    style
        .text_styles
        .insert(egui::TextStyle::Heading, FontId::proportional(20.0));
    ctx.set_style(style);
}
pub fn card(p: Palette) -> egui::Frame {
    egui::Frame::new()
        .fill(p.panel)
        .stroke(Stroke::new(1.0_f32, p.divider))
        .corner_radius(4)
        .inner_margin(20)
}
pub fn primary(text: &str, p: Palette) -> egui::Button<'_> {
    egui::Button::new(RichText::new(text).color(p.accent_text).strong())
        .fill(p.primary_fill)
        .stroke(Stroke::NONE)
        .corner_radius(4)
}
pub fn caption(ui: &mut egui::Ui, text: &str) -> egui::Response {
    ui.label(
        RichText::new(text)
            .size(12.0)
            .strong()
            .color(Palette::get(ui).muted),
    )
}
pub fn muted(ui: &mut egui::Ui, text: &str) {
    ui.label(RichText::new(text).size(13.0).color(Palette::get(ui).muted));
}
pub fn field<'a>(s: &'a mut String, hint: &str) -> egui::TextEdit<'a> {
    egui::TextEdit::singleline(s)
        .hint_text(hint)
        .desired_width(f32::INFINITY)
        .margin(egui::Margin::symmetric(11, 9))
        .min_size(Vec2::new(0.0, 40.0))
}
pub fn initials(name: &str) -> String {
    let mut result = String::new();
    for word in name.split_whitespace().take(2) {
        if let Some(c) = word.chars().next() {
            result.extend(c.to_uppercase());
        }
    }
    if result.is_empty() {
        result.push('?');
    }
    result.chars().take(2).collect()
}
pub fn avatar_radius(size: f32) -> CornerRadius {
    CornerRadius::same(((size * 0.14).round() as u8).clamp(4, 8))
}
pub fn avatar(ui: &mut egui::Ui, name: &str, id: i64, size: f32) {
    let (rect, _) = ui.allocate_exact_size(Vec2::splat(size), egui::Sense::hover());
    let p = Palette::get(ui);
    // Warm-editor identity accents; not a state signal. Distinct from the
    // selected/primary amber action. Initials remain readable in both themes.
    let hues = [
        rgb(131, 157, 106), // gruvbox aqua
        rgb(131, 165, 152), // blue/aqua
        rgb(211, 134, 155), // purple
        rgb(250, 189, 47),  // yellow
        rgb(152, 151, 26),  // subdued olive, decorative only
        p.olive,            // contrast-adjusted voice state and identity accent
    ];
    let c = hues[id.rem_euclid(hues.len() as i64) as usize];
    let base = if ui.visuals().dark_mode {
        p.raised
    } else {
        p.selected
    };
    let mix = if ui.visuals().dark_mode { 0.12 } else { 0.26 };
    let blend = |a: u8, b: u8| (f32::from(a) * (1.0 - mix) + f32::from(b) * mix).round() as u8;
    let bg = rgb(
        blend(base.r(), c.r()),
        blend(base.g(), c.g()),
        blend(base.b(), c.b()),
    );
    ui.painter().rect_filled(rect, avatar_radius(size), bg);
    ui.painter().text(
        rect.center(),
        egui::Align2::CENTER_CENTER,
        initials(name),
        FontId::proportional(size * 0.38),
        p.text,
    );
}
pub fn mark(ui: &mut egui::Ui, size: f32) {
    let (r, _) = ui.allocate_exact_size(Vec2::splat(size), egui::Sense::hover());
    let p = Palette::get(ui);
    let painter = ui.painter();

    let a = r.left() + size * 0.22;
    let b = r.right() - size * 0.22;
    let mid = r.center().y;
    let pts = vec![
        egui::pos2(a, mid),
        egui::pos2(a + size * 0.14, mid - size * 0.21),
        egui::pos2(a + size * 0.28, mid + size * 0.14),
        egui::pos2(a + size * 0.42, mid - size * 0.10),
        egui::pos2(b, mid),
    ];
    painter.add(egui::Shape::line(
        pts,
        Stroke::new((size * 0.10).max(1.7), p.brand),
    ));
}
#[derive(Debug, PartialEq, Eq)]
pub enum ComposerAction {
    Send,
    Newline,
    Ignore,
}
pub fn composer_action(enter: bool, shift: bool, control: bool, alt: bool) -> ComposerAction {
    if !enter || control || alt {
        ComposerAction::Ignore
    } else if shift {
        ComposerAction::Newline
    } else {
        ComposerAction::Send
    }
}
pub fn blocked_by_request(draft: &str, busy: bool) -> bool {
    busy && sendable(draft, false)
}
pub fn sendable(draft: &str, busy: bool) -> bool {
    !busy && !draft.trim().is_empty() && draft.len() <= 4000
}
#[cfg(test)]
mod tests {
    #[test]
    fn gruvbox_requested_base_and_action_tokens() {
        let dark = super::Palette::from_dark(true);
        let light = super::Palette::from_dark(false);
        assert_eq!(dark.bg, super::rgb(40, 40, 40));
        assert_eq!(dark.panel, super::rgb(60, 56, 54));
        assert_eq!(dark.text, super::rgb(235, 219, 178));
        assert_eq!(light.bg, super::rgb(251, 241, 199));
        assert_eq!(light.panel, super::rgb(235, 219, 178));
        assert_eq!(dark.primary_fill, super::rgb(215, 153, 33));
        assert_eq!(light.primary_fill, super::rgb(215, 153, 33));
    }
    #[test]
    fn typography_palette_has_wcag_aa_normal_text_contrast() {
        fn luminance(c: super::egui::Color32) -> f32 {
            let linear = |x: u8| {
                let v = f32::from(x) / 255.0;
                if v <= 0.04045 {
                    v / 12.92
                } else {
                    ((v + 0.055) / 1.055).powf(2.4)
                }
            };
            0.2126 * linear(c.r()) + 0.7152 * linear(c.g()) + 0.0722 * linear(c.b())
        }
        fn ratio(a: super::egui::Color32, b: super::egui::Color32) -> f32 {
            let (a, b) = (luminance(a), luminance(b));
            (a.max(b) + 0.05) / (a.min(b) + 0.05)
        }
        for dark in [true, false] {
            let p = super::Palette::from_dark(dark);
            assert!(ratio(p.text, p.bg) >= 4.5);
            assert!(ratio(p.muted, p.panel) >= 4.5);
            assert!(ratio(p.text, p.raised) >= 4.5);
            assert!(ratio(p.accent, p.selected) >= 4.5);
            assert!(ratio(p.danger, p.raised) >= 4.5);
            assert!(ratio(p.accent_text, p.primary_fill) >= 4.5);
            assert!(ratio(p.muted, p.raised) >= 4.5);
            assert!(ratio(p.muted, p.selected) >= 4.5);
            assert!(ratio(p.olive, p.bg) >= 4.5);
        }
    }
    #[test]
    fn initials_are_unicode_safe_and_bounded() {
        assert_eq!(super::initials("Night Crew"), "NC");
        assert_eq!(super::initials("Антон Кульбицкий"), "АК");
        assert_eq!(super::initials("   "), "?");
    }
    #[test]
    fn composer_send_is_only_plain_enter_and_valid_draft() {
        assert!(super::sendable("hello", false));
        assert!(!super::sendable(" \n", false));
        assert!(!super::sendable("hello", true));
        assert!(super::blocked_by_request("hello", true));
        assert!(!super::blocked_by_request(" ", true));
        assert!(!super::blocked_by_request("hello", false));
        assert!(!super::sendable(&"x".repeat(4001), false));
        assert_eq!(
            super::composer_action(true, false, false, false),
            super::ComposerAction::Send
        );
        assert_eq!(
            super::composer_action(true, true, false, false),
            super::ComposerAction::Newline
        );
        assert_eq!(
            super::composer_action(true, false, true, false),
            super::ComposerAction::Ignore
        );
    }
}
