//! Sender statistics are read-only and optional. Neither a slow getStats callback
//! nor a missing report can delay the member's control, PCM or screen-frame pump.
use super::*;
use crate::health::HealthSampler;
use crate::{
    MediaHealth,
    pending_health::{ReadSlot, current_sample},
};

#[derive(Clone, PartialEq, Eq)]
pub(super) struct Scope {
    session: u64,
    mic: Option<(TrackSid, u64)>,
    screen: Option<(TrackSid, ScreenPermit)>,
}
#[derive(Default)]
pub(super) struct History {
    revision: u64,
    counters: HealthSampler,
}
impl History {
    fn begin(&self) -> (u64, HealthSampler) {
        (self.revision, self.counters.clone())
    }
    fn commit(&mut self, revision: u64, next: HealthSampler) -> bool {
        if self.revision != revision {
            return false;
        }
        let Some(n) = self.revision.checked_add(1) else {
            return false;
        };
        self.revision = n;
        self.counters = next;
        true
    }
}
// The queued result contains only reduced measurements and their small
// counter history. Full candidate, certificate and per-track reports die in gather().
pub(super) struct Aggregate {
    value: MediaHealth,
    counters: HealthSampler,
    revision: u64,
    requested: Instant,
}
pub(super) type Slot = ReadSlot<Scope, Aggregate>;
struct Inputs {
    scope: Scope,
    mic: Option<LocalAudioTrack>,
    screen: Option<LocalVideoTrack>,
    room: Arc<Room>,
}
impl Inputs {
    async fn gather(self, (revision, mut counters): (u64, HealthSampler)) -> Aggregate {
        let limit = Duration::from_secs(2);
        let requested = Instant::now();
        let (audio, video, room) = tokio::join!(
            async {
                if let Some(t) = self.mic {
                    tokio::time::timeout(limit, t.get_stats())
                        .await
                        .ok()
                        .and_then(Result::ok)
                        .unwrap_or_default()
                } else {
                    Vec::new()
                }
            },
            async {
                if let Some(t) = self.screen {
                    tokio::time::timeout(limit, t.get_stats())
                        .await
                        .ok()
                        .and_then(Result::ok)
                        .unwrap_or_default()
                } else {
                    Vec::new()
                }
            },
            async {
                tokio::time::timeout(limit, self.room.get_stats())
                    .await
                    .ok()
                    .and_then(Result::ok)
                    .map(|s| s.publisher_stats)
                    .unwrap_or_default()
            },
        );
        let value = counters.sample(&audio, &video, &room, Instant::now());
        Aggregate {
            value,
            counters,
            revision,
            requested,
        }
    }
}
impl VoiceSession {
    fn health_inputs(&self) -> Option<Inputs> {
        if !self.is_connected() {
            return None;
        }
        let s = self.state.lock().unwrap_or_else(|e| e.into_inner());
        let epoch = s.gate.epoch;
        let mic = s
            .track
            .as_ref()
            .filter(|t| {
                s.gate.can_transmit()
                    && self.signals.accepts_mic(UnmutePermit(epoch))
                    && t.is_enabled()
                    && !t.is_muted()
            })
            .cloned();
        let screen = s
            .screen
            .as_ref()
            .filter(|v| v.active && self.signals.screen.accepts(v.permit.0));
        Some(Inputs {
            scope: Scope {
                session: self.signals.generation.0,
                mic: mic.as_ref().map(|t| (t.sid(), epoch)),
                screen: screen.map(|v| (v.track.sid(), v.permit)),
            },
            mic,
            screen: screen.map(|v| v.track.clone()),
            room: self.room.clone(),
        })
    }
    fn accept_health(&self, scope: &Scope, data: Aggregate) -> Option<MediaHealth> {
        let current = self.health_inputs()?;
        if !current_sample(scope, &current.scope, data.requested, Instant::now()) {
            return None;
        }
        let valid = self
            .health_sampler
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .commit(data.revision, data.counters);
        valid.then_some(data.value)
    }
    fn health_baseline(&self) -> (u64, HealthSampler) {
        self.health_sampler
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .begin()
    }
    /// Nonblocking single-flight polling for the RTC control worker. A slow SDK
    /// callback can consume its own two-second budget, never the command pump's.
    pub fn poll_media_health(&mut self) -> Option<MediaHealth> {
        if !self.is_connected() {
            self.health_read.cancel();
            return None;
        }
        let finished = self.health_read.take().map(|(key, data)| {
            data.and_then(|data| self.accept_health(&key, data))
                .unwrap_or_default()
        });
        let now = Instant::now();
        if self.health_read.due(now, Duration::from_secs(2))
            && let Some(input) = self.health_inputs()
        {
            self.health_read.start_on(
                &self.runtime,
                input.scope.clone(),
                now,
                input.gather(self.health_baseline()),
            );
        }
        finished
    }
    /// On-demand observation for non-control callers. Never captures or changes a device.
    pub async fn media_health(&self) -> MediaHealth {
        let Some(input) = self.health_inputs() else {
            return MediaHealth::default();
        };
        let scope = input.scope.clone();
        self.accept_health(&scope, input.gather(self.health_baseline()).await)
            .unwrap_or_default()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn concurrent_older_observation_cannot_replace_the_newer_sampler_history() {
        let mut history = History::default();
        let (old, old_state) = history.begin();
        let (first, first_state) = history.begin();
        assert_eq!(old, first);
        assert!(history.commit(first, first_state));
        assert!(!history.commit(old, old_state));
        let (next, state) = history.begin();
        assert_ne!(old, next);
        assert!(history.commit(next, state));
    }
}
