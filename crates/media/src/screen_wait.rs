//! Bounded polling of a remote screen track; native resource creation is separate.
use crate::MediaError;
use std::time::Duration;

pub(crate) async fn wait_for_track<T>(
    mut current: impl FnMut() -> bool,
    mut track: impl FnMut() -> Option<T>,
) -> Result<T, MediaError> {
    loop {
        if !current() {
            return Err(MediaError::ScreenUnavailable);
        }
        let track = track();
        // Revocation or replacement can occur during the SDK lookup itself.
        if !current() {
            return Err(MediaError::ScreenUnavailable);
        }
        if let Some(track) = track {
            return Ok(track);
        }
        tokio::time::sleep(Duration::from_millis(30)).await;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{IntentSignal, ScreenPermit};
    use std::cell::Cell;

    #[tokio::test]
    async fn revoked_or_replaced_view_without_track_returns_before_control_worker_deadline() {
        for replace in [false, true] {
            let signal = IntentSignal::default();
            let permit = ScreenPermit::fresh().0;
            signal.publish(permit);
            let replacement = Cell::new(None);
            let attempts = Cell::new(0);
            let result = tokio::time::timeout(
                Duration::from_millis(250),
                wait_for_track(
                    || signal.accepts(permit),
                    || {
                        attempts.set(attempts.get() + 1);
                        if attempts.get() == 1 {
                            signal.cancel();
                            if replace {
                                let next = ScreenPermit::fresh().0;
                                signal.publish(next);
                                replacement.set(Some(next));
                            }
                        }
                        None::<()>
                    },
                ),
            )
            .await
            .expect("cancel must free the control worker without the 10s track deadline");
            assert_eq!(result, Err(MediaError::ScreenUnavailable));
            assert_eq!(
                attempts.get(),
                1,
                "no second unavailable-track poll after revocation"
            );
            if let Some(next) = replacement.get() {
                assert!(signal.accepts(next));
            }
        }
    }

    #[tokio::test]
    async fn a_track_appearing_concurrently_with_revocation_is_not_accepted() {
        let signal = IntentSignal::default();
        let permit = ScreenPermit::fresh().0;
        signal.publish(permit);
        assert_eq!(
            wait_for_track(
                || signal.accepts(permit),
                || {
                    signal.cancel();
                    Some(7)
                }
            )
            .await,
            Err(MediaError::ScreenUnavailable)
        );
    }
}
