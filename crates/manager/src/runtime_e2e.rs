//! Explicitly ignored hosted Windows-only lifecycle fixture. Synthetic opt-out; no intended external traffic,
//! no production unsigned-install path, no unrelated process control or user data.
use super::*;
use relayhush_managed_protocol::valid_nonce;
use serde::Deserialize;
use std::{
    collections::{HashMap, HashSet},
    io::{BufRead, BufReader, Read, Write},
    net::{SocketAddr, TcpStream},
    os::windows::fs::{MetadataExt, OpenOptionsExt},
    process::ExitStatus,
};
use windows_sys::Win32::{
    Foundation::{HWND, LPARAM},
    UI::WindowsAndMessaging::{
        EnumWindows, GetWindowThreadProcessId, IsWindowVisible, PostMessageW, WM_CLOSE,
    },
};

const OLD_VERSION: &str = "0.1.0-alpha.2";
const GOOD_VERSION: &str = "0.1.0-alpha.3";
const BAD_MANIFEST_VERSION: &str = "0.1.0-alpha.4";
const BAD_COMPILED_VERSION: &str = GOOD_VERSION;
const SEED: &[u8] =
    br#"{"relayhush-preferences-v1":"(language:Russian,check_updates_on_startup:false)"}"#;
const STARTUP_DEADLINE: Duration = Duration::from_secs(30);
const SERVER_STARTUP_DEADLINE: Duration = Duration::from_secs(20);

const DIAGNOSTIC_LIMIT: u64 = 32 * 1024;
pub(super) fn hosted_enabled() -> bool {
    std::env::var("GITHUB_ACTIONS").as_deref() == Ok("true")
        && std::env::var("RELAYHUSH_MANAGED_E2E_ALLOWED").as_deref() == Ok("1")
}
/// Private disposable fixture mailbox only; cap written data and drain the
/// rest so a verbose renderer cannot block the owned child on a full pipe.
pub(super) fn prepare_diagnostics(mailbox: &Path) -> ResultCode<(PathBuf, File)> {
    assert_hosted();
    let path = mailbox.join("fixture-stderr.log");
    let file = fs::OpenOptions::new()
        .create_new(true)
        .write(true)
        .open(&path)
        .map_err(|_| ErrorCode::Io)?;
    Ok((path, file))
}
pub(super) fn drain_diagnostics(child: &mut Child, mut file: File) -> ResultCode<()> {
    assert_hosted();
    let mut pipe = child.stderr.take().ok_or(ErrorCode::Io)?;
    thread::Builder::new()
        .name("managed-fixture-stderr".into())
        .spawn(move || {
            let mut remaining = DIAGNOSTIC_LIMIT as usize;
            let mut buffer = [0u8; 4096];
            while let Ok(count) = pipe.read(&mut buffer) {
                if count == 0 {
                    break;
                }
                let count = count.min(remaining);
                if count > 0 {
                    if file.write_all(&buffer[..count]).is_err() {
                        remaining = 0;
                    } else {
                        remaining -= count;
                        let _ = file.flush();
                    }
                }
            }
        })
        .map_err(|_| ErrorCode::Io)?;
    Ok(())
}
pub(super) fn report_diagnostics(path: &Path, child: &mut Child, context: &'static str) {
    assert_hosted();
    let mut bytes = Vec::new();
    if let Ok(file) = File::open(path) {
        let _ = file.take(DIAGNOSTIC_LIMIT).read_to_end(&mut bytes);
    }
    let text = String::from_utf8_lossy(&bytes).to_ascii_lowercase();
    let category = if ["glutin", "opengl", "wgl", "renderer", "graphics context"]
        .iter()
        .any(|needle| text.contains(needle))
    {
        "GUI_RENDERER"
    } else if ["winit", "window", "event loop", "display", "surface"]
        .iter()
        .any(|needle| text.contains(needle))
    {
        "GUI_WINDOW_INIT"
    } else if [
        "managed desktop session",
        "permission denied",
        "sharing violation",
        "appcreation",
    ]
    .iter()
    .any(|needle| text.contains(needle))
    {
        "MANAGED_SESSION"
    } else {
        "OTHER_OR_EMPTY"
    };
    let code = child
        .try_wait()
        .ok()
        .flatten()
        .and_then(|status| status.code());
    // Never print raw diagnostic content, paths, or credentials.
    eprintln!(
        "MANAGED_DESKTOP_E2E_GUI_DIAGNOSTIC context={context} category={category} exit_code={code:?}"
    );
}

