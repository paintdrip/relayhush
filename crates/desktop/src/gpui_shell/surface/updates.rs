use super::*;

impl Shell {
    pub(super) fn updates(&self, p: Colors, cx: &mut Context<Self>) -> AnyElement {
        let v = self.session.update.member_view();
        let mut list = div()
            .w_full()
            .max_w(px(560.))
            .flex()
            .flex_col()
            .items_start()
            .gap(px(8.))
            .child(
                fine(v.channel.clone(), p)
                    .id("update-channel")
                    .role(Role::Paragraph)
                    .aria_label(v.channel),
            )
            .child(
                div()
                    .id("update-status")
                    .role(Role::Status)
                    .aria_label(v.status.clone())
                    .mt(px(8.))
                    .font_weight(FontWeight::SEMIBOLD)
                    .child(v.status),
            );
        if v.supported {
            list = list.child(fine(tr("Official GitHub releases only. No account or call data is sent. Nothing is installed automatically.",
                "Только официальные релизы GitHub. Данные профиля и звонков не передаются. Ничего не устанавливается автоматически."), p));
            #[cfg(all(windows, target_arch = "x86_64", feature = "stable-client"))]
            if self.session.update.can_install() && !self.update_idle(cx) {
                list = list.child(fine(
                    tr(
                        "End your call and send or clear drafts to update.",
                        "Завершите звонок и отправьте или уберите черновик для обновления.",
                    ),
                    p,
                ));
            }
            #[cfg(all(windows, target_arch = "x86_64", feature = "stable-client"))]
            if self.session.update.can_install() && self.update_idle(cx) {
                list=list.child(fine(tr("Downloads and runs temporary GitHub CLI (~15 MB) to verify the publisher. Relayhush closes for MSI setup. Review terms and confirm restart in Setup.","Для проверки издателя запустится временная GitHub CLI (~15 МБ). Relayhush закроется для установки MSI. Подтвердите условия и перезапуск в установщике."),p))
                 .child(btn("install-msi",tr("Update and restart","Обновить и перезапустить"),Some("download"),Intent::InstallUpdate,p,cx,Look::Primary));
            }
            if let Some(package) = v.package {
                list = list.child(fine(package, p));
            }
            if let Some(progress) = v.progress {
                list = list.child(fine(progress, p));
            }
            if let Some(receipt) = v.receipt {
                list = list.child(fine(receipt, p));
            }
            if let Some(next) = v.next_step {
                list = list.child(fine(next, p));
            }
            if v.download {
                list = list.child(btn(
                    "download",
                    tr("Download and check package", "Скачать и проверить пакет"),
                    Some("download"),
                    Intent::DownloadUpdate(DownloadChoice::Integrity),
                    p,
                    cx,
                    Look::Primary,
                ));
            }
            if v.manage {
                list = list
                    .child(btn(
                        "open-update",
                        tr("Open download folder", "Открыть папку загрузки"),
                        Some("download"),
                        Intent::OpenUpdate,
                        p,
                        cx,
                        Look::Primary,
                    ))
                    .child(btn(
                        "discard-update",
                        tr("Remove downloaded package", "Удалить скачанный пакет"),
                        None,
                        Intent::DiscardUpdate,
                        p,
                        cx,
                        Look::Plain,
                    ));
            }
            if v.cancel {
                list = list.child(btn(
                    "cancel-update",
                    tr("Cancel", "Отмена"),
                    None,
                    Intent::CancelUpdate,
                    p,
                    cx,
                    Look::Plain,
                ));
            }
            if v.check {
                list = list.child(btn(
                    "check",
                    tr("Check for updates", "Проверить обновления"),
                    None,
                    Intent::CheckUpdates,
                    p,
                    cx,
                    Look::Plain,
                ));
            }
            #[cfg(feature = "portable-provenance")]
            if v.publisher {
                list=list.child(heading("update-provenance",tr("Publisher verification","Проверка издателя"),16.).mt(px(8.)))
                    .child(fine(tr("This option downloads and runs a temporary, pinned GitHub CLI (about 15 MB). No sign-in or helper installation. It verifies the package and signed checksums, not a Windows signature.",
                        "Этот способ скачает и запустит временную закреплённую версию GitHub CLI (около 15 МБ). Вход и установка утилиты не нужны. Она проверит происхождение пакета и контрольных сумм, но не подпись Windows."),p))
                    .child(btn("download-with-publisher",tr("Verify with the GitHub helper","Проверить с утилитой GitHub"),None,
                        Intent::DownloadUpdate(DownloadChoice::PublisherWithHelperConsent),p,cx,Look::Plain));
            }
            #[cfg(feature = "portable-provenance")]
            if v.publisher_staged {
                list=list.child(heading("staged-provenance",tr("Verify the publisher","Проверьте издателя"),16.).mt(px(8.)))
                    .child(fine(tr("The package is not downloaded again. This check downloads and runs a temporary pinned GitHub CLI (about 15 MB). It checks GitHub provenance, not a Windows signature. If the check fails or you cancel, only this staged download is removed.",
                        "Пакет повторно не скачивается. Для проверки запустится временная официальная утилита GitHub (загрузка около 15 МБ). Это проверка происхождения сборки GitHub, не подпись Windows. При ошибке или отмене удалится только этот скачанный пакет."),p))
                    .child(btn("verify-staged-publisher",tr("Verify this downloaded file","Проверить этот файл"),None,Intent::VerifyStagedPublisher,p,cx,Look::Plain));
            }
            let automatic = self.session.update.startup_check();
            list = list.child(btn(
                "auto-updates",
                format!(
                    "{}: {}",
                    tr(
                        "On startup and every 4 hours",
                        "При запуске и каждые 4 часа"
                    ),
                    if automatic {
                        tr("On", "Вкл.")
                    } else {
                        tr("Off", "Выкл.")
                    }
                ),
                None,
                Intent::AutoUpdates,
                p,
                cx,
                Look::Plain,
            ));
        }
        div()
            .id("update-panel-scroll")
            .size_full()
            .min_h_0()
            .overflow_y_scroll()
            .p(px(20.))
            .child(list)
            .into_any_element()
    }
}
