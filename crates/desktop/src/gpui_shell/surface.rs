use super::*;
use gpui::{AnyElement, ClickEvent, Div, FontWeight, Role, Stateful, svg};
fn icon(name: &'static str, color: u32, size_: f32) -> impl IntoElement {
    svg()
        .path(name)
        .size(px(size_))
        .text_color(rgb(color))
        .flex_none()
}
fn fine(label: impl Into<SharedString>, p: Colors) -> Div {
    div()
        .text_size(px(13.))
        .line_height(px(19.))
        .text_color(rgb(p.subtle))
        .child(label.into())
}
fn heading(label: impl Into<SharedString>, sz: f32) -> Stateful<Div> {
    let label = label.into();
    div()
        .id(label.clone())
        .role(Role::Heading)
        .font_weight(FontWeight::SEMIBOLD)
        .text_size(px(sz))
        .line_height(px(sz + 7.))
        .child(label)
}
fn initial(name: &str) -> String {
    name.trim()
        .chars()
        .next()
        .unwrap_or('?')
        .to_uppercase()
        .collect()
}
fn avatar(
    name: &str,
    width: f32,
    p: Colors,
    picture: Option<std::sync::Arc<gpui::RenderImage>>,
) -> Div {
    let circle = div()
        .overflow_hidden()
        .size(px(width))
        .flex_none()
        .rounded(px(width / 2.))
        .flex()
        .items_center()
        .justify_center()
        .bg(rgb(p.hover))
        .text_color(rgb(p.text))
        .text_size(px((width * 0.42).round()))
        .font_weight(FontWeight::SEMIBOLD);
    if let Some(image) = picture {
        circle.child(
            gpui::img(image)
                .size_full()
                .object_fit(gpui::ObjectFit::Cover),
        )
    } else {
        circle.child(initial(name))
    }
}
fn btn(
    id: impl Into<SharedString>,
    label: impl Into<SharedString>,
    glyph: Option<&'static str>,
    intent: Intent,
    p: Colors,
    cx: &mut Context<Shell>,
    look: Look,
) -> Stateful<Div> {
    let label = label.into();
    let fg = match look {
        Look::Primary => p.on_accent,
        Look::Danger => p.danger,
        _ => p.text,
    };
    let mut b = div()
        .id(id.into())
        .focusable()
        .tab_stop(true)
        .role(Role::Button)
        .aria_label(label.clone())
        .flex()
        .items_center()
        .gap(px(8.))
        .h(px(36.))
        .min_w(px(34.))
        .px(px(10.))
        .rounded(px(7.))
        .border_1()
        .border_color(gpui::transparent_black())
        .text_size(px(14.))
        .line_height(px(20.))
        .text_color(rgb(fg))
        .cursor_pointer()
        .focus_visible(move |s| s.border_color(rgb(p.accent)))
        .on_click(cx.listener(move |s, _: &ClickEvent, w, c| s.action(intent.clone(), w, c)));
    b = match look {
        Look::Primary => b
            .bg(rgb(p.accent))
            .font_weight(FontWeight::SEMIBOLD)
            .hover(|s| s.opacity(0.90))
            .active(|s| s.opacity(0.80)),
        Look::Selected => b
            .aria_selected(true)
            .bg(rgb(p.hover))
            .font_weight(FontWeight::SEMIBOLD),
        _ => b
            .hover(move |s| s.bg(rgb(p.hover)))
            .active(move |s| s.bg(rgb(p.line))),
    };
    if let Some(g) = glyph {
        b = b.child(icon(g, fg, 17.));
    }
    if !matches!(look, Look::Symbol) {
        b = b.child(div().truncate().child(label))
    }
    b
}
#[derive(Copy, Clone)]
enum Look {
    Plain,
    Primary,
    Selected,
    Symbol,
    Danger,
}
impl Shell {
    fn signin(&self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        let source = self.origin.read(cx).value().trim();
        let dest = SignInDestination::parse(source);
        let is_invite = matches!(&dest, Ok(SignInDestination::Invite(_)));
        let eligible = (is_invite || self.advanced && dest.is_ok())
            && !self.name.read(cx).value().trim().is_empty()
            && !self.session.control.busy()
            && !self.session.vault.busy();
        let mut form = div()
            .w_full()
            .max_w(px(456.))
            .flex()
            .flex_col()
            .gap(px(10.))
            .child(heading(tr("Join your group", "Войти к своим"), 32.))
            .child(fine(
                tr(
                    "Paste the invitation your friend sent you.",
                    "Вставьте приглашение, которое прислал друг.",
                ),
                p,
            ))
            .child(
                div()
                    .mt(px(18.))
                    .child(tr("Invitation link", "Ссылка-приглашение")),
            )
            .child(self.origin.clone());
        if !source.is_empty() {
            form = form.child(match &dest {
                Ok(d) => fine(
                    format!("{} {}", tr("Server:", "Сервер:"), d.endpoint().origin()),
                    p,
                ),
                Err(e) => fine(localized_notice(e), p).text_color(rgb(p.danger)),
            });
        }
        form = form
            .child(div().mt(px(8.)).child(tr("Display name", "Имя в чате")))
            .child(self.name.clone());
        if self.session.vault.available() {
            form = form.child(btn(
                "remember",
                if self.session.remember_after_login {
                    tr("Remember this login: on", "Запомнить вход: да")
                } else {
                    tr("Remember this login: off", "Запомнить вход: нет")
                },
                None,
                Intent::Remember,
                p,
                cx,
                Look::Plain,
            ));
        }
        let caption = tr("Join group", "Войти в группу");
        form = form.child(if eligible {
            btn(
                "enter",
                caption,
                Some("join"),
                Intent::NewAccount,
                p,
                cx,
                Look::Primary,
            )
            .into_any_element()
        } else {
            div()
                .id("join-unavailable")
                .role(Role::Button)
                .aria_label(caption)
                .h(px(36.))
                .px(px(12.))
                .rounded(px(7.))
                .flex()
                .items_center()
                .bg(rgb(p.hover))
                .text_color(rgb(p.subtle))
                .child(caption)
                .into_any_element()
        });
        if let Some(origin) = self.session.remembered_origin.as_ref() {
            form = form.child(btn(
                "recall",
                format!("{} {origin}", tr("Continue on", "Продолжить на")),
                None,
                Intent::Recall,
                p,
                cx,
                Look::Plain,
            ));
        }
        let advanced = self.advanced;
        form = form.child(
            div()
                .id("server-options")
                .role(Role::Button)
                .aria_label(tr("Other sign-in options", "Другие способы входа"))
                .focusable()
                .tab_stop(true)
                .cursor_pointer()
                .py(px(8.))
                .text_size(px(13.))
                .text_color(rgb(p.subtle))
                .focus_visible(move |s| s.text_color(rgb(p.accent)))
                .on_click(cx.listener(|s, _, _, cx| {
                    s.advanced = !s.advanced;
                    cx.notify();
                }))
                .child(if advanced {
                    tr("Hide other options", "Скрыть другие способы входа")
                } else {
                    tr("Other sign-in options", "Другие способы входа")
                }),
        );
        if advanced {
            form=form.child(fine(tr("For an existing account, enter its server address and copy your own recovery key before pressing the button.","Для существующего аккаунта укажите адрес его сервера. Сначала скопируйте личный ключ, затем нажмите кнопку."),p)).child(btn("recover",tr("Sign in with copied key","Войти с ключом из буфера"),None,Intent::Recover,p,cx,Look::Plain));
        }
        if self.session.control.busy() || self.session.vault.busy() {
            form = form.child(fine(tr("Connecting…", "Подключение…"), p));
        }
        if !self.session.notice.is_empty() {
            form = form
                .child(fine(localized_notice(&self.session.notice), p).text_color(rgb(p.danger)));
        }
        div()
            .id("sign-in-scroll")
            .flex_1()
            .min_h_0()
            .overflow_y_scroll()
            .child(
                div()
                    .size_full()
                    .min_h(px(420.))
                    .flex()
                    .justify_center()
                    .items_center()
                    .p(px(24.))
                    .child(form),
            )
            .into_any_element()
    }
    fn rail(&self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        let mut items = div()
            .flex()
            .flex_col()
            .items_center()
            .gap(px(8.))
            .child(btn(
                "home",
                tr("Contacts", "Контакты"),
                Some("people"),
                Intent::Pane(Pane::Contacts),
                p,
                cx,
                Look::Symbol,
            ));
        for s in self.session.spaces.iter().filter(|s| s.can_invite()) {
            let id = s.id;
            let selected = self.session.parent_space == Some(id);
            items = items.child(
                div()
                    .id(("server", id as usize))
                    .role(Role::Button)
                    .aria_label(s.name.clone())
                    .focusable()
                    .tab_stop(true)
                    .cursor_pointer()
                    .size(px(42.))
                    .flex()
                    .justify_center()
                    .items_center()
                    .rounded(px(if selected { 12. } else { 18. }))
                    .border_1()
                    .border_color(rgb(if selected { p.accent } else { p.hover }))
                    .bg(rgb(if selected { p.canvas } else { p.hover }))
                    .text_color(rgb(if selected { p.accent } else { p.text }))
                    .font_weight(FontWeight::SEMIBOLD)
                    .hover(move |e| e.bg(rgb(p.field)))
                    .focus_visible(move |e| e.border_color(rgb(p.accent)))
                    .on_click(cx.listener(move |s, _, w, c| s.action(Intent::Room(id), w, c)))
                    .child(initial(&s.name)),
            );
        }
        items = items.child(btn(
            "new-space",
            tr("Create group", "Создать группу"),
            Some("plus"),
            Intent::Pane(Pane::Create),
            p,
            cx,
            Look::Symbol,
        ));
        div()
            .id("space-rail")
            .w(px(64.))
            .h_full()
            .flex_none()
            .flex()
            .flex_col()
            .items_center()
            .bg(rgb(p.rail))
            .pt(px(16.))
            .pb(px(10.))
            .child(
                items
                    .id("rail-scroll")
                    .flex_1()
                    .min_h_0()
                    .overflow_y_scroll(),
            )
            .child(btn(
                "open-settings",
                tr("Settings", "Настройки"),
                Some("settings"),
                Intent::Pane(Pane::Settings),
                p,
                cx,
                Look::Symbol,
            ))
            .into_any_element()
    }
    fn navigation(&self, full: bool, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        let room = self
            .session
            .parent_space
            .and_then(|id| self.session.info(id));
        let title = room
            .map(|r| r.name.clone())
            .unwrap_or_else(|| tr("Conversations", "Разговоры").into());
        let mut list = div().flex().flex_col().gap(px(4.));
        if let Some(r) = room {
            list = list.child(btn(
                "room-lobby",
                tr("Group chat", "Чат группы"),
                Some("chat"),
                Intent::Room(r.id),
                p,
                cx,
                if self.session.selected == Some(r.id) {
                    Look::Selected
                } else {
                    Look::Plain
                },
            ));
        }
        for (voice, caption) in [
            (false, tr("Text channels", "Текстовые каналы")),
            (true, tr("Voice channels", "Голосовые каналы")),
        ] {
            let channels: Vec<_> = self
                .session
                .channels
                .iter()
                .filter(|s| s.is_voice() == voice)
                .collect();
            if !channels.is_empty() {
                list = list.child(fine(caption, p).mt(px(14.)).px(px(8.)));
            }
            for ch in channels {
                list = list.child(btn(
                    format!("channel-{}", ch.id),
                    ch.name.clone(),
                    Some(if voice { "voice" } else { "room" }),
                    Intent::Room(ch.id),
                    p,
                    cx,
                    if self.session.selected == Some(ch.id) {
                        Look::Selected
                    } else {
                        Look::Plain
                    },
                ));
            }
        }
        let dms: Vec<_> = self.session.spaces.iter().filter(|s| s.is_dm()).collect();
        if !dms.is_empty() {
            list = list.child(
                fine(tr("Direct messages", "Личные сообщения"), p)
                    .mt(px(14.))
                    .px(px(8.)),
            );
        }
        for ch in dms {
            list = list.child(btn(
                format!("dm-{}", ch.id),
                ch.name.clone(),
                Some("chat"),
                Intent::Room(ch.id),
                p,
                cx,
                if self.session.selected == Some(ch.id) {
                    Look::Selected
                } else {
                    Look::Plain
                },
            ));
        }
        if room.is_none() && self.session.spaces.is_empty() {
            list = list.child(
                fine(
                    tr(
                        "No groups yet. Join with an invitation.",
                        "Пока нет групп. Войдите по приглашению.",
                    ),
                    p,
                )
                .px(px(8.)),
            );
        }
        list = list.child(btn(
            "join-other",
            tr("Join by invitation", "Войти по приглашению"),
            Some("join"),
            Intent::Pane(Pane::Join),
            p,
            cx,
            Look::Plain,
        ));
        let mut panel = div()
            .h_full()
            .when(full, |e| e.flex_1().min_w_0())
            .when(!full, |e| e.w(px(226.)).min_w(px(195.)))
            .flex()
            .flex_col()
            .bg(rgb(p.nav))
            .border_r_1()
            .border_color(rgb(p.line))
            .child(
                div()
                    .h(px(56.))
                    .flex_none()
                    .px(px(16.))
                    .flex()
                    .items_center()
                    .child(heading(title, 17.).truncate())
                    .when(full, |e| {
                        e.child(div().flex_1()).child(btn(
                            "close-channels",
                            tr("Back to chat", "В чат"),
                            Some("chat"),
                            Intent::Nav,
                            p,
                            cx,
                            Look::Plain,
                        ))
                    }),
            )
            .child(
                list.id("channels-scroll")
                    .flex_1()
                    .min_h_0()
                    .overflow_y_scroll()
                    .px(px(8.)),
            );
        if let Some(a) = self.session.account.as_ref() {
            panel = panel.child(
                div()
                    .h(px(58.))
                    .flex_none()
                    .flex()
                    .items_center()
                    .gap(px(8.))
                    .px(px(12.))
                    .border_t_1()
                    .border_color(rgb(p.line))
                    .child(avatar(
                        &a.name,
                        32.,
                        p,
                        self.session.avatars.shell_picture(a.user_id),
                    ))
                    .child(
                        div()
                            .min_w_0()
                            .child(div().truncate().child(a.name.clone()))
                            .child(fine(format!("#{}", a.user_id), p)),
                    ),
            );
        }
        panel.into_any_element()
    }
    fn content(&mut self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        if self.session.account.is_none() && !matches!(self.pane, Pane::Settings | Pane::Updates) {
            return self.signin(p, cx);
        }
        let head = match self.pane {
            Pane::Conversation => self
                .session
                .selected
                .map(|id| self.session.current_name(id))
                .unwrap_or_else(|| tr("Conversations", "Разговоры").into()),
            #[cfg(feature = "voice")]
            Pane::Participants => tr("Voice participants", "Участники звонка").into(),
            #[cfg(feature = "voice")]
            Pane::Audio => tr("Voice and audio", "Микрофон и звук").into(),
            Pane::Contacts => tr("Contacts", "Контакты").into(),
            Pane::Settings => tr("Settings", "Настройки").into(),
            Pane::Screen => tr("Share your screen", "Демонстрация экрана").into(),
            Pane::Updates => tr("Updates", "Обновления").into(),
            Pane::Create => tr("Create a group", "Создать группу").into(),
            Pane::Join => tr("Join a group", "Войти в группу").into(),
            Pane::AddFriend => tr("Add a friend", "Добавить друга").into(),
        };
        let mut header = div()
            .h(px(56.))
            .flex_none()
            .px(px(16.))
            .flex()
            .items_center()
            .gap(px(8.))
            .border_b_1()
            .border_color(rgb(p.line));
        if self.session.account.is_some() {
            header = header.child(btn(
                "show-channels",
                tr("Channels", "Каналы"),
                Some("menu"),
                Intent::Nav,
                p,
                cx,
                Look::Symbol,
            ));
        }
        header = header.child(heading(head, 18.).truncate().flex_1());
        if self.pane != Pane::Conversation {
            header = header.child(btn(
                "go-back",
                tr("Back", "Назад"),
                Some("back"),
                Intent::Pane(Pane::Conversation),
                p,
                cx,
                Look::Symbol,
            ));
        } else if self.session.parent_space.is_some() {
            header = header.child(if self.session.invite.is_some() {
                btn(
                    "copy-invite",
                    tr("Copy invitation", "Скопировать ссылку"),
                    Some("people"),
                    Intent::CopyInvite,
                    p,
                    cx,
                    Look::Plain,
                )
            } else {
                btn(
                    "invite",
                    tr("Invite", "Пригласить"),
                    Some("people"),
                    Intent::CreateInvite,
                    p,
                    cx,
                    Look::Plain,
                )
            });
        }
        let mut body = div()
            .flex_1()
            .min_w_0()
            .min_h_0()
            .h_full()
            .flex()
            .flex_col()
            .child(header);
        match self.pane {
            Pane::Conversation => {
                body = body.child(self.chat(p, cx));
            }
            #[cfg(feature = "voice")]
            Pane::Participants => {
                body = body.child(self.participants(p, cx));
            }
            #[cfg(feature = "voice")]
            Pane::Audio => {
                body = body.child(self.audio_devices(p, cx));
            }
            Pane::Contacts => {
                let mut list = div().flex().flex_col().gap(px(8.)).p(px(20.)).child(btn(
                    "add-friend",
                    tr("Add a friend", "Добавить друга"),
                    Some("plus"),
                    Intent::Pane(Pane::AddFriend),
                    p,
                    cx,
                    Look::Plain,
                ));
                for f in &self.session.friends.friends {
                    list = list.child(
                        div()
                            .flex()
                            .items_center()
                            .gap(px(8.))
                            .child(avatar(
                                &f.name,
                                32.,
                                p,
                                self.session.avatars.shell_picture(f.user_id),
                            ))
                            .child(btn(
                                format!("friend-{}", f.user_id),
                                f.name.clone(),
                                Some("chat"),
                                Intent::OpenDm(f.user_id),
                                p,
                                cx,
                                Look::Plain,
                            )),
                    );
                }
                for f in &self.session.friends.incoming {
                    list = list.child(
                        div()
                            .flex()
                            .items_center()
                            .gap(px(8.))
                            .child(f.name.clone())
                            .child(btn(
                                format!("accept-{}", f.user_id),
                                tr("Accept", "Принять"),
                                None,
                                Intent::Respond(f.user_id, true),
                                p,
                                cx,
                                Look::Plain,
                            ))
                            .child(btn(
                                format!("decline-{}", f.user_id),
                                tr("Decline", "Отклонить"),
                                None,
                                Intent::Respond(f.user_id, false),
                                p,
                                cx,
                                Look::Plain,
                            )),
                    );
                }
                body = body.child(list.id("people-scroll").overflow_y_scroll());
            }
            Pane::Settings => {
                body = body.child(self.settings(p, cx));
            }
            Pane::Updates => {
                body = body.child(self.updates(p, cx));
            }
            Pane::Screen => {
                body = body.child(self.screen(p, cx));
            }
            Pane::Create | Pane::Join | Pane::AddFriend => {
                let (s, b) = match self.pane {
                    Pane::Create => (tr("Group name", "Название группы"), tr("Create", "Создать")),
                    Pane::Join => (
                        tr("Invitation from this server", "Приглашение на этот сервер"),
                        tr("Join", "Войти"),
                    ),
                    _ => (
                        tr("Friend’s account number", "Номер аккаунта друга"),
                        tr("Send request", "Отправить заявку"),
                    ),
                };
                body = body.child(
                    div()
                        .p(px(24.))
                        .max_w(px(480.))
                        .flex()
                        .flex_col()
                        .gap(px(10.))
                        .child(s)
                        .child(self.form.clone())
                        .child(btn(
                            "confirm-form",
                            b,
                            None,
                            Intent::Submit,
                            p,
                            cx,
                            Look::Primary,
                        )),
                );
            }
        }
        if !self.session.notice.is_empty() {
            body = body.child(
                fine(localized_notice(&self.session.notice), p)
                    .px(px(16.))
                    .py(px(5.)),
            );
        }
        body.into_any_element()
    }
    fn chat(&self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        let mut body = div().flex_1().min_h_0().flex().flex_col();
        let Some(room) = self.session.selected else {
            return body
                .items_center()
                .justify_center()
                .gap(px(8.))
                .child(icon("chat", p.subtle, 28.))
                .child(heading(
                    tr("Choose a conversation", "Выберите разговор"),
                    20.,
                ))
                .child(fine(
                    tr(
                        "Your groups and friends are on the left.",
                        "Группы и друзья находятся слева.",
                    ),
                    p,
                ))
                .into_any_element();
        };
        let mut list = div()
            .id("messages")
            .flex_1()
            .min_h_0()
            .overflow_y_scroll()
            .p(px(20.))
            .flex()
            .flex_col()
            .gap(px(14.));
        if self.session.messages.is_empty() {
            list = list.child(fine(
                if self.session.can_message(room) {
                    tr("No messages yet.", "Сообщений пока нет.")
                } else {
                    tr(
                        "Join this channel to talk.",
                        "Войдите в канал, чтобы поговорить.",
                    )
                },
                p,
            ));
        }
        for m in &self.session.messages {
            let minutes = m.created_at.rem_euclid(86400) / 60;
            list = list.child(
                div()
                    .flex()
                    .items_start()
                    .gap(px(10.))
                    .child(avatar(
                        &m.name,
                        32.,
                        p,
                        self.session.avatars.shell_picture(m.user_id),
                    ))
                    .child(
                        div()
                            .min_w_0()
                            .flex_1()
                            .max_w(px(760.))
                            .child(
                                div()
                                    .flex()
                                    .items_center()
                                    .gap(px(8.))
                                    .child(
                                        div()
                                            .font_weight(FontWeight::SEMIBOLD)
                                            .child(m.name.clone()),
                                    )
                                    .child(fine(
                                        format!("{:02}:{:02} UTC", minutes / 60, minutes % 60),
                                        p,
                                    )),
                            )
                            .child(
                                div()
                                    .id(format!("message-text-{}", m.id))
                                    .role(Role::Paragraph)
                                    .aria_label(m.text.clone())
                                    .mt(px(2.))
                                    .line_height(px(22.))
                                    .child(m.text.clone()),
                            ),
                    ),
            );
        }
        body = body.child(list);
        if self.session.can_message(room) {
            body = body.child(
                div()
                    .flex_none()
                    .px(px(16.))
                    .py(px(12.))
                    .flex()
                    .items_center()
                    .gap(px(8.))
                    .child(div().flex_1().min_w_0().child(self.entry.clone()))
                    .child(btn(
                        "send",
                        tr("Send", "Отправить"),
                        Some("send"),
                        Intent::Submit,
                        p,
                        cx,
                        Look::Symbol,
                    )),
            );
        }
        body.into_any_element()
    }
    fn settings(&self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        let prefs = *self.session.prefs.lock().unwrap_or_else(|e| e.into_inner());
        let mut list = div()
            .id("options")
            .overflow_y_scroll()
            .p(px(20.))
            .flex()
            .flex_col()
            .gap(px(8.))
            .child(heading(tr("Appearance", "Оформление"), 20.))
            .child(btn(
                "language",
                format!(
                    "{}: {}",
                    tr("Language", "Язык"),
                    if prefs.language == Language::Russian {
                        "Русский"
                    } else {
                        "English"
                    }
                ),
                None,
                Intent::Language,
                p,
                cx,
                Look::Plain,
            ))
            .child(btn(
                "theme",
                format!(
                    "{}: {}",
                    tr("Theme", "Тема"),
                    if prefs.dark_theme {
                        tr("Dark", "Тёмная")
                    } else {
                        tr("Light", "Светлая")
                    }
                ),
                None,
                Intent::Theme,
                p,
                cx,
                Look::Plain,
            ))
            .child(btn(
                "motion",
                format!(
                    "{}: {}",
                    tr("Reduce motion", "Уменьшить движение"),
                    if prefs.reduce_motion {
                        tr("On", "Да")
                    } else {
                        tr("Off", "Нет")
                    }
                ),
                None,
                Intent::Motion,
                p,
                cx,
                Look::Plain,
            ))
            .child(heading(tr("Application", "Приложение"), 20.).mt(px(14.)))
            .child(btn(
                "updates",
                tr("Updates", "Обновления"),
                Some("download"),
                Intent::Pane(Pane::Updates),
                p,
                cx,
                Look::Plain,
            ));
        #[cfg(feature = "voice")]
        {
            list = list.child(btn(
                "voice-settings",
                tr("Voice and audio", "Микрофон и звук"),
                Some("headphones"),
                Intent::Pane(Pane::Audio),
                p,
                cx,
                Look::Plain,
            ));
        }
        list = list.child(heading(tr("Voice shortcuts", "Горячие клавиши"), 20.).mt(px(12.)));
        if cfg!(windows) {
            list = list.child(fine(
                tr(
                    "Global on Windows, even while playing.",
                    "В Windows работают и во время игры.",
                ),
                p,
            ));
        } else {
            list = list.child(fine(
                tr(
                    "Global shortcuts are available on Windows.",
                    "Глобальные сочетания доступны в Windows.",
                ),
                p,
            ));
        }
        for (i, key) in relayhush_desktop::HotkeyAction::ALL.into_iter().enumerate() {
            let caption = if self.capturing == Some(key) {
                tr(
                    "Press a combination · Esc to cancel · Delete to clear",
                    "Нажмите сочетание · Esc для отмены · Delete для сброса",
                )
                .to_string()
            } else {
                prefs
                    .hotkeys
                    .chord(key)
                    .map(|c| c.display())
                    .unwrap_or_else(|| tr("Not assigned", "Не назначено").into())
            };
            list = list.child(btn(
                format!("hotkey-{i}"),
                format!("{}: {caption}", key.localized_label()),
                None,
                Intent::CaptureKey(key),
                p,
                cx,
                Look::Plain,
            ));
        }
        if let Some(n) = &self.key_notice {
            list = list.child(fine(n.clone(), p).text_color(rgb(p.danger)));
        }
        list = list.child(btn(
            "call-sounds",
            format!(
                "{}: {}",
                tr("Call sounds", "Звуки звонка"),
                if prefs.call_feedback_sounds {
                    tr("On", "Вкл.")
                } else {
                    tr("Off", "Выкл.")
                }
            ),
            Some("voice"),
            Intent::Feedback,
            p,
            cx,
            Look::Plain,
        ));
        if let Some(account) = &self.session.account {
            let (file, valid, busy, notice) = self.session.avatars.shell_details();
            list = list
                .child(heading(tr("Profile photo", "Фото профиля"), 20.).mt(px(12.)))
                .child(avatar(
                    &account.name,
                    56.,
                    p,
                    self.session.avatars.shell_picture(account.user_id),
                ))
                .child(fine(
                    tr(
                        "PNG up to 2 MB. Visible to friends and shared group members.",
                        "PNG до 2 МБ. Видно друзьям и участникам общих групп.",
                    ),
                    p,
                ));
            if !busy {
                #[cfg(windows)]
                {
                    list = list.child(btn(
                        "pick-avatar",
                        tr("Choose a PNG…", "Выбрать PNG…"),
                        None,
                        Intent::AvatarPicker,
                        p,
                        cx,
                        Look::Plain,
                    ));
                }
                list = list.child(btn(
                    "paste-avatar",
                    tr("Paste local PNG path", "Вставить путь к PNG"),
                    None,
                    Intent::AvatarClipboard,
                    p,
                    cx,
                    Look::Plain,
                ));
                if valid && let Some(file) = file {
                    list = list.child(fine(file, p)).child(btn(
                        "apply-avatar",
                        tr("Upload this photo", "Загрузить это фото"),
                        None,
                        Intent::AvatarApply(false),
                        p,
                        cx,
                        Look::Primary,
                    ));
                }
                list = list.child(btn(
                    "remove-avatar",
                    tr("Remove my photo", "Удалить моё фото"),
                    None,
                    Intent::AvatarApply(true),
                    p,
                    cx,
                    Look::Plain,
                ));
            } else {
                list = list.child(fine(tr("Waiting for your photo…", "Ожидаем фото…"), p));
            }
            if let Some(n) = notice {
                list = list.child(fine(n, p));
            }
        }
        if self.session.account.is_some() {
            list = list
                .child(heading(tr("Account", "Аккаунт"), 20.).mt(px(14.)))
                .child(btn(
                    "copy-key",
                    tr(
                        "Copy my private recovery key",
                        "Скопировать личный ключ входа",
                    ),
                    None,
                    Intent::CopyToken,
                    p,
                    cx,
                    Look::Plain,
                ))
                .child(btn(
                    "sign-out",
                    tr("Sign out", "Выйти из аккаунта"),
                    None,
                    Intent::SignOut,
                    p,
                    cx,
                    Look::Danger,
                ));
        }
        if self.session.remembered_origin.is_some() {
            list = list.child(btn(
                "forget",
                tr("Forget saved login", "Забыть сохранённый вход"),
                None,
                Intent::Forget,
                p,
                cx,
                Look::Plain,
            ));
        }
        list.into_any_element()
    }
    fn updates(&self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        let (status, supported, offer, ready, busy) = self.session.update.shell_state();
        let mut l = div()
            .p(px(20.))
            .flex()
            .flex_col()
            .gap(px(8.))
            .child(fine(status, p));
        if supported {
            if busy {
                l = l.child(btn(
                    "cancel-update",
                    tr("Cancel", "Отмена"),
                    None,
                    Intent::CancelUpdate,
                    p,
                    cx,
                    Look::Plain,
                ));
            } else if ready {
                l = l
                    .child(btn(
                        "open-update",
                        tr(
                            "Open verified download",
                            "Открыть папку проверенной загрузки",
                        ),
                        None,
                        Intent::OpenUpdate,
                        p,
                        cx,
                        Look::Primary,
                    ))
                    .child(btn(
                        "discard-update",
                        tr("Discard download", "Удалить загрузку"),
                        None,
                        Intent::DiscardUpdate,
                        p,
                        cx,
                        Look::Plain,
                    ));
            } else if offer {
                l = l.child(btn(
                    "download",
                    tr("Download and verify", "Скачать и проверить"),
                    Some("download"),
                    Intent::GetUpdate,
                    p,
                    cx,
                    Look::Primary,
                ));
            } else {
                l = l.child(btn(
                    "check",
                    tr("Check for updates", "Проверить обновления"),
                    None,
                    Intent::CheckUpdates,
                    p,
                    cx,
                    Look::Plain,
                ));
            }
        }
        l.into_any_element()
    }
    fn dock(&self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        let mut row = div()
            .h(px(52.))
            .min_w_0()
            .flex_none()
            .px(px(12.))
            .flex()
            .items_center()
            .gap(px(6.))
            .bg(rgb(p.nav))
            .border_t_1()
            .border_color(rgb(p.line));
        #[cfg(feature = "voice")]
        {
            let s = &self.session;
            let active = s.call_space.is_some() || s.peer.active();
            let (mic, deaf, connected) = if s.peer.active() {
                s.peer.shell_state()
            } else {
                s.voice.shell_state()
            };
            if active {
                let title = if s.peer.active() {
                    &s.peer_label
                } else {
                    &s.call_label
                };
                row = row
                    .child(div().size(px(7.)).rounded_full().bg(rgb(if connected {
                        p.live
                    } else {
                        p.accent
                    })))
                    .child(div().flex_1().min_w_0().truncate().child(format!(
                        "{} · {title}",
                        if connected {
                            tr("Voice", "На связи")
                        } else {
                            tr("Connecting", "Соединение")
                        }
                    )));
                if connected {
                    row = row
                        .child(btn(
                            "mic",
                            if mic {
                                tr("Unmute microphone", "Включить микрофон")
                            } else {
                                tr("Mute microphone", "Выключить микрофон")
                            },
                            Some(if mic { "mic-off" } else { "mic" }),
                            Intent::Mic,
                            p,
                            cx,
                            Look::Symbol,
                        ))
                        .child(btn(
                            "deafen",
                            if deaf {
                                tr("Enable sound", "Включить звук")
                            } else {
                                tr("Deafen", "Выключить звук")
                            },
                            Some("headphones"),
                            Intent::Deafen,
                            p,
                            cx,
                            Look::Symbol,
                        ));
                    row = row.child(btn(
                        "participants",
                        tr("Participants and local audio", "Участники и громкость"),
                        Some("people"),
                        Intent::Pane(Pane::Participants),
                        p,
                        cx,
                        Look::Symbol,
                    ));
                    if s.call_space.is_some() {
                        row = row.child(btn(
                            "share",
                            tr("Share screen", "Демонстрация экрана"),
                            Some("screen"),
                            Intent::Pane(Pane::Screen),
                            p,
                            cx,
                            Look::Symbol,
                        ));
                    }
                }
                row = row.child(btn(
                    "leave",
                    tr("Leave call", "Завершить звонок"),
                    Some("leave"),
                    Intent::Leave,
                    p,
                    cx,
                    Look::Symbol,
                ));
            } else {
                row = row.child(fine(tr("Not in a call", "Вы не в звонке"), p).flex_1());
                if s.selected.is_some_and(|id| s.can_call(id)) {
                    row = row.child(btn(
                        "call",
                        tr("Join call", "Войти в звонок"),
                        Some("voice"),
                        Intent::Call,
                        p,
                        cx,
                        Look::Primary,
                    ));
                }
            }
        }
        #[cfg(not(feature = "voice"))]
        {
            let _ = cx;
            row = row.child(icon("mic-off", p.subtle, 16.)).child(fine(
                tr(
                    "Text build · voice isn’t included",
                    "Текстовая сборка · голос недоступен",
                ),
                p,
            ));
        }
        row.into_any_element()
    }
    fn screen(&mut self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        let mut l = div()
            .id("screen-sources")
            .overflow_y_scroll()
            .p(px(20.))
            .flex()
            .flex_col()
            .gap(px(8.))
            .child(fine(
                tr(
                    "Only the source you choose can be shared.",
                    "Будет видно только то окно или экран, которые вы выберете.",
                ),
                p,
            ));
        #[cfg(feature = "voice")]
        {
            l = self.screen_sources(l, p, cx);
            if cfg!(windows) {
                l = l.child(btn(
                    "list-windows",
                    tr("Choose a window or monitor", "Выбрать окно или монитор"),
                    Some("screen"),
                    Intent::ScreenList,
                    p,
                    cx,
                    Look::Plain,
                ));
                for (n, t) in self
                    .session
                    .platform
                    .shell_targets()
                    .into_iter()
                    .enumerate()
                {
                    l = l.child(btn(
                        format!("target-{n}"),
                        t.name,
                        None,
                        Intent::ScreenStart(t.target),
                        p,
                        cx,
                        Look::Plain,
                    ));
                }
                l = l
                    .child(btn(
                        "low-quality",
                        "480p · 15 FPS",
                        None,
                        Intent::ShareQuality(false),
                        p,
                        cx,
                        Look::Plain,
                    ))
                    .child(btn(
                        "high-quality",
                        "720p · 30 FPS",
                        None,
                        Intent::ShareQuality(true),
                        p,
                        cx,
                        Look::Plain,
                    ));
                if self.session.platform.can_share() {
                    l = l.child(btn(
                        "publish",
                        tr("Share selected source", "Показать выбранный источник"),
                        Some("screen"),
                        Intent::ScreenPublish,
                        p,
                        cx,
                        Look::Primary,
                    ));
                }
                l = l.child(btn(
                    "stop-share",
                    tr("Stop sharing and capture", "Остановить показ и захват"),
                    None,
                    Intent::ScreenStop,
                    p,
                    cx,
                    Look::Danger,
                ));
            } else {
                l = l.child(fine(
                    tr(
                        "Selecting a capture source requires Windows.",
                        "Выбор источника захвата доступен в Windows.",
                    ),
                    p,
                ));
            }
        }
        #[cfg(not(feature = "voice"))]
        {
            let _ = cx;
            l = l.child(fine(
                tr("Not included in this build.", "Не входит в эту сборку."),
                p,
            ));
        }
        l.into_any_element()
    }
}
impl Render for Shell {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let p = Colors::for_dark(self.dark);
        #[cfg(feature = "voice")]
        if self.pane == Pane::Screen && self.session.account.is_some() {
            let (g, f) = self.session.platform.shell_frames(true);
            self.local_preview.update(g, f);
            let (g, f) = self.session.voice.shell_frames();
            self.remote_preview.update(g, f);
        } else {
            self.local_preview.update(None, None);
            self.remote_preview.update(None, None);
        }
        let mut layout = Layout::at(w.viewport_size().width.into(), self.nav);
        if layout == Layout::Columns && self.wide_collapsed {
            layout = Layout::ChatOnly;
        }
        if let Some(a) = self.session.account.as_ref() {
            use std::collections::BTreeSet;
            let mut ids = BTreeSet::from([a.user_id]);
            if self.pane == Pane::Conversation {
                ids.extend(
                    self.session
                        .messages
                        .iter()
                        .rev()
                        .map(|m| m.user_id)
                        .take(100),
                );
            }
            if self.pane == Pane::Contacts {
                ids.extend(
                    self.session
                        .friends
                        .friends
                        .iter()
                        .map(|f| f.user_id)
                        .take(100),
                );
            }
            #[cfg(feature = "voice")]
            if self.pane == Pane::Participants {
                ids.extend(
                    self.session
                        .voice
                        .shell_roster()
                        .into_iter()
                        .map(|(id, _)| id),
                );
                if let Some((id, _, _)) = self.session.peer.shell_remote() {
                    ids.insert(id);
                }
            }
            for id in ids {
                self.session.avatars.shell_touch(id);
            }
        }
        let signed = self.session.account.is_some();
        let root = div()
            .id("relay-workbench")
            .role(Role::Application)
            .aria_label("Relayhush")
            .size_full()
            .flex()
            .flex_col()
            .bg(rgb(p.canvas))
            .text_color(rgb(p.text))
            .text_size(px(15.))
            .line_height(px(22.))
            .font_family(if cfg!(windows) {
                "Segoe UI"
            } else {
                "DejaVu Sans"
            })
            .capture_key_down(cx.listener(|s, e, w, cx| s.capture(e, w, cx)))
            .on_action(cx.listener(|_, _: &Close, w, _| w.remove_window()))
            .on_action(cx.listener(|_, _: &TabNext, w, cx| w.focus_next(cx)))
            .on_action(cx.listener(|_, _: &TabPrev, w, cx| w.focus_prev(cx)))
            .on_action(cx.listener(|s, _: &Submit, w, cx| s.action(Intent::Submit, w, cx)))
            .on_action(cx.listener(|s, _: &Escape, w, cx| {
                s.action(Intent::Pane(Pane::Conversation), w, cx)
            }));
        let mut header = div()
            .h(px(44.))
            .flex_none()
            .px(px(14.))
            .flex()
            .gap(px(10.))
            .items_center()
            .bg(rgb(p.rail))
            .border_b_1()
            .border_color(rgb(p.line))
            .child(icon("mark", p.accent, 24.))
            .child(
                div()
                    .flex_1()
                    .font_weight(FontWeight::SEMIBOLD)
                    .child("Relayhush"),
            );
        if self.session.update.shell_state().2 {
            header = header.child(btn(
                "update-corner",
                tr("Update available", "Есть обновление"),
                Some("download"),
                Intent::Pane(Pane::Updates),
                p,
                cx,
                Look::Plain,
            ));
        }
        if !signed || layout != Layout::Columns {
            header = header.child(btn(
                "top-settings",
                tr("Settings", "Настройки"),
                Some("settings"),
                Intent::Pane(Pane::Settings),
                p,
                cx,
                Look::Symbol,
            ));
        }
        let mut center = div().flex_1().min_h_0().min_w_0().flex();
        if signed && layout != Layout::ChatOnly {
            center = center.child(self.rail(p, cx)).child(self.navigation(
                layout == Layout::NavigationOnly,
                p,
                cx,
            ));
        }
        if !signed || layout != Layout::NavigationOnly {
            center = center.child(self.content(p, cx));
        }
        let mut root = root.child(header).child(center);
        if signed {
            root = root.child(self.dock(p, cx));
        }
        root
    }
}