fn assert_hosted() {
    assert_eq!(
        std::env::var("GITHUB_ACTIONS").as_deref(),
        Ok("true"),
        "E2E_HOSTED_GUARD"
    );
    assert_eq!(
        std::env::var("RELAYHUSH_MANAGED_E2E_ALLOWED").as_deref(),
        Ok("1"),
        "E2E_EXPLICIT_GUARD"
    );
}
fn fixture(prefix: &str, version: &str) -> FixtureStage {
    let path = PathBuf::from(
        std::env::var_os(format!("RELAYHUSH_E2E_{prefix}_ZIP")).expect("E2E_MISSING_ZIP"),
    );
    let digest =
        std::env::var(format!("RELAYHUSH_E2E_{prefix}_SHA256")).expect("E2E_MISSING_SHA256");
    assert!(path.is_absolute(), "E2E_ZIP_NOT_ABSOLUTE");
    assert!(
        digest.len() == 64
            && digest
                .bytes()
                .all(|b| b.is_ascii_digit() || matches!(b, b'a'..=b'f')),
        "E2E_BAD_SHA256"
    );
    FixtureStage {
        path,
        version: version.into(),
        digest,
    }
}
fn regular_no_reparse(path: &Path) -> bool {
    fs::symlink_metadata(path).is_ok_and(|m| {
        m.is_file() && !m.file_type().is_symlink() && m.file_attributes() & 0x400 == 0
    })
}
fn ordinary_dir(path: &Path) -> bool {
    fs::symlink_metadata(path).is_ok_and(|m| {
        m.is_dir() && !m.file_type().is_symlink() && m.file_attributes() & 0x400 == 0
    })
}
struct FreshRootCleanup {
    root: Option<(PathBuf, PathBuf, crate::fs_guard::Identity)>,
}
impl FreshRootCleanup {
    const fn new() -> Self {
        Self { root: None }
    }
    fn remember(&mut self, root: &Path) {
        let nonce = root
            .file_name()
            .and_then(|n| n.to_str())
            .expect("E2E_ROOT_ID");
        assert!(valid_nonce(nonce), "E2E_ROOT_ID");
        let parent = root.parent().expect("E2E_ROOT_PARENT");
        assert_eq!(
            parent.file_name().and_then(|n| n.to_str()),
            Some("Managed"),
            "E2E_ROOT_PARENT"
        );
        assert_eq!(
            parent
                .parent()
                .and_then(Path::file_name)
                .and_then(|n| n.to_str()),
            Some("Relayhush"),
            "E2E_ROOT_SCOPE"
        );
        assert!(
            root.is_absolute() && ordinary_dir(root),
            "E2E_ROOT_NOT_ORDINARY"
        );
        self.root = Some((
            root.to_owned(),
            root.canonicalize().expect("E2E_ROOT_CANONICAL"),
            crate::fs_guard::Guard::new(root)
                .and_then(|g| g.id())
                .expect("E2E_ROOT_FILE_ID"),
        ));
    }
    fn cleanup(&mut self) -> bool {
        let Some((root, canonical, identity)) = self.root.as_ref() else {
            return true;
        };
        let deadline = Instant::now() + Duration::from_secs(8);
        loop {
            match fs::symlink_metadata(root) {
                Err(e) if e.kind() == ErrorKind::NotFound => {
                    self.root = None;
                    return true;
                }
                Ok(_)
                    if ordinary_dir(root)
                        && root.canonicalize().is_ok_and(|p| &p == canonical)
                        && crate::fs_guard::Guard::new(root)
                            .and_then(|g| g.id())
                            .is_ok_and(|id| &id == identity) => {}
                _ => return false,
            }
            // Only the freshly allocated, remembered canonical UUID root.
            if fs::remove_dir_all(root).is_ok() {
                self.root = None;
                return true;
            }
            if Instant::now() >= deadline {
                return false;
            }
            thread::sleep(POLL);
        }
    }
}
impl Drop for FreshRootCleanup {
    fn drop(&mut self) {
        let _ = self.cleanup();
    }
}

