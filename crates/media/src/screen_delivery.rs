//! Single pending capture frame. Screen captures are change-driven: a quiet
//! window may never produce another callback after one final repaint.
use std::time::{Duration, Instant};

pub struct LatestScreenFrame<T> {
    pending: Option<T>,
    last_attempt: Option<Instant>,
}

impl<T> Default for LatestScreenFrame<T> {
    fn default() -> Self {
        Self {
            pending: None,
            last_attempt: None,
        }
    }
}

impl<T> LatestScreenFrame<T> {
    pub fn replace(&mut self, frame: T) {
        self.pending = Some(frame);
    }
    pub fn has_pending(&self) -> bool {
        self.pending.is_some()
    }
    pub fn clear(&mut self) {
        self.pending = None;
        self.last_attempt = None;
    }

    /// Keep a refused frame until a later tick; a newer capture supersedes it.
    /// No queue growth, timer thread or resubmission after a successful delivery.
    pub fn deliver<E>(
        &mut self,
        now: Instant,
        cadence: Duration,
        sink: impl FnOnce(&T) -> Result<bool, E>,
    ) -> Result<bool, E> {
        let Some(frame) = self.pending.as_ref() else {
            return Ok(false);
        };
        if self
            .last_attempt
            .is_some_and(|last| now.saturating_duration_since(last) < cadence)
        {
            return Ok(false);
        }
        self.last_attempt = Some(now);
        match sink(frame) {
            Ok(false) => Ok(false),
            Ok(true) => {
                self.pending = None;
                Ok(true)
            }
            Err(error) => {
                self.clear();
                Err(error)
            }
        }
    }
}
