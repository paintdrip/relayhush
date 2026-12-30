//! Local-only per-remote mixer. Never stores tokens, names, raw media or sends settings to the server.
use relayhush_desktop::Endpoint;
use serde::{Deserialize, Serialize};

const MAX_SAVED_MIXES: usize = 256;
#[cfg(feature = "voice")]
pub const STORAGE_KEY: &str = "relayhush-participant-mixes-v1";

#[derive(Clone, Copy, PartialEq, Eq, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct Mix {
    pub voice_gain: u8,
    pub voice_muted: bool,
    pub stream_gain: u8,
    pub stream_muted: bool,
}
impl Default for Mix {
    fn default() -> Self {
        Self {
            voice_gain: 100,
            voice_muted: false,
            stream_gain: 100,
            stream_muted: false,
        }
    }
}
#[derive(Clone, Copy)]
pub enum Source {
    Voice,
    Stream,
}
impl Mix {
    fn clamped(mut self) -> Self {
        self.voice_gain = self.voice_gain.min(100);
        self.stream_gain = self.stream_gain.min(100);
        self
    }
    pub fn set_lane(&mut self, source: Source, gain: u8, muted: bool) {
        match source {
            Source::Voice => {
                self.voice_gain = gain.min(100);
                self.voice_muted = muted;
            }
            Source::Stream => {
                self.stream_gain = gain.min(100);
                self.stream_muted = muted;
            }
        }
    }
}

#[cfg(any(test, feature = "voice"))]
pub fn remote_user(identity: &str) -> Option<i64> {
    relayhush_core::sfu_member_identity(identity).map(|(id, _)| id)
}
#[derive(Clone, PartialEq, Eq, Debug, Serialize, Deserialize)]
pub struct MixScope {
    origin: String,
    local: i64,
}
impl MixScope {
    pub fn new(origin: &str, local: i64) -> Option<Self> {
        if local <= 0 {
            return None;
        }
        let origin = Endpoint::parse(origin).ok()?.origin().to_owned();
        if origin.len() > 512 {
            return None;
        }
        Some(Self { origin, local })
    }
    fn valid_remote(&self, user: i64) -> bool {
        user > 0 && user != self.local
    }
}
#[derive(Clone, Serialize, Deserialize)]
struct Entry {
    scope: MixScope,
    remote: i64,
    mix: Mix,
}
#[derive(Default, Serialize, Deserialize)]
#[serde(default)]
pub struct ParticipantMixer {
    entries: Vec<Entry>,
}
impl ParticipantMixer {
    pub fn get(&self, scope: &MixScope, remote: i64) -> Mix {
        self.entries
            .iter()
            .rev()
            .find(|e| e.remote == remote && &e.scope == scope)
            .map_or_else(Mix::default, |e| e.mix.clamped())
    }
    pub fn set(&mut self, scope: &MixScope, remote: i64, wanted: Mix) -> bool {
        if !scope.valid_remote(remote) {
            return false;
        }
        let wanted = wanted.clamped();
        self.entries
            .retain(|e| &e.scope != scope || e.remote != remote);
        if wanted != Mix::default() {
            self.entries.push(Entry {
                scope: scope.clone(),
                remote,
                mix: wanted,
            });
            if self.entries.len() > MAX_SAVED_MIXES {
                self.entries.drain(..self.entries.len() - MAX_SAVED_MIXES);
            }
        }
        true
    }
    #[cfg(feature = "voice")]
    pub fn initial(&self, scope: &MixScope) -> Vec<(String, relayhush_media::ParticipantMix)> {
        self.entries
            .iter()
            .filter(|e| &e.scope == scope && scope.valid_remote(e.remote))
            .map(|e| (format!("user-{}", e.remote), e.mix.clamped().into()))
            .collect()
    }
    pub fn checked(self) -> Self {
        let mut clean = Self::default();
        for entry in self
            .entries
            .into_iter()
            .rev()
            .take(MAX_SAVED_MIXES)
            .collect::<Vec<_>>()
            .into_iter()
            .rev()
        {
            if let Some(scope) = MixScope::new(&entry.scope.origin, entry.scope.local) {
                clean.set(&scope, entry.remote, entry.mix);
            }
        }
        clean
    }
}

