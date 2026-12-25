//! Manager-owned child lifetime and safe update transaction orchestration.
use relayhush_managed_protocol::ErrorCode;

type ResultCode<T> = Result<T, ErrorCode>;
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum SwapOutcome {
    Active,
    Retained(ErrorCode),
    Restored(ErrorCode),
    ExposureUncertain(ErrorCode),
    RecoveryRequired(ErrorCode),
}
trait Swap {
    fn stage(&mut self) -> ResultCode<()>;
    fn close_old(&mut self) -> ResultCode<()>;
    fn quiesced(&mut self) -> ResultCode<()>;
    fn launch_probe(&mut self) -> ResultCode<()>;
    fn await_ready(&mut self) -> ResultCode<()>;
    fn commit_unexposed(&mut self) -> ResultCode<()>;
    fn activation_intent(&mut self) -> ResultCode<()>;
    fn expose(&mut self) -> ResultCode<()>;
    fn finish_active(&mut self) -> ResultCode<()>;
    fn stop_probe(&mut self) -> ResultCode<()>;
    fn rollback_unexposed(&mut self, cause: ErrorCode) -> ResultCode<()>;
    fn restore_old_if_needed(&mut self) -> ResultCode<bool>;
}
fn undo_unexposed(swap: &mut impl Swap, cause: ErrorCode) -> SwapOutcome {
    // Never start old code while an unexposed candidate may still be running.
    if swap.stop_probe().is_err() || swap.rollback_unexposed(cause).is_err() {
        return SwapOutcome::RecoveryRequired(ErrorCode::Rollback);
    }
    match swap.restore_old_if_needed() {
        Ok(true) => SwapOutcome::Restored(cause),
        Ok(false) => SwapOutcome::Retained(cause),
        Err(_) => SwapOutcome::RecoveryRequired(ErrorCode::Rollback),
    }
}
fn perform_swap(swap: &mut impl Swap) -> SwapOutcome {
    if let Err(e) = swap.stage() {
        return SwapOutcome::Retained(e);
    }
    for step in [
        Swap::close_old,
        Swap::quiesced,
        Swap::launch_probe,
        Swap::await_ready,
        Swap::commit_unexposed,
    ] {
        if let Err(e) = step(swap) {
            return undo_unexposed(swap, e);
        }
    }
    // An intent write that reports failure may have committed; ask the store
    // to roll back only if it can prove the journal is still unexposed.
    if let Err(e) = swap.activation_intent() {
        return undo_unexposed(swap, e);
    }
    // After durable intent, never silently roll back to the old executable.
    if let Err(e) = swap.expose() {
        return SwapOutcome::ExposureUncertain(e);
    }
    if let Err(e) = swap.finish_active() {
        return SwapOutcome::ExposureUncertain(e);
    }
    SwapOutcome::Active
}

use crate::{ManagedStore, StoreError, ValidatedDesktop, VersionRef};
use relayhush_managed_protocol::{
    Phase, Ready, Request, SCHEMA, Signal, Status, new_nonce, read_json, valid_version, write_once,
    write_status,
};
use relayhush_updater::{
    BuildFlavor, Channel, Progress, ProvenanceProgress, PublisherVerified, UpdateError,
    VerifiedDownload, check_for_update, check_for_update_cancellable, download_verified,
    verify_managed_publisher,
};
use std::{
    ffi::OsString,
    fs::{self, File, Metadata, OpenOptions},
    io::ErrorKind,
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{
        Arc, Mutex,
        atomic::{AtomicBool, Ordering},
        mpsc::{self, TryRecvError},
    },
    thread,
    time::{Duration, Instant},
};

const POLL: Duration = Duration::from_millis(100);
const CLOSE_TIMEOUT: Duration = Duration::from_secs(20);
const READY_TIMEOUT: Duration = Duration::from_secs(15);
const STOP_PROBE_TIMEOUT: Duration = Duration::from_secs(8);
const DOWNLOAD_TIMEOUT: Duration = Duration::from_secs(900);
const CANCEL_GRACE: Duration = Duration::from_secs(30);
const MALFORMED_GRACE: Duration = Duration::from_secs(1);
const MANAGER_NAME: &str = "relayhush-manager.exe";

fn map_store(error: StoreError) -> ErrorCode {
    match error {
        StoreError::Unsupported => ErrorCode::Unsupported,
        StoreError::UnsafePath | StoreError::InvalidPackage => ErrorCode::Integrity,
        StoreError::Io => ErrorCode::Io,
        StoreError::InvalidState | StoreError::PotentiallyExposed => ErrorCode::Rollback,
        StoreError::Busy => ErrorCode::Busy,
        StoreError::Downgrade => ErrorCode::InvalidVersion,
    }
}
fn map_update(error: UpdateError) -> ErrorCode {
    match error {
        UpdateError::Unsupported => ErrorCode::Unsupported,
        UpdateError::InvalidVersion => ErrorCode::InvalidVersion,
        UpdateError::InvalidMetadata
        | UpdateError::UntrustedUrl
        | UpdateError::TooLarge
        | UpdateError::Integrity
        | UpdateError::UnsafeArchive => ErrorCode::Integrity,
        UpdateError::Network => ErrorCode::Network,
        UpdateError::Cancelled => ErrorCode::Cancelled,
        UpdateError::Io => ErrorCode::Io,
        UpdateError::PublisherVerification => ErrorCode::Provenance,
    }
}
fn ordinary_archive(metadata: &Metadata) -> bool {
    let ordinary = metadata.is_file() && !metadata.file_type().is_symlink();
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        ordinary && metadata.file_attributes() & 0x400 == 0
    }
    #[cfg(not(windows))]
    {
        ordinary
    }
}
/// The manager opens a supplied or staged ZIP read-only and refuses reparse
/// points. Windows sharing denies subsequent write/delete while held. The
/// publisher verifier independently checks the exact file identity and path.
fn hold_archive(path: &Path) -> ResultCode<File> {
    let metadata = fs::symlink_metadata(path).map_err(|_| ErrorCode::Io)?;
    if !ordinary_archive(&metadata) {
        return Err(ErrorCode::Integrity);
    }
    let mut options = OpenOptions::new();
    options.read(true);
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        options.share_mode(1).custom_flags(0x0020_0000);
    }
    let file = options.open(path).map_err(|_| ErrorCode::Io)?;
    if !ordinary_archive(&file.metadata().map_err(|_| ErrorCode::Io)?) {
        return Err(ErrorCode::Integrity);
    }
    Ok(file)
}

