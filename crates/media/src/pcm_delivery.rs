//! Keep synchronous delivery of a complete external PCM frame off the call/control executor.
use std::time::{Duration, Instant};

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum Receipt {
    Delivered,
    Expired,
    Revoked,
    Unavailable,
}

/// A deadline stops waiting, not an already running SDK call. Its single-flight
/// guard and frame stay with the closure until that call actually returns.
pub(crate) async fn deliver(
    deadline: Duration,
    latest_start: Option<Instant>,
    current: impl Fn() -> bool + Send + 'static,
    submit: impl FnOnce() -> bool + Send + 'static,
) -> Receipt {
    let mut job = tokio::task::spawn_blocking(move || {
        if !current() {
            return Receipt::Revoked;
        }
        if latest_start.is_some_and(|until| Instant::now() > until) {
            return Receipt::Expired;
        }
        let accepted = submit();
        if !current() {
            Receipt::Revoked
        } else if accepted {
            Receipt::Delivered
        } else {
            Receipt::Unavailable
        }
    });
    match tokio::time::timeout(deadline, &mut job).await {
        Ok(Ok(receipt)) => receipt,
        _ => {
            // Prevent an unstarted job from running. A running job remains
            // private to its old source; do not retry an uncertain submission.
            job.abort();
            Receipt::Unavailable
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::{
        Arc,
        atomic::{AtomicBool, Ordering},
        mpsc,
    };
    use std::time::Duration;

    #[tokio::test(flavor = "current_thread")]
    async fn an_expired_source_frame_is_not_delivered_or_reported_as_a_native_fault() {
        let out = deliver(
            Duration::from_secs(2),
            Some(std::time::Instant::now() - Duration::from_secs(1)),
            || true,
            || panic!("stale frame reached a sink"),
        )
        .await;
        assert_eq!(out, Receipt::Expired);
    }

    #[tokio::test(flavor = "current_thread")]
    async fn a_delivered_frame_is_credited_only_to_a_still_current_input() {
        let deadline = Duration::from_secs(2);
        assert_eq!(
            deliver(deadline, None, || true, || true).await,
            Receipt::Delivered
        );
        let alive = Arc::new(AtomicBool::new(true));
        let current = Arc::clone(&alive);
        assert_eq!(
            deliver(
                deadline,
                None,
                move || current.load(Ordering::SeqCst),
                move || {
                    alive.store(false, Ordering::SeqCst);
                    true
                },
            )
            .await,
            Receipt::Revoked
        );
    }

    #[tokio::test(flavor = "current_thread")]
    async fn revoked_input_never_reaches_a_sink() {
        let called = Arc::new(AtomicBool::new(false));
        let copy = called.clone();
        let out = deliver(
            Duration::from_secs(2),
            None,
            || false,
            move || {
                copy.store(true, Ordering::SeqCst);
                true
            },
        )
        .await;
        assert_eq!(out, Receipt::Revoked);
        assert!(!called.load(Ordering::SeqCst));
    }

    #[tokio::test(flavor = "current_thread")]
    async fn a_delayed_fake_sink_does_not_hold_the_control_clock() {
        let (started, entered) = tokio::sync::oneshot::channel();
        let (release, blocked) = mpsc::channel();
        let (finished, clean) = tokio::sync::oneshot::channel();
        let result = tokio::spawn(deliver(
            Duration::from_millis(150),
            None,
            || true,
            move || {
                let _ = started.send(());
                let _ = blocked.recv_timeout(Duration::from_secs(3));
                let _ = finished.send(());
                true
            },
        ));
        tokio::time::timeout(Duration::from_secs(2), entered)
            .await
            .unwrap()
            .unwrap();
        assert_eq!(
            tokio::time::timeout(Duration::from_secs(1), result)
                .await
                .unwrap()
                .unwrap(),
            Receipt::Unavailable
        );
        release.send(()).unwrap();
        tokio::time::timeout(Duration::from_secs(1), clean)
            .await
            .unwrap()
            .unwrap();
    }
}
