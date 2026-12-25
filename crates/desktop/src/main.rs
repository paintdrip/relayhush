#![cfg_attr(
    all(target_os = "windows", not(debug_assertions)),
    windows_subsystem = "windows"
)]
use eframe::egui::{self, Color32, RichText, Vec2};
use relayhush_desktop::{
    Account, Controller, Endpoint, FriendList, Message, Reply, Request, Space, Worker,
};
use std::time::{Duration, Instant};
mod key_settings;
mod platform_ui;
use key_settings::SharedPreferences;
use platform_ui::PlatformUi;
use relayhush_desktop::Preferences;
use std::sync::{Arc, Mutex};
#[cfg(feature = "voice")]
mod voice_ui;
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

const MINT: Color32 = Color32::from_rgb(99, 228, 191);
const PANEL: Color32 = Color32::from_rgb(21, 27, 34);
const BASE: Color32 = Color32::from_rgb(12, 17, 23);

struct App {
    worker: Worker,
    control: Controller,
    endpoint_input: String,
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
    draft: String,
    new_space: String,
    join_code: String,
    invite: Option<String>,
    notice: String,
    next_poll: Instant,
    settings: bool,
    show_session: bool,
    platform: PlatformUi,
    prefs: SharedPreferences,
    #[cfg(feature = "voice")]
    voice: VoiceUi,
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
    pending_request: Option<Request>,
}
impl App {
    fn new(cc: &eframe::CreationContext<'_>) -> Self {
        let prefs = Arc::new(Mutex::new(
            cc.storage
                .and_then(|storage| {
                    eframe::get_value::<Preferences>(storage, "relayhush-preferences-v1")
                })
                .unwrap_or_default()
                .checked(),
        ));
        let ctx = cc.egui_ctx.clone();
        let worker = Worker::spawn(move || ctx.request_repaint());
        let mut v = egui::Visuals::dark();
        v.panel_fill = BASE;
        v.window_fill = PANEL;
        v.extreme_bg_color = Color32::from_rgb(8, 12, 17);
        v.widgets.inactive.bg_fill = Color32::from_rgb(32, 42, 51);
        v.widgets.hovered.bg_fill = Color32::from_rgb(45, 59, 65);
        v.selection.bg_fill = Color32::from_rgb(30, 99, 82);
        v.selection.stroke.color = MINT;
        if prefs.lock().unwrap_or_else(|e| e.into_inner()).dark_theme {
            cc.egui_ctx.set_visuals(v);
        } else {
            cc.egui_ctx.set_visuals(egui::Visuals::light());
        }
        let mut style = (*cc.egui_ctx.style()).clone();
        style.spacing.item_spacing = Vec2::new(8., 9.);
        style.spacing.button_padding = Vec2::new(12., 8.);
        cc.egui_ctx.set_style(style);
        Self {
            worker,
            control: Controller::default(),
            endpoint_input: "http://127.0.0.1:8080".into(),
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
            draft: String::new(),
            new_space: String::new(),
            join_code: String::new(),
            invite: None,
            notice: String::new(),
            next_poll: Instant::now(),
            settings: false,
            show_session: false,
            platform: PlatformUi::new(cc.egui_ctx.clone()),
            prefs: prefs.clone(),
            #[cfg(feature = "voice")]
            voice: VoiceUi::new(cc.egui_ctx.clone(), prefs.clone()),
            #[cfg(feature = "voice")]
            peer: PeerUi::new(prefs.clone(), cc.egui_ctx.clone()),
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
            pending_request: None,
        }
    }
    fn start(&mut self, req: Request) {
        let Some(endpoint) = self.endpoint.clone() else {
            return;
        };
        let Some(ticket) = self.control.begin(req.clone()) else {
            return;
        };
        self.pending_request = Some(req.clone());
        if let Err(e) = self
            .worker
            .try_request(ticket, req, endpoint, self.token.clone())
        {
            self.control.cancel();
            self.notice = e.into();
        }
    }
    fn login(&mut self, register: bool) {
        match Endpoint::parse(&self.endpoint_input) {
            Ok(e) => self.endpoint = Some(e),
            Err(e) => {
                self.notice = e.into();
                return;
            }
        }
        self.notice.clear();
        if register {
            self.token = None;
            self.start(Request::Register(self.name.trim().to_owned()));
        } else {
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
    fn current_name(&self, id: i64) -> String {
        self.info(id)
            .map_or_else(|| format!("Room #{id}"), |s| s.name.clone())
    }
    fn can_message(&self, id: i64) -> bool {
        self.info(id).is_some_and(Space::can_message)
    }
    #[cfg(feature = "voice")]
    fn can_call(&self, id: i64) -> bool {
        self.info(id).is_some_and(Space::can_call)
    }
    fn select(&mut self, id: i64) {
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
        self.control.select_space(id);
        self.selected = Some(id);
        self.messages.clear();
        self.draft.clear();
        self.invite = None;
        self.notice.clear();
        self.next_poll = Instant::now();
        if let Some(root) = self.spaces.iter().find(|s| s.id == id) {
            self.channels.clear();
            self.parent_space = if root.can_invite() { Some(id) } else { None };
            if self.parent_space.is_some() {
                self.start(Request::Channels(id));
                return;
            }
        }
        if self.can_message(id) {
            self.start(Request::Messages(id));
        }
    }
    fn reset(&mut self) {
        #[cfg(feature = "voice")]
        {
            self.end_call();
            self.peer.clear();
        }
        self.control.cancel();
        self.platform.stop();
        self.account = None;
        self.token = None;
        self.token_input.clear();
        self.messages.clear();
        self.spaces.clear();
        self.channels.clear();
        self.parent_space = None;
        self.friends = FriendList::default();
        self.friends_open = false;
        self.friend_input.clear();
        self.selected = None;
        self.draft.clear();
        self.invite = None;
        self.notice = "Disconnected locally".into();
        self.settings = false;
        self.show_session = false;
    }
    fn results(&mut self) {
        while let Ok((id, result)) = self.worker.results.try_recv() {
            if !self.control.accept(id) {
                continue;
            }
            let pending = self.pending_request.take();
            match result {
                Err(e) => {
                    if (e.contains("HTTP 401") || e.contains("HTTP 403"))
                        && matches!(&pending, Some(Request::Messages(_)))
                    {
                        self.messages.clear();
                        self.draft.clear();
                        self.selected = None;
                        self.parent_space = None;
                        self.channels.clear();
                        self.invite = None;
                    }
                    #[cfg(feature = "voice")]
                    if matches!(
                        pending,
                        Some(
                            Request::CallJoin(_)
                                | Request::CallToken(..)
                                | Request::CallHeartbeat(..)
                        )
                    ) {
                        self.end_call();
                    }
                    self.notice = e;
                }
                Ok(Reply::Account(a)) => {
                    self.notice.clear();
                    if let Some(token) = a.token.clone() {
                        self.token = Some(token);
                    }
                    self.token_input.clear();
                    self.account = Some(a);
                    self.start(Request::Spaces);
                }
                Ok(Reply::Spaces(s)) => {
                    self.spaces = s;
                    if let Some(id) = self.parent_space.or(self.selected)
                        && !self.spaces.iter().any(|s| s.id == id)
                    {
                        self.selected = None;
                        self.messages.clear();
                        self.draft.clear();
                        self.invite = None;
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
                        self.messages.clear();
                        self.draft.clear();
                    }
                    self.friends = f;
                }
                Ok(Reply::FriendChanged) => {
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
                    self.channels = channels;
                    if let Some(id) = self.selected
                        && self.can_message(id)
                    {
                        self.start(Request::Messages(id));
                    }
                }
                Ok(Reply::Channel(channel)) => {
                    if !self.channels.iter().any(|c| c.id == channel.id) {
                        self.channels.push(channel.clone());
                    }
                    self.select(channel.id);
                }
                Ok(Reply::Dm(space)) => {
                    if !self.spaces.iter().any(|s| s.id == space.id) {
                        self.spaces.push(space.clone());
                    }
                    self.friends_open = false;
                    self.select(space.id);
                }
                Ok(Reply::Invite(v)) => {
                    self.invite = Some(v.code);
                    self.notice = "Invitation created".into();
                }
                Ok(Reply::Messages(items)) => {
                    self.messages = items;
                }
                Ok(Reply::Sent(m)) => {
                    if !self.messages.iter().any(|x| x.id == m.id) {
                        self.messages.push(m);
                    }
                    self.draft.clear();
                    self.notice.clear();
                }
                #[cfg(not(feature = "voice"))]
                Ok(
                    Reply::CallJoined(_)
                    | Reply::CallHeartbeat
                    | Reply::CallLeft
                    | Reply::CallToken(_),
                ) => {
                    self.notice = "Media engine unavailable in this build".into();
                }
                #[cfg(feature = "voice")]
                Ok(Reply::CallJoined(lease)) => {
                    self.call_lease = Some(lease.lease.clone());
                    self.voice.refresh_auth();
                    self.next_heartbeat = Instant::now() + Duration::from_secs(25);
                    if let Some(id) = self.call_space
                        && !self.call_media_requested
                    {
                        self.call_media_requested = true;
                        self.start(Request::CallToken(id, lease.lease));
                    }
                }
                #[cfg(feature = "voice")]
                Ok(Reply::CallToken(token)) => {
                    if self.call_space.is_some() {
                        self.voice.connect(token.url, token.token);
                    }
                }
                #[cfg(feature = "voice")]
                Ok(Reply::CallHeartbeat) => self.voice.refresh_auth(),
                #[cfg(feature = "voice")]
                Ok(Reply::CallLeft) => {}
            }
        }
    }
    #[cfg(feature = "voice")]
    fn begin_call(&mut self, id: i64) {
        if self.call_space.is_none() && !self.peer.active() {
            self.call_label = self.current_name(id);
            self.call_space = Some(id);
            self.call_lease = None;
            self.call_media_requested = false;
            self.next_heartbeat = Instant::now() + Duration::from_secs(25);
            self.start(Request::CallJoin(id));
        }
    }
    #[cfg(feature = "voice")]
    fn end_call(&mut self) {
        self.voice.stop();
        self.call_media_requested = false;
        self.call_label.clear();
        if let Some(id) = self.call_space.take() {
            self.control.cancel();
            if let Some(lease) = self.call_lease.take() {
                self.start(Request::CallLeave(id, lease));
            }
        }
    }
    fn signin_ui(&mut self, ctx: &egui::Context) {
        egui::CentralPanel::default().show(ctx,|ui|{let h=ui.available_height();ui.vertical_centered(|ui|{ui.add_space((h*0.14).max(10.));ui.label(RichText::new("◉   R E L A Y H U S H").size(30.).strong().color(MINT));ui.label(RichText::new("A quieter place to play together").size(18.).color(Color32::LIGHT_GRAY));ui.add_space(24.);ui.allocate_ui_with_layout(Vec2::new(420.,0.),egui::Layout::top_down(egui::Align::Min),|ui|{
    ui.set_min_width(420.);ui.label("Server origin");ui.add(egui::TextEdit::singleline(&mut self.endpoint_input).desired_width(420.));ui.small("HTTPS for remote servers; HTTP only for local testing.");ui.add_space(10.);
    ui.label(RichText::new("Create an identity").strong());ui.add(egui::TextEdit::singleline(&mut self.name).hint_text("Display name").desired_width(420.));if ui.add_enabled(!self.control.busy()&&!self.name.trim().is_empty(),egui::Button::new("Create account")).clicked(){self.login(true);}
    ui.separator();ui.label("Already have a session?"); ui.add(egui::TextEdit::singleline(&mut self.token_input).password(true).hint_text("Session token").desired_width(420.));if ui.add_enabled(!self.control.busy()&&!self.token_input.trim().is_empty(),egui::Button::new("Connect")).clicked(){self.login(false);}
    ui.small("Session token is only held in memory. Copy it privately before closing to reconnect later.");if self.control.busy(){ui.spinner();}
    if !self.notice.is_empty(){ui.colored_label(Color32::LIGHT_RED,&self.notice);}
 });});});
    }
    fn friends_ui(&mut self, ctx: &egui::Context) {
        let mut open = self.friends_open;
        egui::Window::new("Friends and private messages")
            .open(&mut open)
            .default_width(430.)
            .show(ctx, |ui| {
                if let Some(account) = &self.account {
                    ui.label(format!("Your ID: {}", account.user_id));
                    if ui.button("Copy my account ID").clicked() {
                        ui.ctx().copy_text(account.user_id.to_string());
                    }
                }
                ui.label("Request by exact user ID; no public directory.");
                ui.horizontal(|ui| {
                    ui.add(
                        egui::TextEdit::singleline(&mut self.friend_input).hint_text("Account ID"),
                    );
                    if let Ok(id) = self.friend_input.trim().parse::<i64>()
                        && id > 0
                        && ui
                            .add_enabled(!self.control.busy(), egui::Button::new("Request friend"))
                            .clicked()
                    {
                        self.start(Request::FriendRequest(id));
                    }
                });
                if ui
                    .add_enabled(
                        !self.control.busy(),
                        egui::Button::new("Refresh friend list"),
                    )
                    .clicked()
                {
                    self.start(Request::Friends);
                }
                let people = self.friends.clone();
                let mut action = None;
                ui.separator();
                ui.heading("Friends");
                for f in people.friends {
                    ui.horizontal_wrapped(|ui| {
                        ui.label(format!("{} · #{}", f.name, f.user_id));
                        if ui.button("DM").clicked() {
                            action = Some(Request::OpenDm(f.user_id));
                        }
                        if ui.button("Remove").clicked() {
                            action = Some(Request::FriendRemove(f.user_id));
                        }
                        if ui.button("Block").clicked() {
                            action = Some(Request::FriendBlock(f.user_id));
                        }
                    });
                }
                ui.heading("Incoming");
                for f in people.incoming {
                    ui.horizontal_wrapped(|ui| {
                        ui.label(format!("{} · #{}", f.name, f.user_id));
                        if ui.button("Accept").clicked() {
                            action = Some(Request::FriendRespond(f.user_id, true));
                        }
                        if ui.button("Reject").clicked() {
                            action = Some(Request::FriendRespond(f.user_id, false));
                        }
                        if ui.button("Block").clicked() {
                            action = Some(Request::FriendBlock(f.user_id));
                        }
                    });
                }
                ui.heading("Outgoing");
                for f in people.outgoing {
                    ui.horizontal(|ui| {
                        ui.label(format!("#{}", f.user_id));
                        if ui.button("Cancel").clicked() {
                            action = Some(Request::FriendRemove(f.user_id));
                        }
                    });
                }
                ui.heading("Blocked");
                for f in people.blocked {
                    ui.horizontal(|ui| {
                        ui.label(format!("#{}", f.user_id));
                        if ui.button("Unblock").clicked() {
                            action = Some(Request::FriendUnblock(f.user_id));
                        }
                    });
                }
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
    fn settings_ui(&mut self, ctx: &egui::Context) {
        let mut open = self.settings;
        egui::Window::new("Settings").open(&mut open).collapsible(false).resizable(true).default_width(430.).show(ctx,|ui|{ui.heading("Privacy and session");ui.label("This preview supports invite-only text rooms. Transport uses TLS for remote origins; text is stored by your server. It is not end-to-end encrypted.");ui.separator();ui.label("Session token grants access to your account. Never share it in chat.");ui.checkbox(&mut self.show_session,"Reveal session token");if let Some(token)=&self.token{if self.show_session{ui.label(token);}
    if ui.button("Copy session token").clicked(){ui.ctx().copy_text(token.clone());self.notice="Token copied; keep it private".into();}}ui.separator();ui.label("Voice / screen / global shortcuts / overlay");ui.weak("Voice and remote streaming are experimental. A preview is local until you explicitly choose Share.");
            {let mut prefs=self.prefs.lock().unwrap_or_else(|e|e.into_inner());if ui.checkbox(&mut prefs.dark_theme,"Dark theme").changed(){if prefs.dark_theme{ctx.set_visuals(egui::Visuals::dark());}else{ctx.set_visuals(egui::Visuals::light());}}}
            key_settings::key_settings(ui,&self.prefs);
            #[cfg(feature="voice")] { self.voice.settings(ui); self.peer.settings(ui); }
            self.platform.ui(ui);
            self.platform.hud_settings(ui,&self.prefs);
            #[cfg(feature="voice")] {if let Some(id)=self.call_space {ui.label(format!("Screen destination: {} (#{id})",self.call_label));}self.voice.share_controls(ui,&self.platform);}ui.separator();if ui.button("Disconnect").clicked(){self.reset();}});
        if !open {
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
        self.settings = open && self.account.is_some();
    }
}
impl eframe::App for App {
    fn save(&mut self, storage: &mut dyn eframe::Storage) {
        if let Ok(p) = self.prefs.lock() {
            eframe::set_value(storage, "relayhush-preferences-v1", &*p);
        }
    }
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.results();
        if self.account.is_none() {
            self.signin_ui(ctx);
            return;
        }
        #[cfg(feature = "voice")]
        {
            self.peer.tick(ctx);
            let status = self.voice.hud_status().or_else(|| self.peer.hud_status());
            self.platform.update_hud(status, &self.prefs);
            let (connected, connecting, error) = self.voice.state();
            if self.call_space.is_some()
                && self.call_media_requested
                && !connected
                && !connecting
                && error.is_some()
            {
                let error = error.unwrap_or_default();
                self.end_call();
                self.notice = error;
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
            if self.call_space.is_some() {
                ctx.request_repaint_after(Duration::from_secs(1));
            }
        }
        if Instant::now() >= self.next_poll && !self.control.busy() {
            self.next_poll = Instant::now() + Duration::from_secs(2);
            if let Some(id) = self.selected
                && self.can_message(id)
            {
                self.start(Request::Messages(id));
            }
        }
        if self.selected.is_some() {
            ctx.request_repaint_after(Duration::from_secs(2));
        }
        egui::TopBottomPanel::top("top")
            .frame(
                egui::Frame::new()
                    .fill(if ctx.style().visuals.dark_mode {
                        PANEL
                    } else {
                        Color32::from_rgb(235, 240, 244)
                    })
                    .inner_margin(14.),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    ui.label(
                        RichText::new("◉   RELAYHUSH")
                            .size(20.)
                            .strong()
                            .color(MINT),
                    );
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if ui.button("Settings").clicked() {
                            self.settings = true;
                        }
                        ui.label(
                            RichText::new(if cfg!(feature = "voice") {
                                "Native voice preview"
                            } else {
                                "Private text preview"
                            })
                            .color(MINT),
                        );
                        if self.control.busy() {
                            ui.spinner();
                        }
                    });
                });
            });
        egui::SidePanel::left("spaces")
            .resizable(true)
            .default_width(245.)
            .width_range(210.0..=360.0)
            .frame(
                egui::Frame::new()
                    .fill(if ctx.style().visuals.dark_mode {
                        PANEL
                    } else {
                        Color32::from_rgb(235, 240, 244)
                    })
                    .inner_margin(13.),
            )
            .show(ctx, |ui| {
                ui.label(
                    RichText::new("SPACES")
                        .size(12.)
                        .color(Color32::GRAY)
                        .strong(),
                );
                if ui
                    .add_enabled(!self.control.busy(), egui::Button::new("Refresh spaces"))
                    .clicked()
                {
                    self.start(Request::Spaces);
                }
                if ui
                    .add_enabled(!self.control.busy(), egui::Button::new("Friends / DMs"))
                    .clicked()
                {
                    self.friends_open = true;
                    self.start(Request::Friends);
                }
                let mut selected = None;
                for space in &self.spaces {
                    if ui
                        .selectable_label(
                            self.selected == Some(space.id),
                            format!("{}  {}", if space.is_dm() { "DM" } else { "#" }, space.name),
                        )
                        .clicked()
                    {
                        selected = Some(space.id);
                    }
                }
                if let Some(id) = self.parent_space {
                    ui.separator();
                    ui.label("Channels");
                    if ui
                        .add_enabled(!self.control.busy(), egui::Button::new("Refresh channels"))
                        .clicked()
                    {
                        self.start(Request::Channels(id));
                    }
                    for channel in &self.channels {
                        if ui
                            .selectable_label(
                                self.selected == Some(channel.id),
                                format!(
                                    "{}  {}",
                                    if channel.is_voice() { "Voice" } else { "#" },
                                    channel.name
                                ),
                            )
                            .clicked()
                        {
                            selected = Some(channel.id);
                        }
                    }
                    ui.add(
                        egui::TextEdit::singleline(&mut self.new_channel).hint_text("New channel"),
                    );
                    ui.checkbox(&mut self.channel_voice, "Voice channel");
                    if ui
                        .add_enabled(
                            !self.control.busy() && !self.new_channel.trim().is_empty(),
                            egui::Button::new("Create channel (owner)"),
                        )
                        .clicked()
                    {
                        let name = std::mem::take(&mut self.new_channel);
                        self.start(Request::CreateChannel(
                            id,
                            name,
                            if self.channel_voice { "voice" } else { "text" }.into(),
                        ));
                    }
                }
                if let Some(id) = selected {
                    self.select(id);
                }
                ui.separator();
                ui.label("Create private space");
                ui.add(
                    egui::TextEdit::singleline(&mut self.new_space)
                        .hint_text("Space name")
                        .desired_width(f32::INFINITY),
                );
                if ui
                    .add_enabled(
                        !self.control.busy() && !self.new_space.trim().is_empty(),
                        egui::Button::new("Create"),
                    )
                    .clicked()
                {
                    let name = std::mem::take(&mut self.new_space);
                    self.start(Request::Create(name));
                }
                ui.separator();
                ui.label("Join with invitation");
                ui.add(
                    egui::TextEdit::singleline(&mut self.join_code)
                        .password(true)
                        .hint_text("Invite code")
                        .desired_width(f32::INFINITY),
                );
                if ui
                    .add_enabled(
                        !self.control.busy() && !self.join_code.trim().is_empty(),
                        egui::Button::new("Join"),
                    )
                    .clicked()
                {
                    let code = std::mem::take(&mut self.join_code);
                    self.start(Request::Join(code));
                }
                ui.with_layout(egui::Layout::bottom_up(egui::Align::LEFT), |ui| {
                    ui.small("No background recording");
                    if let Some(a) = &self.account {
                        ui.label(RichText::new(&a.name).strong());
                    }
                    ui.separator();
                });
            });
        egui::TopBottomPanel::bottom("status")
            .frame(
                egui::Frame::new()
                    .fill(if ctx.style().visuals.dark_mode {
                        PANEL
                    } else {
                        Color32::from_rgb(235, 240, 244)
                    })
                    .inner_margin(8.),
            )
            .show(ctx, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.colored_label(MINT, "● TEXT");
                    #[cfg(not(feature = "voice"))]
                    ui.weak("  Voice engine: not enabled");
                    #[cfg(feature = "voice")]
                    {
                        if let Some(id) = self.call_space {
                            ui.label(format!("Voice room: {} (#{id})", self.call_label));
                        }
                        self.voice.bar(ui);
                        if let Some(id) = self.peer.room() {
                            ui.label(format!("Peer room: {} (#{id})", self.peer_label));
                        }
                        self.peer.bar(ui);
                        if self.call_space.is_some() {
                            if ui.button("Leave voice").clicked() {
                                self.end_call();
                            }
                        } else if !self.peer.active()
                            && let Some(id) = self.selected
                            && self.can_call(id)
                        {
                            if ui
                                .add_enabled(
                                    !self.control.busy()
                                        && self.info(id).is_some_and(|s| !s.is_dm()),
                                    egui::Button::new("Join voice • SFU"),
                                )
                                .clicked()
                            {
                                self.begin_call(id);
                            }
                            if ui
                                .add_enabled(
                                    !self.control.busy(),
                                    egui::Button::new("Join private peer"),
                                )
                                .clicked()
                                && let (Some(endpoint), Some(token), Some(account)) =
                                    (&self.endpoint, &self.token, &self.account)
                            {
                                self.peer_label = self.current_name(id);
                                self.peer.start(
                                    &endpoint.url(""),
                                    token.clone(),
                                    account.user_id,
                                    id,
                                );
                            }
                        }
                    }
                    if !self.notice.is_empty() {
                        ui.label(&self.notice);
                    }
                });
            });
        egui::CentralPanel::default().show(ctx, |ui| {
            let Some(id) = self.selected else {
                ui.vertical_centered(|ui| {
                    ui.add_space(100.);
                    ui.label(RichText::new("Your group, your space").size(25.).strong());
                    ui.label("Create a private space or enter an invitation to get started.");
                });
                return;
            };
            let title = self.current_name(id);
            let invite_allowed = self.info(id).is_some_and(Space::can_invite);
            let messaging = self.can_message(id);
            ui.horizontal(|ui| {
                ui.heading(format!("#  {title}"));
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if ui
                        .add_enabled(
                            !self.control.busy() && invite_allowed,
                            egui::Button::new("Invite"),
                        )
                        .clicked()
                    {
                        self.start(Request::Invite(id));
                    }
                });
            });
            if let Some(code) = &self.invite {
                ui.horizontal(|ui| {
                    ui.label("Share a private invitation:");
                    if ui.button("Copy code").clicked() {
                        ui.ctx().copy_text(code.clone());
                    }
                });
            }
            ui.separator();
            if !messaging {
                ui.vertical_centered(|ui| {
                    ui.heading("Voice channel");
                    ui.label("Use the voice controls below. Text belongs in a text channel.");
                });
                return;
            }
            let remaining = (ui.available_height() - 94.).max(40.);
            egui::ScrollArea::vertical()
                .stick_to_bottom(true)
                .max_height(remaining)
                .show(ui, |ui| {
                    if self.messages.is_empty() {
                        ui.weak("No messages yet. Start the conversation.");
                    }
                    for m in &self.messages {
                        ui.group(|ui| {
                            ui.label(RichText::new(&m.name).strong().color(MINT));
                            ui.label(egui::RichText::new(&m.text));
                        });
                    }
                });
            ui.separator();
            ui.horizontal(|ui| {
                let response = ui.add(
                    egui::TextEdit::singleline(&mut self.draft)
                        .hint_text("Write a message")
                        .desired_width((ui.available_width() - 80.).max(70.)),
                );
                let enter = response.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
                let enabled = !self.control.busy()
                    && !self.draft.trim().is_empty()
                    && self.draft.len() <= 4000;
                if ui.add_enabled(enabled, egui::Button::new("Send")).clicked()
                    || (enabled && enter)
                {
                    self.start(Request::Send(id, self.draft.clone()));
                }
            });
        });
        if self.settings {
            self.settings_ui(ctx);
        }
        if self.friends_open {
            self.friends_ui(ctx);
        }
    }
}
fn main() -> eframe::Result<()> {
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
        #[cfg(feature = "voice")]
        if relayhush_media::VP8_ONLY_SCREEN {
            println!(
                "Screen policy: software VP8 <=720p30 requested; not proof of an FFmpeg-free SDK."
            );
        }
        return Ok(());
    }
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_inner_size([1080., 700.])
            .with_min_inner_size([700., 500.])
            .with_title("Relayhush — development preview"),
        vsync: true,
        ..Default::default()
    };
    eframe::run_native(
        "Relayhush",
        options,
        Box::new(|cc| Ok(Box::new(App::new(cc)))),
    )
}
