//! Read-only presentation. No release notes, remote URLs, credentials or arbitrary paths are
//! renderable here. Only the updater's compatible Offer or already-held VerifiedDownload.
use super::*;

const NO_CHANNEL_EN: &str = "This build has no update channel.";
const NO_CHANNEL_RU: &str = "Для этой сборки нет канала обновлений.";

#[derive(Default, Debug, Eq, PartialEq)]
pub(crate) struct MemberUpdateView {
    pub status: String,
    pub channel: String,
    pub package: Option<String>,
    pub progress: Option<String>,
    pub receipt: Option<String>,
    pub next_step: Option<&'static str>,
    pub supported: bool,
    pub check: bool,
    pub download: bool,
    pub cancel: bool,
    pub manage: bool,
    #[cfg(feature = "portable-provenance")]
    pub publisher: bool,
    #[cfg(feature = "portable-provenance")]
    pub publisher_staged: bool,
}

impl DisplayProgress {
    fn member_text(self) -> String {
        fn bytes(caption: &str, received: u64, total: u64) -> String {
            let mib = |n: u64| n as f64 / 1_048_576.;
            if total == 0 {
                format!("{caption}: {:.1} MiB", mib(received))
            } else {
                format!("{caption}: {:.1} / {:.1} MiB", mib(received), mib(total))
            }
        }
        match self {
            Self::Checking => tr(
                "Checking release checksums…",
                "Проверяем контрольные суммы…",
            )
            .into(),
            Self::Downloading { received, total } => bytes(tr("Package", "Пакет"), received, total),
            Self::Validating => {
                tr("Checking package contents…", "Проверяем содержимое пакета…").into()
            }
            #[cfg(feature = "portable-provenance")]
            Self::DownloadingPublisherHelper { received, total } => bytes(
                tr("Temporary GitHub verifier", "Временная утилита GitHub"),
                received,
                total,
            ),
            #[cfg(feature = "portable-provenance")]
            Self::CheckingPublisher => tr(
                "Verifying GitHub provenance…",
                "Проверяем происхождение сборки GitHub…",
            )
            .into(),
            Self::Complete => tr("Checks finished.", "Проверки завершены.").into(),
        }
    }
}

fn member_actions(
    usable: bool,
    active: Option<(Operation, bool)>,
    offer: bool,
    held: bool,
) -> (bool, bool, bool, bool) {
    let free = usable && active.is_none();
    (
        free && !held,
        free && offer && !held,
        usable
            && matches!(
                active,
                Some((Operation::Check | Operation::Download, false))
            ),
        free && held,
    )
}

fn publisher_next_step(kind: BuildFlavor, publisher_checked: bool) -> &'static str {
    if !publisher_checked {
        return tr(
            "Do not open or install this package until you verify its publisher.",
            "Не открывайте и не устанавливайте пакет, пока не проверите издателя.",
        );
    }
    match kind {
        BuildFlavor::StableInstaller => tr(
            "Close Relayhush, then open the named MSI in the download folder. It updates this account only.",
            "Закройте Relayhush и откройте указанный MSI из папки загрузки. Установка только для вашей учётной записи.",
        ),
        BuildFlavor::StablePortable => tr(
            "Close Relayhush and extract the named ZIP into a new folder. Your profile is stored separately. Keep the old folder until the new version opens.",
            "Закройте Relayhush и распакуйте указанный ZIP в новую папку. Профиль хранится отдельно. Сохраните старую папку до первого запуска новой версии.",
        ),
        _ => tr(
            "Close Relayhush. Back up the existing installation and any local server data before manually extracting to a new folder.",
            "Закройте Relayhush. Сохраните старую установку и данные локального сервера, затем распакуйте ZIP в новую папку.",
        ),
    }
}

