use super::*;

impl Shell {
    pub(super) fn call_here(&self) -> bool {
        let s = &self.session;
        s.selected.is_some()
            && (s.selected == s.call_space || (s.peer.active() && s.selected == s.peer.room()))
    }

    pub(super) fn call_grid(&self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        let s = &self.session;
        let Some(me) = s.account.as_ref() else {
            return div().into_any_element();
        };
        let peer = s.peer.active();
        let (muted, deaf, connected) = if peer {
            s.peer.shell_state()
        } else {
            s.voice.shell_state()
        };
        let names = s.participant_names();
        let mut members = vec![(me.user_id, me.name.clone())];
        let remotes = if peer {
            s.peer
                .shell_remote()
                .map(|(id, _, _)| vec![id])
                .unwrap_or_default()
        } else {
            s.voice
                .shell_roster()
                .into_iter()
                .map(|(id, _)| id)
                .collect()
        };
        for id in remotes {
            if !members.iter().any(|(i, _)| *i == id) {
                let name = names.get(&id).cloned().unwrap_or_else(|| {
                    if peer {
                        s.peer_label.clone()
                    } else {
                        format!("{} #{id}", tr("Participant", "Участник"))
                    }
                });
                members.push((id, name));
            }
        }
        let count = members.len();
        let width = (self.call_width - 36.).max(200.);
        let cols = if count >= 5 && width >= 950. {
            3
        } else if count >= 2 && width >= 480. {
            2
        } else {
            1
        };
        let tile_width = ((width - (cols - 1) as f32 * 12.) / cols as f32).min(if count == 1 {
            580.
        } else {
            520.
        });
        let tile_height = (tile_width * 0.56).clamp(148., 320.);
        let photo = (tile_height * 0.40).clamp(64., 118.);
        let mut grid = div()
            .id("connected-call-grid")
            .flex()
            .flex_col()
            .items_center()
            .gap(px(12.))
            .w_full()
            .flex_none();
        let mut summary = div()
            .flex()
            .items_center()
            .gap(px(9.))
            .w_full()
            .pb(px(3.))
            .child(div().size(px(8.)).rounded_full().bg(rgb(if connected {
                p.live
            } else {
                p.accent
            })))
            .child(heading(
                "voice-room-state",
                if connected {
                    tr("Connected to voice", "На связи с голосовым каналом")
                } else {
                    tr("Connecting", "Подключение")
                },
                15.,
            ))
            .child(fine(format!("·  {count}"), p));
        if !peer
            && connected
            && (!s.voice.shell_tracks().0.is_empty() || s.voice.is_sharing_requested())
        {
            summary = summary.child(btn(
                "call-screens",
                tr("Screens", "Трансляции"),
                Some("screen"),
                Intent::Pane(Pane::Screen),
                p,
                cx,
                Look::Selected,
            ));
        }
        let mut streams = div()
            .flex()
            .flex_wrap()
            .items_center()
            .gap(px(8.))
            .w_full()
            .flex_none();
        if !peer
            && connected
            && let Some(epoch) = s.voice.shell_session()
        {
            for track in s.voice.shell_tracks().0 {
                let name = crate::participant_mix_ui::remote_user(&track.participant)
                    .and_then(|id| names.get(&id).cloned())
                    .unwrap_or_else(|| tr("Participant", "Участник").into());
                streams = streams.child(
                    btn(
                        format!("call-stream-{}", track.track_sid),
                        format!("{} · {name}", tr("Live", "В эфире")),
                        Some("screen"),
                        Intent::Watch(track.track_sid, epoch),
                        p,
                        cx,
                        Look::Plain,
                    )
                    .aria_label(format!("{}: {name}", tr("Watch screen", "Смотреть экран")))
                    .bg(rgb(p.field))
                    .border_color(rgb(p.line))
                    .w(px(tile_width))
                    .h(px((tile_height * 0.68).max(100.)))
                    .flex_col()
                    .justify_center()
                    .rounded(px(12.))
                    .child(
                        div()
                            .bg(rgb(0xb73535))
                            .text_color(rgb(0xffffff))
                            .rounded(px(5.))
                            .px(px(8.))
                            .text_size(px(12.))
                            .child(tr("WATCH", "СМОТРЕТЬ")),
                    ),
                );
            }
            if s.voice.shell_sharing_live() {
                streams = streams.child(
                    btn(
                        "my-live-screen",
                        format!("{} · {}", tr("Live", "В эфире"), me.name),
                        Some("screen"),
                        Intent::Pane(Pane::Screen),
                        p,
                        cx,
                        Look::Selected,
                    )
                    .w(px(tile_width))
                    .h(px((tile_height * 0.68).max(100.)))
                    .flex_col()
                    .justify_center()
                    .rounded(px(12.))
                    .when_some(self.local_preview.image(), |tile, image| {
                        tile.child(
                            div()
                                .relative()
                                .flex_1()
                                .min_h_0()
                                .w_full()
                                .overflow_hidden()
                                .child(
                                    gpui::img(image)
                                        .absolute()
                                        .inset_0()
                                        .size_full()
                                        .max_h_full()
                                        .max_w_full()
                                        .object_fit(gpui::ObjectFit::Contain),
                                ),
                        )
                    }),
                );
            }
        }
        for row in members.chunks(cols) {
            let mut strip = div()
                .w_full()
                .flex()
                .flex_none()
                .items_center()
                .justify_center()
                .gap(px(12.));
            for (id, name) in row {
                let own = me.user_id == *id;
                let bg = if self.dark {
                    [0x383633, 0x35403e, 0x493934, 0x393844, 0x47402e]
                } else {
                    [0xe9dfc7, 0xd4e1d7, 0xefd8ca, 0xe2deea, 0xede2be]
                };
                let color = bg[id.rem_euclid(bg.len() as i64) as usize];
                let mut tag = div()
                    .absolute()
                    .bottom(px(12.))
                    .left(px(12.))
                    .max_w(px(tile_width - 24.))
                    .rounded(px(7.))
                    .bg(rgb(p.rail))
                    .px(px(10.))
                    .py(px(4.))
                    .flex()
                    .gap(px(6.))
                    .items_center();
                if own && connected {
                    tag = tag.child(icon(
                        if muted { "mic-off" } else { "mic" },
                        if muted { p.danger } else { p.live },
                        16.,
                    ));
                    if deaf {
                        tag = tag.child(icon("headphones", p.danger, 16.));
                    }
                }
                tag = tag.child(
                    div()
                        .truncate()
                        .text_size(px(14.))
                        .font_weight(FontWeight::MEDIUM)
                        .child(name.clone()),
                );
                let speaking = connected
                    && if peer {
                        s.peer.shell_speaking(own)
                    } else {
                        s.voice.shell_speaking((!own).then_some(*id))
                    };
                if speaking {
                    tag = tag.child(icon("voice", p.live, 16.));
                }
                let tile = div()
                    .border(px(3.))
                    .border_color(rgb(if speaking { p.live } else { color }))
                    .relative()
                    .flex()
                    .flex_none()
                    .items_center()
                    .justify_center()
                    .rounded(px(13.))
                    .w(px(tile_width))
                    .h(px(tile_height))
                    .bg(rgb(color))
                    .child(avatar(
                        format!("voice-room-member-{id}"),
                        name,
                        photo,
                        p,
                        s.avatars.shell_picture(*id),
                    ))
                    .child(tag);
                strip = strip.child(tile);
            }
            grid = grid.child(strip);
        }
        let mut area = div()
            .id("selected-voice-room")
            .flex_1()
            .min_h_0()
            .overflow_y_scroll()
            .bg(rgb(p.rail))
            .flex()
            .flex_col()
            .p(px(16.))
            .gap(px(12.))
            .child(summary)
            .child(streams)
            .child(div().flex_1())
            .child(grid)
            .child(div().flex_1());
        if connected {
            area = area.child(div().flex().justify_center().child(btn(
                "voice-room-open-mixer",
                tr("Adjust individual levels", "Настроить громкость участников"),
                Some("people"),
                Intent::Pane(Pane::Participants),
                p,
                cx,
                Look::Plain,
            )));
        }
        area.into_any_element()
    }
}
