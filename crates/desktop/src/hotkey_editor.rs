//! Pending GPUI shortcut proposal. The active binding is never changed until Apply.
use super::{HotkeyAction, HotkeyBindings, HotkeyChord, HotkeyError};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum EditError {
    Unsupported,
    Reserved,
    Conflict(HotkeyAction),
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Candidate {
    Waiting,
    Selected(Option<HotkeyChord>),
    Rejected(Option<HotkeyChord>, EditError),
}
#[derive(Debug, Clone, Copy)]
pub struct ShortcutEdit {
    pub action: HotkeyAction,
    pub candidate: Candidate,
}
impl ShortcutEdit {
    pub fn new(action: HotkeyAction) -> Self {
        Self {
            action,
            candidate: Candidate::Waiting,
        }
    }
    pub fn propose(&mut self, mut bindings: HotkeyBindings, chord: Option<HotkeyChord>) {
        // Alt+F4 can close the native window; never offer it as a new global chord.
        // Do not change old stored bindings or the background polling policy here.
        let reserved = chord.is_some_and(|c| {
            [false, true].into_iter().any(|ctrl| {
                [false, true]
                    .into_iter()
                    .any(|shift| c == HotkeyChord::new(0x73, ctrl, shift, true))
            })
        });
        self.candidate = if reserved {
            Candidate::Rejected(chord, EditError::Reserved)
        } else {
            match bindings.assign(self.action, chord) {
                Ok(()) => Candidate::Selected(chord),
                Err(HotkeyError::Invalid) => Candidate::Rejected(chord, EditError::Unsupported),
                Err(HotkeyError::Conflict(other)) => {
                    Candidate::Rejected(chord, EditError::Conflict(other))
                }
            }
        };
    }
    pub fn reject(&mut self, err: EditError) {
        self.candidate = Candidate::Rejected(None, err);
    }
    pub fn apply(&mut self, bindings: &mut HotkeyBindings) -> bool {
        let Candidate::Selected(chord) = self.candidate else {
            return false;
        };
        self.propose(*bindings, chord);
        if matches!(self.candidate, Candidate::Selected(_)) {
            bindings.assign(self.action, chord).is_ok()
        } else {
            false
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn chord(key: u16, ctrl: bool, shift: bool, alt: bool) -> HotkeyChord {
        HotkeyChord::new(key, ctrl, shift, alt)
    }
    #[test]
    fn pending_change_and_cancel_never_mutate_live_bindings() {
        let mut live = HotkeyBindings::default();
        let before = live;
        let proposed = chord(b'M' as u16, true, true, false);
        let mut edit = ShortcutEdit::new(HotkeyAction::Mute);
        edit.propose(live, Some(proposed));
        assert_eq!(edit.candidate, Candidate::Selected(Some(proposed)));
        assert_eq!(live, before);
        // Cancel drops the pending edit instead of saving it.
        let mut edit = ShortcutEdit::new(HotkeyAction::Mute);
        assert_eq!(live, before);
        edit.propose(live, Some(proposed));
        assert!(edit.apply(&mut live));
        assert_eq!(live.chord(HotkeyAction::Mute), Some(proposed));
    }
    #[test]
    fn clear_and_default_are_pending_until_apply() {
        let mut live = HotkeyBindings::default();
        let before = live;
        let mut edit = ShortcutEdit::new(HotkeyAction::Deafen);
        edit.propose(live, None);
        assert_eq!(edit.candidate, Candidate::Selected(None));
        assert_eq!(live, before);
        assert!(edit.apply(&mut live));
        assert_eq!(live.chord(HotkeyAction::Deafen), None);
        edit.propose(live, before.chord(HotkeyAction::Deafen));
        assert_eq!(live.chord(HotkeyAction::Deafen), None);
        assert!(edit.apply(&mut live));
        assert_eq!(live, before);
    }
    #[test]
    fn conflicting_primary_key_even_with_other_modifiers_and_reserved_chords_are_rejected() {
        let mut live = HotkeyBindings::default();
        let before = live;
        let mut edit = ShortcutEdit::new(HotkeyAction::Mute);
        let collision = chord(0x79, true, false, false);
        edit.propose(live, Some(collision));
        assert_eq!(
            edit.candidate,
            Candidate::Rejected(Some(collision), EditError::Conflict(HotkeyAction::Deafen))
        );
        assert!(!edit.apply(&mut live));
        let reserved = chord(0x73, false, false, true);
        edit.propose(live, Some(reserved));
        assert_eq!(
            edit.candidate,
            Candidate::Rejected(Some(reserved), EditError::Reserved)
        );
        assert!(!edit.apply(&mut live));
        let letter = chord(b'A' as u16, false, false, false);
        edit.propose(live, Some(letter));
        assert_eq!(
            edit.candidate,
            Candidate::Rejected(Some(letter), EditError::Unsupported)
        );
        assert!(!edit.apply(&mut live));
        assert_eq!(live, before);
    }
    #[test]
    fn apply_revalidates_current_bindings() {
        let mut live = HotkeyBindings::default();
        let proposed = chord(b'M' as u16, true, false, false);
        let mut edit = ShortcutEdit::new(HotkeyAction::Mute);
        edit.propose(live, Some(proposed));
        live.assign(HotkeyAction::Deafen, Some(proposed)).unwrap();
        let before = live;
        assert!(!edit.apply(&mut live));
        assert_eq!(live, before);
        assert_eq!(
            edit.candidate,
            Candidate::Rejected(Some(proposed), EditError::Conflict(HotkeyAction::Deafen))
        );
    }
}
