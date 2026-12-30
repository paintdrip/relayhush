//! Preferences only: no credentials, tokens, media or connection state are persisted.
//! Shortcut assignment only examines keyboard events directed at our focused egui window.
use eframe::egui;
use relayhush_desktop::{HOTKEY_CHOICES, HotkeyAction, HotkeyChord, HotkeyError, Preferences, tr};
use std::sync::{Arc, Mutex};
pub type SharedPreferences = Arc<Mutex<Preferences>>;

/// Both renderers must change the live dispatcher as well as the saved preference.
/// A voice process started with sounds disabled must be able to enable them without restarting.
pub(crate) fn set_feedback(p: &mut Preferences, enabled: bool) {
    p.call_feedback_sounds = enabled;
    #[cfg(feature = "voice")]
    relayhush_platform::call_cues::CallCues::new().set_enabled(enabled);
}

#[derive(Clone, Copy, Default)]
struct Capture {
    action: Option<HotkeyAction>,
    error: Option<HotkeyError>,
}
fn capture_id() -> egui::Id {
    egui::Id::new("relayhush-hotkey-capture")
}
pub fn cancel_capture(ctx: &egui::Context, prefs: &SharedPreferences) {
    ctx.data_mut(|d| {
        d.remove_temp::<Capture>(capture_id());
    });
    prefs
        .lock()
        .unwrap_or_else(|e| e.into_inner())
        .hotkey_capture = false;
}

enum Selection {
    Cancel,
    Clear,
    Bind(HotkeyChord),
    Invalid,
}
fn keyboard_key(key: egui::Key) -> Option<u16> {
    let name = key.name();
    if name.len() == 1 && name.as_bytes()[0].is_ascii_uppercase() {
        return Some(u16::from(name.as_bytes()[0]));
    }
    match key {
        egui::Key::PageUp => Some(0x21),
        egui::Key::PageDown => Some(0x22),
        _ => HOTKEY_CHOICES
            .iter()
            .find(|(_, label)| *label == name)
            .map(|(key, _)| *key),
    }
}
fn selection(event: &egui::Event) -> Option<Selection> {
    let chord = |key, modifiers: egui::Modifiers| {
        if modifiers.mac_cmd {
            Selection::Invalid
        } else {
            Selection::Bind(HotkeyChord::new(
                key,
                modifiers.ctrl,
                modifiers.shift,
                modifiers.alt,
            ))
        }
    };
    match event {
        egui::Event::Key {
            key,
            pressed: true,
            repeat: false,
            modifiers,
            ..
        } => Some(match key {
            egui::Key::Escape => Selection::Cancel,
            egui::Key::Delete => Selection::Clear,
            _ => keyboard_key(*key).map_or(Selection::Invalid, |key| chord(key, *modifiers)),
        }),
        egui::Event::PointerButton {
            button: egui::PointerButton::Extra1,
            pressed: true,
            modifiers,
            ..
        } => Some(chord(0x05, *modifiers)),
        egui::Event::PointerButton {
            button: egui::PointerButton::Extra2,
            pressed: true,
            modifiers,
            ..
        } => Some(chord(0x06, *modifiers)),
        _ => None,
    }
}
fn apply(capture: &mut Capture, p: &mut Preferences, chosen: Selection) {
    if let Some(action) = capture.action {
        let result = match chosen {
            Selection::Cancel => Ok(()),
            Selection::Clear => p.hotkeys.assign(action, None),
            Selection::Bind(chord) => p.hotkeys.assign(action, Some(chord)),
            Selection::Invalid => Err(HotkeyError::Invalid),
        };
        match result {
            Ok(()) => *capture = Capture::default(),
            Err(err) => capture.error = Some(err),
        }
    }
    p.hotkey_capture = capture.action.is_some();
}

