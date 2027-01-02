//! Native client state and bounded asynchronous HTTP transport.
pub mod chat_attachment;
pub mod device_choice;
pub mod hotkey_editor;
pub mod i18n;
pub mod invite_link;
pub mod presence;
pub use i18n::{
    Language, hotkey_label, language, localized_error, localized_notice, set_language, tr,
};
use serde::Deserialize;
use serde_json::{Value, json};
use std::{
    sync::mpsc::{self, Receiver, SyncSender},
    time::Duration,
};
use url::{Host, Url};

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Endpoint(Url);
impl Endpoint {
    pub fn parse(raw: &str) -> Result<Self, &'static str> {
        let url = Url::parse(raw.trim()).map_err(|_| "Invalid server URL")?;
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
        {
            return Err("Use a server origin without credentials, path or query");
        }
        if url.scheme() != "https" && !(url.scheme() == "http" && local) {
            return Err("HTTPS is required except for loopback development servers");
        }
        Ok(Self(url))
    }
    /// Canonical origin suitable for display before a user confirms a private connection.
    pub fn origin(&self) -> &str {
        self.0.as_str().trim_end_matches('/')
    }
    pub fn url(&self, path: &str) -> String {
        format!("{}{}", self.0.as_str().trim_end_matches('/'), path)
    }
}
mod control_error;
pub use control_error::{AuthDisposition, ControlError};
#[derive(Clone, PartialEq, Eq)]
pub enum Request {
    Register(String),
    Me,
    Presence,
    Rename(String),
    Spaces,
    Create(String),
    Join(String),
    Invite(i64),
    Messages(i64),
    ChatSnapshot(i64),
    PinnedMessages(i64),
    PinnedContext(i64, i64),
    Reaction(i64, i64, String, bool),
    PinMessage(i64, i64, bool),
    SendImage(i64, std::sync::Arc<Vec<u8>>),
    FetchImage(i64, i64, bool),
    Send(i64, String),
    CallJoin(i64),
    CallHeartbeat(i64, String),
    CallLeave(i64, String),
    CallToken(i64, String),
    CallMembers(i64),
    Friends,
    FriendRequest(i64),
    FriendRespond(i64, bool),
    FriendRemove(i64),
    FriendBlock(i64),
    FriendUnblock(i64),
    OpenDm(i64),
    Channels(i64),
    CreateChannel(i64, String, String),
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Ticket(u64);
#[derive(Default)]
pub struct Controller {
    generation: u64,
    pending: Option<Ticket>,
    selected: Option<i64>,
}
impl Controller {
    pub fn begin(&mut self, _request: Request) -> Option<Ticket> {
        if self.pending.is_some() {
            return None;
        }
        self.generation = self.generation.wrapping_add(1);
        let ticket = Ticket(self.generation);
        self.pending = Some(ticket);
        Some(ticket)
    }
    /// Reserve an independent low-priority ticket without making normal controls busy.
    pub fn background_ticket(&mut self) -> Ticket {
        self.generation = self.generation.wrapping_add(1);
        Ticket(self.generation)
    }
    pub fn select_space(&mut self, id: i64) {
        if self.selected != Some(id) {
            self.selected = Some(id);
            self.cancel();
        }
    }
    pub fn cancel(&mut self) {
        self.pending = None;
    }
    pub fn busy(&self) -> bool {
        self.pending.is_some()
    }
    pub fn accept(&mut self, ticket: Ticket) -> bool {
        if self.pending != Some(ticket) {
            return false;
        }
        self.pending = None;
        true
    }
}
#[derive(Deserialize)]
pub struct Account {
    pub user_id: i64,
    pub name: String,
    #[serde(default)]
    pub token: Option<String>,
}
#[derive(Clone, Deserialize)]
pub struct Space {
    pub id: i64,
    pub name: String,
    #[serde(default)]
    pub kind: String,
    #[serde(default)]
    pub peer_user_id: Option<i64>,
    #[serde(default)]
    pub can_manage: bool,
}
impl Space {
    pub fn is_dm(&self) -> bool {
        self.kind == "dm"
    }
    pub fn is_voice(&self) -> bool {
        self.kind == "voice"
    }
    pub fn is_text(&self) -> bool {
        self.kind == "text"
    }
    pub fn is_group(&self) -> bool {
        self.kind.is_empty() || self.kind == "space"
    }
    pub fn can_invite(&self) -> bool {
        self.is_group() && self.can_manage
    }
    pub fn can_message(&self) -> bool {
        !self.is_voice()
    }
    pub fn can_call(&self) -> bool {
        !self.is_text()
    }
}
#[derive(Clone, Deserialize)]
pub struct Friend {
    pub user_id: i64,
    #[serde(default)]
    pub name: String,
    #[serde(default)]
    pub online: Option<bool>,
}
#[derive(Clone, Default, Deserialize)]
pub struct FriendList {
    pub friends: Vec<Friend>,
    pub incoming: Vec<Friend>,
    pub outgoing: Vec<Friend>,
    #[serde(default)]
    pub blocked: Vec<Friend>,
}

pub const REACTION_EMOJI: &[&str] = &["👍", "❤️", "😂", "🎉", "😮"];

#[derive(Clone, Deserialize, PartialEq, Eq)]
pub struct MessageReaction {
    pub emoji: String,
    pub count: u64,
    pub mine: bool,
}
#[derive(Clone, Deserialize, PartialEq, Eq)]
pub struct Message {
    pub id: i64,
    pub user_id: i64,
    pub name: String,
    pub text: String,
    pub created_at: i64,
    #[serde(default)]
    pub reactions: Vec<MessageReaction>,
    #[serde(default)]
    pub pinned: bool,
    #[serde(default)]
    pub image: Option<chat_attachment::ImageAttachment>,
}
/// Bounded, room-authorized metadata for the compact pin bar; never image bytes.
#[derive(Clone, Debug, Deserialize, PartialEq, Eq)]
pub struct PinSummary {
    pub id: i64,
    pub preview: String,
    pub has_image: bool,
}
impl PinSummary {
    pub fn from_message(message: &Message) -> Self {
        let preview = message
            .text
            .split_whitespace()
            .collect::<Vec<_>>()
            .join(" ");
        let mut chars = preview.chars();
        let mut preview: String = chars.by_ref().take(96).collect();
        if chars.next().is_some() {
            preview.pop();
            preview.push('…');
        }
        Self {
            id: message.id,
            preview,
            has_image: message.image.is_some(),
        }
    }
}
/// Opt-in to the existing history GET; an older server can still return its array.
#[derive(Deserialize)]
#[serde(untagged)]
pub enum ChatSnapshot {
    Current {
        messages: Vec<Message>,
        pinned: Vec<PinSummary>,
    },
    Legacy(Vec<Message>),
}
impl ChatSnapshot {
    pub fn into_parts(self) -> (Vec<Message>, Option<Vec<PinSummary>>) {
        match self {
            Self::Current { messages, pinned } => {
                let mut ids = std::collections::BTreeSet::new();
                let pinned = pinned
                    .into_iter()
                    .filter(|pin| pin.id > 0 && ids.insert(pin.id))
                    .take(30)
                    .collect();
                (messages, Some(pinned))
            }
            Self::Legacy(messages) => (messages, None),
        }
    }
}
#[derive(Deserialize)]
pub struct PinnedContext {
    pub anchor_id: i64,
    pub messages: Vec<Message>,
}
impl PinnedContext {
    pub fn valid_for(&self, id: i64) -> bool {
        self.anchor_id == id
            && self.messages.len() <= 41
            && self.messages.windows(2).all(|pair| pair[0].id < pair[1].id)
            && self
                .messages
                .iter()
                .any(|message| message.id == id && message.pinned)
    }
}
#[derive(Deserialize)]
pub struct Invite {
    pub code: String,
}
#[derive(Deserialize)]
pub struct CallLease {
    pub lease: String,
}
#[derive(Deserialize)]
pub struct CallToken {
    pub url: String,
    pub token: String,
}
pub enum Reply {
    Account(Account),
    Presence,
    Renamed(Account),
    Spaces(Vec<Space>),
    Space(Space),
    Invite(Invite),
    Messages(Vec<Message>),
    ChatSnapshot(ChatSnapshot),
    PinnedMessages(Vec<Message>),
    PinnedContext(PinnedContext),
    MessageChanged(Message),
    SentImage(Message),
    FetchedImage(chat_attachment::ImagePixels),
    Sent(Message),
    CallJoined(CallLease),
    CallHeartbeat,
    CallLeft,
    CallToken(CallToken),
    CallMembers(i64, Vec<Friend>),
    Friends(FriendList),
    FriendChanged,
    Channels(Vec<Space>),
    Channel(Space),
    Dm(Space),
}
struct Job {
    ticket: Ticket,
    request: Request,
    endpoint: Endpoint,
    token: Option<String>,
    background: bool,
}
pub struct Worker {
    send: SyncSender<Job>,
    pub results: Receiver<(Ticket, Result<Reply, ControlError>)>,
}
impl Worker {
    pub fn spawn(wake: impl Fn() + Send + 'static) -> Self {
        let (send, recv) = mpsc::sync_channel::<Job>(2);
        let (out, results) = mpsc::sync_channel(4);
        std::thread::spawn(move || {
            let agent = ureq::Agent::new_with_config(
                ureq::config::Config::builder()
                    .timeout_global(Some(Duration::from_secs(8)))
                    .max_redirects(0)
                    .proxy(None)
                    .http_status_as_error(false)
                    .build(),
            );
            for job in recv {
                let answer = execute(&agent, &job);
                if out.send((job.ticket, answer)).is_err() {
                    break;
                }
                wake();
            }
        });
        Self { send, results }
    }
    pub fn try_request(
        &self,
        ticket: Ticket,
        request: Request,
        endpoint: Endpoint,
        token: Option<String>,
    ) -> Result<(), &'static str> {
        self.send
            .try_send(Job {
                ticket,
                request,
                endpoint,
                token,
                background: false,
            })
            .map_err(|_| "Request queue is busy; try again")
    }
    /// A single bounded background read shares the existing worker. A foreground
    /// request can occupy the second queue slot; it never becomes a disabled control.
    pub fn try_background(
        &self,
        ticket: Ticket,
        request: Request,
        endpoint: Endpoint,
        token: String,
    ) -> Result<(), &'static str> {
        if !matches!(
            request,
            Request::Presence | Request::Friends | Request::Spaces
        ) {
            return Err("Unsupported background request");
        }
        self.send
            .try_send(Job {
                ticket,
                request,
                endpoint,
                token: Some(token),
                background: true,
            })
            .map_err(|e| match e {
                mpsc::TrySendError::Full(_) => "Request queue is busy; try again",
                mpsc::TrySendError::Disconnected(_) => {
                    "Control worker unavailable; restart the app"
                }
            })
    }
}
fn execute(agent: &ureq::Agent, job: &Job) -> Result<Reply, ControlError> {
    match &job.request {
        Request::SendImage(room, png) => {
            return chat_attachment::upload(agent, &job.endpoint, job.token.as_deref(), *room, png)
                .map(Reply::SentImage);
        }
        Request::FetchImage(room, id, thumb) => {
            return chat_attachment::download(
                agent,
                &job.endpoint,
                job.token.as_deref(),
                *room,
                *id,
                *thumb,
            )
            .map(Reply::FetchedImage);
        }
        _ => {}
    }
    let (path, body) = match &job.request {
        Request::Register(name) => ("/api/register".to_string(), Some(json!({"name":name}))),
        Request::Me | Request::Presence => ("/api/me".into(), None),
        Request::Rename(name) => ("/api/me".into(), Some(json!({"name":name}))),
        Request::Spaces => ("/api/spaces".into(), None),
        Request::Create(name) => ("/api/spaces".into(), Some(json!({"name":name}))),
        Request::Join(code) => ("/api/join".into(), Some(json!({"code":code}))),
        Request::Invite(id) => (format!("/api/spaces/{id}/invite"), Some(json!({}))),
        Request::Messages(id) => (format!("/api/spaces/{id}/messages"), None),
        Request::ChatSnapshot(id) => (format!("/api/spaces/{id}/messages?include_pins=true"), None),
        Request::PinnedContext(room, id) => (
            format!("/api/spaces/{room}/messages/{id}/pinned-context"),
            None,
        ),
        Request::PinnedMessages(id) => (format!("/api/spaces/{id}/messages/pinned"), None),
        Request::Reaction(room, id, emoji, selected) => (
            format!("/api/spaces/{room}/messages/{id}/reaction"),
            Some(json!({"emoji":emoji,"selected":selected})),
        ),
        Request::PinMessage(room, id, pinned) => (
            format!("/api/spaces/{room}/messages/{id}/pin"),
            Some(json!({"pinned":pinned})),
        ),
        Request::SendImage(..) | Request::FetchImage(..) => {
            unreachable!("binary attachment transport handled above")
        }
        Request::Send(id, text) => (
            format!("/api/spaces/{id}/messages"),
            Some(json!({"text":text})),
        ),
        Request::Friends => ("/api/friends".into(), None),
        Request::FriendRequest(user) => {
            ("/api/friends/request".into(), Some(json!({"user_id":user})))
        }
        Request::FriendRespond(user, accept) => (
            "/api/friends/respond".into(),
            Some(json!({"user_id":user,"accept":accept})),
        ),
        Request::FriendRemove(user) => {
            ("/api/friends/remove".into(), Some(json!({"user_id":user})))
        }
        Request::FriendBlock(user) => ("/api/friends/block".into(), Some(json!({"user_id":user}))),
        Request::FriendUnblock(user) => {
            ("/api/friends/unblock".into(), Some(json!({"user_id":user})))
        }
        Request::OpenDm(user) => (format!("/api/dms/{user}"), Some(json!({}))),
        Request::Channels(id) => (format!("/api/spaces/{id}/channels"), None),
        Request::CreateChannel(id, name, kind) => (
            format!("/api/spaces/{id}/channels"),
            Some(json!({"name":name,"kind":kind})),
        ),
        Request::CallJoin(id) => (format!("/api/spaces/{id}/call/join"), Some(json!({}))),
        Request::CallMembers(id) => (format!("/api/spaces/{id}/call/members"), None),
        Request::CallHeartbeat(id, lease) => (
            format!("/api/spaces/{id}/call/heartbeat"),
            Some(json!({"lease":lease})),
        ),
        Request::CallLeave(id, lease) => (
            format!("/api/spaces/{id}/call/leave"),
            Some(json!({"lease":lease})),
        ),
        Request::CallToken(id, lease) => (
            format!("/api/spaces/{id}/call/token"),
            Some(json!({"lease":lease,"mode":"sfu"})),
        ),
    };
    let addr = job.endpoint.url(&path);
    // Never put tokens in URLs or follow redirects. No network errors with raw request context are displayed.
    let mut res = if let Some(body) = body {
        let mut req = if matches!(job.request, Request::Rename(_)) {
            agent.patch(&addr)
        } else {
            agent.post(&addr)
        };
        if let Some(token) = &job.token {
            req = req
                .header("Authorization", format!("Bearer {token}"))
                .header("X-Relayhush-Presence", "1");
        }
        req.send_json(body)
    } else {
        let mut req = agent.get(&addr);
        if job.background {
            req = req
                .config()
                .timeout_global(Some(Duration::from_secs(2)))
                .build();
        }
        if let Some(token) = &job.token {
            req = req
                .header("Authorization", format!("Bearer {token}"))
                .header("X-Relayhush-Presence", "1");
        }
        req.call()
    }
    .map_err(|_| ControlError::Connection)?;
    let status = res.status().as_u16();
    if !(200..300).contains(&status) {
        return Err(ControlError::Http(status));
    }
    if matches!(
        job.request,
        Request::FriendRequest(_)
            | Request::FriendRespond(..)
            | Request::FriendRemove(_)
            | Request::FriendBlock(_)
            | Request::FriendUnblock(_)
    ) {
        return Ok(Reply::FriendChanged);
    }
    if matches!(job.request, Request::CallHeartbeat(..)) {
        return Ok(Reply::CallHeartbeat);
    }
    if matches!(job.request, Request::CallLeave(..)) {
        return Ok(Reply::CallLeft);
    }
    let raw = res
        .body_mut()
        .with_config()
        .limit(1024 * 1024)
        .read_to_string()
        .map_err(|_| ControlError::InvalidBody)?;
    let v: Value = serde_json::from_str(&raw).map_err(|_| ControlError::InvalidJson)?;
    fn parse<T: serde::de::DeserializeOwned>(v: Value) -> Result<T, ControlError> {
        serde_json::from_value(v).map_err(|_| ControlError::Incompatible)
    }
    match job.request {
        Request::Register(_) | Request::Me => parse(v).map(Reply::Account),
        Request::Presence => parse::<Account>(v).map(|_| Reply::Presence),
        Request::Rename(_) => parse(v).map(Reply::Renamed),
        Request::Spaces => parse(v).map(Reply::Spaces),
        Request::Create(_) | Request::Join(_) => parse(v).map(Reply::Space),
        Request::Invite(_) => parse(v).map(Reply::Invite),
        Request::Messages(_) => parse(v).map(Reply::Messages),
        Request::ChatSnapshot(_) => parse(v).map(Reply::ChatSnapshot),
        Request::PinnedContext(..) => parse(v).map(Reply::PinnedContext),
        Request::PinnedMessages(_) => parse(v).map(Reply::PinnedMessages),
        Request::Reaction(..) | Request::PinMessage(..) => parse(v).map(Reply::MessageChanged),
        Request::SendImage(..) | Request::FetchImage(..) => {
            unreachable!("binary attachment transport handled above")
        }
        Request::Send(_, _) => parse(v).map(Reply::Sent),
        Request::Friends => parse(v).map(Reply::Friends),
        Request::OpenDm(_) => parse(v).map(Reply::Dm),
        Request::Channels(_) => parse(v).map(Reply::Channels),
        Request::CreateChannel(..) => parse(v).map(Reply::Channel),
        Request::CallToken(..) => parse(v).map(Reply::CallToken),
        Request::CallJoin(_) => parse(v).map(Reply::CallJoined),
        Request::CallMembers(id) => parse(v).map(|members| Reply::CallMembers(id, members)),
        Request::CallLeave(..)
        | Request::CallHeartbeat(..)
        | Request::FriendRequest(_)
        | Request::FriendRespond(..)
        | Request::FriendRemove(_)
        | Request::FriendBlock(_)
        | Request::FriendUnblock(_) => unreachable!(),
    }
}