/// Test-owned process handle, never PID lookup/kill-by-name. A failed fixture
/// still tears down its own manager or harmless synthetic server.
struct OwnedProcess {
    child: Child,
}
impl OwnedProcess {
    fn spawn(command: &mut Command) -> Self {
        Self {
            child: command.spawn().expect("E2E_SPAWN_OWN_PROCESS"),
        }
    }
    fn alive(&mut self) -> bool {
        self.child
            .try_wait()
            .expect("E2E_QUERY_OWN_CHILD")
            .is_none()
    }
    fn kill_and_wait(&mut self) {
        if self.alive() {
            self.child.kill().expect("E2E_STOP_OWN_CHILD");
        }
        wait_exit(&mut self.child, Duration::from_secs(10)).expect("E2E_OWN_CHILD_EXIT_TIMEOUT");
    }
}
impl Drop for OwnedProcess {
    fn drop(&mut self) {
        if matches!(self.child.try_wait(), Ok(None)) {
            let _ = self.child.kill();
            let _ = wait_exit(&mut self.child, Duration::from_secs(5));
        }
    }
}
fn wait_exit(child: &mut Child, timeout: Duration) -> ResultCode<ExitStatus> {
    let deadline = Instant::now() + timeout;
    loop {
        if let Some(status) = child.try_wait().map_err(|_| ErrorCode::Io)? {
            return Ok(status);
        }
        if Instant::now() >= deadline {
            return Err(ErrorCode::Busy);
        }
        thread::sleep(POLL);
    }
}
#[repr(C)]
struct WindowSearch {
    pid: u32,
    found: HWND,
}
unsafe extern "system" fn own_visible_window(hwnd: HWND, lparam: LPARAM) -> i32 {
    // SAFETY: EnumWindows runs synchronously; caller passes live mutable stack
    // context. Only an HWND belonging to the exact owned PID is accepted.
    let search = unsafe { &mut *(lparam as *mut WindowSearch) };
    let mut pid = 0;
    let tid = unsafe { GetWindowThreadProcessId(hwnd, &mut pid) };
    if tid != 0 && pid == search.pid && unsafe { IsWindowVisible(hwnd) } != 0 {
        search.found = hwnd;
        return 0;
    }
    1
}
fn wait_owned_visible_window(child: &mut Child) -> ResultCode<HWND> {
    let deadline = Instant::now() + STARTUP_DEADLINE;
    let pid = child.id();
    loop {
        if child.try_wait().map_err(|_| ErrorCode::Io)?.is_some() {
            return Err(ErrorCode::Rollback);
        }
        let mut search = WindowSearch {
            pid,
            found: std::ptr::null_mut(),
        };
        // SAFETY: callback context lives until synchronous enumeration returns.
        unsafe {
            EnumWindows(
                Some(own_visible_window),
                (&mut search as *mut WindowSearch) as LPARAM,
            )
        };
        if !search.found.is_null() {
            let mut actual_pid = 0;
            if unsafe { GetWindowThreadProcessId(search.found, &mut actual_pid) } != 0
                && actual_pid == pid
                && child.try_wait().map_err(|_| ErrorCode::Io)?.is_none()
            {
                return Ok(search.found);
            }
        }
        if Instant::now() >= deadline {
            return Err(ErrorCode::Busy);
        }
        thread::sleep(POLL);
    }
}
/// Approved fixture-only normal window close; no production IPC bypass. The
/// manager already wrote its real command-close signal/status, but the
/// synthetic unsigned fixture cannot have requested an official update in UI.
pub(super) fn graceful_close_owned(child: &mut Child) -> ResultCode<()> {
    assert_hosted();
    let hwnd = wait_owned_visible_window(child)?;
    let mut actual_pid = 0;
    // SAFETY: recheck visible HWND belongs to the exact still-live Child
    // before posting normal WM_CLOSE; no unknown process or title searched.
    if unsafe { GetWindowThreadProcessId(hwnd, &mut actual_pid) } == 0
        || actual_pid != child.id()
        || child.try_wait().map_err(|_| ErrorCode::Io)?.is_some()
    {
        return Err(ErrorCode::Rollback);
    }
    if unsafe { PostMessageW(hwnd, WM_CLOSE, 0, 0) } == 0 {
        return Err(ErrorCode::Io);
    }
    Ok(())
}
fn close_and_reap(session: &mut ChildSession) {
    if let Err(error) = graceful_close_owned(&mut session.process) {
        session.fixture_report("GUI_NATIVE_CLOSE_FAILED");
        panic!("E2E_GUI_NATIVE_CLOSE_FAILED: {error:?}");
    }
    assert!(
        wait_exit(&mut session.process, CLOSE_TIMEOUT)
            .expect("E2E_GUI_EXIT_TIMEOUT")
            .success(),
        "E2E_GUI_EXIT_FAILED"
    );
}