pub fn key_settings(ui: &mut egui::Ui, prefs: &SharedPreferences) {
    let mut p = prefs.lock().unwrap_or_else(|e| e.into_inner());
    let mut capture = ui
        .ctx()
        .data(|d| d.get_temp::<Capture>(capture_id()))
        .unwrap_or_default();
    if !ui.ctx().input(|i| i.focused) || !ui.is_enabled() {
        capture = Capture::default();
    }
    p.hotkey_capture = capture.action.is_some();
    if capture.action.is_some() {
        // Read at most one relevant event while the explicit assignment is
        // active; no text/clipboard or unrelated event buffer is recorded.
        let chosen = ui.ctx().input_mut(|i| {
            let (index, chosen) = i
                .events
                .iter()
                .enumerate()
                .find_map(|(index, event)| selection(event).map(|s| (index, s)))?;
            i.events.remove(index);
            Some(chosen)
        });
        if let Some(chosen) = chosen {
            apply(&mut capture, &mut p, chosen);
        }
    }

    ui.checkbox(
        &mut p.push_to_talk,
        tr(
            "Push to talk (global Windows hotkey)",
            "Рация (глобальная клавиша в Windows)",
        ),
    );
    let mut feedback = p.call_feedback_sounds;
    if ui.add_enabled(
        cfg!(all(any(target_os = "windows", target_os = "linux"), feature = "voice")),
        egui::Checkbox::new(&mut feedback, tr("Local mic and deafen sounds", "Звуки микрофона и наушников")),
    ).on_hover_text(tr("Native voice build only. Linux needs paplay. These cues are not sent to other callers.", "Только голосовая сборка. В Linux нужен paplay. Эти сигналы не отправляются собеседникам.")).changed() {
        set_feedback(&mut p, feedback);
    }
    ui.small(tr("Windows global shortcuts work during calls, even while another window is focused. Only assigned keys and assigned modifiers are polled; no key logging. On Linux they are unsupported.",
        "Глобальные клавиши Windows работают во время звонка, даже если активно другое окно. Проверяются только назначенные клавиши и модификаторы, без записи нажатий. В Linux не поддерживаются."));
    for action in HotkeyAction::ALL {
        ui.push_id(action.label(), |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.label(action.localized_label());
                ui.monospace(p.hotkeys.display(action));
                let assigning = capture.action == Some(action);
                if ui
                    .button(if assigning {
                        tr("Press shortcut…", "Нажмите сочетание…")
                    } else {
                        tr("Assign", "Назначить")
                    })
                    .clicked()
                {
                    capture = Capture {
                        action: Some(action),
                        error: None,
                    };
                    p.hotkey_capture = true;
                }
                if ui.button(tr("Clear", "Снять")).clicked() {
                    let _ = p.hotkeys.assign(action, None);
                    capture = Capture::default();
                    p.hotkey_capture = false;
                }
            });
        });
    }
    if let Some(action) = capture.action {
        ui.group(|ui| {
            ui.strong(action.localized_label());
            ui.label(tr("Press a modifier + letter or function key (F1–F12), Escape to cancel, Delete to clear. All shortcuts are paused while assigning.",
                "Нажмите модификатор + букву или функциональную клавишу (F1–F12), Esc — отмена, Delete — снять назначение. Во время настройки все клавиши временно отключены."));
            if let Some(error)=capture.error {
                match error {
                    HotkeyError::Invalid => {ui.label(tr("Unsupported shortcut. A letter requires Ctrl, Shift or Alt.","Недопустимое сочетание. Для буквы нужен Ctrl, Shift или Alt."));}
                    HotkeyError::Conflict(other) => {
                        ui.label(format!("{}: {}",tr("Already assigned (unchanged)","Уже назначено (не изменено)"),other.localized_label()));
                    }
                }
            }
            ui.horizontal_wrapped(|ui| {
                for (key,label) in [(0x13,"Pause"),(0x91,"Scroll Lock"),(0x05,"Mouse X1"),(0x06,"Mouse X2")] {
                    if ui.button(relayhush_desktop::hotkey_label(label)).clicked() {
                        apply(&mut capture,&mut p,Selection::Bind(HotkeyChord::new(key,false,false,false)));
                    }
                }
                if ui.button(tr("Cancel","Отмена")).clicked() {
                    apply(&mut capture,&mut p,Selection::Cancel);
                }
            });
        });
    }
    if ui
        .button(tr("Reset shortcuts", "Сбросить горячие клавиши"))
        .clicked()
    {
        p.hotkeys = Default::default();
        capture = Capture::default();
        p.hotkey_capture = false;
    }
    ui.small(tr("One action per main key (even with different modifiers). Extra unassigned modifiers are not checked. Release the key after reconnecting or rebinding. Game/system shortcuts are not intercepted. Deafen also mutes the microphone; leaving deafen does not unmute it.",
        "Одна команда на основную клавишу (даже с разными модификаторами). Лишние неназначенные модификаторы не проверяются. Отпустите клавишу после переназначения или переподключения. Клавиши игры и системы не перехватываются. Отключение звука также отключает микрофон; обратное включение звука не включает микрофон."));
    p.hotkey_capture = capture.action.is_some();
    ui.ctx().data_mut(|d| d.insert_temp(capture_id(), capture));
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn assignment_cancel_clear_and_conflict_preserve_prefs() {
        let mut p = Preferences::default();
        let initial = p.hotkeys;
        let mut capture = Capture {
            action: Some(HotkeyAction::Mute),
            error: None,
        };
        apply(
            &mut capture,
            &mut p,
            Selection::Bind(HotkeyChord::new(0x79, true, false, false)),
        );
        assert_eq!(p.hotkeys, initial);
        assert!(p.hotkey_capture);
        assert_eq!(
            capture.error,
            Some(HotkeyError::Conflict(HotkeyAction::Deafen))
        );
        apply(&mut capture, &mut p, Selection::Cancel);
        assert_eq!(p.hotkeys, initial);
        assert!(!p.hotkey_capture);
        capture.action = Some(HotkeyAction::Mute);
        apply(&mut capture, &mut p, Selection::Clear);
        assert!(p.hotkeys.chord(HotkeyAction::Mute).is_none());
        assert!(!p.hotkey_capture);
    }
    #[test]
    fn only_direct_keyboard_shortcut_events_are_selected() {
        let event = egui::Event::Key {
            key: egui::Key::M,
            physical_key: Some(egui::Key::M),
            pressed: true,
            repeat: false,
            modifiers: egui::Modifiers::CTRL,
        };
        assert!(
            matches!(selection(&event),Some(Selection::Bind(chord)) if chord==HotkeyChord::new(b'M' as u16,true,false,false))
        );
        assert!(selection(&egui::Event::Text("ignored".into())).is_none());
    }
}
