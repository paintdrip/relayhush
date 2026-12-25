//! Explicit local process-tree selection. No capture is started by listing processes.
use eframe::egui;
use relayhush_appaudio::{AppAudioSession, AppAudioStatus, PcmSource, ProcessTarget};
use std::sync::{Arc, Mutex};
type ProcessList = Arc<Mutex<Option<Result<Vec<ProcessTarget>, String>>>>;
pub struct AppAudioUi {
    result: ProcessList,
    pending: bool,
    targets: Vec<ProcessTarget>,
    selected: Option<ProcessTarget>,
    source: Option<PcmSource>,
    notice: String,
}
impl Default for AppAudioUi {
    fn default() -> Self {
        Self {
            result: Arc::new(Mutex::new(None)),
            pending: false,
            targets: vec![],
            selected: None,
            source: None,
            notice: String::new(),
        }
    }
}
impl AppAudioUi {
    pub fn active(&self) -> bool {
        self.source.as_ref().is_some_and(|s| {
            matches!(
                s.status(),
                AppAudioStatus::Starting | AppAudioStatus::Running
            )
        })
    }
    pub fn stop(&mut self) {
        if let Some(source) = self.source.take() {
            source.stop();
        }
    }
    pub fn ui(&mut self, ui: &mut egui::Ui, allowed: bool) -> Option<AppAudioSession> {
        if let Some(result) = self.result.lock().ok().and_then(|mut slot| slot.take()) {
            self.pending = false;
            match result {
                Ok(targets) => {
                    self.targets = targets;
                    self.notice.clear();
                }
                Err(e) => {
                    self.targets.clear();
                    self.notice = e;
                }
            }
        }
        ui.label("Share application sound — separate permission");
        ui.small("Select exactly one running executable and its child process tree. All windows/tabs of that process may be heard. No entire-system or microphone fallback.");
        if !cfg!(target_os = "windows") {
            ui.weak("Windows 11 WASAPI process loopback only.");
            return None;
        }
        if !allowed {
            self.stop();
            ui.weak("First start sharing the explicitly selected screen source to the current SFU room.");
        }
        if let Some(source) = &self.source {
            ui.label(format!("Process audio: {:?}", source.status()));
            if let Some(err) = source.error() {
                ui.colored_label(egui::Color32::LIGHT_RED, err);
            }
            if self.active() {
                return None;
            }
        }
        if ui
            .add_enabled(
                allowed && !self.pending,
                egui::Button::new("List running executable identities"),
            )
            .clicked()
        {
            self.pending = true;
            self.selected = None;
            let result = self.result.clone();
            let ctx = ui.ctx().clone();
            std::thread::spawn(move || {
                let targets = relayhush_appaudio::list_targets().map_err(|e| e.to_string());
                if let Ok(mut slot) = result.lock() {
                    *slot = Some(targets);
                }
                ctx.request_repaint();
            });
        }
        if self.pending {
            ui.spinner();
        }
        if !self.notice.is_empty() {
            ui.colored_label(egui::Color32::LIGHT_RED, &self.notice);
        }
        egui::ScrollArea::vertical()
            .max_height(130.)
            .show(ui, |ui| {
                for target in &self.targets {
                    if ui
                        .selectable_label(
                            self.selected.as_ref() == Some(target),
                            format!("{} · PID {}", target.name(), target.pid()),
                        )
                        .clicked()
                    {
                        self.selected = Some(target.clone());
                    }
                }
            });
        if allowed
            && let Some(target) = &self.selected
            && ui
                .button("Authorize and share only this process tree")
                .clicked()
        {
            match relayhush_appaudio::start(target, true) {
                Ok(session) => {
                    self.source = Some(session.source());
                    return Some(session);
                }
                Err(e) => self.notice = e.to_string(),
            }
        }
        None
    }
}
impl Drop for AppAudioUi {
    fn drop(&mut self) {
        self.stop();
    }
}
