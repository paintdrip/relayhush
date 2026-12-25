//! Coalescing background safety operations: UI never calls blocking native stop APIs.
use relayhush_media::MuteHandle;
use std::sync::{Arc, Mutex, mpsc};
pub const AUDIO: u8 = 1;
pub const SCREEN: u8 = 2;
pub const VIEW: u8 = 4;
pub const ALL: u8 = 8;
pub const APP_AUDIO: u8 = 16;
#[derive(Clone)]
pub struct SafetyControl {
    pending: Arc<Mutex<Option<(MuteHandle, u8)>>>,
    wake: mpsc::SyncSender<()>,
}
impl SafetyControl {
    pub fn new() -> Self {
        let pending = Arc::new(Mutex::new(None::<(MuteHandle, u8)>));
        let shared = pending.clone();
        let (wake, rx) = mpsc::sync_channel(1);
        std::thread::spawn(move || {
            while rx.recv().is_ok() {
                let job = shared.lock().ok().and_then(|mut slot| slot.take());
                if let Some((g, flags)) = job {
                    if flags & ALL != 0 {
                        let _ = g.stop_all_now();
                        continue;
                    }
                    if flags & AUDIO != 0 {
                        let _ = g.silence();
                    }
                    if flags & SCREEN != 0 {
                        let _ = g.stop_screen_now();
                    }
                    if flags & APP_AUDIO != 0 {
                        let _ = g.stop_app_audio_now();
                    }
                    if flags & VIEW != 0 {
                        let _ = g.stop_viewing_now();
                    }
                }
            }
        });
        Self { pending, wake }
    }
    pub fn request(&self, g: MuteHandle, flags: u8) {
        if flags & ALL != 0 {
            g.cancel_all_now();
        }
        if flags & AUDIO != 0 {
            g.cancel_unmute_now();
        }
        if flags & SCREEN != 0 {
            g.cancel_screen_now();
        }
        if flags & APP_AUDIO != 0 {
            g.cancel_app_audio_now();
        }
        if flags & VIEW != 0 {
            g.cancel_viewing_now();
        }
        if let Ok(mut slot) = self.pending.lock() {
            let previous = slot.take().map_or(0, |(_, flags)| flags);
            *slot = Some((g, previous | flags));
        }
        let _ = self.wake.try_send(());
    }
}