/// Explicit bootstrap only. Read the user-selected ZIP, never remove it, and do
/// not start the installer manager or desktop automatically.
fn initialize(path: PathBuf) -> ResultCode<()> {
    let archive = std::path::absolute(path).map_err(|_| ErrorCode::Io)?;
    let file = hold_archive(&archive)?;
    let offer = check_for_update(
        "0.0.0-alpha.0",
        BuildFlavor::ManagedTextPreview,
        Channel::Alpha,
    )
    .map_err(map_update)?
    .ok_or(ErrorCode::Unavailable)?;
    if offer.flavor() != BuildFlavor::ManagedTextPreview {
        return Err(ErrorCode::Integrity);
    }
    let cancellation = AtomicBool::new(false);
    let artifact = verify_managed_publisher(&offer, file, &archive, &cancellation, &mut |_| {})
        .map_err(map_update)?;
    let store = ManagedStore::initialize(&artifact).map_err(map_store)?;
    println!("Managed desktop initialized. Start it with the verified manager:");
    println!("{}", store.root().join(MANAGER_NAME).display());
    drop(store);
    drop(artifact);
    Ok(())
}

#[derive(Clone)]
struct Mailbox {
    path: PathBuf,
    nonce: String,
}
impl Mailbox {
    fn new(store: &ManagedStore) -> ResultCode<Self> {
        let nonce = new_nonce();
        let path = store.mailbox(&nonce).map_err(map_store)?;
        Ok(Self { path, nonce })
    }
    fn status(
        &self,
        phase: Phase,
        received: u64,
        total: u64,
        error: Option<ErrorCode>,
    ) -> ResultCode<()> {
        let status = Status {
            schema: SCHEMA,
            nonce: self.nonce.clone(),
            phase,
            received: received.min(total),
            total,
            error,
        };
        // Status is not the authoritative journal. Retry sharing conflicts for
        // a bounded interval; never send close/activate after a failed critical write.
        for _ in 0..5 {
            if write_status(&self.path.join("status.json"), &status).is_ok() {
                return Ok(());
            }
            thread::sleep(Duration::from_millis(20));
        }
        Err(ErrorCode::Io)
    }
    fn phase(&self, phase: Phase) -> ResultCode<()> {
        self.status(phase, 0, 0, None)
    }
    fn terminal(&self, error: ErrorCode) {
        let result = if error == ErrorCode::Cancelled {
            self.phase(Phase::Cancelled)
        } else {
            self.status(Phase::Error, 0, 0, Some(error))
        };
        if result.is_err() {
            eprintln!("Managed update status write failed");
        }
    }
    fn signal(&self, filename: &str) -> ResultCode<()> {
        write_once(
            &self.path.join(filename),
            &Signal {
                schema: SCHEMA,
                nonce: self.nonce.clone(),
            },
        )
        .map_err(|_| ErrorCode::Io)
    }
    fn cancelled(&self) -> bool {
        read_json::<Signal>(&self.path.join("cancel.json")).is_ok_and(|s| s.valid_for(&self.nonce))
    }
}
/// A private process job ensures a desktop resumed by this manager cannot
/// outlive its supervisor. Limit the job to this one child; no unrelated
/// subprocess can join it. Windows 11 supports nested jobs; if a hosting
/// environment refuses assignment, the suspended desktop is never resumed.
#[cfg(windows)]
struct OwnedJob(std::os::windows::io::OwnedHandle);
#[cfg(not(windows))]
struct OwnedJob;
#[cfg(windows)]
fn spawn_desktop_in_job(mut command: Command) -> ResultCode<(Child, OwnedJob)> {
    use std::os::windows::{
        io::{AsRawHandle, FromRawHandle},
        process::{ChildExt, CommandExt},
    };
    use windows_sys::Win32::System::{
        JobObjects::{
            AssignProcessToJobObject, CreateJobObjectW, JOB_OBJECT_LIMIT_ACTIVE_PROCESS,
            JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE, JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
            JobObjectExtendedLimitInformation, SetInformationJobObject,
        },
        Threading::{CREATE_SUSPENDED, ResumeThread},
    };
    // SAFETY: null security attributes create a non-inheritable handle, an
    // unnamed job belongs exclusively to this manager and is not discoverable
    // by a name. Ownership transfers to OwnedHandle; no raw handle escapes.
    let raw = unsafe { CreateJobObjectW(std::ptr::null(), std::ptr::null()) };
    if raw.is_null() {
        return Err(ErrorCode::Unsupported);
    }
    let job = OwnedJob(unsafe { std::os::windows::io::OwnedHandle::from_raw_handle(raw) });
    let mut limits = JOBOBJECT_EXTENDED_LIMIT_INFORMATION::default();
    limits.BasicLimitInformation.LimitFlags =
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_ACTIVE_PROCESS;
    limits.BasicLimitInformation.ActiveProcessLimit = 1;
    // SAFETY: limit buffer has exact Win32 ABI size and lives for the call.
    if unsafe {
        SetInformationJobObject(
            job.0.as_raw_handle(),
            JobObjectExtendedLimitInformation,
            (&limits as *const JOBOBJECT_EXTENDED_LIMIT_INFORMATION).cast(),
            std::mem::size_of_val(&limits) as u32,
        )
    } == 0
    {
        return Err(ErrorCode::Unsupported);
    }
    // Suspend before association: a crash in this tiny interval may leave
    // an inert suspended process, never an executing prefs writer. After
    // association the OS kills the owned desktop if this manager dies.
    command.creation_flags(CREATE_SUSPENDED);
    let mut child = command.spawn().map_err(|_| ErrorCode::Io)?;
    // SAFETY: Child and Job own live process/job handles. This is the exact
    // freshly-created suspended process, not a PID lookup.
    if unsafe { AssignProcessToJobObject(job.0.as_raw_handle(), child.as_raw_handle()) } == 0 {
        let _ = child.kill();
        let deadline = Instant::now() + STOP_PROBE_TIMEOUT;
        while matches!(child.try_wait(), Ok(None)) && Instant::now() < deadline {
            thread::sleep(POLL);
        }
        return Err(ErrorCode::Unsupported);
    }
    // SAFETY: the std ChildExt handle belongs to the new process's initial
    // thread. Exactly one suspension was requested. On unexpected result,
    // dropping the job terminates its sole owned desktop.
    if unsafe { ResumeThread(child.main_thread_handle().as_raw_handle()) } != 1 {
        drop(job);
        let deadline = Instant::now() + STOP_PROBE_TIMEOUT;
        while matches!(child.try_wait(), Ok(None)) && Instant::now() < deadline {
            thread::sleep(POLL);
        }
        return Err(ErrorCode::Io);
    }
    Ok((child, job))
}
#[cfg(not(windows))]
fn spawn_desktop_in_job(_command: Command) -> ResultCode<(Child, OwnedJob)> {
    Err(ErrorCode::Unsupported)
}

