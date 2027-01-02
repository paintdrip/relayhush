#![cfg_attr(
    all(target_os = "windows", not(debug_assertions)),
    windows_subsystem = "windows"
)]
use eframe::egui::{self, RichText, Vec2};
use relayhush_desktop::invite_link::{
    INVALID_LINK, INVALID_OR_EXPIRED, Invitation, SignInDestination,
};
use relayhush_desktop::{
    Account, Controller, Endpoint, FriendList, Message, PinSummary, PinnedContext, Reply, Request,
    Space, Ticket, Worker,
    presence::{Refresh, Schedule},
};
use std::time::{Duration, Instant};
#[cfg(feature = "gpui-shell")]
mod gpui_shell;
#[cfg(any(test, all(windows, feature = "stable-client")))]
mod portable_terms;
const LOCAL_DEV_ORIGIN: &str = "http://127.0.0.1:8080";
mod diagnostics;
mod icons;
#[cfg(feature = "isolated-media-evidence")]
mod isolated_media_evidence;
mod motion;
#[cfg(feature = "voice")]
mod panic_receipt;
mod service_ui;
#[cfg(all(
    windows,
    feature = "windows-native-renderer",
    not(feature = "gpui-shell")
))]
mod windows_renderer;
use icons::Icon;
mod key_settings;
mod layout;
mod session_store;
use layout::SettingsPage;
mod avatar_ui;
#[cfg(feature = "gpui-shell")]
mod chat_image_ui;
mod chat_time;
#[cfg(any(test, feature = "voice"))]
mod participant_mix_ui;
mod platform_ui;
mod theme;
use key_settings::SharedPreferences;
use platform_ui::PlatformUi;
use relayhush_desktop::{
    AuthDisposition, Language, Preferences, language, localized_notice, set_language, tr,
};
use theme::Palette;
mod update_ui;
use std::sync::{Arc, Mutex};
#[cfg(feature = "voice")]
mod voice_ui;
#[cfg(feature = "voice")]
use diagnostics::voice::{Attempt, Stage};
#[cfg(feature = "voice")]
use voice_ui::VoiceUi;
#[cfg(feature = "voice")]
mod appaudio_ui;
#[cfg(feature = "voice")]
mod peer_ui;
#[cfg(feature = "voice")]
mod safety_control;
#[cfg(feature = "voice")]
use peer_ui::PeerUi;

#[derive(Clone, Copy)]
enum SpaceDialog {
    Create,
    Join,
    Channel(i64),
}

fn presence_label(value: Option<bool>) -> &'static str {
    match value {
        Some(true) => tr("Online", "В сети"),
        Some(false) => tr("Offline", "Не в сети"),
        None => tr("Unknown", "Неизвестно"),
    }
}
fn denied_current_messages(
    request: Option<&Request>,
    status: Option<u16>,
    selected: Option<i64>,
) -> bool {
    (matches!(status, Some(403 | 404))
        && matches!(request,Some(Request::Messages(room) | Request::ChatSnapshot(room)) if selected==Some(*room)))
        || (status == Some(403)
            && matches!(request,Some(Request::SendImage(room,_) | Request::FetchImage(room,..) | Request::PinnedContext(room,_) | Request::PinnedMessages(room)) if selected==Some(*room)))
}
fn channel_parent_active(active: Option<i64>, expected: i64) -> bool {
    active == Some(expected)
}
fn channel_reply_matches(active: Option<i64>, pending: &Option<Request>) -> bool {
    matches!(pending,Some(Request::Channels(parent)|Request::CreateChannel(parent,..)) if channel_parent_active(active,*parent))
}

// Deliberately not Debug or Serialize: a ready invitation is a one-use credential.
struct PreparedGroupInvite {
    group_id: i64,
    label: String,
    link: Invitation,
    // Scope and lifespan are exactly those of this locally held invite, never preferences.
    #[cfg(feature = "gpui-shell")]
    clipboard_submitted: bool,
}
impl PreparedGroupInvite {
    fn matches(&self, group: Option<&Space>, endpoint: Option<&Endpoint>) -> bool {
        group.is_some_and(|group| group.id == self.group_id && group.can_invite())
            && endpoint == Some(self.link.endpoint())
    }
}

#[cfg(feature = "gpui-shell")]
struct InviteCopyFeedback {
    group_id: i64,
    endpoint: Endpoint,
    account_id: i64,
    receipt: gpui_shell::invite_copy::Receipt,
}

