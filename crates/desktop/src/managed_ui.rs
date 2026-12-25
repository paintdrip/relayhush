//! Managed desktop mailbox. The UI never executes or replaces software: the
//! independent stable manager owns verification, installation and rollback.
use eframe::egui;
use relayhush_desktop::tr;
use relayhush_managed_protocol::{
    ErrorCode, Phase, Ready, Request, SCHEMA, Signal, Status, read_json, valid_nonce,
    valid_version, write_once,
};
use std::{
    fs, io,
    path::{Component, Path, PathBuf},
    sync::{
        Arc, Mutex,
        mpsc::{self, SyncSender},
    },
    time::Duration,
};

const CURRENT_VERSION: &str = env!("CARGO_PKG_VERSION");
const POLL: Duration = Duration::from_millis(250);
fn invalid() -> io::Error {
    io::Error::new(
        io::ErrorKind::InvalidData,
        "invalid managed desktop session",
    )
}

/// The manager owns the private root. These checks reject redirected paths and
/// mismatching names before eframe or the mailbox worker touches the file.
#[derive(Clone, Debug)]
pub struct SessionSpec {
    root: PathBuf,
    mailbox: PathBuf,
    prefs: PathBuf,
    nonce: String,
    probe: bool,
}
impl SessionSpec {
    pub fn prefs_path(&self) -> &Path {
        &self.prefs
    }
    /// Exclusive generation writer, acquired before eframe loads preferences and
    /// held until run_native returns (including final persistence/destruction).
    #[cfg(windows)]
    pub fn acquire_writer_lock(&self) -> io::Result<fs::File> {
        use std::os::windows::fs::OpenOptionsExt;
        if !self.current_paths_valid() {
            return Err(invalid());
        }
        let lock_path = self.prefs.with_file_name("desktop.lock");
        // OPEN_ALWAYS without truncation. No shared access; reparse points are
        // opened themselves, then rejected using that same live handle.
        let file = fs::OpenOptions::new()
            .read(true)
            .write(true)
            .create(true)
            .truncate(false)
            .share_mode(0)
            .custom_flags(0x0020_0000)
            .open(&lock_path)?;
        check_single_link_handle(&file)?;
        if !self.current_paths_valid() {
            return Err(invalid());
        }
        Ok(file)
    }
    pub fn probe(&self) -> bool {
        self.probe
    }
    fn current_paths_valid(&self) -> bool {
        validate(
            &self.root,
            &self.mailbox,
            &self.prefs,
            &self.nonce,
            if self.probe { "1" } else { "0" },
        )
        .is_ok()
    }
    fn file(&self, name: &str) -> PathBuf {
        self.mailbox.join(name)
    }
}
/// A valid managed session is Windows x64 only. Tests exercise the policy on
/// Linux without enabling actual manager integration or external execution.
pub fn from_env() -> io::Result<Option<SessionSpec>> {
    if !cfg!(all(target_os = "windows", target_arch = "x86_64")) {
        return Ok(None);
    }
    const KEYS: [&str; 5] = [
        "RELAYHUSH_MANAGED_ROOT",
        "RELAYHUSH_MANAGED_MAILBOX",
        "RELAYHUSH_MANAGED_PREFS",
        "RELAYHUSH_MANAGED_NONCE",
        "RELAYHUSH_MANAGED_PROBE",
    ];
    if !KEYS.iter().any(|key| std::env::var_os(key).is_some()) {
        return Err(io::Error::new(
            io::ErrorKind::PermissionDenied,
            "Start this separate managed build through its verified Relayhush manager",
        ));
    }
    // Any partial or unsafe manager contract is fatal; do not silently use the
    // portable preference path under an invalid managed launch.
    let root = PathBuf::from(std::env::var_os(KEYS[0]).ok_or_else(invalid)?);
    let mailbox = PathBuf::from(std::env::var_os(KEYS[1]).ok_or_else(invalid)?);
    let prefs = PathBuf::from(std::env::var_os(KEYS[2]).ok_or_else(invalid)?);
    let nonce = std::env::var(KEYS[3]).map_err(|_| invalid())?;
    let probe = std::env::var(KEYS[4]).map_err(|_| invalid())?;
    validate(&root, &mailbox, &prefs, &nonce, &probe).map(Some)
}
fn local_absolute(path: &Path) -> bool {
    let normal =
        path.is_absolute() && !path.components().any(|c| matches!(c, Component::ParentDir));
    #[cfg(windows)]
    {
        use std::path::Prefix;
        normal
            && matches!(path.components().next(),Some(Component::Prefix(p)) if matches!(p.kind(),Prefix::Disk(_)|Prefix::VerbatimDisk(_)))
    }
    #[cfg(not(windows))]
    {
        normal
    }
}