fn writer_lock_held(prefs: &Path) -> bool {
    let lock = prefs.with_file_name("desktop.lock");
    if !regular_no_reparse(&lock) {
        return false;
    }
    let opened = fs::OpenOptions::new()
        .read(true)
        .write(true)
        .share_mode(0)
        .custom_flags(0x0020_0000)
        .open(lock);
    matches!(opened,Err(ref e) if e.raw_os_error()==Some(32))
}
fn wait_writer_release(prefs: &Path) {
    let lock = prefs.with_file_name("desktop.lock");
    let deadline = Instant::now() + STARTUP_DEADLINE;
    loop {
        if regular_no_reparse(&lock)
            && fs::OpenOptions::new()
                .read(true)
                .write(true)
                .share_mode(0)
                .custom_flags(0x0020_0000)
                .open(&lock)
                .is_ok()
        {
            return;
        }
        assert!(Instant::now() < deadline, "E2E_WRITER_JOB_TEARDOWN_TIMEOUT");
        thread::sleep(POLL);
    }
}
fn session_paths(root: &Path) -> HashSet<PathBuf> {
    fs::read_dir(root.join("sessions"))
        .expect("E2E_SESSIONS_ENUM")
        .map(|entry| {
            let p = entry.expect("E2E_SESSION_ENTRY").path();
            assert!(
                p.file_name()
                    .and_then(|n| n.to_str())
                    .is_some_and(valid_nonce)
                    && ordinary_dir(&p),
                "E2E_SESSION_SCOPE"
            );
            p
        })
        .collect()
}
fn actual_stable_manager_boot_and_crash(root: &Path, prefs: &Path) -> String {
    let previous = session_paths(root);
    let mut command = Command::new(root.join(MANAGER_NAME));
    command
        .current_dir(root)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    let mut manager = OwnedProcess::spawn(&mut command);
    let deadline = Instant::now() + STARTUP_DEADLINE;
    let nonce = loop {
        assert!(manager.alive(), "E2E_STABLE_MANAGER_DIED");
        let fresh: Vec<PathBuf> = session_paths(root).difference(&previous).cloned().collect();
        assert!(fresh.len() <= 1, "E2E_STABLE_MANAGER_MULTIPLE_SESSIONS");
        if let Some(path) = fresh.first() {
            let nonce = path.file_name().unwrap().to_str().unwrap();
            if read_json::<Status>(&path.join("status.json"))
                .is_ok_and(|status| status.valid_for(nonce) && status.phase == Phase::Idle)
                && writer_lock_held(prefs)
            {
                break nonce.to_owned();
            }
        }
        assert!(
            Instant::now() < deadline,
            "E2E_STABLE_MANAGER_WRITER_NOT_OBSERVED"
        );
        thread::sleep(POLL);
    };
    // Intentionally terminate only the owned manager handle to test its
    // production Job teardown; this is a crash/restart check, not graceful UI exit.
    manager.kill_and_wait();
    wait_writer_release(prefs);
    nonce
}
fn wait_normal_desktop(session: &mut ChildSession, prefs: &Path) {
    if let Err(error) = wait_owned_visible_window(&mut session.process) {
        session.fixture_report("NORMAL_GUI_NOT_VISIBLE");
        panic!("E2E_NORMAL_GUI_NOT_VISIBLE: {error:?}");
    }
    assert!(writer_lock_held(prefs), "E2E_NORMAL_WRITER_NOT_HELD");
}

