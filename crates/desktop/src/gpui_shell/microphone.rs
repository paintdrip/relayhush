use super::*;
use relayhush_desktop::device_choice::Direction;
use std::sync::mpsc::{self, Receiver, TryRecvError};
use std::sync::{
    Arc,
    atomic::{AtomicBool, Ordering},
};
pub(super) const KEY: &str = "relayhush-microphone-v1";

type Devices = Vec<(String, String)>;
#[derive(Default)]
pub(super) struct Input {
    pub open: bool,
    pub list: Devices,
    pub preferred: Option<String>,
    pub level: u8,
    pub testing: bool,
    pub note: &'static str,
    scan: Option<Receiver<Option<Devices>>>,
    events: Option<Receiver<u8>>,
    stop: Arc<AtomicBool>,
    peak: u8,
    applied: Option<(u64, bool)>,
}
impl Drop for Input {
    fn drop(&mut self) {
        self.cancel();
    }
}
fn display_level(x: f32) -> u8 {
    (100. * x.clamp(0., 1.).sqrt()).round() as u8
}
impl Input {
    pub fn from_store(store: &Store) -> Self {
        let mut input = Self::default();
        input.preferred = store
            .get_string(KEY)
            .filter(|s| !s.is_empty() && s.len() <= 1024 && !s.contains('\0'));
        input
    }
    pub fn refresh(&mut self, ui: crate::service_ui::ServiceUi) {
        if self.scan.is_some() {
            return;
        }
        let (tx, rx) = mpsc::channel();
        self.scan = Some(rx);
        std::thread::spawn(move || {
            let _ = tx.send(relayhush_platform::microphone::inputs().ok());
            ui.request_repaint();
        });
    }
    pub fn cancel(&mut self) {
        self.open = false;
        self.stop.store(true, Ordering::Release);
        self.events = None;
        self.testing = false;
        self.level = 0;
        self.note = "";
    }
    pub fn test(&mut self, id: Option<String>, ui: crate::service_ui::ServiceUi) {
        let running = self.testing;
        self.cancel();
        if running {
            return;
        }
        self.testing = true;
        self.peak = 0;
        self.stop = Arc::new(AtomicBool::new(false));
        let stop = self.stop.clone();
        let (tx, rx) = mpsc::sync_channel(8);
        self.events = Some(rx);
        std::thread::spawn(move || {
            let result = relayhush_platform::microphone::meter(id.as_deref(), |v| {
                if stop.load(Ordering::Acquire) {
                    return false;
                }
                let _ = tx.try_send(display_level(v));
                ui.request_repaint();
                true
            });
            if result.is_err() {
                crate::diagnostics::meter_failed();
            }
            let _ = tx.send(if result.is_ok() { 101 } else { 102 });
            ui.request_repaint();
        });
    }
    fn poll(&mut self) {
        if let Some(rx) = &self.scan {
            match rx.try_recv() {
                Ok(Some(list)) => {
                    self.list = list;
                    self.scan = None;
                }
                Err(TryRecvError::Empty) => {}
                _ => {
                    self.list.clear();
                    self.scan = None;
                    self.note = tr(
                        "Cannot list inputs. Try again.",
                        "Не удалось получить список микрофонов. Повторите попытку.",
                    );
                }
            }
        }
        while let Some(rx) = &self.events {
            match rx.try_recv() {
                Ok(v @ 0..=100) => {
                    self.level = v;
                    self.peak = self.peak.max(v);
                }
                Err(TryRecvError::Empty) => break,
                other => {
                    self.cancel();
                    self.note = match other {
                        Ok(101) if self.peak >= 2 => tr("Signal detected", "Сигнал есть"),
                        Ok(101) => tr(
                            "No signal. Check the mute switch and input volume.",
                            "Нет сигнала. Проверьте кнопку отключения и уровень входа.",
                        ),
                        _ => tr(
                            "Cannot open microphone. Check Windows privacy settings.",
                            "Микрофон недоступен. Проверьте разрешения Windows и подключение.",
                        ),
                    };
                }
            }
        }
    }
}

impl Shell {
    pub(super) fn input_epoch(&self) -> Option<(u64, bool)> {
        self.session.account.as_ref()?;
        self.session
            .peer
            .shell_remote()
            .map(|(_, e, _)| (e, true))
            .or_else(|| self.session.voice.shell_session().map(|e| (e, false)))
    }
    pub(super) fn active_inputs(&self) -> Vec<(relayhush_media::AudioDevice, bool)> {
        match self.input_epoch() {
            Some((_, true)) => self.session.peer.shell_devices(Direction::Input),
            Some((_, false)) => self.session.voice.shell_devices(Direction::Input),
            None => Vec::new(),
        }
    }
    pub(super) fn microphone_busy(&self) -> bool {
        if self.session.peer.active() {
            !self.session.peer.shell_state().0
        } else {
            self.session.call_space.is_some() && !self.session.voice.shell_state().0
        }
    }
    pub(super) fn tick_input(&mut self) {
        if self.input.testing && (self.pane != Pane::Audio || self.microphone_busy()) {
            self.input.cancel();
        }
        self.input.poll();
        let Some((epoch, peer)) = self.input_epoch() else {
            self.input.applied = None;
            return;
        };
        if self.input.applied == Some((epoch, peer)) {
            return;
        }
        let Some(id) = self.input.preferred.clone() else {
            return;
        };
        let devices = self.active_inputs();
        if devices.is_empty() {
            return;
        }
        self.input.applied = Some((epoch, peer));
        // Never change a live, unmuted microphone behind the user's back.
        if self.microphone_busy() {
            return;
        }
        match devices.iter().find(|(d, _)| d.id == id) {
            Some((_, false)) if peer => self.session.peer.shell_device(Direction::Input, id, epoch),
            Some((_, false)) => self.session.voice.shell_device(Direction::Input, id, epoch),
            None => {
                self.session.notice = tr(
                    "Saved microphone missing. Check Voice and audio.",
                    "Сохранённый микрофон не найден. Проверьте «Микрофон и звук».",
                )
                .into()
            }
            _ => {}
        }
    }
    pub(super) fn pick_input(&mut self, id: Option<String>, expected: Option<(u64, bool)>) {
        if self.pane != Pane::Audio || expected != self.input_epoch() {
            return;
        }
        self.input.cancel();
        if let Some((epoch, peer)) = expected {
            let Some(chosen) = id.clone() else { return };
            if !self.active_inputs().iter().any(|(d, _)| d.id == chosen) {
                return;
            }
            self.input.applied = expected;
            if peer {
                self.session
                    .peer
                    .shell_device(Direction::Input, chosen, epoch)
            } else {
                self.session
                    .voice
                    .shell_device(Direction::Input, chosen, epoch)
            }
        } else if id
            .as_ref()
            .is_some_and(|id| !self.input.list.iter().any(|(d, _)| d == id))
        {
            return;
        }
        self.store.set_string(KEY, id.clone().unwrap_or_default());
        self.input.preferred = id;
        self.store.flush();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn simulated_meter_finishes_and_discards_late_samples() {
        let mut input = Input::default();
        let (tx, rx) = mpsc::channel();
        input.testing = true;
        input.events = Some(rx);
        tx.send(display_level(0.25)).unwrap();
        input.poll();
        assert_eq!(input.level, 50);
        tx.send(101).unwrap();
        input.poll();
        assert!(!input.testing && input.level == 0 && !input.note.is_empty());
        assert!(tx.send(20).is_err());
    }
}