struct ChildSession {
    process: Child,
    mailbox: Mailbox,
    version: VersionRef,
    _job: OwnedJob,
    #[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
    fixture_stderr: Option<PathBuf>,
    // Keep the validated executable and ordinary version/prefs directories
    // guarded for the entire owned child lifetime, including creation.
    _image: ValidatedDesktop,
}
impl ChildSession {
    fn alive(&mut self) -> ResultCode<bool> {
        self.process
            .try_wait()
            .map(|s| s.is_none())
            .map_err(|_| ErrorCode::Io)
    }
    fn spawn(store: &ManagedStore, version: VersionRef, probe: bool) -> ResultCode<Self> {
        let image = store.validated_desktop(&version).map_err(map_store)?;
        let prefs = store.prefs_path(&version);
        let mailbox = Mailbox::new(store)?;
        mailbox.phase(if probe { Phase::Probing } else { Phase::Idle })?;
        let directory = image.path().parent().ok_or(ErrorCode::Integrity)?;
        let mut command = Command::new(image.path());
        command
            .current_dir(directory)
            .env("RELAYHUSH_MANAGED_ROOT", store.root())
            .env("RELAYHUSH_MANAGED_MAILBOX", &mailbox.path)
            .env("RELAYHUSH_MANAGED_NONCE", &mailbox.nonce)
            .env("RELAYHUSH_MANAGED_PREFS", &prefs)
            .env("RELAYHUSH_MANAGED_PROBE", if probe { "1" } else { "0" })
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null());
        #[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
        let diagnostics = if e2e::hosted_enabled() {
            command.stderr(Stdio::piped());
            Some(e2e::prepare_diagnostics(&mailbox.path)?)
        } else {
            None
        };
        let (process, job) = spawn_desktop_in_job(command)?;
        #[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
        let (process, fixture_stderr) = {
            let mut process = process;
            let path = if let Some((path, file)) = diagnostics {
                e2e::drain_diagnostics(&mut process, file)?;
                Some(path)
            } else {
                None
            };
            (process, path)
        };
        Ok(Self {
            process,
            mailbox,
            version,
            _job: job,
            #[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
            fixture_stderr,
            _image: image,
        })
    }
    #[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
    fn fixture_report(&mut self, context: &'static str) {
        if let Some(path) = &self.fixture_stderr {
            e2e::report_diagnostics(path, &mut self.process, context);
        }
    }
    /// A failed pre-activation *candidate* is the only process forcibly
    /// stopped. This exact Child was created by this manager, never discovered
    /// by PID, executable name, or process enumeration. Active/user desktop
    /// gets graceful close only; no server or external process is touched.
    fn stop_unexposed_probe(&mut self) -> ResultCode<()> {
        if !self.alive()? {
            return Ok(());
        }
        if self.process.kill().is_err() && self.alive()? {
            return Err(ErrorCode::Busy);
        }
        let deadline = Instant::now() + STOP_PROBE_TIMEOUT;
        while self.alive()? {
            if Instant::now() >= deadline {
                return Err(ErrorCode::Busy);
            }
            thread::sleep(POLL);
        }
        Ok(())
    }
}
fn ready_matches(ready: &Ready, nonce: &str, pid: u32, version: &str, alive: bool) -> bool {
    alive && ready.valid_for(nonce) && ready.pid == pid && ready.version == version
}
fn valid_request(request: &Request, nonce: &str, current: &str) -> bool {
    if !request.valid_for(nonce) || !valid_version(current) {
        return false;
    }
    match (
        semver::Version::parse(&request.version),
        semver::Version::parse(current),
    ) {
        (Ok(target), Ok(active)) => target > active,
        _ => false,
    }
}

