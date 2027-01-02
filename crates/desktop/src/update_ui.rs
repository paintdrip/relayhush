use crate::icons::{self, Icon};
#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub(super) enum DownloadChoice {
    Integrity,
    /// Only after the user chooses the button that explicitly discloses executing a helper.
    #[cfg(feature = "portable-provenance")]
    PublisherWithHelperConsent,
}

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
enum Operation {
    Check,
    Download,
    Discard,
    OpenFolder,
}

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
struct Ticket {
    generation: u64,
    operation: Operation,
}

#[derive(Default)]
struct OperationGate {
    generation: u64,
    active: Option<(Ticket, bool)>,
}
impl OperationGate {
    fn begin(&mut self, operation: Operation) -> Option<Ticket> {
        if self.busy() {
            return None;
        }
        self.generation = self.generation.wrapping_add(1);
        let ticket = Ticket {
            generation: self.generation,
            operation,
        };
        self.active = Some((ticket, false));
        Some(ticket)
    }
    fn cancel(&mut self) -> bool {
        let Some((ticket, cancelled)) = self.active.as_mut() else {
            return false;
        };
        if !matches!(ticket.operation, Operation::Check | Operation::Download) {
            return false;
        }
        *cancelled = true;
        true
    }
    fn finish(&mut self, ticket: Ticket) -> Option<bool> {
        let (expected, cancelled) = self.active?;
        if expected != ticket {
            return None;
        }
        self.active = None;
        Some(cancelled)
    }
    fn busy(&self) -> bool {
        self.active.is_some()
    }
}

#[cfg(feature = "portable-provenance")]
#[path = "portable_publisher_ui.rs"]
mod portable_publisher_ui;

#[cfg(feature = "gpui-shell")]
#[path = "member_update_view.rs"]
mod member_view;

// GUI and I/O orchestration: terminal events occupy one bounded slot;
// download progress overwrites one snapshot rather than queuing packets.
use eframe::egui;
use relayhush_desktop::{localized_notice, tr};
use relayhush_updater::{
    BuildFlavor, Channel, Offer, Progress, VerifiedDownload, check_for_update_cancellable,
    download_verified,
};
use std::{
    path::PathBuf,
    sync::{
        Arc, Mutex,
        atomic::{AtomicBool, Ordering},
        mpsc::{self, Receiver, TryRecvError},
    },
    time::Duration,
};

const CURRENT_VERSION: &str = env!("CARGO_PKG_VERSION");

/// Signature status does not add execution capabilities: this version has no
/// signed installation transaction either, so even signed archives are manual.
fn verified_actions(_signature_verified: bool) -> [Operation; 2] {
    [Operation::OpenFolder, Operation::Discard]
}

pub(crate) fn flavor() -> Option<BuildFlavor> {
    #[cfg(feature = "stable-client")]
    {
        // Read once. This marker only chooses the appropriate *independently verified*
        // official artifact. It is not a signature, and its absence disables updates.
        static MARKER: std::sync::OnceLock<Option<BuildFlavor>> = std::sync::OnceLock::new();
        *MARKER.get_or_init(|| {
            use std::io::Read;
            let file = std::env::current_exe()
                .ok()?
                .parent()?
                .join("relayhush-installation.txt");
            let inspected = std::fs::symlink_metadata(&file).ok()?;
            if !inspected.is_file() || inspected.file_type().is_symlink() || inspected.len() > 64 {
                return None;
            }
            #[cfg(windows)]
            {
                use std::os::windows::fs::MetadataExt;
                if inspected.file_attributes() & 0x400 != 0 {
                    return None;
                }
            }
            let mut raw = Vec::new();
            std::fs::File::open(file)
                .ok()?
                .take(65)
                .read_to_end(&mut raw)
                .ok()?;
            BuildFlavor::from_installation_marker(&raw)
        })
    }
    #[cfg(not(feature = "stable-client"))]
    {
        // Historical text previews keep their own update channel; private development
        // voice binaries must not be silently offered an unrelated product.
        if cfg!(feature = "voice") {
            None
        } else {
            Some(BuildFlavor::TextPreview)
        }
    }
}
fn supported() -> bool {
    cfg!(all(target_os = "windows", target_arch = "x86_64")) && flavor().is_some()
}

#[derive(Copy, Clone)]
enum DisplayProgress {
    Checking,
    Downloading {
        received: u64,
        total: u64,
    },
    Validating,
    #[cfg(feature = "portable-provenance")]
    DownloadingPublisherHelper {
        received: u64,
        total: u64,
    },
    #[cfg(feature = "portable-provenance")]
    CheckingPublisher,
    Complete,
}
impl From<Progress> for DisplayProgress {
    fn from(value: Progress) -> Self {
        match value {
            Progress::CheckingChecksums => Self::Checking,
            Progress::Downloading { received, total } => Self::Downloading { received, total },
            Progress::ValidatingArchive => Self::Validating,
            #[cfg(feature = "portable-provenance")]
            Progress::DownloadingPublisherHelper { received, total } => {
                Self::DownloadingPublisherHelper { received, total }
            }
            #[cfg(feature = "portable-provenance")]
            Progress::CheckingPublisher => Self::CheckingPublisher,
            Progress::Complete => Self::Complete,
        }
    }
}

enum Completion {
    Checked(Result<Option<Arc<Offer>>, String>),
    Downloaded(Result<PendingDownload, String>),
    Discarded(Result<(), String>),
    Opened(Result<(), String>),
    Panicked,
}
/// Schedule best-effort cleanup of unadopted downloads (including closure
/// while the worker publishes a result). Adopted verified archives are retained
/// for manual installation. A forced process exit can leave an isolated temp file.
struct PendingDownload(Option<Box<VerifiedDownload>>);
impl PendingDownload {
    // Keep only the unique owner in the bounded worker result. A verified Windows
    // file carries a receipt and held handles; do not clone it or enlarge every event.
    fn new(download: VerifiedDownload) -> Self {
        Self(Some(Box::new(download)))
    }

