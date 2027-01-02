//! Dedicated worker with bearer signaling. No HTTP work on UI thread, no redirects/proxy.
use crate::direct::{MicIntent, PeerSession, Signal};
use crate::direct_policy::{ConsentGeneration, Member, Snapshot};
use livekit::webrtc::peer_connection::PeerConnectionState;
pub use livekit::webrtc::peer_connection_factory::IceServer;
use serde::Deserialize;
use serde_json::{Value, json};
use std::{
    sync::{
        Arc,
        mpsc::{self, Receiver, SyncSender},
    },
    time::{Duration, Instant},
};
use url::{Host, Url};
#[derive(Copy, Clone, Debug)]
pub enum Command {
    Consent(bool, u64),
    Mute(bool),
    Deafen(bool),
    UserMute(bool, Status),
    UserDeafen(bool, Status),
    ParticipantMix(i64, crate::ParticipantMix),
    Stop,
}
#[derive(Copy, Clone, Debug, Eq, PartialEq)]
pub enum State {
    Waiting,
    Negotiating,
    Connected,
    SfuRequired,
    RelayUnavailable,
    Stopped,
    Failed,
}
#[derive(Debug, Clone, Copy, Eq, PartialEq)]
pub struct Status {
    pub speaking: (bool, bool),
    pub state: State,
    pub muted: bool,
    pub deafened: bool,
    pub direct: bool,
    pub peer_id: Option<i64>,
    pub consent_generation: Option<u64>,
}
/// Cloneable command-only handle suitable for a native hotkey callback thread.
/// Dropping a clone does not stop the call; dropping the owning Worker does.
#[derive(Clone)]
pub struct PeerControl {
    commands: SyncSender<(Command, u64)>,
    device_commands: SyncSender<String>,
    playout_commands: SyncSender<String>,
    intent: Arc<MicIntent>,
}
impl PeerControl {
    /// Device selection invalidates old microphone permits before asking the native worker.
    pub fn select_recording_device(&self, id: &str) -> Result<(), &'static str> {
        if self.intent.stopped() || id.is_empty() || id.len() > 512 {
            return Err("invalid microphone selection");
        }
        self.intent.advance();
        self.device_commands.try_send(id.into()).map_err(|_| {
            self.intent.stop();
            "microphone selection unavailable"
        })
    }
    /// Output selection is bounded and does not invalidate or grant microphone intent.
    pub fn select_playout_device(&self, id: &str) -> Result<(), &'static str> {
        if self.intent.stopped() || id.is_empty() || id.len() > 512 {
            return Err("invalid playout selection");
        }
        self.playout_commands
            .try_send(id.into())
            .map_err(|_| "playout selection unavailable")
    }
    pub fn set_participant_mix_for(
        &self,
        peer_id: i64,
        mix: crate::ParticipantMix,
    ) -> Result<(), &'static str> {
        if self.intent.stopped() || peer_id <= 0 {
            return Err("invalid participant mix target");
        }
        self.commands
            .try_send((Command::ParticipantMix(peer_id, mix.checked()), 0))
            .map_err(|_| "participant mix unavailable")
    }
    pub fn send(&self, command: Command) -> Result<(), &'static str> {
        if let Command::ParticipantMix(peer, mix) = command {
            return self.set_participant_mix_for(peer, mix);
        }
        if matches!(command, Command::Stop | Command::Consent(false, _)) {
            self.intent.stop();
            return Ok(());
        }
        if self.intent.stopped() {
            return Err("peer call stopped");
        }
        let epoch = if matches!(
            command,
            Command::Deafen(true) | Command::UserDeafen(true, _)
        ) {
            self.intent.request_deafen()
        } else {
            self.intent.advance()
        };
        self.commands.try_send((command, epoch)).map_err(|_| {
            if matches!(
                command,
                Command::Mute(true)
                    | Command::Deafen(true)
                    | Command::UserMute(true, _)
                    | Command::UserDeafen(true, _)
            ) {
                self.intent.stop()
            }
            "peer command unavailable"
        })
    }
}
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RecordingDevices {
    pub devices: Vec<crate::AudioDevice>,
    pub selected: Option<String>,
}
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PlayoutDevices {
    pub devices: Vec<crate::AudioDevice>,
    pub selected: Option<String>,
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct ParticipantMixAck {
    pub peer_id: i64,
    pub mix: crate::ParticipantMix,
    pub applied: bool,
}
pub struct Worker {
    control: PeerControl,
    pub statuses: Receiver<Status>,
    pub recording_devices: Receiver<RecordingDevices>,
    pub playout_devices: Receiver<PlayoutDevices>,
    pub participant_mix: Receiver<ParticipantMixAck>,
}
impl Worker {
    /// `ice` must be explicitly configured by the operator. No public TURN/STUN defaults.
    pub fn spawn(
        origin: &str,
        token: String,
        user: i64,
        space: i64,
        ice: Vec<IceServer>,
    ) -> Result<Self, &'static str> {
        Self::spawn_with_feedback(origin, token, user, space, ice, |_, _| {})
    }

    /// The callback receives only successful explicit local control changes;
    /// absent on connection/reconnect, ordinary commands (PTT), failure or teardown.
    pub fn spawn_with_feedback(
        origin: &str,
        token: String,
        user: i64,
        space: i64,
        ice: Vec<IceServer>,
        feedback: impl Fn(Status, Status) + Send + 'static,
    ) -> Result<Self, &'static str> {
        Self::spawn_with_feedback_and_mix(origin, token, user, space, ice, feedback, None)
    }
    pub fn spawn_with_feedback_and_mix(
        origin: &str,
        token: String,
        user: i64,
        space: i64,
        ice: Vec<IceServer>,
        feedback: impl Fn(Status, Status) + Send + 'static,
        initial_mix: Option<(i64, crate::ParticipantMix)>,
    ) -> Result<Self, &'static str> {
        if initial_mix.is_some_and(|(id, _)| id <= 0 || id == user) {
            return Err("invalid participant mix target");
        }
        let origin = validate_origin(origin)?;
        if token.is_empty() || token.chars().any(char::is_whitespace) || user <= 0 || space <= 0 {
            return Err("invalid peer credentials");
        }
        let lease = crate::sfu::Lease::acquire().map_err(|_| "another media session is active")?;
        let (send, recv) = mpsc::sync_channel(16);
        let (device_send, device_recv) = mpsc::sync_channel(4);
        let (devices_status, devices_rx) = mpsc::sync_channel(8);
        let (playout_send, playout_recv) = mpsc::sync_channel(4);
        let (playout_status, playout_rx) = mpsc::sync_channel(8);
        let (status_send, status_recv) = mpsc::sync_channel(16);
        let (mix_status, mix_rx) = mpsc::sync_channel(16);
        let intent = Arc::new(MicIntent::default());
        let worker_intent = intent.clone();
        let guard_intent = intent.clone();
        std::thread::Builder::new()
            .name("relayhush-peer-safety".into())
            .spawn(move || {
                while !guard_intent.stopped() {
                    guard_intent.silence_if_stale();
                    std::thread::sleep(Duration::from_millis(20));
                }
                guard_intent.silence_if_stale();
            })
            .map_err(|_| "could not start peer safety guard")?;
        std::thread::Builder::new()
            .name("relayhush-peer".into())
            .spawn(move || {
                let _lease = lease;
                let terminal = match run(
                    (origin, token, user, space, ice, initial_mix),
                    recv,
                    worker_intent.clone(),
                    (&status_send, &feedback),
                    device_recv,
                    &devices_status,
                    (playout_recv, &playout_status, &mix_status),
                ) {
                    Ok(s) => s,
                    Err(_) => State::Failed,
                };
                worker_intent.stop();
                // Successful terminal state is emitted even if UI is slow to receive intermediates.
                let _ = status_send.try_send(Status {
                    speaking: (false, false),
                    state: terminal,
                    muted: true,
                    deafened: false,
                    direct: false,
                    peer_id: None,
                    consent_generation: None,
                });
            })
            .map_err(|_| {
                intent.stop();
                "could not start peer worker"
            })?;
        Ok(Self {
            control: PeerControl {
                commands: send,
                device_commands: device_send,
                playout_commands: playout_send,
                intent,
            },
            statuses: status_recv,
            recording_devices: devices_rx,
            playout_devices: playout_rx,
            participant_mix: mix_rx,
        })
    }
    pub fn control(&self) -> PeerControl {
        self.control.clone()
    }
    pub fn send(&self, command: Command) -> Result<(), &'static str> {
        self.control.send(command)
    }
}
impl Drop for Worker {
    fn drop(&mut self) {
        self.control.intent.stop();
    }
}
fn validate_origin(raw: &str) -> Result<String, &'static str> {
    let url = Url::parse(raw.trim()).map_err(|_| "invalid server origin")?;
    let local = match url.host() {
        Some(Host::Domain(d)) => d == "localhost",
        Some(Host::Ipv4(ip)) => ip.is_loopback(),
        Some(Host::Ipv6(ip)) => ip.is_loopback(),
        None => false,
    };
    if url.host().is_none()
        || !url.username().is_empty()
        || url.password().is_some()
        || url.query().is_some()
        || url.fragment().is_some()
        || url.path() != "/"
        || url.scheme() != "https" && !(url.scheme() == "http" && local)
    {
        return Err("HTTPS origin required (HTTP only on loopback)");
    }
    Ok(url.as_str().trim_end_matches('/').into())
}
#[derive(Deserialize)]
struct WireMember {
    user_id: i64,
    direct: bool,
}
#[derive(Deserialize)]
struct WireRoute {
    route: String,
    route_epoch: String,
    lease: String,
    members: Vec<WireMember>,
}
#[derive(Deserialize)]
struct RelayGrant {
    url: String,
    username: String,
    credential: String,
    expires_at: u64,
}
impl RelayGrant {
    fn into_ice(self) -> Option<IceServer> {
        let now = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .ok()?
            .as_secs();
        let authority = self
            .url
            .strip_prefix("turn:")
            .or_else(|| self.url.strip_prefix("turns:"))?;
        let (raw, transport) = authority
            .split_once('?')
            .map_or((authority, None), |(a, b)| (a, Some(b)));
        if raw.is_empty()
            || self.url.len() > 512
            || raw.contains(['@', '/', '\\', '#', '%'])
            || raw
                .chars()
                .any(|c| !c.is_ascii() || c.is_whitespace() || c.is_control())
            || !matches!(transport, None | Some("transport=udp" | "transport=tcp"))
            || (self.url.starts_with("turns:") && transport == Some("transport=udp"))
        {
            return None;
        }
        let end = Url::parse(&format!("https://{raw}")).ok()?;
        if end.host().is_none()
            || end.port() == Some(0)
            || raw.ends_with(':')
            || self.expires_at <= now
            || self.expires_at > now.saturating_add(3660)
            || self.username.is_empty()
            || self.username.len() > 128
            || !self.username.bytes().all(|c| c.is_ascii_graphic())
            || self.credential.is_empty()
            || self.credential.len() > 256
            || !self.credential.bytes().all(|c| c.is_ascii_graphic())
        {
            return None;
        }
        Some(IceServer {
            urls: vec![self.url],
            username: self.username,
            password: self.credential,
        })
    }
}
impl WireRoute {
    fn snapshot(&self, user: i64, consent: bool) -> Option<Snapshot> {
        let m: Vec<_> = self
            .members
            .iter()
            .map(|m| Member {
                id: m.user_id,
                direct: m.direct,
            })
            .collect();
        Snapshot::new(
            user,
            &self.route,
            &self.lease,
            &self.route_epoch,
            &m,
            consent,
        )
        .ok()
    }
}
#[derive(Deserialize)]
struct Event {
    id: i64,
    sender: i64,
    kind: String,
    payload: String,
}
struct Http {
    agent: ureq::Agent,
    base: String,
    token: String,
}
impl Http {
    fn request<T: serde::de::DeserializeOwned>(
        &self,
        suffix: &str,
        body: Option<Value>,
    ) -> Result<T, ()> {
        let url = format!("{}{suffix}", self.base);
        let auth = format!("Bearer {}", self.token);
        let mut res = match body {
            Some(b) => self
                .agent
                .post(&url)
                .header("Authorization", &auth)
                .send_json(b),
            None => self.agent.get(&url).header("Authorization", &auth).call(),
        }
        .map_err(|_| ())?;
        if !res.status().is_success() {
            return Err(());
        }
        res.body_mut()
            .with_config()
            .limit(2 * 1024 * 1024)
            .read_json()
            .map_err(|_| ())
    }
    fn route(&self) -> Result<WireRoute, ()> {
        self.request("/route", None)
    }
    fn signal(&self, session: &PeerSession, signal: Signal) -> Result<(), ()> {
        let mut entropy = [0u8; 16];
        getrandom::getrandom(&mut entropy).map_err(|_| ())?;
        let nonce: String = entropy.iter().map(|x| format!("{x:02x}")).collect();
        let _:Value=self.request("/signal",Some(json!({"recipient":session.recipient(),"kind":signal.kind,"payload":signal.payload,"nonce":nonce,"lease":session.lease(),"route_epoch":session.epoch()})))?;
        Ok(())
    }
}
fn same_peer_generation(observed: Status, generation: Option<u64>) -> bool {
    observed.state == State::Connected
        && generation.is_some()
        && observed.consent_generation == generation
}