/// Owns the verifier token and the isolated downloader staging directory.
/// Drop the token (held file) before the downloader's narrowly scoped discard.
struct PreparedDownload {
    artifact: Option<PublisherVerified>,
    download: Option<VerifiedDownload>,
}
impl Drop for PreparedDownload {
    fn drop(&mut self) {
        drop(self.artifact.take());
        if let Some(download) = self.download.take()
            && download.discard().is_err()
        {
            eprintln!("Managed update temporary archive cleanup failed");
        }
    }
}
#[derive(Clone, Copy, PartialEq, Eq)]
struct TransferProgress {
    phase: Phase,
    received: u64,
    total: u64,
}
impl TransferProgress {
    const fn phase(phase: Phase) -> Self {
        Self {
            phase,
            received: 0,
            total: 0,
        }
    }
}
fn set_progress(shared: &Mutex<TransferProgress>, phase: Phase, received: u64, total: u64) {
    if let Ok(mut p) = shared.lock() {
        *p = TransferProgress {
            phase,
            received: received.min(total),
            total,
        };
    }
}
fn prepare_download(
    current: &str,
    target: &str,
    cancel: &AtomicBool,
    progress: &Mutex<TransferProgress>,
) -> ResultCode<PreparedDownload> {
    let offer = check_for_update_cancellable(
        current,
        BuildFlavor::ManagedTextPreview,
        Channel::Alpha,
        cancel,
    )
    .map_err(map_update)?
    .ok_or(ErrorCode::Unavailable)?;
    if offer.version() != target || offer.flavor() != BuildFlavor::ManagedTextPreview {
        return Err(ErrorCode::InvalidVersion);
    }
    let download = download_verified(&offer, cancel, &mut |event| match event {
        Progress::CheckingChecksums => set_progress(progress, Phase::Checking, 0, 0),
        Progress::Downloading { received, total } => {
            set_progress(progress, Phase::Downloading, received, total)
        }
        Progress::ValidatingArchive | Progress::Complete => {
            set_progress(progress, Phase::Verifying, 0, 0)
        }
    })
    .map_err(map_update)?;
    let mut prepared = PreparedDownload {
        artifact: None,
        download: Some(download),
    };
    let archive = prepared
        .download
        .as_ref()
        .ok_or(ErrorCode::Io)?
        .archive_path()
        .to_owned();
    let file = hold_archive(&archive)?;
    set_progress(progress, Phase::Verifying, 0, 0);
    let artifact =
        verify_managed_publisher(&offer, file, &archive, cancel, &mut |event| match event {
            ProvenanceProgress::DownloadingHelper { received, total } => {
                set_progress(progress, Phase::Verifying, received, total)
            }
            ProvenanceProgress::CheckingPublisher => set_progress(progress, Phase::Verifying, 0, 0),
        })
        .map_err(map_update)?;
    if artifact.version() != target {
        return Err(ErrorCode::Integrity);
    }
    prepared.artifact = Some(artifact);
    if cancel.load(Ordering::Acquire) {
        return Err(ErrorCode::Cancelled);
    }
    Ok(prepared)
}
struct CancelOnDrop(Arc<AtomicBool>);
impl Drop for CancelOnDrop {
    fn drop(&mut self) {
        self.0.store(true, Ordering::Release);
    }
}
fn download_for(old: &mut ChildSession, target: String) -> ResultCode<PreparedDownload> {
    old.mailbox.phase(Phase::Checking)?;
    let cancel = Arc::new(AtomicBool::new(false));
    let guard = CancelOnDrop(cancel.clone());
    let progress = Arc::new(Mutex::new(TransferProgress::phase(Phase::Checking)));
    let worker_progress = progress.clone();
    let current = old.version.version.clone();
    let (sender, receiver) = mpsc::sync_channel(1);
    thread::Builder::new()
        .name("managed-download".into())
        .spawn(move || {
            let result = prepare_download(&current, &target, &cancel, &worker_progress);
            // On abandonment, SendError drops the result, including owned staging.
            let _ = sender.send(result);
        })
        .map_err(|_| ErrorCode::Io)?;
    let deadline = Instant::now() + DOWNLOAD_TIMEOUT;
    let mut cancellation = None;
    let mut previous = None;
    loop {
        if cancellation.is_none() {
            let reason = match old.alive() {
                Ok(true) if old.mailbox.cancelled() => Some(ErrorCode::Cancelled),
                Ok(true) if Instant::now() >= deadline => Some(ErrorCode::Network),
                Ok(true) => None,
                Ok(false) => Some(ErrorCode::Cancelled),
                Err(e) => Some(e),
            };
            if let Some(reason) = reason {
                guard.0.store(true, Ordering::Release);
                cancellation = Some((reason, Instant::now() + CANCEL_GRACE));
            }
        }
        if let Ok(p) = progress.lock() {
            let snapshot = *p;
            if previous != Some(snapshot)
                && old
                    .mailbox
                    .status(snapshot.phase, snapshot.received, snapshot.total, None)
                    .is_ok()
            {
                previous = Some(snapshot);
            }
        }
        match receiver.try_recv() {
            Ok(result) => {
                return if let Some((reason, _)) = cancellation {
                    drop(result);
                    Err(reason)
                } else {
                    result
                };
            }
            Err(TryRecvError::Disconnected) => {
                return Err(cancellation.map_or(ErrorCode::Unknown, |(reason, _)| reason));
            }
            Err(TryRecvError::Empty) => {}
        }
        if let Some((reason, until)) = cancellation
            && Instant::now() >= until
        {
            return Err(reason);
        }
        thread::sleep(POLL);
    }
}

