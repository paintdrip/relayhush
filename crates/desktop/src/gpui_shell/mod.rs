//! The native renderer of the new workbench. Its actions operate on the existing authenticated
//! session. Workers deliver bounded, renderer-independent events; this window is drawn only by GPUI.
mod assets;
mod chat_actions;
mod chat_images;
#[cfg(any(windows, test))]
mod clipboard_snapshot;
mod input;
pub(crate) mod invite_copy;
mod pane;
mod timeline_anchor;
use pane::Pane;
#[cfg(any(test, feature = "voice"))]
mod media_view;
#[cfg(all(windows, feature = "voice"))]
mod microphone;
mod storage;
pub(super) const PERSONAL_PORTABLE: bool = cfg!(all(
    windows,
    feature = "voice-vp8-only",
    not(feature = "stable-client"),
    not(feature = "portable-provenance"),
    not(feature = "isolated-media-evidence")
));
#[cfg(any(test, feature = "voice"))]
mod screen_presentation;
mod style;
mod surface;
use crate::{App as Session, Request, Space, update_ui::DownloadChoice};
use eframe::{App as _, Storage as _};
use gpui::{
    App, Bounds, ClipboardItem, Context, Entity, KeyBinding, QuitMode, Render, SharedString,
    TaskExt, Window, WindowBounds, WindowOptions, actions, div, prelude::*, px, rgb, size,
};
use input::TextInput;
use relayhush_desktop::{
    Language, invite_link::SignInDestination, localized_notice, set_language, tr,
};
#[cfg(feature = "voice")]
use screen_presentation::{ScreenEscape, ScreenFocus, ScreenSourceTab};
use std::time::Duration;
use storage::Store;
use style::{Colors, Layout};

actions!(
    relay_shell,
    [TabNext, TabPrev, Submit, Escape, CancelShortcut, Close]
);

const NAVIGATION_SCOPE: &str = "RelayNavigation";
const RECORDING_SCOPE: &str = "RelayShortcutRecording";
// Reserved .invalid origin and an ellipsis explicitly illustrate the link format,
// never a valid one-time invitation or a network destination.
const INVITE_EXAMPLE: &str = "https://example.invalid/invite#…";
const SERVER_EXAMPLE: &str = "https://example.invalid";

fn shell_bindings() -> [KeyBinding; 6] {
    [
        KeyBinding::new(
            if cfg!(target_os = "macos") {
                "cmd-w"
            } else {
                "ctrl-w"
            },
            Close,
            Some(NAVIGATION_SCOPE),
        ),
        KeyBinding::new("tab", TabNext, Some(NAVIGATION_SCOPE)),
        KeyBinding::new("shift-tab", TabPrev, Some(NAVIGATION_SCOPE)),
        KeyBinding::new("enter", Submit, Some("RelayNavigation > RelayText")),
        KeyBinding::new("escape", Escape, Some(NAVIGATION_SCOPE)),
        KeyBinding::new("escape", CancelShortcut, Some(RECORDING_SCOPE)),
    ]
}

#[derive(Clone)]
enum Intent {
    #[cfg(all(windows, feature = "voice"))]
    InputList,
    #[cfg(all(windows, feature = "voice"))]
    PickInput(Option<String>, Option<(u64, bool)>),
    #[cfg(all(windows, feature = "voice"))]
    TestMic,
    #[cfg(feature = "voice")]
    CallLayout,
    Channel(i64),
    ChannelKind,
    ContactMenu(i64),
    Relation(i64, Relation, bool),
    AutoUpdates,
    Pane(Pane),
    Nav,
    Room(i64),
    OpenDm(i64),
    NewAccount,
    PasteInvite,
    SignInOptions,
    Recover,
    Remember,
    Recall,
    Forget,
    CopyToken,
    SignOut,
    Submit,
    CreateInvite,
    CopyInvite,
    ToggleMessageActions(chat_actions::RowKey),
    MessageAction(
        chat_actions::RowKey,
        Option<u64>,
        chat_actions::MessageCommand,
    ),
    PinnedMessages(chat_actions::ChatScope),
    JumpToPin(chat_actions::RowKey),
    PinnedLatest(chat_actions::ChatScope),
    PickChatImage(i64),
    SendChatImage(i64, u64),
    CancelChatImage(i64, u64),
    ViewChatImage(i64, i64, bool),
    CloseChatImage,
    Language,
    Theme,
    Motion,
    Feedback(bool),
    AvatarPicker,
    AvatarCrop(f32, f32, f32),
    AvatarCancel,
    RenameProfile,
    AvatarApply(bool),
    CaptureKey(relayhush_desktop::HotkeyAction),
    ApplyKey,
    CancelKey,
    ClearKey,
    DefaultKey,
    AlternateKey(u16),
    ResetKeys,
    #[cfg(all(windows, target_arch = "x86_64", feature = "stable-client"))]
    InstallUpdate,
    CheckUpdates,
    DownloadUpdate(DownloadChoice),
    #[cfg(feature = "portable-provenance")]
    VerifyStagedPublisher,
    OpenUpdate,
    CancelUpdate,
    DiscardUpdate,
    #[cfg(feature = "voice")]
    Call,
    #[cfg(feature = "voice")]
    Leave,
    #[cfg(feature = "voice")]
    Mic,
    #[cfg(feature = "voice")]
    Deafen,
    #[cfg(feature = "voice")]
    ScreenList,
    #[cfg(feature = "voice")]
    ScreenTab(ScreenSourceTab),
    #[cfg(feature = "voice")]
    ScreenFullscreen,
    #[cfg(feature = "voice")]
    ScreenStart(relayhush_platform::CaptureTarget),
    #[cfg(feature = "voice")]
    ScreenPublish,
    #[cfg(feature = "voice")]
    ScreenStop,
    #[cfg(feature = "voice")]
    ShareQuality(media_view::MemberQuality),
    #[cfg(feature = "voice")]
    MixOpen(i64),
    #[cfg(feature = "voice")]
    MixSet(MixTarget, bool, Option<u8>),
    #[cfg(feature = "voice")]
    Listen(String, u64, bool),
    #[cfg(feature = "voice")]
    Watch(String, u64),
    #[cfg(feature = "voice")]
    StopView,
    #[cfg(feature = "voice")]
    ProcessList(u64),
    #[cfg(feature = "voice")]
    ProcessStart(relayhush_appaudio::ProcessTarget, u64),
    #[cfg(feature = "voice")]
    ProcessStop,
    #[cfg(feature = "voice")]
    Device(
        relayhush_desktop::device_choice::Direction,
        String,
        u64,
        bool,
    ),
    #[cfg(feature = "voice")]
    Noise(usize, u64),
    #[cfg(feature = "voice")]
    PushToTalk,
    #[cfg(feature = "voice")]
    Overlay(media_view::HudControl),
    Respond(i64, bool),
}
#[derive(Clone, Copy, PartialEq, Eq)]
enum Relation {
    Remove,
    Block,
    Unblock,
}
#[cfg(feature = "voice")]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct MixTarget {
    id: i64,
    epoch: u64,
    peer: bool,
}