/// Generation of explicitly authorized capture. Cancellation is independent of the worker queue.
#[derive(Default)]
pub struct CaptureEpoch(std::sync::atomic::AtomicU64);
impl CaptureEpoch {
    pub fn next(&self) -> u64 {
        self.0
            .fetch_add(1, std::sync::atomic::Ordering::AcqRel)
            .wrapping_add(1)
    }
    pub fn cancel(&self) {
        self.next();
    }
    pub fn current(&self, id: u64) -> bool {
        self.0.load(std::sync::atomic::Ordering::Acquire) == id
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub enum HotkeyAction {
    Talk,
    Mute,
    Deafen,
    StopShare,
}
impl HotkeyAction {
    pub const ALL: [Self; 4] = [Self::Talk, Self::Mute, Self::Deafen, Self::StopShare];
    pub const fn label(self) -> &'static str {
        match self {
            Self::Talk => "Hold to talk",
            Self::Mute => "Mute toggle",
            Self::Deafen => "Deafen toggle",
            Self::StopShare => "Stop screen/app share",
        }
    }
    pub fn localized_label(self) -> &'static str {
        match self {
            Self::Talk => tr(self.label(), "Удерживать для разговора"),
            Self::Mute => tr(self.label(), "Включить/выключить микрофон"),
            Self::Deafen => tr(self.label(), "Включить/выключить звук"),
            Self::StopShare => tr(
                self.label(),
                "Остановить демонстрацию экрана/звука приложения",
            ),
        }
    }
    const fn idx(self) -> usize {
        self as usize
    }
}
pub const HOTKEY_CHOICES: &[(u16, &str)] = &[
    (0x70, "F1"),
    (0x71, "F2"),
    (0x72, "F3"),
    (0x73, "F4"),
    (0x74, "F5"),
    (0x75, "F6"),
    (0x76, "F7"),
    (0x77, "F8"),
    (0x78, "F9"),
    (0x79, "F10"),
    (0x7a, "F11"),
    (0x7b, "F12"),
    (0x13, "Pause"),
    (0x91, "Scroll Lock"),
    (0x2d, "Insert"),
    (0x24, "Home"),
    (0x23, "End"),
    (0x21, "Page Up"),
    (0x22, "Page Down"),
    (0x05, "Mouse X1"),
    (0x06, "Mouse X2"),
];
/// A virtual key and only its explicitly assigned modifier keys. A letter
/// without a modifier is rejected, to avoid normal typing acting as a hotkey.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct HotkeyChord {
    pub key: u16,
    modifiers: u8,
}
impl HotkeyChord {
    const CTRL: u8 = 1;
    const SHIFT: u8 = 2;
    const ALT: u8 = 4;
    pub const fn new(key: u16, ctrl: bool, shift: bool, alt: bool) -> Self {
        Self {
            key,
            modifiers: ((ctrl as u8) * Self::CTRL)
                | ((shift as u8) * Self::SHIFT)
                | ((alt as u8) * Self::ALT),
        }
    }
    fn valid(self) -> bool {
        self.modifiers & !7 == 0
            && (HOTKEY_CHOICES.iter().any(|(key, _)| *key == self.key)
                || (self.modifiers != 0 && (b'A' as u16..=b'Z' as u16).contains(&self.key)))
    }
    fn modifier_keys(self) -> impl Iterator<Item = u16> {
        [(Self::CTRL, 0x11), (Self::SHIFT, 0x10), (Self::ALT, 0x12)]
            .into_iter()
            .filter_map(move |(bit, key)| (self.modifiers & bit != 0).then_some(key))
    }
    pub fn display(self) -> String {
        let mut result = String::new();
        for (bit, label) in [
            (Self::CTRL, "Ctrl+"),
            (Self::SHIFT, "Shift+"),
            (Self::ALT, "Alt+"),
        ] {
            if self.modifiers & bit != 0 {
                result.push_str(label);
            }
        }
        if let Some((_, name)) = HOTKEY_CHOICES.iter().find(|(k, _)| *k == self.key) {
            result.push_str(hotkey_label(name));
        } else if (b'A' as u16..=b'Z' as u16).contains(&self.key) {
            result.push(char::from(self.key as u8));
        }
        result
    }
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum HotkeyError {
    Invalid,
    Conflict(HotkeyAction),
}
#[derive(Debug, Clone, Copy, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct HotkeyBindings {
    // Preserve the exact old v1 fields; old preferences have no modifier masks.
    keys: [u16; 4],
    #[serde(default)]
    modifiers: [u8; 4],
}
impl Default for HotkeyBindings {
    fn default() -> Self {
        Self {
            keys: [0x77, 0x78, 0x79, 0x7a],
            modifiers: [0; 4],
        }
    }
}
impl HotkeyBindings {
    pub fn key(self, action: HotkeyAction) -> u16 {
        self.keys[action.idx()]
    }
    pub fn chord(self, action: HotkeyAction) -> Option<HotkeyChord> {
        let index = action.idx();
        (self.keys[index] != 0).then_some(HotkeyChord {
            key: self.keys[index],
            modifiers: self.modifiers[index],
        })
    }
    pub fn assign(
        &mut self,
        action: HotkeyAction,
        chord: Option<HotkeyChord>,
    ) -> Result<(), HotkeyError> {
        if let Some(chord) = chord {
            if !chord.valid() {
                return Err(HotkeyError::Invalid);
            }
            // Never poll unassigned modifier keys to distinguish overlapping
            // chords. A primary key may belong to exactly one action.
            if let Some(conflict) = HotkeyAction::ALL
                .into_iter()
                .find(|other| *other != action && self.key(*other) == chord.key)
            {
                return Err(HotkeyError::Conflict(conflict));
            }
            self.keys[action.idx()] = chord.key;
            self.modifiers[action.idx()] = chord.modifiers;
        } else {
            self.keys[action.idx()] = 0;
            self.modifiers[action.idx()] = 0;
        }
        Ok(())
    }
    pub fn set(&mut self, action: HotkeyAction, key: u16) -> bool {
        self.assign(action, Some(HotkeyChord::new(key, false, false, false)))
            .is_ok()
    }
    pub fn valid(self) -> bool {
        HotkeyAction::ALL.into_iter().all(|action| {
            let i = action.idx();
            match self.chord(action) {
                None => self.modifiers[i] == 0,
                Some(chord) => chord.valid() && !self.keys[..i].contains(&chord.key),
            }
        })
    }
    pub fn display(self, action: HotkeyAction) -> String {
        self.chord(action).map_or_else(
            || tr("Unassigned", "Не назначено").to_owned(),
            HotkeyChord::display,
        )
    }
}
#[derive(Debug, Default, Clone, Copy, PartialEq, Eq)]
pub struct KeySample {
    pub pressed: bool,
    pub released: bool,
    pub held: bool,
}
#[derive(Debug, Default, Clone, Copy)]
pub struct KeyEdge {
    armed: bool,
    held: bool,
}
impl KeyEdge {
    pub fn update(&mut self, down: bool, available: bool) -> KeySample {
        self.update_chord(down, down, available)
    }
    fn update_chord(&mut self, primary_down: bool, chord_down: bool, available: bool) -> KeySample {
        let was = self.held;
        if !available {
            self.armed = false;
            self.held = false;
        } else if !primary_down {
            self.armed = true;
            self.held = false;
        } else if self.held {
            if !chord_down {
                self.held = false;
                self.armed = false;
            }
        } else if self.armed && chord_down {
            self.held = true;
            self.armed = false;
        }
        KeySample {
            pressed: self.held && !was,
            released: was && !self.held,
            held: self.held,
        }
    }
}
#[derive(Debug, Clone, Copy, serde::Serialize, serde::Deserialize)]
#[serde(default)]
pub struct Preferences {
    #[serde(default)]
    pub language: Language,
    pub check_updates_on_startup: bool,
    pub hotkeys: HotkeyBindings,
    /// Transient capture mode; never persisted and never enables a shortcut.
    #[serde(skip)]
    pub hotkey_capture: bool,
    pub call_feedback_sounds: bool,
    pub push_to_talk: bool,
    pub dark_theme: bool,
    pub reduce_motion: bool,
    pub hud_enabled: bool,
    pub hud_hide_during_share: bool,
    pub hud_x: i32,
    pub hud_y: i32,
}
impl Default for Preferences {
    fn default() -> Self {
        Self {
            language: Language::default(),
            check_updates_on_startup: true,
            hotkeys: HotkeyBindings::default(),
            hotkey_capture: false,
            call_feedback_sounds: true,
            push_to_talk: false,
            dark_theme: true,
            reduce_motion: false,
            hud_enabled: false,
            hud_hide_during_share: true,
            hud_x: 36,
            hud_y: 36,
        }
    }
}
impl Preferences {
    pub fn checked(mut self) -> Self {
        self.hud_x = self.hud_x.clamp(-7680, 7680);
        self.hud_y = self.hud_y.clamp(-4320, 4320);
        if !self.hotkeys.valid() {
            self.hotkeys = HotkeyBindings::default();
        }
        self
    }
}

