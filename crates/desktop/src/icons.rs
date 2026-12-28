//! Original compact outline glyphs. Rasterize one high-DPI alpha mask per glyph,
//! tint with the active palette, and retain egui's native image+text Button.
use crate::theme::Palette;
use eframe::egui::{self, Color32, RichText, Stroke, Vec2, Widget, WidgetText};

#[derive(Clone, Copy, Debug, Eq, Hash, PartialEq)]
#[allow(dead_code)] // Some controls are present only with the native voice feature.
pub enum Icon {
    Navigation,
    Contacts,
    Group,
    Message,
    Voice,
    Plus,
    Join,
    Invite,
    Refresh,
    Settings,
    Mic,
    MicOff,
    Headphones,
    Deafened,
    Screen,
    ScreenOff,
    Phone,
    EndCall,
    Send,
    Download,
    Copy,
    Check,
    Close,
}
#[allow(dead_code)] // Voice-state helpers are absent from text-only builds.
impl Icon {
    pub const fn microphone(muted: bool) -> Self {
        if muted { Self::MicOff } else { Self::Mic }
    }
    pub const fn headphones(deafened: bool) -> Self {
        if deafened {
            Self::Deafened
        } else {
            Self::Headphones
        }
    }
    pub const fn screen(sharing: bool) -> Self {
        if sharing {
            Self::Screen
        } else {
            Self::ScreenOff
        }
    }
}
const MASK_SIZE: usize = 64;
const SIZE: f32 = 20.0;
const ROW: f32 = 34.0;
const STROKE: f32 = 1.8;
type Point = [f32; 2];
type Segment = (Point, Point);