#[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
struct FixtureStage {
    path: PathBuf,
    version: String,
    digest: String,
}
#[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
type FixtureQuiescedHook = fn(&ManagedStore, &VersionRef, &VersionRef) -> ResultCode<()>;

struct StoreSwap<'a> {
    store: &'a mut ManagedStore,
    old: &'a mut ChildSession,
    prepared: Option<PreparedDownload>,
    new: Option<VersionRef>,
    candidate: Option<ChildSession>,
    close_requested: bool,
    #[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
    fixture: Option<FixtureStage>,
    #[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
    fixture_native_close: bool,
    #[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
    fixture_after_quiesced: Option<FixtureQuiescedHook>,
}
impl StoreSwap<'_> {
    fn check_cancel(&self) -> ResultCode<()> {
        if self.old.mailbox.cancelled() {
            Err(ErrorCode::Cancelled)
        } else {
            Ok(())
        }
    }
    fn candidate(&mut self) -> ResultCode<&mut ChildSession> {
        self.candidate.as_mut().ok_or(ErrorCode::Rollback)
    }
}
impl Swap for StoreSwap<'_> {
    fn stage(&mut self) -> ResultCode<()> {
        self.check_cancel()?;
        if !self.old.alive()? {
            return Err(ErrorCode::Cancelled);
        }
        self.old.mailbox.phase(Phase::Preparing)?;
        // Never compiled into the shipping manager; the store additionally
        // requires both explicit hosted fixture gates before accepting a ZIP.
        #[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
        if let Some(fixture) = self.fixture.take() {
            self.new = Some(
                self.store
                    .fixture_stage_archive(&fixture.path, &fixture.version, &fixture.digest)
                    .map_err(map_store)?,
            );
            return Ok(());
        }
        let prepared = self.prepared.take().ok_or(ErrorCode::Integrity)?;
        let artifact = prepared.artifact.as_ref().ok_or(ErrorCode::Integrity)?;
        self.new = Some(self.store.stage(artifact).map_err(map_store)?);
        drop(prepared);
        Ok(())
    }
    fn close_old(&mut self) -> ResultCode<()> {
        self.check_cancel()?;
        if !self.old.alive()? {
            return Err(ErrorCode::Cancelled);
        }
        self.old.mailbox.phase(Phase::WaitingForShutdown)?;
        // Creation/sync can fail after a readable close command exists. From
        // this point a subsequent exit may have been caused by our request.
        self.close_requested = true;
        self.old.mailbox.signal("command-close.json")?;
        // The unsigned hosted fixture has no production UI Install request.
        // Exercise the real GUI's normal close/persistence path on this exact
        // owned Child, without bypassing the desktop's production IPC gate.
        #[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
        if self.fixture_native_close {
            e2e::graceful_close_owned(&mut self.old.process)?;
        }
        let deadline = Instant::now() + CLOSE_TIMEOUT;
        loop {
            if let Some(status) = self.old.process.try_wait().map_err(|_| ErrorCode::Io)? {
                // A failed exit is not proof of a successful preference flush.
                return if status.success() {
                    Ok(())
                } else {
                    Err(ErrorCode::Io)
                };
            }
            self.check_cancel()?;
            if Instant::now() >= deadline {
                return Err(ErrorCode::Busy);
            }
            thread::sleep(POLL);
        }
    }
    fn quiesced(&mut self) -> ResultCode<()> {
        self.check_cancel()?;
        if self.old.alive()? {
            return Err(ErrorCode::Busy);
        }
        self.store.quiesced().map_err(map_store)?;
        #[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
        if let Some(hook) = self.fixture_after_quiesced {
            hook(
                self.store,
                &self.old.version,
                self.new.as_ref().ok_or(ErrorCode::Rollback)?,
            )?;
        }
        Ok(())
    }
    fn launch_probe(&mut self) -> ResultCode<()> {
        self.check_cancel()?;
        self.store.probing().map_err(map_store)?;
        self.old.mailbox.phase(Phase::Probing)?;
        let new = self.new.clone().ok_or(ErrorCode::Rollback)?;
        self.candidate = Some(ChildSession::spawn(self.store, new, true)?);
        Ok(())
    }
    fn await_ready(&mut self) -> ResultCode<()> {
        let deadline = Instant::now() + READY_TIMEOUT;
        loop {
            self.check_cancel()?;
            let candidate = self.candidate()?;
            if !candidate.alive()? {
                #[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
                candidate.fixture_report("READY_CHILD_EXIT");
                return Err(ErrorCode::Rollback);
            }
            if let Ok(ready) = read_json::<Ready>(&candidate.mailbox.path.join("ready.json")) {
                let alive = candidate.alive()?;
                return if ready_matches(
                    &ready,
                    &candidate.mailbox.nonce,
                    candidate.process.id(),
                    &candidate.version.version,
                    alive,
                ) {
                    Ok(())
                } else {
                    Err(ErrorCode::Integrity)
                };
            }
            if Instant::now() >= deadline {
                #[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
                candidate.fixture_report("READY_TIMEOUT");
                return Err(ErrorCode::Busy);
            }
            thread::sleep(POLL);
        }
    }
    fn commit_unexposed(&mut self) -> ResultCode<()> {
        self.check_cancel()?;
        if !self.candidate()?.alive()? {
            return Err(ErrorCode::Rollback);
        }
        self.store.commit_unexposed().map_err(map_store)
    }
    fn activation_intent(&mut self) -> ResultCode<()> {
        self.check_cancel()?;
        if !self.candidate()?.alive()? {
            return Err(ErrorCode::Rollback);
        }
        self.store.activation_intent().map_err(map_store)
    }
    fn expose(&mut self) -> ResultCode<()> {
        let candidate = self.candidate()?;
        // Durable ActivationIntent is already written. A failure from now on
        // may have exposed new preferences; don't roll back automatically.
        if !candidate.alive()? {
            return Err(ErrorCode::Rollback);
        }
        candidate.mailbox.signal("command-activate.json")
    }
    fn finish_active(&mut self) -> ResultCode<()> {
        self.store.finish_active().map_err(map_store)?;
        self.candidate()?.mailbox.phase(Phase::Active)
    }
    fn stop_probe(&mut self) -> ResultCode<()> {
        if let Some(candidate) = &mut self.candidate {
            candidate.stop_unexposed_probe()?;
        }
        self.candidate = None;
        Ok(())
    }
    fn rollback_unexposed(&mut self, cause: ErrorCode) -> ResultCode<()> {
        // Withdraw WaitingForShutdown before undoing, so a busy desktop can't
        // later honor a stale close command. Failure is reported fail-closed.
        if cause == ErrorCode::Cancelled {
            self.old.mailbox.phase(Phase::Cancelled)?;
        } else {
            self.old.mailbox.status(Phase::Error, 0, 0, Some(cause))?;
        }
        self.store.rollback_unexposed().map_err(map_store)
    }
    fn restore_old_if_needed(&mut self) -> ResultCode<bool> {
        if self.old.alive()? || !self.close_requested {
            return Ok(false);
        }
        let original = self.store.active().map_err(map_store)?;
        if original != self.old.version {
            return Err(ErrorCode::Rollback);
        }
        *self.old = ChildSession::spawn(self.store, original, false)?;
        Ok(true)
    }
}