#[derive(Default)]
pub struct HotkeyPoller {
    previous: Option<HotkeyBindings>,
    edges: [KeyEdge; 4],
}
impl HotkeyPoller {
    pub fn sample(
        &mut self,
        bindings: HotkeyBindings,
        available: bool,
        mut get: impl FnMut(u16) -> Option<bool>,
    ) -> [KeySample; 4] {
        let changed = self.previous.is_some_and(|previous| previous != bindings);
        self.previous = Some(bindings);
        std::array::from_fn(|i| {
            let chord = bindings.chord(HotkeyAction::ALL[i]);
            let (primary, down) = match chord.filter(|_| available && !changed && bindings.valid())
            {
                Some(chord) => match get(chord.key) {
                    Some(true) => {
                        // Only query configured modifier keys, only while the
                        // assigned primary is down. No arbitrary key scans.
                        let mut all = Some(true);
                        for modifier in chord.modifier_keys() {
                            all = match (all, get(modifier)) {
                                (Some(a), Some(b)) => Some(a && b),
                                _ => None,
                            };
                        }
                        (Some(true), all)
                    }
                    Some(false) => (Some(false), Some(false)),
                    None => (None, None),
                },
                None => (None, None),
            };
            self.edges[i].update_chord(
                primary.unwrap_or(false),
                down.unwrap_or(false),
                primary.is_some() && down.is_some(),
            )
        })
    }
}