fn redirected(m: &fs::Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        m.file_type().is_symlink() || m.file_attributes() & 0x400 != 0
    }
    #[cfg(not(windows))]
    {
        m.file_type().is_symlink()
    }
}
fn unredirected_dirs(path: &Path) -> io::Result<()> {
    for part in path.ancestors() {
        let m = fs::symlink_metadata(part)?;
        if !m.is_dir() || redirected(&m) {
            return Err(invalid());
        }
    }
    Ok(())
}
fn canonical_dir(path: &Path) -> io::Result<PathBuf> {
    if !local_absolute(path) {
        return Err(invalid());
    }
    unredirected_dirs(path)?;
    let canonical = path.canonicalize()?;
    if !local_absolute(&canonical) {
        return Err(invalid());
    }
    unredirected_dirs(&canonical)?;
    Ok(canonical)
}
#[cfg(unix)]
fn single_link(_path: &Path, m: &fs::Metadata) -> io::Result<()> {
    use std::os::unix::fs::MetadataExt;
    if m.nlink() == 1 {
        Ok(())
    } else {
        Err(invalid())
    }
}
#[cfg(windows)]
fn single_link(path: &Path, _m: &fs::Metadata) -> io::Result<()> {
    use std::os::windows::fs::OpenOptionsExt;
    let file = fs::OpenOptions::new()
        .read(true)
        .share_mode(1 | 2)
        .custom_flags(0x0020_0000)
        .open(path)?;
    check_single_link_handle(&file)
}
#[cfg(windows)]
fn check_single_link_handle(file: &fs::File) -> io::Result<()> {
    use std::{ffi::c_void, mem::MaybeUninit, os::windows::io::AsRawHandle};
    // Win32 BY_HANDLE_FILE_INFORMATION. Official API:
    // https://learn.microsoft.com/windows/win32/api/fileapi/nf-fileapi-getfileinformationbyhandle
    #[repr(C)]
    struct Time {
        low: u32,
        high: u32,
    }
    #[repr(C)]
    struct Info {
        attributes: u32,
        created: Time,
        accessed: Time,
        written: Time,
        volume: u32,
        size_high: u32,
        size_low: u32,
        links: u32,
        index_high: u32,
        index_low: u32,
    }
    #[link(name = "kernel32")]
    unsafe extern "system" {
        #[link_name = "GetFileInformationByHandle"]
        fn get_file_information_by_handle(file: *mut c_void, info: *mut Info) -> i32;
    }
    let m = file.metadata()?;
    if !m.is_file() || redirected(&m) {
        return Err(invalid());
    }
    let mut info = MaybeUninit::<Info>::uninit();
    // SAFETY: the live read handle remains owned by `file`; Win32 initializes
    // exactly the documented repr(C) output on success.
    if unsafe { get_file_information_by_handle(file.as_raw_handle(), info.as_mut_ptr()) } == 0 {
        return Err(io::Error::last_os_error());
    }
    // SAFETY: successful call initialized all fields in Info as documented.
    if unsafe { info.assume_init() }.links == 1 {
        Ok(())
    } else {
        Err(invalid())
    }
}
#[cfg(not(any(unix, windows)))]
fn single_link(_path: &Path, _m: &fs::Metadata) -> io::Result<()> {
    Err(invalid())
}
fn regular_file(path: &Path) -> io::Result<bool> {
    match fs::symlink_metadata(path) {
        Ok(m) => {
            if !m.is_file() || redirected(&m) {
                return Err(invalid());
            }
            single_link(path, &m)?;
            Ok(true)
        }
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(false),
        Err(e) => Err(e),
    }
}
fn validate(
    root: &Path,
    mailbox: &Path,
    prefs: &Path,
    nonce: &str,
    probe: &str,
) -> io::Result<SessionSpec> {
    if !valid_nonce(nonce)
        || !matches!(probe, "0" | "1")
        || !local_absolute(prefs)
        || prefs.file_name().and_then(|n| n.to_str()) != Some("app.ron")
    {
        return Err(invalid());
    }
    let root = canonical_dir(root)?;
    if root.parent().is_none() {
        return Err(invalid());
    }
    let mailbox = canonical_dir(mailbox)?;
    if mailbox != root.join("sessions").join(nonce) {
        return Err(invalid());
    }
    let prefs_parent = canonical_dir(prefs.parent().ok_or_else(invalid)?)?;
    let generation = prefs_parent
        .file_name()
        .and_then(|n| n.to_str())
        .ok_or_else(invalid)?;
    if !valid_nonce(generation) || prefs_parent != root.join("prefs").join(generation) {
        return Err(invalid());
    }
    let prefs = prefs_parent.join("app.ron");
    if regular_file(&prefs)? && prefs.canonicalize()? != prefs {
        return Err(invalid());
    }
    Ok(SessionSpec {
        root,
        mailbox,
        prefs,
        nonce: nonce.into(),
        probe: probe == "1",
    })
}
fn cancel_allowed(phase: Phase) -> bool {
    matches!(
        phase,
        Phase::Checking | Phase::Downloading | Phase::Verifying | Phase::Preparing
    )
}
fn close_allowed(phase: Phase, requested: bool) -> bool {
    phase == Phase::WaitingForShutdown && requested
}
fn activate_allowed(phase: Phase, ready: bool, probe: bool) -> bool {
    probe && ready && matches!(phase, Phase::Probing | Phase::Active)
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Snapshot {
    pub status: Option<Status>,
    pub error: Option<ErrorCode>,
    pub requested: bool,
    pub cancel_requested: bool,
    pub active: bool,
    pub safe_paths: bool,
    close_pending: bool,
    frame_queued: bool,
}
impl Snapshot {
    pub fn may_discover(&self) -> bool {
        self.active && self.safe_paths && !self.requested
    }
    pub fn may_install(&self) -> bool {
        self.may_discover()
            && self
                .status
                .as_ref()
                .is_some_and(|s| matches!(s.phase, Phase::Idle | Phase::Active))
    }
    pub fn may_cancel(&self) -> bool {
        self.requested
            && self.safe_paths
            && !self.cancel_requested
            && self
                .status
                .as_ref()
                .is_some_and(|s| cancel_allowed(s.phase))
    }
}
#[derive(Debug)]
enum Command {
    FirstFrame,
    Install(String),
    Cancel,
}
#[derive(Clone)]
pub struct ManagedHandle {
    state: Arc<Mutex<Snapshot>>,
    commands: SyncSender<Command>,
}
impl ManagedHandle {
    pub fn start(spec: SessionSpec, ctx: egui::Context) -> io::Result<Self> {
        let state = Arc::new(Mutex::new(Snapshot {
            status: None,
            error: None,
            requested: false,
            cancel_requested: false,
            active: !spec.probe,
            safe_paths: true,
            close_pending: false,
            frame_queued: false,
        }));
        let (commands, rx) = mpsc::sync_channel(4);
        let shared = state.clone();
        std::thread::Builder::new()
            .name("relayhush-manager-mailbox".into())
            .spawn(move || worker(spec, shared, rx, ctx))?;
        Ok(Self { state, commands })
    }
    pub fn snapshot(&self) -> Snapshot {
        self.state.lock().unwrap_or_else(|e| e.into_inner()).clone()
    }
    /// Called only after constructing the first blocked probe frame.
    pub fn first_probe_frame(&self) {
        let mut s = self.state.lock().unwrap_or_else(|e| e.into_inner());
        if !s.active && !s.frame_queued && self.commands.try_send(Command::FirstFrame).is_ok() {
            s.frame_queued = true;
        }
    }
    pub fn install(&self, version: &str) -> bool {
        if !valid_version(version) {
            return false;
        }
        let mut s = self.state.lock().unwrap_or_else(|e| e.into_inner());
        if !s.may_install() {
            return false;
        }
        if self
            .commands
            .try_send(Command::Install(version.into()))
            .is_err()
        {
            s.error = Some(ErrorCode::Io);
            return false;
        }
        s.requested = true;
        true
    }
    pub fn cancel(&self) -> bool {
        let mut s = self.state.lock().unwrap_or_else(|e| e.into_inner());
        if !s.may_cancel() {
            return false;
        }
        if self.commands.try_send(Command::Cancel).is_err() {
            s.error = Some(ErrorCode::Io);
            return false;
        }
        s.cancel_requested = true;
        true
    }
    pub fn take_close(&self) -> bool {
        let mut s = self.state.lock().unwrap_or_else(|e| e.into_inner());
        let pending = std::mem::take(&mut s.close_pending);
        pending
            && s.safe_paths
            && s.status
                .as_ref()
                .is_some_and(|status| close_allowed(status.phase, s.requested))
    }
}
fn status(spec: &SessionSpec) -> Option<Status> {
    let path = spec.file("status.json");
    if !regular_file(&path).ok()? {
        return None;
    }
    read_json::<Status>(&path)
        .ok()
        .filter(|s| s.valid_for(&spec.nonce))
}
fn signal(spec: &SessionSpec, name: &str) -> Option<bool> {
    let path = spec.file(name);
    match regular_file(&path) {
        Ok(false) => None,
        Ok(true) => Some(read_json::<Signal>(&path).is_ok_and(|s| s.valid_for(&spec.nonce))),
        Err(_) => Some(false),
    }
}
fn worker(
    spec: SessionSpec,
    state: Arc<Mutex<Snapshot>>,
    rx: mpsc::Receiver<Command>,
    ctx: egui::Context,
) {
    let mut ready = false;
    let mut active = !spec.probe;
    let mut requested = false;
    let mut close_seen = false;
    let mut activate_seen = false;
    let mut error = None;
    loop {
        let command = match rx.recv_timeout(POLL) {
            Ok(c) => Some(c),
            Err(mpsc::RecvTimeoutError::Disconnected) => break,
            Err(mpsc::RecvTimeoutError::Timeout) => None,
        };
        let safe = spec.current_paths_valid();
        let current = if safe { status(&spec) } else { None };
        if let Some(command) = command {
            match command {
                Command::FirstFrame => {
                    if safe && spec.probe && !ready {
                        let event = Ready {
                            schema: SCHEMA,
                            nonce: spec.nonce.clone(),
                            pid: std::process::id(),
                            version: CURRENT_VERSION.into(),
                        };
                        if write_once(&spec.file("ready.json"), &event).is_ok() {
                            ready = true;
                        } else {
                            error = Some(ErrorCode::Io);
                        }
                    } else if !ready {
                        error = Some(ErrorCode::Unavailable);
                    }
                }
                Command::Install(version) => {
                    if safe
                        && active
                        && !requested
                        && valid_version(&version)
                        && current
                            .as_ref()
                            .is_some_and(|s| matches!(s.phase, Phase::Idle | Phase::Active))
                    {
                        let request = Request {
                            schema: SCHEMA,
                            nonce: spec.nonce.clone(),
                            version,
                        };
                        if write_once(&spec.file("request.json"), &request).is_ok() {
                            requested = true;
                        } else {
                            error = Some(ErrorCode::Io);
                        }
                    } else {
                        error = Some(ErrorCode::Busy);
                    }
                }
                Command::Cancel => {
                    if safe
                        && requested
                        && current.as_ref().is_some_and(|s| cancel_allowed(s.phase))
                    {
                        let event = Signal {
                            schema: SCHEMA,
                            nonce: spec.nonce.clone(),
                        };
                        if write_once(&spec.file("cancel.json"), &event).is_err() {
                            error = Some(ErrorCode::Io);
                        }
                    } else {
                        error = Some(ErrorCode::Busy);
                    }
                }
            }
        }
        if safe
            && spec.probe
            && !activate_seen
            && !active
            && let Some(ok) = signal(&spec, "command-activate.json")
        {
            activate_seen = true;
            if ok && status(&spec).is_some_and(|s| activate_allowed(s.phase, ready, spec.probe)) {
                active = true;
            } else {
                error = Some(ErrorCode::InvalidVersion);
            }
        }
        let mut close = false;
        if safe
            && active
            && !close_seen
            && let Some(ok) = signal(&spec, "command-close.json")
        {
            close_seen = true;
            close = ok && status(&spec).is_some_and(|s| close_allowed(s.phase, requested));
        }
        let final_status = if safe { status(&spec) } else { None };
        let mut snap = state.lock().unwrap_or_else(|e| e.into_inner());
        let before = snap.clone();
        snap.safe_paths = safe;
        snap.status = final_status;
        snap.active = active;
        snap.error = if safe {
            error
        } else {
            Some(ErrorCode::Unavailable)
        };
        if close {
            snap.close_pending = true;
        }
        if *snap != before {
            ctx.request_repaint();
        }
        // If a file or directory was replaced, never re-enable this session's
        // write capability after observation. A fresh manager launch is needed.
        if !safe {
            break;
        }
    }
}

pub fn phase_text(phase: Phase) -> &'static str {
    match phase {
        Phase::Idle => tr("Manager ready.", "Менеджер готов."),
        Phase::Checking => tr(
            "Checking exact official release…",
            "Проверка точного официального релиза…",
        ),
        Phase::Downloading => tr("Downloading update…", "Загрузка обновления…"),
        Phase::Verifying => tr(
            "Verifying SHA-256 and official provenance…",
            "Проверка SHA-256 и официального происхождения…",
        ),
        Phase::Preparing => tr(
            "Preparing isolated version…",
            "Подготовка изолированной версии…",
        ),
        Phase::WaitingForShutdown => tr(
            "Waiting for desktop to close safely…",
            "Ожидание безопасного закрытия клиента…",
        ),
        Phase::Probing => tr("Checking new version…", "Проверка новой версии…"),
        Phase::Active => tr("Desktop version active.", "Версия клиента активна."),
        Phase::Cancelled => tr(
            "Cancelled; no new version installed.",
            "Отменено; новая версия не установлена.",
        ),
        Phase::Error => tr(
            "Manager could not finish the update.",
            "Менеджер не смог завершить обновление.",
        ),
    }
}
pub fn error_text(error: ErrorCode) -> &'static str {
    match error {
        ErrorCode::Unavailable => tr(
            "The private manager session is unavailable.",
            "Закрытая сессия менеджера недоступна.",
        ),
        ErrorCode::InvalidVersion => tr(
            "Version or session validation failed.",
            "Версия или сессия не прошла проверку.",
        ),
        ErrorCode::Network => tr(
            "Could not reach the official release service.",
            "Не удалось связаться с официальным сервисом релизов.",
        ),
        ErrorCode::Integrity => tr(
            "Archive integrity verification failed.",
            "Ошибка проверки целостности архива.",
        ),
        ErrorCode::Provenance => tr(
            "Official release provenance verification failed.",
            "Ошибка проверки официального происхождения релиза.",
        ),
        ErrorCode::Cancelled => tr("Update cancelled.", "Обновление отменено."),
        ErrorCode::Io => tr(
            "Could not safely access the manager mailbox.",
            "Не удалось безопасно обратиться к менеджеру.",
        ),
        ErrorCode::Busy => tr(
            "The manager is busy or the operation is no longer available.",
            "Менеджер занят или операция уже недоступна.",
        ),
        ErrorCode::Rollback => tr(
            "Update failed; manager rollback/recovery required.",
            "Ошибка обновления; требуется откат или восстановление менеджером.",
        ),
        ErrorCode::Unsupported => tr(
            "This managed update is unsupported.",
            "Это управляемое обновление не поддерживается.",
        ),
        ErrorCode::Unknown => tr(
            "Unknown managed update error.",
            "Неизвестная ошибка обновления.",
        ),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    struct TestRoot(PathBuf);
    impl TestRoot {
        fn new() -> Self {
            let p = std::env::temp_dir().join(format!(
                "relayhush-managed-ui-test-{}",
                relayhush_managed_protocol::new_nonce()
            ));
            fs::create_dir(&p).unwrap();
            Self(p)
        }
    }
    impl Drop for TestRoot {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    #[cfg(windows)]
    #[test]
    fn generation_writer_lock_is_exclusive_and_rejects_hardlinks() {
        let (_root, spec) = fixture(false);
        let path = spec.prefs_path().with_file_name("desktop.lock");
        let lock = spec.acquire_writer_lock().unwrap();
        assert!(spec.acquire_writer_lock().is_err());
        drop(lock);
        let lock = spec.acquire_writer_lock().unwrap();
        drop(lock);
        fs::hard_link(&path, path.with_file_name("other.lock")).unwrap();
        assert!(spec.acquire_writer_lock().is_err());
    }

    #[test]
    fn env_validation_binds_exact_session_and_pref_generation() {
        let t = TestRoot::new();
        let root = t.0.canonicalize().unwrap();
        let nonce = "0123456789abcdef0123456789abcdef";
        let mailbox = root.join("sessions").join(nonce);
        let prefs = root.join("prefs").join(nonce).join("app.ron");
        std::fs::create_dir_all(&mailbox).unwrap();
        std::fs::create_dir_all(prefs.parent().unwrap()).unwrap();
        assert!(validate(&root, &mailbox, &prefs, nonce, "1").is_ok());
        assert!(validate(&root, &mailbox, &prefs, nonce, "0").is_ok());
        assert!(validate(&root, &mailbox, &prefs, "bad", "0").is_err());
        assert!(validate(&root, &mailbox, &prefs, nonce, "true").is_err());
        assert!(validate(&root, &root.join("sessions"), &prefs, nonce, "0").is_err());
        assert!(validate(&root, &mailbox, &root.join("app.ron"), nonce, "0").is_err());
        assert!(
            validate(
                &root,
                &mailbox,
                &prefs.with_file_name("other.ron"),
                nonce,
                "0"
            )
            .is_err()
        );
        fs::write(&prefs, b"{}").unwrap();
        assert!(validate(&root, &mailbox, &prefs, nonce, "0").is_ok());
        let link = prefs.with_file_name("hardlink.ron");
        fs::hard_link(&prefs, &link).unwrap();
        assert!(validate(&root, &mailbox, &prefs, nonce, "0").is_err());
    }

    #[test]
    fn command_phase_gates_are_fail_closed() {
        assert!(cancel_allowed(Phase::Checking));
        assert!(cancel_allowed(Phase::Downloading));
        assert!(cancel_allowed(Phase::Verifying));
        assert!(cancel_allowed(Phase::Preparing));
        assert!(!cancel_allowed(Phase::WaitingForShutdown));
        assert!(!cancel_allowed(Phase::Probing));
        assert!(!cancel_allowed(Phase::Active));
        assert!(close_allowed(Phase::WaitingForShutdown, true));
        assert!(!close_allowed(Phase::Active, true));
        assert!(!close_allowed(Phase::WaitingForShutdown, false));
        assert!(activate_allowed(Phase::Probing, true, true));
        assert!(activate_allowed(Phase::Active, true, true));
        assert!(!activate_allowed(Phase::Probing, false, true));
        assert!(!activate_allowed(Phase::Idle, true, true));
        assert!(!activate_allowed(Phase::Active, true, false));
    }
    fn fixture(probe: bool) -> (TestRoot, SessionSpec) {
        let t = TestRoot::new();
        let root = t.0.canonicalize().unwrap();
        let nonce = relayhush_managed_protocol::new_nonce();
        let mailbox = root.join("sessions").join(&nonce);
        let prefs = root.join("prefs").join(&nonce).join("app.ron");
        fs::create_dir_all(&mailbox).unwrap();
        fs::create_dir_all(prefs.parent().unwrap()).unwrap();
        let spec = validate(
            &root,
            &mailbox,
            &prefs,
            &nonce,
            if probe { "1" } else { "0" },
        )
        .unwrap();
        (t, spec)
    }
    fn set_phase(spec: &SessionSpec, phase: Phase) {
        let value = Status {
            schema: SCHEMA,
            nonce: spec.nonce.clone(),
            phase,
            received: 0,
            total: if phase == Phase::Downloading { 100 } else { 0 },
            error: None,
        };
        relayhush_managed_protocol::write_status(&spec.file("status.json"), &value).unwrap();
    }
    fn command(spec: &SessionSpec, name: &str, nonce: &str) {
        write_once(
            &spec.file(name),
            &Signal {
                schema: SCHEMA,
                nonce: nonce.into(),
            },
        )
        .unwrap();
    }
    fn wait_until(mut predicate: impl FnMut() -> bool) {
        let deadline = std::time::Instant::now() + Duration::from_secs(5);
        while !predicate() {
            assert!(
                std::time::Instant::now() < deadline,
                "managed mailbox timed out"
            );
            std::thread::sleep(Duration::from_millis(20));
        }
    }
    #[test]
    fn actual_probe_ready_first_frame_then_nonce_bound_activation() {
        let (_root, spec) = fixture(true);
        set_phase(&spec, Phase::Probing);
        let handle = ManagedHandle::start(spec.clone(), egui::Context::default()).unwrap();
        assert!(!handle.snapshot().active);
        assert!(!spec.file("ready.json").exists());
        assert!(!handle.install("0.1.0-alpha.3"));
        handle.first_probe_frame();
        wait_until(|| {
            read_json::<Ready>(&spec.file("ready.json")).is_ok_and(|r| {
                r.valid_for(&spec.nonce)
                    && r.pid == std::process::id()
                    && r.version == CURRENT_VERSION
            })
        });
        assert!(!handle.snapshot().active);
        command(&spec, "command-activate.json", &spec.nonce);
        wait_until(|| handle.snapshot().active);
    }
    #[test]
    fn wrong_nonce_never_activates_probe() {
        let (_root, spec) = fixture(true);
        set_phase(&spec, Phase::Probing);
        let handle = ManagedHandle::start(spec.clone(), egui::Context::default()).unwrap();
        handle.first_probe_frame();
        wait_until(|| read_json::<Ready>(&spec.file("ready.json")).is_ok());
        command(
            &spec,
            "command-activate.json",
            &relayhush_managed_protocol::new_nonce(),
        );
        wait_until(|| handle.snapshot().error.is_some());
        assert!(!handle.snapshot().active);
    }
    #[test]
    fn request_cancel_and_stale_close_are_bound_to_actual_phase() {
        let (_root, spec) = fixture(false);
        set_phase(&spec, Phase::Idle);
        let handle = ManagedHandle::start(spec.clone(), egui::Context::default()).unwrap();
        wait_until(|| handle.snapshot().may_install());
        assert!(handle.install("0.1.0-alpha.3"));
        assert!(!handle.install("0.1.0-alpha.4"));
        wait_until(|| {
            read_json::<Request>(&spec.file("request.json"))
                .is_ok_and(|r| r.valid_for(&spec.nonce) && r.version == "0.1.0-alpha.3")
        });
        set_phase(&spec, Phase::Downloading);
        wait_until(|| handle.snapshot().may_cancel());
        assert!(handle.cancel());
        wait_until(|| {
            read_json::<Signal>(&spec.file("cancel.json")).is_ok_and(|r| r.valid_for(&spec.nonce))
        });
        // A close command in the wrong phase is observed and consumed, not
        // retained until a different later phase happens to authorize it.
        command(&spec, "command-close.json", &spec.nonce);
        std::thread::sleep(POLL * 3);
        assert!(!handle.take_close());
        set_phase(&spec, Phase::WaitingForShutdown);
        wait_until(|| {
            handle
                .snapshot()
                .status
                .is_some_and(|s| s.phase == Phase::WaitingForShutdown)
        });
        std::thread::sleep(POLL * 2);
        assert!(!handle.take_close());
    }
    #[test]
    fn valid_close_command_is_consumed_once() {
        let (_root, spec) = fixture(false);
        set_phase(&spec, Phase::Idle);
        let handle = ManagedHandle::start(spec.clone(), egui::Context::default()).unwrap();
        wait_until(|| handle.snapshot().may_install());
        assert!(handle.install("0.1.0-alpha.3"));
        wait_until(|| read_json::<Request>(&spec.file("request.json")).is_ok());
        set_phase(&spec, Phase::WaitingForShutdown);
        command(&spec, "command-close.json", &spec.nonce);
        wait_until(|| handle.take_close());
        std::thread::sleep(POLL * 2);
        assert!(!handle.take_close());
    }
}