struct App {
    worker: Worker,
    avatars: avatar_ui::AvatarUi,
    update: update_ui::UpdateUi,
    register_mode: bool,
    updates_open: bool,
    appearance_dirty: bool,
    dialog: Option<SpaceDialog>,
    control: Controller,
    endpoint_input: String,
    pending_invite: Option<Invitation>,
    vault: session_store::Store,
    remembered_origin: Option<String>,
    remember_after_login: bool,
    endpoint: Option<Endpoint>,
    name: String,
    token_input: String,
    account: Option<Account>,
    token: Option<String>,
    spaces: Vec<Space>,
    channels: Vec<Space>,
    parent_space: Option<i64>,
    new_channel: String,
    channel_voice: bool,
    friends: FriendList,
    friends_open: bool,
    friend_input: String,
    selected: Option<i64>,
    messages: Vec<Message>,
    messages_loaded_for: Option<i64>,
    messages_failure: Option<(i64, String)>,
    pinned_open: bool,
    pinned_loaded: bool,
    pinned_messages: Vec<Message>,
    pinned_failure: Option<String>,
    pin_summaries: Vec<PinSummary>,
    pin_snapshot_known: bool,
    pin_context: Option<PinnedContext>,
    pin_jump: Option<i64>,
    #[cfg(feature = "gpui-shell")]
    local_sent: Option<(i64, i64)>,
    #[cfg(feature = "gpui-shell")]
    image_ui: chat_image_ui::ImageUi,
    draft: String,
    new_space: String,
    join_code: String,
    invite: Option<PreparedGroupInvite>,
    #[cfg(feature = "gpui-shell")]
    invite_copy_feedback: Option<InviteCopyFeedback>,
    notice: String,
    next_poll: Instant,
    presence: Schedule,
    background_request: Option<(Ticket, Request)>,
    settings: bool,
    settings_page: SettingsPage,
    navigation_open: bool,
    show_session: bool,
    platform: PlatformUi,
    prefs: SharedPreferences,
    #[cfg(feature = "voice")]
    participant_mixer: participant_mix_ui::ParticipantMixer,
    #[cfg(feature = "voice")]
    voice: VoiceUi,
    #[cfg(feature = "voice")]
    attempt: Option<Attempt>,
    #[cfg(feature = "voice")]
    peer: PeerUi,
    #[cfg(feature = "voice")]
    call_space: Option<i64>,
    #[cfg(feature = "voice")]
    call_label: String,
    #[cfg(feature = "voice")]
    peer_label: String,
    #[cfg(feature = "voice")]
    call_lease: Option<String>,
    #[cfg(feature = "voice")]
    call_media_requested: bool,
    #[cfg(feature = "voice")]
    next_heartbeat: Instant,
    #[cfg(feature = "voice")]
    call_members: Vec<relayhush_desktop::Friend>,
    #[cfg(feature = "voice")]
    next_call_members: Instant,
    pending_request: Option<Request>,
}
impl App {
    #[cfg(any(not(feature = "gpui-shell"), all(test, target_os = "linux")))]
    fn new(cc: &eframe::CreationContext<'_>) -> Self {
        Self::from_services(
            &crate::service_ui::ServiceUi::from(&cc.egui_ctx),
            cc.storage,
        )
    }
    fn from_services(
        ctx: &crate::service_ui::ServiceUi,
        storage: Option<&dyn eframe::Storage>,
    ) -> Self {
        let prefs = Arc::new(Mutex::new(
            storage
                .and_then(|storage| {
                    eframe::get_value::<Preferences>(storage, "relayhush-preferences-v1")
                })
                .unwrap_or_default()
                .checked(),
        ));
        let wake = ctx.clone();
        let worker = Worker::spawn(move || wake.request_repaint());
        let current = *prefs.lock().unwrap_or_else(|e| e.into_inner());
        set_language(current.language);
        if let Some(legacy) = ctx.legacy() {
            motion::set_reduced(legacy, current.reduce_motion);
            theme::install(legacy, current.dark_theme);
        }
        let remembered_origin = if relayhush_platform::credentials::supported() {
            storage
                .and_then(|s| s.get_string(session_store::KEY))
                .and_then(|s| session_store::saved_origin(&s))
        } else {
            None
        };
        Self {
            worker,
            avatars: avatar_ui::AvatarUi::new(ctx.clone()),
            update: {
                let mut update = update_ui::UpdateUi::new(ctx.clone());
                update.set_startup_check(current.check_updates_on_startup);
                update
            },
            register_mode: true,
            updates_open: false,
            appearance_dirty: false,
            dialog: None,
            control: Controller::default(),
            endpoint_input: remembered_origin.clone().unwrap_or_default(),
            vault: session_store::Store::spawn(ctx.clone()),
            remembered_origin,
            remember_after_login: true,
            pending_invite: None,
            endpoint: None,
            name: String::new(),
            token_input: String::new(),
            account: None,
            token: None,
            spaces: Vec::new(),
            channels: Vec::new(),
            parent_space: None,
            new_channel: String::new(),
            channel_voice: false,
            friends: FriendList::default(),
            friends_open: false,
            friend_input: String::new(),
            selected: None,
            messages: Vec::new(),
            messages_loaded_for: None,
            messages_failure: None,
            pinned_open: false,
            pinned_loaded: false,
            pinned_messages: Vec::new(),
            pinned_failure: None,
            pin_summaries: Vec::new(),
            pin_snapshot_known: false,
            pin_context: None,
            pin_jump: None,
            #[cfg(feature = "gpui-shell")]
            local_sent: None,
            #[cfg(feature = "gpui-shell")]
            image_ui: chat_image_ui::ImageUi::default(),
            draft: String::new(),
            new_space: String::new(),
            join_code: String::new(),
            invite: None,
            #[cfg(feature = "gpui-shell")]
            invite_copy_feedback: None,
            notice: String::new(),
            next_poll: Instant::now(),
            presence: Schedule::default(),
            background_request: None,
            settings: false,
            settings_page: SettingsPage::Account,
            navigation_open: true,
            show_session: false,
            platform: PlatformUi::new(ctx.clone()),
            prefs: prefs.clone(),
            #[cfg(feature = "voice")]
            participant_mixer: storage
                .and_then(|storage| {
                    eframe::get_value::<participant_mix_ui::ParticipantMixer>(
                        storage,
                        participant_mix_ui::STORAGE_KEY,
                    )
                })
                .unwrap_or_default()
                .checked(),
            #[cfg(feature = "voice")]
            voice: VoiceUi::new(ctx.clone(), prefs.clone()),
            #[cfg(feature = "voice")]
            attempt: None,
            #[cfg(feature = "voice")]
            peer: PeerUi::new(prefs.clone(), ctx.clone()),
            #[cfg(feature = "voice")]
            call_space: None,
            #[cfg(feature = "voice")]
            call_label: String::new(),
            #[cfg(feature = "voice")]
            peer_label: String::new(),
            #[cfg(feature = "voice")]
            call_lease: None,
            #[cfg(feature = "voice")]
            call_media_requested: false,
            #[cfg(feature = "voice")]
            next_heartbeat: Instant::now(),
            #[cfg(feature = "voice")]
            call_members: Vec::new(),
            #[cfg(feature = "voice")]
            next_call_members: Instant::now(),
            pending_request: None,
        }
    }
    /// Advance the same authenticated session, media leases, and device gates for either renderer.
    fn pulse(&mut self, ctx: &crate::service_ui::ServiceUi) {
        self.stored_result();
        let selected_language = self
            .prefs
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .language;
        set_language(selected_language);
        self.update.tick(ctx);
        self.results();
        if self.avatars.tick(ctx) {
            self.credential_rejected();
        }
        if self.account.is_none() {
            return;
        }
        #[cfg(feature = "voice")]
        let mix_scope = self.mix_scope();
        #[cfg(feature = "voice")]
        {
            self.voice
                .sync_participant_mixes(&mut self.participant_mixer, mix_scope.as_ref());
            self.peer
                .tick(ctx, &mut self.participant_mixer, mix_scope.as_ref());
            let status = self.voice.hud_status().or_else(|| self.peer.hud_status());
            self.platform.update_hud(status, &self.prefs);
            let (connected, connecting, error) = self.voice.state();
            let closed = self.voice.worker_closed();
            let failure = self
                .attempt
                .as_ref()
                .and_then(|a| a.poll(Instant::now(), connected, closed));
            if let Some(reason) = failure.or_else(|| {
                error.filter(|_| {
                    self.call_space.is_some()
                        && self.call_media_requested
                        && !connected
                        && !connecting
                })
            }) {
                self.end_call();
                if closed {
                    self.voice = VoiceUi::new(ctx.clone(), self.prefs.clone());
                }
                self.notice = reason;
            }
            if let Some(id) = self.call_space
                && Instant::now() >= self.next_heartbeat
                && !self.control.busy()
            {
                self.next_heartbeat = Instant::now() + Duration::from_secs(25);
                if let Some(lease) = self.call_lease.clone() {
                    self.start(Request::CallHeartbeat(id, lease));
                }
            }
            // Existing server-authorized call membership endpoint is read only for
            // names; no local mix values are transmitted. Heartbeat retains priority.
            if connected
                && let Some(id) = self.call_space
                && !self.control.busy()
                && Instant::now() >= self.next_call_members
            {
                self.next_call_members = Instant::now() + Duration::from_secs(5);
                self.start(Request::CallMembers(id));
            }
            if self.call_space.is_some() {
                ctx.request_repaint_after(Duration::from_secs(1));
            }
        }
        // A visible contact list shares the nickname/presence refresh; a selected
        // DM may refresh its title. Idle sessions only probe after no recent success.
        if !self.control.busy() && self.background_request.is_none() {
            let now = Instant::now();
            let active_dm = self
                .selected
                .is_some_and(|id| self.info(id).is_some_and(Space::is_dm));
            if let Some(refresh) = self.presence.due(now, self.friends_open, active_dm) {
                self.presence.attempted(refresh, now);
                let request = match refresh {
                    Refresh::Contacts => Request::Friends,
                    Refresh::Spaces => Request::Spaces,
                    Refresh::Idle => Request::Presence,
                };
                self.start_background(request);
            }
        }
        if Instant::now() >= self.next_poll
            && !self.control.busy()
            && self.background_request.is_none()
        {
            self.next_poll = Instant::now() + Duration::from_secs(2);
            if let Some(id) = self.selected
                && self.can_message(id)
            {
                self.start(Self::chat_snapshot_request(id));
            }
        }
        ctx.request_repaint_after(Duration::from_secs(2));
    }
    fn start_background(&mut self, request: Request) {
        if let (Some(endpoint), Some(token)) = (self.endpoint.clone(), self.token.clone()) {
            let ticket = self.control.background_ticket();
            if self
                .worker
                .try_background(ticket, request.clone(), endpoint, token)
                .is_ok()
            {
                self.background_request = Some((ticket, request));
            }
        }
    }
    fn start(&mut self, req: Request) {
        let Some(endpoint) = self.endpoint.clone() else {
            return;
        };
        let Some(ticket) = self.control.begin(req.clone()) else {
            return;
        };
        let messages_room = match &req {
            Request::Messages(room) | Request::ChatSnapshot(room) => Some(*room),
            _ => None,
        };
        // A foreground request supersedes a background snapshot; the worker's
        // bounded 2-second background request may finish, but cannot update stale UI.
        self.background_request = None;
        if matches!(req, Request::Friends) {
            self.presence.attempted(Refresh::Contacts, Instant::now());
        } else if matches!(req, Request::Spaces) {
            self.presence.attempted(Refresh::Spaces, Instant::now());
        }
        self.pending_request = Some(req.clone());
        if let Err(e) = self
            .worker
            .try_request(ticket, req, endpoint, self.token.clone())
        {
            self.control.cancel();
            self.pending_request = None;
            if let Some(room) = messages_room {
                // A canceled older request can occupy the bounded queue. This
                // is not a network failure; the existing poll retries it.
                if e != "Request queue is busy; try again" {
                    self.fail_messages(room, e.into());
                }
            } else {
                self.notice = e.into();
            }
        }
    }
    fn connection_input(&self) -> &str {
        if self.endpoint_input.trim().is_empty() {
            LOCAL_DEV_ORIGIN
        } else {
            self.endpoint_input.trim()
        }
    }
    fn login(&mut self, register: bool) {
        if self.control.busy() || self.vault.busy() {
            return;
        }
        self.pending_invite = None;
        if register && !relayhush_desktop::invite_link::valid_display_name(&self.name) {
            self.notice = relayhush_desktop::invite_link::INVALID_DISPLAY_NAME.into();
            return;
        }
        let destination = match SignInDestination::parse(self.connection_input()) {
            Ok(v) => v,
            Err(e) => {
                self.notice = e.into();
                return;
            }
        };
        self.notice.clear();
        if register {
            let (endpoint, invite) = destination.for_new_account();
            // No existing bearer, including a failed login attempt, can accompany registration.
            self.token = None;
            self.token_input.clear();
            self.endpoint_input = endpoint.origin().into();
            self.endpoint = Some(endpoint);
            self.pending_invite = invite;
            self.start(Request::Register(self.name.trim().to_owned()));
            if !self.control.busy() {
                self.pending_invite = None;
            }
        } else {
            let endpoint = match destination.for_account_recovery() {
                Ok(e) => e,
                Err(e) => {
                    self.notice = e.into();
                    return;
                }
            };
            self.endpoint = Some(endpoint);
            self.token = Some(self.token_input.trim().to_owned());
            self.start(Request::Me);
        }
    }
    fn info(&self, id: i64) -> Option<&Space> {
        self.spaces
            .iter()
            .chain(self.channels.iter())
            .find(|s| s.id == id)
    }
    fn current_invitation(&self) -> Option<&PreparedGroupInvite> {
        self.account.as_ref()?;
        let group = self.parent_space.and_then(|id| self.info(id));
        self.invite
            .as_ref()
            .filter(|invite| invite.matches(group, self.endpoint.as_ref()))
    }
    fn clear_outbound_invite(&mut self) {
        self.invite = None;
        #[cfg(feature = "gpui-shell")]
        {
            self.invite_copy_feedback = None;
        }
    }
    #[cfg(feature = "gpui-shell")]
    fn copy_current_invitation(
        &mut self,
        conversation_visible: bool,
        write: impl FnOnce(&PreparedGroupInvite) -> Option<bool>,
    ) {
        use gpui_shell::invite_copy::{Receipt, write_ready};
        if !conversation_visible {
            return;
        }
        let Some(invite) = self.current_invitation() else {
            return;
        };
        let Some(account) = self.account.as_ref() else {
            return;
        };
        let group_id = invite.group_id;
        let endpoint = invite.link.endpoint().clone();
        let account_id = account.user_id;
        if let Some(receipt) = write_ready(&mut self.invite, write) {
            if receipt == Receipt::Unconfirmed
                && let Some(invite) = self.invite.as_mut()
            {
                invite.clipboard_submitted = true;
            }
            self.invite_copy_feedback = Some(InviteCopyFeedback {
                group_id,
                endpoint,
                account_id,
                receipt,
            });
        }
    }
    #[cfg(feature = "gpui-shell")]
    fn invite_copy_feedback(
        &self,
        conversation_visible: bool,
    ) -> Option<gpui_shell::invite_copy::Receipt> {
        use gpui_shell::invite_copy::Receipt;
        let feedback = self.invite_copy_feedback.as_ref()?;
        if conversation_visible
            && self
                .account
                .as_ref()
                .is_some_and(|account| account.user_id == feedback.account_id)
            && self.endpoint.as_ref() == Some(&feedback.endpoint)
            && self.parent_space == Some(feedback.group_id)
            && self.info(feedback.group_id).is_some_and(Space::can_invite)
            && (feedback.receipt == Receipt::Confirmed || self.current_invitation().is_some())
        {
            Some(feedback.receipt)
        } else {
            None
        }
    }
    fn current_name(&self, id: i64) -> String {
        self.info(id).map_or_else(
            || format!("{} #{id}", tr("Room", "Комната")),
            |s| s.name.clone(),
        )
    }
    #[cfg(feature = "voice")]
    fn mix_scope(&self) -> Option<participant_mix_ui::MixScope> {
        participant_mix_ui::MixScope::new(
            self.endpoint.as_ref()?.origin(),
            self.account.as_ref()?.user_id,
        )
    }
    #[cfg(feature = "voice")]
    fn participant_names(&self) -> std::collections::BTreeMap<i64, String> {
        let mut names = std::collections::BTreeMap::new();
        for message in self.messages.iter().rev().take(256) {
            names
                .entry(message.user_id)
                .or_insert_with(|| message.name.clone());
        }
        for dm in self.spaces.iter().filter(|s| s.is_dm()) {
            if let Some(id) = dm.peer_user_id {
                names.insert(id, dm.name.clone());
            }
        }
        for friend in &self.friends.friends {
            names.insert(friend.user_id, friend.name.clone());
        }
        for member in &self.call_members {
            names.insert(member.user_id, member.name.clone());
        }
        names.retain(|_, name| !name.trim().is_empty());
        names
    }
    fn chat_snapshot_request(room: i64) -> Request {
        #[cfg(feature = "gpui-shell")]
        {
            Request::ChatSnapshot(room)
        }
        #[cfg(not(feature = "gpui-shell"))]
        {
            Request::Messages(room)
        }
    }
    #[cfg(feature = "gpui-shell")]
    fn visible_messages(&self) -> &[Message] {
        self.pin_context
            .as_ref()
            .map_or(self.messages.as_slice(), |context| {
                context.messages.as_slice()
            })
    }
    #[cfg(feature = "gpui-shell")]
    fn message_text(&self, room: i64, id: i64) -> Option<&str> {
        (self.selected == Some(room)).then_some(())?;
        self.visible_messages()
            .iter()
            .chain(self.pinned_messages.iter())
            .find(|message| message.id == id)
            .map(|message| message.text.as_str())
    }
    fn clear_messages(&mut self) {
        self.messages.clear();
        self.messages_loaded_for = None;
        self.messages_failure = None;
        self.pinned_open = false;
        self.pinned_loaded = false;
        self.pinned_messages.clear();
        self.pinned_failure = None;
        self.pin_summaries.clear();
        self.pin_snapshot_known = false;
        self.pin_context = None;
        self.pin_jump = None;
        #[cfg(feature = "gpui-shell")]
        {
            self.image_ui.clear();
            self.local_sent = None;
        }
    }
    #[cfg(feature = "gpui-shell")]
    fn image_uploading(&self) -> bool {
        self.control.busy() && matches!(self.pending_request, Some(Request::SendImage(..)))
    }
    #[cfg(feature = "gpui-shell")]
    fn begin_image_prepare(&mut self, room: i64) -> Option<u64> {
        if self.selected != Some(room)
            || !self.can_message(room)
            || self.account.is_none()
            || self.image_uploading()
            || self.image_ui.preparing
        {
            return None;
        }
        Some(self.image_ui.begin())
    }
    #[cfg(feature = "gpui-shell")]
    fn finish_image_prepare(
        &mut self,
        room: i64,
        generation: u64,
        result: Result<
            Option<relayhush_desktop::chat_attachment::PreparedImage>,
            relayhush_desktop::chat_attachment::ImageProblem,
        >,
    ) {
        if self.selected == Some(room) && self.account.is_some() && self.can_message(room) {
            self.image_ui.finish(generation, result);
        }
    }
    #[cfg(feature = "gpui-shell")]
    fn send_image(&mut self, room: i64, generation: u64) {
        if self.selected != Some(room)
            || !self.can_message(room)
            || !self.image_ui.can_confirm(generation)
            || self.image_uploading()
        {
            return;
        }
        if let Some(draft) = &self.image_ui.draft {
            self.start_message_action(Request::SendImage(room, draft.png.clone()));
        }
    }
    #[cfg(feature = "gpui-shell")]
    fn message_image_exists(&self, room: i64, id: i64) -> bool {
        self.selected == Some(room)
            && self
                .visible_messages()
                .iter()
                .chain(self.pinned_messages.iter())
                .any(|m| m.id == id && m.image.is_some())
    }
    #[cfg(feature = "gpui-shell")]
    fn open_image(&mut self, room: i64, id: i64, thumbnail: bool) {
        if self.message_image_exists(room, id) {
            if self.control.busy() && matches!(self.pending_request, Some(Request::FetchImage(..)))
            {
                self.control.cancel();
                self.pending_request = None;
            }
            self.start_message_action(Request::FetchImage(room, id, thumbnail));
        }
    }
    #[cfg(feature = "gpui-shell")]
    fn close_image(&mut self) {
        if self.control.busy() && matches!(self.pending_request, Some(Request::FetchImage(..))) {
            self.control.cancel();
            self.pending_request = None;
        }
        self.image_ui.viewer = None;
    }
    #[cfg(feature = "gpui-shell")]
    fn image_navigation_active(&self) -> bool {
        self.image_ui.viewer.is_some()
            || (self.control.busy()
                && matches!(self.pending_request, Some(Request::FetchImage(..))))
    }
    #[cfg(feature = "gpui-shell")]
    fn leave_chat_surface(&mut self) {
        self.close_image();
        // Unconfirmed local drafts and delayed picker callbacks must not
        // persist hidden. An explicitly confirmed in-flight send is not undone.
        self.image_ui.cancel();
        self.leave_pinned_context();
        self.pinned_open = false;
    }
    #[cfg(feature = "gpui-shell")]
    fn can_pin(&self, room: i64) -> bool {
        let Some(info) = self.info(room) else {
            return false;
        };
        !info.is_dm()
            && !info.is_voice()
            && (info.can_manage
                || (info.is_text()
                    && self
                        .parent_space
                        .and_then(|parent| self.info(parent))
                        .is_some_and(|group| group.is_group() && group.can_manage)))
    }
    #[cfg(feature = "gpui-shell")]
    fn start_message_action(&mut self, req: Request) {
        if self.control.busy()
            && matches!(
                self.pending_request,
                Some(Request::Messages(_) | Request::ChatSnapshot(_) | Request::PinnedMessages(_))
            )
        {
            self.control.cancel();
            self.pending_request = None;
        }
        if self.control.busy() {
            self.notice = "Request queue is busy; try again".into();
            return;
        }
        self.start(req);
    }
    #[cfg(feature = "gpui-shell")]
    fn pin_message(&mut self, room: i64, message: i64, pinned: bool) {
        if self.selected != Some(room) || !self.can_pin(room) {
            return;
        }
        let changed = self
            .visible_messages()
            .iter()
            .chain(self.pinned_messages.iter())
            .find(|m| m.id == message)
            .is_some_and(|m| m.pinned != pinned)
            || (!pinned && self.pin_summaries.iter().any(|m| m.id == message));
        if changed {
            self.start_message_action(Request::PinMessage(room, message, pinned));
        }
    }
    #[cfg(feature = "gpui-shell")]
    fn pin_list_available(&self) -> bool {
        self.pin_summaries.len() > 1
    }
    #[cfg(feature = "gpui-shell")]
    fn toggle_pins(&mut self, room: i64) {
        if self.selected != Some(room) || !self.can_message(room) || !self.pin_list_available() {
            return;
        }
        self.pinned_open = !self.pinned_open;
        self.pinned_failure = None;
        if self.pinned_open && !self.pin_snapshot_known {
            self.start_message_action(Request::PinnedMessages(room));
        }
    }
    #[cfg(feature = "gpui-shell")]
    fn jump_to_pin(&mut self, room: i64, id: i64) {
        if self.selected != Some(room)
            || !self.can_message(room)
            || !self.pin_summaries.iter().any(|m| m.id == id)
        {
            return;
        }
        if self.control.busy() && matches!(self.pending_request, Some(Request::PinnedContext(..))) {
            self.control.cancel();
            self.pending_request = None;
        }
        self.pinned_open = false;
        self.pinned_failure = None;
        if self.visible_messages().iter().any(|m| m.id == id) {
            self.pin_jump = Some(id);
        } else if self.messages.iter().any(|m| m.id == id) {
            self.pin_context = None;
            self.pin_jump = Some(id);
        } else {
            self.start_message_action(Request::PinnedContext(room, id));
        }
    }
    #[cfg(feature = "gpui-shell")]
    fn leave_pinned_context(&mut self) {
        if self.control.busy() && matches!(self.pending_request, Some(Request::PinnedContext(..))) {
            self.control.cancel();
            self.pending_request = None;
        }
        self.pin_context = None;
        self.pin_jump = None;
    }
    fn accept_pinned_context(&mut self, room: i64, id: i64, context: PinnedContext) {
        if self.selected == Some(room)
            && self.account.is_some()
            && self.can_message(room)
            && self.pin_summaries.iter().any(|m| m.id == id)
        {
            if context.valid_for(id) {
                self.pin_context = Some(context);
                self.pin_jump = Some(id);
            } else {
                self.notice = tr(
                    "Pinned message unavailable",
                    "Закреплённое сообщение недоступно",
                )
                .into();
            }
        }
    }
    fn reconcile_pins(&mut self, pins: Vec<PinSummary>) {
        self.pin_summaries = pins;
        if self.pin_summaries.len() <= 1 {
            self.pinned_open = false;
        }
        if self
            .pin_context
            .as_ref()
            .is_some_and(|ctx| !self.pin_summaries.iter().any(|m| m.id == ctx.anchor_id))
        {
            self.pin_context = None;
            self.pin_jump = None;
            #[cfg(feature = "gpui-shell")]
            {
                self.image_ui.viewer = None;
            }
        }
        if self
            .pin_jump
            .is_some_and(|id| !self.pin_summaries.iter().any(|m| m.id == id))
        {
            self.pin_jump = None;
        }
        if let Some(context) = &mut self.pin_context {
            for m in &mut context.messages {
                m.pinned = self.pin_summaries.iter().any(|p| p.id == m.id);
            }
        }
    }
    fn messages_error(&self, room: i64) -> Option<&str> {
        self.messages_failure.as_ref().and_then(|(id, reason)| {
            (self.selected == Some(room) && *id == room).then_some(reason.as_str())
        })
    }
    fn messages_error_label(&self, room: i64) -> Option<String> {
        let reason = self.messages_error(room)?;
        let localized = localized_notice(reason);
        if reason == "Control worker unavailable; restart the app" {
            return Some(localized);
        }
        Some(format!(
            "{localized} · {}",
            tr("Retrying automatically", "Повторяем автоматически")
        ))
    }
    fn fail_messages(&mut self, room: i64, reason: String) {
        if self.selected == Some(room) {
            self.messages_failure = Some((room, reason));
        }
    }
    fn messages_loading(&self, room: i64) -> bool {
        self.selected == Some(room)
            && self.messages_loaded_for != Some(room)
            && self.messages.is_empty()
            && self.messages_error(room).is_none()
    }
    fn receive_messages(&mut self, room: i64, items: Vec<Message>) {
        if self.selected != Some(room) {
            return;
        }
        self.messages_loaded_for = Some(room);
        self.messages_failure = None;
        if self.messages != items {
            self.messages = items;
        }
        #[cfg(feature = "gpui-shell")]
        if self
            .image_ui
            .viewer
            .as_ref()
            .is_some_and(|view| !self.message_image_exists(view.room, view.id))
        {
            self.image_ui.viewer = None;
        }
    }
    fn can_message(&self, id: i64) -> bool {
        self.info(id).is_some_and(Space::can_message)
    }
    #[cfg(feature = "voice")]
    fn can_call(&self, id: i64) -> bool {
        self.info(id).is_some_and(Space::can_call)
    }
    fn select(&mut self, id: i64) {
        if self.selected == Some(id) {
            return;
        }
        #[cfg(feature = "voice")]
        if self.control.busy()
            && matches!(
                self.pending_request,
                Some(
                    Request::CallJoin(_)
                        | Request::CallToken(..)
                        | Request::CallLeave(..)
                        | Request::CallHeartbeat(..)
                )
            )
        {
            self.notice = "Wait for the current voice operation".into();
            return;
        }
        if let Some(SpaceDialog::Channel(parent)) = self.dialog
            && self.spaces.iter().any(|space| space.id == id)
            && parent != id
        {
            self.dialog = None;
            self.new_channel.clear();
        }
        // The visible selection can have been cleared by an access denial
        // while Controller still remembers its previous room. Cancel even
        // if reselecting that old controller room, before dropping its request.
        self.control.cancel();
        self.control.select_space(id);
        self.pending_request = None;
        self.selected = Some(id);
        self.clear_messages();
        self.draft.clear();
        self.clear_outbound_invite();
        self.notice.clear();
        self.next_poll = Instant::now();
        if let Some(root) = self.spaces.iter().find(|s| s.id == id) {
            self.channels.clear();
            self.parent_space = if root.is_group() { Some(id) } else { None };
            if self.parent_space.is_some() {
                self.start(Request::Channels(id));
                return;
            }
        }
        if self.can_message(id) {
            self.start(Self::chat_snapshot_request(id));
        }
    }
    fn save_current_login(&mut self) {
        if let (Some(e), Some(token)) = (&self.endpoint, &self.token) {
            if self
                .remembered_origin
                .as_deref()
                .is_some_and(|o| o != e.origin())
            {
                self.notice = "Forget the previously saved server before saving another".into();
                return;
            }
            if !self.vault.save(e.clone(), token) {
                self.notice = "Windows could not save this login".into();
            }
        }
    }
    fn stored_result(&mut self) {
        let Some(result) = self.vault.poll() else {
            return;
        };
        let origin = result.origin.origin().to_owned();
        match result.kind {
            session_store::ResultKind::Saved => {
                self.remembered_origin = Some(origin);
                self.appearance_dirty = true;
                self.notice = "Login saved on this Windows account".into();
            }
            session_store::ResultKind::Forgotten | session_store::ResultKind::Missing => {
                if self.remembered_origin.as_deref() == Some(&origin) {
                    self.remembered_origin = None;
                    self.appearance_dirty = true;
                }
                self.notice = "No login is saved for this server".into();
            }
            session_store::ResultKind::Token(token) => {
                if self.account.is_none()
                    && !self.control.busy()
                    && self.remembered_origin.as_deref() == Some(&origin)
                    && session_store::matches_origin(self.connection_input(), &origin)
                {
                    self.endpoint = Some(result.origin);
                    self.token = Some(token.expose().to_owned());
                    self.pending_invite = None;
                    self.remember_after_login = false;
                    self.start(Request::Me);
                }
            }
            session_store::ResultKind::Revoked => {
                if self.remembered_origin.as_deref() == Some(&origin) {
                    self.remembered_origin = None;
                    self.appearance_dirty = true;
                }
            }
            session_store::ResultKind::Unchanged => {}
            session_store::ResultKind::Error => {
                self.notice =
                    "Windows credential storage is unavailable. Use manual sign-in or try again"
                        .into()
            }
        }
    }
    fn reset(&mut self) {
        self.reset_local(true);
    }
    fn credential_rejected(&mut self) {
        // The rejected bearer may not be the separately saved Windows account.
        // Remove a vault record only if its actual secret and canonical origin match.
        if let (Some(endpoint), Some(token)) = (&self.endpoint, &self.token) {
            self.vault.forget_if_matches(endpoint.clone(), token);
        }
        self.reset_local(false);
        self.notice = "Your sign-in expired. Sign in again.".into();
    }
    fn reset_local(&mut self, user_signout: bool) {
        if user_signout
            && let (Some(e), Some(saved)) = (&self.endpoint, &self.remembered_origin)
            && e.origin() == saved
        {
            self.vault.forget(e.clone());
        }
        self.remember_after_login = true;
        #[cfg(feature = "voice")]
        {
            self.clear_group_call(user_signout);
            self.peer.clear();
        }
        self.control.cancel();
        self.pending_request = None;
        self.platform.stop();
        self.account = None;
        self.avatars.clear();
        self.token = None;
        self.token_input.clear();
        self.pending_invite = None;
        self.join_code.clear();
        self.clear_messages();
        self.spaces.clear();
        self.channels.clear();
        self.parent_space = None;
        self.friends = FriendList::default();
        self.presence = Schedule::default();
        self.background_request = None;
        self.friends_open = false;
        self.friend_input.clear();
        self.selected = None;
        self.draft.clear();
        self.clear_outbound_invite();
        self.notice = "Disconnected locally".into();
        self.settings = false;
        self.settings_page = SettingsPage::Account;
        self.navigation_open = true;
        self.updates_open = false;
        self.dialog = None;
        self.show_session = false;
    }
    fn results(&mut self) {
        while let Ok((id, result)) = self.worker.results.try_recv() {
            let background = self
                .background_request
                .as_ref()
                .is_some_and(|(ticket, _)| *ticket == id);
            let pending = if background {
                self.background_request.take().map(|(_, request)| request)
            } else if self.control.accept(id) {
                self.pending_request.take()
            } else {
                continue;
            };
            if result.is_ok() {
                self.presence.success(Instant::now());
            }
            match result {
                Err(e) => {
                    if let Some(req) = &pending {
                        diagnostics::failure(req, e);
                    }
                    #[cfg(feature = "voice")]
                    let active_room = self.call_space;
                    #[cfg(not(feature = "voice"))]
                    let active_room = None;
                    // This may coincide with losing the active call. Clear a
                    // denied displayed message thread before either short-circuit,
                    // never a different thread the user has just opened.
                    let denied_messages =
                        denied_current_messages(pending.as_ref(), e.status(), self.selected);
                    if denied_messages {
                        self.clear_messages();
                        self.draft.clear();
                        self.selected = None;
                        self.parent_space = None;
                        self.channels.clear();
                        self.clear_outbound_invite();
                    }
                    match e.auth_disposition(pending.as_ref(), self.token.is_some(), active_room) {
                        AuthDisposition::Session => {
                            self.credential_rejected();
                            continue;
                        }
                        AuthDisposition::Call => {
                            #[cfg(feature = "voice")]
                            {
                                self.clear_group_call(false);
                                self.platform.stop_capture();
                            }
                            self.avatars.invalidate();
                            self.notice = e.to_string();
                            continue;
                        }
                        AuthDisposition::Unchanged => {}
                    }

                    if matches!(pending, Some(Request::Friends))
                        && matches!(e.status(), Some(403 | 404))
                    {
                        // A rejected/missing contact snapshot is not a transient socket loss.
                        self.presence.invalidate_contacts();
                    }
                    if background {
                        continue;
                    } // retain a fresh snapshot through brief network loss
                    #[cfg(feature = "voice")]
                    if matches!(&pending,Some(Request::CallMembers(room)) if self.call_space==Some(*room))
                    {
                        self.call_members.clear();
                        continue;
                    }
                    if matches!(&pending, Some(Request::Register(_) | Request::Me)) {
                        self.pending_invite = None;
                        self.token = None;
                    }
                    if matches!(&pending, Some(Request::Join(_))) && e.status() == Some(409) {
                        self.notice = INVALID_OR_EXPIRED.into();
                        continue;
                    }
                    if matches!(e.status(), Some(401 | 403)) {
                        self.avatars.invalidate();
                    }
                    #[cfg(feature = "voice")]
                    if matches!(
                        pending,
                        Some(Request::CallJoin(room) | Request::CallToken(room, _) | Request::CallHeartbeat(room, _))
                            if self.call_space == Some(room)
                    ) {
                        self.end_call();
                    }
                    #[cfg(feature = "gpui-shell")]
                    if let Some(Request::SendImage(room, ..) | Request::FetchImage(room, ..)) =
                        pending
                        && !denied_messages
                    {
                        if self.selected == Some(room) {
                            if matches!(pending, Some(Request::FetchImage(..))) {
                                self.image_ui.viewer = None;
                            }
                            self.image_ui.notice = Some(match e.status() {
                                Some(413) => chat_image_ui::problem(
                                    relayhush_desktop::chat_attachment::ImageProblem::TooLarge,
                                ),
                                Some(400 | 415) => chat_image_ui::problem(
                                    relayhush_desktop::chat_attachment::ImageProblem::Invalid,
                                ),
                                Some(507) => tr(
                                    "Room image storage limit reached",
                                    "Достигнут лимит хранения изображений комнаты",
                                )
                                .into(),
                                _ => localized_notice(&e.to_string()),
                            });
                        }
                        continue;
                    }
                    if let Some(Request::PinnedContext(room, id)) = pending {
                        if self.selected == Some(room) && !denied_messages {
                            if e.status() == Some(404) {
                                self.pin_summaries.retain(|p| p.id != id);
                                if self.pin_context.as_ref().is_some_and(|c| c.anchor_id == id) {
                                    self.pin_context = None;
                                }
                                if self.pin_summaries.len() <= 1 {
                                    self.pinned_open = false;
                                }
                            }
                            self.pin_jump = None;
                            self.notice = tr(
                                "Pinned message unavailable",
                                "Закреплённое сообщение недоступно",
                            )
                            .into();
                        }
                        continue;
                    }
                    if let Some(Request::PinnedMessages(room)) = pending {
                        if self.selected == Some(room) && self.pinned_open {
                            self.pinned_failure = Some(e.to_string());
                            if matches!(e.status(), Some(403 | 404)) {
                                self.pinned_messages.clear();
                                self.pin_summaries.clear();
                                self.pin_context = None;
                                self.pin_jump = None;
                                self.pinned_loaded = false;
                            }
                        }
                        continue;
                    }
                    if let Some(Request::Messages(room) | Request::ChatSnapshot(room)) = pending
                        && !denied_messages
                    {
                        self.fail_messages(room, e.to_string());
                        continue;
                    }
                    self.notice = e.to_string();
                }
                Ok(Reply::Presence) => {}
                Ok(Reply::Account(a)) => {
                    self.notice.clear();
                    if let Some(token) = a.token.clone() {
                        self.token = Some(token);
                    }
                    self.token_input.clear();
                    if let (Some(endpoint), Some(token)) =
                        (self.endpoint.clone(), self.token.clone())
                    {
                        self.avatars.open(endpoint, token, a.user_id);
                    }
                    self.account = Some(a);
                    let remember = std::mem::take(&mut self.remember_after_login);
                    if remember && self.vault.available() {
                        self.save_current_login();
                    }
                    self.updates_open = false;
                    let invite = self.pending_invite.take();
                    if let (Some(i), Some(e), Some(Request::Register(_))) =
                        (invite, self.endpoint.as_ref(), &pending)
                    {
                        match i.code_on(e) {
                            Ok(code) => self.start(Request::Join(code)),
                            Err(err) => self.notice = err.into(),
                        }
                    } else {
                        self.start(Request::Spaces);
                    }
                }
                Ok(Reply::Renamed(a)) => {
                    // A rename must not replace the authentication state,
                    // cancel a call or reinitialize the private avatar cache.
                    if let Some(account) =
                        self.account.as_mut().filter(|old| old.user_id == a.user_id)
                    {
                        account.name = a.name;
                        for message in &mut self.messages {
                            if message.user_id == account.user_id {
                                message.name = account.name.clone();
                            }
                        }
                        #[cfg(feature = "voice")]
                        for member in &mut self.call_members {
                            if member.user_id == account.user_id {
                                member.name = account.name.clone();
                            }
                        }
                        self.notice = tr("Display name saved", "Имя сохранено").into();
                    }
                }
                Ok(Reply::Spaces(s)) => {
                    // Active-DM nickname refresh now shares the presence schedule.
                    // Its authorized space list must still revoke a disappeared DM.
                    #[cfg(feature = "voice")]
                    {
                        let removed: Vec<_> = self
                            .spaces
                            .iter()
                            .filter(|old| old.is_dm() && !s.iter().any(|new| new.id == old.id))
                            .map(|old| old.id)
                            .collect();
                        if self.call_space.is_some_and(|id| removed.contains(&id)) {
                            self.end_call();
                        }
                        if self.peer.room().is_some_and(|id| removed.contains(&id)) {
                            self.peer.stop();
                        }
                    }
                    if self.spaces.iter().map(|s| s.id).ne(s.iter().map(|s| s.id)) {
                        self.avatars.invalidate();
                    }
                    // An authorized DM refresh can be newer than the contact
                    // snapshot while its pane is closed. Keep only the name in
                    // matching known friends synchronized by stable ID; do not
                    // grant friendship or extend presence snapshot validity.
                    for space in s
                        .iter()
                        .filter(|space| space.is_dm() && !space.name.trim().is_empty())
                    {
                        if let Some(friend) = self
                            .friends
                            .friends
                            .iter_mut()
                            .find(|friend| Some(friend.user_id) == space.peer_user_id)
                        {
                            friend.name.clone_from(&space.name);
                        }
                    }
                    self.spaces = s;
                    if self
                        .parent_space
                        .is_some_and(|id| !self.info(id).is_some_and(Space::can_invite))
                    {
                        self.clear_outbound_invite();
                    }
                    if let Some(id) = self.parent_space.or(self.selected)
                        && !self.spaces.iter().any(|s| s.id == id)
                    {
                        self.selected = None;
                        self.clear_messages();
                        self.draft.clear();
                        self.clear_outbound_invite();
                        self.channels.clear();
                        self.parent_space = None;
                    }
                }
                Ok(Reply::Space(s)) => {
                    if !self.spaces.iter().any(|x| x.id == s.id) {
                        self.spaces.push(s.clone());
                    }
                    self.select(s.id);
                }
                Ok(Reply::Friends(f)) => {
                    self.presence.contacts_received(Instant::now());
                    if self
                        .friends
                        .friends
                        .iter()
                        .map(|f| f.user_id)
                        .ne(f.friends.iter().map(|f| f.user_id))
                        || self
                            .friends
                            .blocked
                            .iter()
                            .map(|f| f.user_id)
                            .ne(f.blocked.iter().map(|f| f.user_id))
                    {
                        self.avatars.invalidate();
                    }
                    #[cfg(feature = "voice")]
                    {
                        let revoked: Vec<_> = self
                            .spaces
                            .iter()
                            .filter(|s| {
                                s.is_dm()
                                    && !s.peer_user_id.is_some_and(|id| {
                                        f.friends.iter().any(|fr| fr.user_id == id)
                                    })
                            })
                            .map(|s| s.id)
                            .collect();
                        if self.call_space.is_some_and(|id| revoked.contains(&id)) {
                            self.end_call();
                        }
                        if self.peer.room().is_some_and(|id| revoked.contains(&id)) {
                            self.peer.stop();
                        }
                    }
                    self.spaces.retain(|s| {
                        !s.is_dm()
                            || s.peer_user_id
                                .is_some_and(|id| f.friends.iter().any(|fr| fr.user_id == id))
                    });
                    if let Some(id) = self.selected
                        && self.parent_space.is_none()
                        && !self.spaces.iter().any(|s| s.id == id)
                    {
                        self.selected = None;
                        self.clear_messages();
                        self.draft.clear();
                    }
                    // A current friend refresh is also authoritative for any
                    // still-authorized existing DM title; never create a room.
                    for space in self.spaces.iter_mut().filter(|space| space.is_dm()) {
                        if let Some(friend) = f.friends.iter().find(|friend| {
                            Some(friend.user_id) == space.peer_user_id
                                && !friend.name.trim().is_empty()
                        }) {
                            space.name.clone_from(&friend.name);
                        }
                    }
                    self.friends = f;
                }
                Ok(Reply::FriendChanged) => {
                    self.presence.invalidate_contacts();
                    self.avatars.invalidate();
                    #[cfg(feature = "voice")]
                    if let Some(Request::FriendRemove(user) | Request::FriendBlock(user)) = pending
                    {
                        let affected: Vec<_> = self
                            .spaces
                            .iter()
                            .filter(|s| s.is_dm() && s.peer_user_id == Some(user))
                            .map(|s| s.id)
                            .collect();
                        if self.peer.room().is_some_and(|id| affected.contains(&id)) {
                            self.peer.stop();
                        }
                        if self.call_space.is_some_and(|id| affected.contains(&id)) {
                            self.end_call();
                        }
                    }
                    self.friend_input.clear();
                    self.start(Request::Friends);
                }
                Ok(Reply::Channels(channels)) => {
                    if matches!(&pending, Some(Request::Channels(_)))
                        && channel_reply_matches(self.parent_space, &pending)
                    {
                        self.channels = channels;
                        if let Some(id) = self.selected
                            && self.can_message(id)
                        {
                            self.start(Self::chat_snapshot_request(id));
                        }
                    }
                }
                Ok(Reply::Channel(channel)) => {
                    if matches!(&pending, Some(Request::CreateChannel(..)))
                        && channel_reply_matches(self.parent_space, &pending)
                    {
                        if !self.channels.iter().any(|c| c.id == channel.id) {
                            self.channels.push(channel.clone());
                        }
                        self.select(channel.id);
                    }
                }
                Ok(Reply::Dm(space)) => {
                    if !self.spaces.iter().any(|s| s.id == space.id) {
                        self.spaces.push(space.clone());
                    }
                    self.friends_open = false;
                    self.select(space.id);
                }
                Ok(Reply::Invite(v)) => {
                    if let Some(Request::Invite(group_id)) = pending
                        && self.parent_space == Some(group_id)
                        && self.info(group_id).is_some_and(Space::can_invite)
                        && let Some(endpoint) = &self.endpoint
                    {
                        match Invitation::from_code(endpoint, &v.code) {
                            Ok(link) => {
                                self.clear_outbound_invite();
                                self.invite = Some(PreparedGroupInvite {
                                    group_id,
                                    label: format!("{} (#{group_id})", self.current_name(group_id)),
                                    link,
                                    #[cfg(feature = "gpui-shell")]
                                    clipboard_submitted: false,
                                });
                                #[cfg(not(feature = "gpui-shell"))]
                                {
                                    self.notice = "Invitation created".into();
                                }
                            }
                            Err(problem) => {
                                self.clear_outbound_invite();
                                self.notice = problem.into();
                            }
                        }
                    }
                }
                Ok(Reply::Messages(items)) => {
                    if let Some(Request::Messages(room)) = pending {
                        self.receive_messages(room, items);
                        if self.selected == Some(room)
                            && self.pinned_open
                            && !self.pin_snapshot_known
                        {
                            self.start(Request::PinnedMessages(room));
                        }
                    }
                }
                Ok(Reply::ChatSnapshot(snapshot)) => {
                    if let Some(Request::ChatSnapshot(room)) = pending
                        && self.selected == Some(room)
                        && self.can_message(room)
                    {
                        let (items, pins) = snapshot.into_parts();
                        let legacy = pins.is_none();
                        self.pin_snapshot_known = !legacy;
                        if !legacy {
                            self.pinned_messages.clear();
                        }
                        let pins = pins.unwrap_or_else(|| {
                            items
                                .iter()
                                .rev()
                                .filter(|m| m.pinned)
                                .map(PinSummary::from_message)
                                .collect()
                        });
                        self.receive_messages(room, items);
                        self.reconcile_pins(pins);
                        if legacy && self.pinned_open {
                            self.start(Request::PinnedMessages(room));
                        }
                    }
                }
                Ok(Reply::PinnedMessages(items)) => {
                    if let Some(Request::PinnedMessages(room)) = pending
                        && self.selected == Some(room)
                        && self.pinned_open
                        && self.can_message(room)
                    {
                        self.pinned_loaded = true;
                        self.pinned_failure = None;
                        self.reconcile_pins(
                            items
                                .iter()
                                .filter(|m| m.pinned)
                                .map(PinSummary::from_message)
                                .collect(),
                        );
                        self.pinned_messages = items;
                    }
                }
                Ok(Reply::PinnedContext(context)) => {
                    if let Some(Request::PinnedContext(room, id)) = pending {
                        self.accept_pinned_context(room, id, context);
                    }
                }
                Ok(Reply::MessageChanged(item)) => {
                    if let Some(
                        Request::Reaction(room, message, ..)
                        | Request::PinMessage(room, message, ..),
                    ) = pending
                        && self.selected == Some(room)
                        && item.id == message
                    {
                        if let Some(existing) = self.messages.iter_mut().find(|m| m.id == message) {
                            *existing = item.clone();
                        }
                        if item.pinned {
                            if let Some(pin) =
                                self.pin_summaries.iter_mut().find(|p| p.id == message)
                            {
                                *pin = PinSummary::from_message(&item);
                            } else {
                                self.pin_summaries
                                    .insert(0, PinSummary::from_message(&item));
                            }
                        } else {
                            self.pin_summaries.retain(|p| p.id != message);
                            if self
                                .pin_context
                                .as_ref()
                                .is_some_and(|c| c.anchor_id == message)
                            {
                                self.pin_context = None;
                                self.pin_jump = None;
                            }
                            if self.pin_summaries.len() <= 1 {
                                self.pinned_open = false;
                            }
                        }
                        if let Some(context) = &mut self.pin_context
                            && let Some(m) = context.messages.iter_mut().find(|m| m.id == message)
                        {
                            *m = item.clone();
                        }
                        if self.pinned_open {
                            if item.pinned {
                                if let Some(existing) =
                                    self.pinned_messages.iter_mut().find(|m| m.id == message)
                                {
                                    *existing = item;
                                } else {
                                    self.pinned_messages.insert(0, item);
                                }
                            } else {
                                self.pinned_messages.retain(|m| m.id != message);
                            }
                        }
                        self.notice.clear();
                        self.start(Self::chat_snapshot_request(room));
                    }
                }
                Ok(Reply::SentImage(m)) => {
                    if let Some(Request::SendImage(room, ..)) = pending
                        && self.selected == Some(room)
                        && m.image.is_some()
                    {
                        #[cfg(feature = "gpui-shell")]
                        {
                            self.local_sent = Some((room, m.id));
                            self.image_ui.cancel();
                        }
                        if !self.messages.iter().any(|item| item.id == m.id) {
                            self.messages.push(m);
                        }
                        self.notice.clear();
                    }
                }
                Ok(Reply::FetchedImage(pixels)) => {
                    #[cfg(feature = "gpui-shell")]
                    if let Some(Request::FetchImage(room, id, thumbnail)) = pending
                        && self.message_image_exists(room, id)
                    {
                        self.image_ui.open(room, id, thumbnail, pixels);
                    }
                    #[cfg(not(feature = "gpui-shell"))]
                    let _ = pixels;
                }
                Ok(Reply::Sent(m)) => {
                    if let Some(Request::Send(room, _)) = pending
                        && self.selected == Some(room)
                    {
                        #[cfg(feature = "gpui-shell")]
                        {
                            self.local_sent = Some((room, m.id));
                        }
                        if !self.messages.iter().any(|x| x.id == m.id) {
                            self.messages.push(m);
                        }
                        self.draft.clear();
                        self.notice.clear();
                    }
                }
                #[cfg(not(feature = "voice"))]
                Ok(
                    Reply::CallJoined(_)
                    | Reply::CallHeartbeat
                    | Reply::CallLeft
                    | Reply::CallToken(_)
                    | Reply::CallMembers(..),
                ) => {
                    self.notice = "Media engine unavailable in this build".into();
                }
                #[cfg(feature = "voice")]
                Ok(Reply::CallJoined(lease)) => {
                    self.call_lease = Some(lease.lease.clone());
                    self.voice.refresh_auth();
                    self.next_heartbeat = Instant::now() + Duration::from_secs(25);
                    self.call_members.clear();
                    self.next_call_members = Instant::now();
                    if let Some(id) = self.call_space
                        && !self.call_media_requested
                    {
                        self.call_media_requested = true;
                        if let Some(a) = &self.attempt {
                            a.set(Stage::Access);
                        }
                        self.start(Request::CallToken(id, lease.lease));
                    }
                }
                #[cfg(feature = "voice")]
                Ok(Reply::CallToken(token)) => {
                    if self.call_space.is_some() {
                        let initial = self
                            .mix_scope()
                            .as_ref()
                            .map(|scope| self.participant_mixer.initial(scope))
                            .unwrap_or_default();
                        if let Some(a) = &self.attempt {
                            a.set(Stage::Worker);
                            self.voice
                                .connect(token.url, token.token, initial, a.clone());
                        }
                    }
                }
                #[cfg(feature = "voice")]
                Ok(Reply::CallHeartbeat) => self.voice.refresh_auth(),
                #[cfg(feature = "voice")]
                Ok(Reply::CallMembers(room, members)) => {
                    if self.call_space == Some(room) {
                        self.call_members = members.into_iter().take(100).collect();
                    }
                }
                #[cfg(feature = "voice")]
                Ok(Reply::CallLeft) => {}
            }
        }
    }
    #[cfg(feature = "voice")]
    fn group_call_button(&mut self, ui: &mut egui::Ui, id: i64) {
        let eligible = self.call_space.is_none()
            && !self.peer.active()
            && !self.control.busy()
            && self.can_call(id)
            && self.info(id).is_some_and(|s| !s.is_dm());
        if ui
            .add_enabled(
                eligible,
                icons::primary(
                    ui,
                    Icon::Phone,
                    tr("Join group call", "Групповой звонок"),
                    Palette::get(ui),
                ),
            )
            .on_hover_text(tr(
                "Join this room with the microphone initially muted.",
                "Войти в эту комнату с выключенным микрофоном.",
            ))
            .clicked()
        {
            self.begin_call(id);
        }
    }
    #[cfg(feature = "voice")]
    fn begin_call(&mut self, id: i64) {
        if self.call_space.is_none() && !self.peer.active() {
            if self.control.busy() {
                self.notice = "Wait for the current voice operation".into();
                return;
            }
            panic_receipt::set_phase(panic_receipt::Phase::CallRequested);
            self.notice.clear();
            self.attempt = Some(Attempt::start());
            self.call_label = self.current_name(id);
            self.call_space = Some(id);
            self.call_lease = None;
            self.call_media_requested = false;
            self.next_heartbeat = Instant::now() + Duration::from_secs(25);
            self.start(Request::CallJoin(id));
            if !self.control.busy() {
                self.end_call();
            }
        }
    }
    #[cfg(feature = "voice")]
    fn end_call(&mut self) {
        self.clear_group_call(true);
    }
    #[cfg(feature = "voice")]
    fn clear_group_call(&mut self, notify_server: bool) {
        if let Some(a) = self.attempt.take() {
            a.set(Stage::Closed);
        }
        self.call_members.clear();
        self.voice.stop();
        self.call_media_requested = false;
        self.call_label.clear();
        if let Some(id) = self.call_space.take() {
            self.control.cancel();
            if let Some(lease) = self.call_lease.take()
                && notify_server
            {
                self.start(Request::CallLeave(id, lease));
            }
        }
    }
    fn language_ui(&mut self, ui: &mut egui::Ui, compact: bool) {
        let current = language();
        let selected = if ui
            .selectable_label(
                current == Language::English,
                if compact { "EN" } else { "English" },
            )
            .on_hover_text("English")
            .clicked()
        {
            Some(Language::English)
        } else if ui
            .selectable_label(
                current == Language::Russian,
                if compact { "RU" } else { "Русский" },
            )
            .on_hover_text("Русский")
            .clicked()
        {
            Some(Language::Russian)
        } else {
            None
        };
        if let Some(selected) = selected
            && selected != current
        {
            self.appearance_dirty = true;
            self.prefs
                .lock()
                .unwrap_or_else(|e| e.into_inner())
                .language = selected;
            set_language(selected);
            ui.ctx().request_repaint();
        }
    }
    fn signin_ui(&mut self, ctx: &egui::Context) {
        egui::TopBottomPanel::top("signin-top")
            .frame(
                egui::Frame::new()
                    .inner_margin(egui::Margin::symmetric(24, 5))
                    .fill(Palette::from_dark(ctx.style().visuals.dark_mode).bg),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    theme::mark(ui, 28.0);
                    ui.label(RichText::new("Relayhush").size(18.0).strong());
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        self.language_ui(ui, true);
                        if self.update.corner(ui).unwrap_or_else(|| {
                            ui.add(icons::button(
                                ui,
                                Icon::Download,
                                tr("Updates", "Обновления"),
                            ))
                            .clicked()
                        }) {
                            self.updates_open = true;
                        }
                    });
                });
            });
        egui::CentralPanel::default().show(ctx, |ui| {
            let p = Palette::get(ui);
            let available = ui.available_size();
            egui::ScrollArea::vertical().auto_shrink([false,false]).show(ui, |ui| {
                ui.add_space(((available.y-535.0)/2.0).max(10.0));
                ui.vertical_centered(|ui| {
                    let width = (ui.available_width()-30.0).clamp(280.0, 438.0);
                    ui.allocate_ui_with_layout(Vec2::new(width,0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
                        ui.set_width(width);
                        theme::card(p).show(ui, |ui| {
                            ui.set_width((width-42.0).max(230.0));
                            ui.horizontal(|ui| { theme::mark(ui,36.0); ui.vertical(|ui| {
                                ui.label(RichText::new("Relayhush").size(27.0).strong());
                            }); });
                            ui.add_space(8.0);
                            ui.label(RichText::new(if self.register_mode {tr("Paste an invitation from your friend to join their server.", "Вставьте приглашение от друга, чтобы войти на его сервер.")} else {tr("Sign in to your server with your private token.", "Войдите на свой сервер с помощью личного токена.")}).size(15.0).color(p.muted));
                            ui.add_space(14.0);
                            ui.horizontal(|ui| {
                                if ui.selectable_label(self.register_mode, tr("Create account", "Создать аккаунт")).clicked() {self.register_mode=true;self.token_input.clear();self.notice.clear();}
                                if ui.selectable_label(!self.register_mode, tr("Sign in", "Войти")).clicked() {self.register_mode=false;self.notice.clear();}
                            });
                            ui.add_space(8.0);
                            let server_label=theme::caption(ui,if self.register_mode {tr("INVITATION LINK OR SERVER", "ПРИГЛАШЕНИЕ ИЛИ СЕРВЕР")} else {tr("SERVER ADDRESS", "АДРЕС СЕРВЕРА")});
                            let hide_invitation=self.endpoint_input.contains('#');
                            let hint=if self.register_mode {tr("Paste your friend's invitation", "Вставьте приглашение от друга")} else {tr("https://your-server", "https://ваш-сервер")};
                            ui.add(theme::field(&mut self.endpoint_input,hint).password(hide_invitation).char_limit(2048)).labelled_by(server_label.id);
                            let destination=SignInDestination::parse(self.connection_input());
                            match &destination { Ok(d)=> {let origin=d.endpoint().origin(); if self.endpoint_input.trim().is_empty() {theme::muted(ui,&format!("{} {origin}",tr("Without a link: local server", "Без ссылки: локальный сервер")));} else {theme::muted(ui,&format!("{} {origin}",tr("You will connect to:", "Подключение к:")));} }, Err(e)=>{ui.colored_label(p.danger,localized_notice(e));} }
                            ui.add_space(7.0);
                            let response = if self.register_mode {
                                let label=theme::caption(ui,tr("DISPLAY NAME","ИМЯ ПРОФИЛЯ"));
                                ui.add(theme::field(&mut self.name,tr("Your name","Ваше имя"))).labelled_by(label.id)
                            } else {
                                let label=theme::caption(ui,tr("SESSION TOKEN","ТОКЕН СЕССИИ"));
                                ui.add(theme::field(&mut self.token_input,tr("Paste your private token","Вставьте личный токен")).password(true)).labelled_by(label.id)
                            };
                            let busy=self.control.busy() || self.vault.busy();
                            let valid = !busy && destination.is_ok() && if self.register_mode {!self.name.trim().is_empty()} else {!self.token_input.trim().is_empty()};
                            let enter=response.lost_focus() && ui.input(|i|i.key_pressed(egui::Key::Enter));
                            let label=if self.register_mode && matches!(&destination,Ok(SignInDestination::Invite(_))) {tr("Create account and join", "Создать аккаунт и войти")} else if self.register_mode {tr("Create account", "Создать аккаунт")} else {tr("Connect securely","Подключиться")};
                            let width=ui.available_width();
                            let clicked=ui.allocate_ui_with_layout(Vec2::new(width,44.0),egui::Layout::top_down(egui::Align::Center),|ui|ui.add_enabled(valid,icons::primary(ui,Icon::Join,label,p).min_size(Vec2::new(width,44.0))).clicked()).inner;
                            if clicked || (valid&&enter) { self.login(self.register_mode); }
                            if self.vault.available(){
                                ui.add_enabled(!busy, egui::Checkbox::new(&mut self.remember_after_login,tr("Remember me on this Windows account","Запомнить вход на этом компьютере")));
                                if let Some(saved)=self.remembered_origin.clone() {
                                    let matches=session_store::matches_origin(self.connection_input(),&saved);
                                    if ui.add_enabled(!busy && matches,egui::Button::new(format!("{} {saved}",tr("Continue on","Продолжить на")))).clicked() && let Ok(e)=Endpoint::parse(&saved){self.vault.recall(e);}
                                    if ui.add_enabled(!busy,egui::Button::new(tr("Forget saved login","Забыть сохранённый вход"))).clicked() && let Ok(e)=Endpoint::parse(&saved){self.vault.forget(e);}
                                }
                            }
                            if busy { motion::indicator(ui,tr("Connecting…","Подключение…")); }
                            if !self.notice.is_empty() {ui.colored_label(p.danger,localized_notice(&self.notice));}
                            ui.add_space(10.0);
                            ui.separator();
                            theme::muted(ui,tr("Keep your session token private. Unless you choose to remember your login on Windows, copy it before closing.","Не отправляйте личный токен в чат. Если вход не сохранён в Windows, скопируйте токен перед выходом."));
                        });
                    });
                    ui.add_space(14.0);
                    theme::muted(ui,tr("Messages can be read by the server administrator.", "Администратор сервера может читать сообщения."));
                });
            });
        });
        if self.updates_open {
            self.signed_out_updates_ui(ctx);
        }
    }
    fn signed_out_updates_ui(&mut self, ctx: &egui::Context) {
        let mut open = self.updates_open;
        egui::Window::new(tr("Update settings", "Настройки обновлений"))
            .id(egui::Id::new("signed-out-updates"))
            .open(&mut open)
            .collapsible(false)
            .resizable(true)
            .default_width(460.0)
            .show(ctx, |ui| {
                theme::muted(
                    ui,
                    tr(
                        "You can check and prepare verified updates without signing in.",
                        "Проверяйте и подготавливайте проверенные обновления без входа.",
                    ),
                );
                egui::ScrollArea::vertical()
                    .max_height((ctx.screen_rect().height() - 110.0).max(280.0))
                    .show(ui, |ui| {
                        self.update.ui(ui);
                        self.prefs
                            .lock()
                            .unwrap_or_else(|e| e.into_inner())
                            .check_updates_on_startup = self.update.startup_check();
                    });
            });
        self.updates_open = open;
    }
    fn dialog_ui(&mut self, ctx: &egui::Context) {
        let Some(dialog) = self.dialog else {
            return;
        };
        if matches!(dialog,SpaceDialog::Channel(id) if !channel_parent_active(self.parent_space,id))
        {
            self.dialog = None;
            self.new_channel.clear();
            return;
        }
        let mut open = true;
        let mut submitted = false;
        let title = match dialog {
            SpaceDialog::Create => tr("Create a private space", "Создать приватное пространство"),
            SpaceDialog::Join => tr("Join with invitation", "Войти по приглашению"),
            SpaceDialog::Channel(_) => tr("Create a channel", "Создать канал"),
        };
        egui::Window::new(title)
            .id(egui::Id::new("space-dialog"))
            .open(&mut open)
            .collapsible(false)
            .resizable(false)
            .default_width(360.0)
            .anchor(egui::Align2::CENTER_CENTER, Vec2::ZERO)
            .show(ctx, |ui| {
                let p = Palette::get(ui);
                ui.set_min_width(320.0);
                let req = match dialog {
                    SpaceDialog::Create => {
                        theme::muted(
                            ui,
                            tr(
                                "Only invited people can join.",
                                "Войти смогут только приглашённые участники.",
                            ),
                        );
                        theme::caption(ui, tr("SPACE NAME", "НАЗВАНИЕ"));
                        ui.add(theme::field(
                            &mut self.new_space,
                            tr("e.g. Night Crew", "Например, Ночная команда"),
                        ));
                        Request::Create(self.new_space.trim().to_owned())
                    }
                    SpaceDialog::Join => {
                        theme::muted(
                            ui,
                            tr(
                                "Paste the invitation link or code from the owner.",
                                "Вставьте ссылку или код приглашения от владельца.",
                            ),
                        );
                        theme::caption(ui, tr("INVITATION", "ПРИГЛАШЕНИЕ"));
                        ui.add(
                            theme::field(
                                &mut self.join_code,
                                tr("Private invitation", "Приватное приглашение"),
                            )
                            .password(true),
                        );
                        let result = self
                            .endpoint
                            .as_ref()
                            .ok_or(INVALID_LINK)
                            .and_then(|e| Invitation::join_code_for(e, &self.join_code));
                        if let Err(e) = &result
                            && !self.join_code.trim().is_empty()
                        {
                            ui.colored_label(p.danger, localized_notice(e));
                        }
                        Request::Join(result.unwrap_or_default())
                    }
                    SpaceDialog::Channel(id) => {
                        theme::muted(ui, &self.current_name(id));
                        theme::caption(ui, tr("CHANNEL NAME", "НАЗВАНИЕ КАНАЛА"));
                        ui.add(theme::field(
                            &mut self.new_channel,
                            tr("e.g. game-plan", "Например, план игры"),
                        ));
                        ui.checkbox(
                            &mut self.channel_voice,
                            tr("Voice channel", "Голосовой канал"),
                        );
                        Request::CreateChannel(
                            id,
                            self.new_channel.trim().to_owned(),
                            if self.channel_voice { "voice" } else { "text" }.into(),
                        )
                    }
                };
                let valid = !self.control.busy()
                    && match dialog {
                        SpaceDialog::Create => !self.new_space.trim().is_empty(),
                        SpaceDialog::Join => matches!(&req,Request::Join(code) if !code.is_empty()),
                        SpaceDialog::Channel(id) => {
                            channel_parent_active(self.parent_space, id)
                                && self.info(id).is_some_and(Space::can_invite)
                                && !self.new_channel.trim().is_empty()
                        }
                    };
                ui.add_space(8.0);
                if ui
                    .add_enabled(
                        valid,
                        theme::primary(title, p).min_size(Vec2::new(ui.available_width(), 40.0)),
                    )
                    .clicked()
                {
                    self.start(req);
                    submitted = true;
                }
            });
        if submitted || !open {
            self.dialog = None;
            self.new_space.clear();
            self.new_channel.clear();
            self.join_code.clear();
        }
    }
    fn friends_ui(&mut self, ctx: &egui::Context) {
        let mut open = self.friends_open;
        egui::Window::new(tr(
            "Friends and private messages",
            "Друзья и личные сообщения",
        ))
        .open(&mut open)
        .id(egui::Id::new("friends-window"))
        .default_width(480.)
        .default_height(440.)
        .show(ctx, |ui| {
            if let Some(account) = &self.account {
                ui.label(format!(
                    "{} #{}",
                    tr("Your ID:", "Ваш ID:"),
                    account.user_id
                ));
                if ui
                    .add(icons::button(
                        ui,
                        Icon::Copy,
                        tr("Copy my account ID", "Копировать мой ID"),
                    ))
                    .clicked()
                {
                    ui.ctx().copy_text(account.user_id.to_string());
                }
            }
            ui.label(tr(
                "Request by exact user ID; no public directory.",
                "Запрос по точному ID; публичного каталога нет.",
            ));
            ui.horizontal_wrapped(|ui| {
                ui.add(
                    theme::field(&mut self.friend_input, tr("Account ID", "ID аккаунта"))
                        .desired_width(140.0),
                );
                let id = self
                    .friend_input
                    .trim()
                    .parse::<i64>()
                    .ok()
                    .filter(|id| *id > 0);
                if ui
                    .add_enabled(
                        !self.control.busy() && id.is_some(),
                        icons::primary(
                            ui,
                            Icon::Invite,
                            tr("Send request", "Отправить запрос"),
                            Palette::get(ui),
                        ),
                    )
                    .clicked()
                    && let Some(id) = id
                {
                    self.start(Request::FriendRequest(id));
                }
            });
            if ui
                .add_enabled(
                    !self.control.busy(),
                    icons::button(
                        ui,
                        Icon::Refresh,
                        tr("Refresh friend list", "Обновить список"),
                    ),
                )
                .clicked()
            {
                self.start(Request::Friends);
            }
            let people = self.friends.clone();
            let mut action = None;
            ui.separator();
            ui.heading(tr("Friends", "Друзья"));
            let initial_contacts = self.control.busy()
                && matches!(self.pending_request, Some(Request::Friends))
                && people.friends.is_empty()
                && people.incoming.is_empty()
                && people.outgoing.is_empty()
                && people.blocked.is_empty();
            if motion::loading_visual(initial_contacts, people.friends.is_empty(), false)
                == motion::LoadingVisual::Skeleton
            {
                motion::skeleton(ui, tr("Loading contacts…", "Загрузка контактов…"), 3);
            } else if people.friends.is_empty() {
                theme::muted(ui, tr("No friends yet", "Пока нет друзей"));
            }
            egui::ScrollArea::vertical()
                .max_height(330.0)
                .show(ui, |ui| {
                    for f in people.friends {
                        ui.horizontal_wrapped(|ui| {
                            self.avatars.show(ui, &f.name, f.user_id, 34.0);
                            ui.vertical(|ui| {
                                ui.label(RichText::new(&f.name).strong());
                                theme::muted(ui, &format!("#{}", f.user_id));
                                ui.label(presence_label(
                                    self.presence.known(Instant::now(), f.online),
                                ));
                            });
                            if ui
                                .add(icons::primary(
                                    ui,
                                    Icon::Message,
                                    tr("Message", "Написать"),
                                    Palette::get(ui),
                                ))
                                .clicked()
                            {
                                action = Some(Request::OpenDm(f.user_id));
                            }
                            ui.menu_button(tr("More", "Ещё"), |ui| {
                                if ui
                                    .button(tr("Remove friend", "Удалить из друзей"))
                                    .clicked()
                                {
                                    action = Some(Request::FriendRemove(f.user_id));
                                    ui.close_menu();
                                }
                                if ui
                                    .add(icons::danger(
                                        ui,
                                        Icon::Close,
                                        tr("Block", "Заблокировать"),
                                        Palette::get(ui),
                                    ))
                                    .clicked()
                                {
                                    action = Some(Request::FriendBlock(f.user_id));
                                    ui.close_menu();
                                }
                            });
                        });
                    }
                    ui.heading(tr("Incoming", "Входящие"));
                    if people.incoming.is_empty() && !initial_contacts {
                        theme::muted(ui, tr("No incoming requests", "Нет входящих запросов"));
                    }
                    for f in people.incoming {
                        ui.horizontal_wrapped(|ui| {
                            ui.label(format!("{} · #{}", f.name, f.user_id));
                            if ui
                                .add(icons::button(ui, Icon::Check, tr("Accept", "Принять")))
                                .clicked()
                            {
                                action = Some(Request::FriendRespond(f.user_id, true));
                            }
                            if ui
                                .add(icons::button(ui, Icon::Close, tr("Reject", "Отклонить")))
                                .clicked()
                            {
                                action = Some(Request::FriendRespond(f.user_id, false));
                            }
                            if ui.button(tr("Block", "Заблокировать")).clicked() {
                                action = Some(Request::FriendBlock(f.user_id));
                            }
                        });
                    }
                    ui.heading(tr("Outgoing", "Исходящие"));
                    if people.outgoing.is_empty() && !initial_contacts {
                        theme::muted(ui, tr("No outgoing requests", "Нет исходящих запросов"));
                    }
                    for f in people.outgoing {
                        ui.horizontal(|ui| {
                            ui.label(format!("#{}", f.user_id));
                            if ui
                                .add(icons::button(ui, Icon::Close, tr("Cancel", "Отменить")))
                                .clicked()
                            {
                                action = Some(Request::FriendRemove(f.user_id));
                            }
                        });
                    }
                    ui.heading(tr("Blocked", "Заблокированные"));
                    if people.blocked.is_empty() {
                        theme::muted(
                            ui,
                            tr("No blocked accounts", "Нет заблокированных аккаунтов"),
                        );
                    }
                    for f in people.blocked {
                        ui.horizontal(|ui| {
                            ui.label(format!("#{}", f.user_id));
                            if ui.button(tr("Unblock", "Разблокировать")).clicked() {
                                action = Some(Request::FriendUnblock(f.user_id));
                            }
                        });
                    }
                });
            if let Some(req) = action {
                if !self.control.busy() {
                    self.start(req);
                } else {
                    self.notice = "Wait for active network request".into();
                }
            }
        });
        self.friends_open = open && self.account.is_some();
    }
    fn show_settings(&mut self, page: SettingsPage) {
        self.settings_page = page;
        self.settings = true;
    }
    fn open_contacts(&mut self) {
        self.friends_open = true;
        if !self.control.busy() {
            self.start(Request::Friends);
        }
    }
    // Only the existing consent path can start screen sharing. Hiding settings
    // or leaving the media page revokes unshared capture and hides remote view.
    fn hide_media_settings(&mut self) {
        #[cfg(feature = "voice")]
        {
            self.voice.stop_view();
            if self.voice.is_sharing_requested() {
                self.platform.hide_preview();
            } else {
                self.platform.stop_capture();
            }
        }
        #[cfg(not(feature = "voice"))]
        self.platform.stop_capture();
    }
    fn settings_ui(&mut self, ctx: &egui::Context) {
        let mut open = self.settings;
        let previous = self.settings_page;
        let binding = self
            .prefs
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .hotkey_capture;
        let mut close_clicked = false;
        let screen = ctx.screen_rect();
        let (width, height) = layout::settings_size(screen.width(), screen.height());
        egui::Window::new(tr("Settings", "Настройки"))
            .id(egui::Id::new("settings-window"))
            .title_bar(false)
            .collapsible(false)
            .resizable(false)
            .fixed_size(Vec2::new(width, height))
            .anchor(egui::Align2::CENTER_CENTER, Vec2::ZERO)
            .show(ctx, |ui| {
                let p = Palette::get(ui);
                ui.horizontal(|ui| {
                    ui.heading(tr("Settings", "Настройки"));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        close_clicked = ui.add(icons::button(ui, Icon::Close, tr("Close settings", "Закрыть настройки")))
                            .on_hover_text(tr("Return to the app (Esc)", "Вернуться в приложение (Esc)")).clicked();
                    });
                });
                ui.separator();
                ui.horizontal_top(|ui| {
                    ui.allocate_ui_with_layout(Vec2::new(192.0, height-54.0), egui::Layout::top_down(egui::Align::Min), |ui| {
                        for (page, icon, label) in [
                            (SettingsPage::Account, Icon::Contacts, tr("Account", "Аккаунт")),
                            (SettingsPage::Voice, Icon::Voice, tr("Voice", "Голос")),
                            (SettingsPage::Screen, Icon::Screen, tr("Screen", "Экран")),
                            (SettingsPage::Updates, Icon::Download, tr("Updates", "Обновления")),
                        ] {
                            if icons::nav_row(ui, icon, label, self.settings_page == page, p).clicked() {
                                self.settings_page = page;
                            }
                        }
                    });
                    ui.separator();
                    ui.add_space(8.0);
                    // ScrollArea inherits its parent's layout. Explicitly
                    // give the content pane a bounded top-down child; using
                    // the horizontal split as its parent lays sections out
                    // in one long clipped row.
                    let content_width=(width-224.0).max(120.0);
                    ui.allocate_ui_with_layout(Vec2::new(content_width, height-54.0), egui::Layout::top_down(egui::Align::Min), |ui| {
                        ui.set_width(content_width);
                        egui::ScrollArea::vertical()
                            .id_salt(("settings-section", self.settings_page as u8))
                            .max_height(height-54.0)
                            .auto_shrink([false,false])
                            .show(ui, |ui| match self.settings_page {
                        SettingsPage::Account => {
                            ui.heading(tr("Your appearance", "Оформление"));
                            ui.horizontal(|ui| {
                                ui.add_sized([112.0,34.0],egui::Label::new(tr("Language", "Язык")));
                                self.language_ui(ui,false);
                            });
                            let current_dark=self.prefs.lock().unwrap_or_else(|e|e.into_inner()).dark_theme;
                            let mut dark=current_dark;
                            ui.horizontal_wrapped(|ui| {
                                ui.add_sized([112.0,34.0],egui::Label::new(tr("Theme", "Тема")));
                                ui.selectable_value(&mut dark, true, tr("Dark", "Тёмная"));
                                ui.selectable_value(&mut dark, false, tr("Light", "Светлая"));
                            });
                            if dark != current_dark {
                                self.prefs.lock().unwrap_or_else(|e|e.into_inner()).dark_theme=dark;
                                self.appearance_dirty = true;
                                theme::install(ctx,dark);
                                ctx.request_repaint();
                            }
                            let mut reduce_motion=self.prefs.lock().unwrap_or_else(|e|e.into_inner()).reduce_motion;
                            if ui.checkbox(&mut reduce_motion,relayhush_desktop::i18n::reduced_animations_label()).changed(){
                                self.prefs.lock().unwrap_or_else(|e|e.into_inner()).reduce_motion=reduce_motion;
                                self.appearance_dirty=true;
                                motion::set_reduced(ctx,reduce_motion);
                            }
                            ui.small(tr("Static loading indicators and no animated transitions.","Статичные индикаторы загрузки и без анимированных переходов."));
                            ui.add_space(12.0);
                            if let Some(account)=&self.account {self.avatars.settings(ui,&account.name,account.user_id);}
                            ui.add_space(12.0);
                            ui.heading(tr("Privacy & session", "Приватность и сессия"));
                            theme::muted(ui,tr("Messages are readable by your server. End-to-end encryption is not available.","Сообщения доступны серверу. Сквозного шифрования нет."));
                            ui.checkbox(&mut self.show_session,tr("Reveal session token","Показать токен сессии"));
                            if let Some(token)=&self.token {
                                if self.show_session {ui.label(token);}
                                if ui.add(icons::button(ui,Icon::Copy,tr("Copy private token","Скопировать личный токен"))).clicked(){
                                    ui.ctx().copy_text(token.clone());self.notice="Token copied; keep it private".into();
                                }
                            }
                            ui.separator();
                            if self.vault.available() && let Some(e)=&self.endpoint {if self.remembered_origin.as_deref()==Some(e.origin()) {if ui.add_enabled(!self.vault.busy(),egui::Button::new(tr("Forget saved login","Забыть сохранённый вход"))).clicked(){self.vault.forget(e.clone());}} else if ui.add_enabled(!self.vault.busy(),egui::Button::new(tr("Remember me on this computer","Запомнить вход на этом компьютере"))).clicked(){ self.save_current_login(); }}
                            if ui.add_enabled(!self.vault.busy(),egui::Button::new(RichText::new(tr("Sign out", "Выйти из аккаунта")).color(p.danger))).clicked(){self.reset();}
                        }
                        SettingsPage::Voice => {
                            ui.heading(tr("Voice & devices", "Голос и устройства"));
                            #[cfg(not(feature="voice"))]
                            theme::muted(ui,tr("This build supports text only; voice devices and calls are not included.","Сборка поддерживает только текст; голосовые устройства и звонки недоступны."));
                            #[cfg(feature="voice")]
                            {self.voice.settings(ui); self.peer.settings(ui);}
                            ui.separator();
                            ui.heading(tr("Shortcuts", "Горячие клавиши"));
                            ui.add_enabled_ui(cfg!(feature="voice"), |ui| key_settings::key_settings(ui,&self.prefs));
                        }
                        SettingsPage::Screen => {
                            ui.heading(tr("Share a window or screen", "Демонстрация окна или экрана"));
                            #[cfg(feature="voice")]
                            theme::muted(ui,tr("1. Select the source. 2. Start a local preview. 3. Explicitly share to your active call.","1. Выберите источник. 2. Запустите локальный предпросмотр. 3. Явно начните демонстрацию в активном звонке."));
                            #[cfg(not(feature="voice"))]
                            theme::muted(ui,tr("This text-only build can preview a source on Windows but cannot share it over a call.","Эта текстовая сборка позволяет посмотреть источник на Windows, но не может передавать его в звонок."));
                            self.platform.ui(ui);
                            #[cfg(feature="voice")]
                            {
                                if let Some(id)=self.call_space{
                                    ui.label(format!("{}: {} (#{id})",tr("Screen destination","Получатель трансляции"),self.call_label));
                                }
                                self.voice.share_controls(ui,&self.platform);
                            }
                            ui.separator();
                            ui.heading(tr("Game overlay", "Игровой оверлей"));
                            ui.add_enabled_ui(cfg!(feature="voice"), |ui| self.platform.hud_settings(ui,&self.prefs));
                        }
                        SettingsPage::Updates => {
                            ui.heading(tr("App updates", "Обновления приложения"));
                            self.update.ui(ui);
                            self.prefs.lock().unwrap_or_else(|e|e.into_inner()).check_updates_on_startup=self.update.startup_check();
                        }
                    });
                    });
                });
            });
        let (escape, focused) = ctx.input(|i| (i.key_pressed(egui::Key::Escape), i.focused));
        if layout::dismiss_settings(
            close_clicked,
            escape,
            binding,
            focused && self.dialog.is_none() && !self.friends_open,
        ) {
            open = false;
        }
        if layout::capture_cleanup_required(previous, self.settings_page, open) {
            self.hide_media_settings();
        }
        self.settings = open && self.account.is_some();
    }
}
impl eframe::App for App {
    fn save(&mut self, storage: &mut dyn eframe::Storage) {
        storage.set_string(
            session_store::KEY,
            self.remembered_origin.clone().unwrap_or_default(),
        );
        if let Ok(p) = self.prefs.lock() {
            eframe::set_value(storage, "relayhush-preferences-v1", &*p);
        }
        #[cfg(feature = "voice")]
        eframe::set_value(
            storage,
            participant_mix_ui::STORAGE_KEY,
            &self.participant_mixer,
        );
    }
    fn update(&mut self, ctx: &egui::Context, frame: &mut eframe::Frame) {
        if self.appearance_dirty {
            if let Some(storage) = frame.storage_mut() {
                self.save(storage);
                storage.flush();
            }
            self.appearance_dirty = false;
        }
        self.pulse(&crate::service_ui::ServiceUi::from(ctx));
        if self.account.is_none() {
            self.signin_ui(ctx);
            return;
        }
        #[cfg(feature = "voice")]
        let mix_scope = self.mix_scope();
        #[cfg(feature = "voice")]
        let participant_names = if self.call_space.is_some() || self.peer.active() {
            self.participant_names()
        } else {
            Default::default()
        };
        let p = Palette::from_dark(ctx.style().visuals.dark_mode);
        egui::TopBottomPanel::top("app-header")
            .show_separator_line(true)
            .frame(
                egui::Frame::new()
                    .fill(p.rail)
                    .inner_margin(egui::Margin::symmetric(16, 5)),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    if ui
                        .add(icons::subtle(
                            ui,
                            Icon::Navigation,
                            if self.navigation_open {
                                tr("Hide menu", "Скрыть меню")
                            } else {
                                tr("Show menu", "Показать меню")
                            },
                        ))
                        .clicked()
                    {
                        self.navigation_open = !self.navigation_open;
                    }
                    theme::mark(ui, 20.0);
                    ui.label(RichText::new("Relayhush").size(18.0).strong());
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if self.update.corner(ui) == Some(true) {
                            if self.settings && self.settings_page == SettingsPage::Screen {
                                self.hide_media_settings();
                            }
                            self.show_settings(SettingsPage::Updates);
                        }
                        if ui
                            .add(icons::button(
                                ui,
                                Icon::Settings,
                                tr("Settings", "Настройки"),
                            ))
                            .clicked()
                            && !self.settings
                        {
                            self.show_settings(SettingsPage::Account);
                        }
                        if self.control.busy()
                            && !matches!(
                                self.pending_request,
                                Some(
                                    Request::Messages(_)
                                        | Request::ChatSnapshot(_)
                                        | Request::PinnedMessages(_)
                                        | Request::Friends
                                        | Request::Spaces
                                        | Request::Channels(_)
                                        | Request::CallHeartbeat(..)
                                )
                            )
                        {
                            motion::indicator(ui, tr("Working…", "Выполняется…"));
                        }
                        if ui.available_width() > 200.0 {
                            theme::muted(ui, tr("Private workspace", "Приватное пространство"));
                        }
                    });
                });
            });
        egui::TopBottomPanel::bottom("call-dock")
            .show_separator_line(true)
            .frame(
                egui::Frame::new()
                    .fill(p.rail)
                    .inner_margin(egui::Margin::symmetric(16, 6)),
            )
            .show(ctx, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new(tr("Calls", "Звонки"))
                            .size(12.0)
                            .strong()
                            .color(p.muted),
                    );
                    #[cfg(not(feature = "voice"))]
                    theme::muted(
                        ui,
                        tr(
                            "Text-only build · voice and screen sharing unavailable",
                            "Текстовая сборка · звонки и трансляции недоступны",
                        ),
                    );
                    #[cfg(feature = "voice")]
                    {
                        if let Some(id) = self.call_space {
                            ui.separator();
                            ui.label(
                                RichText::new(format!(
                                    "{}: {} (#{id})",
                                    tr("Voice room", "Голосовая комната"),
                                    self.call_label
                                ))
                                .strong(),
                            );
                        }
                        self.voice.bar(ui);
                        if self.call_space.is_some()
                            && self.voice.state().0
                            && cfg!(target_os = "windows")
                            && ui
                                .add(icons::button(
                                    ui,
                                    Icon::Screen,
                                    tr("Screen & sharing", "Экран и демонстрация"),
                                ))
                                .clicked()
                        {
                            self.show_settings(SettingsPage::Screen);
                        }
                        if let Some(id) = self.peer.room() {
                            ui.separator();
                            ui.label(
                                RichText::new(format!(
                                    "{}: {} (#{id})",
                                    tr("Peer room", "P2P-комната"),
                                    self.peer_label
                                ))
                                .strong(),
                            );
                        }
                        self.peer.bar(
                            ui,
                            &mut self.avatars,
                            &self.participant_mixer,
                            mix_scope.as_ref(),
                            &participant_names,
                        );
                        if self.call_space.is_some() {
                            if ui
                                .add(icons::danger(
                                    ui,
                                    Icon::EndCall,
                                    tr("Leave call", "Завершить звонок"),
                                    p,
                                ))
                                .clicked()
                            {
                                self.end_call();
                            }
                        } else if !self.peer.active()
                            && let Some(id) = self.selected
                            && self.can_call(id)
                        {
                            if !self.info(id).is_some_and(Space::is_dm) {
                                self.group_call_button(ui, id);
                            } else if ui
                                .add_enabled(
                                    !self.control.busy(),
                                    icons::button(
                                        ui,
                                        Icon::Phone,
                                        tr("Private call", "Личный звонок"),
                                    ),
                                )
                                .on_hover_text(tr(
                                    "Use the private call relay configured by this server",
                                    "Через приватный ретранслятор, настроенный владельцем сервера",
                                ))
                                .clicked()
                                && let (Some(endpoint), Some(token), Some(account)) =
                                    (&self.endpoint, &self.token, &self.account)
                            {
                                self.peer_label = self.current_name(id);
                                let initial = self
                                    .info(id)
                                    .and_then(|room| room.peer_user_id)
                                    .and_then(|remote| {
                                        mix_scope.as_ref().map(|scope| {
                                            (
                                                remote,
                                                self.participant_mixer.get(scope, remote).into(),
                                            )
                                        })
                                    });
                                self.peer.start(
                                    &endpoint.url(""),
                                    token.clone(),
                                    account.user_id,
                                    id,
                                    initial,
                                );
                            }
                        } else if !self.peer.active() && self.call_space.is_none() {
                            theme::muted(
                                ui,
                                tr(
                                    "Select a voice channel or private chat",
                                    "Выберите голосовой канал или личный чат",
                                ),
                            );
                        }
                    }
                });
                #[cfg(feature = "voice")]
                self.voice.participants_bar(
                    ui,
                    &mut self.avatars,
                    &self.participant_mixer,
                    mix_scope.as_ref(),
                    &participant_names,
                );
                if !self.notice.is_empty() {
                    ui.add_space(3.0);
                    ui.label(
                        RichText::new(localized_notice(&self.notice))
                            .color(p.muted)
                            .size(12.0),
                    );
                }
            });
        let nav_width = layout::sidebar_width(ctx.screen_rect().width(), self.navigation_open);
        if self.navigation_open {
            egui::SidePanel::left("workspace-navigation")
                .resizable(false)
                .exact_width(nav_width)
                .show_separator_line(true)
                .frame(
                    egui::Frame::new()
                        .fill(p.panel)
                        .inner_margin(egui::Margin::symmetric(12, 8)),
                )
                .show(ctx, |ui| {
                    let mut selected = None;
                    let current = self.parent_space.or(self.selected);
                    let contact_label = if self.friends.incoming.is_empty() {
                        tr("Contacts", "Контакты").to_owned()
                    } else {
                        format!(
                            "{} ({})",
                            tr("Contacts", "Контакты"),
                            self.friends.incoming.len()
                        )
                    };
                    if icons::nav_row(ui, Icon::Contacts, &contact_label, self.friends_open, p)
                        .clicked()
                    {
                        self.open_contacts();
                    }
                    ui.add_space(4.0);
                    ui.horizontal_wrapped(|ui| {
                        if ui
                            .add(icons::button(ui, Icon::Plus, tr("New", "Создать")))
                            .clicked()
                        {
                            self.dialog = Some(SpaceDialog::Create);
                        }
                        if ui
                            .add(icons::button(ui, Icon::Join, tr("Join", "Войти")))
                            .on_hover_text(tr("Join by invitation", "Войти по приглашению"))
                            .clicked()
                        {
                            self.dialog = Some(SpaceDialog::Join);
                        }
                    });
                    ui.separator();
                    let height = (ui.available_height() - 64.0).max(48.0);
                    egui::ScrollArea::vertical()
                        .id_salt("workspace-nav-scroll")
                        .auto_shrink([false, false])
                        .max_height(height)
                        .show(ui, |ui| {
                            ui.spacing_mut().item_spacing.y = 4.0;
                            ui.spacing_mut().interact_size.y = 34.0;
                            ui.horizontal(|ui| {
                                theme::caption(ui, tr("Groups", "Группы"));
                                ui.with_layout(
                                    egui::Layout::right_to_left(egui::Align::Center),
                                    |ui| {
                                        if ui
                                            .add_enabled(
                                                !self.control.busy(),
                                                icons::subtle(
                                                    ui,
                                                    Icon::Refresh,
                                                    tr("Refresh", "Обновить"),
                                                ),
                                            )
                                            .on_hover_text(tr("Refresh groups", "Обновить группы"))
                                            .clicked()
                                        {
                                            self.start(Request::Spaces);
                                        }
                                    },
                                );
                            });
                            for group in self.spaces.iter().filter(|s| !s.is_dm()) {
                                if icons::nav_row(
                                    ui,
                                    Icon::Group,
                                    &group.name,
                                    current == Some(group.id),
                                    p,
                                )
                                .clicked()
                                {
                                    selected = Some(group.id);
                                }
                            }
                            if self.spaces.iter().all(Space::is_dm) {
                                theme::muted(
                                    ui,
                                    tr(
                                        "No groups yet. Create one or join with a code.",
                                        "Пока нет групп. Создайте группу или войдите по коду.",
                                    ),
                                );
                            }
                            if let Some(id) = self.parent_space {
                                ui.add_space(8.0);
                                ui.separator();
                                ui.menu_button(
                                    tr("Group actions", "Действия группы"),
                                    |ui| {
                                        if ui
                                            .add_enabled(
                                                !self.control.busy(),
                                                icons::button(
                                                    ui,
                                                    Icon::Invite,
                                                    tr("Invite", "Пригласить"),
                                                ),
                                            )
                                            .clicked()
                                        {
                                            self.start(Request::Invite(id));
                                            ui.close_menu();
                                        }
                                        if ui
                                            .add_enabled(
                                                !self.control.busy(),
                                                icons::button(
                                                    ui,
                                                    Icon::Refresh,
                                                    tr("Refresh channels", "Обновить каналы"),
                                                ),
                                            )
                                            .clicked()
                                        {
                                            self.start(Request::Channels(id));
                                            ui.close_menu();
                                        }
                                        if ui
                                            .add(icons::button(
                                                ui,
                                                Icon::Plus,
                                                tr("Create channel", "Создать канал"),
                                            ))
                                            .on_hover_text(tr("Owner only", "Только владелец"))
                                            .clicked()
                                        {
                                            self.dialog = Some(SpaceDialog::Channel(id));
                                            ui.close_menu();
                                        }
                                    },
                                );
                                ui.add_space(4.0);
                                theme::caption(ui, tr("Text channels", "Текстовые каналы"));
                                if icons::nav_row(
                                    ui,
                                    Icon::Message,
                                    tr("Group chat", "Чат группы"),
                                    self.selected == Some(id),
                                    p,
                                )
                                .clicked()
                                {
                                    selected = Some(id);
                                }
                                for channel in self.channels.iter().filter(|c| !c.is_voice()) {
                                    if icons::nav_row(
                                        ui,
                                        Icon::Message,
                                        &channel.name,
                                        self.selected == Some(channel.id),
                                        p,
                                    )
                                    .clicked()
                                    {
                                        selected = Some(channel.id);
                                    }
                                }
                                ui.add_space(4.0);
                                theme::caption(ui, tr("Voice channels", "Голосовые каналы"));
                                for channel in self.channels.iter().filter(|c| c.is_voice()) {
                                    let mut label = channel.name.clone();
                                    #[cfg(feature = "voice")]
                                    if self.call_space == Some(channel.id)
                                        || self.peer.room() == Some(channel.id)
                                    {
                                        label = format!("{}  ·  {}", label, tr("Call", "Звонок"));
                                    }
                                    #[cfg(not(feature = "voice"))]
                                    {
                                        let _ = &mut label;
                                    }
                                    if icons::nav_row(
                                        ui,
                                        Icon::Voice,
                                        &label,
                                        self.selected == Some(channel.id),
                                        p,
                                    )
                                    .clicked()
                                    {
                                        selected = Some(channel.id);
                                    }
                                }
                                if self.channels.iter().all(|c| !c.is_voice()) {
                                    theme::muted(
                                        ui,
                                        tr("No voice channels", "Нет голосовых каналов"),
                                    );
                                }
                            }
                            ui.add_space(8.0);
                            ui.separator();
                            theme::caption(ui, tr("Direct messages", "Личные чаты"));
                            for dm in self.spaces.iter().filter(|s| s.is_dm()) {
                                if icons::nav_row(
                                    ui,
                                    Icon::Message,
                                    &dm.name,
                                    self.selected == Some(dm.id),
                                    p,
                                )
                                .clicked()
                                {
                                    selected = Some(dm.id);
                                }
                            }
                            if self.spaces.iter().all(|s| !s.is_dm()) {
                                theme::muted(
                                    ui,
                                    tr("Start a DM in Contacts.", "Личные чаты — в контактах."),
                                );
                            }
                        });
                    if let Some(id) = selected {
                        self.select(id);
                    }
                    ui.separator();
                    if let Some(a) = &self.account {
                        ui.horizontal(|ui| {
                            self.avatars.show(ui, &a.name, a.user_id, 36.0);
                            ui.vertical(|ui| {
                                ui.add(
                                    egui::Label::new(RichText::new(&a.name).strong()).truncate(),
                                )
                                .on_hover_text(&a.name);
                                theme::muted(
                                    ui,
                                    &format!("{} #{}", tr("Account", "Аккаунт"), a.user_id),
                                );
                            });
                        });
                    }
                });
        }
        let gutter = layout::content_gutter(ctx.screen_rect().width());
        egui::CentralPanel::default()
        .frame(egui::Frame::new().fill(p.bg).inner_margin(egui::Margin::symmetric(gutter,12)))
        .show(ctx,|ui| {
            let Some(id)=self.selected else {
                // A quiet start workspace, not a marketing hero/card stack.
                ui.add_space(24.0);
                ui.horizontal_top(|ui|{
                    theme::mark(ui,36.0);
                    ui.vertical(|ui|{
                        ui.label(RichText::new(tr("Make yourself at home","Добро пожаловать")).size(26.0).strong());
                        theme::muted(ui,tr("Choose a group or a private chat from the menu, or start something new.","Выберите группу или личный чат в меню либо создайте новый."));
                    });
                });
                ui.add_space(16.0);
                ui.horizontal_wrapped(|ui|{
                    if ui.add(icons::primary(ui,Icon::Contacts,tr("Open contacts","Открыть контакты"),p).min_size(Vec2::new(150.0,36.0))).clicked(){self.open_contacts();}
                    if ui.add(icons::button(ui,Icon::Plus,tr("Create a group","Создать группу"))).clicked(){self.dialog=Some(SpaceDialog::Create);}
                    if ui.add(icons::subtle(ui,Icon::Join,tr("Join with invitation","Войти по приглашению"))).clicked(){self.dialog=Some(SpaceDialog::Join);}
                });
                return;
            };
            let title=self.current_name(id);
            let invite_allowed=self.info(id).is_some_and(Space::can_invite);
            let messaging=self.can_message(id);
            let kind=if self.info(id).is_some_and(Space::is_dm){
                tr("Private conversation","Личный разговор")
            }else if messaging{tr("Text channel","Текстовый канал")}
            else{tr("Voice channel","Голосовой канал")};
            ui.horizontal(|ui| {
                ui.allocate_ui_with_layout(
                    Vec2::new((ui.available_width()-if invite_allowed{152.0}else{0.0}).max(100.0),0.0),
                    egui::Layout::top_down(egui::Align::Min),|ui|{
                        ui.horizontal_wrapped(|ui|{
                            if let Some(parent)=self.parent_space.filter(|parent|*parent!=id){
                                let group=self.current_name(parent);
                                ui.add(egui::Label::new(RichText::new(group).size(13.0).color(p.muted)).truncate());
                                theme::muted(ui,"/");
                            }
                            ui.add(egui::Label::new(RichText::new(&title).size(21.0).strong()).truncate()).on_hover_text(&title);
                            theme::muted(ui,kind);
                        });
                    });
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center),|ui|{
                    if invite_allowed&&ui.add_enabled(!self.control.busy(),icons::button(ui,Icon::Invite,tr("Invite","Пригласить"))).clicked(){self.start(Request::Invite(id));}
                });
            });
            if let Some(invite)=self.current_invitation() {let destination=&invite.label;let link=&invite.link;egui::Frame::new().fill(p.selected).corner_radius(4).inner_margin(8).show(ui,|ui|{ui.horizontal_wrapped(|ui|{ui.label(format!("{}: {destination}",tr("Private invitation ready for","Приватное приглашение готово для")));if ui.add(icons::button(ui,Icon::Copy,tr("Copy invitation link","Скопировать приглашение"))).on_hover_text(tr("One use; valid for 24 hours. Send privately.","Действует 24 часа, на один вход. Отправьте лично.")).clicked(){ui.ctx().copy_text(link.to_link());}
              if ui.small_button(tr("Code only","Только код")).clicked() && let Ok(code)=link.code_on(link.endpoint()){ui.ctx().copy_text(code);}});});}
            ui.separator();
            if !messaging {
                ui.add_space(18.0);
                ui.vertical(|ui|{
                    ui.label(RichText::new(tr("Voice room","Голосовая комната")).size(20.0).strong());
                    #[cfg(feature="voice")] {
                        if self.call_space == Some(id) {
                            theme::muted(ui,if self.voice.state().0 {
                                tr("You joined this room. Microphone and screen sharing controls are in the call bar.", "Вы в этой комнате. Микрофон и показ экрана находятся на панели звонка.")
                            } else { tr("Connecting to this room…", "Подключение к комнате…") });
                        } else if self.call_space.is_none() && !self.peer.active() {
                            theme::muted(ui,tr("Join with your microphone muted. You can turn it on when you're ready.", "Вы войдёте с выключенным микрофоном и сможете включить его, когда будете готовы."));
                            ui.add_space(8.0);
                            self.group_call_button(ui,id);
                        } else {
                            theme::muted(ui,tr("Another call is active. Leave it before joining this room.", "У вас уже идёт звонок. Завершите его, чтобы войти в эту комнату."));
                        }
                    }
                    #[cfg(not(feature="voice"))]
                    theme::muted(ui,tr("Voice calls are unavailable in this text-only build.","Голосовые звонки недоступны в текстовой сборке."));
                });
                return;
            }
            let inline=layout::inline_composer(ui.available_width());
            let row_height=ui.text_style_height(&egui::TextStyle::Body);
            let editor_height=layout::composer_editor_height(row_height);
            let compose_height=layout::composer_reserve(inline,row_height,ui.spacing().item_spacing.y);
            let remaining=(ui.available_height()-compose_height).max(16.0);
            egui::ScrollArea::vertical().id_salt(("messages",id))
                .stick_to_bottom(true).auto_shrink([false,false]).max_height(remaining)
                .show(ui,|ui|{
                    ui.set_width(ui.available_width());
                    ui.add_space(8.0);
                    if let Some(label) = self.messages_error_label(id) {
                        ui.colored_label(p.danger, label);
                    }
                    if self.messages.is_empty() && (self.messages_error(id).is_none()
                        || self.messages_loaded_for == Some(id)){
                        ui.add_space(16.0);
                        ui.vertical(|ui|{
                            if self.can_message(id) && self.messages_loading(id) {
                                motion::skeleton(ui,tr("Loading conversation…","Загрузка переписки…"),3);
                            }else{
                                ui.label(RichText::new(tr("The beginning of a conversation","Начало разговора")).size(19.0).strong());
                                theme::muted(ui,tr("Write the first message below.","Напишите первое сообщение внизу."));
                            }
                        });
                    }
                    for m in &self.messages {
                        ui.horizontal_top(|ui| {
                            self.avatars.show(ui,&m.name,m.user_id,36.0);
                            ui.vertical(|ui|{
                                ui.set_max_width(layout::message_measure(ui.available_width()));
                                ui.horizontal_wrapped(|ui|{
                                    ui.label(RichText::new(&m.name).strong().color(p.text));
                                    ui.label(RichText::new(chat_time::label(m.created_at)).size(12.0).color(p.muted));
                                    if ui.small_button(tr("Copy text", "Копировать текст")).clicked() {
                                        ui.ctx().copy_text(m.text.clone());
                                    }
                                });
                                ui.add(egui::Label::new(RichText::new(&m.text).size(15.0).color(p.text)).wrap());
                            });
                        });
                        ui.add_space(8.0);
                    }
                });
            ui.separator();
            let editor_id=egui::Id::new(("composer-field",id));
            let focused=ui.memory(|m|m.has_focus(editor_id));
            egui::Frame::new().fill(p.panel)
                .stroke(egui::Stroke::new(if focused{1.8_f32}else{1.0_f32},if focused{p.accent}else{p.border}))
                .corner_radius(4).inner_margin(egui::Margin::symmetric(8,6)).show(ui,|ui|{
                    let mut send_key=false;
                    if focused {ui.input_mut(|input|input.events.retain(|event|{
                        if let egui::Event::Key{key:egui::Key::Enter,pressed:true,modifiers,..}=event
                            && theme::composer_action(true,modifiers.shift,modifiers.ctrl||modifiers.command,modifiers.alt)==theme::ComposerAction::Send {send_key=true;return false;}
                        true
                    }));}
                    let sending=matches!(self.pending_request,Some(Request::Send(..)))&&self.control.busy();
                    let editor=|ui:&mut egui::Ui,draft:&mut String,width:f32|{
                        ui.add_enabled(!sending,egui::TextEdit::multiline(draft).id(editor_id)
                            .hint_text(tr("Write a message…","Напишите сообщение…"))
                            .desired_rows(2).desired_width(width).margin(egui::Margin::symmetric(6,4))
                            .frame(false).return_key(egui::KeyboardShortcut::new(egui::Modifiers::SHIFT,egui::Key::Enter)));
                    };
                    let clicked=if inline {
                        ui.horizontal_top(|ui|{
                            let width=(ui.available_width()-142.0).max(100.0);
                            ui.allocate_ui_with_layout(Vec2::new(width,editor_height),egui::Layout::top_down(egui::Align::Min),|ui|{
                                egui::ScrollArea::vertical().id_salt(("composer-scroll",id)).max_height(editor_height).auto_shrink([false,true]).show(ui,|ui| {
                                    editor(ui,&mut self.draft,(width-12.0).max(80.0));
                                });
                            });
                            ui.add_enabled(theme::sendable(&self.draft,self.control.busy()),
                                icons::primary(ui,Icon::Send,tr("Send","Отправить"),p)
                                .min_size(Vec2::new(124.0,36.0))).clicked()
                        }).inner
                    }else{
                        egui::ScrollArea::vertical().id_salt(("composer-scroll",id)).max_height(editor_height).auto_shrink([false,true]).show(ui,|ui|{
                            editor(ui,&mut self.draft,f32::INFINITY);
                        });
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center),|ui|{
                            ui.add_enabled(theme::sendable(&self.draft,self.control.busy()),
                                icons::primary(ui,Icon::Send,tr("Send","Отправить"),p)
                                .min_size(Vec2::new(100.0,34.0))).clicked()
                        }).inner
                    };
                    if self.draft.len()>4000{
                        ui.colored_label(p.danger,tr("Message exceeds 4000 bytes","Сообщение превышает 4000 байт"));
                    }else if ui.available_width()>250.0{
                        theme::muted(ui,tr("Enter to send · Shift + Enter for a new line","Enter — отправить · Shift + Enter — новая строка"));
                    }
                    if send_key&&theme::blocked_by_request(&self.draft,self.control.busy()){
                        self.notice="Wait for active network request".into();
                    }
                    if clicked||(theme::sendable(&self.draft,self.control.busy())&&send_key){
                        self.start(Request::Send(id,self.draft.clone()));
                    }
                });
        });
        if self.dialog.is_some() {
            self.dialog_ui(ctx);
        }
        if self.settings {
            self.settings_ui(ctx);
        }
        if !self.settings || self.settings_page != SettingsPage::Voice {
            key_settings::cancel_capture(ctx, &self.prefs);
        }
        if self.friends_open {
            self.friends_ui(ctx);
        }
    }
}
fn main() -> eframe::Result<()> {
    #[cfg(feature = "voice")]
    {
        panic_receipt::install_from_env();
        diagnostics::voice::init_tls();
    }
    #[cfg(feature = "isolated-media-evidence")]
    {
        let args: Vec<_> = std::env::args().skip(1).collect();
        if args
            .first()
            .is_some_and(|arg| arg == "--isolated-media-evidence")
        {
            match isolated_media_evidence::run(&args[1..]) {
                Ok(()) => return Ok(()),
                Err(stage) => {
                    eprintln!("EXACT_DESKTOP_ISOLATED_MEDIA_BLOCKED {stage}");
                    std::process::exit(1);
                }
            }
        }
    }

    if std::env::args()
        .skip(1)
        .any(|arg| arg == "--self-check" || arg == "--version")
    {
        println!(
            "Relayhush {} | native voice compiled: {} | OS: {} | no devices accessed",
            env!("CARGO_PKG_VERSION"),
            cfg!(feature = "voice"),
            std::env::consts::OS
        );
        println!("GPUI workbench compiled: {}", cfg!(feature = "gpui-shell"));
        #[cfg(feature = "synthetic-sender-stats")]
        if relayhush_media::synthetic_sender_stats_supported() {
            println!("GPUI_PRIVATE_SYNTHETIC_SENDER_STATS_COMPILED: true");
        }
        #[cfg(feature = "gpui-shell")]
        if gpui_shell::PERSONAL_PORTABLE {
            println!("Personal portable profile: true");
        }
        println!(
            "Windows GPUI D3D11 renderer selected: {}",
            cfg!(all(windows, feature = "gpui-shell"))
        );
        #[cfg(feature = "voice")]
        let track_gain = relayhush_media::participant_gain_supported();
        #[cfg(not(feature = "voice"))]
        let track_gain = false;
        println!("Subscriber-local voice/stream gain compiled: {track_gain}");
        println!("Headset-only native policy compiled: {track_gain}");
        println!("Headset fixed input gain policy compiled: {track_gain}");
        println!(
            "Windows native DX12 renderer compiled: {}",
            cfg!(all(
                target_os = "windows",
                feature = "windows-native-renderer",
                not(feature = "gpui-shell")
            ))
        );
        #[cfg(feature = "isolated-media-evidence")]
        println!("isolated media evidence compiled: true");
        #[cfg(all(
            feature = "portable-provenance",
            not(feature = "voice"),
            target_os = "windows",
            target_arch = "x86_64"
        ))]
        println!("Portable publisher verification compiled: true (explicit opt-in only)");
        #[cfg(feature = "voice")]
        if relayhush_media::VP8_ONLY_SCREEN {
            println!(
                "Screen policy: software VP8 <=720p30 requested; not proof of an FFmpeg-free SDK."
            );
        }
        return Ok(());
    }
    #[cfg(all(windows, feature = "stable-client"))]
    if !portable_terms::allow_startup() {
        return Ok(());
    }
    #[cfg(feature = "gpui-shell")]
    {
        gpui_shell::run();
        Ok(())
    }
    #[cfg(not(feature = "gpui-shell"))]
    {
        run_legacy()
    }
}

