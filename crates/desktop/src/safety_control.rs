//! Coalescing background safety operations: UI never calls blocking native stop APIs.
use relayhush_media::{AppAudioListenStop, MuteHandle, OutputIntent};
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
    ctx: crate::service_ui::ServiceUi,
}
/// Replaceable single-slot work with a capacity-one wake. Saturation is NOT
/// loss: when the wake is full the worker already has a notification, and it
/// will take the latest stored job. The worker never holds the slot over SDK work.
struct LatestMailbox<T> {
    slot: Arc<Mutex<Option<T>>>,
    wake: mpsc::SyncSender<()>,
}
impl<T> Clone for LatestMailbox<T> {
    fn clone(&self) -> Self {
        Self {
            slot: self.slot.clone(),
            wake: self.wake.clone(),
        }
    }
}
impl<T> LatestMailbox<T> {
    fn new() -> (Self, mpsc::Receiver<()>) {
        let (wake, rx) = mpsc::sync_channel(1);
        (
            Self {
                slot: Arc::new(Mutex::new(None)),
                wake,
            },
            rx,
        )
    }
    fn publish_latest<K: Ord>(&self, new: T, rank: impl Fn(&T) -> K) -> bool {
        self.publish(|old| {
            (
                match old {
                    Some(old) if rank(&old) > rank(&new) => old,
                    _ => new,
                },
                (),
            )
        })
        .1
    }
    fn publish<R>(&self, replace: impl FnOnce(Option<T>) -> (T, R)) -> (R, bool) {
        let result = {
            let mut slot = self.slot.lock().unwrap_or_else(|e| e.into_inner());
            let (new, result) = replace(slot.take());
            *slot = Some(new);
            result
        };
        let scheduled = !matches!(
            self.wake.try_send(()),
            Err(mpsc::TrySendError::Disconnected(_))
        );
        (result, scheduled)
    }
}
fn merge_session_flags<T>(
    old: Option<(T, u8)>,
    incoming: T,
    flags: u8,
    order: impl Fn(&T) -> u64,
) -> (T, u8) {
    match old {
        Some((old, previous)) => match order(&old).cmp(&order(&incoming)) {
            std::cmp::Ordering::Greater => (old, previous),
            std::cmp::Ordering::Equal => (incoming, flags | previous),
            std::cmp::Ordering::Less => (incoming, flags),
        },
        None => (incoming, flags),
    }
}
#[derive(Clone)]
pub struct SafetyControl {
    pending: Arc<Mutex<Option<(MuteHandle, u8)>>>,
    wake: mpsc::SyncSender<()>,
    // Independent sleeping receiver-only safety lane. Never waits for a sender
    // capture/device cleanup or the serialized async RTC command worker.
    receive_stop: LatestMailbox<StreamStopJob>,
    output_stop: LatestMailbox<(MuteHandle, OutputIntent)>,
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
                        let _ = g.cleanup_cancelled_view_now();
                    }
                }
            }
        });
        let (receive_stop, receive_jobs) = LatestMailbox::<StreamStopJob>::new();
        let receive_slot = receive_stop.slot.clone();
        std::thread::spawn(move || {
            while receive_jobs.recv().is_ok() {
                let job = receive_slot
                    .lock()
                    .unwrap_or_else(|e| e.into_inner())
                    .take();
                if let Some(job) = job {
                    let result = if job.guard.stop_app_audio_listening_now(job.stop).is_ok() {
                        1
                    } else {
                        2
                    };
                    job.result.store(result, Ordering::Release);
                    job.ctx.request_repaint();
                }
            }
        });
        let (output_stop, jobs) = LatestMailbox::<(MuteHandle, OutputIntent)>::new();
        let output_slot = output_stop.slot.clone();
        std::thread::spawn(move || {
            while jobs.recv().is_ok() {
                let job = output_slot.lock().unwrap_or_else(|e| e.into_inner()).take();
                if let Some((guard, intent)) = job {
                    let _ = guard.silence_output_now(intent);
                }
            }
        });
        Self {
            pending,
            wake,
            receive_stop,
            output_stop,
        }
    }
    pub fn output_intent(&self, guard: MuteHandle, deafened: bool) -> Option<OutputIntent> {
        let action = guard.output_intent(deafened).ok()?;
        if deafened {
            let scheduled = self
                .output_stop
                .publish_latest((guard.clone(), action), |(g, a)| {
                    (g.session_generation(), a.sequence())
                });
            if !scheduled {
                self.request(guard, ALL);
                return None;
            }
        }
        Some(action)
    }
    pub fn stop_receiving_app_audio(
        &self,
        guard: MuteHandle,
        ctx: crate::service_ui::ServiceUi,
    ) -> StreamStopReceipt {
        // Synchronous cancellation is only one monotonic atomic update. Native
        // exact-track cleanup and receipt occur off the rendering callback.
        let stop = guard.cancel_app_audio_listening_now();
        let (result, scheduled) = self.receive_stop.publish(|previous| {
            let result = match previous {
                Some(job) if job.guard.session_generation() > guard.session_generation() => {
                    // Earlier account/call is already torn down. Never replace the
                    // pending newer-call cleanup or claim old tracking succeeded.
                    return (job, Arc::new(AtomicU8::new(2)));
                }
                Some(job)
                    if job.guard.same_receiver_session(&guard)
                        && job.stop.sequence() > stop.sequence() =>
                {
                    let result = job.result.clone();
                    return (job, result);
                }
                Some(job) if job.guard.same_receiver_session(&guard) => job.result,
                Some(job) => {
                    // A distinct guard implies the previous VoiceSession released
                    // its process-wide Lease only after fail-closed teardown. Do
                    // not report a superseded old receipt as a native stop success.
                    job.result.store(2, Ordering::Release);
                    job.ctx.request_repaint();
                    Arc::new(AtomicU8::new(0))
                }
                None => Arc::new(AtomicU8::new(0)),
            };
            (
                StreamStopJob {
                    guard,
                    stop,
                    result: result.clone(),
                    ctx: ctx.clone(),
                },
                result,
            )
        });
        if !scheduled {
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
        {
            let mut slot = self.pending.lock().unwrap_or_else(|e| e.into_inner());
            *slot = Some(merge_session_flags(
                slot.take(),
                g,
                flags,
                MuteHandle::session_generation,
            ));
        }
        let _ = self.wake.try_send(());
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn reverse_publication_never_steals_newer_ticket_or_combines_different_session_flags() {
        let (mailbox, wake) = LatestMailbox::new();
        for entry in [(8u64, 5u64), (8, 3), (7, 99)] {
            assert!(mailbox.publish_latest(entry, |t| *t));
        }
        assert_eq!(wake.try_recv(), Ok(()));
        assert_eq!(mailbox.slot.lock().unwrap().take(), Some((8, 5)));
        assert_eq!(
            merge_session_flags(Some((7, ALL)), 8, AUDIO, |n| *n),
            (8, AUDIO)
        );
        assert_eq!(
            merge_session_flags(Some((8, AUDIO)), 7, ALL, |n| *n),
            (8, AUDIO)
        );
        assert_eq!(
            merge_session_flags(Some((8, AUDIO)), 8, SCREEN, |n| *n),
            (8, AUDIO | SCREEN)
        );
    }
    #[test]
    fn saturated_receive_mailbox_keeps_latest_native_work_scheduled() {
        let (mailbox, wake) = LatestMailbox::<u64>::new();
        // Consumer deliberately busy: bounded memory and one wake retain every
        // latest intent even after the channel is full.
        for epoch in 1..=128 {
            let (_, scheduled) = mailbox.publish(|_| (epoch, ()));
            assert!(scheduled);
        }
        assert_eq!(wake.try_recv(), Ok(()));
        assert_eq!(mailbox.slot.lock().unwrap().take(), Some(128));
        assert_eq!(wake.try_recv(), Err(mpsc::TryRecvError::Empty));
        // A stop arrives while the worker is executing its previous native job.
        for epoch in 129..=256 {
            assert!(mailbox.publish(|_| (epoch, ())).1);
        }
        assert_eq!(wake.try_recv(), Ok(()));
        assert_eq!(mailbox.slot.lock().unwrap().take(), Some(256));
        assert_eq!(wake.try_recv(), Err(mpsc::TryRecvError::Empty));
    }
}