    fn take(mut self) -> VerifiedDownload {
        *self
            .0
            .take()
            .expect("pending download is owned exactly once")
    }
}
impl Drop for PendingDownload {
    fn drop(&mut self) {
        if let Some(download) = self.0.take() {
            // Drop may happen on the UI thread; never remove files there.
            let _ = std::thread::Builder::new()
                .name("updater-abandoned".into())
                .spawn(move || {
                    let _ = download.discard();
                });
        }
    }
}

#[derive(Copy, Clone, Debug, Eq, PartialEq)]
enum Status {
    Idle,
    Checking,
    UpToDate,
    Available,
    Downloading,
    #[cfg(all(feature = "gpui-shell", feature = "portable-provenance"))]
    VerifyingStaged,
    Verified,
    Error,
    Cancelled,
    Discarding,
    Opening,
}
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum CornerPhase {
    Offer,
    Progress,
    #[cfg(all(feature = "gpui-shell", feature = "portable-provenance"))]
    Verifying,
    Ready,
    Retry,
}

// The release parser already checks version, platform, channel, flavor, URL and asset digest.
// Never turn "could not contact GitHub" or an incompatible release into a notification.
fn corner_state<'a>(
    supported: bool,
    status: Status,
    offer: Option<&'a str>,
    staged: Option<&'a str>,
) -> Option<(CornerPhase, &'a str)> {
    if !supported || status == Status::Discarding {
        return None;
    }
    if let Some(v) = staged {
        return Some((CornerPhase::Ready, v));
    }
    let v = offer?;
    match status {
        Status::Available => Some((CornerPhase::Offer, v)),
        Status::Downloading => Some((CornerPhase::Progress, v)),
        #[cfg(all(feature = "gpui-shell", feature = "portable-provenance"))]
        Status::VerifyingStaged => Some((CornerPhase::Verifying, v)),
        Status::Cancelled | Status::Error => Some((CornerPhase::Retry, v)),
        _ => None,
    }
}

struct Job {
    ticket: Ticket,
    cancel: Arc<AtomicBool>,
    progress: Arc<Mutex<DisplayProgress>>,
    result: Receiver<Completion>,
}
type JobAction = dyn FnOnce(&AtomicBool, &mut dyn FnMut(Progress)) -> Completion + Send + 'static;
pub struct UpdateUi {
    ctx: crate::service_ui::ServiceUi,
    gate: OperationGate,
    job: Option<Job>,
    status: Status,
    startup_check: bool,
    #[cfg(all(windows, target_arch = "x86_64", feature = "stable-client"))]
    install_requested: bool,
    next_check: Option<std::time::Instant>,
    offer: Option<Arc<Offer>>,
    verified: Option<VerifiedDownload>,
    notice: String,
}

impl UpdateUi {
    pub fn new(ctx: crate::service_ui::ServiceUi) -> Self {
        Self {
            ctx,
            gate: OperationGate::default(),
            job: None,
            status: Status::Idle,
            startup_check: true,
            #[cfg(all(windows, target_arch = "x86_64", feature = "stable-client"))]
            install_requested: false,
            next_check: None,
            offer: None,
            verified: None,
            notice: String::new(),
        }
    }

    /// Call before the first tick when restoring non-secret preferences.
    pub fn set_startup_check(&mut self, enabled: bool) {
        self.startup_check = enabled;
    }
    pub fn startup_check(&self) -> bool {
        self.startup_check
    }

    fn launch(&mut self, operation: Operation, status: Status, run: Box<JobAction>) {
        let Some(ticket) = self.gate.begin(operation) else {
            return;
        };
        let cancel = Arc::new(AtomicBool::new(false));
        let initial = match status {
            #[cfg(all(feature = "gpui-shell", feature = "portable-provenance"))]
            Status::VerifyingStaged => DisplayProgress::CheckingPublisher,
            _ => DisplayProgress::Checking,
        };
        let progress = Arc::new(Mutex::new(initial));
        let (send, result) = mpsc::sync_channel(1);
        let worker_cancel = cancel.clone();
        let worker_progress = progress.clone();
        let ctx = self.ctx.clone();
        self.status = status;
        self.notice.clear();
        let spawn = std::thread::Builder::new()
            .name("relayhush-updater".into())
            .spawn(move || {
                let mut progress = |value| {
                    if let Ok(mut snapshot) = worker_progress.lock() {
                        *snapshot = DisplayProgress::from(value);
                    }
                };
                let done = run(&worker_cancel, &mut progress);
                // send() cannot block: this job sends exactly one completion.
                // If abandoned, the result guard schedules staging cleanup.
                let _ = send.send(done);
                ctx.request_repaint();
            });
        if let Err(error) = spawn {
            self.gate.finish(ticket);
            self.fail(error.to_string());
            return;
        }
        self.job = Some(Job {
            ticket,
            cancel,
            progress,
            result,
        });
        self.ctx.request_repaint();
    }

    fn compatible_offer(&self) -> Option<&Offer> {
        self.offer
            .as_deref()
            .filter(|o| Some(o.flavor()) == flavor())
    }