fn path(out: &mut Vec<Segment>, points: &[Point]) {
    out.extend(points.windows(2).map(|p| (p[0], p[1])));
}
fn arc(out: &mut Vec<Segment>, c: Point, rx: f32, ry: f32, from: f32, to: f32) {
    let steps = ((to - from).abs() * 5.0).ceil() as usize;
    let points: Vec<_> = (0..=steps)
        .map(|i| {
            let a = from + (to - from) * i as f32 / steps.max(1) as f32;
            [c[0] + rx * a.cos(), c[1] + ry * a.sin()]
        })
        .collect();
    path(out, &points);
}
fn circle(out: &mut Vec<Segment>, c: Point, r: f32) {
    arc(out, c, r, r, 0.0, std::f32::consts::TAU);
}
fn rect(out: &mut Vec<Segment>, x: f32, y: f32, w: f32, h: f32, r: f32) {
    let q = std::f32::consts::FRAC_PI_2;
    path(out, &[[x + r, y], [x + w - r, y]]);
    arc(out, [x + w - r, y + r], r, r, -q, 0.0);
    path(out, &[[x + w, y + r], [x + w, y + h - r]]);
    arc(out, [x + w - r, y + h - r], r, r, 0.0, q);
    path(out, &[[x + w - r, y + h], [x + r, y + h]]);
    arc(out, [x + r, y + h - r], r, r, q, 2.0 * q);
    path(out, &[[x, y + h - r], [x, y + r]]);
    arc(out, [x + r, y + r], r, r, 2.0 * q, 3.0 * q);
}
fn person(out: &mut Vec<Segment>, x: f32, y: f32) {
    circle(out, [x, y], 2.2);
    arc(
        out,
        [x, y + 7.0],
        4.6,
        3.4,
        std::f32::consts::PI,
        std::f32::consts::TAU,
    );
}
fn glyph(icon: Icon) -> Vec<Segment> {
    use Icon::*;
    let mut s = Vec::new();
    let q = std::f32::consts::FRAC_PI_2;
    match icon {
        Navigation => {
            rect(&mut s, 3.0, 3.5, 18.0, 17.0, 2.0);
            path(&mut s, &[[9.0, 3.5], [9.0, 20.5]]);
            path(&mut s, &[[5.0, 8.0], [7.0, 8.0]]);
            path(&mut s, &[[5.0, 12.0], [7.0, 12.0]]);
        }
        Contacts => {
            person(&mut s, 9.0, 7.5);
            arc(&mut s, [16.2, 7.7], 2.1, 2.1, -q * 1.6, q * 1.3);
            arc(&mut s, [16.6, 14.4], 4.0, 3.0, -q * 1.3, 0.0);
        }
        Group => {
            circle(&mut s, [12.0, 7.0], 2.2);
            arc(&mut s, [12.0, 15.2], 4.3, 3.1, -2.0 * q, 0.0);
            circle(&mut s, [5.6, 9.0], 1.6);
            circle(&mut s, [18.4, 9.0], 1.6);
            arc(&mut s, [5.6, 16.0], 3.1, 2.8, -2.0 * q, -q * 0.25);
            arc(&mut s, [18.4, 16.0], 3.1, 2.8, -q * 1.75, 0.0);
        }
        Message => {
            path(
                &mut s,
                &[
                    [6.0, 3.5],
                    [18.0, 3.5],
                    [20.5, 6.0],
                    [20.5, 15.5],
                    [18.0, 18.0],
                    [9.0, 18.0],
                    [4.0, 21.0],
                    [4.0, 16.0],
                    [3.5, 15.0],
                    [3.5, 6.0],
                    [6.0, 3.5],
                ],
            );
            path(&mut s, &[[7.0, 9.0], [17.0, 9.0]]);
            path(&mut s, &[[7.0, 13.0], [14.5, 13.0]]);
        }
        Voice | Headphones | Deafened => {
            arc(&mut s, [12.0, 12.0], 8.0, 8.0, -2.0 * q, 0.0);
            rect(&mut s, 3.2, 11.0, 4.0, 7.0, 1.3);
            rect(&mut s, 16.8, 11.0, 4.0, 7.0, 1.3);
            if icon == Voice {
                path(
                    &mut s,
                    &[[11.0, 12.0], [11.0, 15.5], [13.0, 15.5], [13.0, 10.5]],
                );
            }
        }
        Plus => {
            path(&mut s, &[[12.0, 5.0], [12.0, 19.0]]);
            path(&mut s, &[[5.0, 12.0], [19.0, 12.0]]);
        }
        Join => {
            path(
                &mut s,
                &[[13.0, 4.0], [19.5, 4.0], [19.5, 20.0], [13.0, 20.0]],
            );
            path(&mut s, &[[3.5, 12.0], [15.0, 12.0]]);
            path(&mut s, &[[10.5, 7.5], [15.0, 12.0], [10.5, 16.5]]);
        }
        Invite => {
            person(&mut s, 8.5, 7.0);
            path(&mut s, &[[18.0, 8.5], [18.0, 15.5]]);
            path(&mut s, &[[14.5, 12.0], [21.5, 12.0]]);
        }
        Refresh => {
            arc(&mut s, [12.0, 12.0], 7.8, 7.8, -2.5, -0.15);
            arc(&mut s, [12.0, 12.0], 7.8, 7.8, 0.65, 3.0);
            path(&mut s, &[[19.9, 5.3], [19.9, 10.5], [15.0, 10.5]]);
            path(&mut s, &[[4.1, 18.7], [4.1, 13.5], [9.0, 13.5]]);
        }
        Settings => {
            circle(&mut s, [12.0, 12.0], 3.0);
            circle(&mut s, [12.0, 12.0], 7.0);
            for i in 0..8 {
                let a = i as f32 * std::f32::consts::TAU / 8.0;
                path(
                    &mut s,
                    &[
                        [12.0 + 7.0 * a.cos(), 12.0 + 7.0 * a.sin()],
                        [12.0 + 9.4 * a.cos(), 12.0 + 9.4 * a.sin()],
                    ],
                );
            }
        }
        Mic | MicOff => {
            rect(&mut s, 9.0, 3.0, 6.0, 11.0, 3.0);
            arc(&mut s, [12.0, 11.5], 7.0, 6.0, 0.0, std::f32::consts::PI);
            path(&mut s, &[[12.0, 17.5], [12.0, 21.0]]);
            path(&mut s, &[[8.0, 21.0], [16.0, 21.0]]);
        }
        Screen | ScreenOff => {
            rect(&mut s, 3.0, 4.5, 18.0, 13.0, 2.0);
            path(&mut s, &[[12.0, 17.5], [12.0, 21.0]]);
            path(&mut s, &[[8.0, 21.0], [16.0, 21.0]]);
        }
        Phone | EndCall => {
            path(
                &mut s,
                &[
                    [4.5, 6.0],
                    [7.5, 3.5],
                    [11.0, 8.0],
                    [8.6, 10.5],
                    [10.0, 14.0],
                    [14.0, 15.4],
                    [16.7, 13.0],
                    [21.0, 16.5],
                    [18.2, 20.0],
                    [14.5, 19.5],
                    [8.0, 15.7],
                    [4.4, 9.2],
                    [4.5, 6.0],
                ],
            );
        }
        Send => {
            path(
                &mut s,
                &[
                    [3.0, 11.0],
                    [21.0, 3.5],
                    [14.0, 21.0],
                    [10.8, 13.5],
                    [3.0, 11.0],
                ],
            );
            path(&mut s, &[[10.8, 13.5], [21.0, 3.5]]);
        }
        Download => {
            path(&mut s, &[[12.0, 3.0], [12.0, 15.0]]);
            path(&mut s, &[[7.0, 10.0], [12.0, 15.0], [17.0, 10.0]]);
            path(
                &mut s,
                &[[4.0, 15.0], [4.0, 20.0], [20.0, 20.0], [20.0, 15.0]],
            );
        }
        Copy => {
            rect(&mut s, 7.0, 7.0, 13.5, 13.5, 2.0);
            path(
                &mut s,
                &[
                    [4.0, 16.5],
                    [3.5, 15.0],
                    [3.5, 5.5],
                    [5.5, 3.5],
                    [15.0, 3.5],
                    [16.0, 4.5],
                ],
            );
        }
        Check => path(&mut s, &[[5.0, 12.0], [10.0, 17.0], [20.0, 7.0]]),
        Close => {
            path(&mut s, &[[6.0, 6.0], [18.0, 18.0]]);
            path(&mut s, &[[18.0, 6.0], [6.0, 18.0]]);
        }
    }
    if matches!(icon, MicOff | Deafened | ScreenOff | EndCall) {
        path(&mut s, &[[3.0, 3.0], [21.0, 21.0]]);
    }
    s
}
fn distance(p: Point, (a, b): Segment) -> f32 {
    let ab = [b[0] - a[0], b[1] - a[1]];
    let ap = [p[0] - a[0], p[1] - a[1]];
    let scale = ((ap[0] * ab[0] + ap[1] * ab[1]) / (ab[0] * ab[0] + ab[1] * ab[1]).max(0.001))
        .clamp(0.0, 1.0);
    (ap[0] - scale * ab[0]).hypot(ap[1] - scale * ab[1])
}
fn raster(icon: Icon) -> egui::ColorImage {
    let mut segments = glyph(icon);
    // Equal optical span and centered baselines, with a consistent stroke.
    let mut lo = [24.0_f32; 2];
    let mut hi = [0.0_f32; 2];
    for (a, b) in &segments {
        for p in [a, b] {
            for axis in 0..2 {
                lo[axis] = lo[axis].min(p[axis]);
                hi[axis] = hi[axis].max(p[axis]);
            }
        }
    }
    let scale = 19.5 / (hi[0] - lo[0]).max(hi[1] - lo[1]);
    for (a, b) in &mut segments {
        for p in [a, b] {
            for axis in 0..2 {
                p[axis] = (p[axis] - (lo[axis] + hi[axis]) * 0.5) * scale + 12.0;
            }
        }
    }
    let mut image = egui::ColorImage::new([MASK_SIZE, MASK_SIZE], Color32::TRANSPARENT);
    let pixel = 24.0 / MASK_SIZE as f32;
    let half = STROKE * 24.0 / SIZE / 2.0;
    for y in 0..MASK_SIZE {
        for x in 0..MASK_SIZE {
            let p = [(x as f32 + 0.5) * pixel, (y as f32 + 0.5) * pixel];
            let d = segments
                .iter()
                .map(|s| distance(p, *s))
                .fold(f32::INFINITY, f32::min);
            let a = ((half + pixel * 0.5 - d) / pixel).clamp(0.0, 1.0);
            image.pixels[y * MASK_SIZE + x] =
                Color32::from_rgba_unmultiplied(255, 255, 255, (a * 255.0).round() as u8);
        }
    }
    image
}
fn image(ui: &egui::Ui, icon: Icon, color: Color32) -> egui::Image<'static> {
    let ctx = ui.ctx();
    let id = egui::Id::new(("relayhush-outline-v2", icon));
    let existing = ctx.data(|d| d.get_temp::<egui::TextureHandle>(id));
    let texture = existing.unwrap_or_else(|| {
        let t = ctx.load_texture(
            format!("relayhush-outline-{icon:?}"),
            raster(icon),
            egui::TextureOptions::LINEAR,
        );
        ctx.data_mut(|d| d.insert_temp(id, t.clone()));
        t
    });
    egui::Image::new((texture.id(), Vec2::splat(SIZE))).tint(color)
}
pub struct Action(egui::Button<'static>);
impl Action {
    pub fn min_size(self, size: Vec2) -> Self {
        Self(self.0.min_size(Vec2::new(size.x, size.y.max(ROW))))
    }
}
impl Widget for Action {
    fn ui(self, ui: &mut egui::Ui) -> egui::Response {
        let response = self.0.ui(ui);
        crate::motion::decorate(ui, &response);
        response
    }
}
pub fn button(ui: &egui::Ui, icon: Icon, text: impl Into<WidgetText>) -> Action {
    let p = Palette::get(ui);
    Action(
        egui::Button::image_and_text(image(ui, icon, p.muted), text)
            .fill(p.panel)
            .stroke(Stroke::NONE)
            .corner_radius(4)
            .min_size(Vec2::new(0.0, ROW)),
    )
}
pub fn subtle(ui: &egui::Ui, icon: Icon, text: impl Into<WidgetText>) -> Action {
    let p = Palette::get(ui);
    Action(
        egui::Button::image_and_text(image(ui, icon, p.muted), text)
            .frame(false)
            .min_size(Vec2::new(0.0, ROW)),
    )
}
pub fn primary(ui: &egui::Ui, icon: Icon, text: &str, p: Palette) -> Action {
    Action(
        egui::Button::image_and_text(
            image(ui, icon, p.accent_text),
            RichText::new(text).color(p.accent_text).strong(),
        )
        .fill(p.primary_fill)
        .stroke(Stroke::NONE)
        .corner_radius(4)
        .min_size(Vec2::new(0.0, ROW)),
    )
}
pub fn danger(ui: &egui::Ui, icon: Icon, text: &str, p: Palette) -> Action {
    Action(
        egui::Button::image_and_text(
            image(ui, icon, p.danger),
            RichText::new(text).color(p.danger).strong(),
        )
        .stroke(Stroke::new(1.0_f32, p.danger))
        .fill(p.panel)
        .corner_radius(4)
        .min_size(Vec2::new(0.0, ROW)),
    )
}
pub fn nav_row(
    ui: &mut egui::Ui,
    icon: Icon,
    text: &str,
    active: bool,
    p: Palette,
) -> egui::Response {
    let color = if active { p.accent } else { p.muted };
    ui.add(Action(
        egui::Button::image_and_text(
            image(ui, icon, color),
            RichText::new(text).color(if active { p.accent } else { p.text }),
        )
        .fill(if active { p.selected } else { p.panel })
        .stroke(Stroke::NONE)
        .min_size(Vec2::new(ui.available_width(), ROW))
        .corner_radius(4)
        .truncate(),
    ))
    .on_hover_text(text)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn own_glyphs_are_bounded_antialiased_and_distinct() {
        for icon in [
            Icon::Navigation,
            Icon::Contacts,
            Icon::Group,
            Icon::Message,
            Icon::Voice,
            Icon::Plus,
            Icon::Join,
            Icon::Invite,
            Icon::Refresh,
            Icon::Settings,
            Icon::Mic,
            Icon::MicOff,
            Icon::Headphones,
            Icon::Deafened,
            Icon::Screen,
            Icon::ScreenOff,
            Icon::Phone,
            Icon::EndCall,
            Icon::Send,
            Icon::Download,
            Icon::Copy,
            Icon::Check,
            Icon::Close,
        ] {
            let image = raster(icon);
            assert_eq!(image.size, [MASK_SIZE, MASK_SIZE]);
            assert!(image.pixels.iter().any(|p| p.a() == 255));
            assert!(image.pixels.iter().any(|p| p.a() > 0 && p.a() < 255));
            assert!(image.pixels.iter().filter(|p| p.a() == 0).count() > MASK_SIZE * MASK_SIZE / 2);
            let ink: Vec<_> = image
                .pixels
                .iter()
                .enumerate()
                .filter(|(_, p)| p.a() > 127)
                .map(|(i, _)| (i % MASK_SIZE, i / MASK_SIZE))
                .collect();
            for axis in [0, 1] {
                let coord = |p: &(usize, usize)| if axis == 0 { p.0 } else { p.1 };
                let min = ink.iter().map(coord).min().unwrap();
                let max = ink.iter().map(coord).max().unwrap();
                assert!(min > 0 && max < MASK_SIZE - 1);
                assert!((min + max).abs_diff(MASK_SIZE - 1) <= 2);
            }
        }
        for (on, off) in [
            (Icon::Mic, Icon::MicOff),
            (Icon::Headphones, Icon::Deafened),
            (Icon::Screen, Icon::ScreenOff),
            (Icon::Phone, Icon::EndCall),
        ] {
            assert_ne!(
                raster(on).pixels,
                raster(off).pixels,
                "off must differ by shape not color"
            );
        }
        assert_eq!(Icon::microphone(true), Icon::MicOff);
        assert_eq!(Icon::headphones(true), Icon::Deafened);
        assert_eq!(Icon::screen(false), Icon::ScreenOff);
    }
    fn luminance(c: Color32) -> f32 {
        let f = |v: u8| {
            let x = v as f32 / 255.0;
            if x <= 0.04045 {
                x / 12.92
            } else {
                ((x + 0.055) / 1.055).powf(2.4)
            }
        };
        0.2126 * f(c.r()) + 0.7152 * f(c.g()) + 0.0722 * f(c.b())
    }
    fn contrast(a: Color32, b: Color32) -> f32 {
        let (a, b) = (luminance(a), luminance(b));
        (a.max(b) + 0.05) / (a.min(b) + 0.05)
    }
    #[test]
    fn icons_have_non_text_contrast_in_both_themes() {
        for dark in [true, false] {
            let p = Palette::from_dark(dark);
            for background in [p.raised, p.panel, p.selected] {
                assert!(contrast(p.muted, background) >= 3.0);
            }
            assert!(contrast(p.accent, p.selected) >= 3.0);
            assert!(contrast(p.accent_text, p.primary_fill) >= 3.0);
        }
    }
}