fn peer_feedback_change(
    observed: Status,
    before: Option<Status>,
    after: Status,
    deafen: bool,
) -> bool {
    let Some(before) = before else { return false };
    if !same_peer_generation(observed, before.consent_generation)
        || before.state != State::Connected
        || after.state != State::Connected
        || observed.peer_id != before.peer_id
        || before.peer_id != after.peer_id
        || before.consent_generation != after.consent_generation
    {
        return false;
    }
    if deafen {
        observed.deafened == before.deafened && before.deafened != after.deafened
    } else {
        observed.muted == before.muted
            && before.muted != after.muted
            && before.deafened == after.deafened
            && !after.deafened
    }
}

type RunConfig = (
    String,
    String,
    i64,
    i64,
    Vec<IceServer>,
    Option<(i64, crate::ParticipantMix)>,
);
fn run(
    config: RunConfig,
    commands: Receiver<(Command, u64)>,
    intent: Arc<MicIntent>,
    feedback_sink: (&SyncSender<Status>, &dyn Fn(Status, Status)),
    device_commands: Receiver<String>,
    devices_status: &SyncSender<RecordingDevices>,
    playout: (
        Receiver<String>,
        &SyncSender<PlayoutDevices>,
        &SyncSender<ParticipantMixAck>,
    ),
) -> Result<State, ()> {
    let (origin, token, user, space, ice, mut selected_mix) = config;
    let (status, feedback) = feedback_sink;
    let (playout_commands, playout_status, mix_status) = playout;
    let agent = ureq::Agent::new_with_config(
        ureq::config::Config::builder()
            .timeout_global(Some(Duration::from_secs(2)))
            .max_redirects(0)
            .proxy(None)
            .build(),
    );
    let http = Http {
        agent,
        base: format!("{origin}/api/spaces/{space}/call"),
        token,
    };
    let initial_route: WireRoute = http.request("/join", Some(json!({})))?;
    let initial_lease = initial_route.lease;
    if initial_lease.is_empty() {
        return Err(());
    }
    let result = (|| {
        if !intent.authorize() {
            return Ok(State::Stopped);
        }
        let fetch_relay = || {
            let grant = http
                .request::<RelayGrant>("/relay", Some(json!({"lease":initial_lease})))
                .ok()?;
            let expiry = grant.expires_at;
            grant.into_ice().map(|server| (expiry, server))
        };
        let mut managed = if ice.is_empty() {
            match fetch_relay() {
                Some(v) => Some(v),
                None => return Ok(State::RelayUnavailable),
            }
        } else {
            None
        };
        let runtime = tokio::runtime::Builder::new_current_thread()
            .enable_time()
            .build()
            .map_err(|_| ())?;
        let mut last_beat = Instant::now();
        let mut session: Option<PeerSession> = None;
        let mut generation = ConsentGeneration::default();
        let mut consent = false;
        let mut deafened = false;
        let mut selected_recording: Option<String> = None;
        let mut selected_playout: Option<String> = None;
        let mut cursor = 0;
        let mut last_status = None;
        let mut effective_status: Option<Status> = None;
        let mut deadline = Instant::now();
        loop {
            if intent.stopped() {
                return Ok(State::Stopped);
            }
            while let Ok(id) = device_commands.try_recv() {
                if let Some(s) = &mut session {
                    s.select_recording_device(&id).map_err(|_| ())?;
                    selected_recording = Some(id);
                    let _ = devices_status.try_send(RecordingDevices {
                        devices: s.recording_devices(),
                        selected: selected_recording.clone(),
                    });
                }
            }
            while let Ok(id) = playout_commands.try_recv() {
                if let Some(s) = &session {
                    s.select_playout_device(&id).map_err(|_| ())?;
                    selected_playout = Some(id);
                    let _ = playout_status.try_send(PlayoutDevices {
                        devices: s.playout_devices(),
                        selected: selected_playout.clone(),
                    });
                }
            }
            // Revoking direct consent stops this call locally, then clears server consent on leave.
            // No queued unmute can survive a mute/stop.
            loop {
                match commands.try_recv() {
                    Ok((Command::ParticipantMix(peer, mix), _)) => {
                        let applied = session
                            .as_mut()
                            .filter(|s| s.recipient() == peer)
                            .is_some_and(|s| s.set_participant_mix(mix).is_ok());
                        if applied {
                            selected_mix = Some((peer, mix));
                        }
                        let _ = mix_status.try_send(ParticipantMixAck {
                            peer_id: peer,
                            mix,
                            applied,
                        });
                    }
                    Ok((Command::Stop, _)) => return Ok(State::Stopped),
                    Ok((Command::Consent(allow, observed), _)) => {
                        if !allow {
                            return Ok(State::Stopped);
                        }
                        if !generation.matches(observed) {
                            continue;
                        }
                        // Waiting state cannot grant consent. Bind the action to the currently verified peer epoch.
                        let Some(s) = session.as_ref() else { continue };
                        let current = http.route()?;
                        if !s.is_authorized(current.snapshot(user, consent).as_ref())
                            || current.lease != initial_lease
                            || !intent.authorize()
                        {
                            return Err(());
                        }
                        let response:WireRoute = http.request(
                            "/consent",
                            Some(json!({"direct":allow,"lease":initial_lease,"route_epoch":s.epoch()})),
                        )?;
                        if response.lease != initial_lease {
                            return Err(());
                        }
                        consent = response
                            .members
                            .iter()
                            .any(|m| m.user_id == user && m.direct);
                    }
                    Ok((command @ (Command::Mute(_) | Command::UserMute(_, _)), epoch)) => {
                        let (m, observed) = match command {
                            Command::Mute(m) => (m, None),
                            Command::UserMute(m, observed) => (m, Some(observed)),
                            _ => unreachable!(),
                        };
                        if let Some(s) = &mut session {
                            let current = observed.is_none_or(|o| {
                                same_peer_generation(o, generation.displayed())
                                    && o.peer_id == Some(s.recipient())
                            });
                            let connected = s.connection_state() == PeerConnectionState::Connected;
                            let before = effective_status;
                            let success = if m {
                                s.set_muted(true).map_err(|_| ())?;
                                true
                            } else if current && intent.current(epoch) {
                                // Do not open microphone on an earlier route snapshot.
                                let current = http.route()?;
                                s.check_authorization(current.snapshot(user, consent).as_ref())
                                    .map_err(|_| ())?;
                                if current.lease != initial_lease || !intent.authorize() {
                                    return Err(());
                                }
                                s.unmute_with_epoch(epoch).is_ok()
                            } else {
                                false
                            };
                            if let Some(original) = before {
                                let mut after = original;
                                after.muted = s.is_muted();
                                after.deafened = deafened;
                                if success
                                    && current
                                    && connected
                                    && !intent.stopped()
                                    && s.connection_state() == PeerConnectionState::Connected
                                    && after.muted == m
                                    && observed.is_some_and(|o| {
                                        peer_feedback_change(o, before, after, false)
                                    })
                                {
                                    feedback(original, after);
                                }
                                effective_status = Some(after);
                            }
                        }
                    }
                    Ok((command @ (Command::Deafen(_) | Command::UserDeafen(_, _)), epoch)) => {
                        let (d, observed) = match command {
                            Command::Deafen(d) => (d, None),
                            Command::UserDeafen(d, observed) => (d, Some(observed)),
                            _ => unreachable!(),
                        };
                        let current = observed.is_none_or(|o| {
                            same_peer_generation(o, generation.displayed())
                                && o.peer_id == session.as_ref().map(PeerSession::recipient)
                        });
                        // A stale request may silence, but cannot undo deafen or announce anything.
                        if d || current {
                            if let Some(s) = &mut session {
                                let before = effective_status;
                                let connected =
                                    s.connection_state() == PeerConnectionState::Connected;
                                let permitted = crate::direct_policy::authorize_playout_change(
                                    d,
                                    current && intent.current(epoch),
                                    || {
                                        let route = http.route()?;
                                        s.check_authorization(
                                            route.snapshot(user, consent).as_ref(),
                                        )
                                        .map_err(|_| ())?;
                                        if route.lease != initial_lease || !intent.authorize() {
                                            return Err(());
                                        }
                                        Ok(())
                                    },
                                )?;
                                if !permitted {
                                    continue;
                                }
                                if !s.set_deafened_with_epoch(d, epoch).map_err(|_| ())? {
                                    continue;
                                }
                                deafened = d;
                                if let Some(original) = before {
                                    let mut after = original;
                                    after.deafened = deafened;
                                    after.muted = s.is_muted();
                                    if current
                                        && connected
                                        && !intent.stopped()
                                        && s.connection_state() == PeerConnectionState::Connected
                                        && (!d || after.muted)
                                        && observed.is_some_and(|o| {
                                            peer_feedback_change(o, before, after, true)
                                        })
                                    {
                                        feedback(original, after);
                                    }
                                    effective_status = Some(after);
                                }
                            } else if d {
                                // Before a session exists, only a request to silence is meaningful.
                                deafened = true;
                            }
                        }
                    }
                    Err(mpsc::TryRecvError::Disconnected) => return Ok(State::Stopped),
                    Err(mpsc::TryRecvError::Empty) => break,
                }
            }
            // Heartbeat preserves lease. Never recreate the call automatically if lease expired.
            let route: WireRoute = if last_beat.elapsed() >= Duration::from_secs(25) {
                last_beat = Instant::now();
                http.request("/heartbeat", Some(json!({"lease":initial_lease})))?
            } else {
                http.route()?
            };
            if route.lease != initial_lease {
                return Err(());
            }
            if route.route == "sfu" {
                drop(session.take());
                return Ok(State::SfuRequired);
            }
            if !route.members.iter().any(|m| m.user_id == user && m.direct) {
                consent = false;
            }
            let snapshot = route.snapshot(user, consent);
            if let Some(s) = &mut session {
                // Route/peer/epoch change closes first, then a fresh transport starts muted.
                if !s.is_authorized(snapshot.as_ref()) {
                    generation.invalidate();
                    drop(session.take());
                    let _ = devices_status.try_send(RecordingDevices {
                        devices: vec![],
                        selected: selected_recording.clone(),
                    });
                    let _ = playout_status.try_send(PlayoutDevices {
                        devices: vec![],
                        selected: selected_playout.clone(),
                    });
                } else {
                    s.tick().map_err(|_| ())?;
                }
            }
            if !intent.authorize() {
                return Ok(State::Stopped);
            }
            if session.is_none()
                && let Some(snapshot) = snapshot
            {
                let session_ice = if let Some((expiry, _)) = managed.as_ref() {
                    let now = std::time::SystemTime::now()
                        .duration_since(std::time::UNIX_EPOCH)
                        .map_err(|_| ())?
                        .as_secs();
                    if *expiry <= now.saturating_add(60) {
                        managed = fetch_relay();
                    }
                    let Some((_, server)) = &managed else {
                        return Ok(State::RelayUnavailable);
                    };
                    vec![server.clone()]
                } else {
                    ice.clone()
                };
                let mix = selected_mix
                    .filter(|(peer, _)| *peer == snapshot.peer())
                    .map(|(_, mix)| mix)
                    .unwrap_or_default();
                let mut s = PeerSession::new_with_participant_mix(
                    snapshot,
                    session_ice,
                    deafened,
                    mix,
                    intent.clone(),
                )
                .map_err(|_| ())?;
                if let Some(id) = selected_recording.as_ref() {
                    s.select_recording_device(id).map_err(|_| ())?;
                }
                if let Some(id) = selected_playout.as_ref() {
                    s.select_playout_device(id).map_err(|_| ())?;
                }
                let _ = devices_status.try_send(RecordingDevices {
                    devices: s.recording_devices(),
                    selected: selected_recording.clone(),
                });
                let _ = playout_status.try_send(PlayoutDevices {
                    devices: s.playout_devices(),
                    selected: selected_playout.clone(),
                });
                if let Some(start) = runtime
                    .block_on(async {
                        tokio::time::timeout(Duration::from_secs(3), s.start()).await
                    })
                    .map_err(|_| ())?
                    .map_err(|_| ())?
                {
                    if intent.stopped() {
                        return Ok(State::Stopped);
                    }
                    http.signal(&s, start)?;
                }
                deadline = Instant::now() + Duration::from_secs(25);
                generation.activate().ok_or(())?;
                session = Some(s);
            }
            if let Some(s) = &mut session {
                let events: Vec<Event> = http.request(&format!("/events?after={cursor}"), None)?;
                // Poll once more before processing the fetched events; fail-closed on revoked authorization.
                let current = http.route()?;
                s.check_authorization(current.snapshot(user, consent).as_ref())
                    .map_err(|_| ())?;
                if current.lease != initial_lease || !intent.authorize() {
                    return Err(());
                }
                for event in events {
                    if intent.stopped() {
                        return Ok(State::Stopped);
                    }
                    if event.id <= cursor {
                        continue;
                    }
                    cursor = event.id;
                    if let Some(reply) = runtime
                        .block_on(async {
                            tokio::time::timeout(
                                Duration::from_secs(3),
                                s.receive(event.sender, &event.kind, &event.payload),
                            )
                            .await
                        })
                        .map_err(|_| ())?
                        .map_err(|_| ())?
                    {
                        if intent.stopped() {
                            return Ok(State::Stopped);
                        }
                        http.signal(s, reply)?;
                    }
                }
                for signal in s.drain_candidates().map_err(|_| ())? {
                    if intent.stopped() {
                        return Ok(State::Stopped);
                    }
                    http.signal(s, signal)?;
                }
                if s.connection_state() != PeerConnectionState::Connected
                    && Instant::now() > deadline
                {
                    return Err(());
                }
            }
            let speaking = match session.as_ref() {
                Some(s) if s.connection_state() == PeerConnectionState::Connected => runtime
                    .block_on(async {
                        tokio::time::timeout(Duration::from_millis(30), s.voice_activity())
                            .await
                            .unwrap_or_default()
                    }),
                _ => Default::default(),
            };
            let new = Status {
                speaking,
                state: match session.as_ref() {
                    None => State::Waiting,
                    Some(s) if s.connection_state() == PeerConnectionState::Connected => {
                        State::Connected
                    }
                    _ => State::Negotiating,
                },
                muted: session.as_ref().is_none_or(|s| s.is_muted()),
                deafened,
                direct: route.route == "direct" && session.is_some(),
                peer_id: session.as_ref().map(|s| s.recipient()),
                consent_generation: generation.displayed(),
            };
            effective_status = Some(new);
            if last_status != Some(new) && status.try_send(new).is_ok() {
                last_status = Some(new)
            }
            std::thread::sleep(Duration::from_millis(300));
        }
    })();
    // The local session has already been dropped before this best-effort cleanup; the lease also expires.
    let _: Result<Value, ()> = http.request("/leave", Some(json!({"lease":initial_lease})));
    result
}

