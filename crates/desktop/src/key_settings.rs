//! Preferences only: no credentials, tokens, media or connection state are persisted.
use eframe::egui;
use relayhush_desktop::{HOTKEY_CHOICES, HotkeyAction, Preferences, hotkey_label, tr};
use std::sync::{Arc, Mutex};
pub type SharedPreferences = Arc<Mutex<Preferences>>;
pub fn key_settings(ui: &mut egui::Ui, prefs: &SharedPreferences) {
    let mut p = prefs.lock().unwrap_or_else(|e| e.into_inner());
    ui.checkbox(
        &mut p.push_to_talk,
        tr(
            "Push to talk (global Windows hotkey)",
            "Рация (глобальная клавиша в Windows)",
        ),
    );
    ui.small(tr("Only these configured keys are polled; no key logging. On Linux hotkeys are unsupported. Release a key before pressing it after rebinding or reconnecting.", "Проверяются только настроенные клавиши, без записи нажатий. В Linux горячие клавиши не поддерживаются. После переназначения или переподключения сначала отпустите клавишу."));
    for action in HotkeyAction::ALL {
        let current = p.hotkeys.key(action);
        let mut selected = current;
        egui::ComboBox::from_id_salt(action.label())
            .selected_text(hotkey_label(p.hotkeys.name(action)))
            .show_ui(ui, |ui| {
                for (key, label) in HOTKEY_CHOICES {
                    let occupied = HotkeyAction::ALL
                        .iter()
                        .any(|other| *other != action && p.hotkeys.key(*other) == *key);
                    ui.add_enabled_ui(!occupied, |ui| {
                        ui.selectable_value(&mut selected, *key, hotkey_label(label));
                    });
                }
            });
        ui.label(action.localized_label());
        if selected != current {
            p.hotkeys.set(action, selected);
        }
    }
    if ui
        .button(tr("Reset shortcuts", "Сбросить горячие клавиши"))
        .clicked()
    {
        p.hotkeys = Default::default();
    }
    ui.small(tr("The mute shortcut never opens a microphone while push-to-talk mode is enabled. Deafen also silences microphone. A conflicting game/system bind can still receive the same key; choose a different shortcut.", "Клавиша отключения микрофона не включает его в режиме рации. Отключение звука также отключает микрофон. При конфликте с клавишей игры или системы они всё равно могут получить это нажатие; выберите другую клавишу."));
}