    /// The corner only navigates. Parsing, flavour selection and staging stay in the updater.
    pub(super) fn corner_label(&self) -> Option<String> {
        let (phase, version) = corner_state(
            supported(),
            self.status,
            self.compatible_offer().map(Offer::version),
            self.verified.as_ref().map(VerifiedDownload::version),
        )?;
        let label = match phase {
            CornerPhase::Offer => tr("Update", "Обновление"),
            CornerPhase::Progress => tr("Downloading", "Загрузка"),
            #[cfg(all(feature = "gpui-shell", feature = "portable-provenance"))]
            CornerPhase::Verifying => tr("Verifying", "Проверка"),
            CornerPhase::Ready => tr("Downloaded", "Загружено"),
            CornerPhase::Retry => tr("Retry update", "Повторить"),
        };
        Some(format!("{label} {version}"))
    }
    #[cfg(all(windows, target_arch = "x86_64", feature = "stable-client"))]
    pub(super) fn can_install(&self) -> bool {
        flavor() == Some(BuildFlavor::StableInstaller)
            && !self.gate.busy()
            && ((self.status == Status::Available
                && portable_publisher_ui::available(self.compatible_offer()))
                || (self.status == Status::Verified
                    && self
                        .verified
                        .as_ref()
                        .is_some_and(VerifiedDownload::signature_verified)))
    }
    #[cfg(all(windows, target_arch = "x86_64", feature = "stable-client"))]
    pub(super) fn request_install(&mut self) {
        if !self.can_install() {
            return;
        }
        if self.status == Status::Available {
            self.download(DownloadChoice::PublisherWithHelperConsent);
            self.install_requested = self.status == Status::Downloading;
        } else if self
            .verified
            .as_ref()
            .is_some_and(VerifiedDownload::signature_verified)
        {
            self.install_requested = true;
        }
    }

    #[cfg(all(windows, target_arch = "x86_64", feature = "stable-client"))]
    pub(super) fn install_if_ready(&mut self, idle: bool) -> bool {
        if !self.install_requested || self.gate.busy() {
            return false;
        }
        self.install_requested = false;
        if self.status != Status::Verified {
            return false;
        }
        if !idle {
            self.notice = tr(
                "Finish your call and send or clear drafts before installing.",
                "Завершите звонок и отправьте или уберите черновик перед установкой.",
            )
            .into();
            return false;
        }
        let started = (|| {
            let package = self.verified.as_ref()?;
            let path = package.archive_path();
            if flavor() != Some(BuildFlavor::StableInstaller)
                || !verified_folder_is_available(package.directory(), path)
                || path.file_name()?.to_str()? != package.package_name()
                || path.extension()? != "msi"
            {
                return None;
            }
            let system = relayhush_platform::system_explorer_path()
                .ok()?
                .parent()?
                .join("System32");
            // Transfer a duplicate of the deny-write/delete handle as standard input.
            // Full Windows Installer UI retains its terms prompt and optional relaunch.
            std::process::Command::new(system.join("msiexec.exe"))
                .current_dir(system)
                .arg("/i")
                .arg(path)
                .args(["/norestart", "MEMBER_LAUNCH=1"])
                .stdin(package.installer_lock()?)
                .spawn()
                .ok()
        })();
        if started.is_none() {
            self.notice = tr(
                "Windows Installer could not start.",
                "Не удалось запустить установщик Windows.",
            )
            .into();
        }
        started.is_some()
    }
    pub(super) fn check(&mut self) {
        if !supported() || self.gate.busy() || self.verified.is_some() {
            return;
        }
        self.offer = None;
        self.launch(Operation::Check, Status::Checking, Box::new(check_job));
    }

    pub(super) fn download(&mut self, choice: DownloadChoice) {
        if !supported() || self.gate.busy() || self.verified.is_some() {
            return;
        }
        let Some(offer) = self
            .offer
            .as_ref()
            .filter(|o| Some(o.flavor()) == flavor())
            .cloned()
        else {
            return;
        };
        #[cfg(feature = "portable-provenance")]
        if choice == DownloadChoice::PublisherWithHelperConsent
            && !portable_publisher_ui::available(Some(&offer))
        {
            return;
        }
        self.launch(
            Operation::Download,
            Status::Downloading,
            Box::new(move |cancel, progress| {
                let downloaded = match choice {
                    DownloadChoice::Integrity => download_verified(&offer, cancel, progress),
                    #[cfg(feature = "portable-provenance")]
                    DownloadChoice::PublisherWithHelperConsent => {
                        relayhush_updater::download_publisher_verified(&offer, cancel, progress)
                    }
                };
                Completion::Downloaded(
                    downloaded
                        .map(PendingDownload::new)
                        .map_err(|error| error.to_string()),
                )
            }),
        );
    }

    /// Distinct member action, only after the temporary-helper disclosure. Reuses
    /// the intact receipt. A generic download, startup check or folder never calls it.
    #[cfg(all(feature = "gpui-shell", feature = "portable-provenance"))]
    pub(super) fn verify_staged_with_helper_consent(&mut self) {
        if !supported() || self.gate.busy() {
            return;
        }
        let Some(offer) = self
            .offer
            .as_ref()
            .filter(|o| Some(o.flavor()) == flavor())
            .cloned()
        else {
            return;
        };
        if !portable_publisher_ui::available(Some(&offer))
            || !self
                .verified
                .as_ref()
                .is_some_and(|held| held.can_verify_publisher_for(&offer))
        {
            return;
        }
        let Some(held) = self.verified.take() else {
            return;
        };
        let pending = PendingDownload::new(held);
        self.launch(
            Operation::Download,
            Status::VerifyingStaged,
            Box::new(move |cancel, progress| {
                let checked = relayhush_updater::verify_staged_publisher(
                    &offer,
                    pending.take(),
                    cancel,
                    progress,
                );
                Completion::Downloaded(checked.map(PendingDownload::new).map_err(|e| e.to_string()))
            }),
        );
    }

    pub(super) fn cancel(&mut self) {
        #[cfg(all(windows, target_arch = "x86_64", feature = "stable-client"))]
        {
            self.install_requested = false;
        }
        if self.gate.cancel()
            && let Some(job) = &self.job
        {
            job.cancel.store(true, Ordering::Release);
            self.ctx.request_repaint();
        }
    }