#[cfg(test)]
mod control_tests {
    use super::*;
    #[test]
    fn only_confirmed_current_peer_toggle_is_feedback() {
        let before = Status {
            speaking: (false, false),
            state: State::Connected,
            muted: false,
            deafened: false,
            direct: false,
            peer_id: Some(3),
            consent_generation: Some(9),
        };
        let muted = Status {
            muted: true,
            ..before
        };
        let deafened = Status {
            deafened: true,
            ..muted
        };
        assert!(peer_feedback_change(before, Some(before), muted, false));
        assert!(peer_feedback_change(before, Some(before), deafened, true));
        assert!(!peer_feedback_change(before, Some(muted), muted, false));
        assert!(!peer_feedback_change(before, Some(before), deafened, false));
        assert!(!peer_feedback_change(
            before,
            Some(deafened),
            deafened,
            true
        ));
        assert!(!peer_feedback_change(
            before,
            Some(Status {
                consent_generation: Some(10),
                ..before
            }),
            muted,
            false
        ));
        assert!(!peer_feedback_change(before, None, muted, false));
    }
    #[test]
    fn cloned_control_invalidates_queued_unmute_without_render() {
        let (commands, rx) = mpsc::sync_channel(2);
        let intent = Arc::new(MicIntent::default());
        let (device_commands, _device_rx) = mpsc::sync_channel(1);
        let (playout_commands, _playout_rx) = mpsc::sync_channel(1);
        let c = PeerControl {
            commands,
            device_commands,
            playout_commands,
            intent: intent.clone(),
        };
        let hotkey = c.clone();
        c.send(Command::Mute(false)).unwrap();
        let (_, permit) = rx.try_recv().unwrap();
        assert!(intent.current(permit));
        hotkey.send(Command::Mute(true)).unwrap();
        assert!(!intent.current(permit));
        drop(hotkey);
        assert!(!intent.stopped());
    }
    #[test]
    fn user_deafen_latches_before_queued_worker_and_late_restore_does_not_clear() {
        let (commands, rx) = mpsc::sync_channel(4);
        let intent = Arc::new(MicIntent::default());
        let (device_commands, _device_rx) = mpsc::sync_channel(1);
        let (playout_commands, _playout_rx) = mpsc::sync_channel(1);
        let c = PeerControl {
            commands,
            device_commands,
            playout_commands,
            intent: intent.clone(),
        };
        let observed = Status {
            speaking: (false, false),
            state: State::Connected,
            muted: false,
            deafened: false,
            direct: false,
            peer_id: Some(9),
            consent_generation: Some(8),
        };
        c.send(Command::UserMute(false, observed)).unwrap();
        let (_, old_mic) = rx.try_recv().unwrap();
        assert!(intent.current(old_mic));
        c.send(Command::UserDeafen(true, observed)).unwrap();
        assert!(intent.priority_blocked(), "before consuming the command");
        assert!(!intent.current(old_mic));
        c.send(Command::UserDeafen(false, observed)).unwrap();
        assert!(
            intent.priority_blocked(),
            "queueing restore is not authorization"
        );
        assert!(matches!(
            rx.try_recv().unwrap().0,
            Command::UserDeafen(true, _)
        ));
        assert!(matches!(
            rx.try_recv().unwrap().0,
            Command::UserDeafen(false, _)
        ));
        assert!(intent.priority_blocked());
    }
    #[test]
    fn safety_command_on_full_queue_stops_call_and_stop_never_waits() {
        let (commands, _rx) = mpsc::sync_channel(1);
        let intent = Arc::new(MicIntent::default());
        let (device_commands, _device_rx) = mpsc::sync_channel(1);
        let (playout_commands, _playout_rx) = mpsc::sync_channel(1);
        let c = PeerControl {
            commands,
            device_commands,
            playout_commands,
            intent: intent.clone(),
        };
        c.send(Command::Mute(false)).unwrap();
        assert!(c.send(Command::Mute(true)).is_err());
        assert!(intent.stopped());
        assert!(c.send(Command::Stop).is_ok());
    }
    #[test]
    fn switching_mic_invalidates_old_unmute_before_device_work() {
        let (commands, rx) = mpsc::sync_channel(2);
        let (device_commands, device_rx) = mpsc::sync_channel(1);
        let intent = Arc::new(MicIntent::default());
        let (playout_commands, _playout_rx) = mpsc::sync_channel(1);
        let c = PeerControl {
            commands,
            device_commands,
            playout_commands,
            intent: intent.clone(),
        };
        c.send(Command::Mute(false)).unwrap();
        let (_, permit) = rx.try_recv().unwrap();
        assert!(intent.current(permit));
        c.select_recording_device("verified-guid").unwrap();
        assert!(!intent.current(permit));
        assert_eq!(device_rx.try_recv().unwrap(), "verified-guid");
    }
    #[test]
    fn output_selection_is_bounded_and_does_not_change_microphone_intent() {
        let (commands, rx) = mpsc::sync_channel(2);
        let intent = Arc::new(MicIntent::default());
        let (device_commands, _device_rx) = mpsc::sync_channel(1);
        let (playout_commands, playout_rx) = mpsc::sync_channel(1);
        let c = PeerControl {
            commands,
            device_commands,
            playout_commands,
            intent: intent.clone(),
        };
        c.send(Command::Mute(false)).unwrap();
        let (_, permit) = rx.try_recv().unwrap();
        c.select_playout_device("verified-output").unwrap();
        assert!(intent.current(permit));
        assert_eq!(playout_rx.try_recv().unwrap(), "verified-output");
        assert!(c.select_playout_device("").is_err());
        c.select_playout_device("one").unwrap();
        assert!(c.select_playout_device("full").is_err());
        assert!(intent.current(permit));
        c.send(Command::Stop).unwrap();
        assert!(c.select_playout_device("stopped").is_err());
    }
}
