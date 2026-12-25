#![cfg_attr(
    all(target_os = "windows", not(debug_assertions)),
    windows_subsystem = "windows"
)]
use eframe::egui::{self, RichText, Vec2};
use relayhush_desktop::{
    Account, Controller, Endpoint, FriendList, Message, Reply, Request, Space, Worker,
};
use std::time::{Duration, Instant};
mod key_settings;
mod platform_ui;
mod theme;
use key_settings::SharedPreferences;
use platform_ui::PlatformUi;
use relayhush_desktop::{Language, Preferences, language, localized_notice, set_language, tr};
use theme::Palette;
#[cfg(all(feature = "managed", not(feature = "voice")))]
mod managed_ui;
mod update_ui;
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

#[derive(Clone, Copy)]
enum SpaceDialog {
    Create,
    Join,
    Channel(i64),
}

fn channel_parent_active(active: Option<i64>, expected: i64) -> bool {
    active == Some(expected)
}
fn channel_reply_matches(active: Option<i64>, pending: &Option<Request>) -> bool {
    matches!(pending,Some(Request::Channels(parent)|Request::CreateChannel(parent,..)) if channel_parent_active(active,*parent))
}

struct App {
    worker: Worker,
    update: update_ui::UpdateUi,
    #[cfg(all(feature = "managed", not(feature = "voice")))]
    managed: Option<managed_ui::ManagedHandle>,
    #[cfg(all(feature = "managed", not(feature = "voice")))]
    managed_probe_required: bool,
    register_mode: bool,
    updates_open: bool,
    dialog: Option<SpaceDialog>,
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
    invite: Option<(String, String)>,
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
    fn new(
        cc: &eframe::CreationContext<'_>,
        #[cfg(all(feature = "managed", not(feature = "voice")))] managed_spec: Option<
            managed_ui::SessionSpec,
        >,
    ) -> Self {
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
        let current = *prefs.lock().unwrap_or_else(|e| e.into_inner());
        set_language(current.language);
        theme::install(&cc.egui_ctx, current.dark_theme);
        #[cfg(all(feature = "managed", not(feature = "voice")))]
        let managed_probe_required = managed_spec.as_ref().is_some_and(|s| s.probe())
            || std::env::var("RELAYHUSH_MANAGED_PROBE").is_ok_and(|v| v == "1");
        #[cfg(all(feature = "managed", not(feature = "voice")))]
        let managed = managed_spec
            .and_then(|spec| managed_ui::ManagedHandle::start(spec, cc.egui_ctx.clone()).ok());
        Self {
            worker,
            update: {
                let mut update = update_ui::UpdateUi::new(cc.egui_ctx.clone());
                update.set_startup_check(current.check_updates_on_startup);
                #[cfg(all(feature = "managed", not(feature = "voice")))]
                update.set_managed(managed.clone());
                update
            },
            #[cfg(all(feature = "managed", not(feature = "voice")))]
            managed,
            #[cfg(all(feature = "managed", not(feature = "voice")))]
            managed_probe_required,
            register_mode: true,
            updates_open: false,
            dialog: None,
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
        self.info(id).map_or_else(
            || format!("{} #{id}", tr("Room", "Комната")),
            |s| s.name.clone(),
        )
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
        if let Some(SpaceDialog::Channel(parent)) = self.dialog
            && self.spaces.iter().any(|space| space.id == id)
            && parent != id
        {
            self.dialog = None;
            self.new_channel.clear();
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
        self.updates_open = false;
        self.dialog = None;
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
                    self.updates_open = false;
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
                    if matches!(&pending, Some(Request::Channels(_)))
                        && channel_reply_matches(self.parent_space, &pending)
                    {
                        self.channels = channels;
                        if let Some(id) = self.selected
                            && self.can_message(id)
                        {
                            self.start(Request::Messages(id));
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
                    if let Some(Request::Invite(destination)) = pending {
                        self.invite = Some((
                            v.code,
                            format!("{} (#{destination})", self.current_name(destination)),
                        ));
                        self.notice = "Invitation created".into();
                    }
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
    fn language_ui(&mut self, ui: &mut egui::Ui) {
        let current = language();
        let selected = if ui
            .selectable_label(current == Language::English, "EN")
            .on_hover_text("English")
            .clicked()
        {
            Some(Language::English)
        } else if ui
            .selectable_label(current == Language::Russian, "RU")
            .on_hover_text("Русский")
            .clicked()
        {
            Some(Language::Russian)
        } else {
            None
        };
        if let Some(selected) = selected {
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
                    .inner_margin(egui::Margin::symmetric(24, 12))
                    .fill(Palette::from_dark(ctx.style().visuals.dark_mode).bg),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    theme::mark(ui, 28.0);
                    ui.label(RichText::new("Relayhush").size(17.0).strong());
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        self.language_ui(ui);
                        if ui.button(tr("Updates", "Обновления")).clicked() {
                            self.updates_open = true;
                        }
                    });
                });
                self.update.banner(ui);
            });
        egui::CentralPanel::default().show(ctx, |ui| {
            let p = Palette::get(ui);
            let available = ui.available_size();
            // Decorative, native vector accent. Never overlap input controls.
            let center = ui.max_rect().center();
            for i in 0..3 {
                ui.painter().circle_stroke(center + Vec2::new(0.0, -22.0), 240.0 + i as f32 * 46.0,
                    egui::Stroke::new(1.0_f32, p.border.gamma_multiply(0.26)));
            }
            egui::ScrollArea::vertical().auto_shrink([false,false]).show(ui, |ui| {
                ui.add_space(((available.y-535.0)/2.0).max(10.0));
                ui.vertical_centered(|ui| {
                    let width = (ui.available_width()-30.0).clamp(280.0, 438.0);
                    ui.allocate_ui_with_layout(Vec2::new(width,0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
                        ui.set_width(width);
                        theme::card(p).show(ui, |ui| {
                            ui.set_width((width-42.0).max(230.0));
                            ui.horizontal(|ui| { theme::mark(ui,52.0); ui.vertical(|ui| {
                                theme::caption(ui,tr("PRIVATE BY DESIGN", "ПРИВАТНОЕ ОБЩЕНИЕ"));
                                ui.label(RichText::new("Relayhush").size(31.0).strong());
                            }); });
                            ui.add_space(6.0);
                            ui.label(RichText::new(tr("A quieter place to play together", "Спокойное место для совместных игр")).size(15.0).color(p.muted));
                            ui.add_space(14.0);
                            ui.horizontal(|ui| {
                                if ui.selectable_label(self.register_mode, tr("Create account", "Создать аккаунт")).clicked() {self.register_mode=true;self.token_input.clear();self.notice.clear();}
                                if ui.selectable_label(!self.register_mode, tr("Sign in", "Войти")).clicked() {self.register_mode=false;self.notice.clear();}
                            });
                            ui.add_space(8.0);
                            let server_label=theme::caption(ui,tr("SERVER ADDRESS", "АДРЕС СЕРВЕРА"));
                            ui.add(theme::field(&mut self.endpoint_input,"https://example.com")).labelled_by(server_label.id);
                            theme::muted(ui,tr("Remote servers require HTTPS; HTTP only on loopback.","Для удалённого сервера нужен HTTPS; HTTP только локально."));
                            ui.add_space(7.0);
                            let response = if self.register_mode {
                                let label=theme::caption(ui,tr("DISPLAY NAME","ИМЯ ПРОФИЛЯ"));
                                ui.add(theme::field(&mut self.name,tr("Your name","Ваше имя"))).labelled_by(label.id)
                            } else {
                                let label=theme::caption(ui,tr("SESSION TOKEN","ТОКЕН СЕССИИ"));
                                ui.add(theme::field(&mut self.token_input,tr("Paste your private token","Вставьте личный токен")).password(true)).labelled_by(label.id)
                            };
                            let busy=self.control.busy();
                            let valid = !busy && if self.register_mode {!self.name.trim().is_empty()} else {!self.token_input.trim().is_empty()};
                            let enter=response.lost_focus() && ui.input(|i|i.key_pressed(egui::Key::Enter));
                            let label=if self.register_mode {tr("Create account", "Создать аккаунт")} else {tr("Connect securely","Подключиться")};
                            let width=ui.available_width();
                            let clicked=ui.allocate_ui_with_layout(Vec2::new(width,44.0),egui::Layout::top_down(egui::Align::Center),|ui|ui.add_enabled(valid,theme::primary(label,p).min_size(Vec2::new(width,44.0))).clicked()).inner;
                            if clicked || (valid&&enter) { self.login(self.register_mode); }
                            if busy { ui.horizontal(|ui|{ui.spinner();theme::muted(ui,tr("Connecting…","Подключение…"));}); }
                            if !self.notice.is_empty() {ui.colored_label(p.danger,localized_notice(&self.notice));}
                            ui.add_space(10.0);
                            ui.separator();
                            theme::muted(ui,tr("Your session token grants access to your account. Never share it in chat. It is kept in memory only; copy it privately before closing.","Токен сессии даёт доступ к аккаунту. Не отправляйте его в чат. Он хранится только в памяти; скопируйте его перед выходом."));
                        });
                    });
                    ui.add_space(14.0);
                    theme::muted(ui,tr("Development alpha  •  Text is server-readable", "Альфа-версия  •  Текст доступен серверу"));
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
                                "Paste the private code from a space owner.",
                                "Вставьте приватный код от владельца пространства.",
                            ),
                        );
                        theme::caption(ui, tr("INVITATION CODE", "КОД ПРИГЛАШЕНИЯ"));
                        ui.add(
                            theme::field(
                                &mut self.join_code,
                                tr("Private invitation", "Приватное приглашение"),
                            )
                            .password(true),
                        );
                        Request::Join(self.join_code.trim().to_owned())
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
                        SpaceDialog::Join => !self.join_code.trim().is_empty(),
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
                    .button(tr("Copy my account ID", "Копировать мой ID"))
                    .clicked()
                {
                    ui.ctx().copy_text(account.user_id.to_string());
                }
            }
            ui.label(tr(
                "Request by exact user ID; no public directory.",
                "Запрос по точному ID; публичного каталога нет.",
            ));
            ui.horizontal(|ui| {
                ui.add(
                    theme::field(&mut self.friend_input, tr("Account ID", "ID аккаунта"))
                        .desired_width(160.0),
                );
                if let Ok(id) = self.friend_input.trim().parse::<i64>()
                    && id > 0
                    && ui
                        .add_enabled(
                            !self.control.busy(),
                            egui::Button::new(tr("Request friend", "Добавить друга")),
                        )
                        .clicked()
                {
                    self.start(Request::FriendRequest(id));
                }
            });
            if ui
                .add_enabled(
                    !self.control.busy(),
                    egui::Button::new(tr("Refresh friend list", "Обновить список")),
                )
                .clicked()
            {
                self.start(Request::Friends);
            }
            let people = self.friends.clone();
            let mut action = None;
            ui.separator();
            ui.heading(tr("Friends", "Друзья"));
            if people.friends.is_empty() {
                theme::muted(ui, tr("No friends yet", "Пока нет друзей"));
            }
            egui::ScrollArea::vertical()
                .max_height(330.0)
                .show(ui, |ui| {
                    for f in people.friends {
                        ui.horizontal_wrapped(|ui| {
                            ui.label(format!("{} · #{}", f.name, f.user_id));
                            if ui.button(tr("DM", "Сообщение")).clicked() {
                                action = Some(Request::OpenDm(f.user_id));
                            }
                            if ui.button(tr("Remove", "Удалить")).clicked() {
                                action = Some(Request::FriendRemove(f.user_id));
                            }
                            if ui.button(tr("Block", "Заблокировать")).clicked() {
                                action = Some(Request::FriendBlock(f.user_id));
                            }
                        });
                    }
                    ui.heading(tr("Incoming", "Входящие"));
                    for f in people.incoming {
                        ui.horizontal_wrapped(|ui| {
                            ui.label(format!("{} · #{}", f.name, f.user_id));
                            if ui.button(tr("Accept", "Принять")).clicked() {
                                action = Some(Request::FriendRespond(f.user_id, true));
                            }
                            if ui.button(tr("Reject", "Отклонить")).clicked() {
                                action = Some(Request::FriendRespond(f.user_id, false));
                            }
                            if ui.button(tr("Block", "Заблокировать")).clicked() {
                                action = Some(Request::FriendBlock(f.user_id));
                            }
                        });
                    }
                    ui.heading(tr("Outgoing", "Исходящие"));
                    for f in people.outgoing {
                        ui.horizontal(|ui| {
                            ui.label(format!("#{}", f.user_id));
                            if ui.button(tr("Cancel", "Отменить")).clicked() {
                                action = Some(Request::FriendRemove(f.user_id));
                            }
                        });
                    }
                    ui.heading(tr("Blocked", "Заблокированные"));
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
    fn settings_ui(&mut self, ctx: &egui::Context) {
        let mut open = self.settings;
        egui::Window::new(tr("Settings", "Настройки")).id(egui::Id::new("settings-window")).open(&mut open).collapsible(false).resizable(true).default_width(500.0).default_height(550.0).show(ctx,|ui| {
            let p=Palette::get(ui);
            egui::ScrollArea::vertical().max_height((ctx.screen_rect().height()-110.0).max(300.0)).show(ui,|ui| {
                ui.heading(tr("Appearance", "Внешний вид"));
                self.language_ui(ui);
                {let mut prefs=self.prefs.lock().unwrap_or_else(|e|e.into_inner()); let mut dark=prefs.dark_theme;
                    if ui.checkbox(&mut dark,tr("Dark theme","Тёмная тема")).changed(){prefs.dark_theme=dark;theme::install(ctx,dark);}
                }
                ui.separator();ui.heading(tr("Privacy and session","Приватность и сессия"));
                theme::muted(ui,tr("Text is readable by your server. Remote transport uses TLS; there is no end-to-end encryption.","Текст доступен вашему серверу. Удалённое подключение использует TLS; сквозного шифрования нет."));
                ui.checkbox(&mut self.show_session,tr("Reveal session token","Показать токен сессии"));
                if let Some(token)=&self.token {
                    if self.show_session{ui.label(token);}
                    if ui.button(tr("Copy private token","Скопировать личный токен")).clicked(){ui.ctx().copy_text(token.clone());self.notice="Token copied; keep it private".into();}}
                ui.separator();ui.heading(tr("Updates","Обновления"));
                self.update.ui(ui);
                self.prefs.lock().unwrap_or_else(|e|e.into_inner()).check_updates_on_startup=self.update.startup_check();
                ui.separator();ui.heading(tr("Voice and capture","Голос и захват"));
                theme::muted(ui,tr("Experimental media. A preview stays local until you explicitly choose Share.","Экспериментальная поддержка медиа. Предпросмотр остаётся локальным, пока вы явно не выберете трансляцию."));
                key_settings::key_settings(ui,&self.prefs);
                #[cfg(feature="voice")] {self.voice.settings(ui); self.peer.settings(ui);}
                self.platform.ui(ui);
                self.platform.hud_settings(ui,&self.prefs);
                #[cfg(feature="voice")] {if let Some(id)=self.call_space{ui.label(format!("{}: {} (#{id})",tr("Screen destination","Получатель трансляции"),self.call_label));}self.voice.share_controls(ui,&self.platform);}
                ui.separator();if ui.add(egui::Button::new(RichText::new(tr("Disconnect","Отключиться")).color(p.danger))).clicked(){self.reset();}
            });
        });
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
    #[cfg(all(feature = "managed", not(feature = "voice")))]
    fn persist_egui_memory(&self) -> bool {
        false
    }
    fn save(&mut self, storage: &mut dyn eframe::Storage) {
        // In the managed build, only a valid, activated session can write its
        // private preferences. A blocked candidate must not save before activation.
        #[cfg(all(feature = "managed", not(feature = "voice")))]
        if !self.managed.as_ref().is_some_and(|m| {
            let s = m.snapshot();
            s.safe_paths && s.active
        }) {
            return;
        }
        if let Ok(p) = self.prefs.lock() {
            eframe::set_value(storage, "relayhush-preferences-v1", &*p);
        }
    }
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        let selected_language = self
            .prefs
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .language;
        set_language(selected_language);
        #[cfg(all(feature = "managed", not(feature = "voice")))]
        {
            if self.managed_probe_required
                && !self.managed.as_ref().is_some_and(|m| m.snapshot().active)
            {
                // No network/update tick, input controls, session requests or capture
                // actions until the stable manager explicitly activates this candidate.
                egui::CentralPanel::default().show(ctx,|ui|{
                    ui.add_space((ui.available_height()*0.32).min(180.0));
                    ui.vertical_centered(|ui|{
                        theme::mark(ui,66.0);ui.add_space(16.0);
                        ui.label(RichText::new(tr("Checking new version…","Проверка новой версии…")).size(24.0).strong());
                        ui.add_space(8.0);
                        if let Some(manager)=&self.managed {let s=manager.snapshot();if let Some(error)=s.error{ui.label(managed_ui::error_text(error));}else{ui.spinner();theme::muted(ui,tr("Waiting for the manager to activate the verified candidate.","Ожидание активации проверенного клиента менеджером."));}}else{ui.label(tr("The managed session is invalid. Return to the manager.","Сессия менеджера недействительна. Вернитесь в менеджер."));}
                    });
                });
                if let Some(manager) = &self.managed {
                    manager.first_probe_frame();
                }
                return;
            }
            if let Some(manager) = &self.managed
                && manager.take_close()
            {
                if !self.control.busy() && !self.update.is_busy() {
                    ctx.send_viewport_cmd(egui::ViewportCommand::Close);
                    return;
                }
                // Never defer a close command while a different operation is
                // underway; manager times out and leaves the old slot active.
                self.notice=tr("Cannot close safely while an operation is active. The manager must retry.","Нельзя безопасно закрыть клиент во время операции. Менеджер должен повторить попытку.").into();
            }
        }
        self.update.tick(ctx);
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
        let p = Palette::from_dark(ctx.style().visuals.dark_mode);
        egui::TopBottomPanel::top("app-header")
            .frame(
                egui::Frame::new()
                    .fill(p.rail)
                    .inner_margin(egui::Margin::symmetric(16, 10)),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    theme::mark(ui, 32.0);
                    ui.label(RichText::new("Relayhush").size(21.0).strong());
                    ui.add_space(12.0);
                    if ui.available_width() > 430.0 {
                        ui.label(
                            RichText::new(tr("PRIVATE WORKSPACE", "ПРИВАТНОЕ ПРОСТРАНСТВО"))
                                .size(11.0)
                                .color(p.muted),
                        );
                    }
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if ui.button(tr("Settings", "Настройки")).clicked() {
                            self.settings = true;
                        }
                        self.language_ui(ui);
                        if let Some(a) = &self.account {
                            theme::avatar(ui, &a.name, a.user_id, 30.0);
                        }
                        if self.control.busy() {
                            ui.spinner();
                        }
                    });
                });
                self.update.banner(ui);
            });
        egui::TopBottomPanel::bottom("call-dock")
            .frame(
                egui::Frame::new()
                    .fill(p.rail)
                    .inner_margin(egui::Margin::symmetric(14, 8)),
            )
            .show(ctx, |ui| {
                ui.horizontal_wrapped(|ui| {
                    theme::status_dot(ui, p.accent);
                    ui.label(
                        RichText::new(tr("TEXT READY", "ТЕКСТОВЫЙ ЧАТ"))
                            .size(12.0)
                            .strong()
                            .color(p.accent),
                    );
                    #[cfg(not(feature = "voice"))]
                    theme::muted(
                        ui,
                        tr(
                            "Voice not included in this build",
                            "Голос недоступен в этой сборке",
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
                        self.peer.bar(ui);
                        if self.call_space.is_some() {
                            if ui.button(tr("Leave voice", "Выйти из звонка")).clicked()
                            {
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
                                    theme::primary(tr("Join voice • SFU", "Голос • SFU"), p),
                                )
                                .clicked()
                            {
                                self.begin_call(id);
                            }
                            if ui
                                .add_enabled(
                                    !self.control.busy(),
                                    egui::Button::new(tr("Join private peer", "Приватный P2P")),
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
                });
                if !self.notice.is_empty() {
                    ui.add_space(3.0);
                    ui.label(
                        RichText::new(localized_notice(&self.notice))
                            .color(p.muted)
                            .size(12.0),
                    );
                }
            });
        egui::SidePanel::left("space-rail")
            .resizable(false)
            .exact_width(74.0)
            .frame(
                egui::Frame::new()
                    .fill(p.rail)
                    .inner_margin(egui::Margin::symmetric(10, 12)),
            )
            .show(ctx, |ui| {
                theme::caption(ui, tr("SPACES", "ГРУППЫ"));
                ui.add_space(5.0);
                let current = self.parent_space.or(self.selected);
                let mut selected = None;
                egui::ScrollArea::vertical()
                    .id_salt("rail-scroll")
                    .max_height((ui.available_height() - 132.0).max(68.0))
                    .show(ui, |ui| {
                        for space in self.spaces.iter().filter(|s| !s.is_dm()) {
                            let active = current == Some(space.id);
                            let b = egui::Button::new(
                                RichText::new(theme::initials(&space.name))
                                    .size(17.0)
                                    .strong()
                                    .color(if active { p.accent } else { p.text }),
                            )
                            .min_size(Vec2::new(50.0, 48.0))
                            .fill(if active { p.selected } else { p.raised })
                            .stroke(egui::Stroke::new(
                                1.0_f32,
                                if active { p.accent } else { p.border },
                            ))
                            .corner_radius(13);
                            if ui.add(b).on_hover_text(&space.name).clicked() {
                                selected = Some(space.id);
                            }
                        }
                        if self.spaces.iter().all(Space::is_dm) {
                            theme::muted(ui, "—");
                        }
                    });
                if let Some(id) = selected {
                    self.select(id);
                }
                ui.add_space(8.0);
                ui.separator();
                ui.add_space(4.0);
                if ui
                    .add_enabled(
                        !self.control.busy(),
                        egui::Button::new(RichText::new("+").size(23.0).color(p.accent))
                            .min_size(Vec2::new(50.0, 42.0)),
                    )
                    .on_hover_text(tr("Create or join a space", "Создать пространство"))
                    .clicked()
                {
                    self.dialog = Some(SpaceDialog::Create);
                }
                if ui
                    .add(
                        egui::Button::new(RichText::new(tr("Join", "Вход")).size(12.0))
                            .min_size(Vec2::new(50.0, 36.0))
                            .truncate(),
                    )
                    .on_hover_text(tr("Join by invitation", "Войти по приглашению"))
                    .clicked()
                {
                    self.dialog = Some(SpaceDialog::Join);
                }
                ui.with_layout(egui::Layout::bottom_up(egui::Align::Center), |ui| {
                    if ui
                        .add(
                            egui::Button::new(RichText::new(tr("Sync", "Обн.")).size(12.0))
                                .min_size(Vec2::new(50.0, 34.0))
                                .truncate(),
                        )
                        .on_hover_text(tr("Refresh spaces", "Обновить пространства"))
                        .clicked()
                        && !self.control.busy()
                    {
                        self.start(Request::Spaces);
                    }
                });
            });
        egui::SidePanel::left("channels-sidebar")
            .resizable(true)
            .default_width(228.0)
            .width_range(180.0..=300.0)
            .frame(egui::Frame::new().fill(p.panel).inner_margin(14))
            .show(ctx, |ui| {
                let mut selected = None;
                let content_height = (ui.available_height() - 112.0).max(56.0);
                egui::ScrollArea::vertical()
                    .id_salt("channel-dm-navigation")
                    .auto_shrink([false, false])
                    .max_height(content_height)
                    .show(ui, |ui| {
                        if let Some(id) = self.parent_space {
                            let root = self.current_name(id);
                            theme::caption(ui, tr("CURRENT SPACE", "ТЕКУЩЕЕ ПРОСТРАНСТВО"));
                            ui.add(
                                egui::Label::new(RichText::new(&root).size(19.0).strong())
                                    .truncate(),
                            )
                            .on_hover_text(&root);
                            ui.horizontal(|ui| {
                                if ui
                                    .add_enabled(
                                        !self.control.busy(),
                                        theme::subtle(tr("Refresh", "Обновить")),
                                    )
                                    .clicked()
                                {
                                    self.start(Request::Channels(id));
                                }
                                if ui
                                    .add_enabled(
                                        !self.control.busy(),
                                        theme::subtle(tr("Invite", "Пригласить")),
                                    )
                                    .clicked()
                                {
                                    self.start(Request::Invite(id));
                                }
                            });
                            ui.separator();
                            ui.horizontal(|ui| {
                                theme::caption(ui, tr("CHANNELS", "КАНАЛЫ"));
                                ui.with_layout(
                                    egui::Layout::right_to_left(egui::Align::Center),
                                    |ui| {
                                        if ui
                                            .add(theme::subtle("+"))
                                            .on_hover_text(tr(
                                                "Create channel (owner only)",
                                                "Создать канал (владелец)",
                                            ))
                                            .clicked()
                                        {
                                            self.dialog = Some(SpaceDialog::Channel(id));
                                        }
                                    },
                                );
                            });
                            let row = |ui: &mut egui::Ui,
                                       id: i64,
                                       name: &str,
                                       active: bool,
                                       kind: &str| {
                                let t = format!("{kind}  {name}");
                                if ui
                                    .add(
                                        egui::Button::new(RichText::new(t).color(if active {
                                            p.accent
                                        } else {
                                            p.text
                                        }))
                                        .fill(if active { p.selected } else { p.panel })
                                        .stroke(egui::Stroke::new(
                                            if active { 1.0_f32 } else { 0.0_f32 },
                                            p.accent,
                                        ))
                                        .min_size(Vec2::new(ui.available_width(), 34.0))
                                        .truncate()
                                        .corner_radius(8),
                                    )
                                    .on_hover_text(name)
                                    .clicked()
                                {
                                    Some(id)
                                } else {
                                    None
                                }
                            };
                            if let Some(id) = row(
                                ui,
                                id,
                                tr("Space chat", "Чат пространства"),
                                self.selected == Some(id),
                                "#",
                            ) {
                                selected = Some(id);
                            }
                            {
                                for c in &self.channels {
                                    if let Some(id) = row(
                                        ui,
                                        c.id,
                                        &c.name,
                                        self.selected == Some(c.id),
                                        if c.is_voice() {
                                            tr("VOICE", "ГОЛОС")
                                        } else {
                                            "#"
                                        },
                                    ) {
                                        selected = Some(id);
                                    }
                                }
                                if self.channels.is_empty() {
                                    theme::muted(ui, tr("No channels yet", "Пока нет каналов"));
                                }
                            }
                        } else {
                            theme::caption(ui, tr("WORKSPACE", "РАБОЧАЯ ОБЛАСТЬ"));
                            ui.label(
                                RichText::new(tr("Your conversations", "Ваши разговоры"))
                                    .size(19.0)
                                    .strong(),
                            );
                            theme::muted(
                                ui,
                                tr(
                                    "Choose a space from the left rail.",
                                    "Выберите пространство слева.",
                                ),
                            );
                        }
                        ui.add_space(8.0);
                        ui.separator();
                        ui.add_space(4.0);
                        ui.horizontal(|ui| {
                            theme::caption(ui, tr("DIRECT MESSAGES", "ЛИЧНЫЕ ЧАТЫ"));
                            ui.with_layout(
                                egui::Layout::right_to_left(egui::Align::Center),
                                |ui| {
                                    if ui
                                        .add(theme::subtle("+"))
                                        .on_hover_text(tr(
                                            "Friends and private messages",
                                            "Друзья и личные сообщения",
                                        ))
                                        .clicked()
                                    {
                                        self.friends_open = true;
                                        if !self.control.busy() {
                                            self.start(Request::Friends);
                                        }
                                    }
                                },
                            );
                        });
                        {
                            for dm in self.spaces.iter().filter(|s| s.is_dm()) {
                                if ui
                                    .add(
                                        egui::Button::new(
                                            RichText::new(format!(
                                                "{}  {}",
                                                theme::initials(&dm.name),
                                                dm.name
                                            ))
                                            .color(
                                                if self.selected == Some(dm.id) {
                                                    p.accent
                                                } else {
                                                    p.text
                                                },
                                            ),
                                        )
                                        .fill(if self.selected == Some(dm.id) {
                                            p.selected
                                        } else {
                                            p.panel
                                        })
                                        .min_size(Vec2::new(ui.available_width(), 34.0))
                                        .truncate()
                                        .stroke(egui::Stroke::NONE),
                                    )
                                    .clicked()
                                {
                                    selected = Some(dm.id);
                                }
                            }
                            if self.spaces.iter().all(|s| !s.is_dm()) {
                                theme::muted(
                                    ui,
                                    tr("Start a private conversation", "Начните личный разговор"),
                                );
                            }
                        }
                    });
                if ui
                    .add(
                        egui::Button::new(tr("Friends & DMs", "Друзья и сообщения"))
                            .min_size(Vec2::new(ui.available_width(), 35.0)),
                    )
                    .clicked()
                {
                    self.friends_open = true;
                    if !self.control.busy() {
                        self.start(Request::Friends);
                    }
                }
                if let Some(id) = selected {
                    self.select(id);
                }
                ui.with_layout(egui::Layout::bottom_up(egui::Align::Min), |ui| {
                    ui.add_space(4.0);
                    if let Some(a) = &self.account {
                        ui.horizontal(|ui| {
                            theme::avatar(ui, &a.name, a.user_id, 36.0);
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
                    ui.separator();
                });
            });
        egui::CentralPanel::default().frame(egui::Frame::new().fill(p.bg).inner_margin(egui::Margin::symmetric(22,16))).show(ctx,|ui| {
            let Some(id)=self.selected else {
                ui.add_space((ui.available_height()*0.21).min(120.0));
                ui.vertical_centered(|ui|{
                    theme::mark(ui,76.0);ui.add_space(15.0);ui.label(RichText::new(tr("Make yourself at home","Добро пожаловать")).size(29.0).strong());
                    theme::muted(ui,tr("Create an invite-only space, or join friends using a private code.","Создайте приватное пространство или присоединитесь к друзьям по приглашению."));ui.add_space(15.0);
                    if ui.add(theme::primary(tr("Create a space","Создать пространство"),p).min_size(Vec2::new(184.0,40.0))).clicked(){self.dialog=Some(SpaceDialog::Create);}
                    if ui.add(theme::subtle(tr("Join with invitation","Войти по приглашению"))).clicked(){self.dialog=Some(SpaceDialog::Join);}
                });return;
            };
            let title=self.current_name(id);let invite_allowed=self.info(id).is_some_and(Space::can_invite);let messaging=self.can_message(id);
            ui.horizontal(|ui| {
                ui.allocate_ui_with_layout(Vec2::new((ui.available_width()-if invite_allowed{120.0}else{0.0}).max(100.0),0.0),egui::Layout::top_down(egui::Align::Min),|ui| {
                    theme::caption(ui,if self.info(id).is_some_and(Space::is_dm){tr("PRIVATE CONVERSATION","ЛИЧНЫЙ РАЗГОВОР")}else if messaging{tr("TEXT CHANNEL","ТЕКСТОВЫЙ КАНАЛ")}else{tr("VOICE CHANNEL","ГОЛОСОВОЙ КАНАЛ")});
                    ui.add(egui::Label::new(RichText::new(format!("{}  {title}",if messaging{"#"}else{""})).size(25.0).strong()).truncate()).on_hover_text(&title);
                });
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center),|ui|{if invite_allowed&&ui.add_enabled(!self.control.busy(),egui::Button::new(tr("Invite","Пригласить"))).clicked(){self.start(Request::Invite(id));}});
            });
            if let Some((code,destination))=&self.invite {egui::Frame::new().fill(p.selected).corner_radius(8).inner_margin(8).show(ui,|ui|{ui.horizontal_wrapped(|ui|{ui.label(format!("{}: {destination}",tr("Private invitation ready for","Приватное приглашение готово для")));if ui.button(tr("Copy code","Копировать код")).clicked(){ui.ctx().copy_text(code.clone());}});});}
            ui.separator();
            if !messaging {
                ui.add_space((ui.available_height()*0.18).min(90.0));ui.vertical_centered(|ui|{theme::mark(ui,70.0);ui.add_space(10.0);ui.label(RichText::new(tr("Voice room","Голосовая комната")).size(26.0).strong());theme::muted(ui,tr("Join with the voice controls below. Text belongs in a text channel.","Подключитесь через голосовые кнопки внизу. Для переписки выберите текстовый канал."));});return;
            }
            let remaining=(ui.available_height()-120.0).max(40.0);
            egui::ScrollArea::vertical().id_salt(("messages",id)).stick_to_bottom(true).auto_shrink([false,false]).max_height(remaining).show(ui,|ui|{
                ui.set_width(ui.available_width());ui.add_space(8.0);
                if self.messages.is_empty(){ui.add_space((remaining*0.15).min(70.0));ui.vertical_centered(|ui|{if self.control.busy(){ui.spinner();theme::muted(ui,tr("Loading conversation…","Загрузка переписки…"));}else{ui.label(RichText::new(tr("The beginning of a conversation","Начало разговора")).size(19.0).strong());theme::muted(ui,tr("Write the first message below.","Напишите первое сообщение внизу."));}});}
                for m in &self.messages {
                    ui.horizontal_top(|ui| {
                        theme::avatar(ui,&m.name,m.user_id,38.0);ui.vertical(|ui| {
                            ui.horizontal_wrapped(|ui|{ui.label(RichText::new(&m.name).strong().color(p.text));let minute=m.created_at.div_euclid(60).rem_euclid(1440);ui.label(RichText::new(format!("{:02}:{:02} UTC",minute/60,minute%60)).size(11.0).color(p.muted));});
                            ui.add(egui::Label::new(RichText::new(&m.text).size(15.0).color(p.text)).wrap());
                        });
                    });ui.add_space(9.0);
                }
            });
            ui.add_space(4.0);
            let editor_id=egui::Id::new(("composer-field",id));
            let focused=ui.memory(|m|m.has_focus(editor_id));
            egui::Frame::new().fill(p.panel).stroke(egui::Stroke::new(if focused{1.5_f32}else{1.0_f32},if focused{p.accent}else{p.border})).corner_radius(10).inner_margin(egui::Margin::symmetric(12,9)).show(ui,|ui|{
                let mut send_key=false;
                if focused {ui.input_mut(|input|input.events.retain(|event|{
                    if let egui::Event::Key{key:egui::Key::Enter,pressed:true,modifiers,..}=event
                        && theme::composer_action(true,modifiers.shift,modifiers.ctrl||modifiers.command,modifiers.alt)==theme::ComposerAction::Send {send_key=true;return false;}
                    true
                }));}
                let sending=matches!(self.pending_request,Some(Request::Send(..)))&&self.control.busy();
                ui.add_enabled(!sending,egui::TextEdit::multiline(&mut self.draft).id(editor_id).hint_text(tr("Write a message…","Напишите сообщение…")).desired_rows(2).desired_width(f32::INFINITY).margin(egui::Margin::symmetric(8,6)).frame(false).return_key(egui::KeyboardShortcut::new(egui::Modifiers::SHIFT,egui::Key::Enter)));
                ui.horizontal(|ui|{
                    if self.draft.len()>4000{ui.colored_label(p.danger,tr("Message exceeds 4000 bytes","Сообщение превышает 4000 байт"));}
                    else if ui.available_width()>250.0{theme::muted(ui,tr("Enter to send · Shift + Enter for a new line","Enter — отправить · Shift + Enter — новая строка"));}
                    let enabled=theme::sendable(&self.draft,self.control.busy());
                    if send_key&&theme::blocked_by_request(&self.draft,self.control.busy()){self.notice="Wait for active network request".into();}
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center),|ui|{if ui.add_enabled(enabled,theme::primary(tr("Send","Отправить"),p).min_size(Vec2::new(90.0,34.0))).clicked()||(enabled&&send_key){self.start(Request::Send(id,self.draft.clone()));}});
                });
            });
        });
        if self.dialog.is_some() {
            self.dialog_ui(ctx);
        }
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
        return Ok(());
    }
    #[cfg(all(feature = "managed", not(feature = "voice")))]
    let managed_spec =
        managed_ui::from_env().map_err(|err| eframe::Error::AppCreation(Box::new(err)))?;
    // This local is intentionally outside the App: eframe may save preferences
    // while destructing the app and renderer. A crash releases the OS handle.
    #[cfg(all(feature = "managed", not(feature = "voice"), windows))]
    let _generation_writer = managed_spec
        .as_ref()
        .map(|session| session.acquire_writer_lock())
        .transpose()
        .map_err(|err| eframe::Error::AppCreation(Box::new(err)))?;
    let options = eframe::NativeOptions {
        #[cfg(all(feature = "managed", not(feature = "voice")))]
        persistence_path: managed_spec
            .as_ref()
            .map(|session| session.prefs_path().to_path_buf()),
        #[cfg(all(feature = "managed", not(feature = "voice")))]
        persist_window: false,
        viewport: egui::ViewportBuilder::default()
            .with_inner_size([1180., 760.])
            .with_min_inner_size([760., 520.])
            .with_title("Relayhush"),
        vsync: true,
        ..Default::default()
    };
    eframe::run_native(
        "Relayhush",
        options,
        Box::new(move |cc| {
            #[cfg(all(feature = "managed", not(feature = "voice")))]
            let app = App::new(cc, managed_spec);
            #[cfg(not(all(feature = "managed", not(feature = "voice"))))]
            let app = App::new(cc);
            Ok(Box::new(app))
        }),
    )
}

#[cfg(test)]
mod main_ui_tests {
    use super::*;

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