    pub(super) fn discard(&mut self) {
        if self.gate.busy() {
            return;
        }
        if let Some(verified) = self.verified.take() {
            self.discard_worker(verified);
        }
    }

    fn discard_worker(&mut self, verified: VerifiedDownload) {
        self.launch(
            Operation::Discard,
            Status::Discarding,
            Box::new(move |_, _| {
                Completion::Discarded(verified.discard().map_err(|error| error.to_string()))
            }),
        );
    }

    pub(super) fn open_folder(&mut self) {
        if !supported() || self.gate.busy() {
            return;
        }
        // Only a directory delivered by core's verified result is eligible.
        // Never open the downloaded archive or a URL supplied by release text.
        if let Some(verified) = &self.verified {
            let directory = verified.directory().to_path_buf();
            let archive = verified.archive_path().to_path_buf();
            self.launch(
                Operation::OpenFolder,
                Status::Opening,
                Box::new(move |_, _| Completion::Opened(open_verified_folder(directory, archive))),
            );
        }
    }

    fn fail(&mut self, message: String) {
        self.status = Status::Error;
        self.notice = sanitize_error(&message);
    }

    pub fn tick(&mut self, ctx: &crate::service_ui::ServiceUi) {
        let now = std::time::Instant::now();
        if self.next_check.is_none_or(|due| now >= due) {
            self.next_check = Some(now + std::time::Duration::from_secs(4 * 3600));
            if self.startup_check && supported() && self.offer.is_none() {
                self.check();
            }
        }
        let received = self
            .job
            .as_ref()
            .and_then(|job| match job.result.try_recv() {
                Ok(event) => Some((job.ticket, event)),
                Err(TryRecvError::Disconnected) => Some((job.ticket, Completion::Panicked)),
                Err(TryRecvError::Empty) => None,
            });
        if let Some((ticket, event)) = received {
            self.job = None;
            self.complete(ticket, event);
            ctx.request_repaint();
        }
        if self.gate.busy() {
            ctx.request_repaint_after(Duration::from_millis(100));
        }
    }

    fn complete(&mut self, ticket: Ticket, event: Completion) {
        let Some(cancelled) = self.gate.finish(ticket) else {
            // Obsolete event is not allowed to publish an offer or a path.
            return;
        };
        if cancelled {
            // Cancellation has priority over a simultaneously successful job.
            // Any fully verified staging artifact is removed by a new worker,
            // never on the UI thread. The user must check/download again.
            if let Completion::Downloaded(Ok(download)) = event {
                self.discard_worker(download.take());
            } else {
                self.status = Status::Cancelled;
            }
            return;
        }
        match (ticket.operation, event) {
            (Operation::Check, Completion::Checked(Ok(Some(offer)))) => {
                self.status = Status::Available;
                self.offer = Some(offer);
            }
            (Operation::Check, Completion::Checked(Ok(None))) => {
                self.status = Status::UpToDate;
            }
            (Operation::Download, Completion::Downloaded(Ok(verified))) => {
                self.status = Status::Verified;
                self.verified = Some(verified.take());
            }
            (Operation::Discard, Completion::Discarded(Ok(()))) => {
                self.status = Status::Cancelled;
            }
            (Operation::OpenFolder, Completion::Opened(Ok(()))) => {
                self.status = Status::Verified;
            }
            (
                _,
                Completion::Checked(Err(error))
                | Completion::Downloaded(Err(error))
                | Completion::Discarded(Err(error))
                | Completion::Opened(Err(error)),
            ) => self.fail(error),
            (_, Completion::Panicked) => self.fail(
                tr(
                    "Background operation ended unexpectedly.",
                    "Фоновая операция неожиданно завершилась.",
                )
                .into(),
            ),
            _ => self.fail(
                tr(
                    "Unexpected update response.",
                    "Неожиданный ответ обновления.",
                )
                .into(),
            ),
        }
    }