#[derive(Deserialize)]
struct SelectedPreferences {
    language: StringRepr,
    check_updates_on_startup: bool,
}
#[derive(Deserialize, Debug, PartialEq, Eq)]
enum StringRepr {
    English,
    Russian,
}
fn canonical_preferences(bytes: &[u8]) -> bool {
    let Ok(storage) = ron::de::from_bytes::<HashMap<String, String>>(bytes) else {
        return false;
    };
    let Some(value) = storage.get("relayhush-preferences-v1") else {
        return false;
    };
    let Ok(selected) = ron::from_str::<SelectedPreferences>(value) else {
        return false;
    };
    selected.language == StringRepr::Russian
        && !selected.check_updates_on_startup
        && value.contains("hotkeys:")
        && value.contains("dark_theme:")
        && value.contains("hud_enabled:")
        && !value.contains("session_token")
}
fn check_exact_copy(store: &ManagedStore, old: &VersionRef, new: &VersionRef) -> ResultCode<()> {
    let old_bytes = fs::read(store.prefs_path(old)).map_err(|_| ErrorCode::Io)?;
    let copied = fs::read(store.prefs_path(new)).map_err(|_| ErrorCode::Io)?;
    if old_bytes != copied || !canonical_preferences(&old_bytes) {
        return Err(ErrorCode::Integrity);
    }
    Ok(())
}
fn check_copy_and_reseed_good(
    store: &ManagedStore,
    old: &VersionRef,
    new: &VersionRef,
) -> ResultCode<()> {
    assert_hosted();
    check_exact_copy(store, old, new)?;
    // Test-only stimulus: after proving the real copy is byte-for-byte, put
    // the same selected synthetic values in a noncanonical candidate seed.
    // A successful post-activation GUI save must rewrite it to full RON. The
    // old preference generation is never modified by this hook.
    if store.prefs_path(old) == store.prefs_path(new) {
        return Err(ErrorCode::Integrity);
    }
    let destination = store.prefs_path(new);
    if !regular_no_reparse(&destination) {
        return Err(ErrorCode::Integrity);
    }
    let mut file = fs::OpenOptions::new()
        .write(true)
        .truncate(true)
        .share_mode(0)
        .custom_flags(0x0020_0000)
        .open(destination)
        .map_err(|_| ErrorCode::Io)?;
    file.write_all(SEED)
        .and_then(|_| file.sync_all())
        .map_err(|_| ErrorCode::Io)?;
    println!("MANAGED_DESKTOP_E2E_EXACT_COPY_BEFORE_SYNTHETIC_RESEED_PASS");
    Ok(())
}

fn launch_external_server(
    store: &ManagedStore,
    version: &VersionRef,
    portable: &Path,
) -> (OwnedProcess, SocketAddr) {
    let validated = store
        .validated_desktop(version)
        .expect("E2E_VALIDATE_SERVER_FIXTURE_PACKAGE");
    let source = validated
        .path()
        .parent()
        .unwrap()
        .join("relayhush-server.exe");
    let path = portable.join("relayhush-server.exe");
    assert!(regular_no_reparse(&source), "E2E_SERVER_FIXTURE_MISSING");
    fs::copy(source, &path).expect("E2E_COPY_SERVER_FIXTURE");
    drop(validated);
    let mut command = Command::new(&path);
    command
        .current_dir(portable)
        .env("RELAYHUSH_BIND", "127.0.0.1:0")
        .env("RELAYHUSH_DB", portable.join("isolated-server.sqlite"))
        .env_remove("RELAYHUSH_LIVEKIT_URL")
        .env_remove("RELAYHUSH_LIVEKIT_KEY")
        .env_remove("RELAYHUSH_LIVEKIT_SECRET")
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::piped());
    let mut child = OwnedProcess::spawn(&mut command);
    let stderr = child.child.stderr.take().expect("E2E_SERVER_STDERR");
    let (tx, rx) = mpsc::sync_channel(1);
    thread::spawn(move || {
        let mut line = String::new();
        let _ = BufReader::new(stderr).take(1024).read_line(&mut line);
        let _ = tx.send(line);
    });
    let line = rx
        .recv_timeout(SERVER_STARTUP_DEADLINE)
        .expect("E2E_SERVER_STARTUP_TIMEOUT");
    let addr: SocketAddr = line
        .trim()
        .strip_prefix("Relayhush listening locally on ")
        .expect("E2E_SERVER_STARTUP_MARKER")
        .parse()
        .expect("E2E_SERVER_LOCAL_ADDRESS");
    assert!(
        addr.ip() == std::net::IpAddr::V4(std::net::Ipv4Addr::LOCALHOST) && addr.port() != 0,
        "E2E_SERVER_SCOPE"
    );
    (child, addr)
}
fn server_health_once(addr: SocketAddr) -> bool {
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, Duration::from_secs(1)) else {
        return false;
    };
    if stream
        .set_read_timeout(Some(Duration::from_secs(1)))
        .is_err()
        || stream
            .set_write_timeout(Some(Duration::from_secs(1)))
            .is_err()
    {
        return false;
    }
    if stream
        .write_all(b"GET /health HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
        .is_err()
    {
        return false;
    }
    let mut response = String::new();
    stream.take(4096).read_to_string(&mut response).is_ok()
        && response.starts_with("HTTP/1.1 200")
        && response.contains("\"status\":\"ok\"")
}
fn assert_same_server_healthy(server: &mut OwnedProcess, addr: SocketAddr, pid: u32) {
    // Listener log can precede application initialization; wait for its own
    // health response with bounded connection/read/write timeouts and retries.
    let deadline = Instant::now() + Duration::from_secs(8);
    loop {
        assert_eq!(server.child.id(), pid, "E2E_SERVER_PID_CHANGED");
        assert!(server.alive(), "E2E_SERVER_NOT_ALIVE");
        if server_health_once(addr) {
            assert!(server.alive(), "E2E_SERVER_NOT_ALIVE");
            return;
        }
        assert!(Instant::now() < deadline, "E2E_SERVER_HEALTH_TIMEOUT");
        thread::sleep(POLL);
    }
}

