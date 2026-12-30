//! Opt-in selected-process audio. No system or microphone fallback.
use std::{
    collections::VecDeque,
    sync::{Arc, Mutex},
    time::{Duration, Instant},
};

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum AppAudioError {
    Unsupported,
    NotApproved,
    InvalidTarget,
    InvalidFrame,
    Os(String),
}
impl std::fmt::Display for AppAudioError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Os(s) => write!(f, "Process audio: {s}"),
            e => write!(f, "{e:?}"),
        }
    }
}
impl std::error::Error for AppAudioError {}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ProcessTarget {
    pid: u32,
    name: String,
    created: u64,
}
impl ProcessTarget {
    pub fn pid(&self) -> u32 {
        self.pid
    }
    pub fn name(&self) -> &str {
        &self.name
    }
}
pub const SAMPLE_RATE: u32 = 48_000;
pub const CHANNELS: u16 = 2;
pub const SAMPLES_PER_FRAME: usize = 960;
#[cfg(any(windows, test))]
const QUEUE_LIMIT: usize = 5;
const MAX_FRAME_AGE: Duration = Duration::from_millis(100);
#[derive(Debug)]
pub struct PcmFrame {
    samples: Vec<i16>,
}
impl PcmFrame {
    pub fn new(samples: Vec<i16>) -> Result<Self, AppAudioError> {
        if samples.len() != SAMPLES_PER_FRAME {
            return Err(AppAudioError::InvalidFrame);
        }
        Ok(Self { samples })
    }
    pub fn samples(&self) -> &[i16] {
        &self.samples
    }
    pub fn into_samples(self) -> Vec<i16> {
        self.samples
    }
}
#[derive(Debug, Copy, Clone, PartialEq, Eq)]
pub enum AppAudioStatus {
    Starting,
    Running,
    Stopped,
    Ended,
    Failed,
}
#[derive(Debug)]
struct Queue {
    status: AppAudioStatus,
    frames: VecDeque<(Instant, PcmFrame)>,
    error: Option<String>,
}
#[derive(Debug, Clone)]
pub struct PcmSource(Arc<Mutex<Queue>>);
impl PcmSource {
    #[cfg(any(windows, test))]
    fn new() -> Self {
        Self(Arc::new(Mutex::new(Queue {
            status: AppAudioStatus::Starting,
            frames: VecDeque::with_capacity(QUEUE_LIMIT),
            error: None,
        })))
    }
    #[cfg(any(windows, test))]
    fn mark_running(&self) -> bool {
        let Ok(mut q) = self.0.lock() else {
            return false;
        };
        if q.status != AppAudioStatus::Starting {
            return false;
        }
        q.status = AppAudioStatus::Running;
        true
    }
    #[cfg(any(windows, test))]
    fn push(&self, frame: PcmFrame) -> bool {
        let Ok(mut q) = self.0.lock() else {
            return false;
        };
        if q.status != AppAudioStatus::Running {
            return false;
        }
        while q.frames.len() >= QUEUE_LIMIT {
            q.frames.pop_front();
        }
        q.frames.push_back((Instant::now(), frame));
        true
    }
    pub fn next(&self) -> Option<PcmFrame> {
        self.next_with_deadline().map(|(frame, _)| frame)
    }
    /// Keep the enqueue time's limit across any later worker scheduling.
    pub fn next_with_deadline(&self) -> Option<(PcmFrame, Instant)> {
        let mut q = self.0.lock().ok()?;
        if q.status != AppAudioStatus::Running {
            return None;
        }
        while let Some((at, frame)) = q.frames.pop_front() {
            let latest_start = at + MAX_FRAME_AGE;
            if Instant::now() <= latest_start {
                return Some((frame, latest_start));
            }
        }
        None
    }
    pub fn stop(&self) {
        self.close(AppAudioStatus::Stopped);
    }
    pub fn status(&self) -> AppAudioStatus {
        self.0
            .lock()
            .map(|q| q.status)
            .unwrap_or(AppAudioStatus::Failed)
    }
    pub fn error(&self) -> Option<String> {
        self.0.lock().ok()?.error.clone()
    }
    fn close(&self, status: AppAudioStatus) {
        if let Ok(mut q) = self.0.lock()
            && matches!(q.status, AppAudioStatus::Starting | AppAudioStatus::Running)
        {
            q.status = status;
            q.frames.clear();
        }
    }
    #[cfg(windows)]
    fn fail(&self, error: AppAudioError) {
        if let Ok(mut q) = self.0.lock()
            && matches!(q.status, AppAudioStatus::Starting | AppAudioStatus::Running)
        {
            q.error = Some(error.to_string());
            q.status = AppAudioStatus::Failed;
            q.frames.clear();
        }
    }
}
pub struct AppAudioSession {
    source: PcmSource,
}
impl AppAudioSession {
    pub fn source(&self) -> PcmSource {
        self.source.clone()
    }
    /// Atomically revoke the source, discard queued PCM and signal the worker to stop.
    /// No waiting for native callbacks on the UI thread.
    pub fn stop(&self) {
        self.source.close(AppAudioStatus::Stopped);
    }
}
impl Drop for AppAudioSession {
    fn drop(&mut self) {
        self.stop()
    }
}
#[cfg(windows)]
mod native;
pub fn list_targets() -> Result<Vec<ProcessTarget>, AppAudioError> {
    #[cfg(windows)]
    {
        native::list_targets()
    }
    #[cfg(not(windows))]
    {
        Err(AppAudioError::Unsupported)
    }
}
pub fn start(
    target: &ProcessTarget,
    explicitly_approved: bool,
) -> Result<AppAudioSession, AppAudioError> {
    if !explicitly_approved {
        return Err(AppAudioError::NotApproved);
    }
    #[cfg(windows)]
    {
        native::start(target)
    }
    #[cfg(not(windows))]
    {
        let _ = target;
        Err(AppAudioError::Unsupported)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn stopped_source_cannot_receive_or_retain_pcm() {
        let source = PcmSource::new();
        assert!(source.mark_running());
        assert!(source.push(PcmFrame::new(vec![1; SAMPLES_PER_FRAME]).unwrap()));
        source.close(AppAudioStatus::Stopped);
        assert!(source.next().is_none());
        assert!(!source.push(PcmFrame::new(vec![1; SAMPLES_PER_FRAME]).unwrap()));
        assert!(!source.mark_running());
    }
    #[test]
    fn queue_retains_only_recent_frames() {
        let source = PcmSource::new();
        source.mark_running();
        for n in 0..10 {
            source.push(PcmFrame::new(vec![n; SAMPLES_PER_FRAME]).unwrap());
        }
        for n in 5..10 {
            assert_eq!(source.next().unwrap().samples()[0], n);
        }
        assert!(source.next().is_none());
    }
    #[test]
    fn native_submission_keeps_the_original_expiry_and_owned_samples() {
        let source = PcmSource::new();
        source.mark_running();
        let data = vec![37_i16; SAMPLES_PER_FRAME];
        let address = data.as_ptr();
        let inserted = Instant::now();
        source
            .0
            .lock()
            .unwrap()
            .frames
            .push_back((inserted, PcmFrame::new(data).unwrap()));
        let (frame, latest_start) = source.next_with_deadline().expect("fresh frame");
        assert_eq!(latest_start, inserted + MAX_FRAME_AGE);
        let owned = frame.into_samples();
        assert_eq!(owned.as_ptr(), address);
        assert_eq!(owned[0], 37);
    }
    #[test]
    fn old_pcm_is_not_delivered() {
        let source = PcmSource::new();
        source.mark_running();
        source.0.lock().unwrap().frames.push_back((
            Instant::now() - Duration::from_secs(1),
            PcmFrame::new(vec![1; SAMPLES_PER_FRAME]).unwrap(),
        ));
        assert!(source.next().is_none());
    }
    #[test]
    fn dropped_session_revokes_shared_source() {
        let source = PcmSource::new();
        source.mark_running();
        let session = AppAudioSession {
            source: source.clone(),
        };
        source.push(PcmFrame::new(vec![1; SAMPLES_PER_FRAME]).unwrap());
        drop(session);
        assert!(source.next().is_none());
        assert_eq!(source.status(), AppAudioStatus::Stopped);
    }
    #[test]
    fn malformed_pcm_is_rejected() {
        assert!(PcmFrame::new(vec![0; SAMPLES_PER_FRAME - 1]).is_err());
    }
    #[test]
    fn consent_is_required() {
        let target = ProcessTarget {
            pid: 123,
            name: "test".into(),
            created: 12,
        };
        assert!(matches!(
            start(&target, false),
            Err(AppAudioError::NotApproved)
        ));
    }
    #[cfg(not(windows))]
    #[test]
    fn unsupported_does_not_fallback() {
        let target = ProcessTarget {
            pid: 123,
            name: "test".into(),
            created: 12,
        };
        assert!(matches!(
            start(&target, true),
            Err(AppAudioError::Unsupported)
        ));
        assert!(matches!(list_targets(), Err(AppAudioError::Unsupported)));
    }
}