    pub fn ui(&mut self, ui: &mut egui::Ui) {
        ui.heading(tr("Updates", "Обновления"));
        ui.label(format!(
            "{} · {} · {}",
            CURRENT_VERSION,
            match flavor().map(BuildFlavor::channel) {
                Some(Channel::Stable) => tr("Stable channel", "Стабильный канал"),
                Some(Channel::Alpha) => tr("Alpha channel", "Канал альфа-версий"),
                None => tr("Development build", "Разработческая сборка"),
            },
            if cfg!(feature = "voice") {
                tr("Native voice build", "Сборка с голосом")
            } else {
                tr("Text-only preview", "Текстовая версия")
            }
        ));
        ui.small(tr(
            "Official GitHub releases only. A check sends a normal HTTPS request to GitHub; no Relayhush identity, token or call data. Downloads start only on request.",
            "Только официальные релизы GitHub. Проверка отправляет обычный HTTPS-запрос в GitHub; без данных профиля Relayhush, токенов или звонков. Загрузка только по вашему запросу.",
        ));
        if !supported() {
            ui.weak(tr(
                "No automatic updates for this build. Packaged Windows x64 clients use only their own update channel.",
                "Для этой сборки нет автоматического канала обновлений. Готовые Windows x64 клиенты получают только пакеты своего типа.",
            ));
            return;
        }
        ui.checkbox(
            &mut self.startup_check,
            tr("Check once on startup", "Проверять один раз при запуске"),
        );
        ui.horizontal_wrapped(|ui| {
            if ui
                .add_enabled(
                    !self.gate.busy() && self.verified.is_none(),
                    icons::button(
                        ui,
                        Icon::Refresh,
                        tr("Check for updates", "Проверить обновления"),
                    ),
                )
                .clicked()
            {
                self.check();
            }
            if self.offer.is_some()
                && ui
                    .add_enabled(
                        !self.gate.busy() && self.verified.is_none(),
                        icons::button(
                            ui,
                            Icon::Download,
                            tr("Download and verify", "Скачать и проверить"),
                        ),
                    )
                    .clicked()
            {
                self.download(DownloadChoice::Integrity);
            }
            if let Some(job) = &self.job
                && matches!(job.ticket.operation, Operation::Check | Operation::Download)
                && ui
                    .add_enabled(
                        !job.cancel.load(Ordering::Acquire),
                        icons::button(ui, Icon::Close, tr("Cancel", "Отмена")),
                    )
                    .clicked()
            {
                self.cancel();
            }
        });
        #[cfg(feature = "portable-provenance")]
        if portable_publisher_ui::consent_button(
            ui,
            self.offer.as_deref(),
            !self.gate.busy() && self.verified.is_none(),
        ) {
            self.download(DownloadChoice::PublisherWithHelperConsent);
        }
        self.status_ui(ui);
        if let Some(offer) = &self.offer {
            ui.label(format!(
                "{} {}",
                tr("Available version:", "Доступная версия:"),
                offer.version()
            ));
            ui.small(format!(
                "{} · {:.1} MiB",
                offer.asset_name(),
                offer.size_bytes() as f64 / 1_048_576.0
            ));
            // The updater constructs and validates this exact GitHub repository + version URL.
            ui.hyperlink_to(
                tr(
                    "Official release and build evidence",
                    "Официальный релиз и сведения о сборке",
                ),
                offer.release_url(),
            );
            ui.small(tr(
                "Only a newer package matching the current build may be downloaded.",
                "Загрузить можно только более новую версию, соответствующую текущей сборке.",
            ));
        }
        if self.verified.is_some() {
            if let Some(verified) = &self.verified {
                ui.label(format!(
                    "{} {}",
                    tr("Verified package:", "Проверенный пакет:"),
                    verified.version()
                ));
                ui.small(verified.archive_path().display().to_string());
                ui.small(if verified.signature_verified() {
                    tr("GitHub publisher provenance was independently verified for this held package and its signed checksums. This is not Authenticode. Installation is manual only.", "Происхождение пакета GitHub и подписанные контрольные суммы проверены независимо. Это не Authenticode. Установка только вручную.")
                } else {
                    tr("SHA-256 and package checks passed. This app has not verified a publisher signature or GitHub provenance. The checksum is not proof of authenticity.", "Проверки SHA-256 и пакета пройдены. Приложение не проверяло подпись издателя или происхождение сборки GitHub. Контрольная сумма не подтверждает подлинность.")
                });
                if let Some(commit) = verified.publisher_commit() {
                    ui.monospace(format!("GitHub commit: {commit}"));
                }
            }
            if let Some(BuildFlavor::StableInstaller | BuildFlavor::StablePortable) = flavor() {
                ui.small(match flavor(){
                   Some(BuildFlavor::StableInstaller)=>tr("Open the download folder, close Relayhush, then open the checked Windows installer. It updates this account only. The client never disables system policy or forces a restart.","Откройте папку загрузки, закройте Relayhush и откройте проверенный установщик Windows. Он обновляет приложение только для этой учётной записи, не отключая системные ограничения и не перезагружая компьютер принудительно."),
                   _=>tr("Close Relayhush and extract the complete ZIP into a new folder. Your profile is stored separately. Keep the previous folder until you have opened the new client.","Закройте Relayhush и распакуйте весь ZIP в новую папку. Настройки хранятся отдельно. Оставьте прежнюю папку до первого успешного запуска.")
                });
            } else {
                ui.small(tr(
                "Manual installation only: close the app and local Relayhush server. Back up the current installation, relayhush.sqlite (or the file set by RELAYHUSH_DB, plus any -wal/-shm files) and %APPDATA%\\Relayhush\\data\\app.ron if present. Extract into a new folder and retain the license/notices. To keep your local chat data, copy the backed-up database into that folder or set RELAYHUSH_DB to a separate restored copy before starting the server. If the upgrade fails, stop both apps, retain the new data separately, restore the backup and start the old version. Run the new version yourself only if you trust the release. Nothing is launched or replaced automatically.",
                "Только ручная установка: закройте приложение и локальный сервер Relayhush. Сохраните резервную копию текущей установки, relayhush.sqlite (или файла из RELAYHUSH_DB вместе с имеющимися -wal/-shm файлами) и %APPDATA%\\Relayhush\\data\\app.ron, если он существует. Распакуйте архив в новую папку, сохранив лицензии и уведомления. Для сохранения локальных чатов скопируйте туда резервную базу или укажите RELAYHUSH_DB на её отдельную восстановленную копию перед запуском сервера. При сбое закройте оба приложения, сохраните новые данные отдельно, восстановите резервную копию и запустите старую версию. Запускайте новую версию самостоятельно только если доверяете релизу. Автоматического запуска или замены файлов нет.",
            ));
            }
            let actions = verified_actions(
                self.verified
                    .as_ref()
                    .is_some_and(|v| v.signature_verified()),
            );
            ui.horizontal_wrapped(|ui| {
                for action in actions {
                    let label = match action {
                        Operation::OpenFolder => {
                            tr("Open download folder", "Открыть папку загрузки")
                        }
                        Operation::Discard => {
                            tr("Remove downloaded package", "Удалить скачанный пакет")
                        }
                        _ => continue,
                    };
                    if ui
                        .add_enabled(!self.gate.busy(), egui::Button::new(label))
                        .clicked()
                    {
                        match action {
                            Operation::OpenFolder => self.open_folder(),
                            Operation::Discard => self.discard(),
                            _ => {}
                        }
                    }
                }
            });
        }
    }

