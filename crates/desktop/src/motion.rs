//! Small motion policy for native controls. No idle animation or network polling.
use eframe::egui::{self, Color32, CornerRadius, Stroke, StrokeKind, Vec2};
use std::time::Duration;

const INTERACTION_SECONDS: f32 = 0.12;
const PENDING_FRAME: Duration = Duration::from_millis(80);

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum LoadingVisual {
    None,
    Indicator,
    Skeleton,
}
/// A populated collection stays visible even during a refresh. An error is not loading.
pub fn loading_visual(pending: bool, empty: bool, failed: bool) -> LoadingVisual {
    if !pending || failed {
        LoadingVisual::None
    } else if empty {
        LoadingVisual::Skeleton
    } else {
        LoadingVisual::Indicator
    }
}
/// Skeletons and pending indicators can be static. No repeating timer outside actual pending UI.
pub fn pending_interval(pending: bool, reduced: bool) -> Option<Duration> {
    (pending && !reduced).then_some(PENDING_FRAME)
}
pub fn interaction_seconds(reduced: bool) -> f32 {
    if reduced { 0.0 } else { INTERACTION_SECONDS }
}
fn key() -> egui::Id {
    egui::Id::new("relayhush-reduced-motion")
}
pub fn reduced(ctx: &egui::Context) -> bool {
    ctx.data(|d| d.get_temp::<bool>(key())).unwrap_or(false)
}
pub fn set_reduced(ctx: &egui::Context, value: bool) {
    ctx.data_mut(|d| d.insert_temp(key(), value));
    ctx.style_mut(|s| s.animation_time = interaction_seconds(value));
    if value {
        ctx.clear_animations();
    }
}
fn alpha(c: Color32, factor: f32) -> Color32 {
    Color32::from_rgba_unmultiplied(
        c.r(),
        c.g(),
        c.b(),
        (factor.clamp(0.0, 1.0) * 255.0).round() as u8,
    )
}
/// Retain the native Button's text, keyboard focus, response and hover treatment;
/// add only a subtle short transition over its existing border.
pub fn decorate(ui: &egui::Ui, response: &egui::Response) {
    if !response.enabled() {
        return;
    }
    let reduced = reduced(ui.ctx());
    let hover = response.hovered() || response.has_focus();
    let pressed = response.is_pointer_button_down_on();
    let factor = |id, current| {
        if reduced {
            if current { 1.0 } else { 0.0 }
        } else {
            ui.ctx().animate_bool_with_time(
                response.id.with(id),
                current,
                interaction_seconds(false),
            )
        }
    };
    let h = factor("outline-hover", hover);
    let p = factor("outline-press", pressed);
    if h <= 0.0 && p <= 0.0 {
        return;
    }
    let color = crate::theme::Palette::get(ui).accent;
    let emphasis = if response.has_focus() {
        0.9
    } else {
        0.40 * h + 0.35 * p
    };
    ui.painter().rect_stroke(
        response.rect.shrink(1.0),
        CornerRadius::same(4),
        Stroke::new(
            if response.has_focus() {
                2.0
            } else {
                1.0 + 0.4 * p
            },
            alpha(color, emphasis),
        ),
        StrokeKind::Inside,
    );
}

/// Visible localized text plus small dots. Motion is sampled from egui's visual clock,
/// not a wall-clock thread. A stopped/faded request has no repeating animation.
pub fn spinner(ui: &mut egui::Ui) {
    let reduced = reduced(ui.ctx());
    let (r, _) = ui.allocate_exact_size(Vec2::new(25.0, 14.0), egui::Sense::hover());
    let c = crate::theme::Palette::get(ui).accent;
    let time = ui.input(|i| i.time) as f32;
    for i in 0..3 {
        let phase = time * 5.0 - i as f32 * 0.85;
        let opacity = if reduced {
            0.8
        } else {
            0.48 + 0.38 * (phase.sin() + 1.0) * 0.5
        };
        ui.painter().circle_filled(
            r.left_center() + Vec2::new(4.0 + 8.0 * i as f32, 0.0),
            2.6,
            alpha(c, opacity),
        );
    }
    if let Some(after) = pending_interval(true, reduced) {
        ui.ctx().request_repaint_after(after);
    }
}
pub fn indicator(ui: &mut egui::Ui, label: &str) {
    ui.horizontal(|ui| {
        spinner(ui);
        crate::theme::muted(ui, label);
    });
}
/// Bounded placeholder rows laid out as messages or list items, never fake real data.
pub fn skeleton(ui: &mut egui::Ui, label: &str, rows: usize) {
    indicator(ui, label);
    let p = crate::theme::Palette::get(ui);
    let width = ui.available_width().min(420.0);
    if width < 72.0 {
        return;
    }
    for i in 0..rows.min(3) {
        let (r, _) = ui.allocate_exact_size(Vec2::new(width, 28.0), egui::Sense::hover());
        let painter = ui.painter();
        painter.circle_filled(r.left_center() + Vec2::new(13.0, 0.0), 10.0, p.border);
        let x = r.left() + 29.0;
        painter.rect_filled(
            egui::Rect::from_min_size(
                egui::pos2(x, r.top() + 4.0),
                Vec2::new((width - 35.0) * (0.38 + i as f32 * 0.07), 7.0),
            ),
            3,
            p.border,
        );
        painter.rect_filled(
            egui::Rect::from_min_size(
                egui::pos2(x, r.top() + 16.0),
                Vec2::new((width - 35.0) * (0.82 - i as f32 * 0.1), 5.0),
            ),
            2,
            p.raised,
        );
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn placeholders_follow_real_pending_and_empty_state() {
        assert_eq!(loading_visual(true, true, false), LoadingVisual::Skeleton);
        assert_eq!(loading_visual(true, false, false), LoadingVisual::Indicator);
        assert_eq!(loading_visual(false, true, false), LoadingVisual::None);
        assert_eq!(loading_visual(true, true, true), LoadingVisual::None);
    }
    #[test]
    fn reduced_motion_and_idle_have_no_recurring_timer() {
        assert_eq!(interaction_seconds(false), 0.12);
        assert_eq!(interaction_seconds(true), 0.0);
        assert_eq!(pending_interval(false, false), None);
        assert_eq!(pending_interval(true, true), None);
        assert_eq!(
            pending_interval(true, false),
            Some(Duration::from_millis(80))
        );
        let ctx = egui::Context::default();
        set_reduced(&ctx, true);
        assert!(reduced(&ctx));
        assert_eq!(ctx.style().animation_time, 0.0);
        set_reduced(&ctx, false);
        assert_eq!(ctx.style().animation_time, 0.12);
    }
}
