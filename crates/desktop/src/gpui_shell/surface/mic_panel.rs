use super::*;
impl Shell {
    pub(super) fn microphone_panel(&self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        let input = &self.input;
        let epoch = self.input_epoch();
        let devices = if epoch.is_some() {
            self.active_inputs()
                .into_iter()
                .map(|(d, active)| (d.id, d.name, active))
                .collect::<Vec<_>>()
        } else {
            input
                .list
                .iter()
                .map(|(id, name)| {
                    (
                        id.clone(),
                        name.clone(),
                        input.preferred.as_ref() == Some(id),
                    )
                })
                .collect()
        };
        let default = tr("System default", "По умолчанию в Windows");
        let selected = devices.iter().find(|(_, _, active)| *active);
        let current = selected
            .map(|(_, name, _)| name.as_str())
            .unwrap_or(default);
        let mut panel = div()
            .flex()
            .flex_col()
            .flex_none()
            .gap(px(10.))
            .pb(px(10.))
            .child(heading("microphones", tr("Microphone", "Микрофон"), 17.))
            .child(
                btn(
                    "mic-selector",
                    current.to_owned(),
                    Some("expand"),
                    Intent::InputList,
                    p,
                    cx,
                    Look::Plain,
                )
                .w_full()
                .h(px(42.))
                .bg(rgb(p.field))
                .border_color(rgb(if input.open { p.accent } else { p.line })),
            );
        if input.open {
            let mut list = div()
                .id("microphone-options")
                .max_h(px(210.))
                .overflow_y_scroll()
                .flex()
                .flex_col()
                .gap(px(3.))
                .bg(rgb(p.nav))
                .rounded(px(9.))
                .p(px(5.));
            if epoch.is_none() {
                list = list.child(
                    btn(
                        "mic-default",
                        default,
                        None,
                        Intent::PickInput(None, None),
                        p,
                        cx,
                        if input.preferred.is_none() {
                            Look::Selected
                        } else {
                            Look::Plain
                        },
                    )
                    .flex_none(),
                );
            }
            if devices.is_empty() {
                list = list.child(fine(tr("No microphones found", "Микрофоны не найдены"), p));
            }
            for (i, (id, name, active)) in devices.iter().enumerate() {
                let label = if devices.iter().filter(|(_, n, _)| n == name).count() > 1 {
                    format!("{name} · {}", i + 1)
                } else {
                    name.clone()
                };
                list = list.child(
                    btn(
                        format!("input-choice-{i}"),
                        label,
                        Some("mic"),
                        Intent::PickInput(Some(id.clone()), epoch),
                        p,
                        cx,
                        if *active { Look::Selected } else { Look::Plain },
                    )
                    .flex_none(),
                );
            }
            panel = panel.child(list);
        }
        if input.preferred.is_some() && selected.is_none() {
            panel = panel.child(
                fine(
                    tr(
                        "Saved input not active. Check your selection.",
                        "Сохранённый вход не активен. Проверьте выбор микрофона.",
                    ),
                    p,
                )
                .text_color(rgb(p.accent)),
            );
        }
        if self.microphone_busy() {
            panel = panel.child(fine(
                tr(
                    "Mute yourself before testing.",
                    "Перед проверкой выключите микрофон в звонке.",
                ),
                p,
            ));
        } else {
            let mut meter = div().flex().flex_1().min_w_0().gap(px(3.)).items_center();
            for i in 0..24 {
                let lit = (i * 100) < (input.level as usize * 24);
                let color = if !lit {
                    p.line
                } else if i > 21 {
                    p.danger
                } else if i > 17 {
                    p.accent
                } else {
                    p.live
                };
                meter = meter.child(div().flex_1().rounded(px(2.)).h(px(15.)).bg(rgb(color)));
            }
            panel=panel.child(div().flex().items_center().gap(px(16.)).child(btn("mic-test",
                if input.testing{tr("Stop test","Остановить тест")}else{tr("Test microphone","Проверить микрофон")},
                Some("mic"),Intent::TestMic,p,cx,if input.testing{Look::Danger}else{Look::Primary}).flex_none()).child(meter))
                .child(fine(if !input.note.is_empty(){input.note}else if input.testing{tr("Speak now. Only you can see the level.","Говорите. Уровень виден только вам.")}else{tr("10-second local level check. No recording or upload.","Проверка уровня длится 10 секунд. Звук не сохраняется и не отправляется.")},p));
        }
        panel.into_any_element()
    }
}