    fn status_ui(&self, ui: &mut egui::Ui) {
        if self
            .job
            .as_ref()
            .is_some_and(|job| job.cancel.load(Ordering::Acquire))
        {
            ui.label(tr(
                "Cancellation requested. Waiting for the ongoing operation to finish safely.",
                "Запрошена отмена. Ожидается безопасное завершение текущей операции.",
            ));
            crate::motion::spinner(ui);
            return;
        }
        match self.status {
            Status::Idle => {
                ui.weak(tr("No check yet.", "Проверка ещё не выполнялась."));
            }
            Status::Checking => {
                ui.horizontal(|ui| {
                    crate::motion::spinner(ui);
                    ui.label(tr(
                        "Checking official alpha releases…",
                        "Проверка официальных альфа-релизов…",
                    ));
                });
            }
            Status::UpToDate => {
                ui.label(if cfg!(feature="voice") {
                    tr("No newer matching native voice package. The text preview cannot replace a voice build.","Нет более нового подходящего пакета с голосом. Текстовая версия не может заменить голосовую сборку.")
                } else {
                    tr("No newer matching text preview found.","Более новая подходящая текстовая версия не найдена.")
                });
            }
            Status::Available => {
                ui.label(tr(
                    "A matching alpha update is available.",
                    "Доступно подходящее альфа-обновление.",
                ));
            }
            Status::Downloading => {
                let progress = self
                    .job
                    .as_ref()
                    .and_then(|job| job.progress.lock().ok().map(|value| *value))
                    .unwrap_or(DisplayProgress::Checking);
                match progress {
                    DisplayProgress::Checking => {
                        crate::motion::spinner(ui);
                        ui.label(tr(
                            "Checking release checksums…",
                            "Проверка контрольных сумм релиза…",
                        ));
                    }
                    DisplayProgress::Downloading { received, total } => {
                        let fraction = if total > 0 {
                            (received as f64 / total as f64).clamp(0.0, 1.0) as f32
                        } else {
                            0.0
                        };
                        ui.add(egui::ProgressBar::new(fraction).show_percentage());
                        ui.small(format!(
                            "{} / {} MiB",
                            received / 1_048_576,
                            total / 1_048_576
                        ));
                    }
                    DisplayProgress::Validating => {
                        crate::motion::spinner(ui);
                        ui.label(tr(
                            "Validating downloaded archive…",
                            "Проверка скачанного архива…",
                        ));
                    }
                    #[cfg(feature = "portable-provenance")]
                    DisplayProgress::DownloadingPublisherHelper { received, total } => {
                        let fraction = if total > 0 {
                            (received as f64 / total as f64).clamp(0.0, 1.0) as f32
                        } else {
                            0.0
                        };
                        ui.label(tr(
                            "Downloading temporary pinned GitHub verifier…",
                            "Загрузка временного закреплённого проверяющего GitHub…",
                        ));
                        ui.add(egui::ProgressBar::new(fraction).show_percentage());
                        ui.small(format!(
                            "{} / {} MiB",
                            received / 1_048_576,
                            total / 1_048_576
                        ));
                    }
                    #[cfg(feature = "portable-provenance")]
                    DisplayProgress::CheckingPublisher => {
                        ui.spinner();
                        ui.label(tr(
                            "Authenticating GitHub publisher and signed checksums…",
                            "Проверка издателя GitHub и подписанных контрольных сумм…",
                        ));
                    }
                    DisplayProgress::Complete => {
                        ui.label(tr("Verification finished.", "Проверка завершена."));
                    }
                }
            }
            #[cfg(all(feature = "gpui-shell", feature = "portable-provenance"))]
            Status::VerifyingStaged => {
                ui.label(tr(
                    "Checking the downloaded file’s publisher…",
                    "Проверяем издателя скачанного файла…",
                ));
            }
            Status::Verified => {
                ui.label(tr(
                    "Download ready for manual installation.",
                    "Загрузка готова к ручной установке.",
                ));
            }
            Status::Error => {
                ui.label(
                    egui::RichText::new(tr(
                        "Update operation failed.",
                        "Операция обновления не удалась.",
                    ))
                    .color(ui.visuals().error_fg_color),
                );
                ui.small(localized_notice(&self.notice));
                if self.verified.is_none() {
                    ui.small(tr(
                        "Check again or retry the download.",
                        "Проверьте обновления снова или повторите загрузку.",
                    ));
                }
            }
            Status::Cancelled => {
                ui.weak(tr(
                    "Cancelled; nothing installed.",
                    "Отменено; ничего не установлено.",
                ));
            }
            Status::Discarding => {
                crate::motion::spinner(ui);
                ui.label(tr(
                    "Removing staged download…",
                    "Удаление скачанного пакета…",
                ));
            }
            Status::Opening => {
                crate::motion::spinner(ui);
                ui.label(tr(
                    "Opening verified download directory…",
                    "Открытие папки проверенной загрузки…",
                ));
            }
        }
    }

    /// One keyboard-accessible header action; clicking it only opens the existing panel.
    /// No new worker, download, external URL or installation is started from the corner.
    pub fn corner(&self, ui: &mut egui::Ui) -> Option<bool> {
        let text = self.corner_label()?;
        let p = crate::theme::Palette::get(ui);
        Some(
            ui.add(icons::primary(ui, Icon::Download, &text, p))
                .on_hover_text(tr(
                    "Open update details. Nothing is installed automatically.",
                    "Открыть обновление. Ничего не установится автоматически.",
                ))
                .clicked(),
        )
    }
}
impl Drop for UpdateUi {
    fn drop(&mut self) {
        self.cancel();
    }
}

