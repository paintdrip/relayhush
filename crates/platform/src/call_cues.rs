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
        // A cloth-like brush rather than a hard switch click. Closing cues settle;
        // opening cues bloom. The double gesture identifies the headphone lane.
        type Gesture = &'static [(u32, u32, f32)];
        let (duration_ms, bursts, color, target_peak): (u32, Gesture, f32, f32) = match self {
            Self::Mute => (84, &[(0, 75, 1.0)], 0.26, 2450.0),
            Self::Unmute => (104, &[(0, 94, 1.0)], 0.38, 2650.0),
            Self::Deafen => (150, &[(0, 64, 1.0), (74, 65, 0.50)], 0.23, 2500.0),
            Self::Undeafen => (171, &[(0, 64, 0.52), (72, 90, 1.0)], 0.35, 2700.0),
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
        let mut body = 0.0f32;
        let mut softened = 0.0f32;
        let mut baseline = 0.0f32;
        let mut raw = Vec::with_capacity(count as usize);
        let mut largest = 0.0f32;
        for i in 0..count {
            // Fixed unpitched excitation, two gentle low-pass stages and DC rejection.
            rng ^= rng << 13;
            rng ^= rng >> 17;
            rng ^= rng << 5;
            let white = (rng >> 8) as f32 / 8_388_608.0 - 1.0;
            body += color * (white - body);
            softened += 0.22 * (body - softened);
            baseline += 0.018 * (softened - baseline);
            let mut env = 0.0f32;
            for &(start, length, weight) in bursts {
                let first = start * RATE / 1000;
                let len = length * RATE / 1000;
                if i >= first && i < first + len {
                    let t = (i - first) as f32 / (len - 1) as f32;
                    let pivot = if matches!(self, Self::Unmute | Self::Undeafen) {
                        0.41
                    } else {
                        0.22
                    };
                    let phase = if t < pivot {
                        t / pivot
                    } else {
                        (1.0 - t) / (1.0 - pivot)
                    };
                    // Smooth onset/release with zero envelope slope at either end.
                    let ramp = phase * phase * (3.0 - 2.0 * phase);
                    env = env.max(weight * ramp);
                }
            }
            let sample = (softened - baseline) * env;
            largest = largest.max(sample.abs());
            raw.push(sample);
        }
        let gain = target_peak / largest.max(f32::EPSILON);
        for value in raw {
            wave.extend_from_slice(&((value * gain).round() as i16).to_le_bytes());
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
        cfg!(all(
            any(windows, target_os = "linux"),
            feature = "local-call-cues"
        ))
    }

    pub fn set_enabled(&self, enabled: bool) {
        #[cfg(all(any(windows, target_os = "linux"), feature = "local-call-cues"))]
        native::set_enabled(enabled);
        #[cfg(not(all(any(windows, target_os = "linux"), feature = "local-call-cues")))]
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
        #[cfg(all(any(windows, target_os = "linux"), feature = "local-call-cues"))]
        {
            native::enqueue(cue)
        }
        #[cfg(not(all(any(windows, target_os = "linux"), feature = "local-call-cues")))]
        {
            let _ = cue;
            false
        }
    }
}

#[cfg(all(any(windows, target_os = "linux"), feature = "local-call-cues"))]
mod native {
    use super::Cue;
    use std::{
        sync::{
            OnceLock,
            atomic::{AtomicU64, Ordering},
            mpsc::{SyncSender, sync_channel},
        },
        time::{Duration, Instant},
    };

    // PlaySoundW with SND_MEMORY uses a pointer to a RIFF WAVE image, not a string.
    // Microsoft's documented sync mode holds the backing bytes only for this call.
    #[cfg(windows)]
    #[link(name = "winmm")]
    unsafe extern "system" {
        fn PlaySoundW(sound: *const u16, module: *mut std::ffi::c_void, flags: u32) -> i32;
        #[cfg(test)]
        fn waveOutGetNumDevs() -> u32;
    }
    #[cfg(windows)]
    const SND_MEMORY: u32 = 0x0004;
    #[cfg(windows)]
    const SND_NODEFAULT: u32 = 0x0002;
    #[cfg(windows)]
    const SND_NOSTOP: u32 = 0x0010;

    static PREFERENCE: AtomicU64 = AtomicU64::new(1); // enabled, generation zero
    static WORKER: OnceLock<Option<SyncSender<Queued>>> = OnceLock::new();
    struct Queued {
        cue: Cue,
        generation: u64,
        created: Instant,
    }

