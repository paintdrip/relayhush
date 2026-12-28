//! Coalescing background safety operations: UI never calls blocking native stop APIs.
use relayhush_media::{AppAudioListenStop, MuteHandle};
use std::sync::{
    Arc, Mutex,
    atomic::{AtomicU8, Ordering},
    mpsc,
};
pub const AUDIO: u8 = 1;
pub const SCREEN: u8 = 2;
pub const VIEW: u8 = 4;
pub const ALL: u8 = 8;
pub const APP_AUDIO: u8 = 16;
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum StreamStopStatus {
    Pending,
    Stopped,
    Failed,
}
pub struct StreamStopReceipt(Arc<AtomicU8>);
impl StreamStopReceipt {
    pub fn status(&self) -> StreamStopStatus {
        match self.0.load(Ordering::Acquire) {
            1 => StreamStopStatus::Stopped,
            2 => StreamStopStatus::Failed,
            _ => StreamStopStatus::Pending,
        }
    }
}
struct StreamStopJob {
    guard: MuteHandle,
    stop: AppAudioListenStop,
    result: Arc<AtomicU8>,
    ctx: eframe::egui::Context,
}
#[derive(Clone)]
pub struct SafetyControl {
    pending: Arc<Mutex<Option<(MuteHandle, u8)>>>,
    wake: mpsc::SyncSender<()>,
    // Independent sleeping receiver-only safety lane. Never waits for a sender
    // capture/device cleanup or the serialized async RTC command worker.
    receive_stop: mpsc::SyncSender<StreamStopJob>,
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
        let (receive_stop, receive_jobs) = mpsc::sync_channel::<StreamStopJob>(4);
        std::thread::spawn(move || {
            while let Ok(job) = receive_jobs.recv() {
                let result = if job.guard.stop_app_audio_listening_now(job.stop).is_ok() {
                    1
                } else {
                    2
                };
                job.result.store(result, Ordering::Release);
                job.ctx.request_repaint();
            }
        });
        Self {
            pending,
            wake,
            receive_stop,
        }
    }
    pub fn stop_receiving_app_audio(
        &self,
        guard: MuteHandle,
        ctx: eframe::egui::Context,
    ) -> StreamStopReceipt {
        // Synchronous cancellation is only one monotonic atomic update. Native
        // exact-track cleanup and receipt occur off the rendering callback.
        let stop = guard.cancel_app_audio_listening_now();
        let result = Arc::new(AtomicU8::new(0));
        if self
            .receive_stop
            .try_send(StreamStopJob {
                guard,
                stop,
                result: result.clone(),
                ctx: ctx.clone(),
            })
            .is_err()
        {
            result.store(2, Ordering::Release);
            ctx.request_repaint();
        }
        StreamStopReceipt(result)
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