fn check_job(cancel: &AtomicBool, _: &mut dyn FnMut(Progress)) -> Completion {
    // A cancelled operation must not touch the installed-flavor marker or network,
    // even when this build has no eligible update channel.
    if cancel.load(Ordering::Acquire) {
        return Completion::Checked(Err(relayhush_updater::UpdateError::Cancelled.to_string()));
    }
    let Some(flavor) = flavor() else {
        return Completion::Checked(Ok(None));
    };
    Completion::Checked(
        check_for_update_cancellable(CURRENT_VERSION, flavor, flavor.channel(), cancel)
            .map(|offer| offer.map(Arc::new))
            .map_err(|error| error.to_string()),
    )
}

fn sanitize_error(message: &str) -> String {
    message
        .chars()
        .filter(|c| !c.is_control())
        .take(500)
        .collect()
}

#[cfg(target_os = "windows")]
fn verified_folder_is_available(directory: &std::path::Path, archive: &std::path::Path) -> bool {
    use std::{
        os::windows::fs::MetadataExt,
        path::{Component, Prefix},
    };
    // Only normal absolute local-volume paths from the verified staging
    // result. Reject UNC, device paths, parent traversal and network shares.
    let local_drive = directory.is_absolute()
        && matches!(directory.components().next(), Some(Component::Prefix(prefix)) if matches!(prefix.kind(),Prefix::Disk(_)))
        && directory
            .components()
            .all(|part| !matches!(part, Component::ParentDir));
    const REPARSE: u32 = 0x400; // FILE_ATTRIBUTE_REPARSE_POINT
    local_drive
        && archive.parent() == Some(directory)
        && directory.ancestors().all(|path| {
            std::fs::symlink_metadata(path).is_ok_and(|metadata| {
                metadata.is_dir() && metadata.file_attributes() & REPARSE == 0
            })
        })
        && std::fs::symlink_metadata(archive)
            .is_ok_and(|metadata| metadata.is_file() && metadata.file_attributes() & REPARSE == 0)
}

