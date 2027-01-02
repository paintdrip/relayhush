#[cfg(feature = "voice")]
mod call;
mod hotkeys;
#[cfg(all(windows, feature = "voice"))]
mod mic_panel;
mod updates;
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
fn attachment_preview_caption(bytes: usize, title: &str, kb: &str, mb: &str) -> String {
    // Small screenshots must not present as 0.0 MB. Keep the visible and
    // accessible caption identical, including localized units.
    let size = if bytes < 1024 {
        format!("<1 {kb}")
    } else if bytes < 1024 * 1024 {
        format!("{:.1} {kb}", bytes as f64 / 1024.0)
    } else {
        format!("{:.1} {mb}", bytes as f64 / (1024.0 * 1024.0))
    };
    format!("{title} · {size}")
}
fn heading(key: &'static str, label: impl Into<SharedString>, sz: f32) -> Stateful<Div> {
    let label = label.into();
    div()
        .id(format!("heading-{key}"))
        .role(Role::Heading)
        .aria_label(label.clone())
        .font_weight(FontWeight::SEMIBOLD)
        .text_size(px(sz))
        .line_height(px(sz + 7.))
        .child(label)
}
fn settings_group(key: &'static str, label: &'static str, p: Colors) -> Stateful<Div> {
    div()
        .id(format!("group-{key}"))
        .role(Role::Group)
        .aria_label(label)
        .w_full()
        .min_w_0()
        .flex_none()
        .flex()
        .flex_col()
        .gap(px(4.))
        .child(
            heading(key, label, 18.)
                .pb(px(7.))
                .border_b_1()
                .border_color(rgb(p.line)),
        )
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
    id: impl Into<SharedString>,
    name: &str,
    width: f32,
    p: Colors,
    picture: Option<std::sync::Arc<gpui::RenderImage>>,
) -> Stateful<Div> {
    let label = if picture.is_some() {
        tr("Profile photo", "Аватар")
    } else {
        tr("Initials", "Инициалы")
    };
    let id: SharedString = id.into();
    let circle = div()
        .id(id)
        .role(Role::Image)
        .aria_label(if name.trim().is_empty() {
            label.to_owned()
        } else {
            format!("{label}: {name}")
        })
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
                .rounded(px(width / 2.))
                .object_fit(gpui::ObjectFit::Cover),
        )
    } else {
        circle.child(initial(name))
    }
}
fn pulse(id: &SharedString, cx: &mut Context<Shell>) {
    if cx.reduce_motion() {
        return;
    }
    let n = cx
        .try_global::<ButtonPulse>()
        .map_or(0, |p| p.sequence)
        .wrapping_add(1);
    let hovered = cx
        .try_global::<ButtonPulse>()
        .and_then(|p| p.hovered.clone());
    cx.set_global(ButtonPulse {
        hovered,
        id: id.clone(),
        sequence: n,
    });
    cx.notify();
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
    let id: SharedString = id.into();
    let over = id.clone();
    let down = id.clone();
    let activated = id.clone();
    let semantic_action = intent.clone();
    let owner = cx.entity().downgrade();
    #[cfg(feature = "voice")]
    let call_key = matches!(
        id.as_ref(),
        "mic" | "deafen" | "participants" | "share" | "leave"
    );
    #[cfg(feature = "voice")]
    let hangup = id.as_ref() == "leave";
    let fg = match look {
        #[cfg(feature = "voice")]
        _ if hangup => 0xffffff,
        #[cfg(feature = "voice")]
        _ if call_key && glyph == Some("mic-off") => p.danger,
        Look::Primary => p.on_accent,
        Look::Danger => p.danger,
        _ => p.text,
    };
    let focus_color = if matches!(look, Look::Primary) {
        p.on_accent
    } else {
        p.accent
    };
    #[cfg(feature = "voice")]
    let focus_color = if hangup { 0xffffff } else { focus_color };
    let mut b = div()
        .id(id.clone())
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
        .focus_visible(move |s| s.border_color(rgb(focus_color)))
        .on_hover(cx.listener(move |_, inside: &bool, _, cx| {
            let previous = cx
                .try_global::<ButtonPulse>()
                .and_then(|p| p.hovered.clone());
            if *inside && previous.as_ref() != Some(&over) {
                cx.global_mut::<ButtonPulse>().hovered = Some(over.clone());
                pulse(&over, cx);
            } else if !*inside && previous.as_ref() == Some(&over) {
                cx.global_mut::<ButtonPulse>().hovered = None;
            }
        }))
        .on_mouse_down(
            gpui::MouseButton::Left,
            cx.listener(move |_, _, _, cx| pulse(&down, cx)),
        )
        .on_click(cx.listener(move |s, _: &ClickEvent, w, c| {
            pulse(&activated, c);
            s.action(intent.clone(), w, c)
        }));
    // Settings groups scroll. Invoke this named action directly rather than
    // dispatching a synthetic pointer at a potentially clipped row centre.
    if matches!(look, Look::Setting | Look::Compact(_)) || id.as_ref() == "pick-chat-image" {
        b = b.on_a11y_action(gpui::AccessibleAction::Click, move |_, window, cx| {
            let _ = owner.update(cx, |shell, cx| {
                shell.action(semantic_action.clone(), window, cx)
            });
        });
    }
    #[cfg(not(feature = "voice"))]
    let (call_key, hangup) = (false, false);
    b = style_action_surface(b, look, p, call_key, hangup);
    if matches!(look, Look::Option | Look::Setting | Look::Toggle(_)) {
        b = b.h_auto().min_h(px(36.)).py(px(6.)).flex_none();
    }
    let mut content = div().flex().items_center().gap(px(8.));
    if let Some(g) = glyph {
        content = content.child(icon(g, fg, 17.));
    }
    if matches!(look, Look::Option | Look::Toggle(_))
        && let Some((name, value)) = style::split_preference(&label)
    {
        let mut v = div()
            .min_w_0()
            .max_w(gpui::relative(0.55))
            .whitespace_normal()
            .text_size(px(13.))
            .text_color(rgb(p.subtle));
        if matches!(look, Look::Option) {
            v = v
                .min_w(px(36.))
                .px(px(7.))
                .py(px(2.))
                .min_h(px(24.))
                .line_height(px(19.))
                .rounded(px(4.))
                .text_center()
                .bg(rgb(p.field))
                .border_1()
                .border_color(rgb(p.control));
        }
        content = content
            .w_full()
            .min_w_0()
            .gap(px(10.))
            .child(
                div()
                    .min_w_0()
                    .flex_1()
                    .whitespace_normal()
                    .child(name.to_owned()),
            )
            .child(v.child(value.to_owned()))
            .when(matches!(look, Look::Option), |row| {
                row.child(icon("swap", p.subtle, 14.))
            });
        if let Look::Toggle(enabled) = look {
            content = content.child(
                div()
                    .w(px(32.))
                    .h(px(18.))
                    .flex_none()
                    .rounded_full()
                    .border_1()
                    .border_color(rgb(if enabled { p.accent } else { p.control }))
                    .bg(rgb(if enabled { p.accent } else { p.field }))
                    .px(px(2.))
                    .flex()
                    .items_center()
                    .when(enabled, |e| e.justify_end())
                    .child(div().size(px(12.)).rounded_full().bg(rgb(if enabled {
                        p.on_accent
                    } else {
                        p.control
                    }))),
            );
        }
    } else if matches!(look, Look::Setting) {
        content = content
            .w_full()
            .min_w_0()
            .child(div().flex_1().min_w_0().whitespace_normal().child(label))
            .child(icon("next", p.subtle, 16.));
    } else if !matches!(look, Look::Symbol) {
        content = content.child(div().truncate().child(label));
    }
    if !cx.reduce_motion()
        && let Some(s) = cx.try_global::<ButtonPulse>().filter(|v| v.id == id)
    {
        use gpui::AnimationExt as _;
        b.child(content.with_animation(
            SharedString::from(format!("pulse-{}-{}", id, s.sequence)),
            gpui::Animation::new(Duration::from_millis(95)),
            |e, v| e.opacity(0.80 + 0.20 * v),
        ))
    } else {
        b.child(content)
    }
}
fn pin_preview(pin: &relayhush_desktop::PinSummary) -> String {
    let clean = pin.preview.split_whitespace().collect::<Vec<_>>().join(" ");
    let mut chars = clean.chars();
    let mut text: String = chars.by_ref().take(96).collect();
    if chars.next().is_some() {
        text.pop();
        text.push('…');
    }
    if pin.has_image {
        let photo = tr("Photo", "Фото");
        if text.is_empty() {
            photo.into()
        } else {
            format!("{photo} · {text}")
        }
    } else if text.is_empty() {
        tr("Message", "Сообщение").into()
    } else {
        text
    }
}
fn pin_action(
    id: impl Into<SharedString>,
    label: &'static str,
    preview: String,
    intent: Intent,
    p: Colors,
    cx: &mut Context<Shell>,
) -> Stateful<Div> {
    let semantic = intent.clone();
    let owner = cx.entity().downgrade();
    let b = div()
        .id(id.into())
        .focusable()
        .tab_stop(true)
        .role(Role::Button)
        .aria_label(label)
        .aria_description(preview)
        .flex()
        .items_center()
        .px(px(7.))
        .rounded(px(5.))
        .border_1()
        .border_color(gpui::transparent_black())
        .text_size(px(13.))
        .cursor_pointer()
        .focus_visible(move |s| s.border_color(rgb(p.accent)))
        .on_click(cx.listener(move |s, _: &ClickEvent, w, c| s.action(intent.clone(), w, c)))
        .on_a11y_action(gpui::AccessibleAction::Click, move |_, w, cx| {
            let _ = owner.update(cx, |s, cx| s.action(semantic.clone(), w, cx));
        });
    style_action_surface(b, Look::Flat, p, false, false)
}
fn style_action_surface(
    mut b: Stateful<Div>,
    look: Look,
    p: Colors,
    call_key: bool,
    hangup: bool,
) -> Stateful<Div> {
    b = match look {
        Look::Primary => b.bg(rgb(p.accent)).font_weight(FontWeight::SEMIBOLD),
        Look::Selected => b
            .aria_selected(true)
            .bg(rgb(p.hover))
            .font_weight(FontWeight::SEMIBOLD),
        Look::Plain | Look::Symbol => b.bg(rgb(p.field)).border_color(rgb(p.control)),
        Look::Compact(open) => b
            .h(px(28.))
            .min_w(px(28.))
            .px(px(7.))
            .gap(px(4.))
            .text_size(px(13.))
            .line_height(px(18.))
            .rounded(px(5.))
            .bg(rgb(if open { p.hover } else { p.field }))
            .border_color(rgb(if open { p.accent } else { p.control })),
        Look::Danger => b.bg(rgb(p.field)).border_color(rgb(p.danger)),
        Look::Flat | Look::Option | Look::Setting | Look::Toggle(_) => b,
    };
    // GPUI accepts exactly one hover style and one active style for each element.
    // The call dock is an alternative pointer treatment, not a second decoration
    // on an already interactive button (which panics as soon as the dock appears).
    if call_key {
        return b
            .h(px(42.))
            .w(px(if hangup { 60. } else { 44. }))
            .px(px(0.))
            .justify_center()
            .rounded(px(11.))
            .flex_none()
            .bg(rgb(if hangup { 0xb73535 } else { p.hover }))
            .hover(move |e| e.bg(rgb(if hangup { 0xd34444 } else { p.field })))
            .active(move |e| e.bg(rgb(if hangup { 0x9d3030 } else { p.line })));
    }
    b.hover(move |s| match look {
        Look::Primary => s.opacity(0.90),
        Look::Selected => s.bg(rgb(p.field)),
        _ => s.bg(rgb(p.hover)),
    })
    .active(move |s| match look {
        Look::Primary => s.opacity(0.80),
        Look::Selected | Look::Plain | Look::Symbol | Look::Danger => s.bg(rgb(p.hover)),
        _ => s.bg(rgb(p.line)),
    })
}

