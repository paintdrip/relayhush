//! Origin-bound, explicitly initiated Windows session storage. Only the canonical nonsecret
//! last origin is stored in eframe preferences. No I/O in render or media threads.
use relayhush_desktop::{Endpoint, invite_link::SignInDestination};
use relayhush_platform::credentials::{self, CredentialOrigin, RememberedToken};
use std::sync::mpsc::{self, Receiver, SyncSender};

pub(crate) const KEY: &str = "relayhush-opt-in-last-origin-v1";
pub(crate) fn saved_origin(raw: &str) -> Option<String> {
    let e = SignInDestination::parse(raw)
        .ok()?
        .for_account_recovery()
        .ok()?;
    if raw.trim_end_matches('/') != e.origin() {
        return None;
    }
    Some(e.origin().into())
}
pub(crate) fn matches_origin(typed: &str, saved: &str) -> bool {
    SignInDestination::parse(typed)
        .ok()
        .and_then(|d| d.for_account_recovery().ok())
        .is_some_and(|e| e.origin() == saved)
}
fn is_rejected_token(saved: Option<&RememberedToken>, rejected: &RememberedToken) -> bool {
    saved.is_some_and(|saved| saved.expose() == rejected.expose())
}
enum Op {
    Save(RememberedToken),
    Recall,
    Forget,
    ForgetIfMatches(RememberedToken),
}
struct Job {
    sequence: u64,
    origin: Endpoint,
    op: Op,
}
pub(crate) enum ResultKind {
    Saved,
    Token(RememberedToken),
    Missing,
    Forgotten,
    Revoked,
    Unchanged,
    Error,
}
pub(crate) struct Event {
    pub origin: Endpoint,
    pub kind: ResultKind,
}
pub(crate) struct Store {
    send: Option<SyncSender<Job>>,
    receive: Receiver<(u64, Event)>,
    next: u64,
    pending: Option<u64>,
}
impl Store {
    pub(crate) fn spawn(ctx: crate::service_ui::ServiceUi) -> Self {
        let (send, jobs) = mpsc::sync_channel::<Job>(3);
        let (tx, receive) = mpsc::channel();
        let active = credentials::supported()
            && std::thread::Builder::new()
                .name("relayhush-session-vault".into())
                .spawn(move || {
                    while let Ok(Job {
                        sequence,
                        origin,
                        op,
                    }) = jobs.recv()
                    {
                        let result =
                            CredentialOrigin::parse(origin.origin()).and_then(|key| match op {
                                Op::Save(secret) => {
                                    credentials::remember(&key, &secret).map(|()| ResultKind::Saved)
                                }
                                Op::Forget => {
                                    credentials::forget(&key).map(|()| ResultKind::Forgotten)
                                }
                                Op::ForgetIfMatches(rejected) => {
                                    if is_rejected_token(
                                        credentials::recall(&key)?.as_ref(),
                                        &rejected,
                                    ) {
                                        credentials::forget(&key).map(|()| ResultKind::Revoked)
                                    } else {
                                        Ok(ResultKind::Unchanged)
                                    }
                                }
                                Op::Recall => credentials::recall(&key)
                                    .map(|o| o.map_or(ResultKind::Missing, ResultKind::Token)),
                            });
                        if tx
                            .send((
                                sequence,
                                Event {
                                    origin,
                                    kind: result.unwrap_or(ResultKind::Error),
                                },
                            ))
                            .is_err()
                        {
                            break;
                        }
                        ctx.request_repaint();
                    }
                })
                .is_ok();
        Self {
            send: active.then_some(send),
            receive,
            next: 0,
            pending: None,
        }
    }
    pub(crate) fn available(&self) -> bool {
        self.send.is_some()
    }
    pub(crate) fn busy(&self) -> bool {
        self.pending.is_some()
    }
    fn enqueue(&mut self, origin: Endpoint, op: Op) -> bool {
        if self.busy() {
            return false;
        }
        let Some(tx) = &self.send else {
            return false;
        };
        self.next = self.next.wrapping_add(1);
        if tx
            .try_send(Job {
                sequence: self.next,
                origin,
                op,
            })
            .is_ok()
        {
            self.pending = Some(self.next);
            true
        } else {
            false
        }
    }
    pub(crate) fn save(&mut self, e: Endpoint, token: &str) -> bool {
        RememberedToken::new(token).is_ok_and(|s| self.enqueue(e, Op::Save(s)))
    }
    pub(crate) fn recall(&mut self, e: Endpoint) -> bool {
        self.enqueue(e, Op::Recall)
    }
    pub(crate) fn forget(&mut self, e: Endpoint) -> bool {
        self.enqueue(e, Op::Forget)
    }
    pub(crate) fn forget_if_matches(&mut self, e: Endpoint, rejected: &str) -> bool {
        // An older queued recall must not reconnect after an observed auth failure.
        // One FIFO worker also orders this after any already-started save.
        self.pending = None;
        RememberedToken::new(rejected)
            .is_ok_and(|token| self.enqueue(e, Op::ForgetIfMatches(token)))
    }
    pub(crate) fn poll(&mut self) -> Option<Event> {
        while let Ok((sequence, event)) = self.receive.try_recv() {
            if self.pending == Some(sequence) {
                self.pending = None;
                return Some(event);
            }
        }
        None
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn revocation_preserves_a_different_saved_account_or_empty_store() {
        let a = RememberedToken::new(&"A".repeat(43)).unwrap();
        let b = RememberedToken::new(&"B".repeat(43)).unwrap();
        assert!(is_rejected_token(Some(&a), &a));
        assert!(!is_rejected_token(Some(&b), &a));
        assert!(!is_rejected_token(None, &a));
    }
    #[test]
    fn restored_hint_never_accepts_an_invitation_or_authenticated_userinfo_or_redirect_path() {
        let good = "https://chosen.example";
        assert_eq!(saved_origin(good).as_deref(), Some(good));
        for bad in [
            "",
            "https://other.invalid@chosen.example",
            "https://chosen.example/invite#abc",
            "https://chosen.example/a/..",
            "http://remote.invalid",
        ] {
            assert!(saved_origin(bad).is_none());
        }
        assert!(!matches_origin(
            &format!("{good}/invite#{}", "a".repeat(43)),
            good
        ));
        assert!(!matches_origin("https://other.invalid", good));
        assert!(matches_origin("https://CHOSEN.example:443", good));
    }
}
