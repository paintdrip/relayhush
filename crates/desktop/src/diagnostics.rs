//! The log accepts typed events only. Never pass user data or SDK error strings.
use relayhush_desktop::{ControlError, Request};
use std::io::Write;
use std::sync::{OnceLock, mpsc};
use std::time::SystemTime;

#[derive(Debug)]
enum Operation {
    Login,
    Profile,
    Groups,
    Invite,
    Messages,
    Send,
    JoinCall,
    Token,
    Heartbeat,
    Leave,
    Members,
    Contacts,
}

fn operation(request: &Request) -> Operation {
    use Request::*;
    match request {
        Register(_) | Me => Operation::Login,
        Presence => Operation::Heartbeat,
        Rename(_) => Operation::Profile,
        Spaces | Create(_) | Channels(_) | CreateChannel(..) => Operation::Groups,
        Invite(_) | Join(_) => Operation::Invite,
        Messages(_) | PinnedMessages(_) | Reaction(..) | PinMessage(..) => Operation::Messages,
        Send(..) | SendImage(..) => Operation::Send,
        FetchImage(..) => Operation::Messages,
        CallJoin(_) => Operation::JoinCall,
        CallToken(..) => Operation::Token,
        CallHeartbeat(..) => Operation::Heartbeat,
        CallLeave(..) => Operation::Leave,
        CallMembers(_) => Operation::Members,
        Friends | FriendRequest(_) | FriendRespond(..) | FriendRemove(_) | FriendBlock(_)
        | FriendUnblock(_) | OpenDm(_) => Operation::Contacts,
    }
}

pub fn failure(request: &Request, cause: ControlError) {
    record(format!("{:?} {cause:?}", operation(request)));
}

#[cfg(all(windows, feature = "voice", feature = "gpui-shell"))]
pub fn meter_failed() {
    record("Audio LocalMeterFailed".into());
}

#[cfg(all(feature = "voice", feature = "gpui-shell"))]
pub fn peer_error(message: &str) {
    record(match message {
        "Peer worker stopped"=>"Peer WorkerStopped",
        "Peer call failed; verify TURN and network"=>"Peer ConnectionFailed",
        "Peer call ended"=>"Peer Ended",
        "The private call relay is unavailable. Ask the server owner to check the voice service"=>"Peer RelayUnavailable",
        _=>"Peer OperationFailed",
    }.into());
}
// Diagnostic branch only: default builds have no clipboard instrumentation.
#[cfg(feature = "chat-clipboard-fixture-diagnostics")]
#[derive(Clone, Copy, Debug)]
pub enum ChatClipboardStage {
    PasteFocusedScoped,
    PasteFocusedUnscoped,
    PasteUnfocused,
    Text,
    OwnedPng,
    OwnedBmp,
    #[cfg(windows)]
    NativeFallback,
    Empty,
    #[cfg(windows)]
    SnapshotRejected,
    ScopeAccepted,
    ScopeRejected,
    PrepareStarted,
    BeginRejected,
    BmpRgb,
    BmpBitfields,
    BmpOtherCompression,
    BmpUnreadableHeader,
    Prepared,
    Invalid,
    TooLarge,
    ReadFailed,
    Applied,
    Dropped,
    Notice,
}
#[cfg(feature = "chat-clipboard-fixture-diagnostics")]
pub fn chat_clipboard(stage: ChatClipboardStage) {
    if cfg!(windows)
        && std::env::var_os("RELAYHUSH_SYNTHETIC_CLIPBOARD_DIAGNOSTICS").as_deref()
            == Some(std::ffi::OsStr::new("1"))
    {
        record(format!("ChatClipboard {stage:?}"));
    }
}
fn record(event: String) {
    if cfg!(test) {
        return;
    }
    static LOG: OnceLock<mpsc::SyncSender<String>> = OnceLock::new();
    let writer = LOG.get_or_init(|| {
        let (tx, rx) = mpsc::sync_channel::<String>(64);
        let _ = std::thread::Builder::new()
            .name("diagnostics".into())
            .spawn(move || {
                let Some(root) = std::env::var_os("LOCALAPPDATA") else {
                    return;
                };
                let dir = std::path::PathBuf::from(root).join("Relayhush");
                if std::fs::create_dir_all(&dir).is_err() {
                    return;
                }
                let path = dir.join("diagnostics.log");
                for line in rx {
                    if let Ok(meta) = path.symlink_metadata() {
                        if !meta.is_file() {
                            continue;
                        }
                        if meta.len() >= 256 * 1024
                            && std::fs::rename(&path, dir.join("diagnostics.previous.log")).is_err()
                        {
                            continue;
                        }
                    }
                    if let Ok(mut f) = std::fs::OpenOptions::new()
                        .create(true)
                        .append(true)
                        .open(&path)
                    {
                        let _ = writeln!(f, "{line}");
                    }
                }
            });
        tx
    });
    let time = SystemTime::now()
        .duration_since(SystemTime::UNIX_EPOCH)
        .unwrap_or_default();
    let _ = writer.try_send(format!(
        "{} {} {event}",
        time.as_millis(),
        env!("CARGO_PKG_VERSION")
    ));
}

#[cfg(feature = "voice")]
pub mod voice {
    use relayhush_desktop::tr;
    use std::sync::{Arc, Mutex};
    use std::time::{Duration, Instant};

    pub fn init_tls() {
        // LiveKit's WebSocket client calls ClientConfig::builder. With both
        // providers linked, rustls cannot infer a process default.
        if rustls::crypto::CryptoProvider::get_default().is_none() {
            let _ = rustls::crypto::aws_lc_rs::default_provider().install_default();
        }
    }

