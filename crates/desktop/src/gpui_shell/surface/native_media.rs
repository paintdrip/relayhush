use super::*;
fn stream_control(
    status: crate::participant_mix_ui::StreamAudio,
) -> Option<(&'static str, Option<bool>)> {
    use crate::participant_mix_ui::StreamAudio;
    Some(match status {
        StreamAudio::Available => (tr("Listen to stream", "Слушать трансляцию"), Some(true)),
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
        _ => return None,
    })
}

fn relayhush_headset_member() -> bool {
    #[cfg(feature = "voice")]
    {
        relayhush_media::participant_gain_supported()
    }
    #[cfg(not(feature = "voice"))]
    {
        false
    }
}

impl Shell {
    pub(super) fn audio_devices(&self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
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
            .gap(px(8.));
        #[cfg(windows)]
        {
            l = l.child(self.microphone_panel(p, cx));
        }
        l=l.child(fine(
                tr(
                    "New calls start muted. Changing the microphone does not authorize capture.",
                    "При входе микрофон выключен. Выбор устройства не включает передачу.",
                ),
                p,
            ))
            .child(fine(
                if cfg!(feature = "voice") && relayhush_headset_member() {
                    tr("Use headphones; echo cancellation is off. Automatic gain is off; noise suppression is on.",
                       "Используйте наушники: эхоподавление отключено. Автоусиление выключено, шумоподавление включено.")
                } else {
                    tr("Headphones recommended. This development build does not verify echo settings.",
                       "Рекомендуем наушники. Эта сборка не проверяет настройки эхоподавления.")
                },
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
                    Intent::Overlay(media_view::HudControl::Visible),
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
                    Intent::Overlay(media_view::HudControl::HideWhenSharing),
                    p,
                    cx,
                    Look::Plain,
                ));
        }
        // A signed-out page has only local preferences. Never ask a stale live
        // device or transport worker for a roster or devices without an account.
        let epoch = self.session.account.as_ref().and_then(|_| {
            self.session
                .peer
                .shell_remote()
                .map(|(_, e, _)| (e, true))
                .or_else(|| self.session.voice.shell_session().map(|e| (e, false)))
        });
        let Some((epoch, peer)) = epoch else {
            let note = if cfg!(windows) {
                tr(
                    "Join a call to change audio output.",
                    "Устройство вывода можно выбрать в звонке.",
                )
            } else {
                tr(
                    "System devices are used automatically. Join a call to choose a different microphone or output.",
                    "По умолчанию используются системные устройства. Войдите в звонок, чтобы выбрать другой микрофон или наушники.",
                )
            };
            return l
                .child(
                    fine(note, p)
                        .id("audio-no-call-guidance")
                        .role(Role::Paragraph)
                        .aria_label(note),
                )
                .into_any_element();
        };
        for (dir, caption) in [
            (Direction::Input, tr("Microphone", "Микрофон")),
            (Direction::Output, tr("Audio output", "Устройство вывода")),
        ] {
            if cfg!(windows) && dir == Direction::Input {
                continue;
            }
            l = l.child(
                heading(
                    if dir == Direction::Input {
                        "microphones"
                    } else {
                        "speakers"
                    },
                    caption,
                    17.,
                )
                .mt(px(12.)),
            );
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
                l = l.child(
                    btn(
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
                    )
                    .role(Role::RadioButton)
                    .aria_toggled(if selected {
                        gpui::Toggled::True
                    } else {
                        gpui::Toggled::False
                    }),
                );
            }
        }
        if !peer {
            let (noise, capability, flags) = self.session.voice.shell_processing();
            l = l.child(
                heading(
                    "noise-processing",
                    tr("Noise processing", "Шумоподавление"),
                    17.,
                )
                .mt(px(12.)),
            );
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
    pub(super) fn participants(&self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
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
            let mix_label = style::contact_action_label(
                tr("Adjust local sound", "Настроить громкость"),
                &name,
                t.id,
            );
            panel = panel.child(
                div()
                    .flex()
                    .items_center()
                    .gap(px(8.))
                    .child(avatar(
                        format!("participant-avatar-{}", t.id),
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
                        .aria_label(mix_label)
                        .on_mouse_down(
                            gpui::MouseButton::Right,
                            cx.listener(move |s, _, w, cx| s.action(Intent::MixOpen(t.id), w, cx)),
                        ),
                    )
                    .when(pending && self.mix_open == Some(t.id), |el| {
                        el.child(fine(tr("Applying…", "Применяем…"), p))
                    }),
            );
            if self.mix_open != Some(t.id) {
                continue;
            }
            // Keep each lane and the separately authorized stream stop in the tree
            // while awaiting an actual receipt. Never display an unconfirmed value.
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
                        .child(self.gain_bar(
                            t,
                            stream,
                            media_view::GainReading {
                                level: shown,
                                pending,
                            },
                            label,
                            p,
                            cx,
                        ))
                        .child(fine(format!("{shown}%"), p));
                }
                row = row.child(btn(
                    format!("lane-{}-{stream}", t.id),
                    match (stream, muted) {
                        (false, false) => tr("Mute voice", "Выключить голос"),
                        (false, true) => tr("Unmute voice", "Включить голос"),
                        (true, false) => tr("Mute stream", "Приглушить трансляцию"),
                        (true, true) => tr("Unmute stream", "Вернуть звук трансляции"),
                    },
                    None,
                    Intent::MixSet(t, stream, None),
                    p,
                    cx,
                    Look::Plain,
                ));
                panel = panel.child(row);
            }
            // Opt-in belongs to an exact published track and a live receiver epoch,
            // never just to a display name or stored gain. A republish requires new consent.
            if !t.peer && self.session.voice.shell_session() == Some(t.epoch) {
                let (_, audio, _) = self.session.voice.shell_tracks();
                for (i, (track, status)) in
                    audio.into_iter().enumerate().filter(|(_, (track, _))| {
                        crate::participant_mix_ui::remote_user(&track.participant) == Some(t.id)
                    })
                {
                    if let Some((caption, Some(on))) = stream_control(status) {
                        panel = panel.child(btn(
                            format!("participant-track-{}-{i}", t.id),
                            caption,
                            Some("headphones"),
                            Intent::Listen(track.track_sid, t.epoch, on),
                            p,
                            cx,
                            Look::Plain,
                        ));
                    }
                }
            }
        }
        panel.into_any_element()
    }
    fn gain_bar(
        &self,
        t: MixTarget,
        stream: bool,
        state: media_view::GainReading,
        label: &'static str,
        p: Colors,
        cx: &mut Context<Self>,
    ) -> Stateful<Div> {
        use gpui::{AccessibleAction, MouseButton};
        let gain = state.level;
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
        let owner = cx.entity().downgrade();
        let range_owner = owner.clone();
        let change = move |key: &'static str| {
            let owner = owner.clone();
            move |w: &mut Window, cx: &mut gpui::App| {
                if let Some(value) = state.key(key) {
                    let _ = owner.update(cx, |s, cx| {
                        s.action(Intent::MixSet(t, stream, Some(value)), w, cx)
                    });
                }
            }
        };
        let increase = change("right");
        let decrease = change("left");
        div()
            .id(format!("gain-{}-{}-{}-{stream}", t.id, t.epoch, t.peer))
            .role(Role::Slider)
            .focusable()
            .tab_stop(true)
            .aria_label(format!("{} #{}", label, t.id))
            .aria_numeric_value(f64::from(gain))
            .aria_min_numeric_value(0.)
            .aria_max_numeric_value(100.)
            .aria_numeric_value_step(1.)
            .aria_orientation(gpui::Orientation::Horizontal)
            .when(state.pending, |e| {
                e.aria_description(tr(
                    "Applying local level…",
                    "Применяем локальную громкость…",
                ))
            })
            .on_a11y_action(AccessibleAction::SetValue, move |data, w, cx| {
                if let Some(accesskit::ActionData::NumericValue(raw)) = data
                    && let Some(v) = state.at_value(*raw)
                {
                    let _ = range_owner.update(cx, |s, cx| {
                        s.action(Intent::MixSet(t, stream, Some(v)), w, cx)
                    });
                }
            })
            .on_a11y_action(AccessibleAction::Increment, move |_, w, cx| increase(w, cx))
            .on_a11y_action(AccessibleAction::Decrement, move |_, w, cx| decrease(w, cx))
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
                    if state.pending {
                        return;
                    }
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
                let Some(v) = state.key(e.keystroke.key.as_str()) else {
                    return;
                };
                w.prevent_default();
                cx.stop_propagation();
                s.action(Intent::MixSet(t, stream, Some(v)), w, cx);
            }))
    }
    pub(super) fn screen_sources(
        &mut self,
        mut l: Stateful<Div>,
        p: Colors,
        cx: &mut Context<Self>,
    ) -> Stateful<Div> {
        let names = self.session.participant_names();
        let owner = |identity: &str| {
            crate::participant_mix_ui::remote_user(identity)
                .map(|id| {
                    names
                        .get(&id)
                        .cloned()
                        .unwrap_or_else(|| format!("{} #{}", tr("Participant", "Участник"), id))
                })
                .unwrap_or_else(|| tr("Unknown participant", "Неизвестный участник").to_owned())
        };
        let Some(epoch) = self.session.voice.shell_session() else {
            return l;
        };
        let (screens, audio, _) = self.session.voice.shell_tracks();
        if !screens.is_empty() {
            l = l.child(heading(
                "available-streams",
                tr("Live streams", "Трансляции в эфире"),
                17.,
            ));
            for track in screens {
                let caption = format!(
                    "{}: {}",
                    tr("Watch screen", "Смотреть экран"),
                    owner(&track.participant)
                );
                let label = format!("{} · {}", tr("Live", "В эфире"), owner(&track.participant));
                l = l.child(
                    btn(
                        format!("watch-{}", track.track_sid),
                        label,
                        Some("screen"),
                        Intent::Watch(track.track_sid, epoch),
                        p,
                        cx,
                        Look::Plain,
                    )
                    .aria_label(caption)
                    .bg(rgb(p.field))
                    .border_color(rgb(p.line)),
                );
            }
        }
        for (i, (track, status)) in audio.into_iter().enumerate() {
            let Some((label, on)) = stream_control(status) else {
                continue;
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
            l=l.child(heading("app-sound",tr("Application sound","Звук приложения"),17.)).child(fine(tr("Only the chosen process and its children; all its windows and tabs may be heard. No whole-system fallback.","Только выбранный процесс и его дочерние процессы. Будут слышны все их окна и вкладки. Резервного захвата всей системы нет."),p));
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
    pub(super) fn screen_viewer(&self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        let Some(focus) = self.screen_focus.as_ref() else {
            return div().into_any_element();
        };
        let names = self.session.participant_names();
        let owner_name = |identity: &str| {
            crate::participant_mix_ui::remote_user(identity)
                .map(|id| {
                    names
                        .get(&id)
                        .cloned()
                        .unwrap_or_else(|| format!("{} #{id}", tr("Participant", "Участник")))
                })
                .unwrap_or_else(|| tr("Unknown participant", "Неизвестный участник").into())
        };
        let name = focus
            .owner
            .and_then(|id| names.get(&id).cloned())
            .unwrap_or_else(|| tr("Participant", "Участник").into());
        let epoch = self.session.voice.shell_session();
        let (screens, audio, _) = self.session.voice.shell_tracks();
        let selected = screens.iter().find(|t| focus.matches(epoch, &t.track_sid));
        let available = selected.is_some() && !self.session.voice.shell_view_ended();
        let mut controls = div()
            .flex()
            .flex_wrap()
            .gap(px(8.))
            .items_center()
            .justify_between()
            .child(
                div()
                    .min_w_0()
                    .flex()
                    .gap(px(8.))
                    .items_center()
                    .child(heading("stream-owner", name, 18.))
                    .child(
                        fine(
                            if available {
                                tr("Live", "В эфире")
                            } else {
                                tr(
                                    "Stream ended or unavailable",
                                    "Трансляция завершилась или недоступна",
                                )
                            },
                            p,
                        )
                        .text_color(rgb(if available {
                            p.live
                        } else {
                            p.subtle
                        })),
                    ),
            );
        controls = controls.child(
            div()
                .flex()
                .flex_wrap()
                .items_center()
                .gap(px(6.))
                .child(
                    btn(
                        "stream-fullscreen",
                        if self.screen_native_fullscreen {
                            tr("Exit fullscreen", "Выйти из полноэкранного режима")
                        } else {
                            tr("Fullscreen", "На весь экран")
                        },
                        Some("screen"),
                        Intent::ScreenFullscreen,
                        p,
                        cx,
                        Look::Plain,
                    )
                    .bg(rgb(p.field))
                    .border_color(rgb(p.line)),
                )
                .child(
                    btn(
                        "stop-watching",
                        tr("Stop watching", "Перестать смотреть"),
                        Some("back"),
                        Intent::StopView,
                        p,
                        cx,
                        Look::Plain,
                    )
                    .bg(rgb(p.field))
                    .border_color(rgb(p.line)),
                ),
        );
        let video = if available && let Some(image) = self.remote_preview.image() {
            div()
                .id("remote-screen-preview")
                .role(Role::Image)
                .aria_label(tr("Remote screen", "Экран собеседника"))
                .cursor_pointer()
                .on_click(cx.listener(|s, _, w, c| s.action(Intent::ScreenFullscreen, w, c)))
                .size_full()
                .relative()
                .overflow_hidden()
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
                .size_full()
                .flex()
                .flex_col()
                .items_center()
                .justify_center()
                .gap(px(8.))
                .child(icon("screen", p.subtle, 32.))
                .child(fine(
                    if available {
                        tr("Waiting for the first frame…", "Ожидаем первый кадр…")
                    } else {
                        tr(
                            "Choose another stream or return to the call.",
                            "Выберите другую трансляцию или вернитесь к звонку.",
                        )
                    },
                    p,
                ))
                .into_any_element()
        };
        if available && self.screen_native_fullscreen && focus.fullscreen_owned {
            return div()
                .id("stream-viewer")
                .size_full()
                .bg(rgb(0x000000))
                .child(video)
                .into_any_element();
        }
        let mut area = div()
            .id("stream-viewer")
            .flex_1()
            .min_h_0()
            .min_w_0()
            .flex()
            .flex_col()
            .gap(px(8.))
            .p(px(12.))
            .child(controls)
            .child(
                div()
                    .flex_1()
                    .min_h_0()
                    .min_w_0()
                    .bg(rgb(p.rail))
                    .rounded(px(7.))
                    .overflow_hidden()
                    .child(video),
            );
        if let Some(e) = epoch {
            let mut action_rows = div()
                .id("stream-view-controls")
                .flex_none()
                .flex()
                .flex_col()
                .gap(px(4.))
                .max_h(px(180.))
                .overflow_y_scroll();
            let mut streams = div().flex().flex_wrap().gap(px(6.)).items_center();
            for track in &screens {
                if focus.matches(epoch, &track.track_sid) && available {
                    continue;
                }
                let caption = format!(
                    "{}: {}",
                    tr("Watch screen", "Смотреть экран"),
                    owner_name(&track.participant)
                );
                streams = streams.child(
                    btn(
                        format!("switch-stream-{}", track.track_sid),
                        caption,
                        Some("screen"),
                        Intent::Watch(track.track_sid.clone(), e),
                        p,
                        cx,
                        Look::Plain,
                    )
                    .bg(rgb(p.field))
                    .border_color(rgb(p.line)),
                );
            }
            action_rows = action_rows.child(streams);
            if let Some(selected) = selected {
                let mut sound = div().flex().flex_wrap().gap(px(7.)).items_center();
                // Video and app audio are separate opt-ins. Only sound from this exact publisher is offered here.
                for (track, status) in audio
                    .into_iter()
                    .filter(|(track, _)| track.participant == selected.participant)
                {
                    if let Some((caption, on)) = stream_control(status) {
                        let caption = format!("{caption}: {}", owner_name(&track.participant));
                        sound = sound.child(if let Some(on) = on {
                            btn(
                                format!("viewer-listen-{}", track.track_sid),
                                caption,
                                Some("headphones"),
                                Intent::Listen(track.track_sid, e, on),
                                p,
                                cx,
                                Look::Plain,
                            )
                            .bg(rgb(p.field))
                            .border_color(rgb(p.line))
                            .into_any_element()
                        } else {
                            fine(caption, p).into_any_element()
                        });
                    }
                }
                if available
                    && let Some(id) = focus.owner
                    && let Some((_, pending)) = self
                        .session
                        .voice
                        .shell_roster()
                        .into_iter()
                        .find(|(member, _)| *member == id)
                    && let Some(scope) = self.session.mix_scope()
                {
                    let mix = self.session.participant_mixer.get(&scope, id);
                    let target = MixTarget {
                        id,
                        epoch: e,
                        peer: false,
                    };
                    let shown = self
                        .drag
                        .filter(|(t, stream, _)| *t == target && *stream)
                        .map_or(mix.stream_gain, |(_, _, gain)| gain);
                    if relayhush_media::participant_gain_supported() {
                        sound = sound
                            .child(fine(tr("Stream sound", "Звук трансляции"), p))
                            .child(self.gain_bar(
                                target,
                                true,
                                media_view::GainReading {
                                    level: shown,
                                    pending,
                                },
                                tr("Stream sound", "Звук трансляции"),
                                p,
                                cx,
                            ))
                            .child(fine(format!("{shown}%"), p));
                    }
                    sound = sound.child(
                        btn(
                            "viewer-stream-mute",
                            if mix.stream_muted {
                                tr("Unmute stream", "Вернуть звук трансляции")
                            } else {
                                tr("Mute stream", "Приглушить трансляцию")
                            },
                            Some("headphones"),
                            Intent::MixSet(target, true, None),
                            p,
                            cx,
                            Look::Plain,
                        )
                        .bg(rgb(p.field))
                        .border_color(rgb(p.line)),
                    );
                }
                action_rows = action_rows.child(sound);
            }
            let roster = self.session.voice.shell_roster();
            if !roster.is_empty() {
                let mut people = div().flex().flex_wrap().gap(px(10.)).items_center();
                for (id, _) in roster.iter().take(6) {
                    let label = names
                        .get(id)
                        .cloned()
                        .unwrap_or_else(|| format!("{} #{id}", tr("Participant", "Участник")));
                    people = people.child(
                        div()
                            .flex()
                            .items_center()
                            .gap(px(5.))
                            .child(avatar(
                                format!("viewer-participant-{id}"),
                                &label,
                                24.,
                                p,
                                self.session.avatars.shell_picture(*id),
                            ))
                            .child(fine(label, p)),
                    );
                }
                if roster.len() > 6 {
                    people = people.child(fine(format!("+{}", roster.len() - 6), p));
                }
                action_rows = action_rows.child(people);
            }
            area = area.child(action_rows);
        }
        area.into_any_element()
    }
}