#[cfg(not(feature = "gpui-shell"))]
fn run_legacy() -> eframe::Result<()> {
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_inner_size([1180., 760.])
            .with_min_inner_size([760., 520.])
            .with_title("Relayhush"),
        vsync: true,
        renderer: eframe::Renderer::Glow,
        ..Default::default()
    };
    #[cfg(all(windows, feature = "windows-native-renderer"))]
    let options = {
        let mut options = options;
        windows_renderer::configure(&mut options);
        options
    };
    eframe::run_native(
        "Relayhush",
        options,
        Box::new(|cc| {
            #[cfg(all(windows, feature = "windows-native-renderer"))]
            if let Some(state) = &cc.wgpu_render_state {
                eprintln!(
                    "RELAYHUSH_RENDERER_DX12 {:?}",
                    state.adapter.get_info().device_type
                );
            }
            Ok(Box::new(App::new(cc)))
        }),
    )
}

#[cfg(test)]
mod main_ui_tests {
    // Use the ordinary renderer-neutral session constructor even on Windows, where
    // the historical egui test-only entry point intentionally does not exist.
    fn app_for_signin_test() -> App {
        #[cfg(feature = "gpui-shell")]
        let (ui, _wake) = crate::service_ui::ServiceUi::native();
        #[cfg(not(feature = "gpui-shell"))]
        let ui = crate::service_ui::ServiceUi::from(&egui::Context::default());
        App::from_services(&ui, None)
    }