    pub(super) fn set_enabled(enabled: bool) {
        let _ = PREFERENCE.try_update(Ordering::AcqRel, Ordering::Acquire, |old| {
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

    #[cfg(windows)]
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

    #[cfg(target_os = "linux")]
    fn local_pulse_endpoint(configured: Option<&str>, runtime: Option<&str>) -> Option<String> {
        use std::path::{Component, PathBuf};
        let path = match configured {
            Some(value) => PathBuf::from(value.strip_prefix("unix:")?),
            None => PathBuf::from(runtime?).join("pulse/native"),
        };
        let raw = path.to_str()?;
        // Never allow Pulse server lists, protocol options, escape syntax or relative routes.
        if !path.is_absolute()
            || raw.len() > 255
            || raw
                .bytes()
                .any(|b| !(b.is_ascii_alphanumeric() || b"/_-.".contains(&b)))
            || path
                .components()
                .any(|c| !matches!(c, Component::RootDir | Component::Normal(_)))
        {
            return None;
        }
        Some(format!("unix:{raw}"))
    }

    #[cfg(all(target_os = "linux", test))]
    #[test]
    fn only_a_single_local_unix_server_can_receive_call_feedback() {
        let local = "unix:/run/user/1000/pulse/native";
        assert_eq!(
            local_pulse_endpoint(Some(local), None).as_deref(),
            Some(local)
        );
        assert_eq!(
            local_pulse_endpoint(None, Some("/run/user/1000")).as_deref(),
            Some(local)
        );
        for other in [
            "tcp:outside",
            "unix:relative",
            "unix:/tmp/a tcp:outside",
            "unix:/tmp/a;tcp:outside",
            "tcp6:[::1]",
            "unix:/tmp/../other",
            "",
        ] {
            assert_eq!(
                local_pulse_endpoint(Some(other), Some("/run/user/1000")),
                None
            );
        }
        assert_eq!(local_pulse_endpoint(None, None), None);
    }

    #[cfg(all(target_os = "linux", test))]
    #[test]
    fn short_original_transient_is_not_the_first_or_last_sample_of_a_new_linux_stream() {
        let cue = Cue::Mute;
        let transport = linux_playback_pcm(cue);
        let source = cue.wave();
        let body = &source[44..];
        let first = transport
            .windows(body.len())
            .position(|w| w == body)
            .expect("unchanged original PCM");
        assert!(first >= 24 * 2 * 35);
        assert!(transport.len() - first - body.len() >= 24 * 2 * 15);
        assert!(
            transport[..first]
                .iter()
                .chain(&transport[first + body.len()..])
                .all(|&b| b == 0)
        );
    }

    // A brand-new system stream can fade its first/last fragment. Prime the stream with
    // silence for a little longer than its requested 35 ms latency, and allow time for
    // the final fragment to drain. The transient itself stays byte-identical.
    #[cfg(target_os = "linux")]
    fn linux_playback_pcm(cue: Cue) -> Vec<u8> {
        const BYTES_PER_MS: usize = 24 * 2;
        let wave = cue.wave();
        let body = &wave[44..];
        let mut transport = Vec::with_capacity((55 + 30) * BYTES_PER_MS + body.len());
        transport.resize(55 * BYTES_PER_MS, 0);
        transport.extend_from_slice(body);
        transport.resize(transport.len() + 30 * BYTES_PER_MS, 0);
        transport
    }

    // Optional, system-provided PulseAudio/pipewire-pulse client. No shell, PATH lookup, capture
    // switch, output-file argument, bundled library, or change to the user's mixer. Only an
    // explicitly requested cue on the one shared low-rate worker starts an output stream.
    #[cfg(target_os = "linux")]
    fn play(cue: Cue) -> bool {
        use std::{
            io::Write,
            os::{fd::OwnedFd, unix::net::UnixStream},
            process::{Command, Stdio},
        };
        let configured = std::env::var_os("PULSE_SERVER");
        let runtime = std::env::var_os("XDG_RUNTIME_DIR");
        // Present but unreadable/invalid settings fail closed rather than triggering libpulse fallback.
        let configured = match configured.as_ref() {
            Some(v) => match v.to_str() {
                Some(s) => Some(s),
                None => return false,
            },
            None => None,
        };
        let Some(endpoint) =
            local_pulse_endpoint(configured, runtime.as_deref().and_then(|v| v.to_str()))
        else {
            return false;
        };
        let Ok((mut input, output)) = UnixStream::pair() else {
            return false;
        };
        if input
            .set_write_timeout(Some(Duration::from_millis(300)))
            .is_err()
        {
            return false;
        }
        let Ok(mut child) = Command::new("/usr/bin/paplay")
            .arg(format!("--server={endpoint}"))
            .args([
                "--playback",
                "--raw",
                "--format=s16le",
                "--rate=24000",
                "--channels=1",
                "--latency-msec=35",
                "--client-name=Relayhush",
                "--stream-name=Relayhush call feedback",
            ])
            .stdin(Stdio::from(OwnedFd::from(output)))
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
        else {
            return false;
        };
        let pcm = linux_playback_pcm(cue);
        let sent = input.write_all(&pcm).is_ok();
        drop(input);
        let deadline = Instant::now() + Duration::from_secs(3);
        while sent && Instant::now() < deadline {
            match child.try_wait() {
                Ok(Some(status)) => return status.success(),
                Ok(None) => std::thread::sleep(Duration::from_millis(15)),
                Err(_) => break,
            }
        }
        let _ = child.kill();
        let _ = child.wait();
        false
    }

    #[cfg(all(windows, test))]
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
