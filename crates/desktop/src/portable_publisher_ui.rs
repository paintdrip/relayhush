//! Separate opt-in presentation. This is never part of startup checking or
//! the default integrity-only Download button.
use eframe::egui;
use relayhush_desktop::tr;
use relayhush_updater::{BuildFlavor, Offer};

fn eligible(windows_x64: bool, flavor: Option<BuildFlavor>) -> bool {
    windows_x64 && flavor.is_some_and(BuildFlavor::publisher_verification_supported)
}
pub(super) fn available(offer: Option<&Offer>) -> bool {
    eligible(
        cfg!(all(target_os = "windows", target_arch = "x86_64")),
        offer.map(Offer::flavor),
    )
}

pub(super) fn consent_button(ui: &mut egui::Ui, offer: Option<&Offer>, enabled: bool) -> bool {
    if !available(offer) {
        return false;
    }
    ui.group(|ui| {
        ui.small(tr(
            "Optional publisher verification downloads the pinned official GitHub CLI (~15 MB), verifies its exact bytes and runs it in a temporary isolated job. No sign-in; the helper is not installed. Relayhush itself is not executed or installed.",
            "Дополнительная проверка издателя скачивает закреплённый официальный GitHub CLI (~15 МБ), проверяет его точные байты и запускает во временном изолированном процессе. Вход в аккаунт и установка помощника не нужны. Relayhush не запускается и не устанавливается.",
        ));
        ui.add_enabled(enabled, egui::Button::new(tr(
            "Download + verify GitHub publisher (use temporary helper)",
            "Скачать и проверить издателя GitHub (с временным помощником)",
        ))).clicked()
    }).inner
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_a_matching_portable_offer_can_show_explicit_consent() {
        assert!(eligible(true, Some(BuildFlavor::TextPreview)));
        assert!(!eligible(false, Some(BuildFlavor::TextPreview)));
        assert!(!eligible(true, Some(BuildFlavor::NativeVoice)));
        assert_eq!(
            eligible(true, Some(BuildFlavor::StablePortable)),
            BuildFlavor::StablePortable.publisher_verification_supported()
        );
        assert_eq!(
            eligible(true, Some(BuildFlavor::StableInstaller)),
            BuildFlavor::StableInstaller.publisher_verification_supported()
        );
        assert!(!eligible(true, None));
    }
}