#[derive(Default)]
struct ButtonPulse {
    hovered: Option<SharedString>,
    id: SharedString,
    sequence: u64,
}
impl gpui::Global for ButtonPulse {}
struct RenderedTimeline {
    room: i64,
    anchor: Option<i64>,
    messages: Vec<i64>,
    prefix: usize,
}
struct Shell {
    #[cfg(all(windows, feature = "voice"))]
    input: microphone::Input,
    #[cfg(feature = "voice")]
    call_chat: bool,
    #[cfg(feature = "voice")]
    call_width: f32,
    session: Session,
    #[cfg(feature = "voice")]
    local_preview: media_view::Preview,
    #[cfg(feature = "voice")]
    remote_preview: media_view::Preview,
    #[cfg(feature = "voice")]
    screen_tab: ScreenSourceTab,
    #[cfg(feature = "voice")]
    screen_focus: Option<ScreenFocus>,
    #[cfg(feature = "voice")]
    screen_native_fullscreen: bool,
    #[cfg(feature = "voice")]
    mix_open: Option<i64>,
    #[cfg(feature = "voice")]
    drag: Option<(MixTarget, bool, u8)>,
    service_ui: crate::service_ui::ServiceUi,
    store: Store,
    pane: Pane,
    profile_return: Pane,
    nav: bool,
    scroller: gpui::ScrollHandle,
    rendered_timeline: Option<RenderedTimeline>,
    chat_actions: chat_actions::ChatActions,
    message_action_focus: std::collections::BTreeMap<i64, gpui::FocusHandle>,
    system_reduced: bool,
    wide_collapsed: bool,
    capturing: Option<relayhush_desktop::hotkey_editor::ShortcutEdit>,
    shortcut_rows: [gpui::FocusHandle; 4],
    shortcut_modifiers: gpui::Modifiers,
    advanced: bool,
    signin_attempted: bool,
    signin_revisions: (u64, u64),
    channel_parent: Option<i64>,
    channel_voice: bool,
    contact_menu: Option<i64>,
    confirm_relation: Option<(i64, Relation)>,
    origin: Entity<TextInput>,
    name: Entity<TextInput>,
    entry: Entity<TextInput>,
    form: Entity<TextInput>,
    crop_drag: Option<(f32, f32)>,
    submitted: Option<(i64, String)>,
    last_account: Option<i64>,
    last_room: Option<i64>,
    dark: bool,
}
impl Shell {
    fn new(store: Store, window: &mut Window, cx: &mut Context<Self>) -> Self {
        let (service_ui, rx) = crate::service_ui::ServiceUi::native();
        let session = Session::from_services(&service_ui, Some(&store));
        let dark = session
            .prefs
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .dark_theme;
        let system_reduced = cx.reduce_motion();
        let requested = session
            .prefs
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .reduce_motion;
        cx.set_reduce_motion(system_reduced || requested);
        cx.set_global(ButtonPulse::default());
        let p = Colors::for_dark(dark);
        let origin = cx.new(|cx| {
            let mut field = TextInput::new(INVITE_EXAMPLE, 2048, p, cx);
            field.set_label(tr("Invitation link", "Ссылка-приглашение"));
            field
        });
        let name = cx.new(|cx| TextInput::new(tr("Your name", "Ваше имя"), 256, p, cx));
        let entry =
            cx.new(|cx| TextInput::new(tr("Write a message", "Написать сообщение"), 8192, p, cx));
        let form = cx.new(|cx| TextInput::new("", 2048, p, cx));
        cx.observe_window_activation(window, |s: &mut Self, w, cx| {
            #[cfg(all(windows, feature = "voice"))]
            if !w.is_window_active() && s.input.testing {
                s.input.cancel();
                cx.notify();
            }
            if !w.is_window_active() && s.capturing.is_some() {
                s.cancel_capture();
                cx.notify();
            }
        })
        .detach();
        for v in [&origin, &name] {
            cx.observe(v, |s: &mut Self, _, cx| {
                let revisions = (s.origin.read(cx).revision(), s.name.read(cx).revision());
                if revisions != s.signin_revisions {
                    s.signin_revisions = revisions;
                    if s.session.account.is_none()
                        && !s.session.control.busy()
                        && !s.session.vault.busy()
                    {
                        s.session.notice.clear();
                    }
                }
                cx.notify();
            })
            .detach();
        }
        for v in [&entry, &form] {
            cx.observe(v, |_, _, cx| cx.notify()).detach();
        }
        cx.subscribe_in(
            &entry,
            window,
            |shell, field, event: &input::ChatImagePaste, w, cx| {
                shell.sync_chat_actions(w, cx);
                if shell.chat_actions.accepts_scope(event.scope)
                    && gpui::Focusable::focus_handle(field.read(cx), cx).is_focused(w)
                {
                    shell.prepare_chat_image_paste(event.scope.room, event.image.clone(), w, cx);
                }
            },
        )
        .detach();
        cx.spawn_in(window, async move |this, cx| {
            while rx.recv().await.is_ok() {
                if this
                    .update_in(cx, |s, w, c| {
                        s.advance(w, c);
                    })
                    .is_err()
                {
                    break;
                }
            }
        })
        .detach();
        // Refresh authorized messages, leases and slow update operations on their own clocks.
        // Never redraw a signed-out idle window each frame.
        cx.spawn_in(window, async move |this, cx| {
            #[cfg(feature = "voice")]
            let mut delay = Duration::from_secs(2);
            #[cfg(not(feature = "voice"))]
            let delay = Duration::from_secs(2);
            loop {
                cx.background_executor().timer(delay).await;
                if this
                    .update_in(cx, |s, w, c| {
                        #[cfg(feature = "voice")]
                        {
                            delay = if s.session.peer.active() {
                                Duration::from_millis(170)
                            } else {
                                Duration::from_secs(2)
                            };
                        }
                        if s.session.account.is_some()
                            || s.session.control.busy()
                            || s.pane == Pane::Updates
                        {
                            s.advance(w, c)
                        } else {
                            s.session.update.tick(&s.service_ui);
                        }
                    })
                    .is_err()
                {
                    break;
                }
            }
        })
        .detach();
        let mut shell = Shell {
            #[cfg(all(windows, feature = "voice"))]
            input: microphone::Input::from_store(&store),
            #[cfg(feature = "voice")]
            call_chat: false,
            #[cfg(feature = "voice")]
            call_width: 800.,
            #[cfg(feature = "voice")]
            local_preview: Default::default(),
            #[cfg(feature = "voice")]
            remote_preview: Default::default(),
            #[cfg(feature = "voice")]
            screen_tab: ScreenSourceTab::default(),
            #[cfg(feature = "voice")]
            screen_focus: None,
            #[cfg(feature = "voice")]
            screen_native_fullscreen: false,
            #[cfg(feature = "voice")]
            mix_open: None,
            #[cfg(feature = "voice")]
            drag: None,
            session,
            service_ui,
            store,
            pane: Pane::Conversation,
            profile_return: Pane::Conversation,
            nav: false,
            scroller: gpui::ScrollHandle::new(),
            rendered_timeline: None,
            chat_actions: Default::default(),
            message_action_focus: Default::default(),
            system_reduced,
            wide_collapsed: false,
            capturing: None,
            shortcut_rows: std::array::from_fn(|_| cx.focus_handle()),
            shortcut_modifiers: Default::default(),
            advanced: false,
            signin_attempted: false,
            signin_revisions: (0, 0),
            channel_parent: None,
            channel_voice: false,
            contact_menu: None,
            confirm_relation: None,
            origin,
            name,
            entry,
            form,
            crop_drag: None,
            submitted: None,
            last_account: None,
            last_room: None,
            dark,
        };
        if shell.store.new_personal_profile {
            shell.persist();
        }
        shell
    }
    fn form_label(&self, p: Pane) -> &'static str {
        match p {
            Pane::Profile => tr("Display name", "Отображаемое имя"),
            Pane::Create => tr("Group name", "Название группы"),
            Pane::Channel => tr("Channel name", "Название канала"),
            Pane::AddFriend => tr("Friend ID", "ID друга"),
            Pane::Join => tr("Invitation link", "Ссылка-приглашение"),
            _ => "",
        }
    }
    fn cancel_capture(&mut self) {
        self.capturing = None;
        self.shortcut_modifiers = Default::default();
        self.session
            .prefs
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .hotkey_capture = false;
    }
    fn proposed_key(&mut self, chord: Option<relayhush_desktop::HotkeyChord>) {
        if let Some(edit) = &mut self.capturing {
            let bindings = self
                .session
                .prefs
                .lock()
                .unwrap_or_else(|e| e.into_inner())
                .hotkeys;
            edit.propose(bindings, chord);
        }
    }
    fn apply_key(&mut self) {
        let committed = self.capturing.as_mut().is_some_and(|edit| {
            edit.apply(
                &mut self
                    .session
                    .prefs
                    .lock()
                    .unwrap_or_else(|e| e.into_inner())
                    .hotkeys,
            )
        });
        if committed {
            self.cancel_capture();
            self.persist();
        }
    }
    fn capture(&mut self, e: &gpui::KeyDownEvent, w: &mut Window, cx: &mut Context<Self>) {
        use relayhush_desktop::{HotkeyChord, hotkey_editor::EditError};
        if self.capturing.is_none() {
            return;
        }
        w.prevent_default();
        cx.stop_propagation();
        if e.is_held {
            return;
        }
        let key = e.keystroke.key.as_str();
        let m = e.keystroke.modifiers;
        let unmodified = !m.control && !m.shift && !m.alt && !m.platform && !m.function;
        if key == "escape" && unmodified {
            self.cancel_capture();
        } else if key == "enter" && unmodified {
            self.apply_key();
        } else if key == "delete" && unmodified {
            self.proposed_key(None);
        } else if matches!(key, "control" | "ctrl" | "alt" | "shift" | "cmd" | "super") {
            return;
        } else {
            let code = key
                .strip_prefix('f')
                .and_then(|n| n.parse::<u16>().ok())
                .filter(|n| (1..=12).contains(n))
                .map(|n| 0x70 + n - 1)
                .or_else(|| match key {
                    "insert" => Some(0x2d),
                    "home" => Some(0x24),
                    "end" => Some(0x23),
                    "pageup" => Some(0x21),
                    "pagedown" => Some(0x22),
                    "pause" => Some(0x13),
                    "scrolllock" => Some(0x91),
                    s if s.len() == 1 && s.as_bytes()[0].is_ascii_alphabetic() => {
                        Some(u16::from(s.as_bytes()[0].to_ascii_uppercase()))
                    }
                    _ => None,
                });
            if m.platform || m.function || matches!(key, "escape" | "delete" | "tab" | "enter") {
                self.capturing.as_mut().unwrap().reject(EditError::Reserved);
            } else if let Some(k) = code {
                self.proposed_key(Some(HotkeyChord::new(k, m.control, m.shift, m.alt)));
            } else {
                self.capturing
                    .as_mut()
                    .unwrap()
                    .reject(EditError::Unsupported);
            }
        }
        cx.notify();
    }
    fn persist(&mut self) {
        self.session.save(&mut self.store);
        self.store.flush();
    }
    #[cfg(all(windows, target_arch = "x86_64", feature = "stable-client"))]
    fn update_idle(&self, cx: &Context<Self>) -> bool {
        self.session.call_space.is_none()
            && !self.session.peer.active()
            && self.session.voice.shell_session().is_none()
            && !self.session.platform.shell_active_or_pending()
            && !self.session.control.busy()
            && self.entry.read(cx).value().is_empty()
            && self.session.image_ui.draft.is_none()
            && self.submitted.is_none()
    }
    fn advance(&mut self, w: &mut Window, cx: &mut Context<Self>) {
        self.session.pulse(&self.service_ui);
        #[cfg(all(windows, target_arch = "x86_64", feature = "stable-client"))]
        {
            let idle = self.update_idle(cx);
            if self.session.update.install_if_ready(idle) {
                self.persist();
                w.remove_window();
                return;
            }
        }
        #[cfg(feature = "voice")]
        self.session.voice.shell_tick(&self.service_ui);
        #[cfg(feature = "voice")]
        if let Some(focus) = self.screen_focus.as_mut() {
            let epoch = self.session.voice.shell_session();
            let available = self
                .session
                .voice
                .shell_tracks()
                .0
                .iter()
                .any(|t| focus.matches(epoch, &t.track_sid));
            if !focus.ended && (!available || self.session.voice.shell_view_ended()) {
                focus.ended = true;
                if epoch == Some(focus.session) {
                    self.session.voice.stop_view();
                }
                self.remote_preview.update(None, None);
            }
        }
        #[cfg(feature = "voice")]
        if let Some(reason) = self.session.peer.take_shell_error() {
            crate::diagnostics::peer_error(&reason);
            self.session.notice = reason;
        }
        #[cfg(all(windows, feature = "voice"))]
        self.tick_input();
        self.store.flush();
        let account = self.session.account.as_ref().map(|x| x.user_id);
        if account != self.last_account {
            self.last_account = account;
            #[cfg(feature = "voice")]
            if let Some(focus) = self.screen_focus.take() {
                if focus.fullscreen_owned && w.is_fullscreen() {
                    w.toggle_fullscreen();
                }
                self.remote_preview.update(None, None);
            }
            #[cfg(all(windows, feature = "voice"))]
            self.input.cancel();
            self.crop_drag = None;
            self.contact_menu = None;
            self.confirm_relation = None;
            self.channel_parent = None;
            self.rendered_timeline = None;
            self.scroller = gpui::ScrollHandle::new();
            self.form.update(cx, |e, c| e.reset(w, c));
            self.cancel_capture();
            self.entry.update(cx, |e, c| e.reset(w, c));
            self.origin.update(cx, |e, c| {
                e.reset(w, c);
                e.appearance(Colors::for_dark(self.dark), INVITE_EXAMPLE);
                e.set_label(tr("Invitation link", "Ссылка-приглашение"));
            });
            self.name.update(cx, |e, c| e.reset(w, c));
            self.signin_attempted = false;
            self.advanced = false;
            self.signin_revisions = (
                self.origin.read(cx).revision(),
                self.name.read(cx).revision(),
            );
            self.pane = Pane::Conversation;
            self.submitted = None;
            self.nav = account.is_some();
        }
        if self.last_room != self.session.selected {
            self.last_room = self.session.selected;
            self.scroller = gpui::ScrollHandle::new();
            self.rendered_timeline = None;
            self.submitted = None;
            self.entry.update(cx, |e, c| e.reset(w, c));
        }
        if !self.session.control.busy()
            && let Some((id, draft)) = self.submitted.take()
            && self.session.selected == Some(id)
            && self.session.draft.is_empty()
            && self.entry.read(cx).value() == draft
        {
            self.entry.update(cx, |e, c| e.reset(w, c));
        }
        self.sync_chat_actions(w, cx);
        if self.session.appearance_dirty {
            self.persist();
            self.session.appearance_dirty = false;
        }
        cx.notify();
    }
    #[cfg(feature = "voice")]
    fn screen_escape(&mut self, w: &mut Window, cx: &mut Context<Self>) -> bool {
        if self.pane != Pane::Screen {
            return false;
        }
        if let Some(focus) = self.screen_focus.as_mut() {
            if focus.escape(w.is_fullscreen()) == ScreenEscape::Windowed {
                w.toggle_fullscreen();
                focus.fullscreen_owned = false;
                cx.notify();
                return true;
            }
            self.switch(Pane::Conversation, w, cx);
            return true;
        }
        false
    }
    /// Reconcile the actual previous GPUI layout with this render. The scroll
    /// handle's offsets and measured child bounds belong to `rendered_timeline`.
    /// Nothing tracks a sticky pin: manual scrolling determines the next anchor.
    fn reconcile_timeline(&mut self, w: &Window) {
        let Some(room) = self.session.selected else {
            return;
        };
        if !self.chat_surface_visible(w)
            || self
                .session
                .image_ui
                .viewer
                .as_ref()
                .is_some_and(|v| !v.thumbnail)
        {
            return;
        }
        let local_sent = self
            .session
            .local_sent
            .take()
            .is_some_and(|(sent_room, id)| {
                sent_room == room && self.session.messages.iter().any(|m| m.id == id)
            });
        if local_sent && self.session.pin_jump.is_none() && self.session.pin_context.is_some() {
            self.session.leave_pinned_context();
        }
        let next = RenderedTimeline {
            room,
            anchor: self.session.pin_context.as_ref().map(|c| c.anchor_id),
            messages: self
                .session
                .visible_messages()
                .iter()
                .map(|m| m.id)
                .collect(),
            prefix: usize::from(self.session.messages_error_label(room).is_some()),
        };
        let jump = self.apply_pin_jump(w);
        let at_end = (f32::from(self.scroller.max_offset().y).abs()
            - f32::from(self.scroller.offset().y).abs())
            <= 32.;
        if !jump {
            match self.rendered_timeline.as_ref() {
                None => self.scroller.scroll_to_bottom(),
                Some(old) if old.room != room || old.anchor != next.anchor => {
                    self.scroller.scroll_to_bottom()
                }
                Some(_old) if local_sent => self.scroller.scroll_to_bottom(),
                Some(old) if old.messages != next.messages && next.anchor.is_none() => {
                    if old.messages.is_empty() || at_end {
                        self.scroller.scroll_to_bottom();
                    } else if old.prefix == next.prefix
                        && self.scroller.children_count() == old.messages.len() + old.prefix
                    {
                        let (top, inside) = self.scroller.logical_scroll_top();
                        if let Some(y) = timeline_anchor::rolling_offset(
                            &old.messages,
                            &next.messages,
                            top.saturating_sub(old.prefix),
                            f32::from(inside),
                            f32::from(self.scroller.bounds().top()),
                            |index| {
                                self.scroller
                                    .bounds_for_item(index + old.prefix)
                                    .map(|bound| f32::from(bound.top()))
                            },
                        ) {
                            let mut offset = self.scroller.offset();
                            offset.y = px(y);
                            self.scroller.set_offset(offset);
                        }
                    }
                }
                _ => {}
            }
        }
        self.rendered_timeline = Some(next);
    }
    /// One explicit stable-id jump, consumed once before the next layout.
    fn apply_pin_jump(&mut self, w: &Window) -> bool {
        let Some(id) = self.session.pin_jump.take() else {
            return false;
        };
        let Some(room) = self.session.selected else {
            return false;
        };
        if !self.chat_surface_visible(w)
            || self
                .session
                .image_ui
                .viewer
                .as_ref()
                .is_some_and(|v| !v.thumbnail)
            || !self.session.pin_summaries.iter().any(|m| m.id == id)
        {
            return false;
        }
        if let Some(ix) = self
            .session
            .visible_messages()
            .iter()
            .position(|m| m.id == id)
        {
            let ix = ix + usize::from(self.session.messages_error_label(room).is_some());
            self.scroller.scroll_to_item(ix);
            return true;
        }
        false
    }
    fn reset_chat_actions(&mut self) {
        self.chat_actions.sync(None);
        self.message_action_focus.clear();
    }
    fn sync_chat_actions(&mut self, w: &Window, cx: &mut Context<Self>) {
        let surface_visible = self.chat_surface_visible(w);
        if !surface_visible
            && (self.session.image_navigation_active()
                || self.session.image_ui.preparing
                || self.session.image_ui.draft.is_some())
        {
            self.session.leave_chat_surface();
        }
        if !surface_visible {
            self.session.leave_pinned_context();
            self.session.pinned_open = false;
        }
        let history_visible = surface_visible
            && !self
                .session
                .image_ui
                .viewer
                .as_ref()
                .is_some_and(|viewer| !viewer.thumbnail);
        let context = if history_visible {
            self.session
                .account
                .as_ref()
                .map(|account| account.user_id)
                .zip(self.session.selected)
        } else {
            None
        };
        if self.chat_actions.sync(context) {
            self.message_action_focus.clear();
        }
        if context.is_some() {
            let messages = self.session.visible_messages();
            if self
                .chat_actions
                .open_row()
                .is_some_and(|row| !messages.iter().any(|m| m.id == row.message))
            {
                self.chat_actions.close();
            }
            self.message_action_focus
                .retain(|id, _| messages.iter().any(|m| m.id == *id));
            for message in messages {
                self.message_action_focus
                    .entry(message.id)
                    .or_insert_with(|| cx.focus_handle().tab_stop(true));
            }
        }
        let scope = self.chat_actions.scope();
        if self.entry.read(cx).paste_scope() != scope {
            self.entry
                .update(cx, |field, _| field.set_paste_scope(scope));
        }
    }
    fn close_chat_actions(&mut self, w: &mut Window, cx: &mut Context<Self>) {
        if let Some(row) = self.chat_actions.close()
            && let Some(focus) = self.message_action_focus.get(&row.message)
        {
            w.focus(focus, cx);
        }
    }
    fn switch(&mut self, p: Pane, w: &mut Window, cx: &mut Context<Self>) {
        if self.pane == Pane::Conversation && p != Pane::Conversation {
            self.reset_chat_actions();
            self.session.leave_chat_surface();
        }
        if self.pane == Pane::Screen && p != Pane::Screen {
            #[cfg(feature = "voice")]
            if let Some(focus) = self.screen_focus.take()
                && focus.fullscreen_owned
                && w.is_fullscreen()
            {
                w.toggle_fullscreen();
            }
            self.session.hide_media_settings();
        }
        #[cfg(feature = "voice")]
        if self.pane != Pane::Screen
            && p == Pane::Screen
            && self.screen_focus.is_none()
            && self.session.account.is_some()
            && !self.session.platform.shell_active_or_pending()
        {
            self.session.platform.shell_list();
        }
        if self.pane != p {
            self.form.update(cx, |e, c| {
                e.reset(w, c);
                e.appearance(Colors::for_dark(self.dark), self.form_label(p));
            });
            self.cancel_capture();
        }
        #[cfg(feature = "voice")]
        if self.pane != p {
            self.drag = None;
            self.mix_open = None;
            if p != Pane::Screen {
                self.local_preview.update(None, None);
                self.remote_preview.update(None, None);
            }
        }
        if p != Pane::Contacts {
            self.contact_menu = None;
            self.confirm_relation = None;
        }
        if p != Pane::Channel {
            self.channel_parent = None;
        }
        if p != Pane::Profile && self.pane == Pane::Profile {
            self.session.avatars.shell_cancel();
            self.crop_drag = None;
        }
        if p == Pane::Profile && self.pane != Pane::Profile {
            if let Some(account) = &self.session.account {
                let name = account.name.clone();
                self.form.update(cx, |e, c| e.replace_all(&name, w, c));
            }
            self.profile_return = if self.pane == Pane::Settings {
                Pane::Settings
            } else {
                Pane::Conversation
            };
        }
        #[cfg(all(windows, feature = "voice"))]
        if self.pane != p {
            self.input.cancel();
            if p == Pane::Audio {
                self.input.refresh(self.service_ui.clone());
            }
        }
        self.pane = p;
        if p != Pane::Contacts {
            self.session.friends_open = false;
        }
        if p == Pane::Contacts {
            self.session.open_contacts();
        }
        self.nav = false;
    }
    fn action(&mut self, action: Intent, w: &mut Window, cx: &mut Context<Self>) {
        self.sync_chat_actions(w, cx);
        let field = if self.pane == Pane::Conversation {
            &self.entry
        } else {
            &self.form
        }
        .read(cx)
        .value()
        .trim()
        .to_owned();
        match action {
            #[cfg(feature = "voice")]
            Intent::CallLayout => {
                self.call_chat = !self.call_chat;
                if !self.call_chat {
                    self.reset_chat_actions();
                    self.session.leave_chat_surface();
                }
            }
            #[cfg(all(windows, feature = "voice"))]
            Intent::InputList => {
                if self.pane != Pane::Audio {
                    return;
                }
                self.input.open = !self.input.open;
                if self.input.open {
                    self.input.refresh(self.service_ui.clone());
                }
            }
            #[cfg(all(windows, feature = "voice"))]
            Intent::PickInput(id, e) => self.pick_input(id, e),
            #[cfg(all(windows, feature = "voice"))]
            Intent::TestMic => {
                if self.pane != Pane::Audio || self.microphone_busy() {
                    return;
                }
                let id = if self.input_epoch().is_some() {
                    self.active_inputs()
                        .into_iter()
                        .find(|(_, s)| *s)
                        .map(|(d, _)| d.id)
                } else {
                    self.input.preferred.clone()
                };
                self.input.test(id, self.service_ui.clone());
            }
            #[cfg(feature = "voice")]
            Intent::MixOpen(id) => {
                self.mix_open = if self.mix_open == Some(id) {
                    None
                } else {
                    Some(id)
                };
                self.drag = None;
            }
            #[cfg(feature = "voice")]
            Intent::MixSet(target, stream, gain) => {
                let participant =
                    self.mix_open == Some(target.id) && self.pane == Pane::Participants;
                let viewer = self.pane == Pane::Screen
                    && !target.peer
                    && self
                        .screen_focus
                        .as_ref()
                        .is_some_and(|f| f.permits_stream_mix(target.epoch, target.id, stream));
                if !participant && !viewer {
                    return;
                }
                let Some(scope) = self.session.mix_scope() else {
                    return;
                };
                let mut mix = self.session.participant_mixer.get(&scope, target.id);
                if gain.is_some() && !relayhush_media::participant_gain_supported() {
                    return;
                }
                if stream {
                    if target.peer {
                        return;
                    }
                    match gain {
                        Some(g) => mix.stream_gain = g.min(100),
                        None => mix.stream_muted = !mix.stream_muted,
                    }
                } else {
                    match gain {
                        Some(g) => mix.voice_gain = g.min(100),
                        None => mix.voice_muted = !mix.voice_muted,
                    }
                }
                if target.peer {
                    self.session.peer.shell_mix(target.id, target.epoch, mix)
                } else {
                    self.session.voice.shell_mix(target.id, target.epoch, mix)
                }
            }
            #[cfg(feature = "voice")]
            Intent::Listen(sid, e, on) => {
                self.session
                    .voice
                    .shell_listen(&self.service_ui, sid, e, on)
            }
            #[cfg(feature = "voice")]
            Intent::Watch(sid, e) => {
                if self.session.voice.shell_session() != Some(e) {
                    return;
                }
                let Some(track) = self
                    .session
                    .voice
                    .shell_tracks()
                    .0
                    .into_iter()
                    .find(|t| t.track_sid == sid)
                else {
                    return;
                };
                if self
                    .screen_focus
                    .as_ref()
                    .is_some_and(|f| f.matches(Some(e), &sid))
                {
                    return;
                }
                let owner = crate::participant_mix_ui::remote_user(&track.participant);
                if !self.session.voice.shell_watch(sid.clone(), e) {
                    return;
                }
                // Only the actual track clicked above is received. Existing local
                // publication keeps running; an unpublished local preview is disposed.
                if self.session.voice.is_sharing_requested() {
                    self.session.platform.hide_preview();
                } else {
                    self.session.platform.stop_capture();
                }
                self.local_preview.update(None, None);
                self.remote_preview.update(None, None);
                self.drag = None;
                let fullscreen = self
                    .screen_focus
                    .as_ref()
                    .is_some_and(|f| f.fullscreen_owned);
                self.screen_focus = Some(ScreenFocus::new(sid, e, owner, fullscreen));
                self.switch(Pane::Screen, w, cx);
            }
            #[cfg(feature = "voice")]
            Intent::StopView => {
                self.session.voice.stop_view();
                self.remote_preview.update(None, None);
                self.drag = None;
                if let Some(focus) = self.screen_focus.take()
                    && focus.fullscreen_owned
                    && w.is_fullscreen()
                {
                    w.toggle_fullscreen();
                }
                if self.pane == Pane::Screen && !self.session.platform.shell_active_or_pending() {
                    self.session.platform.shell_list();
                }
            }
            #[cfg(feature = "voice")]
            Intent::ProcessList(e) => self.session.voice.shell_process_list(&self.service_ui, e),
            #[cfg(feature = "voice")]
            Intent::ProcessStart(t, e) => self.session.voice.shell_process(t, e),
            #[cfg(feature = "voice")]
            Intent::ProcessStop => self.session.voice.shell_process_stop(),
            #[cfg(feature = "voice")]
            Intent::Device(d, id, e, peer) => {
                if peer {
                    self.session.peer.shell_device(d, id, e)
                } else {
                    self.session.voice.shell_device(d, id, e)
                }
            }
            #[cfg(feature = "voice")]
            Intent::Noise(n, e) => self.session.voice.shell_noise(n, e),
            #[cfg(feature = "voice")]
            Intent::PushToTalk | Intent::Overlay(_) => {
                let mut p = self.session.prefs.lock().unwrap_or_else(|e| e.into_inner());
                match action {
                    Intent::PushToTalk => p.push_to_talk = !p.push_to_talk,
                    Intent::Overlay(which) => which.toggle(&mut p),
                    _ => unreachable!(),
                };
                drop(p);
                self.persist();
            }
            Intent::Channel(parent) => {
                if self.session.parent_space == Some(parent)
                    && self.session.info(parent).is_some_and(Space::can_invite)
                {
                    self.switch(Pane::Channel, w, cx);
                    self.channel_parent = Some(parent);
                    self.channel_voice = false;
                }
            }
            Intent::ChannelKind => {
                if self.pane == Pane::Channel {
                    self.channel_voice = !self.channel_voice;
                }
            }
            Intent::ContactMenu(id) => {
                self.contact_menu = if self.contact_menu == Some(id) {
                    None
                } else {
                    Some(id)
                };
                self.confirm_relation = None;
            }
            Intent::Relation(id, kind, confirmed) => {
                if self.pane != Pane::Contacts || self.session.control.busy() {
                    return;
                }
                let f = &self.session.friends;
                let known = match kind {
                    Relation::Remove => {
                        f.friends.iter().chain(&f.outgoing).any(|p| p.user_id == id)
                    }
                    Relation::Block => f
                        .friends
                        .iter()
                        .chain(&f.incoming)
                        .chain(&f.outgoing)
                        .any(|p| p.user_id == id),
                    Relation::Unblock => f.blocked.iter().any(|p| p.user_id == id),
                };
                if !known {
                    return;
                }
                if !confirmed {
                    self.confirm_relation = Some((id, kind));
                } else if self.confirm_relation == Some((id, kind)) {
                    self.confirm_relation = None;
                    self.contact_menu = None;
                    self.session.start(match kind {
                        Relation::Remove => Request::FriendRemove(id),
                        Relation::Block => Request::FriendBlock(id),
                        Relation::Unblock => Request::FriendUnblock(id),
                    });
                }
            }
            Intent::AutoUpdates => {
                let mut p = self.session.prefs.lock().unwrap_or_else(|e| e.into_inner());
                p.check_updates_on_startup = !p.check_updates_on_startup;
                self.session
                    .update
                    .set_startup_check(p.check_updates_on_startup);
                drop(p);
                self.persist();
            }
            Intent::Pane(p) => self.switch(p, w, cx),
            Intent::Nav => {
                if f32::from(w.viewport_size().width) >= 760. {
                    self.wide_collapsed = !self.wide_collapsed;
                } else {
                    self.nav = !self.nav;
                }
                self.sync_chat_actions(w, cx);
            }
            Intent::Feedback(shown) => {
                let mut p = self.session.prefs.lock().unwrap_or_else(|e| e.into_inner());
                let Some(enabled) =
                    feedback_target(self.pane == Pane::Settings, shown, p.call_feedback_sounds)
                else {
                    return;
                };
                crate::key_settings::set_feedback(&mut p, enabled);
                drop(p);
                self.persist();
            }
            Intent::AvatarPicker => {
                self.crop_drag = None;
                #[cfg(windows)]
                self.session.avatars.shell_pick_windows(&self.service_ui);
                #[cfg(not(windows))]
                if let Some(ticket) = self.session.avatars.shell_begin_pick() {
                    let result = cx.prompt_for_paths(gpui::PathPromptOptions {
                        files: true,
                        directories: false,
                        multiple: false,
                        prompt: Some(tr("Choose a PNG avatar", "Выберите PNG для аватара").into()),
                    });
                    cx.spawn_in(w, async move |this, cx| {
                        let result = match result.await {
                            Ok(Ok(Some(mut paths))) if paths.len() == 1 => Ok(paths.pop()),
                            Ok(Ok(None)) => Ok(None),
                            _ => Err(()),
                        };
                        let _ = this.update_in(cx, |s, _, cx| {
                            s.session
                                .avatars
                                .shell_read_pick(ticket, result, &s.service_ui);
                            cx.notify();
                        });
                    })
                    .detach();
                }
            }
            Intent::AvatarCrop(x, y, zoom) => self.session.avatars.shell_adjust(x, y, zoom),
            Intent::AvatarCancel => {
                self.crop_drag = None;
                self.session.avatars.shell_cancel();
            }
            Intent::AvatarApply(remove) => {
                self.crop_drag = None;
                self.session.avatars.shell_apply(remove);
            }
            Intent::RenameProfile => {
                if self.pane == Pane::Profile
                    && self.session.account.is_some()
                    && !self.session.control.busy()
                {
                    if field.is_empty() || field.len() > 64 || field.chars().any(char::is_control) {
                        self.session.notice = tr(
                            "Name must contain 1–64 UTF-8 bytes and no control characters.",
                            "Имя должно содержать 1–64 байта UTF-8 без управляющих символов.",
                        )
                        .into();
                    } else if self
                        .session
                        .account
                        .as_ref()
                        .is_some_and(|a| a.name != field)
                    {
                        self.session.start(Request::Rename(field));
                    }
                }
            }
            Intent::CaptureKey(a) => {
                if self.pane != Pane::Settings {
                    return;
                }
                // UI Automation activation is not a mouse click and may leave a
                // previous editor focused. Keep native input and its focus ring
                // on the exact selected row while and after recording.
                if let Some(i) = relayhush_desktop::HotkeyAction::ALL
                    .iter()
                    .position(|k| *k == a)
                {
                    w.focus(&self.shortcut_rows[i], cx);
                }
                self.capturing = Some(relayhush_desktop::hotkey_editor::ShortcutEdit::new(a));
                self.shortcut_modifiers = Default::default();
                self.session
                    .prefs
                    .lock()
                    .unwrap_or_else(|e| e.into_inner())
                    .hotkey_capture = true;
            }
            Intent::ApplyKey => self.apply_key(),
            Intent::CancelKey => self.cancel_capture(),
            Intent::ClearKey => self.proposed_key(None),
            Intent::DefaultKey => {
                if let Some(edit) = self.capturing {
                    self.proposed_key(
                        relayhush_desktop::HotkeyBindings::default().chord(edit.action),
                    );
                }
            }
            Intent::AlternateKey(key) => self.proposed_key(Some(
                relayhush_desktop::HotkeyChord::new(key, false, false, false),
            )),
            Intent::ResetKeys => {
                if self.pane == Pane::Settings && self.capturing.is_none() {
                    self.session
                        .prefs
                        .lock()
                        .unwrap_or_else(|e| e.into_inner())
                        .hotkeys = Default::default();
                    self.persist();
                }
            }
            Intent::Room(id) => {
                if self.session.selected != Some(id) {
                    self.reset_chat_actions();
                }
                self.switch(Pane::Conversation, w, cx);
                self.session.select(id);
            }
            Intent::OpenDm(id) => {
                self.session.start(Request::OpenDm(id));
                self.switch(Pane::Conversation, w, cx);
            }
            Intent::PasteInvite => {
                if self.session.account.is_some()
                    || self.session.control.busy()
                    || self.session.vault.busy()
                {
                    return;
                }
                let text = cx.read_from_clipboard().and_then(|item| item.text());
                match text
                    .as_deref()
                    .and_then(|t| relayhush_desktop::invite_link::Invitation::parse(t).ok())
                {
                    Some(invite) => {
                        let value = invite.to_link();
                        self.origin
                            .update(cx, |field, c| field.replace_all(&value, w, c));
                        self.session.notice.clear();
                        self.signin_attempted = false;
                        let name_handle = gpui::Focusable::focus_handle(self.name.read(cx), cx);
                        w.focus(&name_handle, cx);
                    }
                    None => {
                        self.session.notice = relayhush_desktop::invite_link::INVALID_LINK.into();
                    }
                }
            }
            Intent::SignInOptions => {
                if self.session.account.is_some()
                    || self.session.control.busy()
                    || self.session.vault.busy()
                {
                    return;
                }
                self.advanced = !self.advanced;
                self.signin_attempted = false;
                self.session.notice.clear();
                let (placeholder, label) = if self.advanced {
                    (
                        SERVER_EXAMPLE,
                        tr(
                            "Server address or invitation",
                            "Адрес сервера или приглашение",
                        ),
                    )
                } else {
                    (INVITE_EXAMPLE, tr("Invitation link", "Ссылка-приглашение"))
                };
                self.origin.update(cx, |field, c| {
                    field.appearance(Colors::for_dark(self.dark), placeholder);
                    field.set_label(label);
                    c.notify();
                });
            }
            Intent::NewAccount => {
                if self.session.account.is_some()
                    || self.session.control.busy()
                    || self.session.vault.busy()
                {
                    return;
                }
                self.signin_attempted = true;
                self.session.notice.clear();
                self.session.endpoint_input = self.origin.read(cx).value().trim().into();
                self.session.name = self.name.read(cx).value().trim().into();
                let valid = SignInDestination::parse(&self.session.endpoint_input)
                    .is_ok_and(|d| self.advanced || matches!(d, SignInDestination::Invite(_)));
                if valid && relayhush_desktop::invite_link::valid_display_name(&self.session.name) {
                    self.session.login(true);
                } else if !valid {
                    let handle = gpui::Focusable::focus_handle(self.origin.read(cx), cx);
                    w.focus(&handle, cx);
                } else {
                    let handle = gpui::Focusable::focus_handle(self.name.read(cx), cx);
                    w.focus(&handle, cx);
                }
            }
            Intent::Recover => {
                if !self.advanced
                    || self.session.account.is_some()
                    || self.session.control.busy()
                    || self.session.vault.busy()
                {
                    return;
                }
                let raw = self.origin.read(cx).value().trim();
                let Ok(ep) = SignInDestination::parse(raw).and_then(|d| d.for_account_recovery())
                else {
                    self.session.notice = relayhush_desktop::invite_link::RECOVERY_LINK.into();
                    cx.notify();
                    return;
                };
                self.session.endpoint_input = ep.origin().into();
                if let Some(token) = cx.read_from_clipboard().and_then(|c| c.text())
                    && token.len() <= 1024
                    && !token.trim().is_empty()
                {
                    self.session.token_input = token.trim().into();
                    self.session.login(false);
                } else {
                    self.session.notice = "No recovery key in clipboard".into();
                }
            }
            Intent::Remember => {
                if self.session.account.is_none()
                    && self.session.vault.available()
                    && !self.session.control.busy()
                    && !self.session.vault.busy()
                {
                    self.session.remember_after_login = !self.session.remember_after_login;
                }
            }
            Intent::Recall => {
                if self.session.account.is_some()
                    || self.session.control.busy()
                    || self.session.vault.busy()
                {
                    return;
                }
                if let Some(origin) = self.session.remembered_origin.clone()
                    && let Ok(ep) = relayhush_desktop::Endpoint::parse(&origin)
                {
                    self.session.notice.clear();
                    self.session.endpoint_input = origin;
                    self.session.vault.recall(ep);
                }
            }
            Intent::Forget => {
                if let Some(raw) = self.session.remembered_origin.as_ref()
                    && let Ok(ep) = relayhush_desktop::Endpoint::parse(raw)
                {
                    self.session.vault.forget(ep);
                }
            }
            Intent::PickChatImage(room) => {
                if self.chat_surface_visible(w) {
                    self.pick_chat_image(room, w, cx);
                }
            }
            Intent::SendChatImage(room, generation) => {
                if self.chat_surface_visible(w) {
                    self.session.send_image(room, generation);
                }
            }
            Intent::CancelChatImage(room, generation) => {
                if self.chat_surface_visible(w)
                    && self.session.selected == Some(room)
                    && !self.session.image_uploading()
                {
                    self.session.image_ui.cancel_if(generation);
                }
            }
            Intent::ViewChatImage(room, id, thumbnail) => {
                if self.chat_surface_visible(w) {
                    self.chat_actions.close();
                    self.session.open_image(room, id, thumbnail);
                }
            }
            Intent::CloseChatImage => self.session.close_image(),
            Intent::ToggleMessageActions(row) => {
                self.sync_chat_actions(w, cx);
                if self
                    .session
                    .visible_messages()
                    .iter()
                    .any(|m| m.id == row.message)
                    && self.chat_actions.toggle(row)
                    && let Some(focus) = self.message_action_focus.get(&row.message)
                {
                    w.focus(focus, cx);
                }
            }
            Intent::MessageAction(row, ticket, command) => {
                self.sync_chat_actions(w, cx);
                let eligible = if ticket.is_some() {
                    self.session
                        .visible_messages()
                        .iter()
                        .any(|m| m.id == row.message)
                } else {
                    self.session.pinned_open
                        && self
                            .session
                            .pin_summaries
                            .iter()
                            .any(|m| m.id == row.message)
                };
                if eligible && self.chat_actions.allows(row, ticket) {
                    if ticket.is_some() {
                        self.close_chat_actions(w, cx);
                    }
                    match command {
                        chat_actions::MessageCommand::Copy => {
                            if let Some(text) =
                                self.session.message_text(row.scope.room, row.message)
                            {
                                cx.write_to_clipboard(ClipboardItem::new_string(text.to_owned()));
                                self.session.notice = tr("Text copied", "Текст скопирован").into();
                            }
                        }
                        chat_actions::MessageCommand::Pin(pinned) => {
                            self.session
                                .pin_message(row.scope.room, row.message, pinned)
                        }
                    }
                }
            }
            Intent::PinnedMessages(scope) => {
                if self.chat_surface_visible(w) && self.chat_actions.accepts_scope(scope) {
                    self.session.toggle_pins(scope.room);
                }
            }
            Intent::JumpToPin(row) => {
                if self.chat_surface_visible(w) && self.chat_actions.accepts_scope(row.scope) {
                    self.chat_actions.close();
                    self.session.jump_to_pin(row.scope.room, row.message);
                }
            }
            Intent::PinnedLatest(scope) => {
                if self.chat_surface_visible(w) && self.chat_actions.accepts_scope(scope) {
                    self.session.leave_pinned_context();
                    self.scroller = gpui::ScrollHandle::new();
                    self.scroller.scroll_to_bottom();
                    self.rendered_timeline = None;
                }
            }
            Intent::CopyToken => {
                if let Some(t) = &self.session.token {
                    cx.write_to_clipboard(ClipboardItem::new_string(t.clone()));
                }
            }
            Intent::SignOut => {
                self.reset_chat_actions();
                self.session.reset();
                self.switch(Pane::Conversation, w, cx);
                self.persist();
            }
            Intent::Submit => {
                if self.session.control.busy() {
                    return;
                }
                if self.session.account.is_none() {
                    self.action(Intent::NewAccount, w, cx);
                    return;
                }
                match self.pane {
                    Pane::Profile => {
                        if !self.session.avatars.shell_has_crop() {
                            self.action(Intent::RenameProfile, w, cx);
                        }
                    }
                    Pane::Conversation => {
                        if let Some(id) = self.session.selected
                            && self.session.can_message(id)
                            && !field.is_empty()
                        {
                            self.session.draft = field.clone();
                            self.session.start(Request::Send(id, field.clone()));
                            self.submitted = Some((id, field));
                        }
                    }
                    Pane::Channel if !field.is_empty() => {
                        if let Some(parent) = self.channel_parent
                            && self.session.parent_space == Some(parent)
                            && self.session.info(parent).is_some_and(Space::can_invite)
                        {
                            self.session.start(Request::CreateChannel(
                                parent,
                                field,
                                if self.channel_voice { "voice" } else { "text" }.into(),
                            ));
                            self.switch(Pane::Conversation, w, cx);
                        }
                    }
                    Pane::Create if !field.is_empty() => {
                        self.session.start(Request::Create(field));
                        self.switch(Pane::Conversation, w, cx);
                    }
                    Pane::Join => {
                        if let Some(ep) = self.session.endpoint.as_ref() {
                            match relayhush_desktop::invite_link::Invitation::join_code_for(
                                ep, &field,
                            ) {
                                Ok(code) => {
                                    self.session.start(Request::Join(code));
                                    self.switch(Pane::Conversation, w, cx)
                                }
                                Err(e) => self.session.notice = e.into(),
                            }
                        }
                    }
                    Pane::AddFriend => {
                        if let Ok(id) = field.parse::<i64>()
                            && id > 0
                        {
                            self.session.start(Request::FriendRequest(id));
                            self.switch(Pane::Contacts, w, cx)
                        }
                    }
                    _ => {}
                }
            }
            Intent::CreateInvite => {
                if self.pane == Pane::Conversation
                    && let Some(id) = self.session.parent_space
                    && self.session.info(id).is_some_and(Space::can_invite)
                {
                    self.session.start(Request::Invite(id));
                }
            }
            Intent::CopyInvite => {
                self.session
                    .copy_current_invitation(self.pane == Pane::Conversation, |invite| {
                        #[cfg(windows)]
                        {
                            Some(relayhush_platform::copy_member_invitation(
                                &invite.link.to_link(),
                            ))
                        }
                        #[cfg(not(windows))]
                        {
                            cx.write_to_clipboard(ClipboardItem::new_string(invite.link.to_link()));
                            None // GPUI returns unit even if X11/Wayland could not write.
                        }
                    });
            }
            Intent::Respond(id, yes) => self.session.start(Request::FriendRespond(id, yes)),
            Intent::Language | Intent::Theme | Intent::Motion => {
                let mut p = self.session.prefs.lock().unwrap_or_else(|e| e.into_inner());
                match action {
                    Intent::Language => {
                        p.language = if p.language == Language::Russian {
                            Language::English
                        } else {
                            Language::Russian
                        }
                    }
                    Intent::Theme => p.dark_theme = !p.dark_theme,
                    _ => p.reduce_motion = !p.reduce_motion,
                }
                self.dark = p.dark_theme;
                cx.set_reduce_motion(self.system_reduced || p.reduce_motion);
                set_language(p.language);
                drop(p);
                let c = Colors::for_dark(self.dark);
                for (f, n) in [
                    (
                        &self.origin,
                        if self.advanced {
                            SERVER_EXAMPLE
                        } else {
                            INVITE_EXAMPLE
                        },
                    ),
                    (&self.name, tr("Your name", "Ваше имя")),
                    (&self.form, self.form_label(self.pane)),
                    (&self.entry, tr("Write a message", "Написать сообщение")),
                ] {
                    f.update(cx, |e, cx| {
                        e.appearance(c, n);
                        cx.notify()
                    });
                }
                self.origin.update(cx, |field, c| {
                    field.set_label(if self.advanced {
                        tr(
                            "Server address or invitation",
                            "Адрес сервера или приглашение",
                        )
                    } else {
                        tr("Invitation link", "Ссылка-приглашение")
                    });
                    c.notify();
                });
                self.persist();
            }
            #[cfg(all(windows, target_arch = "x86_64", feature = "stable-client"))]
            Intent::InstallUpdate => {
                if !self.update_idle(cx) {
                    return;
                }
                self.session.update.request_install();
                self.switch(Pane::Updates, w, cx);
                self.advance(w, cx);
                return;
            }
            Intent::CheckUpdates => self.session.update.check(),
            Intent::DownloadUpdate(choice) => self.session.update.download(choice),
            #[cfg(feature = "portable-provenance")]
            Intent::VerifyStagedPublisher => {
                self.session.update.verify_staged_with_helper_consent()
            }
            Intent::OpenUpdate => self.session.update.open_folder(),
            Intent::CancelUpdate => self.session.update.cancel(),
            Intent::DiscardUpdate => self.session.update.discard(),
            #[cfg(feature = "voice")]
            Intent::Call => {
                if let Some(id) = self.session.selected
                    && self.session.can_call(id)
                    && !self.session.control.busy()
                    && self.session.call_space.is_none()
                    && !self.session.peer.active()
                {
                    crate::panic_receipt::set_phase(crate::panic_receipt::Phase::CallRequested);
                    self.call_chat = false;
                    let is_dm = self.session.info(id).is_some_and(Space::is_dm);
                    if is_dm {
                        crate::panic_receipt::set_phase(crate::panic_receipt::Phase::PeerStart);
                        if let (Some(ep), Some(token), Some(account)) = (
                            &self.session.endpoint,
                            &self.session.token,
                            &self.session.account,
                        ) {
                            let initial = self
                                .session
                                .info(id)
                                .and_then(|s| s.peer_user_id)
                                .and_then(|user| {
                                    self.session.mix_scope().map(|s| {
                                        (user, self.session.participant_mixer.get(&s, user).into())
                                    })
                                });
                            self.session.peer_label = self.session.current_name(id);
                            self.session.peer.start(
                                ep.origin(),
                                token.clone(),
                                account.user_id,
                                id,
                                initial,
                            );
                        }
                    } else {
                        self.session.begin_call(id);
                    }
                }
            }
            #[cfg(feature = "voice")]
            Intent::Leave => {
                if self.session.peer.active() {
                    self.session.peer.stop();
                } else {
                    self.session.end_call();
                }
                self.session.platform.stop_capture();
            }
            #[cfg(feature = "voice")]
            Intent::Mic => {
                if !self
                    .session
                    .prefs
                    .lock()
                    .unwrap_or_else(|e| e.into_inner())
                    .push_to_talk
                {
                    if self.session.peer.active() {
                        self.session.peer.shell_mic();
                    } else {
                        self.session.voice.user_toggle_mic();
                    }
                }
            }
            #[cfg(feature = "voice")]
            Intent::Deafen => {
                if self.session.peer.active() {
                    self.session.peer.shell_deafen();
                } else {
                    self.session.voice.user_toggle_deafen();
                }
            }
            #[cfg(feature = "voice")]
            Intent::ScreenList => {
                if self.pane == Pane::Screen
                    && self.screen_focus.is_none()
                    && self.session.account.is_some()
                    && !self.session.platform.shell_active_or_pending()
                {
                    self.session.platform.shell_list();
                }
            }
            #[cfg(feature = "voice")]
            Intent::ScreenTab(tab) => {
                if self.pane == Pane::Screen && self.screen_focus.is_none() {
                    self.screen_tab = tab;
                }
            }
            #[cfg(feature = "voice")]
            Intent::ScreenFullscreen => {
                if self.pane == Pane::Screen
                    && let Some(focus) = self.screen_focus.as_mut()
                {
                    let was_fullscreen = w.is_fullscreen();
                    w.toggle_fullscreen();
                    focus.fullscreen_owned = !was_fullscreen;
                }
            }
            #[cfg(feature = "voice")]
            Intent::ScreenStart(t) => {
                if self.pane == Pane::Screen
                    && self.screen_focus.is_none()
                    && self.session.account.is_some()
                    && self.screen_tab.accepts(t)
                {
                    self.session.platform.shell_preview(t);
                }
            }
            #[cfg(feature = "voice")]
            Intent::ScreenPublish => {
                if self.pane == Pane::Screen
                    && self.screen_focus.is_none()
                    && self.session.account.is_some()
                    && self.session.voice.shell_session().is_some()
                {
                    self.session.voice.shell_publish(&self.session.platform)
                }
            }
            #[cfg(feature = "voice")]
            Intent::ScreenStop => {
                self.session.voice.stop_screen();
                self.session.platform.stop_capture();
            }
            #[cfg(feature = "voice")]
            Intent::ShareQuality(choice) => {
                if self.pane == Pane::Screen
                    && self.screen_focus.is_none()
                    && !self.session.platform.shell_active_or_pending()
                {
                    self.session.platform.shell_quality(choice.capture_720());
                    self.session.voice.shell_quality(choice.transport());
                }
            }
        }
        cx.notify();
    }
}
impl Drop for Shell {
    fn drop(&mut self) {
        self.cancel_capture();
        self.persist();
        self.session.platform.stop();
        #[cfg(feature = "voice")]
        {
            self.session.voice.stop();
            self.session.peer.stop();
        }
    }
}
pub(super) fn run() {
    let store = Store::open();
    gpui_platform::application()
        .with_assets(assets::Assets)
        .with_quit_mode(QuitMode::LastWindowClosed)
        .run(move |cx: &mut App| {
            input::bind(cx);
            cx.bind_keys(shell_bindings());
            let bounds = Bounds::centered(None, size(px(1100.), px(730.)), cx);
            cx.open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    window_min_size: Some(size(px(420.), px(420.))),
                    titlebar: Some(gpui::TitlebarOptions {
                        title: Some("Relayhush".into()),
                        ..Default::default()
                    }),
                    ..Default::default()
                },
                |w, cx| cx.new(|cx| Shell::new(store, w, cx)),
            )
            .detach_and_log_err(cx);
            cx.activate(true);
        });
}