#[test]
#[ignore = "explicit disposable hosted Windows GUI fixture; never run on user installations"]
fn actual_managed_desktop_lifecycle() {
    assert_hosted();
    let old_fixture = fixture("OLD", OLD_VERSION);
    let good_fixture = fixture("NEXT", GOOD_VERSION);
    let bad_fixture = fixture("BAD", BAD_MANIFEST_VERSION);
    let mut cleanup = FreshRootCleanup::new();
    let store = ManagedStore::fixture_initialize_archive(
        &old_fixture.path,
        &old_fixture.version,
        &old_fixture.digest,
    )
    .expect("E2E_INITIALIZE_ACTUAL_OLD_ARCHIVE");
    let root = store.root().to_path_buf();
    cleanup.remember(&root);
    let original = store.active().expect("E2E_INITIAL_ACTIVE");
    assert_eq!(original.version, OLD_VERSION);
    let original_prefs = store.prefs_path(&original);
    fs::write(&original_prefs, SEED).expect("E2E_SEED_INITIAL_PREFS");
    let external = tempfile::tempdir().expect("E2E_OUTSIDE_TEMP");
    let portable = external.path().join("portable");
    fs::create_dir(&portable).expect("E2E_PORTABLE_DIR");
    let sentinel = portable.join("do-not-touch.txt");
    let sentinel_bytes = b"relayhush external portable sentinel";
    fs::write(&sentinel, sentinel_bytes).expect("E2E_PORTABLE_SENTINEL");
    let dummy_db = portable.join("external.sqlite");
    {
        let connection = rusqlite::Connection::open(&dummy_db).expect("E2E_DUMMY_SQLITE");
        connection
            .execute_batch(
                "CREATE TABLE fixture(value TEXT);INSERT INTO fixture VALUES('sentinel');",
            )
            .expect("E2E_DUMMY_SQLITE_SEED");
    }
    let dummy_bytes = fs::read(&dummy_db).expect("E2E_DUMMY_SQLITE_READ");
    let (mut server, server_addr) = launch_external_server(&store, &original, &portable);
    let server_pid = server.child.id();
    assert_same_server_healthy(&mut server, server_addr, server_pid);
    // Actual synthetic server SQLite base file only, not transient WAL/SHM.
    // It may be unreadable while its own process holds it; report separately.
    let server_db_path = portable.join("isolated-server.sqlite");
    let server_db_before =
        fs::read(&server_db_path).expect("E2E_ACTUAL_SERVER_SQLITE_BASE_READ_BEFORE");
    // First exercise an actual owned desktop window with bounded test stderr
    // before launching stable manager. If the hosted graphics/session cannot
    // construct the real GUI, report that precise phase instead of only a
    // supervisor startup timeout. Synthetic preference values stay identical.
    let mut baseline_gui = ChildSession::spawn(&store, original.clone(), false)
        .expect("E2E_BASELINE_GUI_PREFLIGHT_SPAWN");
    wait_normal_desktop(&mut baseline_gui, &original_prefs);
    close_and_reap(&mut baseline_gui);
    drop(baseline_gui);
    assert!(
        canonical_preferences(
            &fs::read(&original_prefs).expect("E2E_BASELINE_GUI_PREFLIGHT_PREFS")
        ),
        "E2E_BASELINE_GUI_PREFLIGHT_SAVE"
    );
    wait_writer_release(&original_prefs);
    fs::write(&original_prefs, SEED).expect("E2E_BASELINE_GUI_PREFLIGHT_RESEED");
    println!("MANAGED_DESKTOP_E2E_ACTUAL_BASELINE_GUI_PREFLIGHT_PASS");
    drop(store);
    let first = actual_stable_manager_boot_and_crash(&root, &original_prefs);
    println!("MANAGED_DESKTOP_E2E_STABLE_BOOT_AND_JOB_TEARDOWN_PASS");
    let second = actual_stable_manager_boot_and_crash(&root, &original_prefs);
    assert_ne!(first, second, "E2E_STABLE_NONCE_REUSED");
    println!("MANAGED_DESKTOP_E2E_STABLE_RESTART_FRESH_SESSION_PASS");
    assert_same_server_healthy(&mut server, server_addr, server_pid);
    let mut store = ManagedStore::fixture_reopen_root(&root).expect("E2E_REOPEN_ACTUAL_ROOT");
    assert_eq!(store.recover().expect("E2E_RECOVER_ORIGINAL"), original);
    // No managed desktop is alive after verified job teardown. Re-seed the
    // original fixture in case a hosted GUI auto-saved during the boot lab.
    wait_writer_release(&original_prefs);
    fs::write(&original_prefs, SEED).expect("E2E_RESEED_OWN_ORIGINAL");
    let mut old =
        ChildSession::spawn(&store, original.clone(), false).expect("E2E_LAUNCH_ORIGINAL_GUI");
    wait_normal_desktop(&mut old, &original_prefs);
    let old_mailbox = old.mailbox.clone();
    let mut transaction = StoreSwap {
        store: &mut store,
        old: &mut old,
        prepared: None,
        new: None,
        candidate: None,
        close_requested: false,
        fixture: Some(good_fixture),
        fixture_native_close: true,
        fixture_after_quiesced: Some(check_copy_and_reseed_good),
    };
    let outcome = perform_swap(&mut transaction);
    assert_eq!(outcome, SwapOutcome::Active, "E2E_GOOD_ACTUAL_SWAP");
    let mut good = transaction
        .candidate
        .take()
        .expect("E2E_GOOD_CANDIDATE_MISSING");
    drop(transaction);
    assert!(!old.alive().expect("E2E_OLD_EXIT_QUERY"));
    drop(old);
    assert!(
        read_json::<Signal>(&old_mailbox.path.join("command-close.json"))
            .is_ok_and(|s| s.valid_for(&old_mailbox.nonce)),
        "E2E_PRODUCTION_CLOSE_SIGNAL_MISSING"
    );
    let old_after = fs::read(&original_prefs).expect("E2E_OLD_PREFS_AFTER_CLOSE");
    assert_ne!(old_after.as_slice(), SEED, "E2E_OLD_GUI_DID_NOT_SAVE");
    assert!(
        canonical_preferences(&old_after),
        "E2E_OLD_PREFS_NOT_CANONICAL"
    );
    let good_ref = store.active().expect("E2E_GOOD_ACTIVE");
    assert_eq!(good_ref.version, GOOD_VERSION);
    assert_ne!(good_ref.code_id, original.code_id);
    assert_ne!(good_ref.prefs_id, original.prefs_id);
    let good_prefs = store.prefs_path(&good_ref);
    let ready: Ready =
        read_json(&good.mailbox.path.join("ready.json")).expect("E2E_GOOD_READY_MISSING");
    let alive = good.alive().expect("E2E_GOOD_ALIVE");
    assert!(
        ready_matches(
            &ready,
            &good.mailbox.nonce,
            good.process.id(),
            GOOD_VERSION,
            alive
        ),
        "E2E_GOOD_READY_NOT_EXACT"
    );
    assert!(
        read_json::<Signal>(&good.mailbox.path.join("command-activate.json"))
            .is_ok_and(|s| s.valid_for(&good.mailbox.nonce)),
        "E2E_GOOD_ACTIVATE_COMMAND_MISSING"
    );
    assert!(
        read_json::<Status>(&good.mailbox.path.join("status.json"))
            .is_ok_and(|s| s.valid_for(&good.mailbox.nonce) && s.phase == Phase::Active),
        "E2E_GOOD_ACTIVE_STATUS_MISSING"
    );
    // Give the real desktop's 250ms mailbox worker time to consume activation;
    // the following required canonical rewrite is the actual Save-guard proof.
    thread::sleep(Duration::from_secs(2));
    close_and_reap(&mut good);
    drop(good);
    let good_bytes = fs::read(&good_prefs).expect("E2E_GOOD_PREFS_READ");
    assert_ne!(
        good_bytes.as_slice(),
        SEED,
        "E2E_ACTIVATED_GUI_DID_NOT_SAVE"
    );
    assert!(
        canonical_preferences(&good_bytes),
        "E2E_ACTIVATED_GUI_PREFS_WRONG"
    );
    assert_eq!(
        fs::read(&original_prefs).unwrap(),
        old_after,
        "E2E_ORIGINAL_PREFS_CHANGED_AFTER_ACTIVATION"
    );
    println!("MANAGED_DESKTOP_E2E_ACTUAL_READY_ACTIVATED_GRACEFUL_SAVE_PASS");
    assert_same_server_healthy(&mut server, server_addr, server_pid);
    let mut active =
        ChildSession::spawn(&store, good_ref.clone(), false).expect("E2E_REOPEN_GOOD_GUI");
    wait_normal_desktop(&mut active, &good_prefs);
    let sessions_before_bad = session_paths(&root);
    let active_nonce = active.mailbox.nonce.clone();
    let mut transaction = StoreSwap {
        store: &mut store,
        old: &mut active,
        prepared: None,
        new: None,
        candidate: None,
        close_requested: false,
        fixture: Some(bad_fixture),
        fixture_native_close: true,
        fixture_after_quiesced: Some(check_exact_copy),
    };
    let outcome = perform_swap(&mut transaction);
    assert_eq!(
        outcome,
        SwapOutcome::Restored(ErrorCode::Integrity),
        "E2E_WRONG_READY_NOT_ROLLED_BACK"
    );
    let bad_ref = transaction.new.clone().expect("E2E_BAD_STAGE_MISSING");
    assert_eq!(bad_ref.version, BAD_MANIFEST_VERSION);
    assert!(transaction.candidate.is_none(), "E2E_BAD_PROBE_STILL_OWNED");
    drop(transaction);
    assert_eq!(store.active().expect("E2E_ROLLBACK_ACTIVE"), good_ref);
    assert_ne!(active.mailbox.nonce, active_nonce, "E2E_GOOD_NOT_RESTARTED");
    // The bad desktop really rendered a blocked probe frame with wrong
    // compiled version; there must never be an activation command for it.
    let failed_sessions: Vec<_> = session_paths(&root)
        .difference(&sessions_before_bad)
        .filter(|&p| p != &active.mailbox.path)
        .cloned()
        .collect();
    assert_eq!(failed_sessions.len(), 1, "E2E_WRONG_READY_SESSION_COUNT");
    let failed = &failed_sessions[0];
    let nonce = failed.file_name().unwrap().to_str().unwrap();
    let bad_ready: Ready = read_json(&failed.join("ready.json")).expect("E2E_WRONG_READY_MISSING");
    assert!(
        bad_ready.valid_for(nonce)
            && bad_ready.version == BAD_COMPILED_VERSION
            && bad_ready.version != BAD_MANIFEST_VERSION,
        "E2E_WRONG_READY_UNEXPECTED"
    );
    assert!(
        !failed.join("command-activate.json").exists(),
        "E2E_WRONG_READY_WAS_ACTIVATED"
    );
    wait_normal_desktop(&mut active, &good_prefs);
    let copied_bad_prefs = fs::read(store.prefs_path(&bad_ref)).expect("E2E_BAD_PREFS_READ");
    let previously_active = fs::read(&good_prefs).expect("E2E_GOOD_PREFS_AFTER_ROLLBACK");
    assert_eq!(
        copied_bad_prefs, previously_active,
        "E2E_UNEXPOSED_PROBE_PREFS_CHANGED"
    );
    assert!(canonical_preferences(&previously_active));
    close_and_reap(&mut active);
    drop(active);
    assert_eq!(store.active().expect("E2E_FINAL_ACTIVE"), good_ref);
    assert_eq!(fs::read(&original_prefs).unwrap(), old_after);
    assert!(canonical_preferences(&fs::read(&good_prefs).unwrap()));
    println!("MANAGED_DESKTOP_E2E_WRONG_READY_ROLLBACK_RESTART_PASS");
    assert_same_server_healthy(&mut server, server_addr, server_pid);
    assert_eq!(fs::read(&sentinel).unwrap().as_slice(), sentinel_bytes);
    assert_eq!(fs::read(&dummy_db).unwrap(), dummy_bytes);
    let server_db_after =
        fs::read(&server_db_path).expect("E2E_ACTUAL_SERVER_SQLITE_BASE_READ_AFTER");
    assert_eq!(
        server_db_before, server_db_after,
        "E2E_ACTUAL_SERVER_SQLITE_BASE_CHANGED"
    );
    println!("MANAGED_DESKTOP_E2E_ACTUAL_SERVER_SQLITE_BASE_BYTES_PASS");
    println!("MANAGED_DESKTOP_E2E_EXTERNAL_SERVER_AND_SENTINELS_UNTOUCHED_PASS");
    server.kill_and_wait();
    drop(server);
    drop(store);
    external
        .close()
        .expect("E2E_OUTSIDE_OWN_TEMP_CLEANUP_FAILED");
    assert!(cleanup.cleanup(), "E2E_OWN_MANAGED_ROOT_CLEANUP_FAILED");
    println!("MANAGED_DESKTOP_E2E_PASS");
}
