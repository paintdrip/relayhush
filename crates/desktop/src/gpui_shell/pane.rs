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

#[cfg(test)]
mod tests {
    use super::*;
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