    #[derive(Debug, Copy, Clone, PartialEq, Eq)]
    pub enum Stage {
        Joining,
        Access,
        Worker,
        Audio,
        Signaling,
        Devices,
        Connected,
        Reconnecting(Instant),
        Closed,
    }
    impl Stage {
        fn code(self) -> String {
            if matches!(self, Self::Reconnecting(_)) {
                "Reconnecting".into()
            } else {
                format!("{self:?}")
            }
        }
        pub fn label(self) -> &'static str {
            match self {
                Self::Joining => tr("Joining the channel…", "Входим в канал…"),
                Self::Access => tr("Requesting voice access…", "Запрашиваем доступ к звонку…"),
                Self::Worker => tr("Starting voice…", "Запускаем голосовой модуль…"),
                Self::Audio => tr("Starting audio…", "Запускаем звук…"),
                Self::Signaling => tr(
                    "Connecting to the voice server…",
                    "Подключаемся к голосовому серверу…",
                ),
                Self::Devices => tr("Checking audio devices…", "Проверяем аудиоустройства…"),
                Self::Connected => tr("Connected", "На связи"),
                Self::Reconnecting(_) => tr("Reconnecting…", "Восстанавливаем соединение…"),
                Self::Closed => tr("Disconnected", "Соединение закрыто"),
            }
        }
    }
    #[derive(Clone)]
    pub struct Attempt {
        started: Instant,
        state: Arc<Mutex<Stage>>,
    }
    impl Attempt {
        pub fn start() -> Self {
            let a = Self {
                started: Instant::now(),
                state: Arc::new(Mutex::new(Stage::Joining)),
            };
            a.set(Stage::Joining);
            a
        }
        pub fn set(&self, next: Stage) {
            let mut stage = self.state.lock().unwrap_or_else(|e| e.into_inner());
            if *stage == Stage::Closed {
                return;
            }
            *stage = next;
            use crate::panic_receipt::Phase;
            crate::panic_receipt::set_phase(match next {
                Stage::Joining => Phase::Joining,
                Stage::Access => Phase::Access,
                Stage::Worker => Phase::Worker,
                Stage::Audio => Phase::Audio,
                Stage::Signaling => Phase::Signaling,
                Stage::Devices => Phase::Devices,
                Stage::Connected => Phase::Connected,
                Stage::Reconnecting(_) => Phase::Reconnecting,
                Stage::Closed => Phase::Closed,
            });
            let event = next.code();
            super::record(format!(
                "Voice {event} +{}ms",
                self.started.elapsed().as_millis()
            ));
        }
        pub fn stage(&self) -> Stage {
            *self.state.lock().unwrap_or_else(|e| e.into_inner())
        }
        pub fn poll(&self, now: Instant, connected: bool, closed: bool) -> Option<String> {
            let stage = self.stage();
            if closed {
                super::record(format!("Voice WorkerStopped {}", stage.code()));
                return Some(
                    tr(
                        "Voice stopped unexpectedly. Join again.",
                        "Голосовой модуль остановился. Войдите в звонок ещё раз.",
                    )
                    .into(),
                );
            }
            if connected {
                if stage != Stage::Connected {
                    self.set(Stage::Connected);
                }
            } else if stage == Stage::Connected {
                self.set(Stage::Reconnecting(now));
            } else if now.saturating_duration_since(match stage {
                Stage::Reconnecting(since) => since,
                _ => self.started,
            }) >= Duration::from_secs(25)
            {
                super::record(format!("Voice Timeout {}", stage.code()));
                return Some(format!(
                    "{} {}",
                    stage.label(),
                    tr(
                        "No response in 25 seconds. Try again.",
                        "За 25 секунд нет ответа. Повторите вход."
                    )
                ));
            }
            None
        }
    }
    pub fn media_error(e: &relayhush_media::MediaError) {
        super::record(format!("Media {e:?}"));
    }

    #[cfg(test)]
    mod tests {
        use super::*;
        #[test]
        fn tls_builder_with_both_providers_is_repeatable() {
            init_tls();
            let provider = rustls::crypto::CryptoProvider::get_default().unwrap();
            init_tls();
            assert!(Arc::ptr_eq(
                provider,
                rustls::crypto::CryptoProvider::get_default().unwrap()
            ));
            // Mirror the WebSocket dependency exactly.
            #[allow(deprecated)]
            let _ = rustls::ClientConfig::builder();
        }
        #[test]
        fn hung_or_dead_worker_is_reported_but_established_call_survives() {
            let a = Attempt::start();
            let later = a.started + Duration::from_secs(30);
            a.set(Stage::Audio);
            assert!(a.poll(a.started, false, false).is_none());
            assert!(
                a.poll(later, false, false)
                    .unwrap()
                    .contains(Stage::Audio.label())
            );
            assert!(a.poll(later, true, false).is_none());
            assert!(a.poll(later, false, false).is_none());
            assert!(
                a.poll(later + Duration::from_secs(26), false, false)
                    .is_some()
            );
            assert!(a.poll(later, true, true).is_some());
        }
        #[test]
        fn late_callbacks_cannot_touch_a_new_call() {
            let a = Attempt::start();
            let worker = a.clone();
            a.set(Stage::Closed);
            let b = Attempt::start();
            worker.set(Stage::Signaling);
            assert_eq!(a.stage(), Stage::Closed);
            assert_eq!(b.stage(), Stage::Joining);
        }
    }
}

#[cfg(test)]
#[test]
fn diagnostic_labels_exclude_payloads() {
    for request in [
        Request::Send(42, "SECRET".into()),
        Request::Join("SECRET".into()),
        Request::CallToken(42, "SECRET".into()),
    ] {
        let label = format!("{:?}", operation(&request));
        assert!(!label.contains("SECRET") && !label.contains("42"));
    }
}
