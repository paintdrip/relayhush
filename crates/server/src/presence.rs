//! Account-level connection lease. Never persist or expose timestamps, session ids or IPs.
use std::{
    collections::HashMap,
    time::{Duration, Instant},
};
const TTL: Duration = Duration::from_secs(90);
#[derive(Default)]
struct Seen {
    desktop: Option<Instant>,
    legacy: bool,
}
#[derive(Default)]
pub(super) struct Presence(HashMap<i64, Seen>);
impl Presence {
    pub(super) fn observe(&mut self, user: i64, modern: bool, ordinary_legacy: bool, now: Instant) {
        if modern {
            self.0.entry(user).or_default().desktop = Some(now);
        } else if ordinary_legacy {
            // Old clients never promised idle heartbeats. Once observed, absence
            // of a modern lease cannot prove that all old sessions disconnected.
            self.0.entry(user).or_default().legacy = true;
        }
    }
    pub(super) fn online(&self, user: i64, now: Instant) -> Option<bool> {
        let seen = self.0.get(&user)?;
        let stamp = seen.desktop?;
        if now.duration_since(stamp) < TTL {
            Some(true)
        } else if seen.legacy {
            None
        } else {
            Some(false)
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn expiry_resumes_and_multiple_clients_share_the_same_account_lease() {
        let t = Instant::now();
        let mut p = Presence::default();
        assert_eq!(p.online(1, t), None);
        p.observe(1, true, false, t);
        assert_eq!(p.online(1, t + Duration::from_secs(89)), Some(true));
        p.observe(1, true, false, t + Duration::from_secs(80)); // another session
        assert_eq!(p.online(1, t + Duration::from_secs(90)), Some(true));
        assert_eq!(p.online(1, t + Duration::from_secs(170)), Some(false));
        p.observe(1, true, false, t + Duration::from_secs(180));
        assert_eq!(p.online(1, t + Duration::from_secs(180)), Some(true));
        assert_eq!(Presence::default().online(1, t), None); // process restart
        assert_eq!(p.online(2, t), None);
    }
    #[test]
    fn older_uninstrumented_sessions_are_unknown_not_false_offline() {
        let t = Instant::now();
        let mut p = Presence::default();
        p.observe(1, false, true, t);
        assert_eq!(p.online(1, t), None);
        p.observe(1, true, false, t);
        assert_eq!(p.online(1, t), Some(true));
        assert_eq!(p.online(1, t + TTL), None);
        p.observe(2, true, false, t);
        p.observe(2, false, false, t); // non-desktop worker doesn't invalidate a modern lease
        assert_eq!(p.online(2, t + TTL), Some(false));
    }
}
