use super::*;
impl Shell {
    pub(super) fn contacts(&self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        let mut list = div()
            .id("contact-list")
            .overflow_y_scroll()
            .p(px(20.))
            .flex()
            .flex_col()
            .gap(px(8.))
            .child(btn(
                "add-friend",
                tr("Add a friend", "Добавить друга"),
                Some("plus"),
                Intent::Pane(Pane::AddFriend),
                p,
                cx,
                Look::Plain,
            ));
        let f = &self.session.friends;
        if self.session.control.busy()
            && matches!(self.session.pending_request, Some(Request::Friends))
        {
            list = list.child(fine(tr("Loading contacts…", "Загружаем контакты…"), p));
        } else if f.friends.is_empty()
            && f.incoming.is_empty()
            && f.outgoing.is_empty()
            && f.blocked.is_empty()
        {
            list = list.child(fine(
                tr(
                    "No contacts yet. Add a friend by their account number.",
                    "Контактов пока нет. Добавьте друга по номеру аккаунта.",
                ),
                p,
            ));
        }
        for (group, people) in [
            ("friends", &f.friends),
            ("incoming", &f.incoming),
            ("outgoing", &f.outgoing),
            ("blocked", &f.blocked),
        ] {
            if people.is_empty() {
                continue;
            }
            let heading_ = match group {
                "friends" => tr("Friends", "Друзья"),
                "incoming" => tr("Incoming requests", "Входящие заявки"),
                "outgoing" => tr("Sent requests", "Отправленные заявки"),
                _ => tr("Blocked", "Заблокированы"),
            };
            list = list.child(heading(group, heading_, 17.).mt(px(12.)));
            for person in people {
                let id = person.user_id;
                let name = if person.name.is_empty() {
                    format!("#{id}")
                } else {
                    person.name.clone()
                };
                let mut row = div().flex().flex_wrap().items_center().gap(px(8.));
                if group == "friends" {
                    let status = crate::presence_label(
                        self.session
                            .presence
                            .known(std::time::Instant::now(), person.online),
                    );
                    row = row
                        .child(avatar(
                            format!("contact-avatar-{id}"),
                            &name,
                            32.,
                            p,
                            self.session.avatars.shell_picture(id),
                        ))
                        .child(
                            div()
                                .id(format!("friend-presence-{id}"))
                                .role(Role::Status)
                                .aria_label(style::contact_action_label(status, &name, id))
                                .text_size(px(13.))
                                .text_color(rgb(p.subtle))
                                .child(status),
                        )
                        .child(
                            btn(
                                format!("friend-{id}"),
                                name.clone(),
                                Some("chat"),
                                Intent::OpenDm(id),
                                p,
                                cx,
                                Look::Plain,
                            )
                            .aria_label(style::contact_action_label(
                                tr("Open direct message", "Открыть личный чат"),
                                &name,
                                id,
                            ))
                            .on_mouse_down(
                                gpui::MouseButton::Right,
                                cx.listener(move |s, _, w, cx| {
                                    s.action(Intent::ContactMenu(id), w, cx)
                                }),
                            ),
                        );
                } else {
                    row = row.child(div().child(name.clone()));
                    if group == "incoming" {
                        for (accept, label) in [
                            (true, tr("Accept", "Принять")),
                            (false, tr("Decline", "Отклонить")),
                        ] {
                            row = row.child(btn(
                                format!("respond-{id}-{accept}"),
                                label,
                                None,
                                Intent::Respond(id, accept),
                                p,
                                cx,
                                Look::Plain,
                            ));
                        }
                    }
                }
                row = row.child(
                    btn(
                        format!("contact-options-{id}"),
                        tr("Options", "Действия"),
                        Some("menu"),
                        Intent::ContactMenu(id),
                        p,
                        cx,
                        Look::Plain,
                    )
                    .aria_label(style::contact_action_label(
                        tr("Options", "Действия"),
                        &name,
                        id,
                    )),
                );
                list = list.child(row);
                if self.contact_menu != Some(id) {
                    continue;
                }
                if let Some((who, kind)) = self.confirm_relation.filter(|(who, _)| *who == id) {
                    let verb = match kind {
                        Relation::Remove => tr("Remove this contact?", "Удалить этот контакт?"),
                        Relation::Block => tr("Block this account?", "Заблокировать этот аккаунт?"),
                        Relation::Unblock => {
                            tr("Unblock this account?", "Разблокировать этот аккаунт?")
                        }
                    };
                    list = list
                        .child(fine(format!("{verb} {name} (#{who})"), p))
                        .child(btn(
                            format!("confirm-contact-{id}"),
                            tr("Confirm", "Подтвердить"),
                            None,
                            Intent::Relation(id, kind, true),
                            p,
                            cx,
                            Look::Danger,
                        ))
                        .child(btn(
                            format!("cancel-contact-{id}"),
                            tr("Cancel", "Отмена"),
                            None,
                            Intent::ContactMenu(id),
                            p,
                            cx,
                            Look::Plain,
                        ));
                    continue;
                }
                for (kind, label, allow) in [
                    (
                        Relation::Remove,
                        tr("Remove", "Удалить"),
                        group == "friends" || group == "outgoing",
                    ),
                    (
                        Relation::Block,
                        tr("Block", "Заблокировать"),
                        group != "blocked",
                    ),
                    (
                        Relation::Unblock,
                        tr("Unblock", "Разблокировать"),
                        group == "blocked",
                    ),
                ] {
                    if allow {
                        list = list.child(btn(
                            format!("relation-{id}-{label}"),
                            label,
                            None,
                            Intent::Relation(id, kind, false),
                            p,
                            cx,
                            Look::Plain,
                        ));
                    }
                }
            }
        }
        list.into_any_element()
    }
}