impl UpdateUi {
    pub(crate) fn member_view(&self) -> MemberUpdateView {
        let usable = supported();
        let kind = flavor().filter(|_| usable);
        let channel = format!(
            "{} · {}",
            CURRENT_VERSION,
            match kind {
                Some(BuildFlavor::StableInstaller) => tr(
                    "Windows installer · stable",
                    "Установщик Windows · стабильный канал"
                ),
                Some(BuildFlavor::StablePortable) =>
                    tr("Portable ZIP · stable", "Переносной ZIP · стабильный канал"),
                Some(BuildFlavor::TextPreview) =>
                    tr("Text preview · alpha", "Текстовая версия · альфа-канал"),
                Some(BuildFlavor::NativeVoice) =>
                    tr("Voice preview · alpha", "Голосовая версия · альфа-канал"),
                None => tr("Development build", "Разработческая сборка"),
            }
        );
        if !usable {
            return MemberUpdateView {
                channel,
                status: tr(NO_CHANNEL_EN, NO_CHANNEL_RU).into(),
                ..Default::default()
            };
        }
        let offer = self.compatible_offer();
        let held = self.verified.as_ref();
        let active = self.gate.active.map(|(t, c)| (t.operation, c));
        let (check, download, cancel, manage) =
            member_actions(usable, active, offer.is_some(), held.is_some());
        let status = match self.status {
            Status::Idle => tr(
                "You can check GitHub for a newer version.",
                "Можно проверить, вышла ли новая версия.",
            ),
            Status::Checking => tr("Checking for updates…", "Ищем обновления…"),
            Status::UpToDate => tr(
                "You have the latest compatible version.",
                "У вас последняя совместимая версия.",
            ),
            Status::Available => tr("A compatible update is available.", "Доступно обновление."),
            Status::Downloading => tr("Downloading and verifying…", "Загрузка и проверка…"),
            #[cfg(feature = "portable-provenance")]
            Status::VerifyingStaged => tr(
                "Checking the downloaded file’s publisher…",
                "Проверяем издателя скачанного файла…",
            ),
            Status::Verified => tr("Your package has been downloaded.", "Пакет скачан."),
            Status::Error => tr("Update operation failed.", "Не удалось выполнить операцию."),
            Status::Cancelled => tr("Cancelled.", "Отменено."),
            Status::Discarding => tr("Removing staged package…", "Удаляем скачанный пакет…"),
            Status::Opening => tr("Opening download folder…", "Открываем папку загрузки…"),
        };
        let status = if self.notice.is_empty() {
            status.into()
        } else {
            format!("{} {}", status, localized_notice(&self.notice))
        };
        MemberUpdateView {
            status,
            channel,
            supported: true,
            check,
            download,
            cancel,
            manage,
            package: held
                .map(|download| {
                    format!(
                        "{}: {}",
                        tr("Downloaded file", "Скачанный файл"),
                        download.package_name()
                    )
                })
                .or_else(|| {
                    offer.map(|o| {
                        format!(
                            "{} · {:.1} MiB",
                            o.asset_name(),
                            o.size_bytes() as f64 / 1_048_576.0
                        )
                    })
                }),
            progress: self
                .job
                .as_ref()
                .filter(|j| j.ticket.operation == Operation::Download)
                .and_then(|j| j.progress.try_lock().ok().map(|p| p.member_text())),
            receipt: held.map(|v| {
                if v.signature_verified()
                    && let Some(commit) = v.publisher_commit()
                {
                    format!(
                        "{} {} · {commit}. {}",
                        v.version(),
                        tr(
                            "· GitHub provenance verified",
                            "· Происхождение сборки GitHub подтверждено"
                        ),
                        tr(
                            "This is not a Windows signature.",
                            "Это не подпись Windows."
                        )
                    )
                } else {
                    let integrity = match v.flavor() {
                        BuildFlavor::StableInstaller => tr(
                            "SHA-256 and MSI package identity checked.",
                            "Проверены SHA-256 и идентификаторы MSI.",
                        ),
                        _ => tr(
                            "SHA-256 and ZIP structure checked.",
                            "Проверены SHA-256 и структура ZIP.",
                        ),
                    };
                    format!(
                        "{} · {} {}",
                        v.version(),
                        integrity,
                        tr(
                            "Publisher not independently verified.",
                            "Издатель отдельно не проверялся."
                        )
                    )
                }
            }),
            next_step: held.map(|download| {
                publisher_next_step(download.flavor(), download.signature_verified())
            }),
            #[cfg(feature = "portable-provenance")]
            publisher: download && portable_publisher_ui::available(offer),
            #[cfg(feature = "portable-provenance")]
            publisher_staged: manage
                && portable_publisher_ui::available(offer)
                && held
                    .zip(offer)
                    .is_some_and(|(file, o)| file.can_verify_publisher_for(o)),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_a_publisher_receipt_can_offer_family_specific_manual_steps() {
        for kind in [
            BuildFlavor::StableInstaller,
            BuildFlavor::StablePortable,
            BuildFlavor::TextPreview,
            BuildFlavor::NativeVoice,
        ] {
            let text = publisher_next_step(kind, false);
            assert!(
                text.starts_with("Do not open or install")
                    || text.starts_with("Не открывайте и не устанавливайте")
            );
            assert!(!text.contains("MSI") && !text.contains("ZIP"));
        }
        let msi = publisher_next_step(BuildFlavor::StableInstaller, true);
        let zip = publisher_next_step(BuildFlavor::StablePortable, true);
        assert!(msi.contains("MSI") && !msi.contains("ZIP"));
        assert!(zip.contains("ZIP") && !zip.contains("MSI"));
    }
    #[test]
    fn deliberate_actions_only_for_the_matching_state() {
        let none = (false, false, false, false);
        assert_eq!(member_actions(false, None, true, true), none);
        assert_eq!(
            member_actions(true, None, false, false),
            (true, false, false, false)
        );
        assert_eq!(
            member_actions(true, None, true, false),
            (true, true, false, false)
        );
        assert_eq!(
            member_actions(true, None, true, true),
            (false, false, false, true)
        );
        for operation in [Operation::Check, Operation::Download] {
            assert_eq!(
                member_actions(true, Some((operation, false)), true, false),
                (false, false, true, false)
            );
            assert_eq!(
                member_actions(true, Some((operation, true)), true, false),
                none
            );
        }
        for operation in [Operation::OpenFolder, Operation::Discard] {
            assert_eq!(
                member_actions(true, Some((operation, false)), true, true),
                none
            );
        }
    }
    #[test]
    fn progress_comes_from_a_real_named_worker_and_never_makes_up_a_total() {
        let text = DisplayProgress::from(Progress::Downloading {
            received: 1572864,
            total: 3145728,
        })
        .member_text();
        assert!(text.ends_with("1.5 / 3.0 MiB"));
        let unknown = DisplayProgress::from(Progress::Downloading {
            received: 524288,
            total: 0,
        })
        .member_text();
        assert!(unknown.ends_with("0.5 MiB") && !unknown.contains('/'));
    }
}
