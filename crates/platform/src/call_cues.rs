//! Original, non-tonal local control feedback. No media capture, network or disk path.
//! Only call after a confirmed explicit toggle on the current connected session.

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct CallState {
    pub muted: bool,
    pub deafened: bool,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Cue {
    Mute,
    Unmute,
    Deafen,
    Undeafen,
}

impl Cue {
    /// A deafen transition wins over its simultaneous microphone transition.
    pub fn between(before: CallState, after: CallState) -> Option<Self> {
        if before.deafened != after.deafened {
            return Some(if after.deafened {
                Self::Deafen
            } else {
                Self::Undeafen
            });
        }
        // While deafened the microphone must remain muted; suppress invalid deltas.
        if !after.deafened && before.muted != after.muted {
            return Some(if after.muted {
                Self::Mute
            } else {
                Self::Unmute
            });
        }
        None
    }

    /// 24 kHz mono PCM WAV: deterministic noise bursts, no external samples,
    /// oscillators, pitched notes or system sound aliases. Low peak and tapered edges.
    pub fn wave(self) -> Vec<u8> {
        const RATE: u32 = 24_000;
        // Individual transients resemble a damped click, brush, closing shutter
        // and opening shutter, respectively. All synthesis is original.
        let (duration_ms, bursts, brightness): (u32, &[(u32, u32)], f32) = match self {
            Self::Mute => (58, &[(0, 40)], 0.30),
            Self::Unmute => (79, &[(0, 50)], 0.94),
            Self::Deafen => (116, &[(0, 34), (45, 54)], 0.21),
            Self::Undeafen => (151, &[(0, 53), (69, 64)], 0.71),
        };
        let count = RATE * duration_ms / 1000;
        let size = count * 2;
        let mut wave = Vec::with_capacity((44 + size) as usize);
        wave.extend_from_slice(b"RIFF");
        wave.extend_from_slice(&(36 + size).to_le_bytes());
        wave.extend_from_slice(b"WAVEfmt ");
        wave.extend_from_slice(&16u32.to_le_bytes());
        wave.extend_from_slice(&1u16.to_le_bytes());
        wave.extend_from_slice(&1u16.to_le_bytes());
        wave.extend_from_slice(&RATE.to_le_bytes());
        wave.extend_from_slice(&(RATE * 2).to_le_bytes());
        wave.extend_from_slice(&2u16.to_le_bytes());
        wave.extend_from_slice(&16u16.to_le_bytes());
        wave.extend_from_slice(b"data");
        wave.extend_from_slice(&size.to_le_bytes());
        let mut rng = 0x7d13_5a9bu32;
        let mut slow = 0.0f32;
        let mut previous = 0.0f32;
        for i in 0..count {
            // Fixed independent pseudo-random excitation; high-pass removes DC.
            rng ^= rng << 13;
            rng ^= rng >> 17;
            rng ^= rng << 5;
            let white = (rng >> 8) as f32 / 8_388_608.0 - 1.0;
            slow += 0.21 * (white - slow);
            let filtered = brightness * white + (1.0 - brightness) * slow * 1.3;
            let noise = (filtered - previous * 0.22).clamp(-1.0, 1.0);
            previous = filtered;
            let mut env = 0.0f32;
            for &(start, length) in bursts {
                let first = start * RATE / 1000;
                let len = length * RATE / 1000;
                if i >= first && i < first + len {
                    let t = (i - first) as f32 / len as f32;
                    let attack = (t / 0.09).clamp(0.0, 1.0);
                    env = env.max(attack * (1.0 - t).powi(2));
                }
            }
            let sample = (noise * env * 10_400.0) as i16;
            wave.extend_from_slice(&sample.to_le_bytes());
        }
        wave
    }
}

/// A short-lived worker-side confirmation reducer; never emits from observation.
/// Explicit requests carry the state before any immediate safety muting. Repeated
/// deliveries of the same request are suppressed; a different real state resets it.
#[derive(Default)]
pub struct Confirmation {
    previous: Option<(u64, CallState, CallState)>,
}
impl Confirmation {
    pub fn observe(&mut self, session: u64, current: CallState) {
        if self
            .previous
            .is_some_and(|(id, _, after)| id != session || after != current)
        {
            self.previous = None;
        }
    }

    pub fn complete(
        &mut self,
        session: u64,
        before: CallState,
        after: CallState,
        success: bool,
        current_connected: bool,
    ) -> Option<Cue> {
        if !success || !current_connected {
            return None;
        }
        let cue = Cue::between(before, after)?;
        if self.previous == Some((session, before, after)) {
            return None;
        }
        self.previous = Some((session, before, after));
        Some(cue)
    }
}

/// Cheap shared dispatcher. No worker starts until the first enabled valid cue.
/// The call-control preference is process-wide. In-flight sounds are brief and
/// finish naturally; disabling invalidates queued sounds without touching OS mute.
#[derive(Clone, Copy, Debug, Default)]
pub struct CallCues;

impl CallCues {
    pub fn new() -> Self {
        Self
    }

    /// Whether this build has a local playback backend (not device availability).
    pub const fn supported() -> bool {
        cfg!(all(windows, feature = "local-call-cues"))
    }

    pub fn set_enabled(&self, enabled: bool) {
        #[cfg(all(windows, feature = "local-call-cues"))]
        native::set_enabled(enabled);
        #[cfg(not(all(windows, feature = "local-call-cues")))]
        let _ = enabled;
    }

    /// Call from successful, explicit button/hotkey command completion only.
    /// No notification for a repeated value; no observation/polling of call state.
    /// Returns true if queued, not a promise of audibility.
    pub fn confirmed_change(&self, enabled: bool, before: CallState, after: CallState) -> bool {
        if !enabled {
            return false;
        }
        let Some(cue) = Cue::between(before, after) else {
            return false;
        };
        #[cfg(all(windows, feature = "local-call-cues"))]
        {
            native::enqueue(cue)
        }
        #[cfg(not(all(windows, feature = "local-call-cues")))]
        {
            let _ = cue;
            false
        }
    }
}

#[cfg(all(windows, feature = "local-call-cues"))]
mod native {
    use super::Cue;
    use std::{
        ffi::c_void,
        sync::{
            OnceLock,
            atomic::{AtomicU64, Ordering},
            mpsc::{SyncSender, sync_channel},
        },
        time::{Duration, Instant},
    };

    // PlaySoundW with SND_MEMORY uses a pointer to a RIFF WAVE image, not a string.
    // Microsoft's documented sync mode holds the backing bytes only for this call.
    #[link(name = "winmm")]
    unsafe extern "system" {
        fn PlaySoundW(sound: *const u16, module: *mut c_void, flags: u32) -> i32;
        #[cfg(test)]
        fn waveOutGetNumDevs() -> u32;
    }
    const SND_MEMORY: u32 = 0x0004;
    const SND_NODEFAULT: u32 = 0x0002;
    const SND_NOSTOP: u32 = 0x0010;

    static PREFERENCE: AtomicU64 = AtomicU64::new(1); // enabled, generation zero
    static WORKER: OnceLock<Option<SyncSender<Queued>>> = OnceLock::new();
    struct Queued {
        cue: Cue,
        generation: u64,
        created: Instant,
    }

    pub(super) fn set_enabled(enabled: bool) {
        let _ = PREFERENCE.fetch_update(Ordering::AcqRel, Ordering::Acquire, |old| {
            (old & 1 != u64::from(enabled)).then(|| (old.wrapping_add(2) & !1) | u64::from(enabled))
        });
    }

    pub(super) fn enqueue(cue: Cue) -> bool {
        let generation = PREFERENCE.load(Ordering::Acquire);
        if generation & 1 == 0 {
            return false;
        }
        let sender = WORKER.get_or_init(|| {
            let (tx, rx) = sync_channel::<Queued>(4);
            std::thread::Builder::new()
                .name("relayhush-call-cues".into())
                .spawn(move || {
                    while let Ok(item) = rx.recv() {
                        if item.generation == PREFERENCE.load(Ordering::Acquire)
                            && item.created.elapsed() <= Duration::from_millis(300)
                        {
                            let _ = play(item.cue);
                        }
                    }
                })
                .ok()
                .map(|_| tx)
        });
        sender.as_ref().is_some_and(|tx| {
            tx.try_send(Queued {
                cue,
                generation,
                created: Instant::now(),
            })
            .is_ok()
        })
    }

    fn play(cue: Cue) -> bool {
        let wav = cue.wave();
        // SAFETY: sync (no SND_ASYNC), valid RIFF memory image, null module;
        // no file lookup/default alias/mixer changes or capture.
        unsafe {
            PlaySoundW(
                wav.as_ptr().cast(),
                std::ptr::null_mut(),
                SND_MEMORY | SND_NODEFAULT | SND_NOSTOP,
            ) != 0
        }
    }

    #[cfg(test)]
    #[test]
    #[ignore = "requires an explicitly authorized isolated Windows playback endpoint"]
    fn real_local_playback() {
        assert_eq!(
            std::env::var("RELAYHUSH_ISOLATED_CUE_LAB").as_deref(),
            Ok("1"),
            "explicit isolated test endpoint authorization required"
        );
        // SAFETY: count-only OS query; no device is opened or changed here.
        let devices = unsafe { waveOutGetNumDevs() };
        println!("Windows wave-output endpoint count: {devices}");
        assert!(devices > 0, "no Windows waveform output endpoint available");
        for cue in [Cue::Mute, Cue::Unmute, Cue::Deafen, Cue::Undeafen] {
            let start = Instant::now();
            assert!(play(cue), "Windows did not accept {cue:?} playback");
            assert!(start.elapsed() >= Duration::from_millis(15));
            println!("{cue:?}: synchronous WinMM playback accepted");
        }
    }
}
