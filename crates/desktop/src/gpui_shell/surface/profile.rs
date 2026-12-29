use super::*;
impl Shell {
    pub(super) fn profile(&self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        let mut list = div()
            .id("profile-actions")
            .w_full()
            .max_w(px(480.))
            .flex()
            .flex_col()
            .gap(px(8.));
        if let Some(account) = &self.session.account {
            let (file, valid, busy, notice) = self.session.avatars.shell_details();
            list = list
                .child(
                    heading(
                        "settings-profile-photo",
                        tr("Profile photo", "Фото профиля"),
                        20.,
                    )
                    .mt(px(12.)),
                )
                .child(avatar(
                    "profile-settings-avatar",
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
        div()
            .id("profile-scroll")
            .flex_1()
            .min_h_0()
            .overflow_y_scroll()
            .p(px(20.))
            .child(list)
            .into_any_element()
    }
}
