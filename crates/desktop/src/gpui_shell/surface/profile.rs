use super::*;
impl Shell {
    pub(super) fn profile(&self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        let mut list = div()
            .id("profile-actions")
            .w_full()
            .max_w(px(480.))
            .flex()
            .flex_col()
            .gap(px(12.));
        if let Some(account) = &self.session.account {
            let (busy, notice) = self.session.avatars.shell_details();
            list = list
                .child(heading("settings-profile-photo", tr("Profile photo", "Фото профиля"),20.).mt(px(12.)))
                .child(div().flex().items_center().gap(px(14.))
                    .child(avatar("profile-settings-avatar",&account.name,72.,p,self.session.avatars.shell_picture(account.user_id)))
                    .child(div().flex().flex_col().gap(px(4.)).min_w_0()
                        .child(account.name.clone())
                        .child(fine(tr("PNG up to 2 MB. Visible to friends and shared group members.",
                              "PNG до 2 МБ. Видно друзьям и участникам общих групп."),p))));
            if !busy {
                list = list.child(
                    div()
                        .flex()
                        .flex_wrap()
                        .gap(px(8.))
                        .child(btn(
                            "pick-avatar",
                            tr("Choose a PNG…", "Выбрать PNG…"),
                            None,
                            Intent::AvatarPicker,
                            p,
                            cx,
                            Look::Plain,
                        ))
                        .child(btn(
                            "remove-avatar",
                            tr("Remove photo", "Удалить фото"),
                            None,
                            Intent::AvatarApply(true),
                            p,
                            cx,
                            Look::Danger,
                        )),
                );
            } else {
                list = list.child(fine(tr("Waiting for your photo…", "Ожидаем фото…"), p));
            }
            if let Some(n) = notice {
                list = list.child(fine(n, p));
            }
            list = list
                .child(div().h(px(1.)).bg(rgb(p.line)).mt(px(8.)))
                .child(heading(
                    "profile-name",
                    tr("Display name", "Отображаемое имя"),
                    20.,
                ))
                .child(fine(
                    tr(
                        "Your account ID and memberships stay the same.",
                        "ID аккаунта и участие в группах не изменятся.",
                    ),
                    p,
                ))
                .child(self.form.clone());
            let name = self.form.read(cx).value().trim();
            if !self.session.control.busy() && name != account.name {
                list = list.child(btn(
                    "save-profile-name",
                    tr("Save name", "Сохранить имя"),
                    None,
                    Intent::RenameProfile,
                    p,
                    cx,
                    Look::Primary,
                ));
            }
            if matches!(self.session.pending_request, Some(Request::Rename(_))) {
                list = list.child(fine(tr("Saving name…", "Сохранение имени…"), p));
            }
            if !self.session.notice.is_empty() {
                list = list.child(fine(localized_notice(&self.session.notice), p));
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

    pub(in crate::gpui_shell) fn crop_dialog(
        &self,
        p: Colors,
        cx: &mut Context<Self>,
    ) -> AnyElement {
        let preview = self.session.avatars.shell_crop_picture();
        let circle = avatar("crop-preview", "", 176., p, preview)
            .cursor_pointer()
            .on_mouse_down(
                gpui::MouseButton::Left,
                cx.listener(|s, e: &gpui::MouseDownEvent, _, cx| {
                    s.crop_drag = Some((e.position.x.into(), e.position.y.into()));
                    cx.notify();
                }),
            )
            .on_mouse_move(cx.listener(|s, e: &gpui::MouseMoveEvent, _, cx| {
                if e.pressed_button == Some(gpui::MouseButton::Left) {
                    let next = (f32::from(e.position.x), f32::from(e.position.y));
                    if let Some(previous) = s.crop_drag.replace(next) {
                        s.session.avatars.shell_adjust(
                            (previous.0 - next.0) / 176.,
                            (previous.1 - next.1) / 176.,
                            1.,
                        );
                        cx.notify();
                    }
                }
            }))
            .on_mouse_up(
                gpui::MouseButton::Left,
                cx.listener(|s, _, _, _| s.crop_drag = None),
            )
            .on_mouse_up_out(
                gpui::MouseButton::Left,
                cx.listener(|s, _, _, _| s.crop_drag = None),
            );
        let controls = [
            (
                "crop-left",
                tr("Left", "Влево"),
                Intent::AvatarCrop(0.10, 0., 1.),
            ),
            (
                "crop-right",
                tr("Right", "Вправо"),
                Intent::AvatarCrop(-0.10, 0., 1.),
            ),
            (
                "crop-up",
                tr("Up", "Вверх"),
                Intent::AvatarCrop(0., 0.10, 1.),
            ),
            (
                "crop-down",
                tr("Down", "Вниз"),
                Intent::AvatarCrop(0., -0.10, 1.),
            ),
            (
                "crop-zoom-out",
                tr("Zoom out", "Уменьшить"),
                Intent::AvatarCrop(0., 0., 1. / 1.2),
            ),
            (
                "crop-zoom-in",
                tr("Zoom in", "Увеличить"),
                Intent::AvatarCrop(0., 0., 1.2),
            ),
        ];
        div()
            .id("avatar-crop-modal")
            .role(Role::Dialog)
            .aria_label(tr("Crop profile photo", "Кадрирование фото профиля"))
            .flex_1()
            .min_h_0()
            .min_w_0()
            .flex()
            .items_center()
            .justify_center()
            .bg(rgb(p.rail))
            .p(px(12.))
            .child(
                div()
                    .id("avatar-crop-scroll")
                    .overflow_y_scroll()
                    .max_h_full()
                    .w_full()
                    .max_w(px(410.))
                    .p(px(20.))
                    .rounded(px(8.))
                    .border_1()
                    .border_color(rgb(p.line))
                    .bg(rgb(p.canvas))
                    .flex()
                    .flex_col()
                    .gap(px(12.))
                    .child(heading(
                        "crop-avatar",
                        tr("Crop profile photo", "Кадрирование фото профиля"),
                        20.,
                    ))
                    .child(fine(
                        tr(
                            "Drag the image or use the controls to choose your crop.",
                            "Переместите фото мышью или кнопками и выберите масштаб.",
                        ),
                        p,
                    ))
                    .child(div().w_full().flex().justify_center().child(circle))
                    .child(
                        div()
                            .flex()
                            .flex_wrap()
                            .gap(px(6.))
                            .justify_center()
                            .children(controls.into_iter().map(|(id, label, action)| {
                                btn(id, label, None, action, p, cx, Look::Plain)
                            })),
                    )
                    .child(
                        div()
                            .flex()
                            .flex_wrap()
                            .justify_end()
                            .gap(px(8.))
                            .child(btn(
                                "cancel-avatar-crop",
                                tr("Cancel", "Отмена"),
                                None,
                                Intent::AvatarCancel,
                                p,
                                cx,
                                Look::Plain,
                            ))
                            .child(btn(
                                "apply-avatar",
                                tr("Save photo", "Сохранить фото"),
                                None,
                                Intent::AvatarApply(false),
                                p,
                                cx,
                                Look::Primary,
                            )),
                    ),
            )
            .into_any_element()
    }
}