/// Shared command semantics for both SFU and direct peer UI workers.
#[derive(Debug, Default, Clone, Copy, PartialEq, Eq)]
pub struct HotkeyCommands {
    pub microphone: Option<bool>, // true = mute
    pub user_microphone: bool,    // processed explicit mute toggle, not PTT/safety
    pub deafen: Option<bool>,
    pub stop_share: bool,
}
pub fn hotkey_commands(
    events: [KeySample; 4],
    ptt: bool,
    muted: bool,
    deafened: bool,
) -> HotkeyCommands {
    let mut result = HotkeyCommands {
        stop_share: events[3].pressed,
        ..Default::default()
    };
    // Deafen takes precedence over any coincident microphone action. Exiting
    // deafen does not unmute; the next deliberate mic action is independent.
    if events[2].pressed {
        result.deafen = Some(!deafened);
    } else if ptt && events[0].released {
        result.microphone = Some(true);
    } else if events[1].pressed {
        result.microphone = Some(ptt || deafened || !muted);
        result.user_microphone = true;
    } else if ptt && events[0].pressed && !deafened {
        result.microphone = Some(false);
    }
    result
}

/// Fit only the already-authorized BGRA frame into a bounded encoder canvas.
/// Preserve aspect ratio; do not upscale source pixels. Unused canvas pixels are black.
pub fn letterbox_bgra(
    frame: &relayhush_platform::Frame,
    width: u32,
    height: u32,
) -> Result<relayhush_platform::Frame, relayhush_platform::PlatformError> {
    use relayhush_platform::{Frame, PlatformError};
    if !(2..=1920).contains(&width)
        || !(2..=1080).contains(&height)
        || !width.is_multiple_of(2)
        || !height.is_multiple_of(2)
        || frame.width == 0
        || frame.height == 0
        || frame.width > 1920
        || frame.height > 1080
        || frame.bgra.len() != frame.width as usize * frame.height as usize * 4
    {
        return Err(PlatformError::InvalidFrame);
    }
    let (w, h) = if frame.width <= width && frame.height <= height {
        (frame.width, frame.height)
    } else if u64::from(frame.width) * u64::from(height)
        > u64::from(frame.height) * u64::from(width)
    {
        (width, (frame.height * width / frame.width).max(1))
    } else {
        ((frame.width * height / frame.height).max(1), height)
    };
    let x = (width - w) / 2;
    let y = (height - h) / 2;
    let mut output = vec![0; width as usize * height as usize * 4];
    for px in output.as_chunks_mut::<4>().0 {
        px[3] = 255;
    }
    for dy in 0..h as usize {
        let sy = dy * frame.height as usize / h as usize;
        for dx in 0..w as usize {
            let sx = dx * frame.width as usize / w as usize;
            let input = (sy * frame.width as usize + sx) * 4;
            let dest = ((dy + y as usize) * width as usize + dx + x as usize) * 4;
            output[dest..dest + 4].copy_from_slice(&frame.bgra[input..input + 4]);
            output[dest + 3] = 255;
        }
    }
    Frame::new(width, height, output)
}