#[cfg(feature = "voice")]
impl From<Mix> for relayhush_media::ParticipantMix {
    fn from(value: Mix) -> Self {
        Self {
            voice_gain: value.voice_gain,
            voice_muted: value.voice_muted,
            stream_gain: value.stream_gain,
            stream_muted: value.stream_muted,
        }
    }
}

#[cfg(any(test, feature = "voice"))]
use eframe::egui;
#[cfg(any(test, feature = "voice"))]
use relayhush_desktop::{tr, tr_format};

#[cfg(any(test, feature = "voice"))]
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum StreamAudio {
    /// No source is published (including personal calls, where it is unsupported).
    Absent,
    /// The source exists, but the listener has not explicitly opted to receive it.
    Available,
    Listening,
    Starting,
    Stopping,
    StopFailed,
    Busy,
}

/// One native consent/cancellation affordance shared by the popup and screen/audition panel.
#[cfg(any(test, feature = "voice"))]
pub fn stream_action_button(ui: &mut egui::Ui, status: StreamAudio) -> Option<bool> {
    use crate::theme;
    match status {
        StreamAudio::Available => ui
            .button(tr("Listen to stream sound", "Слушать звук трансляции"))
            .clicked()
            .then_some(true),
        StreamAudio::Listening => ui
            .button(tr(
                "Stop listening to stream sound",
                "Остановить прослушивание трансляции",
            ))
            .clicked()
            .then_some(false),
        StreamAudio::Starting => {
            theme::muted(
                ui,
                tr("Starting stream sound…", "Подключение звука трансляции…"),
            );
            ui.button(tr("Cancel stream listening", "Отменить прослушивание"))
                .clicked()
                .then_some(false)
        }
        StreamAudio::Stopping => {
            theme::muted(
                ui,
                tr("Stopping stream sound…", "Остановка звука трансляции…"),
            );
            None
        }
        StreamAudio::StopFailed => {
            ui.colored_label(
                theme::Palette::get(ui).danger,
                tr(
                    "Stream stop not confirmed",
                    "Остановка звука не подтверждена",
                ),
            );
            ui.button(tr("Retry stop", "Повторить остановку"))
                .clicked()
                .then_some(false)
        }
        StreamAudio::Busy => {
            theme::muted(
                ui,
                tr(
                    "Another stream action is pending.",
                    "Ожидается действие с другой трансляцией.",
                ),
            );
            None
        }
        StreamAudio::Absent => None,
    }
}

/// Native widget data is derived only from actual authorized roster snapshots.
/// The backend supplies confirmed state; pending commands do not overwrite it.
#[cfg(any(test, feature = "voice"))]
#[derive(Clone, Copy)]
pub struct MixerView<'a> {
    pub name: &'a str,
    pub remote: i64,
    pub mix: Mix,
    pub stream: StreamAudio,
    pub deafened: bool,
    pub ready: bool,
    pub gain_supported: bool,
    pub pending: bool,
    pub above: bool,
}