fn open_verified_folder(directory: PathBuf, archive: PathBuf) -> Result<(), String> {
    #[cfg(target_os = "windows")]
    {
        if !verified_folder_is_available(&directory, &archive) {
            return Err(tr(
                "Verified folder or archive is unavailable.",
                "Проверенная папка или архив недоступны.",
            )
            .into());
        }
        // The Windows system Explorer is invoked directly, with a single
        // directory argument. No environment-derived executable, shell,
        // command interpreter or installer execution. Directory checks are
        // best effort: the OS shell consumes its path, not a held file handle.
        let explorer =
            relayhush_platform::system_explorer_path().map_err(|error| error.to_string())?;
        std::process::Command::new(explorer)
            .arg(directory)
            .spawn()
            .map(|_| ())
            .map_err(|error| error.to_string())
    }
    #[cfg(not(target_os = "windows"))]
    {
        let _ = (directory, archive);
        Err(tr("Unsupported platform.", "Платформа не поддерживается.").into())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn legacy_personal_to_stable_offer_is_manual_and_version_specific() {
        use CornerPhase as P;
        // The metadata test in relayhush-updater supplies 0.2.1 only to the
        // compatible stable flavors. Feed the resulting state into the same
        // private UI policy used by the header, without starting a worker.
        let version = Some("0.2.1");
        assert_eq!(corner_state(false, Status::Available, version, None), None);
        assert_eq!(
            corner_state(true, Status::Available, version, None),
            Some((P::Offer, "0.2.1"))
        );
        assert_eq!(corner_state(true, Status::UpToDate, None, None), None);
        for signed in [false, true] {
            assert_eq!(
                verified_actions(signed),
                [Operation::OpenFolder, Operation::Discard]
            );
        }
    }

    #[cfg(all(feature = "voice", not(feature = "stable-client")))]
    #[test]
    fn actual_personal_voice_build_never_receives_stable_updater() {
        assert_eq!(flavor(), None);
        assert!(!supported());
        assert_eq!(
            corner_state(supported(), Status::Available, Some("0.2.1"), None),
            None
        );
    }

    #[test]
    fn updater_completion_keeps_verified_file_ownership_out_of_the_worker_mailbox() {
        use std::mem::size_of;
        assert_eq!(size_of::<PendingDownload>(), size_of::<usize>());
        assert!(size_of::<Completion>() <= 6 * size_of::<usize>());
    }

    #[test]
    fn header_only_offers_relevant_compatible_updates_and_retains_recovery() {
        use CornerPhase as P;
        let name = "0.1.0-alpha.4";
        let v = Some(name);
        for status in [
            Status::Idle,
            Status::Checking,
            Status::UpToDate,
            Status::Error,
        ] {
            assert_eq!(corner_state(true, status, None, None), None);
        }
        assert_eq!(corner_state(false, Status::Available, v, None), None);
        assert_eq!(
            corner_state(true, Status::Available, v, None),
            Some((P::Offer, name))
        );
        assert_eq!(
            corner_state(true, Status::Downloading, v, None),
            Some((P::Progress, name))
        );
        assert_eq!(
            corner_state(true, Status::Error, v, None),
            Some((P::Retry, name))
        );
        assert_eq!(
            corner_state(true, Status::Cancelled, v, None),
            Some((P::Retry, name))
        );
        assert_eq!(
            corner_state(true, Status::Error, None, v),
            Some((P::Ready, name))
        );
        assert_eq!(corner_state(true, Status::Discarding, v, None), None);
    }

    #[test]
    fn rejects_duplicate_actions_until_worker_finishes() {
        let mut gate = OperationGate::default();
        let ticket = gate.begin(Operation::Check).expect("start check");
        assert!(gate.busy());
        assert_eq!(gate.begin(Operation::Check), None);
        assert_eq!(gate.begin(Operation::Download), None);
        assert_eq!(gate.finish(ticket), Some(false));
        assert!(!gate.busy());
    }

    #[test]
    fn cancellation_keeps_slot_until_worker_acknowledgment() {
        let mut gate = OperationGate::default();
        let ticket = gate.begin(Operation::Download).unwrap();
        assert!(gate.cancel());
        assert!(gate.busy());
        assert_eq!(gate.begin(Operation::Check), None);
        assert_eq!(gate.finish(ticket), Some(true));
        assert!(!gate.busy());
        assert!(!gate.cancel());
    }

    #[test]
    fn stale_completion_cannot_clear_replacement_job() {
        let mut gate = OperationGate::default();
        let first = gate.begin(Operation::Check).unwrap();
        gate.cancel();
        assert_eq!(gate.finish(first), Some(true));
        let next = gate.begin(Operation::Check).unwrap();
        assert_ne!(first, next);
        assert_eq!(gate.finish(first), None);
        assert!(gate.busy());
        assert_eq!(gate.finish(next), Some(false));
    }

    #[test]
    fn stale_or_wrong_kind_completion_cannot_clear_current_job() {
        let mut gate = OperationGate::default();
        let ticket = gate.begin(Operation::Discard).unwrap();
        let wrong = Ticket {
            operation: Operation::OpenFolder,
            ..ticket
        };
        assert_eq!(gate.finish(wrong), None);
        assert!(gate.busy());
        assert_eq!(gate.finish(ticket), Some(false));
    }

    #[cfg(target_os = "windows")]
    #[test]
    fn relative_or_missing_folder_is_rejected_without_opening_explorer() {
        use std::path::Path;
        assert!(!verified_folder_is_available(
            Path::new("relative"),
            Path::new("relative/archive.zip")
        ));
        let missing =
            std::env::temp_dir().join(format!("relayhush-absent-folder-{}", std::process::id()));
        if !missing.exists() {
            assert!(!verified_folder_is_available(
                &missing,
                &missing.join("archive.zip")
            ));
        }
    }

    #[cfg(target_os = "windows")]
    #[test]
    fn explorer_path_is_resolved_by_os_without_execution() {
        let path = relayhush_platform::system_explorer_path().unwrap();
        assert!(path.is_absolute());
        assert_eq!(path.file_name().unwrap(), "explorer.exe");
        assert!(path.is_file());
    }

    #[test]
    fn verified_unsigned_download_exposes_only_manual_file_management() {
        assert_eq!(
            verified_actions(false),
            [Operation::OpenFolder, Operation::Discard]
        );
        assert_eq!(
            verified_actions(true),
            [Operation::OpenFolder, Operation::Discard]
        );
    }

    #[test]
    fn constructor_never_starts_network_and_opt_out_consumes_startup_check() {
        let ctx = crate::service_ui::ServiceUi::from(&egui::Context::default());
        let mut updater = UpdateUi::new(ctx.clone());
        assert!(!updater.gate.busy());
        updater.set_startup_check(false);
        updater.tick(&ctx);
        assert!(
            updater
                .next_check
                .is_some_and(|due| due > std::time::Instant::now())
        );
        #[cfg(all(windows, target_arch = "x86_64", feature = "stable-client"))]
        {
            updater.request_install();
            assert!(!updater.install_requested);
            assert!(!updater.install_if_ready(true));
        }
        updater.set_startup_check(true);
        updater.tick(&ctx);
        assert!(updater.startup_check());
        assert!(!updater.gate.busy());
        assert_eq!(updater.status, Status::Idle);
    }

    #[test]
    fn cancellation_reaches_the_check_worker_token() {
        let mut updater =
            UpdateUi::new(crate::service_ui::ServiceUi::from(&egui::Context::default()));
        let (resume, wait) = mpsc::channel();
        updater.launch(
            Operation::Check,
            Status::Checking,
            Box::new(move |cancel, _| {
                wait.recv_timeout(Duration::from_secs(5)).unwrap();
                assert!(cancel.load(Ordering::Acquire));
                Completion::Checked(Ok(None))
            }),
        );
        updater.cancel();
        assert!(updater.gate.busy());
        resume.send(()).unwrap();
        let job = updater.job.take().unwrap();
        let event = job.result.recv_timeout(Duration::from_secs(5)).unwrap();
        updater.complete(job.ticket, event);
        assert_eq!(updater.status, Status::Cancelled);
        assert!(!updater.gate.busy());
    }

    #[cfg(all(target_os = "windows", target_arch = "x86_64"))]
    #[test]
    fn pre_cancelled_check_job_does_not_contact_github() {
        let cancel = AtomicBool::new(true);
        assert!(
            matches!(check_job(&cancel,&mut |_| {}),Completion::Checked(Err(error))
            if error==relayhush_updater::UpdateError::Cancelled.to_string())
        );
    }

    #[test]
    fn cancelled_check_response_cannot_publish_new_state() {
        let mut updater =
            UpdateUi::new(crate::service_ui::ServiceUi::from(&egui::Context::default()));
        let ticket = updater.gate.begin(Operation::Check).unwrap();
        updater.gate.cancel();
        updater.complete(ticket, Completion::Checked(Ok(None)));
        assert_eq!(updater.status, Status::Cancelled);
        assert!(!updater.gate.busy());
        assert!(updater.offer.is_none());
    }

    #[test]
    fn delayed_response_does_not_override_active_status() {
        let mut updater =
            UpdateUi::new(crate::service_ui::ServiceUi::from(&egui::Context::default()));
        let old = updater.gate.begin(Operation::Check).unwrap();
        updater.gate.finish(old);
        let current = updater.gate.begin(Operation::Check).unwrap();
        updater.status = Status::Checking;
        updater.complete(old, Completion::Checked(Ok(None)));
        assert_eq!(updater.status, Status::Checking);
        assert!(updater.gate.busy());
        updater.complete(current, Completion::Checked(Ok(None)));
        assert_eq!(updater.status, Status::UpToDate);
    }
}
