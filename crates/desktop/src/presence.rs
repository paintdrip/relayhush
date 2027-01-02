//! One schedule for nickname refresh, visible contacts and idle connection proof.
use std::time::{Duration, Instant};
pub const CONTACT_PERIOD: Duration = Duration::from_secs(16);
pub const HEARTBEAT_PERIOD: Duration = Duration::from_secs(30);
pub const SNAPSHOT_MAX_AGE: Duration = Duration::from_secs(75);
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Refresh {
    Contacts,
    Spaces,
    Idle,
}
#[derive(Default)]
pub struct Schedule {
    last_success: Option<Instant>,
    last_contact: Option<Instant>,
    last_spaces: Option<Instant>,
    last_idle: Option<Instant>,
    snapshot: Option<Instant>,
}
impl Schedule {
    fn elapsed(since: Option<Instant>, now: Instant, period: Duration) -> bool {
        since.is_none_or(|stamp| now.duration_since(stamp) >= period)
    }
    pub fn success(&mut self, now: Instant) {
        self.last_success = Some(now);
    }
    pub fn attempted(&mut self, refresh: Refresh, now: Instant) {
        match refresh {
            Refresh::Contacts => self.last_contact = Some(now),
            Refresh::Spaces => self.last_spaces = Some(now),
            Refresh::Idle => self.last_idle = Some(now),
        }
    }
    pub fn contacts_received(&mut self, now: Instant) {
        self.snapshot = Some(now);
        self.last_contact = Some(now);
    }
    pub fn invalidate_contacts(&mut self) {
        self.snapshot = None;
    }
    pub fn due(&self, now: Instant, contacts_open: bool, active_dm: bool) -> Option<Refresh> {
        if contacts_open {
            return Self::elapsed(self.last_contact, now, CONTACT_PERIOD)
                .then_some(Refresh::Contacts);
        }
        if active_dm {
            return Self::elapsed(self.last_spaces, now, CONTACT_PERIOD).then_some(Refresh::Spaces);
        }
        if Self::elapsed(self.last_success, now, HEARTBEAT_PERIOD)
            && Self::elapsed(self.last_idle, now, HEARTBEAT_PERIOD)
        {
            Some(Refresh::Idle)
        } else {
            None
        }
    }
    pub fn known(&self, now: Instant, value: Option<bool>) -> Option<bool> {
        if self
            .snapshot
            .is_some_and(|stamp| now.duration_since(stamp) < SNAPSHOT_MAX_AGE)
        {
            value
        } else {
            None
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn idle_heartbeat_reuses_success_and_is_rate_limited() {
        let t = Instant::now();
        let mut s = Schedule::default();
        s.success(t);
        assert_eq!(s.due(t + Duration::from_secs(29), false, false), None);
        assert_eq!(
            s.due(t + HEARTBEAT_PERIOD, false, false),
            Some(Refresh::Idle)
        );
        s.attempted(Refresh::Idle, t + HEARTBEAT_PERIOD);
        assert_eq!(s.due(t + Duration::from_secs(31), false, false), None);
        s.success(t + Duration::from_secs(58));
        assert_eq!(s.due(t + Duration::from_secs(60), false, false), None);
    }
    #[test]
    fn visible_contacts_and_active_dm_only_share_the_refresh_schedule() {
        let t = Instant::now();
        let mut s = Schedule::default();
        s.success(t);
        assert_eq!(s.due(t, true, true), Some(Refresh::Contacts));
        s.attempted(Refresh::Contacts, t);
        assert_eq!(s.due(t + Duration::from_secs(1), true, false), None);
        assert_eq!(
            s.due(t + CONTACT_PERIOD, true, false),
            Some(Refresh::Contacts)
        );
        assert_eq!(s.due(t + CONTACT_PERIOD, false, false), None);
        assert_eq!(
            s.due(t + CONTACT_PERIOD, false, true),
            Some(Refresh::Spaces)
        );
    }
    #[test]
    fn missing_or_stale_snapshot_is_unknown_but_short_loss_does_not_flicker() {
        let t = Instant::now();
        let mut s = Schedule::default();
        assert_eq!(s.known(t, Some(true)), None);
        s.contacts_received(t);
        assert_eq!(s.known(t + Duration::from_secs(20), Some(true)), Some(true));
        assert_eq!(
            s.known(t + Duration::from_secs(20), Some(false)),
            Some(false)
        );
        assert_eq!(s.known(t, None), None);
        assert_eq!(s.known(t + SNAPSHOT_MAX_AGE, Some(true)), None);
        s.contacts_received(t + SNAPSHOT_MAX_AGE);
        assert_eq!(s.known(t + SNAPSHOT_MAX_AGE, Some(false)), Some(false));
        s.invalidate_contacts();
        assert_eq!(s.known(t + SNAPSHOT_MAX_AGE, Some(false)), None);
    }
}
