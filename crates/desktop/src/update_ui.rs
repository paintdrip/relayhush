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

// GUI and I/O orchestration: terminal events occupy one bounded slot;
// download progress overwrites one snapshot rather than queuing packets.
#[cfg(all(feature = "managed", not(feature = "voice")))]
use crate::managed_ui::{self, ManagedHandle};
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

fn flavor() -> BuildFlavor {
    if cfg!(feature = "voice") {
        BuildFlavor::NativeVoice
    } else {
        #[cfg(all(feature = "managed", not(feature = "voice")))]
        {
            BuildFlavor::ManagedTextPreview
        }
        #[cfg(not(all(feature = "managed", not(feature = "voice"))))]
        {
            BuildFlavor::TextPreview
        }
    }
}
#[cfg(any(test, all(feature = "managed", not(feature = "voice"))))]
fn managed_feature_allowed(managed: bool, voice: bool, windows_x64: bool) -> bool {
    managed && !voice && windows_x64
}
fn supported() -> bool {
    cfg!(all(target_os = "windows", target_arch = "x86_64"))
}

#[derive(Copy, Clone)]
enum DisplayProgress {
    Checking,
    Downloading { received: u64, total: u64 },
    Validating,
    Complete,
}
impl From<Progress> for DisplayProgress {
    fn from(value: Progress) -> Self {
        match value {
            Progress::CheckingChecksums => Self::Checking,
            Progress::Downloading { received, total } => Self::Downloading { received, total },
            Progress::ValidatingArchive => Self::Validating,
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
struct PendingDownload(Option<VerifiedDownload>);
impl PendingDownload {
    fn take(mut self) -> VerifiedDownload {
        self.0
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
    Verified,
    Error,
    Cancelled,
    Discarding,
    Opening,
}
struct Job {
    ticket: Ticket,
    cancel: Arc<AtomicBool>,
    progress: Arc<Mutex<DisplayProgress>>,
    result: Receiver<Completion>,
}
type JobAction = dyn FnOnce(&AtomicBool, &mut dyn FnMut(Progress)) -> Completion + Send + 'static;
pub struct UpdateUi {
    ctx: egui::Context,
    gate: OperationGate,
    job: Option<Job>,
    status: Status,
    startup_check: bool,
    startup_done: bool,
    offer: Option<Arc<Offer>>,
    verified: Option<VerifiedDownload>,
    notice: String,
    #[cfg(all(feature = "managed", not(feature = "voice")))]
    managed: Option<ManagedHandle>,
}

impl UpdateUi {
    pub fn new(ctx: egui::Context) -> Self {
        Self {
            ctx,
            gate: OperationGate::default(),
            job: None,
            status: Status::Idle,
            startup_check: true,
            startup_done: false,
            offer: None,
            verified: None,
            notice: String::new(),
            #[cfg(all(feature = "managed", not(feature = "voice")))]
            managed: None,
        }
    }

    /// Call before the first tick when restoring non-secret preferences.
    pub fn set_startup_check(&mut self, enabled: bool) {
        self.startup_check = enabled;
    }
    pub fn startup_check(&self) -> bool {
        self.startup_check
    }
    #[cfg(all(feature = "managed", not(feature = "voice")))]
    pub fn set_managed(&mut self, handle: Option<ManagedHandle>) {
        self.managed = handle;
    }
    #[cfg(all(feature = "managed", not(feature = "voice")))]
    pub fn is_busy(&self) -> bool {
        self.gate.busy()
    }

    fn launch(&mut self, operation: Operation, status: Status, run: Box<JobAction>) {
        let Some(ticket) = self.gate.begin(operation) else {
            return;
        };
        let cancel = Arc::new(AtomicBool::new(false));
        let progress = Arc::new(Mutex::new(DisplayProgress::Checking));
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

    fn check(&mut self) {
        #[cfg(all(feature = "managed", not(feature = "voice")))]
        if !self
            .managed
            .as_ref()
            .is_some_and(|m| m.snapshot().may_discover())
        {
            return;
        }
        if !supported() || self.gate.busy() || self.verified.is_some() {
            return;
        }
        self.offer = None;
        self.launch(Operation::Check, Status::Checking, Box::new(check_job));
    }

    fn download(&mut self) {
        if cfg!(all(feature = "managed", not(feature = "voice"))) {
            return;
        }
        if !supported() || self.gate.busy() || self.verified.is_some() {
            return;
        }
        let Some(offer) = self.offer.clone() else {
            return;
        };
        self.launch(
            Operation::Download,
            Status::Downloading,
            Box::new(move |cancel, progress| {
                Completion::Downloaded(
                    download_verified(&offer, cancel, progress)
                        .map(|download| PendingDownload(Some(download)))
                        .map_err(|error| error.to_string()),
                )
            }),
        );
    }

    fn cancel(&mut self) {
        if self.gate.cancel()
            && let Some(job) = &self.job
        {
            job.cancel.store(true, Ordering::Release);
            self.ctx.request_repaint();
        }
    }

    fn discard(&mut self) {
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

    fn open_folder(&mut self) {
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

    pub fn tick(&mut self, ctx: &egui::Context) {
        if !self.startup_done {
            self.startup_done = true;
            if self.startup_check && supported() {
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
        #[cfg(all(feature = "managed", not(feature = "voice")))]
        if cfg!(all(feature = "managed", not(feature = "voice"))) {
            self.managed_panel(ui);
            return;
        }
        ui.heading(tr("Updates", "Обновления"));
        ui.label(format!(
            "{} · {} · {}",
            CURRENT_VERSION,
            tr("Alpha channel", "Канал альфа-версий"),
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
                "Automatic update checks and package downloads are available only for Windows x64. On other systems, build the matching source manually.",
                "Проверка обновлений и загрузка пакетов доступны только для Windows x64. В других системах соберите подходящую версию из исходного кода.",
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
                    egui::Button::new(tr("Check for updates", "Проверить обновления")),
                )
                .clicked()
            {
                self.check();
            }
            if self.offer.is_some()
                && ui
                    .add_enabled(
                        !self.gate.busy() && self.verified.is_none(),
                        egui::Button::new(tr("Download and verify", "Скачать и проверить")),
                    )
                    .clicked()
            {
                self.download();
            }
            if let Some(job) = &self.job
                && matches!(job.ticket.operation, Operation::Check | Operation::Download)
                && ui
                    .add_enabled(
                        !job.cancel.load(Ordering::Acquire),
                        egui::Button::new(tr("Cancel", "Отмена")),
                    )
                    .clicked()
            {
                self.cancel();
            }
        });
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
            ui.small(tr(
                "Only a newer package matching the current build may be downloaded.",
                "Загрузить можно только более новую версию, соответствующую текущей сборке.",
            ));
        }
        if self.verified.is_some() {
            if let Some(verified) = &self.verified {
                ui.label(format!(
                    "{} {}",
                    tr("Verified archive:", "Проверенный архив:"),
                    verified.version()
                ));
                ui.small(verified.archive_path().display().to_string());
                ui.small(if verified.signature_verified() {
                    tr("A publisher signature is present and verified; automatic installation is not supported in this build.", "Подпись издателя присутствует и проверена; автоматическая установка в этой сборке не поддерживается.")
                } else {
                    tr("SHA-256 and archive checks passed. This app has not verified a publisher signature or GitHub provenance. The checksum is not proof of authenticity.", "Проверки SHA-256 и архива пройдены. Приложение не проверяло подпись издателя или происхождение сборки GitHub. Контрольная сумма не подтверждает подлинность.")
                });
            }
            ui.small(tr(
                "Manual installation only: close the app and local Relayhush server. Back up the current installation, relayhush.sqlite (or the file set by RELAYHUSH_DB, plus any -wal/-shm files) and %APPDATA%\\Relayhush\\data\\app.ron if present. Extract into a new folder and retain the license/notices. To keep your local chat data, copy the backed-up database into that folder or set RELAYHUSH_DB to a separate restored copy before starting the server. If the upgrade fails, stop both apps, retain the new data separately, restore the backup and start the old version. Run the new version yourself only if you trust the release. Nothing is launched or replaced automatically.",
                "Только ручная установка: закройте приложение и локальный сервер Relayhush. Сохраните резервную копию текущей установки, relayhush.sqlite (или файла из RELAYHUSH_DB вместе с имеющимися -wal/-shm файлами) и %APPDATA%\\Relayhush\\data\\app.ron, если он существует. Распакуйте архив в новую папку, сохранив лицензии и уведомления. Для сохранения локальных чатов скопируйте туда резервную базу или укажите RELAYHUSH_DB на её отдельную восстановленную копию перед запуском сервера. При сбое закройте оба приложения, сохраните новые данные отдельно, восстановите резервную копию и запустите старую версию. Запускайте новую версию самостоятельно только если доверяете релизу. Автоматического запуска или замены файлов нет.",
            ));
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
                            tr("Remove downloaded archive", "Удалить скачанный архив")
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

    #[cfg(all(feature = "managed", not(feature = "voice")))]
    fn managed_panel(&mut self, ui: &mut egui::Ui) {
        ui.heading(tr("Updates", "Обновления"));
        ui.label(format!(
            "{} · {}",
            CURRENT_VERSION,
            tr("Managed text preview", "Управляемая текстовая версия")
        ));
        if !managed_feature_allowed(
            cfg!(feature = "managed"),
            cfg!(feature = "voice"),
            supported(),
        ) {
            ui.weak(tr(
                "Managed updates are available only in the Windows x64 desktop preview.",
                "Управляемые обновления доступны только в текстовой версии Windows x64.",
            ));
            return;
        }
        let Some(manager) = self.managed.clone() else {
            ui.weak(tr("Launch this managed preview through the stable Relayhush manager. This copy cannot apply updates; no manager is installed automatically.","Запускайте эту версию через стабильный менеджер Relayhush. Эта копия не может устанавливать обновления; менеджер автоматически не устанавливается."));
            return;
        };
        let state = manager.snapshot();
        ui.small(tr("Only official releases are checked using HTTPS. No account, token, call data or server database is sent.","Проверяются только официальные релизы по HTTPS. Данные аккаунта, токен, звонки и база сервера не отправляются."));
        ui.checkbox(
            &mut self.startup_check,
            tr("Check once on startup", "Проверять один раз при запуске"),
        );
        ui.horizontal_wrapped(|ui| {
            if ui
                .add_enabled(
                    state.may_discover() && !self.gate.busy(),
                    egui::Button::new(tr("Check for updates", "Проверить обновления")),
                )
                .clicked()
            {
                self.check();
            }
            if let Some(job) = &self.job
                && matches!(job.ticket.operation, Operation::Check)
                && ui
                    .add_enabled(
                        !job.cancel.load(Ordering::Acquire),
                        egui::Button::new(tr("Cancel check", "Отменить проверку")),
                    )
                    .clicked()
            {
                self.cancel();
            }
        });
        if !state.requested {
            self.status_ui(ui);
        }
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
            ui.small(tr("Installation requires a temporary official GitHub verification helper: about 15.4 MB download and 42.4 MB extracted, in addition to the desktop package. The manager verifies archive integrity and official provenance before applying. Desktop restarts; you will be signed out and must sign in again using your private session token. If needed, copy it privately before installing. The external server and its SQLite database are not modified or migrated.","Для установки нужен временный официальный помощник проверки GitHub: около 15,4 МБ загрузки и 42,4 МБ после распаковки, дополнительно к пакету клиента. Менеджер проверяет целостность архива и официальное происхождение до установки. Клиент перезапустится, сессия завершится; войдите снова с личным токеном. При необходимости заранее скопируйте его приватно. Внешний сервер и его база SQLite не изменяются и не мигрируют."));
            if ui
                .add_enabled(
                    state.may_install()
                        && !self.gate.busy()
                        && offer.flavor() == BuildFlavor::ManagedTextPreview,
                    egui::Button::new(tr(
                        "Install verified update",
                        "Установить проверенное обновление",
                    )),
                )
                .clicked()
            {
                let _ = manager.install(offer.version());
            }
        }
        if state.requested || state.error.is_some() {
            ui.separator();
            ui.label(tr("Stable manager", "Стабильный менеджер"));
            if let Some(status) = &state.status {
                ui.label(managed_ui::phase_text(status.phase));
                if status.total > 0 {
                    ui.add(
                        egui::ProgressBar::new(
                            (status.received as f64 / status.total as f64) as f32,
                        )
                        .show_percentage(),
                    );
                    ui.small(format!(
                        "{} / {} MiB",
                        status.received / 1_048_576,
                        status.total / 1_048_576
                    ));
                }
                if let Some(error) = status.error {
                    ui.colored_label(ui.visuals().error_fg_color, managed_ui::error_text(error));
                }
            } else {
                ui.weak(tr(
                    "Waiting for the manager status…",
                    "Ожидание статуса менеджера…",
                ));
            }
            if let Some(error) = state.error {
                ui.colored_label(ui.visuals().error_fg_color, managed_ui::error_text(error));
            }
            if state.cancel_requested {
                ui.weak(tr(
                    "Cancellation requested; waiting for the manager.",
                    "Запрошена отмена; ожидание менеджера.",
                ));
            }
            if ui
                .add_enabled(
                    state.may_cancel(),
                    egui::Button::new(tr("Cancel installation", "Отменить установку")),
                )
                .clicked()
            {
                let _ = manager.cancel();
            }
            if state.requested {
                ui.small(tr("One installation request per manager session. After a terminal error or cancellation, relaunch through the stable manager to retry.","Один запрос установки на сессию менеджера. После ошибки или отмены перезапустите клиент через менеджер для повторной попытки."));
            }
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
            ui.spinner();
            return;
        }
        match self.status {
            Status::Idle => {
                ui.weak(tr("No check yet.", "Проверка ещё не выполнялась."));
            }
            Status::Checking => {
                ui.horizontal(|ui| {
                    ui.spinner();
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
                        ui.spinner();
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
                        ui.spinner();
                        ui.label(tr(
                            "Validating downloaded archive…",
                            "Проверка скачанного архива…",
                        ));
                    }
                    DisplayProgress::Complete => {
                        ui.label(tr("Verification finished.", "Проверка завершена."));
                    }
                }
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
                ui.spinner();
                ui.label(tr(
                    "Removing staged download…",
                    "Удаление скачанного пакета…",
                ));
            }
            Status::Opening => {
                ui.spinner();
                ui.label(tr(
                    "Opening verified download directory…",
                    "Открытие папки проверенной загрузки…",
                ));
            }
        }
    }

    /// Passive notification. No duplicated network work or automatic actions.
    pub fn banner(&mut self, ui: &mut egui::Ui) {
        #[cfg(all(feature = "managed", not(feature = "voice")))]
        if let Some(manager) = &self.managed {
            let s = manager.snapshot();
            if s.requested {
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        s.status
                            .as_ref()
                            .map(|status| managed_ui::phase_text(status.phase))
                            .unwrap_or_else(|| {
                                tr("Waiting for the manager…", "Ожидание менеджера…")
                            }),
                    );
                    ui.weak(tr("see Updates", "см. Обновления"));
                });
                return;
            }
        }
        if !supported() {
            return;
        }
        if let Some(verified) = &self.verified {
            ui.horizontal_wrapped(|ui| {
                ui.label(format!(
                    "{} {} · {}",
                    tr("Update downloaded:", "Обновление загружено:"),
                    verified.version(),
                    tr(
                        "manual installation in Settings",
                        "ручная установка в настройках"
                    )
                ));
            });
        } else if self.status == Status::Available
            && let Some(offer) = &self.offer
        {
            ui.horizontal_wrapped(|ui| {
                ui.label(format!(
                    "{} {} · {}",
                    tr("Alpha update available:", "Доступно альфа-обновление:"),
                    offer.version(),
                    tr("see Settings", "смотрите настройки")
                ));
            });
        }
    }
}
impl Drop for UpdateUi {
    fn drop(&mut self) {
        self.cancel();
    }
}

fn check_job(cancel: &AtomicBool, _: &mut dyn FnMut(Progress)) -> Completion {
    Completion::Checked(
        check_for_update_cancellable(CURRENT_VERSION, flavor(), Channel::Alpha, cancel)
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
    fn managed_installation_is_not_available_for_portable_or_voice_or_other_os() {
        assert!(managed_feature_allowed(true, false, true));
        assert!(!managed_feature_allowed(false, false, true));
        assert!(!managed_feature_allowed(true, true, true));
        assert!(!managed_feature_allowed(true, false, false));
        if cfg!(feature = "voice") {
            assert_eq!(flavor(), BuildFlavor::NativeVoice);
        } else if cfg!(feature = "managed") {
            assert_eq!(flavor(), BuildFlavor::ManagedTextPreview);
        } else {
            assert_eq!(flavor(), BuildFlavor::TextPreview);
        }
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
        let ctx = egui::Context::default();
        let mut updater = UpdateUi::new(ctx.clone());
        assert!(!updater.gate.busy());
        updater.set_startup_check(false);
        updater.tick(&ctx);
        updater.set_startup_check(true);
        updater.tick(&ctx);
        assert!(updater.startup_check());
        assert!(!updater.gate.busy());
        assert_eq!(updater.status, Status::Idle);
    }

    #[test]
    fn cancellation_reaches_the_check_worker_token() {
        let mut updater = UpdateUi::new(egui::Context::default());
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
        let mut updater = UpdateUi::new(egui::Context::default());
        let ticket = updater.gate.begin(Operation::Check).unwrap();
        updater.gate.cancel();
        updater.complete(ticket, Completion::Checked(Ok(None)));
        assert_eq!(updater.status, Status::Cancelled);
        assert!(!updater.gate.busy());
        assert!(updater.offer.is_none());
    }

    #[test]
    fn delayed_response_does_not_override_active_status() {
        let mut updater = UpdateUi::new(egui::Context::default());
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
