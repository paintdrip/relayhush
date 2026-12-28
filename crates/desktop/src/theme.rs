//! Shared native Relayhush visual tokens and small interaction policies.
use eframe::egui::{self, Color32, CornerRadius, FontId, RichText, Stroke, Vec2};

#[derive(Clone, Copy)]
pub struct Palette {
    pub bg: Color32,
    pub rail: Color32,
    pub panel: Color32,
    pub raised: Color32,
    pub border: Color32,
    pub text: Color32,
    pub muted: Color32,
    pub accent: Color32,
    pub accent_text: Color32,
    pub selected: Color32,
    pub danger: Color32,
}
impl Palette {
    pub fn from_dark(dark: bool) -> Self {
        if dark {
            Self {
                bg: rgb(19, 24, 34),
                rail: rgb(14, 18, 27),
                panel: rgb(25, 32, 46),
                raised: rgb(36, 45, 62),
                border: rgb(61, 75, 96),
                text: rgb(238, 243, 250),
                muted: rgb(167, 181, 201),
                accent: rgb(112, 232, 199),
                accent_text: rgb(11, 31, 25),
                selected: rgb(31, 69, 70),
                danger: rgb(255, 154, 149),
            }
        } else {
            Self {
                bg: rgb(247, 249, 248),
                rail: rgb(226, 233, 231),
                panel: rgb(237, 242, 241),
                raised: rgb(255, 255, 255),
                border: rgb(190, 205, 202),
                text: rgb(25, 41, 40),
                muted: rgb(77, 102, 98),
                accent: rgb(10, 94, 74),
                accent_text: Color32::WHITE,
                selected: rgb(201, 232, 222),
                danger: rgb(173, 46, 46),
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
    v.window_corner_radius = CornerRadius::same(14);
    v.extreme_bg_color = p.rail;
    v.faint_bg_color = p.panel;
    v.override_text_color = Some(p.text);
    v.selection.bg_fill = p.selected;
    v.selection.stroke = Stroke::new(1.4_f32, p.accent);
    v.hyperlink_color = p.accent;
    v.error_fg_color = p.danger;
    for w in [
        &mut v.widgets.noninteractive,
        &mut v.widgets.inactive,
        &mut v.widgets.hovered,
        &mut v.widgets.active,
        &mut v.widgets.open,
    ] {
        w.corner_radius = CornerRadius::same(8);
        w.fg_stroke = Stroke::new(1.0_f32, p.text);
        w.bg_stroke = Stroke::new(1.0_f32, p.border);
        w.bg_fill = p.raised;
        w.weak_bg_fill = p.raised;
        w.expansion = 0.0;
    }
    v.widgets.noninteractive.bg_fill = p.panel;
    v.widgets.noninteractive.weak_bg_fill = p.panel;
    v.widgets.noninteractive.fg_stroke = Stroke::new(1.0_f32, p.muted);
    v.widgets.hovered.bg_fill = p.selected;
    v.widgets.hovered.weak_bg_fill = p.selected;
    v.widgets.hovered.bg_stroke = Stroke::new(1.0_f32, p.accent);
    v.widgets.active.bg_fill = p.selected;
    v.widgets.active.weak_bg_fill = p.selected;
    v.widgets.active.bg_stroke = Stroke::new(1.5_f32, p.accent);
    style.visuals = v;
    style.spacing.item_spacing = Vec2::new(8.0, 7.0);
    style.spacing.button_padding = Vec2::new(12.0, 7.0);
    style.spacing.interact_size.y = 34.0;
    style.spacing.indent = 14.0;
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
        .insert(egui::TextStyle::Heading, FontId::proportional(22.0));
    ctx.set_style(style);
}
pub fn card(p: Palette) -> egui::Frame {
    egui::Frame::new()
        .fill(p.panel)
        .stroke(Stroke::new(1.0_f32, p.border))
        .corner_radius(14)
        .inner_margin(20)
}
pub fn primary(text: &str, p: Palette) -> egui::Button<'_> {
    egui::Button::new(RichText::new(text).color(p.accent_text).strong())
        .fill(p.accent)
        .stroke(Stroke::NONE)
        .corner_radius(8)
}
pub fn subtle(text: &str) -> egui::Button<'_> {
    egui::Button::new(text).frame(false)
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
pub fn avatar(ui: &mut egui::Ui, name: &str, id: i64, size: f32) {
    let (rect, _) = ui.allocate_exact_size(Vec2::splat(size), egui::Sense::hover());
    let p = Palette::get(ui);
    let hues = [
        rgb(108, 223, 191),
        rgb(133, 181, 238),
        rgb(221, 173, 237),
        rgb(244, 193, 137),
        rgb(148, 205, 166),
    ];
    let c = hues[id.rem_euclid(hues.len() as i64) as usize];
    ui.painter().rect_filled(
        rect,
        egui::CornerRadius::same((size * 0.34) as u8),
        if ui.visuals().dark_mode {
            c.gamma_multiply(0.24)
        } else {
            c
        },
    );
    ui.painter().text(
        rect.center(),
        egui::Align2::CENTER_CENTER,
        initials(name),
        FontId::proportional(size * 0.35),
        if ui.visuals().dark_mode { c } else { p.text },
    );
}
pub fn nav_row(ui: &mut egui::Ui, text: &str, active: bool, p: Palette) -> egui::Response {
    ui.add(
        egui::Button::new(RichText::new(text).color(if active { p.accent } else { p.text }))
            .fill(if active { p.selected } else { p.panel })
            .stroke(if active {
                Stroke::new(1.0_f32, p.accent)
            } else {
                Stroke::NONE
            })
            .min_size(Vec2::new(ui.available_width(), 30.0))
            .corner_radius(8)
            .truncate(),
    )
    .on_hover_text(text)
}
pub fn danger(text: &str, p: Palette) -> egui::Button<'_> {
    egui::Button::new(RichText::new(text).color(p.danger).strong())
        .stroke(Stroke::new(1.0_f32, p.danger))
        .fill(p.raised)
}
pub fn mark(ui: &mut egui::Ui, size: f32) {
    let (r, _) = ui.allocate_exact_size(Vec2::splat(size), egui::Sense::hover());
    let p = Palette::get(ui);
    let painter = ui.painter();
    painter.rect_filled(r, CornerRadius::same((size * 0.3) as u8), p.selected);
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
    painter.add(egui::Shape::line(pts, Stroke::new(size * 0.065, p.accent)));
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
            assert!(ratio(p.accent_text, p.accent) >= 4.5);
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