// A delayed accessibility press can refer to an older label after a click or pane change.
// Apply that displayed choice once; never blindly invert a newer state.
fn feedback_target(in_settings: bool, shown: bool, current: bool) -> Option<bool> {
    (in_settings && shown == current).then_some(!shown)
}

#[cfg(test)]
mod feedback_target_tests {
    use super::feedback_target;
    #[test]
    fn only_a_current_visible_setting_can_change_and_each_label_is_idempotent() {
        for shown in [false, true] {
            assert_eq!(feedback_target(true, shown, shown), Some(!shown));
            assert_eq!(feedback_target(true, shown, !shown), None);
            assert_eq!(feedback_target(false, shown, shown), None);
            assert_eq!(feedback_target(false, shown, !shown), None);
        }
    }
}

#[cfg(test)]
mod shortcut_scope_tests {
    use super::*;
    use gpui::{KeyContext, Keymap, Keystroke};

    #[test]
    fn actual_keymap_routes_escape_to_the_editor_and_does_not_close_or_submit_while_rebinding() {
        let map = Keymap::new(shell_bindings().into());
        let keys = |stroke: &'static str, scopes: &[&str]| {
            let contexts: Vec<_> = scopes
                .iter()
                .map(|s| KeyContext::parse(s).unwrap())
                .collect();
            let (matches, pending) =
                map.bindings_for_input(&[Keystroke::parse(stroke).unwrap()], &contexts);
            assert!(!pending);
            matches
                .iter()
                .map(|b| b.action().name())
                .collect::<Vec<_>>()
        };
        let close = if cfg!(target_os = "macos") {
            "cmd-w"
        } else {
            "ctrl-w"
        };
        assert_eq!(
            keys("escape", &[NAVIGATION_SCOPE]),
            vec![gpui::Action::name(&Escape)]
        );
        assert_eq!(
            keys("escape", &[RECORDING_SCOPE]),
            vec![gpui::Action::name(&CancelShortcut)]
        );
        assert!(keys(close, &[RECORDING_SCOPE]).is_empty());
        assert_eq!(
            keys(close, &[NAVIGATION_SCOPE]),
            vec![gpui::Action::name(&Close)]
        );
        assert!(keys("tab", &[RECORDING_SCOPE]).is_empty());
        assert!(keys("enter", &[RECORDING_SCOPE, "RelayText"]).is_empty());
        assert_eq!(
            keys("enter", &[NAVIGATION_SCOPE, "RelayText"]),
            vec![gpui::Action::name(&Submit)]
        );
    }
}