pub const fn ptt_transition_requires_mute(previous: bool, current: bool) -> bool {
    previous != current
}

#[cfg(test)]
mod localization_preference_tests {
    use super::*;

    #[test]
    fn non_main_ui_has_no_untranslated_literal_labels() {
        let files = [
            include_str!("voice_ui.rs"),
            include_str!("peer_ui.rs"),
            include_str!("platform_ui.rs"),
            include_str!("appaudio_ui.rs"),
            include_str!("key_settings.rs"),
        ];
        for source in files {
            let condensed: String = source.chars().filter(|ch| !ch.is_whitespace()).collect();
            for marker in [
                "ui.label(\"",
                "ui.weak(\"",
                "ui.small(\"",
                "ui.button(\"",
                "egui::Button::new(\"",
                ".button(\"",
                ".hint_text(\"Temporary",
                "from_label(\"Preview ceiling\"",
            ] {
                assert!(
                    !condensed.contains(&marker.replace(' ', "")),
                    "found untranslated UI label: {marker}"
                );
            }
        }
    }

    #[test]
    fn media_safety_labels_use_theme_colors_and_identify_own_microphone() {
        let peer = include_str!("peer_ui.rs");
        for source in [
            include_str!("voice_ui.rs"),
            peer,
            include_str!("platform_ui.rs"),
            include_str!("appaudio_ui.rs"),
        ] {
            assert!(!source.contains("Color32::LIGHT_RED"));
            assert!(!source.contains("Color32::LIGHT_GREEN"));
            assert!(source.contains("Palette::get(ui).danger"));
        }
        assert!(peer.contains("\"Unmute my microphone\""));
        assert!(peer.contains("\"Mute my microphone\""));
        assert!(!peer.contains("\"Mute peer\""));
    }

