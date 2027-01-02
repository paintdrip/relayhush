//! The shortcut editor is confined to this section; no edit is persisted before Apply.
use super::*;
use relayhush_desktop::{
    HotkeyAction, HotkeyBindings, HotkeyChord,
    hotkey_editor::{Candidate, EditError},
};

fn keycap(label: &str, p: Colors) -> Div {
    div()
        .flex_none()
        .min_w(px(28.))
        .px(px(6.))
        .py(px(2.))
        .rounded(px(4.))
        .border_1()
        .border_color(rgb(p.line))
        .bg(rgb(p.field))
        .text_size(px(13.))
        .line_height(px(19.))
        .text_center()
        .child(label.to_owned())
}
fn caps(label: &str, p: Colors) -> Div {
    div()
        .flex()
        .flex_wrap()
        .gap(px(4.))
        .items_center()
        .children(
            label
                .split('+')
                .filter(|s| !s.is_empty())
                .map(|s| keycap(s, p)),
        )
}
fn chord_caption(chord: Option<HotkeyChord>) -> String {
    chord
        .map(|c| c.display())
        .unwrap_or_else(|| tr("Not assigned", "Не назначено").into())
}
fn button(
    id: impl Into<SharedString>,
    label: &str,
    accessible: String,
    intent: Intent,
    p: Colors,
    cx: &mut Context<Shell>,
    look: Look,
) -> Stateful<Div> {
    let glyph = matches!(intent, Intent::CaptureKey(_)).then_some("keyboard");
    let direct = intent.clone();
    let owner = cx.entity().downgrade();
    btn(id, label.to_owned(), glyph, intent, p, cx, look)
        .aria_label(accessible)
        .on_a11y_action(gpui::AccessibleAction::Click, move |_, w, cx| {
            let _ = owner.update(cx, |shell, cx| shell.action(direct.clone(), w, cx));
        })
}
fn short_button(
    id: &'static str,
    label: &'static str,
    intent: Intent,
    p: Colors,
    cx: &mut Context<Shell>,
    look: Look,
) -> Stateful<Div> {
    button(id, label, label.to_owned(), intent, p, cx, look)
}
impl Shell {
    pub(super) fn shortcut_editor(
        &self,
        bindings: HotkeyBindings,
        p: Colors,
        cx: &mut Context<Self>,
    ) -> Div {
        let mut list = div().flex().flex_col().gap(px(5.));
        for (i, action) in HotkeyAction::ALL.into_iter().enumerate() {
            let current = chord_caption(bindings.chord(action));
            let selected = self.capturing.is_some_and(|edit| edit.action == action);
            let accessible = format!("{}: {current}", action.localized_label());
            let change = button(
                format!("hotkey-{i}"),
                tr("Change", "Изменить"),
                accessible,
                Intent::CaptureKey(action),
                p,
                cx,
                if selected {
                    Look::Selected
                } else {
                    Look::Plain
                },
            )
            .aria_description(tr("Change this shortcut", "Изменить это сочетание"))
            .track_focus(&self.shortcut_rows[i]);
            list = list.child(
                div()
                    .flex()
                    .flex_wrap()
                    .items_center()
                    .gap(px(8.))
                    .py(px(5.))
                    .border_b_1()
                    .border_color(rgb(p.line))
                    .child(
                        div()
                            .min_w(px(144.))
                            .flex_1()
                            .child(action.localized_label()),
                    )
                    .child(
                        div()
                            .flex()
                            .flex_wrap()
                            .max_w(gpui::relative(1.0))
                            .min_w_0()
                            .items_center()
                            .gap(px(6.))
                            .child(if bindings.chord(action).is_some() {
                                caps(&current, p)
                            } else {
                                fine(current, p)
                            })
                            .child(change),
                    ),
            );
            if selected {
                let edit = self.capturing.unwrap();
                let mut pane = div()
                    .flex()
                    .flex_col()
                    .gap(px(8.))
                    .p(px(12.))
                    .rounded(px(6.))
                    .border_1()
                    .border_color(rgb(p.accent))
                    .child(
                        div()
                            .font_weight(FontWeight::SEMIBOLD)
                            .child(tr("Press a new shortcut", "Нажмите новое сочетание")),
                    )
                    .child(fine(
                        tr(
                            "All call shortcuts are paused until you apply or cancel.",
                            "Горячие клавиши звонка приостановлены до сохранения или отмены.",
                        ),
                        p,
                    ));
                let mut pending = match edit.candidate {
                    Candidate::Waiting => {
                        let m = self.shortcut_modifiers;
                        let held = [(m.control, "Ctrl"), (m.shift, "Shift"), (m.alt, "Alt")]
                            .into_iter()
                            .filter_map(|(pressed, label)| pressed.then_some(label))
                            .collect::<Vec<_>>()
                            .join("+");
                        if held.is_empty() {
                            div()
                        } else {
                            caps(&held, p)
                        }
                    }
                    Candidate::Selected(chord) => {
                        // `None` is an explicit pending clear, never a waiting state.
                        let current = chord_caption(chord);
                        if chord.is_some() {
                            caps(&current, p)
                        } else {
                            fine(current, p)
                        }
                    }
                    Candidate::Rejected(Some(chord), _) => caps(&chord.display(), p),
                    Candidate::Rejected(None, _) => {
                        fine(tr("No valid shortcut", "Нет допустимого сочетания"), p)
                    }
                };
                let status = match edit.candidate {
                    Candidate::Waiting => tr("Waiting for keys…", "Ожидание нажатия…").to_owned(),
                    Candidate::Selected(value) => format!(
                        "{}: {}",
                        tr("Pending", "Будет назначено"),
                        chord_caption(value)
                    ),
                    Candidate::Rejected(_, EditError::Conflict(other)) => format!(
                        "{}: {}",
                        tr("Already assigned", "Уже назначено"),
                        other.localized_label()
                    ),
                    Candidate::Rejected(_, EditError::Reserved) => tr(
                        "Reserved system or editor shortcut. Choose another.",
                        "Системное или служебное сочетание. Выберите другое.",
                    )
                    .to_owned(),
                    Candidate::Rejected(_, EditError::Unsupported) => tr(
                        "Use a function key or a letter with Ctrl, Alt or Shift.",
                        "Используйте F-клавишу или букву с Ctrl, Alt или Shift.",
                    )
                    .to_owned(),
                };
                pending = pending.child(
                    div()
                        .id("hotkey-pending-status")
                        .accessibility_id("hotkey-pending-status")
                        .role(Role::Status)
                        .aria_label(status.clone())
                        .text_size(px(13.))
                        .text_color(rgb(if matches!(edit.candidate, Candidate::Rejected(..)) {
                            p.danger
                        } else {
                            p.subtle
                        }))
                        .child(status),
                );
                pane = pane.child(pending).child(
                    div()
                        .flex()
                        .flex_wrap()
                        .gap(px(8.))
                        .items_center()
                        .children(
                            [
                                ("Esc", tr("Cancel", "Отмена")),
                                ("Delete", tr("Clear", "Очистить")),
                                ("Enter", tr("Apply", "Сохранить")),
                            ]
                            .into_iter()
                            .map(|(key, label)| {
                                div()
                                    .flex()
                                    .flex_none()
                                    .items_center()
                                    .gap(px(4.))
                                    .child(keycap(key, p))
                                    .child(fine(label, p))
                            }),
                        ),
                );
                let mut actions = div().flex().flex_wrap().gap(px(4.)).items_center();
                if matches!(edit.candidate, Candidate::Selected(_)) {
                    actions = actions.child(short_button(
                        "hotkey-apply",
                        tr("Apply", "Сохранить"),
                        Intent::ApplyKey,
                        p,
                        cx,
                        Look::Primary,
                    ));
                } else {
                    actions = actions.child(
                        div()
                            .px(px(10.))
                            .h(px(36.))
                            .flex()
                            .items_center()
                            .rounded(px(6.))
                            .bg(rgb(p.field))
                            .text_color(rgb(p.subtle))
                            .child(tr("Apply", "Сохранить")),
                    );
                }
                actions = actions
                    .child(short_button(
                        "hotkey-cancel",
                        tr("Cancel", "Отмена"),
                        Intent::CancelKey,
                        p,
                        cx,
                        Look::Plain,
                    ))
                    .child(short_button(
                        "hotkey-clear",
                        tr("Clear", "Очистить"),
                        Intent::ClearKey,
                        p,
                        cx,
                        Look::Plain,
                    ))
                    .child(short_button(
                        "hotkey-default",
                        tr("Default", "По умолчанию"),
                        Intent::DefaultKey,
                        p,
                        cx,
                        Look::Plain,
                    ));
                pane = pane
                    .child(actions)
                    .child(fine(tr("Other keys:", "Другие клавиши:"), p));
                let alternate = [
                    (0x13, "Pause"),
                    (0x91, "Scroll Lock"),
                    (0x05, "Mouse X1"),
                    (0x06, "Mouse X2"),
                ];
                let mut alternatives = div().flex().flex_wrap().gap(px(4.));
                for (key, label) in alternate {
                    alternatives = alternatives.child(short_button(
                        label,
                        relayhush_desktop::hotkey_label(label),
                        Intent::AlternateKey(key),
                        p,
                        cx,
                        Look::Plain,
                    ));
                }
                list = list.child(pane.child(alternatives));
            }
        }
        if self.capturing.is_none() {
            list = list.child(short_button(
                "hotkey-reset-all",
                tr("Reset all shortcuts", "Сбросить все горячие клавиши"),
                Intent::ResetKeys,
                p,
                cx,
                Look::Plain,
            ));
        }
        list.child(fine(
            tr(
                "One action per main key, even with different modifiers.",
                "Одна команда на основную клавишу, даже с разными модификаторами.",
            ),
            p,
        ))
    }
}