#[derive(Copy, Clone)]
enum Look {
    Option,
    Toggle(bool),
    Setting,
    Plain,
    Flat,
    Primary,
    Selected,
    Symbol,
    Danger,
    Compact(bool),
}
struct AttachmentHelp {
    colors: Colors,
    label: &'static str,
}
impl Render for AttachmentHelp {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let p = self.colors;
        div()
            .px(px(10.))
            .py(px(6.))
            .rounded(px(5.))
            .bg(rgb(p.field))
            .border_1()
            .border_color(rgb(p.control))
            .text_color(rgb(p.text))
            .text_size(px(13.))
            .child(self.label)
    }
}
fn signin_disabled(
    id: &'static str,
    label: impl Into<SharedString>,
    reason: &'static str,
    p: Colors,
) -> Stateful<Div> {
    let label = label.into();
    div()
        .id(id)
        .role(Role::Button)
        .aria_label(label.clone())
        .aria_description(reason)
        .h(px(36.))
        .px(px(10.))
        .rounded(px(7.))
        .border_1()
        .border_color(rgb(p.line))
        .flex()
        .items_center()
        .bg(rgb(p.hover))
        .text_color(rgb(p.subtle))
        .child(label)
}
fn signin_problem(id: &'static str, message: impl Into<SharedString>, p: Colors) -> Stateful<Div> {
    let message = message.into();
    div()
        .id(id)
        .role(Role::Alert)
        .aria_label(message.clone())
        .flex()
        .items_start()
        .gap(px(6.))
        .child(icon("warning", p.danger, 16.))
        .child(fine(message, p).text_color(rgb(p.danger)).min_w_0())
}
impl Shell {
    pub(super) fn window_layout(&self, w: &Window) -> Layout {
        let layout = Layout::resolve(
            w.viewport_size().width.into(),
            self.nav,
            self.wide_collapsed,
        );
        #[cfg(feature = "voice")]
        if self.pane == Pane::Screen {
            return Layout::ChatOnly;
        }
        layout
    }
    pub(super) fn chat_surface_visible(&self, w: &Window) -> bool {
        let visible = self.window_layout(w).shows_chat()
            && self.pane == Pane::Conversation
            && self
                .session
                .selected
                .is_some_and(|room| self.session.can_message(room));
        #[cfg(feature = "voice")]
        let visible = visible
            && !(self.call_here()
                && !self.call_chat
                && (self.session.peer.active() || self.session.voice.shell_state().2));
        visible
    }
    fn signin(&self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        let source = self.origin.read(cx).value().trim().to_owned();
        let name = self.name.read(cx).value().trim().to_owned();
        let dest = SignInDestination::parse(&source);
        let valid_source = dest
            .as_ref()
            .is_ok_and(|d| self.advanced || matches!(d, SignInDestination::Invite(_)));
        let name_valid = relayhush_desktop::invite_link::valid_display_name(&name);
        let busy = self.session.control.busy() || self.session.vault.busy();
        let can_submit = !source.is_empty() && !name.is_empty() && !busy;
        let saved_default = self.session.remembered_origin.is_some()
            && self.session.vault.available()
            && source.is_empty()
            && name.is_empty()
            && !self.advanced;
        let label = if self.advanced {
            tr(
                "Server address or invitation",
                "Адрес сервера или приглашение",
            )
        } else {
            tr("Invitation link", "Ссылка-приглашение")
        };
        let mut form = div()
            .w_full()
            .max_w(px(456.))
            .flex()
            .flex_col()
            .gap(px(8.))
            .child(heading(
                "join-title",
                tr("Join your group", "Войти к своим"),
                28.,
            ))
            .child(fine(
                tr(
                    "Paste the invitation your friend sent you.",
                    "Вставьте приглашение, которое прислал друг.",
                ),
                p,
            ));
        if let Some(origin) = self
            .session
            .remembered_origin
            .as_ref()
            .filter(|_| self.session.vault.available())
        {
            let caption = format!("{} {origin}", tr("Continue on", "Продолжить на"));
            let recall = if busy {
                signin_disabled(
                    "recall-unavailable",
                    tr("Continue", "Продолжить"),
                    tr("Connecting…", "Подключение…"),
                    p,
                )
                .aria_label(caption)
                .into_any_element()
            } else {
                btn(
                    "recall",
                    tr("Continue", "Продолжить"),
                    Some("join"),
                    Intent::Recall,
                    p,
                    cx,
                    if saved_default {
                        Look::Primary
                    } else {
                        Look::Plain
                    },
                )
                .when(!saved_default, |e| {
                    e.bg(rgb(p.field)).border_color(rgb(p.line))
                })
                .aria_label(caption)
                .h(px(42.))
                .into_any_element()
            };
            form = form.child(
                div()
                    .flex()
                    .flex_col()
                    .gap(px(4.))
                    .my(px(6.))
                    .child(fine(tr("Saved login", "Сохранённый вход"), p))
                    .child(div().text_size(px(14.)).child(origin.clone()))
                    .child(recall)
                    .child(fine(
                        tr(
                            "Or sign in with a new invitation below.",
                            "Или войдите по новому приглашению ниже.",
                        ),
                        p,
                    )),
            );
        }
        form = form
            .child(
                div()
                    .mt(px(6.))
                    .flex()
                    .flex_wrap()
                    .items_center()
                    .justify_between()
                    .gap(px(6.))
                    .child(label)
                    .child(if busy {
                        signin_disabled(
                            "paste-invite-unavailable",
                            tr("Paste invitation", "Вставить приглашение"),
                            tr("Connecting…", "Подключение…"),
                            p,
                        )
                        .into_any_element()
                    } else {
                        btn(
                            "paste-invite",
                            tr("Paste invitation", "Вставить приглашение"),
                            Some("clipboard"),
                            Intent::PasteInvite,
                            p,
                            cx,
                            Look::Plain,
                        )
                        .bg(rgb(p.field))
                        .border_color(rgb(p.line))
                        .into_any_element()
                    }),
            )
            .child(self.origin.clone());
        // Reserve a validation line so pasting a link cannot move the next field between
        // pointer down and pointer up. Never display a code or an unverified origin in the status.
        let mut validity = div().min_h(px(19.));
        if valid_source {
            if let Ok(d) = &dest {
                validity = validity.child(fine(
                    format!("{} {}", tr("Server:", "Сервер:"), d.endpoint().origin()),
                    p,
                ));
            }
        } else if self.signin_attempted {
            let message = if self.advanced {
                dest.as_ref()
                    .err()
                    .map(|e| localized_notice(e))
                    .unwrap_or_else(|| {
                        tr(
                            "Enter a valid server address or invitation",
                            "Введите действующий адрес сервера или приглашение",
                        )
                        .to_owned()
                    })
            } else {
                localized_notice(relayhush_desktop::invite_link::INVALID_LINK)
            };
            validity = validity.child(signin_problem("invite-validation", message, p));
        }
        form = form
            .child(validity)
            .child(div().child(tr("Display name", "Имя в чате")))
            .child(self.name.clone());
        if self.signin_attempted && !name_valid {
            form = form.child(signin_problem(
                "name-validation",
                if name.is_empty() {
                    tr("Enter your display name", "Введите имя в чате").to_owned()
                } else {
                    localized_notice(relayhush_desktop::invite_link::INVALID_DISPLAY_NAME)
                },
                p,
            ));
        }
        if self.session.vault.available() {
            let remember = self.session.remember_after_login;
            let caption = if remember {
                tr("Remember this login: on", "Запомнить вход: да")
            } else {
                tr("Remember this login: off", "Запомнить вход: нет")
            };
            form = form.child(if busy {
                signin_disabled(
                    "remember-unavailable",
                    caption,
                    tr("Connecting…", "Подключение…"),
                    p,
                )
                .into_any_element()
            } else {
                btn(
                    "remember",
                    caption,
                    Some(if remember { "check" } else { "checkbox" }),
                    Intent::Remember,
                    p,
                    cx,
                    Look::Plain,
                )
                .role(Role::CheckBox)
                .aria_toggled(remember.into())
                .bg(rgb(p.field))
                .border_color(rgb(p.line))
                .into_any_element()
            });
            if remember
                && self
                    .session
                    .remembered_origin
                    .as_deref()
                    .is_some_and(|saved| {
                        dest.as_ref().is_ok_and(|d| d.endpoint().origin() != saved)
                    })
            {
                form = form.child(fine(tr("The other saved server will not be overwritten. Forget that login in Settings to remember this one.", "Сохранённый вход на другой сервер не будет перезаписан. Чтобы запомнить новый, сначала забудьте предыдущий в настройках."), p));
            }
        }
        let caption = if self.advanced && matches!(dest, Ok(SignInDestination::Server(_))) {
            tr("Create account", "Создать аккаунт")
        } else {
            tr("Join group", "Войти в группу")
        };
        form = form.child(if can_submit {
            btn(
                "enter",
                caption,
                Some("join"),
                Intent::NewAccount,
                p,
                cx,
                Look::Primary,
            )
            .h(px(42.))
            .justify_center()
            .into_any_element()
        } else {
            signin_disabled(
                "join-unavailable",
                caption,
                if busy {
                    tr("Connecting…", "Подключение…")
                } else {
                    tr("Enter invitation and name", "Введите приглашение и имя")
                },
                p,
            )
            .h(px(42.))
            .justify_center()
            .into_any_element()
        });
        let advanced = self.advanced;
        let options_caption = if advanced {
            tr("Hide other options", "Скрыть другие способы входа")
        } else {
            tr("Other sign-in options", "Другие способы входа")
        };
        if busy {
            form = form.child(signin_disabled(
                "server-options-unavailable",
                options_caption,
                tr("Connecting…", "Подключение…"),
                p,
            ));
        } else {
            form = form.child(
                btn(
                    "server-options",
                    options_caption,
                    Some("expand"),
                    Intent::SignInOptions,
                    p,
                    cx,
                    Look::Plain,
                )
                .bg(rgb(p.field))
                .border_color(rgb(p.line))
                .aria_expanded(advanced),
            );
        }
        if advanced {
            form = form.child(fine(tr("For an existing account, enter its server address and copy your personal recovery key before pressing the button.", "Для существующего аккаунта укажите адрес его сервера. Сначала скопируйте личный ключ, затем нажмите кнопку."), p));
            let caption = tr("Sign in with copied key", "Войти с ключом из буфера");
            form = form.child(if busy {
                signin_disabled(
                    "recover-unavailable",
                    caption,
                    tr("Connecting…", "Подключение…"),
                    p,
                )
                .into_any_element()
            } else {
                btn(
                    "recover",
                    caption,
                    Some("key"),
                    Intent::Recover,
                    p,
                    cx,
                    Look::Plain,
                )
                .bg(rgb(p.field))
                .border_color(rgb(p.line))
                .into_any_element()
            });
        }
        if busy {
            form = form.child(
                fine(tr("Connecting…", "Подключение…"), p)
                    .id("sign-in-progress")
                    .role(Role::Status),
            );
        }
        if !self.session.notice.is_empty() {
            let notice = localized_notice(&self.session.notice);
            if self.session.notice == "Disconnected locally" {
                form = form.child(fine(notice, p).id("signin-status").role(Role::Status));
            } else {
                form = form.child(
                    signin_problem("signin-notice", notice, p)
                        .p(px(8.))
                        .rounded(px(7.))
                        .bg(rgb(p.field))
                        .border_1()
                        .border_color(rgb(p.danger)),
                );
            }
        }
        div()
            .id("sign-in-scroll")
            .flex_1()
            .min_h_0()
            .overflow_y_scroll()
            .child(
                div()
                    .w_full()
                    .min_h(gpui::relative(1.))
                    .flex_none()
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
        for s in self.session.spaces.iter().filter(|s| s.is_group()) {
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
                    Look::Flat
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
                        Look::Flat
                    },
                ));
            }
        }
        if let Some(r) = room.filter(|r| r.can_invite()) {
            list = list.child(btn(
                "new-channel",
                tr("Add channel", "Добавить канал"),
                Some("plus"),
                Intent::Channel(r.id),
                p,
                cx,
                Look::Flat,
            ));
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
                    Look::Flat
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
            Look::Flat,
        ));
        let mut panel = div()
            .id("channel-navigation")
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
                    .child(heading("channel-pane-title", title, 17.).truncate())
                    .when(full, |e| {
                        e.child(div().flex_1()).child(btn(
                            "close-channels",
                            tr("Back to chat", "В чат"),
                            Some("chat"),
                            Intent::Nav,
                            p,
                            cx,
                            Look::Flat,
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
                    .id("open-own-profile")
                    .role(Role::Button)
                    .aria_label(tr("My profile", "Мой профиль"))
                    .focusable()
                    .tab_stop(true)
                    .cursor_pointer()
                    .hover(move |e| e.bg(rgb(p.hover)))
                    .active(move |e| e.bg(rgb(p.line)))
                    .focus_visible(move |e| e.border_color(rgb(p.accent)))
                    .on_click(cx.listener(|me, _: &ClickEvent, w, c| {
                        me.action(Intent::Pane(Pane::Profile), w, c)
                    }))
                    .h(px(58.))
                    .flex_none()
                    .flex()
                    .items_center()
                    .gap(px(8.))
                    .px(px(12.))
                    .border_1()
                    .border_color(rgb(p.line))
                    .child(avatar(
                        "account-bar-avatar",
                        &a.name,
                        32.,
                        p,
                        self.session.avatars.shell_picture(a.user_id),
                    ))
                    .child(
                        div()
                            .flex_1()
                            .min_w_0()
                            .child(div().truncate().child(a.name.clone()))
                            .child(fine(format!("#{}", a.user_id), p)),
                    )
                    .child(icon("next", p.subtle, 16.)),
            );
        }
        panel.into_any_element()
    }
    fn content(&mut self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        if self.session.account.is_none() && !self.pane.available_signed_out() {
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
            Pane::Profile => tr("My profile", "Мой профиль").into(),
            Pane::Settings => tr("Settings", "Настройки").into(),
            #[cfg(feature = "voice")]
            Pane::Screen if self.screen_focus.is_some() => {
                tr("Watch a stream", "Просмотр трансляции").into()
            }
            Pane::Screen => tr("Share your screen", "Демонстрация экрана").into(),
            Pane::Updates => tr("Updates", "Обновления").into(),
            Pane::Channel => tr("New channel", "Новый канал").into(),
            Pane::Create => tr("Create a group", "Создать группу").into(),
            Pane::Join => tr("Join a group", "Войти в группу").into(),
            Pane::AddFriend => tr("Add a friend", "Добавить друга").into(),
        };
        let mut header = div()
            .id("conversation-header")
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
        header = header.child(heading("content-title", head, 18.).truncate().flex_1());
        #[cfg(feature = "voice")]
        if self.pane == Pane::Conversation
            && self.call_here()
            && self
                .session
                .selected
                .is_some_and(|id| self.session.can_message(id))
        {
            header = header.child(btn(
                "call-view",
                if self.call_chat {
                    tr("Call", "Звонок")
                } else {
                    tr("Chat", "Чат")
                },
                Some(if self.call_chat { "voice" } else { "chat" }),
                Intent::CallLayout,
                p,
                cx,
                Look::Plain,
            ));
        }
        if self.pane != Pane::Conversation {
            header = header.child(btn(
                "go-back",
                tr("Back", "Назад"),
                Some("back"),
                Intent::Pane(self.pane.back(self.profile_return)),
                p,
                cx,
                Look::Symbol,
            ));
        } else if self
            .session
            .parent_space
            .and_then(|id| self.session.info(id))
            .is_some_and(Space::can_invite)
        {
            header = header.child(
                if self
                    .session
                    .current_invitation()
                    .is_some_and(|i| !i.clipboard_submitted)
                {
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
                },
            );
        }
        let mut body = div()
            .id("content-body")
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
                body = body.child(self.contacts(p, cx));
            }
            Pane::Settings => {
                body = body.child(self.settings(p, cx));
            }
            Pane::Profile => {
                body = body.child(self.profile(p, cx));
            }
            Pane::Updates => {
                body = body.child(self.updates(p, cx));
            }
            Pane::Screen => {
                body = body.child(self.screen(p, cx));
            }
            Pane::Create | Pane::Channel | Pane::Join | Pane::AddFriend => {
                let (s, b) = match self.pane {
                    Pane::Channel => (
                        tr("Channel name", "Название канала"),
                        tr("Create channel", "Создать канал"),
                    ),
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
                        .when(self.pane == Pane::Channel, |e| {
                            e.child(btn(
                                "channel-kind",
                                if self.channel_voice {
                                    tr("Voice channel", "Голосовой канал")
                                } else {
                                    tr("Text channel", "Текстовый канал")
                                },
                                Some(if self.channel_voice { "voice" } else { "room" }),
                                Intent::ChannelKind,
                                p,
                                cx,
                                Look::Plain,
                            ))
                        })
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
        let invite_receipt = self
            .session
            .invite_copy_feedback(self.pane == Pane::Conversation);
        let repeat_invite = invite_receipt.is_some()
            && self
                .session
                .current_invitation()
                .is_some_and(|i| i.clipboard_submitted);
        if !self.session.notice.is_empty() {
            let notice = localized_notice(&self.session.notice);
            body = body.child(
                div().px(px(16.)).py(px(5.)).child(
                    fine(notice.clone(), p)
                        .id("member-action-feedback")
                        .role(Role::Status)
                        .aria_label(notice)
                        .min_w_0(),
                ),
            );
        }
        if let Some(receipt) = invite_receipt {
            let text = localized_notice(receipt.message());
            let mut feedback = div()
                .flex()
                .items_center()
                .gap(px(8.))
                .px(px(16.))
                .py(px(5.))
                .child(
                    fine(text.clone(), p)
                        .id("invitation-copy-feedback")
                        .role(Role::Status)
                        .aria_label(text)
                        .min_w_0()
                        .flex_1(),
                );
            if repeat_invite {
                feedback = feedback.child(btn(
                    "repeat-owner-link",
                    tr("Copy again", "Скопировать снова"),
                    None,
                    Intent::CopyInvite,
                    p,
                    cx,
                    Look::Plain,
                ));
            }
            body = body.child(feedback);
        }
        body.into_any_element()
    }
    fn voice_room(&self, room: i64, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        use super::pane::VoiceRoomView;
        #[cfg(feature = "voice")]
        let state = VoiceRoomView::from_call(
            true,
            room,
            self.session.call_space,
            self.session.peer.active(),
            self.session.voice.shell_state().2,
        );
        #[cfg(not(feature = "voice"))]
        let state = VoiceRoomView::from_call(false, room, None, false, false);
        let (title, detail) = match state {
            VoiceRoomView::TextBuild => (
                tr("Voice not included", "Голос недоступен"),
                tr("This is the text-only build.", "Это текстовая сборка."),
            ),
            VoiceRoomView::Available => (
                tr("Voice channel", "Голосовой канал"),
                tr(
                    "Join using the call dock. Your microphone starts muted.",
                    "Войдите в звонок в нижней панели. Микрофон сначала выключен.",
                ),
            ),
            VoiceRoomView::OtherCall => (
                tr("Another call is active", "Уже открыт другой звонок"),
                tr(
                    "Leave that call before joining here.",
                    "Завершите его, чтобы войти сюда.",
                ),
            ),
            VoiceRoomView::Connecting => (
                tr("Connecting to voice", "Подключаемся к голосовому каналу"),
                {
                    #[cfg(feature = "voice")]
                    {
                        self.session
                            .attempt
                            .as_ref()
                            .map_or("", |a| a.stage().label())
                    }
                    #[cfg(not(feature = "voice"))]
                    {
                        ""
                    }
                },
            ),
            VoiceRoomView::Connected => (
                tr("Connected to voice", "На связи с голосовым каналом"),
                tr(
                    "Voice and shared-app audio are controlled independently.",
                    "Громкость голоса и звука трансляции регулируется отдельно.",
                ),
            ),
        };
        #[cfg(feature = "voice")]
        if state == VoiceRoomView::Connected {
            return self.call_grid(p, cx);
        }
        let panel = div()
            .id("selected-voice-room")
            .flex_1()
            .min_h_0()
            .overflow_y_scroll()
            .p(px(20.))
            .flex()
            .flex_col()
            .gap(px(12.))
            .child(
                div()
                    .flex()
                    .items_center()
                    .gap(px(10.))
                    .child(icon("voice", p.accent, 24.))
                    .child(heading("voice-room-state", title, 20.).aria_label(title)),
            )
            .child(fine(detail, p));
        #[cfg(not(feature = "voice"))]
        let _ = cx;
        panel.into_any_element()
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
                    "empty-chat-title",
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
        #[cfg(feature = "voice")]
        if self.call_here()
            && !self.call_chat
            && self.session.can_message(room)
            && (self.session.peer.active() || self.session.voice.shell_state().2)
        {
            return self.call_grid(p, cx);
        }
        if self.session.info(room).is_some_and(Space::is_voice) {
            return self.voice_room(room, p, cx);
        }
        let history_visible = !self
            .session
            .image_ui
            .viewer
            .as_ref()
            .is_some_and(|view| !view.thumbnail);
        if history_visible
            && self.session.can_message(room)
            && let Some(scope) = self.chat_actions.scope()
        {
            let pins = &self.session.pin_summaries;
            if let Some(pin) = pins.first()
                && let Some(key) = self.chat_actions.row(pin.id)
            {
                let preview = pin_preview(pin);
                let open = self.session.pinned_open;
                body = body.child(
                    div()
                        .id("pinned-message-strip")
                        .flex_none()
                        .px(px(20.))
                        .py(px(4.))
                        .flex()
                        .items_center()
                        .gap(px(6.))
                        .border_b_1()
                        .border_color(rgb(p.line))
                        .child(
                            div()
                                .w(px(3.))
                                .h(px(34.))
                                .rounded(px(1.5))
                                .bg(rgb(p.accent))
                                .flex_none(),
                        )
                        .child(
                            pin_action(
                                "pinned-message-primary",
                                tr("Pinned message", "Закреплённое сообщение"),
                                preview.clone(),
                                Intent::JumpToPin(key),
                                p,
                                cx,
                            )
                            .flex_1()
                            .min_w_0()
                            .h(px(44.))
                            .gap(px(8.))
                            .child(icon("pin", p.accent, 16.))
                            .child(
                                div()
                                    .flex()
                                    .flex_col()
                                    .min_w_0()
                                    .flex_1()
                                    .child(
                                        div()
                                            .text_size(px(12.))
                                            .line_height(px(16.))
                                            .text_color(rgb(p.accent))
                                            .truncate()
                                            .child(tr("Pinned message", "Закреплённое сообщение")),
                                    )
                                    .child(
                                        div()
                                            .text_size(px(13.))
                                            .line_height(px(18.))
                                            .min_w_0()
                                            .truncate()
                                            .child(preview),
                                    ),
                            ),
                        )
                        .when(self.session.pin_list_available(), |bar| {
                            bar.child(
                                btn(
                                    "pinned-messages-toggle",
                                    format!("{}", pins.len()),
                                    Some("pin"),
                                    Intent::PinnedMessages(scope),
                                    p,
                                    cx,
                                    Look::Compact(open),
                                )
                                .flex_none()
                                .aria_label(tr("All pinned messages", "Все закреплённые сообщения"))
                                .aria_description(pins.len().to_string())
                                .aria_expanded(open),
                            )
                        }),
                );
                if open && self.session.pin_list_available() {
                    let mut list = div()
                        .id("pinned-messages-list")
                        .max_h(px(180.))
                        .overflow_y_scroll()
                        .flex_none()
                        .px(px(20.))
                        .py(px(4.))
                        .flex()
                        .flex_col()
                        .gap(px(2.))
                        .bg(rgb(p.hover));
                    if let Some(error) = &self.session.pinned_failure {
                        list =
                            list.child(fine(localized_notice(error), p).text_color(rgb(p.danger)));
                    }
                    for pin in pins {
                        if let Some(key) = self.chat_actions.row(pin.id) {
                            let preview = pin_preview(pin);
                            let mut row = div()
                                .id(format!("pinned-message-{}", pin.id))
                                .flex()
                                .items_center()
                                .gap(px(6.));
                            row = row.child(
                                pin_action(
                                    format!("jump-pinned-{}", pin.id),
                                    tr("Go to message", "Перейти к сообщению"),
                                    preview.clone(),
                                    Intent::JumpToPin(key),
                                    p,
                                    cx,
                                )
                                .flex_1()
                                .min_w_0()
                                .h(px(32.))
                                .gap(px(8.))
                                .child(icon("pin", p.accent, 14.))
                                .child(div().min_w_0().flex_1().truncate().child(preview)),
                            );
                            if self.session.can_pin(room) {
                                row = row.child(
                                    btn(
                                        format!("unpin-listed-{}", pin.id),
                                        tr("Unpin", "Открепить"),
                                        None,
                                        Intent::MessageAction(
                                            key,
                                            None,
                                            chat_actions::MessageCommand::Pin(false),
                                        ),
                                        p,
                                        cx,
                                        Look::Compact(false),
                                    )
                                    .flex_none(),
                                );
                            }
                            list = list.child(row);
                        }
                    }
                    body = body.child(list);
                }
            }
            if self.session.pin_context.is_some()
                || matches!(
                    self.session.pending_request,
                    Some(Request::PinnedContext(..))
                )
            {
                body = body.child(
                    div()
                        .flex_none()
                        .px(px(20.))
                        .py(px(4.))
                        .flex()
                        .items_center()
                        .gap(px(8.))
                        .child(
                            fine(
                                if matches!(
                                    self.session.pending_request,
                                    Some(Request::PinnedContext(..))
                                ) {
                                    tr(
                                        "Opening pinned message…",
                                        "Открываем закреплённое сообщение…",
                                    )
                                } else {
                                    tr("Earlier messages", "Более ранние сообщения")
                                },
                                p,
                            )
                            .flex_1(),
                        )
                        .child(btn(
                            "pinned-back-latest",
                            tr("Back to latest", "К последним"),
                            None,
                            Intent::PinnedLatest(scope),
                            p,
                            cx,
                            Look::Compact(false),
                        )),
                );
            }
        }
        if let Some(view) = self
            .session
            .image_ui
            .viewer
            .as_ref()
            .filter(|v| v.room == room)
        {
            let mut controls = div()
                .flex()
                .flex_none()
                .items_center()
                .gap(px(8.))
                .child(fine(
                    if view.thumbnail {
                        tr("Image preview", "Предпросмотр изображения")
                    } else {
                        tr("Image", "Изображение")
                    },
                    p,
                ));
            if view.thumbnail {
                controls = controls.child(btn(
                    "open-full-image",
                    tr("Open image", "Открыть изображение"),
                    None,
                    Intent::ViewChatImage(room, view.id, false),
                    p,
                    cx,
                    Look::Plain,
                ));
            }
            controls = controls.child(btn(
                "close-chat-image",
                tr("Close", "Закрыть"),
                None,
                Intent::CloseChatImage,
                p,
                cx,
                Look::Plain,
            ));
            let preview = gpui::img(view.image.clone())
                .w_full()
                .object_fit(gpui::ObjectFit::Contain);
            if view.thumbnail {
                body = body.child(
                    div()
                        .flex_none()
                        .px(px(20.))
                        .py(px(8.))
                        .bg(rgb(p.hover))
                        .child(controls)
                        .child(preview.h(px(160.))),
                );
            } else {
                // Full-resolution bytes are fetched only on explicit Open.
                // Give this view the whole conversation region, not a tiny thumbnail.
                body = body.child(
                    div()
                        .flex_1()
                        .min_h_0()
                        .flex()
                        .flex_col()
                        .px(px(20.))
                        .py(px(8.))
                        .bg(rgb(p.hover))
                        .child(controls)
                        .child(div().flex_1().min_h_0().child(preview.size_full())),
                );
                return body.into_any_element();
            }
        }
        let mut list = div()
            .id("messages")
            .track_scroll(&self.scroller)
            .flex_1()
            .min_h_0()
            .overflow_y_scroll()
            .p(px(20.))
            .flex()
            .flex_col()
            .gap(px(14.));
        let error = self.session.messages_error(room);
        if let Some(label) = self.session.messages_error_label(room) {
            list = list.child(
                fine(label.clone(), p)
                    .id("messages-error")
                    .role(Role::Status)
                    .aria_label(label)
                    .text_color(rgb(p.danger)),
            );
        }
        let loading = self.session.can_message(room) && self.session.messages_loading(room);
        if loading {
            let label = tr("Loading messages…", "Загружаем сообщения…");
            let mut placeholder = div()
                .id("messages-loading")
                .role(Role::Status)
                .aria_label(label)
                .flex()
                .flex_col()
                .gap(px(8.))
                .child(fine(label, p));
            for w in [156., 224., 110.] {
                placeholder =
                    placeholder.child(div().w(px(w)).h(px(8.)).rounded(px(4.)).bg(rgb(p.hover)));
            }
            list = list.child(placeholder);
        } else if self.session.visible_messages().is_empty()
            && (error.is_none() || self.session.messages_loaded_for == Some(room))
        {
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
        for m in self.session.visible_messages() {
            list = list.child(
                div()
                    .flex()
                    .items_start()
                    .gap(px(10.))
                    .child(avatar(
                        format!("message-avatar-{}", m.id),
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
                                    .child(fine(crate::chat_time::label(m.created_at), p))
                                    .when(m.pinned, |row| {
                                        row.child(fine(tr("Pinned", "Закреплено"), p))
                                    })
                                    .children(
                                        self.chat_actions
                                            .row(m.id)
                                            .filter(|_| {
                                                !m.text.is_empty() || self.session.can_pin(room)
                                            })
                                            .map(|key| {
                                                let open = self.chat_actions.ticket(key).is_some();
                                                let mut trigger = btn(
                                                    format!("message-actions-{}", m.id),
                                                    "⋯",
                                                    None,
                                                    Intent::ToggleMessageActions(key),
                                                    p,
                                                    cx,
                                                    Look::Compact(open),
                                                )
                                                .aria_label(format!(
                                                    "{} · {}",
                                                    tr("Message actions", "Действия сообщения"),
                                                    m.name
                                                ))
                                                .aria_description(crate::chat_time::label(
                                                    m.created_at,
                                                ))
                                                .aria_expanded(open);
                                                if let Some(focus) =
                                                    self.message_action_focus.get(&m.id)
                                                {
                                                    trigger = trigger.track_focus(focus);
                                                }
                                                trigger
                                            }),
                                    ),
                            )
                            .child(
                                div()
                                    .id(format!("message-text-{}", m.id))
                                    .role(Role::Paragraph)
                                    .aria_label(m.text.clone())
                                    .mt(px(2.))
                                    .line_height(px(22.))
                                    .child(m.text.clone()),
                            )
                            .children(m.image.as_ref().map(|image| {
                                div()
                                    .flex()
                                    .flex_wrap()
                                    .items_center()
                                    .gap(px(5.))
                                    .child(fine(
                                        format!(
                                            "{} · {}×{} · {:.1} MB",
                                            tr("PNG image", "Изображение PNG"),
                                            image.width,
                                            image.height,
                                            image.bytes as f64 / (1024.0 * 1024.0)
                                        ),
                                        p,
                                    ))
                                    .child(btn(
                                        format!("preview-image-{}", m.id),
                                        tr("Preview", "Предпросмотр"),
                                        None,
                                        Intent::ViewChatImage(room, m.id, true),
                                        p,
                                        cx,
                                        Look::Plain,
                                    ))
                                    .child(btn(
                                        format!("open-image-{}", m.id),
                                        tr("Open image", "Открыть изображение"),
                                        None,
                                        Intent::ViewChatImage(room, m.id, false),
                                        p,
                                        cx,
                                        Look::Plain,
                                    ))
                            }))
                            .children(
                                self.chat_actions
                                    .row(m.id)
                                    .and_then(|key| {
                                        self.chat_actions.ticket(key).map(|ticket| (key, ticket))
                                    })
                                    .map(|(key, ticket)| {
                                        let mut actions = div()
                                            .id(format!("message-menu-{}", m.id))
                                            .flex()
                                            .items_center()
                                            .flex_wrap()
                                            .gap(px(4.))
                                            .pt(px(4.));
                                        if !m.text.is_empty() {
                                            actions = actions.child(btn(
                                                format!("copy-message-{}", m.id),
                                                tr("Copy text", "Копировать текст"),
                                                Some("clipboard"),
                                                Intent::MessageAction(
                                                    key,
                                                    Some(ticket),
                                                    chat_actions::MessageCommand::Copy,
                                                ),
                                                p,
                                                cx,
                                                Look::Compact(false),
                                            ));
                                        }
                                        if self.session.can_pin(room) {
                                            actions = actions.child(btn(
                                                format!("pin-message-{}", m.id),
                                                if m.pinned {
                                                    tr("Unpin", "Открепить")
                                                } else {
                                                    tr("Pin", "Закрепить")
                                                },
                                                None,
                                                Intent::MessageAction(
                                                    key,
                                                    Some(ticket),
                                                    chat_actions::MessageCommand::Pin(!m.pinned),
                                                ),
                                                p,
                                                cx,
                                                Look::Compact(false),
                                            ));
                                        }
                                        actions
                                    }),
                            ),
                    ),
            );
        }
        body = body.child(list);
        if self.session.can_message(room) {
            let uploading = self.session.image_uploading();
            let preparing = self.session.image_ui.preparing;
            let mut attachment = div()
                .flex_none()
                .px(px(16.))
                .pt(px(6.))
                .flex()
                .flex_col()
                .gap(px(6.));
            if let Some(notice) = &self.session.image_ui.notice {
                attachment = attachment.child(fine(notice.clone(), p).text_color(rgb(p.danger)));
            }
            if let Some(draft) = &self.session.image_ui.draft {
                let caption = attachment_preview_caption(
                    draft.png.len(),
                    tr("PNG attachment preview", "Предпросмотр PNG-вложения"),
                    tr("KB", "КБ"),
                    tr("MB", "МБ"),
                );
                let mut preview = div()
                    .flex()
                    .items_center()
                    .gap(px(8.))
                    .child(
                        div()
                            .id("chat-attachment-preview-image")
                            .role(Role::Image)
                            .aria_label(tr("Attachment image preview", "Предпросмотр изображения"))
                            .size(px(112.))
                            .flex_none()
                            .child(
                                gpui::img(draft.preview.clone())
                                    .size_full()
                                    .object_fit(gpui::ObjectFit::Contain),
                            ),
                    )
                    .child(
                        div().min_w_0().flex_1().child(
                            fine(caption.clone(), p)
                                .id("chat-attachment-preview-caption")
                                .role(Role::Label)
                                // AccessKit's Label has text in `value`, not
                                // `label`; UIA Name and AT-SPI Name use it.
                                .aria_value(caption)
                                .whitespace_normal(),
                        ),
                    );
                if uploading {
                    preview =
                        preview.child(fine(tr("Sending image…", "Отправляем изображение…"), p));
                } else if !preparing {
                    preview = preview
                        .child(btn(
                            "send-chat-image",
                            tr("Send image", "Отправить изображение"),
                            None,
                            Intent::SendChatImage(room, self.session.image_ui.generation()),
                            p,
                            cx,
                            Look::Primary,
                        ))
                        .child(btn(
                            "cancel-chat-image",
                            tr("Cancel", "Отмена"),
                            None,
                            Intent::CancelChatImage(room, self.session.image_ui.generation()),
                            p,
                            cx,
                            Look::Plain,
                        ));
                }
                attachment = attachment.child(preview);
            }
            if preparing {
                attachment = attachment.child(
                    div()
                        .flex()
                        .items_center()
                        .gap(px(8.))
                        .child(fine(tr("Preparing preview…", "Готовим предпросмотр…"), p))
                        .child(btn(
                            "cancel-image-prepare",
                            tr("Cancel", "Отмена"),
                            None,
                            Intent::CancelChatImage(room, self.session.image_ui.generation()),
                            p,
                            cx,
                            Look::Plain,
                        )),
                );
            }
            if preparing
                || self.session.image_ui.draft.is_some()
                || self.session.image_ui.notice.is_some()
            {
                body = body.child(attachment);
            }
            body = body.child(
                div()
                    .flex_none()
                    .px(px(16.))
                    .py(px(12.))
                    .flex()
                    .items_center()
                    .gap(px(8.))
                    .child({
                        let label = tr("Attach image", "Прикрепить изображение");
                        let help = tr(
                            "PNG up to 8 MB · Ctrl+V to paste an image",
                            "PNG до 8 МБ · Ctrl+V для вставки изображения",
                        );
                        if preparing || uploading {
                            div()
                                .id("pick-chat-image")
                                .role(Role::Button)
                                .aria_label(label)
                                .aria_description(tr(
                                    "Image preparation or upload in progress",
                                    "Идёт подготовка или отправка изображения",
                                ))
                                .size(px(42.))
                                .flex_none()
                                .flex()
                                .items_center()
                                .justify_center()
                                .rounded(px(7.))
                                .border_1()
                                .border_color(rgb(p.line))
                                .child(icon("paperclip", p.subtle, 19.))
                        } else {
                            btn(
                                "pick-chat-image",
                                label,
                                Some("paperclip"),
                                Intent::PickChatImage(room),
                                p,
                                cx,
                                Look::Symbol,
                            )
                            .size(px(42.))
                            .flex_none()
                            .justify_center()
                            .aria_description(help)
                            .tooltip(move |_, cx| {
                                cx.new(|_| AttachmentHelp {
                                    colors: p,
                                    label: help,
                                })
                                .into()
                            })
                        }
                    })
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
            .id("option-list")
            .w_full()
            .max_w(px(620.))
            .flex_none()
            .flex()
            .flex_col()
            .gap(px(16.));
        if self.session.account.is_some() {
            list = list.child(
                settings_group("settings-profile", tr("Profile", "Профиль"), p).child(btn(
                    "settings-open-profile",
                    tr("Edit profile", "Редактировать профиль"),
                    Some("people"),
                    Intent::Pane(Pane::Profile),
                    p,
                    cx,
                    Look::Setting,
                )),
            );
        }
        list = list.child(
            settings_group("settings-appearance", tr("Appearance", "Оформление"), p)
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
                    Look::Option,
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
                    Look::Option,
                ))
                .child(btn(
                    "motion",
                    format!(
                        "{}: {}",
                        relayhush_desktop::i18n::reduced_animations_label(),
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
                    Look::Toggle(prefs.reduce_motion),
                )),
        );
        #[allow(unused_mut)]
        let mut app = settings_group("settings-application", tr("Application", "Приложение"), p)
            .child(btn(
                "updates",
                tr("Updates", "Обновления"),
                Some("download"),
                Intent::Pane(Pane::Updates),
                p,
                cx,
                Look::Setting,
            ));
        #[cfg(feature = "voice")]
        if cfg!(windows) && self.session.account.is_some() {
            app = app.child(btn(
                "preview-owned-window",
                tr("Preview a window locally", "Предпросмотр окна на этом ПК"),
                Some("screen"),
                Intent::Pane(Pane::Screen),
                p,
                cx,
                Look::Setting,
            ));
        }
        #[cfg(windows)]
        {
            app = app
                .child(fine(tr("Diagnostics", "Диагностика"), p).mt(px(4.)))
                .child(fine(r"%LOCALAPPDATA%\Relayhush\diagnostics.log", p));
        }
        list = list.child(app);
        let mut audio = settings_group("settings-audio", tr("Audio", "Микрофон и звук"), p);
        #[cfg(feature = "voice")]
        {
            audio = audio.child(btn(
                "voice-settings",
                tr("Voice and audio", "Микрофон и звук"),
                Some("headphones"),
                Intent::Pane(Pane::Audio),
                p,
                cx,
                Look::Setting,
            ));
        }
        let shown = prefs.call_feedback_sounds;
        let owner = cx.entity().downgrade();
        audio = audio.child(
            btn(
                "call-sounds",
                format!(
                    "{}: {}",
                    tr("Call sounds", "Звуки звонка"),
                    if shown {
                        tr("On", "Вкл.")
                    } else {
                        tr("Off", "Выкл.")
                    }
                ),
                None,
                Intent::Feedback(shown),
                p,
                cx,
                Look::Toggle(shown),
            )
            // GPUI 0.3's default accessibility Click dispatches a pointer at the layout
            // centre. For a clipped scroll row that can activate nothing or the wrong row.
            // Let this one named preference take its own action, just like our range values.
            .on_a11y_action(gpui::AccessibleAction::Click, move |_, window, cx| {
                let _ = owner.update(cx, |shell, cx| {
                    shell.action(Intent::Feedback(shown), window, cx)
                });
            }),
        );
        list = list.child(audio);
        let mut hotkeys = settings_group(
            "settings-hotkeys",
            tr("Voice shortcuts", "Горячие клавиши"),
            p,
        );
        if cfg!(windows) {
            hotkeys = hotkeys.child(fine(
                tr(
                    "Global on Windows, even while playing.",
                    "В Windows работают и во время игры.",
                ),
                p,
            ));
        } else {
            hotkeys = hotkeys.child(fine(
                tr(
                    "Global shortcuts are available on Windows.",
                    "Глобальные сочетания доступны в Windows.",
                ),
                p,
            ));
        }
        list = list.child(hotkeys.child(self.shortcut_editor(prefs.hotkeys, p, cx)));
        if self.session.account.is_some() || self.session.remembered_origin.is_some() {
            let mut account = settings_group("settings-account", tr("Account", "Аккаунт"), p);
            if self.session.account.is_some() {
                account = account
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
                account = account.child(btn(
                    "forget",
                    tr("Forget saved login", "Забыть сохранённый вход"),
                    None,
                    Intent::Forget,
                    p,
                    cx,
                    Look::Plain,
                ));
            }
            list = list.child(account);
        }
        div()
            .id("options")
            .size_full()
            .min_h_0()
            .overflow_y_scroll()
            .p(px(20.))
            .child(list)
            .into_any_element()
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
                row = row.h(px(66.)).gap(px(8.));
                let title = if s.peer.active() {
                    &s.peer_label
                } else {
                    &s.call_label
                };
                let waiting =
                    connected && !deaf && !s.peer.active() && s.voice.shell_waiting_for_voice();
                let status = if waiting {
                    tr("Waiting for incoming voice", "Ждём подключения голоса")
                } else if connected {
                    tr("Voice", "На связи")
                } else {
                    tr("Connecting", "Соединение")
                };
                row =
                    row.child(div().size(px(7.)).rounded_full().bg(rgb(
                        if connected && !waiting {
                            p.live
                        } else {
                            p.accent
                        },
                    )))
                    .child(
                        div()
                            .id("voice-dock-status")
                            .role(Role::Status)
                            .aria_label(format!("{status} · {title}"))
                            .flex_1()
                            .min_w_0()
                            .truncate()
                            .child(format!("{status} · {title}")),
                    );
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
                if self.call_width > 540. {
                    row = row.child(div().flex_1());
                }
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
        #[cfg(feature = "voice")]
        if self.screen_focus.is_some() {
            return self.screen_viewer(p, cx);
        }
        let mut l = div()
            .id("screen-sources")
            .role(Role::Dialog)
            .flex_1()
            .min_h_0()
            .min_w_0()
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
            if cfg!(windows) {
                if let Some(message) = self
                    .session
                    .platform
                    .shell_capture_feedback(self.local_preview.image().is_some())
                {
                    l = l.child(
                        fine(message, p)
                            .id("capture-state")
                            .role(Role::Status)
                            .aria_label(message),
                    );
                }
                let preview_active = self.session.platform.shell_active_or_pending();
                let selected_target = self.session.platform.shell_selected_target();
                l = l.child(heading(
                    "source-title",
                    tr("Select a source", "Выберите источник"),
                    19.,
                ));
                let mut tabs = div().flex().flex_wrap().gap(px(8.));
                for (i, (tab, caption, glyph)) in [
                    (
                        ScreenSourceTab::Applications,
                        tr("Applications", "Приложения"),
                        "window",
                    ),
                    (
                        ScreenSourceTab::Monitors,
                        tr("Entire screen", "Весь экран"),
                        "screen",
                    ),
                ]
                .into_iter()
                .enumerate()
                {
                    tabs = tabs.child(
                        btn(
                            format!("source-tab-{i}"),
                            caption,
                            Some(glyph),
                            Intent::ScreenTab(tab),
                            p,
                            cx,
                            if self.screen_tab == tab {
                                Look::Selected
                            } else {
                                Look::Plain
                            },
                        )
                        .border_color(rgb(p.line))
                        .bg(rgb(if self.screen_tab == tab {
                            p.hover
                        } else {
                            p.field
                        })),
                    );
                }
                l = l.child(tabs).child(fine(tr("Choose a tile to start its local preview. Other sources are never captured.", "Нажмите на плитку для локального предпросмотра. Остальные источники не захватываются."), p));
                if self.screen_tab == ScreenSourceTab::Applications {
                    l = l.child(fine(tr("Window sharing requires Windows with isolated secondary-window capture. If unavailable, capture will not start (Windows 11 24H2+ is the verified route).", "Захват окна требует поддержки изоляции окон в Windows. Если её нет, захват не начнётся (проверенный вариант Windows 11 24H2 и новее)."), p));
                }
                if !preview_active {
                    l = l.child(
                        btn(
                            "list-windows",
                            tr("Refresh sources", "Обновить список источников"),
                            Some("screen"),
                            Intent::ScreenList,
                            p,
                            cx,
                            Look::Plain,
                        )
                        .bg(rgb(p.field))
                        .border_color(rgb(p.line)),
                    );
                }
                let targets = self.session.platform.shell_targets();
                let space = (self.call_width - 56.).max(200.);
                let card = if space >= 560. {
                    ((space - 12.) / 2.).min(520.)
                } else {
                    space.min(520.)
                };
                let image_height = (card - 18.) * 9. / 16.;
                let mut grid = div().w_full().flex().flex_wrap().items_start().gap(px(12.));
                let mut count = 0;
                for (n, t) in targets
                    .into_iter()
                    .enumerate()
                    .filter(|(_, t)| self.screen_tab.accepts(t.target))
                {
                    count += 1;
                    let selected = preview_active && selected_target == Some(t.target);
                    let glyph = if matches!(t.target, relayhush_platform::CaptureTarget::Window(_))
                    {
                        "window"
                    } else {
                        "screen"
                    };
                    let thumbnail = if selected && let Some(image) = self.local_preview.image() {
                        div()
                            .id("local-window-preview")
                            .role(Role::Image)
                            .aria_label(tr("Local preview", "Локальный предпросмотр"))
                            .h(px(image_height))
                            .w_full()
                            .relative()
                            .overflow_hidden()
                            .bg(rgb(p.rail))
                            .child(
                                gpui::img(image)
                                    .absolute()
                                    .inset_0()
                                    .size_full()
                                    .max_h_full()
                                    .max_w_full()
                                    .object_fit(gpui::ObjectFit::Contain),
                            )
                            .into_any_element()
                    } else {
                        div()
                            .h(px(image_height))
                            .w_full()
                            .rounded(px(8.))
                            .bg(rgb(p.rail))
                            .flex()
                            .items_center()
                            .justify_center()
                            .child(icon(glyph, if selected { p.accent } else { p.subtle }, 28.))
                            .into_any_element()
                    };
                    let tile = if selected || preview_active {
                        div()
                            .flex()
                            .flex_col()
                            .gap(px(7.))
                            .w(px(card))
                            .min_w_0()
                            .rounded(px(7.))
                            .border_1()
                            .border_color(rgb(if selected { p.accent } else { p.line }))
                            .bg(rgb(p.field))
                            .p(px(8.))
                            .child(thumbnail)
                            .child(
                                div()
                                    .text_size(px(13.))
                                    .font_weight(if selected {
                                        FontWeight::SEMIBOLD
                                    } else {
                                        FontWeight::NORMAL
                                    })
                                    .child(t.name),
                            )
                            .child(fine(
                                if selected {
                                    tr(
                                        "Selected · local preview",
                                        "Выбрано · локальный предпросмотр",
                                    )
                                } else {
                                    tr(
                                        "Stop current preview first",
                                        "Сначала остановите предпросмотр",
                                    )
                                },
                                p,
                            ))
                            .into_any_element()
                    } else {
                        // The complete tile, not only its title, is the explicit preview action.
                        btn(
                            format!("target-{n}"),
                            t.name,
                            None,
                            Intent::ScreenStart(t.target),
                            p,
                            cx,
                            Look::Plain,
                        )
                        .w(px(card))
                        .h(px(image_height + 52.))
                        .p(px(8.))
                        .flex_col()
                        .items_start()
                        .justify_between()
                        .bg(rgb(p.field))
                        .border_color(rgb(p.line))
                        .child(thumbnail)
                        .into_any_element()
                    };
                    grid = grid.child(tile);
                }
                if preview_active
                    && selected_target.is_some_and(|target| !self.screen_tab.accepts(target))
                {
                    l = l.child(fine(tr("The current preview belongs to the other tab. Stop it to choose another source.", "Текущий предпросмотр относится к другой вкладке. Остановите его, чтобы выбрать другой источник."), p));
                }
                if count == 0 {
                    l = l.child(fine(
                        tr(
                            "No sources in this tab. Refresh the list.",
                            "В этой вкладке нет источников. Обновите список.",
                        ),
                        p,
                    ));
                }
                l = l.child(grid).child(heading(
                    "capture-quality",
                    tr(
                        "Quality for the next share",
                        "Качество для следующей трансляции",
                    ),
                    17.,
                ));
                let mut qualities = div().flex().flex_wrap().gap(px(8.));
                for (i, choice) in media_view::MemberQuality::ALL.into_iter().enumerate() {
                    let caption = match choice {
                        media_view::MemberQuality::Adaptive => tr("Automatic", "Автоматически"),
                        media_view::MemberQuality::Economy => "480p · 15 FPS",
                        media_view::MemberQuality::Balanced => "720p · 30 FPS",
                    };
                    let selected = self.session.voice.shell_profile() == choice.transport();
                    if preview_active {
                        qualities = qualities.child(
                            div()
                                .h(px(36.))
                                .px(px(10.))
                                .flex()
                                .items_center()
                                .rounded(px(7.))
                                .border_1()
                                .border_color(rgb(if selected { p.accent } else { p.line }))
                                .bg(rgb(p.field))
                                .text_color(rgb(p.subtle))
                                .child(caption),
                        );
                    } else {
                        qualities =
                            qualities.child(
                                btn(
                                    format!("screen-quality-{i}"),
                                    caption,
                                    None,
                                    Intent::ShareQuality(choice),
                                    p,
                                    cx,
                                    if selected {
                                        Look::Selected
                                    } else {
                                        Look::Plain
                                    },
                                )
                                .bg(rgb(p.field))
                                .border_color(rgb(if selected { p.accent } else { p.line })),
                            );
                    }
                }
                l = l.child(qualities);
                if preview_active {
                    l = l.child(fine(
                        tr(
                            "Stop the current preview to change the capture quality.",
                            "Остановите предпросмотр для изменения качества захвата.",
                        ),
                        p,
                    ));
                }
                if !self.session.voice.is_sharing_requested() {
                    l = l.child(fine(tr("Application sound starts off. You may explicitly choose one app's sound after sharing starts.", "Звук приложения при запуске выключен. После начала трансляции можно отдельно выбрать звук приложения."), p));
                }
                let live = self.session.voice.shell_session().is_some();
                let sharing = self.session.voice.is_sharing_requested();
                if !live {
                    l=l.child(fine(tr("Local preview only. Nothing is sent until you join a call and choose Share.",
                        "Это предпросмотр на вашем компьютере. Изображение не отправляется, пока вы не войдёте в звонок и не нажмёте «Показать»."),p));
                }
                if live && !sharing && self.session.platform.can_share() {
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
                if sharing || self.session.platform.shell_active_or_pending() {
                    l = l.child(btn(
                        "stop-share",
                        if sharing {
                            tr("Stop sharing and capture", "Остановить показ и захват")
                        } else {
                            tr("Stop local preview", "Остановить предпросмотр")
                        },
                        None,
                        Intent::ScreenStop,
                        p,
                        cx,
                        Look::Danger,
                    ));
                }
                if !sharing {
                    l = l.child(
                        btn(
                            "cancel-source",
                            tr("Cancel", "Отмена"),
                            Some("back"),
                            Intent::Pane(Pane::Conversation),
                            p,
                            cx,
                            Look::Plain,
                        )
                        .bg(rgb(p.field))
                        .border_color(rgb(p.line)),
                    );
                }
            } else {
                l = l.child(fine(
                    tr(
                        "Selecting a capture source requires Windows.",
                        "Выбор источника захвата доступен в Windows.",
                    ),
                    p,
                ));
            }
            l = self.screen_sources(l, p, cx);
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
        self.sync_chat_actions(w, cx);
        // Resolve the requested stable ID against this exact render's child order,
        // rather than keeping an index that a worker reply could shift before layout.
        self.reconcile_timeline(w);
        let p = Colors::for_dark(self.dark);
        #[cfg(feature = "voice")]
        {
            self.screen_native_fullscreen = w.is_fullscreen();
        }
        #[cfg(feature = "voice")]
        if self.pane == Pane::Screen && self.session.account.is_some() {
            if let Some(focus) = self.screen_focus.as_ref() {
                self.local_preview.update(None, None);
                let available = self
                    .session
                    .voice
                    .shell_tracks()
                    .0
                    .iter()
                    .any(|t| focus.matches(self.session.voice.shell_session(), &t.track_sid));
                if available && !self.session.voice.shell_view_ended() {
                    let (g, f) = self.session.voice.shell_frames();
                    self.remote_preview.update(g, f);
                } else {
                    self.remote_preview.update(None, None);
                }
            } else {
                self.remote_preview.update(None, None);
                let (g, f) = self.session.platform.shell_frames(true);
                self.local_preview.update(g, f);
            }
        } else {
            if self.pane == Pane::Conversation
                && self.call_here()
                && !self.call_chat
                && self.session.voice.shell_sharing_live()
            {
                let (g, f) = self.session.platform.shell_frames(true);
                self.local_preview.update(g, f);
            } else {
                self.session.platform.hide_preview();
                self.local_preview.update(None, None);
            }
            self.remote_preview.update(None, None);
        }
        let layout = self.window_layout(w);
        #[cfg(feature = "voice")]
        {
            self.call_width = f32::from(w.viewport_size().width)
                - if layout == Layout::Columns { 290. } else { 0. };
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
            if self.pane == Pane::Participants
                || (self.pane == Pane::Screen && self.screen_focus.is_some())
                || (self.pane == Pane::Conversation && self.call_here())
            {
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
            .key_context(if self.capturing.is_some() {
                RECORDING_SCOPE
            } else {
                NAVIGATION_SCOPE
            })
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
            .on_modifiers_changed(
                cx.listener(|s, event: &gpui::ModifiersChangedEvent, _, cx| {
                    if s.capturing.is_some() {
                        s.shortcut_modifiers = event.modifiers;
                        cx.notify();
                    }
                }),
            )
            .on_action(cx.listener(|_, _: &Close, w, _| w.remove_window()))
            .on_action(cx.listener(|_, _: &TabNext, w, cx| w.focus_next(cx)))
            .on_action(cx.listener(|_, _: &TabPrev, w, cx| w.focus_prev(cx)))
            .on_action(cx.listener(|s, _: &Submit, w, cx| s.action(Intent::Submit, w, cx)))
            .on_action(cx.listener(|s, _: &CancelShortcut, w, cx| {
                s.cancel_capture();
                w.prevent_default();
                cx.stop_propagation();
                cx.notify();
            }))
            .on_action(cx.listener(|s, _: &Escape, w, cx| {
                if s.session.avatars.shell_has_crop() {
                    s.action(Intent::AvatarCancel, w, cx);
                    return;
                }
                #[cfg(feature = "voice")]
                if s.screen_escape(w, cx) {
                    return;
                }
                if s.pane == Pane::Conversation && s.session.image_navigation_active() {
                    s.action(Intent::CloseChatImage, w, cx);
                    w.prevent_default();
                    cx.stop_propagation();
                } else if s.session.pinned_open {
                    s.session.pinned_open = false;
                    w.prevent_default();
                    cx.stop_propagation();
                    cx.notify();
                } else if (s.session.pin_context.is_some()
                    || matches!(s.session.pending_request, Some(Request::PinnedContext(..))))
                    && let Some(scope) = s.chat_actions.scope()
                {
                    s.action(Intent::PinnedLatest(scope), w, cx);
                    w.prevent_default();
                    cx.stop_propagation();
                } else if s.chat_actions.open_row().is_some() {
                    s.close_chat_actions(w, cx);
                    w.prevent_default();
                    cx.stop_propagation();
                    cx.notify();
                } else {
                    s.action(Intent::Pane(s.pane.back(s.profile_return)), w, cx)
                }
            }));
        if self.session.avatars.shell_has_crop() {
            return root.child(self.crop_dialog(p, cx));
        }
        #[cfg(feature = "voice")]
        if self.pane == Pane::Screen
            && self.screen_native_fullscreen
            && self
                .screen_focus
                .as_ref()
                .is_some_and(|f| f.fullscreen_owned)
            && self.session.account.is_some()
        {
            return root.child(self.screen_viewer(p, cx));
        }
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
        if let Some(label) = self.session.update.corner_label() {
            header = header.child(btn(
                "update-corner",
                label,
                Some("download"),
                Intent::Pane(Pane::Updates),
                p,
                cx,
                Look::Primary,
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
        if !signed || layout.shows_chat() {
            center = center.child(self.content(p, cx));
        }
        let mut root = root.child(header);
        #[cfg(all(windows, target_arch = "x86_64", feature = "stable-client"))]
        if self.pane != Pane::Updates && self.session.update.can_install() && self.update_idle(cx) {
            root=root.child(div().flex().flex_none().flex_wrap().items_center().justify_between().gap(px(8.)).px(px(14.)).py(px(6.)).bg(rgb(p.field))
                .child(fine(tr("Checks the MSI with temporary GitHub CLI (~15 MB), then opens Setup for confirmation.","Проверка MSI через временную GitHub CLI (~15 МБ), затем подтверждение в установщике."),p))
                .child(btn("quick-install-msi",tr("Update and restart","Обновить и перезапустить"),Some("download"),Intent::InstallUpdate,p,cx,Look::Primary)));
        }
        root = root.child(center);
        if signed {
            root = root.child(self.dock(p, cx));
        }
        root
    }
}

mod contacts;
#[cfg(feature = "voice")]
mod native_media;
mod profile;

#[cfg(test)]
mod action_surface_regression {
    use super::*;
    #[test]
    fn attachment_caption_is_localized_and_never_rounds_a_tiny_png_to_zero_mb() {
        for (title, kb, mb) in [
            ("PNG attachment preview", "KB", "MB"),
            ("Предпросмотр PNG-вложения", "КБ", "МБ"),
        ] {
            assert_eq!(
                attachment_preview_caption(117, title, kb, mb),
                format!("{title} · <1 {kb}")
            );
            assert_eq!(
                attachment_preview_caption(1023, title, kb, mb),
                format!("{title} · <1 {kb}")
            );
            assert_eq!(
                attachment_preview_caption(1536, title, kb, mb),
                format!("{title} · 1.5 {kb}")
            );
            assert_eq!(
                attachment_preview_caption(1024 * 1024, title, kb, mb),
                format!("{title} · 1.0 {mb}")
            );
        }
    }
    #[test]
    fn actual_gpui_call_buttons_register_pointer_styles_only_once() {
        for dark in [true, false] {
            for look in [
                Look::Flat,
                Look::Option,
                Look::Setting,
                Look::Toggle(true),
                Look::Compact(false),
                Look::Compact(true),
                Look::Plain,
                Look::Symbol,
                Look::Danger,
                Look::Selected,
                Look::Primary,
            ] {
                for (id, call_key, hangup) in [
                    ("ordinary", false, false),
                    ("mic", true, false),
                    ("leave", true, true),
                ] {
                    // Real GPUI Elements immediately reject a second hover/active registration.
                    let _button = style_action_surface(
                        div().id(id),
                        look,
                        Colors::for_dark(dark),
                        call_key,
                        hangup,
                    );
                }
            }
        }
    }
}