    #[test]
    fn language_switch_updates_existing_notice_and_preserves_dynamic_content() {
        set_language(Language::English);
        assert_eq!(tr("Voice", "Голос"), "Voice");
        assert_eq!(localized_notice("Voice worker busy"), "Voice worker busy");
        let prefs = Preferences {
            language: Language::Russian,
            check_updates_on_startup: false,
            ..Preferences::default()
        };
        let persisted = serde_json::to_value(prefs).unwrap();
        let roundtrip: Preferences = serde_json::from_value(persisted).unwrap();
        assert_eq!(roundtrip.language, Language::Russian);
        assert!(!roundtrip.check_updates_on_startup);
        set_language(roundtrip.language);
        assert_eq!(language(), Language::Russian);
        assert_eq!(tr("Voice", "Голос"), "Голос");
        assert_eq!(
            localized_notice("Voice worker busy"),
            "Модуль голосовой связи занят"
        );
        assert_eq!(
            localized_notice("Server rejected request (HTTP 403)"),
            "Сервер отклонил запрос (HTTP 403)"
        );
        assert_eq!(
            localized_notice("arbitrary user content"),
            "arbitrary user content"
        );
        assert_eq!(
            localized_error("raw SDK detail"),
            "Технические сведения: raw SDK detail"
        );
        assert_eq!(
            tr_format!("Peer: {}", "Собеседник: {}", "Alice"),
            "Собеседник: Alice"
        );
        assert_eq!(
            HotkeyAction::Talk.localized_label(),
            "Удерживать для разговора"
        );
        set_language(Language::English);
        assert_eq!(localized_notice("Voice worker busy"), "Voice worker busy");
    }