/// If journal recovery is needed, retain the manager lock and own process
/// handles until every known child exits. No more update attempts or unknown
/// process lookups are allowed in this supervisor session.
fn supervise_until_exit(old: &mut ChildSession, mut candidate: Option<ChildSession>) {
    loop {
        let old_finished = matches!(old.alive(), Ok(false));
        let candidate_finished = candidate
            .as_mut()
            .is_none_or(|child| matches!(child.alive(), Ok(false)));
        if old_finished && candidate_finished {
            return;
        }
        thread::sleep(POLL);
    }
}
fn supervise(mut store: ManagedStore) -> ResultCode<()> {
    let active = store.recover().map_err(map_store)?;
    let mut current = ChildSession::spawn(&store, active, false)?;
    let mut consumed = false;
    let mut malformed_since = None;
    loop {
        match current.alive() {
            Ok(false) => return Ok(()),
            Err(e) => {
                current.mailbox.terminal(e);
                supervise_until_exit(&mut current, None);
                return Err(e);
            }
            Ok(true) => {}
        }
        if consumed {
            thread::sleep(POLL);
            continue;
        }
        let request = match read_json::<Request>(&current.mailbox.path.join("request.json")) {
            Ok(request) => request,
            Err(error) if error.kind() == ErrorKind::NotFound => {
                malformed_since = None;
                thread::sleep(POLL);
                continue;
            }
            Err(_) => {
                let since = *malformed_since.get_or_insert_with(Instant::now);
                if since.elapsed() >= MALFORMED_GRACE {
                    current.mailbox.terminal(ErrorCode::Integrity);
                    consumed = true;
                }
                thread::sleep(POLL);
                continue;
            }
        };
        consumed = true;
        if !valid_request(&request, &current.mailbox.nonce, &current.version.version) {
            current.mailbox.terminal(ErrorCode::InvalidVersion);
            continue;
        }
        let prepared = match download_for(&mut current, request.version) {
            Ok(p) => p,
            Err(e) => {
                current.mailbox.terminal(e);
                continue;
            }
        };
        let original_mailbox = current.mailbox.clone();
        let mut transaction = StoreSwap {
            store: &mut store,
            old: &mut current,
            prepared: Some(prepared),
            new: None,
            candidate: None,
            close_requested: false,
            #[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
            fixture: None,
            #[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
            fixture_native_close: false,
            #[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
            fixture_after_quiesced: None,
        };
        let outcome = perform_swap(&mut transaction);
        let candidate = transaction.candidate.take();
        drop(transaction);
        match outcome {
            SwapOutcome::Active => {
                let _ = original_mailbox.phase(Phase::Active);
                current = candidate.ok_or(ErrorCode::Rollback)?;
                consumed = false;
                malformed_since = None;
            }
            SwapOutcome::Retained(e) => original_mailbox.terminal(e),
            SwapOutcome::Restored(e) => {
                original_mailbox.terminal(e);
                current.mailbox.terminal(e);
                // The restored child has a fresh nonce and no prior request.
                consumed = false;
                malformed_since = None;
            }
            SwapOutcome::ExposureUncertain(e) | SwapOutcome::RecoveryRequired(e) => {
                original_mailbox.terminal(e);
                if let Some(ref child) = candidate {
                    child.mailbox.terminal(e);
                }
                supervise_until_exit(&mut current, candidate);
                return Err(e);
            }
        }
    }
}