    #[cfg(feature = "gpui-shell")]
    #[test]
    fn pin_state_requires_current_authorized_id_and_only_explicit_jump() {
        let mut app = app_for_signin_test();
        let room = 9;
        app.account = Some(Account {
            user_id: 1,
            name: "Owner".into(),
            token: None,
        });
        app.spaces.push(Space {
            id: room,
            name: "Fixture".into(),
            kind: "text".into(),
            peer_user_id: None,
            can_manage: true,
        });
        app.selected = Some(room);
        let message = |id, pinned| Message {
            id,
            user_id: 1,
            name: "Fixture".into(),
            text: format!("message {id}"),
            created_at: id,
            reactions: vec![],
            pinned,
            image: None,
        };
        app.receive_messages(room, vec![message(5, true), message(6, false)]);
        let current = PinSummary::from_message(&app.messages[0]);
        let older = PinSummary::from_message(&message(2, true));
        app.reconcile_pins(vec![]);
        assert!(!app.pin_list_available());
        app.reconcile_pins(vec![current.clone()]);
        assert!(!app.pin_list_available());
        app.toggle_pins(room);
        assert!(!app.pinned_open);
        app.reconcile_pins(vec![]);
        app.jump_to_pin(room, 5);
        assert!(app.pin_jump.is_none());
        app.reconcile_pins(vec![older.clone(), current.clone()]);
        assert!(app.pin_list_available());
        assert!(app.pin_jump.is_none()); // normal refresh never jumps
        app.jump_to_pin(room + 1, 5);
        assert!(app.pin_jump.is_none());
        app.jump_to_pin(room, 5);
        assert_eq!(app.pin_jump.take(), Some(5));
        app.reconcile_pins(vec![current.clone(), older.clone()]);
        assert!(app.pin_jump.is_none());
        app.accept_pinned_context(
            room + 1,
            2,
            PinnedContext {
                anchor_id: 2,
                messages: vec![message(2, true)],
            },
        );
        assert!(app.pin_context.is_none());
        app.accept_pinned_context(
            room,
            2,
            PinnedContext {
                anchor_id: 2,
                messages: vec![message(2, false)],
            },
        );
        assert!(app.pin_context.is_none());
        app.accept_pinned_context(
            room,
            2,
            PinnedContext {
                anchor_id: 2,
                messages: vec![message(2, true), message(3, false)],
            },
        );
        assert_eq!(app.pin_jump.take(), Some(2));
        assert_eq!(app.visible_messages()[0].id, 2);
        app.receive_messages(room, vec![message(7, false)]);
        assert!(
            app.local_sent.is_none(),
            "same/account history poll is not a local send receipt"
        );
        app.reconcile_pins(vec![older.clone()]);
        assert_eq!(app.visible_messages()[0].id, 2);
        assert!(app.pin_jump.is_none());
        app.reconcile_pins(vec![]);
        assert!(app.pin_context.is_none() && app.pin_jump.is_none());
        assert_eq!(app.visible_messages()[0].id, 7);
        app.accept_pinned_context(
            room,
            2,
            PinnedContext {
                anchor_id: 2,
                messages: vec![message(2, true)],
            },
        );
        assert!(app.pin_context.is_none()); // late callback cannot resurrect removed anchor
        app.clear_messages();
        assert!(app.pin_summaries.is_empty() && app.pin_context.is_none());
    }