    #[test]
    fn new_profiles_use_russian_and_saved_english_light_is_unchanged() {
        assert_eq!(Preferences::default().language, Language::Russian);
        for (language, dark) in [(Language::English, false), (Language::Russian, true)] {
            let from_disk = serde_json::json!({"language":language,"dark_theme":dark});
            let pref: Preferences = serde_json::from_value(from_disk).unwrap();
            assert_eq!(pref.language, language);
            assert_eq!(pref.dark_theme, dark);
            let restored: Preferences =
                serde_json::from_slice(&serde_json::to_vec(&pref).unwrap()).unwrap();
            assert_eq!((restored.language, restored.dark_theme), (language, dark));
        }
    }

    #[test]
    fn missing_language_defaults_to_russian_without_overwriting_other_choices() {
        let old = serde_json::json!({"dark_theme":false,"hud_x":42,"push_to_talk":true});
        let prefs: Preferences = serde_json::from_value(old).unwrap();
        let persisted = serde_json::to_value(prefs).unwrap();
        assert_eq!(persisted["language"], "Russian");
        assert_eq!(persisted["check_updates_on_startup"], true);
        assert_eq!(persisted["dark_theme"], false);
        assert_eq!(persisted["hud_x"], 42);
        assert_eq!(persisted["push_to_talk"], true);
    }
    #[test]
    fn reduced_motion_preference_is_backwards_compatible() {
        let old: Preferences =
            serde_json::from_value(serde_json::json!({"dark_theme":false})).unwrap();
        assert!(!old.reduce_motion);
        let selected = Preferences {
            reduce_motion: true,
            ..old
        };
        let restored: Preferences =
            serde_json::from_value(serde_json::to_value(selected).unwrap()).unwrap();
        assert!(restored.reduce_motion);
        assert!(!restored.dark_theme);
    }
}

#[cfg(test)]
mod pin_snapshot_contract {
    use super::*;

    #[test]
    fn missing_pin_is_not_room_denial_or_call_teardown() {
        let requested = Request::PinnedContext(7, 12);
        assert_eq!(
            ControlError::Http(404).auth_disposition(Some(&requested), true, Some(7)),
            AuthDisposition::Unchanged
        );
        assert_eq!(
            ControlError::Http(403).auth_disposition(Some(&requested), true, Some(7)),
            AuthDisposition::Call
        );
    }
    #[test]
    fn current_snapshot_retains_old_pin_summary_and_legacy_arrays_remain_readable() {
        let current: ChatSnapshot = serde_json::from_value(serde_json::json!({"messages":[],"pinned":[{"id":9,"preview":"Old message","has_image":false},{"id":5,"preview":"","has_image":true}]})).unwrap();
        let (history, pins) = current.into_parts();
        assert!(history.is_empty());
        assert_eq!(
            pins.unwrap().iter().map(|p| p.id).collect::<Vec<_>>(),
            vec![9, 5]
        );
        let legacy: ChatSnapshot = serde_json::from_value(serde_json::json!([])).unwrap();
        assert!(legacy.into_parts().1.is_none());
    }
}