#[cfg(any(test, feature = "voice"))]
#[derive(Default, Debug, Clone, Copy, PartialEq, Eq)]
pub struct MixerIntent {
    pub mix: Option<Mix>,
    /// A separately explicit user selection, not implied by volume/mute edits.
    pub listen: Option<bool>,
}
/// Explicit anchored popup rather than hover-opening a modal. The always-visible
/// labeled button is discoverable by keyboard, mouse, and right click.
/// Returns a user-intended edit; callers must dispatch/confirm on the receiver.
#[cfg(any(test, feature = "voice"))]
pub fn controls(ui: &mut egui::Ui, view: MixerView<'_>) -> Option<MixerIntent> {
    use crate::{
        icons::{self, Icon},
        theme,
    };
    let label = tr("Sound", "Звук");
    let button = ui
        .add(icons::subtle(ui, Icon::Headphones, label))
        .on_hover_text(tr_format!(
            "Local volume for {}",
            "Локальная громкость: {}",
            view.name
        ));
    let popup = ui.make_persistent_id(("participant-mix", view.remote));
    let draft_id = popup.with("draft");
    if button.clicked() || button.secondary_clicked() {
        ui.memory_mut(|m| m.toggle_popup(popup));
        ui.data_mut(|d| d.remove::<Mix>(draft_id));
    }
    let mut requested = MixerIntent::default();
    egui::popup::popup_above_or_below_widget(
        ui,
        popup,
        &button,
        if view.above {
            egui::AboveOrBelow::Above
        } else {
            egui::AboveOrBelow::Below
        },
        egui::popup::PopupCloseBehavior::CloseOnClickOutside,
        |ui| {
            ui.set_min_width(245.0);
            ui.set_max_width(315.0);
            ui.horizontal(|ui| {
                ui.add(
                    egui::Label::new(egui::RichText::new(view.name).size(16.0).strong()).truncate(),
                );
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if ui
                        .add(icons::subtle(ui, Icon::Close, tr("Close", "Закрыть")))
                        .clicked()
                    {
                        ui.memory_mut(|m| m.close_popup());
                    }
                });
            });
            theme::muted(
                ui,
                tr("Only on your computer", "Только на вашем компьютере"),
            );
            if view.deafened {
                theme::muted(
                    ui,
                    tr(
                        "All call audio is off. These levels apply when you listen again.",
                        "Общий звук выключен. Эти уровни применятся, когда вы снова включите звук.",
                    ),
                );
            }
            if !view.ready {
                theme::muted(
                    ui,
                    tr(
                        "Participant mixing is unavailable for this receiver.",
                        "Личный микшер недоступен для этого приёмника.",
                    ),
                );
                return;
            }
            // Draft lives only during a native mouse drag, so UI events don't enqueue
            // dozens of worker commands. Keyboard steps and mute commit immediately.
            let mut draft = ui.data(|d| d.get_temp::<Mix>(draft_id)).unwrap_or(view.mix);
            let mut dragging = false;
            let mut commit = false;
            ui.add_enabled_ui(!view.pending, |ui| {
                ui.separator();
                lane(
                    ui,
                    &mut draft,
                    Source::Voice,
                    view.gain_supported,
                    &mut dragging,
                    &mut commit,
                );
                ui.separator();
                if view.stream == StreamAudio::Absent {
                    theme::caption(ui, tr("Stream sound", "Звук трансляции"));
                    theme::muted(
                        ui,
                        tr(
                            "No stream audio is available.",
                            "Звука трансляции сейчас нет.",
                        ),
                    );
                } else {
                    lane(
                        ui,
                        &mut draft,
                        Source::Stream,
                        view.gain_supported,
                        &mut dragging,
                        &mut commit,
                    );
                }
            });
            // A pending gain worker command must NEVER disable the receiver stop.
            if view.stream != StreamAudio::Absent {
                requested.listen = stream_action_button(ui, view.stream);
                if view.stream == StreamAudio::Available {
                    theme::muted(
                        ui,
                        tr(
                            "Changing volume does not start listening.",
                            "Изменение громкости не включает прослушивание.",
                        ),
                    );
                }
            }
            if !view.gain_supported {
                theme::muted(
                    ui,
                    tr(
                        "Volume requires the reviewed native receiver. Saved intermediate levels stay silent on unsupported builds.",
                        "Громкость требует проверенного нативного приёмника. Сохранённые промежуточные уровни остаются без звука в неподдерживаемой сборке.",
                    ),
                );
            }
            if view.pending {
                theme::muted(ui, tr("Applying…", "Применение…"));
            } else if commit && draft != view.mix {
                requested.mix = Some(draft);
            }
            if dragging && !commit {
                ui.data_mut(|d| d.insert_temp(draft_id, draft));
            } else {
                ui.data_mut(|d| d.remove::<Mix>(draft_id));
            }
            if ui.input_mut(|input| input.consume_key(egui::Modifiers::NONE, egui::Key::Escape)) {
                ui.memory_mut(|m| m.close_popup());
            }
        },
    );
    (requested != MixerIntent::default()).then_some(requested)
}

