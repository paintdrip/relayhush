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

/// Recovery is limited to a recently released *same* live source, within this
/// session. A first or different source keeps the original unmodified wait.
pub(crate) fn recent_same_source<T: PartialEq>(
    released: Option<(&T, std::time::Instant)>,
    requested: &T,
    now: std::time::Instant,
) -> bool {
    released.is_some_and(|(source, at)| {
        source == requested
            && now
                .checked_duration_since(at)
                .is_some_and(|age| age <= Duration::from_secs(3))
    })
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum RepairAction {
    Reassert,
    Detach,
    Resume,
}

#[derive(Clone, Copy)]
struct RepairTiming {
    first: Duration,
    reset: Duration,
    settle: Duration,
    last: Duration,
    poll: Duration,
}
const REPAIR_TIMING: RepairTiming = RepairTiming {
    first: Duration::from_millis(500),
    reset: Duration::from_secs(1),
    settle: Duration::from_millis(500),
    last: Duration::from_millis(1500),
    poll: Duration::from_millis(30),
};
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum RepairPhase {
    Initial,
    Reasserted(Duration),
    Detached(Duration),
    Resumed(Duration),
    Finished,
}
struct RepairPlan {
    phase: RepairPhase,
    timing: RepairTiming,
}
impl RepairPlan {
    fn new(timing: RepairTiming) -> Self {
        Self {
            phase: RepairPhase::Initial,
            timing,
        }
    }
    fn may_accept(&self) -> bool {
        !matches!(self.phase, RepairPhase::Detached(_))
    }
    fn next(&self, elapsed: Duration) -> Option<RepairAction> {
        match self.phase {
            RepairPhase::Initial if elapsed >= self.timing.first => Some(RepairAction::Reassert),
            RepairPhase::Reasserted(at) if elapsed.saturating_sub(at) >= self.timing.reset => {
                Some(RepairAction::Detach)
            }
            RepairPhase::Detached(at) if elapsed.saturating_sub(at) >= self.timing.settle => {
                Some(RepairAction::Resume)
            }
            RepairPhase::Resumed(at) if elapsed.saturating_sub(at) >= self.timing.last => {
                Some(RepairAction::Reassert)
            }
            _ => None,
        }
    }
    fn applied(&mut self, action: RepairAction, elapsed: Duration) {
        self.phase = match (self.phase, action) {
            (RepairPhase::Initial, RepairAction::Reassert) => RepairPhase::Reasserted(elapsed),
            (RepairPhase::Reasserted(_), RepairAction::Detach) => RepairPhase::Detached(elapsed),
            (RepairPhase::Detached(_), RepairAction::Resume) => RepairPhase::Resumed(elapsed),
            (RepairPhase::Resumed(_), RepairAction::Reassert) => RepairPhase::Finished,
            _ => unreachable!("invalid bounded screen recovery transition"),
        };
    }
}

/// LiveKit 0.15 detaches the local SDK track synchronously on unsubscribe but
/// sends subscribe/unsubscribe updates on separate asynchronous tasks. The
/// rapid close/reopen path can therefore leave a current permit without a fresh
/// attachment. Reconcile only the explicitly reselected source: one positive
/// reassert, one detach/quiet/resume transition, one final positive reassert;
/// the caller's original ten-second deadline remains unchanged. Cancellation
/// is checked at each poll and around each native operation. No track is
/// accepted during the detached quiet interval, and no retry occurs on attach.
pub(crate) async fn wait_for_track_with_repair<T>(
    current: impl FnMut() -> bool,
    track: impl FnMut() -> Option<T>,
    repair: impl FnMut(RepairAction) -> Result<bool, MediaError>,
) -> Result<T, MediaError> {
    wait_with_timing(current, track, repair, REPAIR_TIMING).await
}
async fn wait_with_timing<T>(
    mut current: impl FnMut() -> bool,
    mut track: impl FnMut() -> Option<T>,
    mut repair: impl FnMut(RepairAction) -> Result<bool, MediaError>,
    timing: RepairTiming,
) -> Result<T, MediaError> {
    let start = tokio::time::Instant::now();
    let mut plan = RepairPlan::new(timing);
    loop {
        if !current() {
            return Err(MediaError::ScreenUnavailable);
        }
        let observed = track();
        if !current() {
            return Err(MediaError::ScreenUnavailable);
        }
        if plan.may_accept()
            && let Some(track) = observed
        {
            return Ok(track);
        }
        if let Some(action) = plan.next(start.elapsed()) {
            if !current() {
                return Err(MediaError::ScreenUnavailable);
            }
            // False means attachment won the race before a non-resume repair;
            // no native action occurred and the next observation can accept it.
            let applied = repair(action)?;
            if !current() {
                return Err(MediaError::ScreenUnavailable);
            }
            if applied {
                plan.applied(action, start.elapsed());
            } else if action == RepairAction::Resume {
                return Err(MediaError::ScreenUnavailable);
            } else {
                // A real attachment won the race. Never restart recovery on
                // this permit, even if a later callback detaches that track.
                plan.phase = RepairPhase::Finished;
            }
        }
        tokio::time::sleep(timing.poll).await;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{IntentSignal, ScreenPermit};
    use std::cell::Cell;

    const FAST: RepairTiming = RepairTiming {
        first: Duration::from_millis(10),
        reset: Duration::from_millis(20),
        settle: Duration::from_millis(15),
        last: Duration::from_millis(20),
        poll: Duration::from_millis(2),
    };

    #[test]
    fn recovery_schedule_is_bounded_and_only_recent_same_source_qualifies() {
        let now = std::time::Instant::now();
        assert!(!recent_same_source::<u32>(None, &1, now));
        assert!(!recent_same_source(Some((&1, now)), &2, now));
        assert!(!recent_same_source(
            Some((&1, now - Duration::from_secs(4))),
            &1,
            now
        ));
        assert!(recent_same_source(Some((&1, now)), &1, now));
        assert!(!recent_same_source(
            Some((&("old-publisher", 1), now)),
            &("new-publisher", 1),
            now
        ));
        let mut plan = RepairPlan::new(REPAIR_TIMING);
        assert_eq!(plan.next(Duration::from_millis(499)), None);
        assert_eq!(
            plan.next(Duration::from_millis(500)),
            Some(RepairAction::Reassert)
        );
        plan.applied(RepairAction::Reassert, Duration::from_millis(500));
        assert_eq!(
            plan.next(Duration::from_millis(1500)),
            Some(RepairAction::Detach)
        );
        plan.applied(RepairAction::Detach, Duration::from_millis(1500));
        assert!(!plan.may_accept());
        assert_eq!(plan.next(Duration::from_millis(1999)), None);
        assert_eq!(
            plan.next(Duration::from_millis(2000)),
            Some(RepairAction::Resume)
        );
        plan.applied(RepairAction::Resume, Duration::from_millis(2000));
        assert!(plan.may_accept());
        assert_eq!(
            plan.next(Duration::from_millis(3500)),
            Some(RepairAction::Reassert)
        );
        plan.applied(RepairAction::Reassert, Duration::from_millis(3500));
        assert_eq!(plan.next(Duration::from_secs(9)), None);
    }

    #[tokio::test]
    async fn first_or_already_attached_source_does_not_send_recovery_actions() {
        let observed = Cell::new(0);
        let result = wait_for_track(
            || true,
            || {
                observed.set(observed.get() + 1);
                (observed.get() == 20).then_some(1)
            },
        )
        .await;
        assert_eq!(result, Ok(1));
        assert_eq!(observed.get(), 20);
        let result = wait_for_track_with_repair(
            || true,
            || Some(2),
            |_| panic!("attached source must not retry"),
        )
        .await;
        assert_eq!(result, Ok(2));
    }

    #[tokio::test]
    async fn late_track_during_detach_and_re_revocation_never_resume_or_accept() {
        let signal = IntentSignal::default();
        let permit = ScreenPermit::fresh().0;
        signal.publish(permit);
        let detached = Cell::new(false);
        let actions = Cell::new(0);
        // Test the production wrapper and actual repair timing, including its
        // non-native test build where no SFU caller otherwise exists.
        let result = tokio::time::timeout(
            Duration::from_secs(5),
            wait_for_track_with_repair(
                || signal.accepts(permit),
                || {
                    if detached.get() {
                        signal.cancel();
                        return Some(99);
                    }
                    None
                },
                |action| {
                    actions.set(actions.get() + 1);
                    if action == RepairAction::Detach {
                        detached.set(true);
                    }
                    assert_ne!(action, RepairAction::Resume);
                    Ok(true)
                },
            ),
        )
        .await
        .unwrap();
        assert_eq!(result, Err(MediaError::ScreenUnavailable));
        assert_eq!(actions.get(), 2);
    }

    #[tokio::test]
    async fn different_sid_replacement_during_pending_detach_never_resumes_old_source() {
        let signal = IntentSignal::default();
        let old = ScreenPermit::fresh().0;
        signal.publish(old);
        let source = Cell::new(1);
        let new = Cell::new(None);
        let actions = Cell::new(0);
        let result = tokio::time::timeout(
            Duration::from_millis(300),
            wait_with_timing(
                || signal.accepts(old) && source.get() == 1,
                || None::<u8>,
                |action| {
                    assert_eq!(source.get(), 1);
                    actions.set(actions.get() + 1);
                    if action == RepairAction::Detach {
                        let next = ScreenPermit::fresh().0;
                        source.set(2);
                        signal.publish(next);
                        new.set(Some(next));
                    }
                    assert_ne!(action, RepairAction::Resume);
                    Ok(true)
                },
                FAST,
            ),
        )
        .await
        .unwrap();
        assert_eq!(result, Err(MediaError::ScreenUnavailable));
        assert_eq!(actions.get(), 2);
        assert!(signal.accepts(new.get().unwrap()));
        assert_eq!(source.get(), 2);
    }

    #[tokio::test]
    async fn late_same_source_track_is_not_accepted_until_resume() {
        let detached = Cell::new(false);
        let resumed = Cell::new(false);
        let result = tokio::time::timeout(
            Duration::from_millis(300),
            wait_with_timing(
                || true,
                || detached.get().then_some(if resumed.get() { 8 } else { 7 }),
                |action| {
                    if action == RepairAction::Detach {
                        detached.set(true);
                    }
                    if action == RepairAction::Resume {
                        resumed.set(true);
                    }
                    Ok(true)
                },
                FAST,
            ),
        )
        .await
        .unwrap();
        assert_eq!(result, Ok(8));
        assert!(resumed.get());
    }

    #[tokio::test]
    async fn real_attachment_winning_a_repair_race_never_restarts_recovery() {
        let observed = Cell::new(false);
        let calls = Cell::new(0);
        let result = tokio::time::timeout(
            Duration::from_millis(300),
            wait_with_timing(
                || true,
                || observed.get().then_some(9),
                |action| {
                    assert_eq!(action, RepairAction::Reassert);
                    calls.set(calls.get() + 1);
                    observed.set(true);
                    Ok(false)
                },
                FAST,
            ),
        )
        .await
        .unwrap();
        assert_eq!(result, Ok(9));
        assert_eq!(calls.get(), 1);
    }

    #[tokio::test]
    async fn quick_close_reopen_requires_fresh_attachment_not_just_missing_track_poll() {
        let signal = IntentSignal::default();
        let old = ScreenPermit::fresh().0;
        signal.publish(old);
        signal.cancel();
        let next = ScreenPermit::fresh().0;
        signal.publish(next);
        let detached = Cell::new(false);
        let attached = Cell::new(false);
        let result=tokio::time::timeout(
            Duration::from_millis(300),
            wait_with_timing(
                || signal.accepts(next),
                || attached.get().then_some(7),
                |action| {
                    assert!(signal.accepts(next));
                    match action {
                        RepairAction::Reassert => {},
                        RepairAction::Detach => detached.set(true),
                        RepairAction::Resume => { assert!(detached.get()); attached.set(true); }
                    }
                    Ok(true)
                }, FAST,
            ),
        ).await.expect("explicit reopened source must recover fresh SDK attachment inside the original deadline");
        assert_eq!(result, Ok(7));
        assert!(!signal.accepts(old));
    }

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
