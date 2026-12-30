//! Navigation for the native member window; unknown or newly added screens are private by default.
#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub(super) enum Pane {
    Conversation,
    Contacts,
    Settings,
    Profile,
    Screen,
    #[cfg(feature = "voice")]
    Participants,
    #[cfg(feature = "voice")]
    Audio,
    Updates,
    Create,
    Channel,
    Join,
    AddFriend,
}
impl Pane {
    pub(super) fn available_signed_out(self) -> bool {
        #[cfg(feature = "voice")]
        if self == Self::Audio {
            return true;
        }
        matches!(self, Self::Settings | Self::Updates)
    }

    pub(super) fn back(self, profile_return: Self) -> Self {
        match self {
            Self::Profile => profile_return,
            #[cfg(feature = "voice")]
            Self::Audio => Self::Settings,
            _ => Self::Conversation,
        }
    }
}

/// A selected voice room is not a text conversation. Never present Join
/// guidance while that exact room already owns the active call.
#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub(super) enum VoiceRoomView {
    TextBuild,
    Available,
    OtherCall,
    Connecting,
    Connected,
}

impl VoiceRoomView {
    pub(super) fn from_call(
        voice_enabled: bool,
        selected: i64,
        active: Option<i64>,
        personal_active: bool,
        connected: bool,
    ) -> Self {
        if !voice_enabled {
            Self::TextBuild
        } else if active == Some(selected) {
            if connected {
                Self::Connected
            } else {
                Self::Connecting
            }
        } else if active.is_some() || personal_active {
            Self::OtherCall
        } else {
            Self::Available
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn exact_selected_voice_room_reflects_its_own_call_only() {
        use VoiceRoomView::*;
        assert_eq!(
            VoiceRoomView::from_call(false, 7, None, false, false),
            TextBuild
        );
        assert_eq!(
            VoiceRoomView::from_call(true, 7, None, false, false),
            Available
        );
        assert_eq!(
            VoiceRoomView::from_call(true, 7, Some(7), false, false),
            Connecting
        );
        assert_eq!(
            VoiceRoomView::from_call(true, 7, Some(7), false, true),
            Connected
        );
        assert_eq!(
            VoiceRoomView::from_call(true, 7, Some(8), false, true),
            OtherCall
        );
        assert_eq!(
            VoiceRoomView::from_call(true, 7, None, true, true),
            OtherCall
        );
    }

    #[test]
    fn member_only_pages_never_replace_the_invitation_when_signed_out() {
        for page in [
            Pane::Conversation,
            Pane::Contacts,
            Pane::Profile,
            Pane::Screen,
            Pane::Create,
            Pane::Channel,
            Pane::Join,
            Pane::AddFriend,
        ] {
            assert!(!page.available_signed_out());
        }
        assert!(Pane::Settings.available_signed_out());
        assert!(Pane::Updates.available_signed_out());
        assert_eq!(Pane::Profile.back(Pane::Contacts), Pane::Contacts);
    }

    #[cfg(feature = "voice")]
    #[test]
    fn the_visible_voice_preference_row_opens_and_goes_back_to_settings_before_login() {
        assert!(!Pane::Participants.available_signed_out());
        assert!(
            Pane::Audio.available_signed_out(),
            "a local-settings link instead shows the invitation"
        );
        assert_eq!(
            Pane::Audio.back(Pane::Conversation),
            Pane::Settings,
            "Back should return to the settings that opened audio"
        );
    }
}
