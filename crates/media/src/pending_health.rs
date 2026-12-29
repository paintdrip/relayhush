//! Single read-only statistics task. No device access or capture controls.
use std::{
    future::Future,
    time::{Duration, Instant},
};
use tokio::{sync::oneshot, task::JoinHandle};

struct InFlight<K, T> {
    key: K,
    result: oneshot::Receiver<T>,
    task: JoinHandle<()>,
}
impl<K, T> Drop for InFlight<K, T> {
    fn drop(&mut self) {
        self.task.abort();
    }
}

pub(crate) struct ReadSlot<K, T> {
    pending: Option<InFlight<K, T>>,
    last: Option<Instant>,
}
impl<K, T> Default for ReadSlot<K, T> {
    fn default() -> Self {
        Self {
            pending: None,
            last: None,
        }
    }
}
impl<K: Clone, T: Send + 'static> ReadSlot<K, T> {
    pub(crate) fn due(&self, now: Instant, period: Duration) -> bool {
        self.pending.is_none()
            && self
                .last
                .is_none_or(|last| now.saturating_duration_since(last) >= period)
    }
    pub(crate) fn start_on(
        &mut self,
        runtime: &tokio::runtime::Handle,
        key: K,
        now: Instant,
        read: impl Future<Output = T> + Send + 'static,
    ) -> bool {
        if self.pending.is_some() {
            return false;
        }
        let (send, result) = oneshot::channel();
        let task = runtime.spawn(async move {
            let _ = send.send(read.await);
        });
        self.pending = Some(InFlight { key, result, task });
        self.last = Some(now);
        true
    }
    /// Outer None is not ready; inner None is a completed-but-unavailable read.
    pub(crate) fn take(&mut self) -> Option<(K, Option<T>)> {
        let flight = self.pending.as_mut()?;
        match flight.result.try_recv() {
            Ok(value) => {
                let key = flight.key.clone();
                self.pending = None;
                Some((key, Some(value)))
            }
            Err(oneshot::error::TryRecvError::Empty) => None,
            Err(oneshot::error::TryRecvError::Closed) => {
                let key = flight.key.clone();
                self.pending = None;
                Some((key, None))
            }
        }
    }
    pub(crate) fn cancel(&mut self) {
        self.pending = None;
    }
}

pub(crate) fn current_sample<K: Eq>(
    issued: &K,
    current: &K,
    observed: Instant,
    now: Instant,
) -> bool {
    issued == current
        && now
            .checked_duration_since(observed)
            .is_some_and(|age| age <= Duration::from_secs(2))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{
        sync::{
            Arc,
            atomic::{AtomicBool, Ordering},
        },
        time::{Duration, Instant},
    };
    use tokio::sync::oneshot;
    #[tokio::test(flavor = "current_thread")]
    async fn cancelled_session_result_never_crosses_into_the_replacement() {
        let now = Instant::now();
        let mut slot = ReadSlot::default();
        let (stale, waiting) = oneshot::channel::<u8>();
        assert!(
            slot.start_on(&tokio::runtime::Handle::current(), 7, now, async move {
                waiting.await.unwrap()
            })
        );
        tokio::task::yield_now().await;
        slot.cancel();
        assert!(slot.start_on(&tokio::runtime::Handle::current(), 8, now, async { 19 }));
        tokio::task::yield_now().await;
        assert!(stale.send(77).is_err());
        assert_eq!(slot.take(), Some((8, Some(19))));
    }

    #[tokio::test(flavor = "current_thread")]
    async fn failed_stats_worker_clears_the_display_once_instead_of_reusing_old_values() {
        let mut slot = ReadSlot::default();
        assert!(slot.start_on(
            &tokio::runtime::Handle::current(),
            12u8,
            Instant::now(),
            std::future::pending::<u8>()
        ));
        slot.pending.as_ref().unwrap().task.abort();
        tokio::task::yield_now().await;
        assert_eq!(slot.take(), Some((12, None)));
        assert!(slot.take().is_none());
    }
    #[test]
    fn caller_outside_tokio_uses_only_the_owning_native_session_runtime() {
        let runtime = tokio::runtime::Builder::new_current_thread()
            .enable_all()
            .build()
            .unwrap();
        assert!(tokio::runtime::Handle::try_current().is_err());
        let mut slot = ReadSlot::default();
        assert!(slot.start_on(runtime.handle(), 8u8, Instant::now(), async { 14u8 }));
        runtime.block_on(tokio::task::yield_now());
        assert_eq!(slot.take(), Some((8, Some(14))));
    }
    #[test]
    fn old_mic_screen_session_and_clock_never_drive_current_quality() {
        let then = Instant::now();
        let scope = (7, Some(12), Some(18));
        assert!(current_sample(
            &scope,
            &scope,
            then,
            then + Duration::from_millis(32)
        ));
        for other in [
            (8, Some(12), Some(18)),
            (7, Some(14), Some(18)),
            (7, Some(12), None),
        ] {
            assert!(!current_sample(&scope, &other, then, then));
        }
        assert!(!current_sample(
            &scope,
            &scope,
            then,
            then + Duration::from_secs(3)
        ));
        assert!(!current_sample(
            &scope,
            &scope,
            then + Duration::from_secs(1),
            then
        ));
    }
    #[tokio::test(flavor = "current_thread")]
    async fn deliberately_blocked_stats_do_not_hold_controls_or_spawn_a_second_probe() {
        let start = Instant::now();
        let mut slot = ReadSlot::default();
        let (unblock, waiting) = oneshot::channel::<u8>();
        assert!(slot.start_on(
            &tokio::runtime::Handle::current(),
            11u64,
            start,
            async move { waiting.await.unwrap() }
        ));
        assert!(!slot.start_on(&tokio::runtime::Handle::current(), 11, start, async { 97 }));
        assert!(!slot.due(start + Duration::from_secs(8), Duration::from_secs(2)));
        // A genuine independent control wake on the same single-thread runtime
        // is serviced while the telemetry Future is demonstrably still blocked.
        let (control, receipt) = oneshot::channel();
        tokio::spawn(async move {
            let _ = control.send(31);
        });
        assert_eq!(
            tokio::time::timeout(Duration::from_millis(150), receipt)
                .await
                .unwrap()
                .unwrap(),
            31
        );
        assert!(slot.take().is_none());
        unblock.send(42).unwrap();
        tokio::task::yield_now().await;
        assert_eq!(slot.take(), Some((11, Some(42))));
        assert!(slot.take().is_none());
        assert!(!slot.due(start + Duration::from_millis(500), Duration::from_secs(2)));
        assert!(slot.due(start + Duration::from_secs(2), Duration::from_secs(2)));
    }
    #[tokio::test(flavor = "current_thread")]
    async fn dropping_or_cancelling_a_pending_read_releases_its_owned_resources() {
        struct Released(Arc<AtomicBool>);
        impl Drop for Released {
            fn drop(&mut self) {
                self.0.store(true, Ordering::SeqCst);
            }
        }
        for drop_slot in [false, true] {
            let released = Arc::new(AtomicBool::new(false));
            let guard = Released(released.clone());
            let mut slot = ReadSlot::default();
            assert!(slot.start_on(
                &tokio::runtime::Handle::current(),
                1u8,
                Instant::now(),
                async move {
                    let _owned = guard;
                    std::future::pending::<()>().await
                }
            ));
            tokio::task::yield_now().await;
            if drop_slot {
                drop(slot)
            } else {
                slot.cancel();
                assert!(slot.take().is_none());
            }
            tokio::task::yield_now().await;
            assert!(released.load(Ordering::SeqCst));
        }
    }
}