/// CLI accepts only no args (stable managed launcher) or an explicit local
/// managed ZIP for first-time initialization. The ordinary portable client or
/// server is never selected by a path/name scan and is never modified.
pub fn run(args: Vec<OsString>) -> ResultCode<()> {
    if !cfg!(all(target_os = "windows", target_arch = "x86_64")) {
        return Err(ErrorCode::Unsupported);
    }
    match args.as_slice() {
        [] => supervise(ManagedStore::open_current_manager().map_err(map_store)?),
        [flag, path] if flag == "--init" => initialize(PathBuf::from(path)),
        _ => Err(ErrorCode::InvalidVersion),
    }
}

#[cfg(all(test, target_os = "windows", target_arch = "x86_64"))]
#[path = "runtime_e2e.rs"]
mod e2e;

#[cfg(test)]
mod tests {
    use super::*;
    #[derive(Default)]
    struct Fake {
        calls: Vec<&'static str>,
        fail_at: Option<&'static str>,
        old_exited: bool,
        rollback_fails: bool,
    }
    impl Fake {
        fn step(&mut self, n: &'static str) -> ResultCode<()> {
            self.calls.push(n);
            if self.fail_at == Some(n) {
                Err(ErrorCode::Busy)
            } else {
                Ok(())
            }
        }
    }
    impl Swap for Fake {
        fn stage(&mut self) -> ResultCode<()> {
            self.step("stage")
        }
        fn close_old(&mut self) -> ResultCode<()> {
            self.step("close")?;
            self.old_exited = true;
            Ok(())
        }
        fn quiesced(&mut self) -> ResultCode<()> {
            self.step("quiesced")
        }
        fn launch_probe(&mut self) -> ResultCode<()> {
            self.step("probe")
        }
        fn await_ready(&mut self) -> ResultCode<()> {
            self.step("ready")
        }
        fn commit_unexposed(&mut self) -> ResultCode<()> {
            self.step("commit")
        }
        fn activation_intent(&mut self) -> ResultCode<()> {
            self.step("intent")
        }
        fn expose(&mut self) -> ResultCode<()> {
            self.step("activate")
        }
        fn finish_active(&mut self) -> ResultCode<()> {
            self.step("finish")
        }
        fn stop_probe(&mut self) -> ResultCode<()> {
            self.step("stop_probe")
        }
        fn rollback_unexposed(&mut self, _cause: ErrorCode) -> ResultCode<()> {
            self.step("rollback")?;
            if self.rollback_fails {
                Err(ErrorCode::Rollback)
            } else {
                Ok(())
            }
        }
        fn restore_old_if_needed(&mut self) -> ResultCode<bool> {
            self.step("restore")?;
            Ok(self.old_exited)
        }
    }
    #[test]
    fn activation_order_requires_quiescence_and_ready_before_commit() {
        let mut f = Fake::default();
        assert_eq!(perform_swap(&mut f), SwapOutcome::Active);
        assert_eq!(
            f.calls,
            [
                "stage", "close", "quiesced", "probe", "ready", "commit", "intent", "activate",
                "finish"
            ]
        );
    }
    #[test]
    fn busy_old_child_is_not_exposed_and_no_relaunch() {
        let mut f = Fake {
            fail_at: Some("close"),
            ..Fake::default()
        };
        assert_eq!(perform_swap(&mut f), SwapOutcome::Retained(ErrorCode::Busy));
        assert_eq!(
            f.calls,
            ["stage", "close", "stop_probe", "rollback", "restore"]
        );
        assert!(!f.old_exited);
    }
    #[test]
    fn failed_probe_restores_previous_version_before_ever_exposing() {
        let mut f = Fake {
            fail_at: Some("ready"),
            ..Fake::default()
        };
        assert_eq!(perform_swap(&mut f), SwapOutcome::Restored(ErrorCode::Busy));
        assert_eq!(
            f.calls,
            [
                "stage",
                "close",
                "quiesced",
                "probe",
                "ready",
                "stop_probe",
                "rollback",
                "restore"
            ]
        );
    }
    #[test]
    fn exposure_failure_is_never_automatically_rolled_back() {
        let mut f = Fake {
            fail_at: Some("activate"),
            ..Fake::default()
        };
        assert_eq!(
            perform_swap(&mut f),
            SwapOutcome::ExposureUncertain(ErrorCode::Busy)
        );
        assert_eq!(
            f.calls,
            [
                "stage", "close", "quiesced", "probe", "ready", "commit", "intent", "activate"
            ]
        );
    }
    #[test]
    fn rollback_failure_never_launches_previous_version() {
        let mut f = Fake {
            fail_at: Some("ready"),
            rollback_fails: true,
            ..Fake::default()
        };
        assert_eq!(
            perform_swap(&mut f),
            SwapOutcome::RecoveryRequired(ErrorCode::Rollback)
        );
        assert!(!f.calls.contains(&"restore"));
    }
    #[test]
    fn stage_failure_never_requests_close_or_exposure() {
        let mut f = Fake {
            fail_at: Some("stage"),
            ..Fake::default()
        };
        assert_eq!(perform_swap(&mut f), SwapOutcome::Retained(ErrorCode::Busy));
        assert_eq!(f.calls, ["stage"]);
    }
    #[test]
    fn finish_failure_after_activate_never_starts_old() {
        let mut f = Fake {
            fail_at: Some("finish"),
            ..Fake::default()
        };
        assert_eq!(
            perform_swap(&mut f),
            SwapOutcome::ExposureUncertain(ErrorCode::Busy)
        );
        assert!(!f.calls.contains(&"rollback"));
        assert!(!f.calls.contains(&"restore"));
    }
    #[test]
    fn mailbox_status_and_commands_are_bound_to_nonce_and_write_once() {
        let dir = tempfile::tempdir().unwrap();
        let mailbox = Mailbox {
            path: dir.path().to_path_buf(),
            nonce: "a".repeat(32),
        };
        mailbox.phase(Phase::WaitingForShutdown).unwrap();
        let status: Status = read_json(&mailbox.path.join("status.json")).unwrap();
        assert!(status.valid_for(&mailbox.nonce));
        assert_eq!(status.phase, Phase::WaitingForShutdown);
        mailbox.signal("command-close.json").unwrap();
        assert_eq!(mailbox.signal("command-close.json"), Err(ErrorCode::Io));
        let close: Signal = read_json(&mailbox.path.join("command-close.json")).unwrap();
        assert!(close.valid_for(&mailbox.nonce));
        write_once(
            &mailbox.path.join("cancel.json"),
            &Signal {
                schema: SCHEMA,
                nonce: "b".repeat(32),
            },
        )
        .unwrap();
        assert!(!mailbox.cancelled());
        assert!(read_json::<Signal>(&mailbox.path.join("command-activate.json")).is_err());
    }
    #[test]
    fn exact_request_and_ready_match_nonce_version_pid_and_liveness() {
        let nonce = "a".repeat(32);
        let current = "0.1.0-alpha.2";
        let target = "0.1.0-alpha.3";
        let request = Request {
            schema: SCHEMA,
            nonce: nonce.clone(),
            version: target.into(),
        };
        assert!(valid_request(&request, &nonce, current));
        assert!(!valid_request(&request, &"b".repeat(32), current));
        assert!(!valid_request(&request, &nonce, target));
        let ready = Ready {
            schema: SCHEMA,
            nonce: nonce.clone(),
            pid: 42,
            version: target.into(),
        };
        assert!(ready_matches(&ready, &nonce, 42, target, true));
        assert!(!ready_matches(&ready, &nonce, 42, target, false));
        assert!(!ready_matches(&ready, &nonce, 43, target, true));
        assert!(!ready_matches(&ready, &"b".repeat(32), 42, target, true));
        assert!(!ready_matches(&ready, &nonce, 42, current, true));
    }
    #[cfg(windows)]
    #[test]
    #[ignore = "child fixture only; run by the job-ownership test"]
    fn owned_job_child_fixture() {
        use std::os::windows::fs::OpenOptionsExt;
        let root =
            PathBuf::from(std::env::var_os("RELAYHUSH_TEST_JOB_ROOT").expect("fixture root"));
        let nonce = std::env::var("RELAYHUSH_TEST_JOB_NONCE").expect("fixture nonce");
        assert!(relayhush_managed_protocol::valid_nonce(&nonce));
        // This is the test binary, not a downloaded desktop. Own only a fresh
        // lock in the caller's test tempfile and signal exact readiness.
        let _writer = OpenOptions::new()
            .create_new(true)
            .read(true)
            .write(true)
            .share_mode(0)
            .custom_flags(0x0020_0000)
            .open(root.join("desktop.lock"))
            .unwrap();
        write_once(
            &root.join("ready.json"),
            &Ready {
                schema: SCHEMA,
                nonce,
                pid: std::process::id(),
                version: "0.1.0-alpha.2".into(),
            },
        )
        .unwrap();
        std::thread::sleep(Duration::from_secs(60));
    }
    #[cfg(windows)]
    #[test]
    fn private_job_terminates_only_its_owned_child_on_close() {
        use std::os::windows::fs::OpenOptionsExt;
        let root = tempfile::tempdir().unwrap();
        let prefs = root.path().join("app.ron");
        fs::write(&prefs, b"untouched fixture prefs").unwrap();
        let nonce = new_nonce();
        let own = std::env::current_exe().unwrap();
        let mut command = Command::new(own);
        command
            .args([
                "--exact",
                "runtime::tests::owned_job_child_fixture",
                "--ignored",
            ])
            .env("RELAYHUSH_TEST_JOB_ROOT", root.path())
            .env("RELAYHUSH_TEST_JOB_NONCE", &nonce)
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null());
        let (mut child, job) = spawn_desktop_in_job(command).unwrap();
        let deadline = Instant::now() + READY_TIMEOUT;
        loop {
            assert!(
                child.try_wait().unwrap().is_none(),
                "fixture exited before acquiring writer"
            );
            if let Ok(ready) = read_json::<Ready>(&root.path().join("ready.json")) {
                assert!(ready_matches(
                    &ready,
                    &nonce,
                    child.id(),
                    "0.1.0-alpha.2",
                    true
                ));
                break;
            }
            assert!(Instant::now() < deadline, "fixture did not acquire writer");
            thread::sleep(POLL);
        }
        let open_writer = || {
            OpenOptions::new()
                .read(true)
                .write(true)
                .share_mode(0)
                .custom_flags(0x0020_0000)
                .open(root.path().join("desktop.lock"))
        };
        assert!(
            open_writer().is_err(),
            "generation must remain exclusive before child death"
        );
        drop(job);
        let deadline = Instant::now() + STOP_PROBE_TIMEOUT;
        loop {
            if child.try_wait().unwrap().is_some() {
                break;
            }
            assert!(
                Instant::now() < deadline,
                "owned desktop survived job close"
            );
            thread::sleep(POLL);
        }
        let _new_writer =
            open_writer().expect("generation writer released after owned job teardown");
        assert_eq!(fs::read(&prefs).unwrap(), b"untouched fixture prefs");
        println!("MANAGED_JOB_WRITER_HANDOFF_FIXTURE_PASS");
    }
}