#[cfg(feature = "voice")]
impl Shell {
    fn audio_devices(&self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        use relayhush_desktop::device_choice::Direction;
        let prefs = *self.session.prefs.lock().unwrap_or_else(|e| e.into_inner());
        let mark = |on| {
            if on {
                tr("On", "Вкл.")
            } else {
                tr("Off", "Выкл.")
            }
        };
        let mut l = div()
            .id("audio-settings")
            .overflow_y_scroll()
            .p(px(20.))
            .flex()
            .flex_col()
            .gap(px(8.))
            .child(fine(
                tr(
                    "New calls start muted. Changing the microphone does not authorize capture.",
                    "При входе микрофон выключен. Выбор устройства не включает передачу.",
                ),
                p,
            ))
            .child(btn(
                "push-to-talk",
                format!(
                    "{}: {}",
                    tr("Push to talk", "Удерживать для разговора"),
                    mark(prefs.push_to_talk)
                ),
                None,
                Intent::PushToTalk,
                p,
                cx,
                Look::Plain,
            ));
        if cfg!(windows) {
            l = l
                .child(btn(
                    "overlay",
                    format!(
                        "{}: {}",
                        tr("In-game status overlay", "Статус поверх игры"),
                        mark(prefs.hud_enabled)
                    ),
                    None,
                    Intent::Overlay(true),
                    p,
                    cx,
                    Look::Plain,
                ))
                .child(btn(
                    "overlay-hide",
                    format!(
                        "{}: {}",
                        tr(
                            "Hide overlay while sharing",
                            "Скрывать оверлей при демонстрации"
                        ),
                        mark(prefs.hud_hide_during_share)
                    ),
                    None,
                    Intent::Overlay(false),
                    p,
                    cx,
                    Look::Plain,
                ));
        }
        let epoch = self
            .session
            .peer
            .shell_remote()
            .map(|(_, e, _)| (e, true))
            .or_else(|| self.session.voice.shell_session().map(|e| (e, false)));
        let Some((epoch, peer)) = epoch else {
            return l.child(fine(tr("System devices are used automatically. Join a call to choose a different microphone or output.","По умолчанию используются системные устройства. Войдите в звонок, чтобы выбрать другой микрофон или наушники."),p)).into_any_element();
        };
        for (dir, caption) in [
            (Direction::Input, tr("Microphone", "Микрофон")),
            (
                Direction::Output,
                tr("Headphones or speakers", "Наушники или колонки"),
            ),
        ] {
            l = l.child(heading(caption, 17.).mt(px(12.)));
            let devices = if peer {
                self.session.peer.shell_devices(dir)
            } else {
                self.session.voice.shell_devices(dir)
            };
            if !devices.iter().any(|(_, selected)| *selected) {
                l = l.child(fine(tr("System default", "Системное устройство"), p));
            }
            for (i, (dev, selected)) in devices.into_iter().enumerate() {
                let label = if dev.name.trim().is_empty() {
                    tr("Unnamed device", "Устройство без названия").to_owned()
                } else {
                    dev.name
                };
                l = l.child(btn(
                    format!(
                        "device-{}-{i}",
                        if dir == Direction::Input {
                            "input"
                        } else {
                            "output"
                        }
                    ),
                    label,
                    None,
                    Intent::Device(dir, dev.id, epoch, peer),
                    p,
                    cx,
                    if selected {
                        Look::Selected
                    } else {
                        Look::Plain
                    },
                ));
            }
        }
        if !peer {
            let (noise, capability, flags) = self.session.voice.shell_processing();
            l = l.child(heading(tr("Noise processing", "Шумоподавление"), 17.).mt(px(12.)));
            if !noise.is_empty() {
                l = l.child(fine(localized_notice(&noise), p));
            }
            if let Some(c) = capability {
                for (i, cap, label) in [
                    (
                        0,
                        c.hardware_aec,
                        tr("Hardware echo cancellation", "Аппаратное эхоподавление"),
                    ),
                    (
                        1,
                        c.hardware_ns,
                        tr("Hardware noise suppression", "Аппаратное шумоподавление"),
                    ),
                    (
                        2,
                        c.hardware_agc,
                        tr("Hardware automatic gain", "Аппаратное усиление"),
                    ),
                ] {
                    if cap {
                        l = l.child(btn(
                            format!("noise-{i}"),
                            format!("{}: {}", label, mark(flags[i])),
                            None,
                            Intent::Noise(i, epoch),
                            p,
                            cx,
                            Look::Plain,
                        ));
                    }
                }
            }
        }
        l.into_any_element()
    }
    fn participants(&self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        let mut panel = div()
            .id("mixer-panel")
            .overflow_y_scroll()
            .p(px(20.))
            .flex()
            .flex_col()
            .gap(px(8.))
            .child(fine(
                tr(
                    "Levels apply only on this computer.",
                    "Эти настройки громкости действуют только на вашем компьютере.",
                ),
                p,
            ));
        let Some(scope) = self.session.mix_scope() else {
            return panel.into_any_element();
        };
        let mut roster: Vec<(MixTarget, bool)> = vec![];
        if let Some((id, epoch, pending)) = self.session.peer.shell_remote() {
            roster.push((
                MixTarget {
                    id,
                    epoch,
                    peer: true,
                },
                pending,
            ));
        }
        if let Some(epoch) = self.session.voice.shell_session() {
            roster.extend(
                self.session
                    .voice
                    .shell_roster()
                    .into_iter()
                    .map(|(id, pending)| {
                        (
                            MixTarget {
                                id,
                                epoch,
                                peer: false,
                            },
                            pending,
                        )
                    }),
            );
        }
        let names = self.session.participant_names();
        let deafened = if self.session.peer.room().is_some() {
            self.session.peer.shell_state().1
        } else {
            self.session.voice.shell_state().1
        };
        if deafened {
            panel = panel.child(fine(
                tr(
                    "Deafen is on: neither voice nor stream can be heard.",
                    "Звук выключен целиком: ни голос, ни трансляция не воспроизводятся.",
                ),
                p,
            ));
        }
        if roster.is_empty() {
            panel = panel.child(fine(
                tr(
                    "No other connected participants.",
                    "Других подключённых участников пока нет.",
                ),
                p,
            ));
        }
        for (t, pending) in roster {
            let name = names
                .get(&t.id)
                .cloned()
                .unwrap_or_else(|| format!("{} #{}", tr("Participant", "Участник"), t.id));
            panel = panel.child(
                div()
                    .flex()
                    .items_center()
                    .gap(px(8.))
                    .child(avatar(
                        &name,
                        32.,
                        p,
                        self.session.avatars.shell_picture(t.id),
                    ))
                    .child(
                        btn(
                            format!("mix-{}", t.id),
                            name,
                            Some("headphones"),
                            Intent::MixOpen(t.id),
                            p,
                            cx,
                            if self.mix_open == Some(t.id) {
                                Look::Selected
                            } else {
                                Look::Plain
                            },
                        )
                        .on_mouse_down(
                            gpui::MouseButton::Right,
                            cx.listener(move |s, _, w, cx| s.action(Intent::MixOpen(t.id), w, cx)),
                        ),
                    ),
            );
            if self.mix_open != Some(t.id) {
                continue;
            }
            if pending {
                panel = panel.child(fine(
                    tr("Applying local level…", "Применяем локальную громкость…"),
                    p,
                ));
                continue;
            }
            let mix = self.session.participant_mixer.get(&scope, t.id);
            for (stream, gain, muted, label) in [
                (false, mix.voice_gain, mix.voice_muted, tr("Voice", "Голос")),
                (
                    true,
                    mix.stream_gain,
                    mix.stream_muted,
                    tr("Stream sound", "Звук трансляции"),
                ),
            ] {
                if stream && t.peer {
                    panel = panel.child(fine(
                        tr(
                            "Personal calls have no separate stream sound.",
                            "В личном звонке нет отдельной дорожки трансляции.",
                        ),
                        p,
                    ));
                    continue;
                }
                let shown = self
                    .drag
                    .filter(|(target, l, _)| *target == t && *l == stream)
                    .map_or(gain, |(_, _, g)| g);
                let mut row = div()
                    .flex()
                    .flex_wrap()
                    .items_center()
                    .gap(px(8.))
                    .pl(px(12.))
                    .child(div().min_w(px(112.)).child(label));
                if relayhush_media::participant_gain_supported() {
                    row = row
                        .child(self.gain_bar(t, stream, shown, label, p, cx))
                        .child(fine(format!("{shown}%"), p));
                }
                row = row.child(btn(
                    format!("lane-{}-{stream}", t.id),
                    if muted {
                        tr("Unmute", "Включить")
                    } else {
                        tr("Mute", "Выключить")
                    },
                    None,
                    Intent::MixSet(t, stream, None),
                    p,
                    cx,
                    Look::Plain,
                ));
                panel = panel.child(row);
            }
        }
        panel.into_any_element()
    }
    fn gain_bar(
        &self,
        t: MixTarget,
        stream: bool,
        gain: u8,
        label: &'static str,
        p: Colors,
        cx: &mut Context<Self>,
    ) -> Stateful<Div> {
        use gpui::MouseButton;
        use std::{cell::Cell, rc::Rc};
        let bounds = Rc::new(Cell::new((0f32, 0f32)));
        let read = bounds.clone();
        let down = bounds.clone();
        let motion = bounds.clone();
        let up = bounds.clone();
        let end = move |s: &mut Shell,
                        e: &gpui::MouseUpEvent,
                        w: &mut Window,
                        cx: &mut Context<Shell>| {
            if !s.drag.is_some_and(|(a, b, _)| a == t && b == stream) {
                return;
            }
            let (left, width) = up.get();
            let val = media_view::gain_from_pointer(f32::from(e.position.x), left, width);
            s.drag = None;
            if let Some(v) = val {
                s.action(Intent::MixSet(t, stream, Some(v)), w, cx);
            } else {
                cx.notify();
            }
        };
        div()
            .id(format!("gain-{}-{stream}", t.id))
            .role(Role::Slider)
            .focusable()
            .tab_stop(true)
            .aria_label(format!("{} #{}", label, t.id))
            .aria_numeric_value(f64::from(gain))
            .aria_min_numeric_value(0.)
            .aria_max_numeric_value(100.)
            .aria_numeric_value_step(1.)
            .relative()
            .w(px(144.))
            .h(px(32.))
            .flex()
            .items_center()
            .border_1()
            .border_color(gpui::transparent_black())
            .rounded(px(6.))
            .focus_visible(move |s| s.border_color(rgb(p.accent)))
            .cursor_pointer()
            .child(
                div()
                    .w_full()
                    .h(px(6.))
                    .rounded(px(3.))
                    .bg(rgb(p.hover))
                    .child(
                        div()
                            .h_full()
                            .w(gpui::relative(f32::from(gain) / 100.))
                            .rounded(px(3.))
                            .bg(rgb(p.accent)),
                    ),
            )
            .child(
                gpui::canvas(
                    move |b, _, _| {
                        read.set((f32::from(b.origin.x), f32::from(b.size.width)));
                    },
                    |_, _, _, _| {},
                )
                .absolute()
                .inset_0(),
            )
            .on_mouse_down(
                MouseButton::Left,
                cx.listener(move |s, e: &gpui::MouseDownEvent, _, cx| {
                    let (l, w) = down.get();
                    if let Some(v) = media_view::gain_from_pointer(f32::from(e.position.x), l, w) {
                        s.drag = Some((t, stream, v));
                        cx.notify();
                    }
                }),
            )
            .on_mouse_move(cx.listener(move |s, e: &gpui::MouseMoveEvent, _, cx| {
                if e.pressed_button == Some(MouseButton::Left)
                    && s.drag.is_some_and(|(a, b, _)| a == t && b == stream)
                {
                    let (l, w) = motion.get();
                    if let Some(v) = media_view::gain_from_pointer(f32::from(e.position.x), l, w) {
                        s.drag = Some((t, stream, v));
                        cx.notify();
                    }
                }
            }))
            .on_mouse_up(MouseButton::Left, cx.listener(end.clone()))
            .on_mouse_up_out(MouseButton::Left, cx.listener(end))
            .on_key_down(cx.listener(move |s, e: &gpui::KeyDownEvent, w, cx| {
                let v = match e.keystroke.key.as_str() {
                    "left" | "down" => gain.saturating_sub(1),
                    "right" | "up" => gain.saturating_add(1).min(100),
                    "pageup" => gain.saturating_add(10).min(100),
                    "pagedown" => gain.saturating_sub(10),
                    "home" => 0,
                    "end" => 100,
                    _ => return,
                };
                w.prevent_default();
                cx.stop_propagation();
                s.action(Intent::MixSet(t, stream, Some(v)), w, cx);
            }))
    }
    fn screen_sources(
        &mut self,
        mut l: Stateful<Div>,
        p: Colors,
        cx: &mut Context<Self>,
    ) -> Stateful<Div> {
        use crate::participant_mix_ui::StreamAudio;
        let names = self.session.participant_names();
        let owner = |identity: &str| {
            crate::participant_mix_ui::remote_user(identity)
                .and_then(|id| names.get(&id).cloned())
                .unwrap_or_else(|| identity.to_owned())
        };
        for (label, image) in [
            (
                tr("Local preview", "Локальный предпросмотр"),
                self.local_preview.image(),
            ),
            (
                tr("Remote screen", "Экран собеседника"),
                self.remote_preview.image(),
            ),
        ] {
            if let Some(image) = image {
                l = l.child(fine(label, p)).child(
                    gpui::img(image)
                        .w_full()
                        .max_w(px(720.))
                        .h(px(232.))
                        .object_fit(gpui::ObjectFit::Contain),
                );
            }
        }
        let Some(epoch) = self.session.voice.shell_session() else {
            return l;
        };
        let (screens, audio, watching) = self.session.voice.shell_tracks();
        if watching {
            l = l.child(btn(
                "stop-watching",
                tr("Stop watching", "Перестать смотреть"),
                Some("screen"),
                Intent::StopView,
                p,
                cx,
                Look::Plain,
            ));
        } else {
            for (i, track) in screens.into_iter().enumerate() {
                l = l.child(btn(
                    format!("watch-{i}"),
                    format!(
                        "{}: {}",
                        tr("Watch screen", "Смотреть экран"),
                        owner(&track.participant)
                    ),
                    Some("screen"),
                    Intent::Watch(track.track_sid, epoch),
                    p,
                    cx,
                    Look::Plain,
                ));
            }
        }
        for (i, (track, status)) in audio.into_iter().enumerate() {
            let (label, on) = match status {
                StreamAudio::Available => {
                    (tr("Listen to stream", "Слушать трансляцию"), Some(true))
                }
                StreamAudio::Listening | StreamAudio::StopFailed => (
                    tr("Stop listening", "Остановить прослушивание"),
                    Some(false),
                ),
                StreamAudio::Starting => (
                    tr("Enabling stream sound…", "Включаем звук трансляции…"),
                    Some(false),
                ),
                StreamAudio::Stopping => (
                    tr("Stopping stream sound…", "Останавливаем звук трансляции…"),
                    None,
                ),
                _ => continue,
            };
            let caption = format!("{label}: {}", owner(&track.participant));
            if let Some(on) = on {
                l = l.child(btn(
                    format!("listen-{i}"),
                    caption,
                    Some("headphones"),
                    Intent::Listen(track.track_sid, epoch, on),
                    p,
                    cx,
                    Look::Plain,
                ));
            } else {
                l = l.child(fine(caption, p));
            }
        }
        let (pending, targets, allowed, sharing) = self.session.voice.shell_processes();
        if cfg!(windows) && sharing {
            l = l.child(btn(
                "process-stop",
                tr(
                    "Stop sharing application sound",
                    "Остановить звук приложения",
                ),
                None,
                Intent::ProcessStop,
                p,
                cx,
                Look::Danger,
            ));
        }
        if cfg!(windows) && allowed && !sharing {
            l=l.child(heading(tr("Application sound","Звук приложения"),17.)).child(fine(tr("Only the chosen process and its children; all its windows and tabs may be heard. No whole-system fallback.","Только выбранный процесс и его дочерние процессы. Будут слышны все их окна и вкладки. Резервного захвата всей системы нет."),p));
            if pending {
                l = l.child(fine(tr("Listing processes…", "Ищем процессы…"), p));
            } else {
                l = l.child(btn(
                    "process-list",
                    tr(
                        "Choose a running application",
                        "Выбрать работающее приложение",
                    ),
                    None,
                    Intent::ProcessList(epoch),
                    p,
                    cx,
                    Look::Plain,
                ));
            }
            for (i, t) in targets.into_iter().enumerate() {
                let caption = format!(
                    "{}: {} · PID {}",
                    tr("Share sound", "Передавать звук"),
                    t.name(),
                    t.pid()
                );
                l = l.child(btn(
                    format!("process-{i}"),
                    caption,
                    None,
                    Intent::ProcessStart(t, epoch),
                    p,
                    cx,
                    Look::Plain,
                ));
            }
        }
        l
    }
}