    #[test]
    fn remember_login_is_selected_by_default_for_a_new_sign_in() {
        let mut app = app_for_signin_test();
        assert!(app.remember_after_login);
        app.remember_after_login = false;
        app.reset_local(false);
        assert!(
            app.remember_after_login,
            "a new signed-out form starts with the default"
        );
    }

    #[test]
    fn invalid_display_name_does_not_start_registration() {
        let mut app = app_for_signin_test();
        app.endpoint_input = "http://127.0.0.1:9".into();
        app.name = "я".repeat(33);
        app.login(true);
        assert!(!app.control.busy());
        assert!(app.endpoint.is_none());
        assert!(!app.notice.is_empty());
    }

    #[test]
    fn outbound_invite_belongs_to_this_owner_group_and_actual_server() {
        let ep = crate::Endpoint::parse("https://one.invalid").unwrap();
        let other = crate::Endpoint::parse("https://two.invalid").unwrap();
        let item = crate::PreparedGroupInvite {
            group_id: 7,
            label: "Rook team".into(),
            link: crate::Invitation::from_code(&ep, &"a".repeat(43)).unwrap(),
            #[cfg(feature = "gpui-shell")]
            clipboard_submitted: false,
        };
        let mut group = crate::Space {
            id: 7,
            name: "Rook team".into(),
            kind: "space".into(),
            can_manage: true,
            peer_user_id: None,
        };
        assert!(item.matches(Some(&group), Some(&ep)));
        assert!(!item.matches(Some(&group), Some(&other)));
        assert!(!item.matches(None, Some(&ep)));
        assert!(!item.matches(Some(&group), None));
        group.id = 8;
        assert!(!item.matches(Some(&group), Some(&ep)));
        group.id = 7;
        group.can_manage = false;
        assert!(!item.matches(Some(&group), Some(&ep)));
        group.can_manage = true;
        group.kind = "dm".into();
        assert!(!item.matches(Some(&group), Some(&ep)));
    }
    #[test]
    #[cfg(feature = "gpui-shell")]
    fn copied_invitation_feedback_never_leaves_the_authorized_conversation() {
        use crate::gpui_shell::invite_copy::Receipt;
        let mut app = app_for_signin_test();
        let endpoint = Endpoint::parse("https://one.invalid").unwrap();
        app.endpoint = Some(endpoint.clone());
        app.account = Some(Account {
            user_id: 11,
            name: "Fixture".into(),
            token: None,
        });
        app.spaces = vec![Space {
            id: 7,
            name: "Owned".into(),
            kind: "space".into(),
            can_manage: true,
            peer_user_id: None,
        }];
        app.parent_space = Some(7);
        let prepared = || PreparedGroupInvite {
            group_id: 7,
            label: "Owned".into(),
            link: Invitation::from_code(&endpoint, &"a".repeat(43)).unwrap(),
            clipboard_submitted: false,
        };
        app.invite = Some(prepared());
        app.notice = "Other important error".into();
        app.copy_current_invitation(false, |_| panic!("settings must not copy"));
        assert_eq!(app.invite_copy_feedback(true), None);
        app.copy_current_invitation(true, |_| Some(false));
        assert_eq!(app.invite_copy_feedback(true), Some(Receipt::Refused));
        assert!(app.current_invitation().is_some());
        assert_eq!(app.invite_copy_feedback(false), None);
        app.copy_current_invitation(true, |_| None);
        assert_eq!(app.invite_copy_feedback(true), Some(Receipt::Unconfirmed));
        assert!(app.current_invitation().unwrap().clipboard_submitted);
        assert_eq!(app.invite_copy_feedback(false), None);
        app.parent_space = Some(8);
        assert_eq!(app.invite_copy_feedback(true), None);
        app.parent_space = Some(7);
        app.endpoint = Some(Endpoint::parse("https://other.invalid").unwrap());
        assert_eq!(app.invite_copy_feedback(true), None);
        app.endpoint = Some(endpoint.clone());
        app.spaces[0].can_manage = false;
        assert_eq!(app.invite_copy_feedback(true), None);
        app.spaces[0].can_manage = true;
        app.copy_current_invitation(true, |_| Some(true));
        assert_eq!(app.invite_copy_feedback(true), Some(Receipt::Confirmed));
        assert!(app.current_invitation().is_none());
        assert_eq!(app.invite_copy_feedback(false), None);
        assert_eq!(app.notice, "Other important error");
        app.account.as_mut().unwrap().user_id = 12;
        assert_eq!(app.invite_copy_feedback(true), None);
        app.account.as_mut().unwrap().user_id = 11;
        app.clear_outbound_invite();
        app.invite = Some(prepared());
        assert_eq!(app.invite_copy_feedback(true), None);
        app.copy_current_invitation(true, |_| None);
        app.reset_local(false);
        assert_eq!(app.invite_copy_feedback(true), None);
        assert!(app.current_invitation().is_none());
    }
    use super::*;