#[cfg(any(test, feature = "voice"))]
fn parse_percent(value: &str) -> Option<u8> {
    if value.is_empty() || !value.chars().all(|c| c.is_ascii_digit()) {
        return None;
    }
    value.parse::<u16>().ok().map(|n| n.min(100) as u8)
}
#[cfg(any(test, feature = "voice"))]
fn lane(
    ui: &mut egui::Ui,
    mix: &mut Mix,
    source: Source,
    gain_supported: bool,
    dragging: &mut bool,
    commit: &mut bool,
) {
    use crate::theme;
    let (label, mut gain, mut muted, mute_label) = match source {
        Source::Voice => (
            tr("Participant volume", "Громкость участника"),
            mix.voice_gain,
            mix.voice_muted,
            tr("Mute participant", "Выключить звук участника"),
        ),
        Source::Stream => (
            tr("Stream volume", "Громкость трансляции"),
            mix.stream_gain,
            mix.stream_muted,
            tr("Mute stream", "Выключить звук трансляции"),
        ),
    };
    let caption = theme::caption(ui, label);
    let numeric_id = caption.id.with("editable-percent");
    let mut numeric = ui
        .data(|d| d.get_temp::<String>(numeric_id))
        .unwrap_or_else(|| gain.to_string());
    let (slider, number) = ui
        .horizontal(|ui| {
            ui.spacing_mut().slider_width = 130.0;
            let slider = ui
                .add_enabled(
                    gain_supported,
                    egui::Slider::new(&mut gain, 0..=100).show_value(false),
                )
                .labelled_by(caption.id);
            let number = ui
                .add_enabled(
                    gain_supported,
                    egui::TextEdit::singleline(&mut numeric)
                        .id(numeric_id)
                        .desired_width(46.0)
                        .char_limit(3)
                        .margin(egui::Margin::symmetric(8, 5))
                        .min_size(egui::vec2(48.0, 32.0)),
                )
                .labelled_by(caption.id);
            ui.label("%");
            (slider, number)
        })
        .inner;
    if number.changed() {
        numeric.retain(|c| c.is_ascii_digit());
    }
    let enter = number.has_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
    let done = number.lost_focus() || enter;
    let cancelled = ui.input(|i| i.key_pressed(egui::Key::Escape));
    let slider_changed = slider.changed();
    if done && !cancelled && !slider_changed && !slider.dragged() {
        if let Some(value) = parse_percent(&numeric) {
            gain = value;
            *commit = true;
        }
        ui.memory_mut(|m| m.surrender_focus(numeric_id));
    }
    if number.has_focus() && !done && !cancelled {
        ui.data_mut(|d| d.insert_temp(numeric_id, numeric));
    } else {
        ui.data_mut(|d| d.remove::<String>(numeric_id));
    }
    *dragging |= slider.dragged();
    *commit |= slider.drag_stopped() || (slider_changed && !slider.dragged());
    if ui.checkbox(&mut muted, mute_label).changed() {
        *commit = true;
    }
    mix.set_lane(source, gain, muted);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_canonical_positive_server_user_identity_is_accepted() {
        assert_eq!(remote_user("user-42"), Some(42));
        assert_eq!(
            remote_user("user-42.0123456789abcdef0123456789abcdef"),
            Some(42)
        );
        assert_eq!(remote_user("user-42.invalid"), None);
        for invalid in [
            "user-0",
            "user--1",
            "user-01",
            "user-+1",
            "someone",
            "user-9223372036854775808",
        ] {
            assert_eq!(remote_user(invalid), None);
        }
    }
    #[test]
    fn settings_are_scoped_by_origin_account_and_peer() {
        let mut mixes = ParticipantMixer::default();
        let a = MixScope::new("https://one.example", 1).unwrap();
        let b = MixScope::new("https://two.example", 1).unwrap();
        let c = MixScope::new("https://one.example", 2).unwrap();
        let desired = Mix {
            voice_gain: 42,
            voice_muted: true,
            stream_gain: 17,
            stream_muted: false,
        };
        assert!(mixes.set(&a, 7, desired));
        assert_eq!(mixes.get(&a, 7), desired);
        assert_eq!(mixes.get(&a, 8), Mix::default());
        assert_eq!(mixes.get(&b, 7), Mix::default());
        assert_eq!(mixes.get(&c, 7), Mix::default());
        assert!(!mixes.set(&a, 1, desired));
        assert!(MixScope::new("http://one.example", 1).is_none());
        assert!(MixScope::new("https://one.example", 0).is_none());
        let encoded = serde_json::to_string(&mixes).unwrap();
        let restored = serde_json::from_str::<ParticipantMixer>(&encoded)
            .unwrap()
            .checked();
        assert_eq!(restored.get(&a, 7), desired);
    }

    #[test]
    fn clamped_bounded_and_reset_removes_entry() {
        let mut mixes = ParticipantMixer::default();
        let a = MixScope::new("https://one.example", 1).unwrap();
        for id in 2..400 {
            mixes.set(
                &a,
                id,
                Mix {
                    voice_gain: 255,
                    stream_gain: 200,
                    voice_muted: true,
                    stream_muted: false,
                },
            );
        }
        assert_eq!(mixes.entries.len(), 256);
        assert_eq!(mixes.get(&a, 2), Mix::default());
        assert_eq!(
            mixes.get(&a, 399),
            Mix {
                voice_gain: 100,
                stream_gain: 100,
                voice_muted: true,
                stream_muted: false
            }
        );
        mixes.set(&a, 399, Mix::default());
        assert_eq!(mixes.entries.len(), 255);
        assert_eq!(mixes.get(&a, 399), Mix::default());
    }

    #[test]
    fn numeric_gain_editor_accepts_exact_percent_and_never_wraps() {
        assert_eq!(parse_percent("40"), Some(40));
        assert_eq!(parse_percent("0"), Some(0));
        assert_eq!(parse_percent("999"), Some(100));
        for invalid in ["", "-1", "4.0", "oops", "40%"] {
            assert_eq!(parse_percent(invalid), None);
        }
    }
    #[test]
    fn changing_one_source_never_changes_the_other() {
        let mut value = Mix::default();
        value.set_lane(Source::Voice, 32, true);
        assert_eq!(value.stream_gain, 100);
        assert!(!value.stream_muted);
        value.set_lane(Source::Stream, 0, true);
        assert_eq!(value.voice_gain, 32);
        assert!(value.voice_muted);
        value.set_lane(Source::Voice, 32, false);
        assert!(value.stream_muted);
        assert_eq!(value.stream_gain, 0);
    }
    #[test]
    fn passive_native_popover_never_requests_any_mix() {
        egui::__run_test_ui(|ui| {
            for (remote, stream) in [
                (2, StreamAudio::Absent),
                (3, StreamAudio::Available),
                (4, StreamAudio::Listening),
                (5, StreamAudio::Starting),
                (6, StreamAudio::Stopping),
                (7, StreamAudio::StopFailed),
                (8, StreamAudio::Busy),
            ] {
                let popup = ui.make_persistent_id(("participant-mix", remote));
                ui.memory_mut(|m| m.open_popup(popup));
                assert_eq!(
                    controls(
                        ui,
                        MixerView {
                            name: "Fixture",
                            remote,
                            mix: Mix::default(),
                            stream,
                            deafened: true,
                            ready: true,
                            gain_supported: true,
                            pending: false,
                            above: false
                        }
                    ),
                    None
                );
            }
        });
    }
}
