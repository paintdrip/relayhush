use relayhush_desktop::{
    HotkeyAction as Action, HotkeyBindings, HotkeyChord, HotkeyError, HotkeyPoller, KeySample,
    Preferences, hotkey_commands,
};

#[test]
fn legacy_preferences_keep_defaults_and_explicit_old_keys() {
    let old: Preferences =
        serde_json::from_str(r#"{"language":"English","hotkeys":{"keys":[119,118,121,122]}}"#)
            .unwrap();
    let old = old.checked();
    assert_eq!(old.hotkeys.key(Action::Mute), 118);
    assert_eq!(
        old.hotkeys.chord(Action::Mute),
        Some(HotkeyChord::new(118, false, false, false))
    );
    assert!(old.call_feedback_sounds);
    assert_eq!(old.language, relayhush_desktop::Language::English);
    let mut saved = old;
    saved.call_feedback_sounds = false;
    saved.hotkey_capture = true;
    let restored: Preferences =
        serde_json::from_str(&serde_json::to_string(&saved).unwrap()).unwrap();
    assert!(!restored.call_feedback_sounds && !restored.hotkey_capture);
    assert!(!old.hotkey_capture);
}

#[test]
fn chord_conflicts_are_non_destructive_and_disabled_binding_stays_disabled() {
    let mut keys = HotkeyBindings::default();
    let chord = HotkeyChord::new(b'M' as u16, true, true, false);
    assert_eq!(keys.assign(Action::Mute, Some(chord)), Ok(()));
    let before = keys;
    assert_eq!(
        keys.assign(
            Action::Deafen,
            Some(HotkeyChord::new(b'M' as u16, false, false, true))
        ),
        Err(HotkeyError::Conflict(Action::Mute))
    );
    assert_eq!(keys, before);
    assert_eq!(
        keys.assign(
            Action::Mute,
            Some(HotkeyChord::new(b'M' as u16, false, false, false))
        ),
        Err(HotkeyError::Invalid)
    );
    assert_eq!(keys, before);
    keys.assign(Action::Mute, None).unwrap();
    keys.assign(Action::Deafen, None).unwrap();
    let saved = serde_json::to_string(&keys).unwrap();
    let loaded: HotkeyBindings = serde_json::from_str(&saved).unwrap();
    assert!(loaded.valid());
    assert_eq!(loaded.chord(Action::Mute), None);
    assert_eq!(loaded.chord(Action::Deafen), None);
}

#[test]
fn poll_only_assigned_primary_and_assigned_modifiers_single_press_rearm() {
    let mut keys = HotkeyBindings::default();
    for action in Action::ALL {
        keys.assign(action, None).unwrap();
    }
    keys.assign(
        Action::Mute,
        Some(HotkeyChord::new(b'M' as u16, true, true, false)),
    )
    .unwrap();
    let mut poll = HotkeyPoller::default();
    let mut queried = Vec::new();
    let mut sample = |state: &[u16], available| {
        queried.clear();
        let event = poll.sample(keys, available, |key| {
            queried.push(key);
            Some(state.contains(&key))
        })[1];
        assert!(
            queried
                .iter()
                .all(|k| [b'M' as u16, 0x10, 0x11].contains(k))
        );
        if !available {
            assert!(queried.is_empty());
        }
        event
    };
    assert!(!sample(&[b'M' as u16, 0x10, 0x11], true).pressed); // initially held, no activation
    assert!(!sample(&[], true).pressed);
    assert!(!sample(&[b'M' as u16, 0x11], true).pressed);
    assert!(sample(&[b'M' as u16, 0x11, 0x10], true).pressed);
    assert!(!sample(&[b'M' as u16, 0x11, 0x10], true).pressed); // repeat held
    assert!(sample(&[b'M' as u16, 0x11], true).released);
    assert!(!sample(&[b'M' as u16, 0x11, 0x10], true).pressed); // base still held
    assert!(!sample(&[], true).pressed);
    assert!(sample(&[b'M' as u16, 0x11, 0x10], true).pressed);
    assert!(sample(&[b'M' as u16, 0x11, 0x10], false).released);
    assert!(!sample(&[b'M' as u16, 0x11, 0x10], true).pressed); // editing/reconnect
}

#[test]
fn shared_group_and_peer_command_policy_prioritizes_deafen_and_mute() {
    let mut events = [KeySample::default(); 4];
    events[1].pressed = true;
    assert_eq!(
        hotkey_commands(events, false, false, false).microphone,
        Some(true)
    );
    assert_eq!(
        hotkey_commands(events, false, true, false).microphone,
        Some(false)
    );
    assert_eq!(
        hotkey_commands(events, true, true, false).microphone,
        Some(true)
    );
    assert_eq!(
        hotkey_commands(events, false, true, true).microphone,
        Some(true)
    );
    assert!(hotkey_commands(events, false, false, false).user_microphone);
    events[2].pressed = true;
    assert!(!hotkey_commands(events, false, false, false).user_microphone);
    assert_eq!(
        hotkey_commands(events, false, true, false).deafen,
        Some(true)
    );
    assert_ne!(
        hotkey_commands(events, false, true, false).microphone,
        Some(false)
    );
    assert_eq!(
        hotkey_commands(events, false, true, true).deafen,
        Some(false)
    );
    assert_ne!(
        hotkey_commands(events, false, true, true).microphone,
        Some(false)
    );
    events = [KeySample::default(); 4];
    events[0].released = true;
    assert_eq!(
        hotkey_commands(events, true, false, false).microphone,
        Some(true)
    );
}