    #[test]
    #[cfg(target_os = "linux")]
    fn real_control_response_resets_only_the_current_session_not_an_unrelated_rooms_denial() {
        // Use the ordinary app, Worker/HTTP results and actual first-party server.
        // On this platform there is no OS credential store. No audio devices,
        // GUI host resources, or external updater endpoints are opened in this test.
        let (ready, listener) = std::sync::mpsc::channel();
        let (stop, done) = tokio::sync::oneshot::channel();
        let host = std::thread::spawn(move || {
            tokio::runtime::Builder::new_current_thread()
                .enable_all()
                .build()
                .unwrap()
                .block_on(async {
                    let socket = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
                    ready.send(socket.local_addr().unwrap()).unwrap();
                    axum::serve(
                        socket,
                        relayhush_server::app(relayhush_server::Settings::memory()).unwrap(),
                    )
                    .with_graceful_shutdown(async {
                        let _ = done.await;
                    })
                    .await
                    .unwrap();
                });
        });
        let mut app = App::new(&eframe::CreationContext::_new_kittest(
            egui::Context::default(),
        ));
        app.endpoint = Some(
            Endpoint::parse(&format!(
                "http://{}",
                listener.recv_timeout(Duration::from_secs(3)).unwrap()
            ))
            .unwrap(),
        );
        fn complete(app: &mut App) {
            let deadline = Instant::now() + Duration::from_secs(3);
            while app.control.busy() && Instant::now() < deadline {
                app.results();
                std::thread::sleep(Duration::from_millis(4));
            }
            assert!(!app.control.busy());
        }
        app.start(Request::Register("Fixture".into()));
        complete(&mut app);
        assert!(app.account.is_some() && app.token.is_some());
        #[cfg(feature = "voice")]
        {
            app.call_space = Some(4);
            app.call_lease = Some("own-fixture-lease".into());
        }
        app.start(Request::CallMembers(741));
        complete(&mut app);
        assert!(app.account.is_some() && app.token.is_some());
        #[cfg(feature = "voice")]
        assert_eq!(app.call_space, Some(4));
        // An expired/rotated token must not restore an apparently live call or
        // leave messages/drafts on-screen while waiting for the heartbeat.
        app.token = Some("A".repeat(43));
        app.draft = "private fixture draft".into();
        app.friends.friends.push(relayhush_desktop::Friend {
            user_id: 71,
            name: "Fixture contact".into(),
            online: Some(true),
        });
        app.selected = Some(4);
        app.start(Request::CallMembers(4));
        complete(&mut app);
        assert!(app.account.is_none() && app.token.is_none());
        assert!(app.draft.is_empty() && app.friends.friends.is_empty() && app.selected.is_none());
        assert!(app.pending_request.is_none());
        #[cfg(feature = "voice")]
        assert!(
            app.call_space.is_none() && app.call_lease.is_none() && app.call_members.is_empty()
        );
        assert_eq!(app.notice, "Your sign-in expired. Sign in again.");
        stop.send(()).unwrap();
        host.join().unwrap();
    }
    #[cfg(feature = "gpui-shell")]
    #[test]
    fn empty_history_remains_initialized_until_room_changes() {
        let (ui, _events) = crate::service_ui::ServiceUi::native();
        let mut app = App::from_services(&ui, None);
        app.selected = Some(3);
        assert!(app.messages_loading(3));
        app.receive_messages(3, vec![]);
        assert!(!app.messages_loading(3));
        app.receive_messages(3, vec![]);
        assert!(!app.messages_loading(3));
        app.select(4);
        assert!(app.messages_loading(4));
        app.receive_messages(3, vec![]);
        assert!(app.messages_loading(4));
    }
    #[cfg(feature = "gpui-shell")]
    #[test]
    fn copy_uses_only_exact_visible_message_text() {
        let (ui, _events) = crate::service_ui::ServiceUi::native();
        let mut app = App::from_services(&ui, None);
        app.selected = Some(3);
        app.receive_messages(
            3,
            vec![Message {
                id: 8,
                user_id: 42,
                name: "Fixture author".into(),
                text: "строка 1\nстрока 2".into(),
                created_at: 4,
                reactions: vec![],
                pinned: false,
                image: None,
            }],
        );
        assert_eq!(app.message_text(3, 8), Some("строка 1\nстрока 2"));
        assert!(app.message_text(9, 8).is_none());
        assert!(app.message_text(3, 99).is_none());
        app.select(4);
        assert!(app.message_text(3, 8).is_none());
    }
    #[cfg(feature = "gpui-shell")]
    #[test]
    fn reselecting_previously_denied_room_cancels_the_old_controller_ticket() {
        let (ui, _events) = crate::service_ui::ServiceUi::native();
        let mut app = App::from_services(&ui, None);
        app.select(3);
        // Membership denial can deselect the visible room while the controller
        // still remembers its previous selected ID.
        app.selected = None;
        let request = Request::Messages(9);
        let ticket = app.control.begin(request.clone()).unwrap();
        app.pending_request = Some(request);
        app.select(3);
        assert!(app.pending_request.is_none() && !app.control.accept(ticket));
    }
    #[cfg(feature = "gpui-shell")]
    #[test]
    fn leaving_conversation_drops_image_view_and_invalidates_late_fetch_and_draft() {
        use relayhush_desktop::chat_attachment::{ImagePixels, PreparedImage};
        let (ui, _events) = crate::service_ui::ServiceUi::native();
        let mut app = App::from_services(&ui, None);
        app.selected = Some(3);
        let prepare = app.image_ui.begin();
        app.image_ui.finish(
            prepare,
            Ok(Some(PreparedImage {
                png: std::sync::Arc::new(vec![1]),
                preview: ImagePixels {
                    width: 1,
                    height: 1,
                    rgba: vec![0, 0, 0, 255],
                },
            })),
        );
        app.image_ui.open(
            3,
            8,
            false,
            ImagePixels {
                width: 1,
                height: 1,
                rgba: vec![255, 0, 0, 255],
            },
        );
        let request = Request::FetchImage(3, 8, false);
        let ticket = app.control.begin(request.clone()).unwrap();
        app.pending_request = Some(request);
        assert!(app.image_ui.viewer.is_some() && app.image_ui.draft.is_some());
        app.leave_chat_surface();
        assert!(app.image_ui.viewer.is_none() && app.image_ui.draft.is_none());
        assert!(!app.control.accept(ticket) && app.pending_request.is_none());
        app.image_ui.finish(
            prepare,
            Err(relayhush_desktop::chat_attachment::ImageProblem::Invalid),
        );
        assert!(app.image_ui.notice.is_none());
        assert_eq!(app.selected, Some(3)); // settings/profile can retain same text room
    }
    #[cfg(all(feature = "gpui-shell", target_os = "linux"))]
    #[test]
    fn actual_two_desktop_workers_synchronize_reactions_and_pins() {
        let (ready, listener) = std::sync::mpsc::channel();
        let (stop, done) = tokio::sync::oneshot::channel();
        let host = std::thread::spawn(move || {
            tokio::runtime::Builder::new_current_thread()
                .enable_all()
                .build()
                .unwrap()
                .block_on(async {
                    let socket = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
                    ready.send(socket.local_addr().unwrap()).unwrap();
                    axum::serve(
                        socket,
                        relayhush_server::app(relayhush_server::Settings::memory()).unwrap(),
                    )
                    .with_graceful_shutdown(async {
                        let _ = done.await;
                    })
                    .await
                    .unwrap();
                })
        });
        let endpoint = Endpoint::parse(&format!("http://{}", listener.recv().unwrap())).unwrap();
        let (ui, _events) = crate::service_ui::ServiceUi::native();
        let (second_ui, _second_events) = crate::service_ui::ServiceUi::native();
        let mut owner = App::from_services(&ui, None);
        let mut member = App::from_services(&second_ui, None);
        owner.endpoint = Some(endpoint.clone());
        member.endpoint = Some(endpoint.clone());
        fn complete(app: &mut App) {
            let deadline = Instant::now() + Duration::from_secs(3);
            while app.control.busy() && Instant::now() < deadline {
                app.results();
                std::thread::sleep(Duration::from_millis(3));
            }
            assert!(!app.control.busy());
        }
        owner.start(Request::Register("Fixture owner".into()));
        complete(&mut owner);
        member.start(Request::Register("Fixture member".into()));
        complete(&mut member);
        owner.start(Request::Create("Fixture group".into()));
        complete(&mut owner);
        let room = owner.selected.unwrap();
        owner.start(Request::Invite(room));
        complete(&mut owner);
        let code = owner
            .invite
            .as_ref()
            .unwrap()
            .link
            .code_on(&endpoint)
            .unwrap();
        member.start(Request::Join(code));
        complete(&mut member);
        assert_eq!(member.selected, Some(room));
        owner.start(Request::Send(room, "Fixture message".into()));
        complete(&mut owner);
        let id = owner.messages[0].id;
        assert_eq!(owner.local_sent.take(), Some((room, id)));
        member.start(Request::Messages(room));
        complete(&mut member);
        assert_eq!(member.messages[0].id, id);
        owner.start_message_action(Request::Reaction(room, id, "👍".into(), true));
        complete(&mut owner);
        assert!(owner.messages[0].reactions[0].mine);
        member.start(Request::Messages(room));
        complete(&mut member);
        assert_eq!(member.messages[0].reactions[0].count, 1);
        assert!(!member.messages[0].reactions[0].mine);
        member.start_message_action(Request::Reaction(room, id, "👍".into(), true));
        complete(&mut member);
        owner.start(Request::Messages(room));
        complete(&mut owner);
        assert_eq!(owner.messages[0].reactions[0].count, 2);
        member.start_message_action(Request::Reaction(room, id, "👍".into(), false));
        complete(&mut member);
        owner.start(Request::Messages(room));
        complete(&mut owner);
        assert_eq!(owner.messages[0].reactions[0].count, 1);
        assert!(owner.can_pin(room) && !member.can_pin(room));
        owner.pin_message(room, id, true);
        complete(&mut owner);
        member.start(Request::ChatSnapshot(room));
        complete(&mut member);
        assert_eq!(member.pin_summaries[0].id, id);
        member.toggle_pins(room);
        complete(&mut member);
        owner.pin_message(room, id, false);
        complete(&mut owner);
        member.start(Request::ChatSnapshot(room));
        complete(&mut member);
        assert!(member.pin_summaries.is_empty() && !member.messages[0].pinned);
        stop.send(()).unwrap();
        host.join().unwrap();
    }
    #[cfg(all(feature = "gpui-shell", target_os = "linux"))]
    #[test]
    fn actual_image_draft_does_not_send_until_confirmed_and_opens_authorized_pixels() {
        use image::{ExtendedColorType, ImageEncoder};
        let (ready, listener) = std::sync::mpsc::channel();
        let (stop, done) = tokio::sync::oneshot::channel();
        let host = std::thread::spawn(move || {
            tokio::runtime::Builder::new_current_thread()
                .enable_all()
                .build()
                .unwrap()
                .block_on(async {
                    let socket = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
                    ready.send(socket.local_addr().unwrap()).unwrap();
                    axum::serve(
                        socket,
                        relayhush_server::app(relayhush_server::Settings::memory()).unwrap(),
                    )
                    .with_graceful_shutdown(async {
                        let _ = done.await;
                    })
                    .await
                    .unwrap();
                })
        });
        let (ui, _events) = crate::service_ui::ServiceUi::native();
        let mut app = App::from_services(&ui, None);
        app.endpoint =
            Some(Endpoint::parse(&format!("http://{}", listener.recv().unwrap())).unwrap());
        fn complete(app: &mut App) {
            let deadline = Instant::now() + Duration::from_secs(3);
            while app.control.busy() && Instant::now() < deadline {
                app.results();
                std::thread::sleep(Duration::from_millis(3));
            }
            assert!(!app.control.busy());
        }
        app.start(Request::Register("Fixture".into()));
        complete(&mut app);
        app.start(Request::Create("Fixture group".into()));
        complete(&mut app);
        let room = app.selected.unwrap();
        let mut png = Vec::new();
        image::codecs::png::PngEncoder::new(&mut png)
            .write_image(&vec![128; 32 * 24 * 4], 32, 24, ExtendedColorType::Rgba8)
            .unwrap();
        let generation = app.begin_image_prepare(room).unwrap();
        app.finish_image_prepare(
            room,
            generation,
            relayhush_desktop::chat_attachment::prepare(&png).map(Some),
        );
        assert!(app.image_ui.draft.is_some());
        let replacement = app.begin_image_prepare(room).unwrap();
        app.finish_image_prepare(
            room,
            replacement,
            relayhush_desktop::chat_attachment::prepare(&png).map(Some),
        );
        app.send_image(room, generation); // stale Send action cannot authorize the replacement.
        assert!(!app.control.busy() && app.image_ui.can_confirm(replacement));
        app.image_ui.cancel_if(generation); // stale Cancel cannot delete replacement.
        assert!(app.image_ui.can_confirm(replacement));
        app.start(Request::Messages(room));
        complete(&mut app);
        assert!(app.messages.is_empty()); // selection and preview never upload
        app.send_image(room, replacement);
        complete(&mut app);
        assert!(app.image_ui.draft.is_none());
        let item = app.messages.first().unwrap();
        assert_eq!(item.image.as_ref().unwrap().width, 32);
        let id = item.id;
        app.open_image(room, id, true);
        complete(&mut app);
        assert!(
            app.image_ui
                .viewer
                .as_ref()
                .is_some_and(|v| v.id == id && v.thumbnail)
        );
        app.open_image(room, id, false);
        complete(&mut app);
        assert!(
            app.image_ui
                .viewer
                .as_ref()
                .is_some_and(|v| v.id == id && !v.thumbnail)
        );
        app.close_image();
        assert!(app.image_ui.viewer.is_none());
        stop.send(()).unwrap();
        host.join().unwrap();
    }
    #[cfg(feature = "gpui-shell")]
    #[test]
    fn history_error_is_scoped_and_recovers_without_discarding_history() {
        let (ui, _events) = crate::service_ui::ServiceUi::native();
        let mut app = App::from_services(&ui, None);
        app.selected = Some(3);
        assert!(app.messages_loading(3));
        assert!(app.messages_error(3).is_none());
        app.fail_messages(3, "Connection failed (check URL, server and TLS)".into());
        assert!(!app.messages_loading(3));
        assert!(app.messages_error(3).is_some());
        app.notice = "an unrelated action result".into();
        let item = Message {
            id: 1,
            user_id: 2,
            name: "Fixture".into(),
            text: "hello".into(),
            created_at: 4,
            reactions: vec![],
            pinned: false,
            image: None,
        };
        app.receive_messages(3, vec![item.clone()]);
        assert!(app.messages_error(3).is_none());
        assert_eq!(app.notice, "an unrelated action result");
        app.fail_messages(3, "Server rejected request (HTTP 503)".into());
        assert_eq!(app.messages.len(), 1);
        assert_eq!(app.messages[0].text, item.text);
        assert!(app.messages_error(3).is_some());
        app.select(4);
        app.fail_messages(3, "obsolete failure".into());
        app.receive_messages(3, vec![item]);
        assert!(app.messages_loading(4));
        assert!(app.messages_error(4).is_none());
        assert!(app.messages.is_empty());
    }
    #[cfg(feature = "gpui-shell")]
    #[test]
    fn actual_history_worker_reports_failure_then_clears_it_after_retry() {
        use std::{
            io::{Read, Write},
            net::TcpListener,
        };
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let endpoint =
            Endpoint::parse(&format!("http://{}", listener.local_addr().unwrap())).unwrap();
        let (ready, begin) = std::sync::mpsc::channel();
        let (release, proceed) = std::sync::mpsc::channel();
        let worker = std::thread::spawn(move || {
            for (status, body) in [
                (200, "[]"),
                (503, ""),
                (
                    200,
                    r#"[{"id":1,"user_id":2,"name":"Fixture","text":"hello","created_at":4}]"#,
                ),
            ] {
                let (mut client, _) = listener.accept().unwrap();
                let mut request = [0; 1024];
                assert!(client.read(&mut request).unwrap() > 0);
                if status == 200 && body == "[]" {
                    ready.send(()).unwrap();
                    // The initial request remains open until the test has
                    // inspected the actual pending UI state.
                    proceed.recv_timeout(Duration::from_secs(3)).unwrap();
                }
                write!(client, "HTTP/1.1 {status} Fixture\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len()).unwrap();
            }
        });
        let (ui, _events) = crate::service_ui::ServiceUi::native();
        let mut app = App::from_services(&ui, None);
        app.endpoint = Some(endpoint);
        app.token = Some("fixture".into());
        app.selected = Some(42);
        fn complete(app: &mut App) {
            let deadline = Instant::now() + Duration::from_secs(3);
            while app.control.busy() && Instant::now() < deadline {
                app.results();
                std::thread::sleep(Duration::from_millis(3));
            }
            assert!(!app.control.busy());
        }
        app.start(Request::Messages(42));
        begin.recv_timeout(Duration::from_secs(3)).unwrap();
        assert!(app.messages_loading(42));
        assert!(app.notice.is_empty() && app.messages_error(42).is_none());
        release.send(()).unwrap();
        complete(&mut app);
        assert!(app.messages.is_empty() && !app.messages_loading(42));
        app.start(Request::Messages(42));
        assert!(!app.messages_loading(42));
        complete(&mut app);
        assert_eq!(
            app.messages_error(42),
            Some("Server rejected request (HTTP 503)")
        );
        assert!(app.notice.is_empty());
        app.start(Request::Messages(42));
        complete(&mut app);
        assert!(app.messages_error(42).is_none() && app.notice.is_empty());
        assert_eq!(app.messages[0].text, "hello");
        worker.join().unwrap();
    }
    #[test]
    #[cfg(target_os = "linux")]
    fn authorized_dm_and_friend_refreshes_keep_the_same_identity_name_in_sync() {
        let (ready, listener) = std::sync::mpsc::channel();
        let (stop, done) = tokio::sync::oneshot::channel();
        let host = std::thread::spawn(move || {
            tokio::runtime::Builder::new_current_thread()
                .enable_all()
                .build()
                .unwrap()
                .block_on(async {
                    let socket = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
                    ready.send(socket.local_addr().unwrap()).unwrap();
                    axum::serve(
                        socket,
                        relayhush_server::app(relayhush_server::Settings::memory()).unwrap(),
                    )
                    .with_graceful_shutdown(async {
                        let _ = done.await;
                    })
                    .await
                    .unwrap();
                });
        });
        let endpoint = Endpoint::parse(&format!(
            "http://{}",
            listener.recv_timeout(Duration::from_secs(3)).unwrap()
        ))
        .unwrap();
        let mut a = App::new(&eframe::CreationContext::_new_kittest(
            egui::Context::default(),
        ));
        let mut b = App::new(&eframe::CreationContext::_new_kittest(
            egui::Context::default(),
        ));
        a.endpoint = Some(endpoint.clone());
        b.endpoint = Some(endpoint);
        fn complete(app: &mut App, request: Request) {
            app.start(request);
            let deadline = Instant::now() + Duration::from_secs(3);
            while app.control.busy() && Instant::now() < deadline {
                app.results();
                std::thread::sleep(Duration::from_millis(4));
            }
            assert!(!app.control.busy());
        }
        complete(&mut a, Request::Register("Fixture Alice".into()));
        complete(&mut b, Request::Register("Fixture Bob".into()));
        let aid = a.account.as_ref().unwrap().user_id;
        let bid = b.account.as_ref().unwrap().user_id;
        complete(&mut a, Request::FriendRequest(bid));
        complete(&mut b, Request::FriendRespond(aid, true));
        complete(&mut a, Request::Friends);
        complete(&mut a, Request::OpenDm(bid));
        let room = a.selected.unwrap();
        assert_eq!(a.friends.friends[0].name, "Fixture Bob");
        assert_eq!(a.info(room).unwrap().name, "Fixture Bob");
        a.friends.friends[0].online = Some(true);
        complete(&mut b, Request::Rename("Bob in a call".into()));
        // Actual active-DM background refresh uses the same accepted Reply::Spaces
        // handler; the friend snapshot and its presence authorization remain unchanged.
        a.start_background(Request::Spaces);
        assert!(a.background_request.is_some());
        let deadline = Instant::now() + Duration::from_secs(3);
        while a.background_request.is_some() && Instant::now() < deadline {
            a.results();
            std::thread::sleep(Duration::from_millis(4));
        }
        assert!(a.background_request.is_none());
        assert_eq!(a.info(room).unwrap().name, "Bob in a call");
        assert_eq!(a.friends.friends[0].name, "Bob in a call");
        assert_eq!(a.friends.friends[0].user_id, bid);
        assert_eq!(a.friends.friends[0].online, Some(true));
        #[cfg(feature = "voice")]
        assert_eq!(
            a.participant_names().get(&bid).map(String::as_str),
            Some("Bob in a call")
        );
        complete(&mut b, Request::Rename("Bob in contacts".into()));
        complete(&mut a, Request::Friends);
        assert_eq!(a.info(room).unwrap().name, "Bob in contacts");
        assert_eq!(a.friends.friends[0].name, "Bob in contacts");
        assert_eq!(a.info(room).unwrap().peer_user_id, Some(bid));
        assert_eq!(a.selected, Some(room));
        drop(a);
        drop(b);
        stop.send(()).unwrap();
        host.join().unwrap();
    }
    #[test]
    fn only_a_currently_displayed_unavailable_message_room_discards_its_private_contents() {
        let sel = Some(4);
        for code in [403, 404] {
            assert!(denied_current_messages(
                Some(&Request::Messages(4)),
                Some(code),
                sel
            ));
            assert!(!denied_current_messages(
                Some(&Request::Messages(9)),
                Some(code),
                sel
            ));
            assert!(!denied_current_messages(
                Some(&Request::CallMembers(4)),
                Some(code),
                sel
            ));
        }
        assert!(!denied_current_messages(
            Some(&Request::Messages(4)),
            Some(503),
            sel
        ));
        assert!(!denied_current_messages(
            Some(&Request::Messages(4)),
            Some(403),
            None
        ));
    }
    #[test]
    fn channel_reply_and_dialog_do_not_cross_parent_switch() {
        assert!(channel_parent_active(Some(4), 4));
        assert!(!channel_parent_active(Some(7), 4));
        assert!(!channel_parent_active(None, 4));
        let create = Some(Request::CreateChannel(4, "new".into(), "text".into()));
        assert!(channel_reply_matches(Some(4), &create));
        assert!(!channel_reply_matches(Some(7), &create));
        let list = Some(Request::Channels(4));
        assert!(!channel_reply_matches(Some(7), &list));
        assert!(!channel_reply_matches(Some(4), &Some(Request::Messages(4))));
    }
}
