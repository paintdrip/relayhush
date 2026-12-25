use crate::fs_guard::{self, Guard, Identity};
use rusqlite::{Connection, params};
use semver::Version;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::{
    fmt,
    fs::{self, File, OpenOptions},
    io::{Read, Write},
    path::{Path, PathBuf},
};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum StoreError {
    Unsupported,
    UnsafePath,
    Io,
    InvalidPackage,
    InvalidState,
    Busy,
    Downgrade,
    PotentiallyExposed,
}
impl fmt::Display for StoreError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(match self {
            Self::Unsupported => "Managed installation is unsupported here",
            Self::UnsafePath => "Managed path is not a trusted ordinary local path",
            Self::Io => "Managed storage operation failed",
            Self::InvalidPackage => "Managed package rejected",
            Self::InvalidState => "Managed transaction state rejected",
            Self::Busy => "Managed installation is already in use",
            Self::Downgrade => "Version is not newer than the exposed version",
            Self::PotentiallyExposed => {
                "Update may already have exposed new preferences; rollback requires review"
            }
        })
    }
}
impl std::error::Error for StoreError {}
impl From<std::io::Error> for StoreError {
    fn from(_: std::io::Error) -> Self {
        Self::Io
    }
}
impl From<rusqlite::Error> for StoreError {
    fn from(_: rusqlite::Error) -> Self {
        Self::InvalidState
    }
}
impl From<serde_json::Error> for StoreError {
    fn from(_: serde_json::Error) -> Self {
        Self::InvalidState
    }
}
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct VersionRef {
    pub version: String,
    pub digest: String,
    pub code_id: String,
    pub prefs_id: String,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
enum Phase {
    Prepared,
    Quiesced,
    Probing,
    CommittedUnexposed,
    ActivationIntent,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Pending {
    old: VersionRef,
    new: VersionRef,
    phase: Phase,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Journal {
    active: VersionRef,
    highest: String,
    pending: Option<Pending>,
}
#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Marker {
    schema: u32,
    id: String,
    identity: Identity,
    manager_digest: String,
}
const MAX_PREFS: u64 = 4 * 1024 * 1024;
const MANAGER: &str = "relayhush-manager.exe";
const DESKTOP: &str = "relayhush-desktop.exe";
const CONTROL: &str = "control.sqlite";
const MARKER: &str = "managed-root.json";

fn nonce() -> String {
    relayhush_managed_protocol::new_nonce()
}
fn hex(s: &str, n: usize) -> bool {
    s.len() == n
        && s.bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}
fn version(s: &str) -> Result<Version, StoreError> {
    let v = Version::parse(s).map_err(|_| StoreError::InvalidState)?;
    if v.build.is_empty()
        && v.pre
            .as_str()
            .strip_prefix("alpha.")
            .is_some_and(|n| !n.is_empty() && n.bytes().all(|c| c.is_ascii_digit()))
    {
        Ok(v)
    } else {
        Err(StoreError::InvalidState)
    }
}
fn valid_ref(v: &VersionRef) -> Result<(), StoreError> {
    version(&v.version)?;
    if !hex(&v.digest, 64) || !hex(&v.code_id, 32) || !hex(&v.prefs_id, 32) {
        return Err(StoreError::InvalidState);
    }
    Ok(())
}
impl Journal {
    fn validate(&self) -> Result<(), StoreError> {
        valid_ref(&self.active)?;
        let highest = version(&self.highest)?;
        if let Some(p) = &self.pending {
            valid_ref(&p.old)?;
            valid_ref(&p.new)?;
            if p.old.code_id == p.new.code_id
                || p.old.prefs_id == p.new.prefs_id
                || version(&p.new.version)? <= version(&p.old.version)?
            {
                return Err(StoreError::InvalidState);
            }
            let (active, high) = match p.phase {
                Phase::Prepared | Phase::Quiesced | Phase::Probing => (&p.old, &p.old.version),
                Phase::CommittedUnexposed => (&p.new, &p.old.version),
                Phase::ActivationIntent => (&p.new, &p.new.version),
            };
            if &self.active != active || &self.highest != high {
                return Err(StoreError::InvalidState);
            }
        } else if version(&self.active.version)? != highest {
            return Err(StoreError::InvalidState);
        }
        Ok(())
    }
}
pub struct ManagedStore {
    root: PathBuf,
    _guard: Guard,
    _lock: File,
    db: Connection,
}
fn open_lock(root: &Path, create: bool) -> Result<File, StoreError> {
    let p = root.join("manager.lock");
    let mut opts = OpenOptions::new();
    opts.read(true).write(true);
    if create {
        opts.create_new(true);
    } else {
        let g = Guard::new(root)?;
        drop(g.file(&p)?);
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        use windows_sys::Win32::Storage::FileSystem::FILE_FLAG_OPEN_REPARSE_POINT;
        opts.share_mode(0)
            .custom_flags(FILE_FLAG_OPEN_REPARSE_POINT);
    }
    opts.open(p).map_err(|_| StoreError::Busy)
}
fn setup_db(root: &Path, create: bool) -> Result<Connection, StoreError> {
    let g = Guard::new(root)?;
    let path = root.join(CONTROL);
    if create {
        drop(fs_guard::create_file(&path)?);
    } else {
        drop(g.file(&path)?);
    }
    // DELETE rollback journal sidecar must not be a link. An interrupted SQLite
    // transaction may leave an ordinary journal which SQLite recovers on open.
    for suffix in ["-journal", "-wal", "-shm"] {
        let p = root.join(format!("{CONTROL}{suffix}"));
        match fs::symlink_metadata(&p) {
            Ok(_) if suffix == "-journal" => {
                drop(g.file(&p)?);
            }
            Ok(_) => return Err(StoreError::UnsafePath),
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => (),
            Err(e) => return Err(e.into()),
        }
    }
    let c = Connection::open_with_flags(
        path,
        rusqlite::OpenFlags::SQLITE_OPEN_READ_WRITE | rusqlite::OpenFlags::SQLITE_OPEN_NO_MUTEX,
    )?;
    c.execute_batch(
        "PRAGMA journal_mode=DELETE;PRAGMA synchronous=EXTRA;PRAGMA trusted_schema=OFF;",
    )?;
    if create {
        c.execute_batch("CREATE TABLE state (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL); CREATE TABLE packages (code_id TEXT PRIMARY KEY, manifest_digest TEXT NOT NULL)")?;
    }
    Ok(c)
}
fn digest_file(mut f: File) -> Result<String, StoreError> {
    let mut hash = Sha256::new();
    std::io::copy(&mut f, &mut hash)?;
    Ok(format!("{:x}", hash.finalize()))
}
fn read_bounded(mut f: impl Read, limit: u64) -> Result<Vec<u8>, StoreError> {
    let mut b = Vec::new();
    Read::by_ref(&mut f).take(limit + 1).read_to_end(&mut b)?;
    if b.len() as u64 > limit {
        return Err(StoreError::InvalidState);
    }
    Ok(b)
}
impl ManagedStore {
    pub fn root(&self) -> &Path {
        &self.root
    }
    fn current(&self) -> Result<Journal, StoreError> {
        let body: String = self
            .db
            .query_row("SELECT body FROM state WHERE id=1", [], |r| r.get(0))?;
        if body.len() > 16384 {
            return Err(StoreError::InvalidState);
        }
        let j: Journal = serde_json::from_str(&body)?;
        j.validate()?;
        Ok(j)
    }
    fn save(&mut self, j: &Journal) -> Result<(), StoreError> {
        j.validate()?;
        let body = serde_json::to_string(j)?;
        let t = self.db.transaction()?;
        if t.execute("UPDATE state SET body=?1 WHERE id=1", params![body])? != 1 {
            return Err(StoreError::InvalidState);
        }
        t.commit()?;
        Ok(())
    }
    fn init_layout(
        root: PathBuf,
        initial: VersionRef,
        manager_digest: String,
        manifest_digest: Option<String>,
    ) -> Result<Self, StoreError> {
        let guard = Guard::new(&root)?;
        for dir in ["versions", "prefs", "sessions"] {
            fs_guard::existing_or_create(&root.join(dir))?;
        }
        let id = root
            .file_name()
            .and_then(|n| n.to_str())
            .ok_or(StoreError::UnsafePath)?
            .to_owned();
        let marker = Marker {
            schema: 1,
            id,
            identity: guard.id()?,
            manager_digest,
        };
        let mut f = fs_guard::create_file(&root.join(MARKER))?;
        f.write_all(&serde_json::to_vec(&marker)?)?;
        f.sync_all()?;
        let lock = open_lock(&root, true)?;
        let db = setup_db(&root, true)?;
        let j = Journal {
            highest: initial.version.clone(),
            active: initial,
            pending: None,
        };
        j.validate()?;
        let tx = db.unchecked_transaction()?;
        tx.execute(
            "INSERT INTO state(id,body) VALUES(1,?1)",
            params![serde_json::to_string(&j)?],
        )?;
        if let Some(digest) = manifest_digest {
            tx.execute(
                "INSERT INTO packages(code_id,manifest_digest) VALUES(?1,?2)",
                params![j.active.code_id, digest],
            )?;
        }
        tx.commit()?;
        Ok(Self {
            root,
            _guard: guard,
            _lock: lock,
            db,
        })
    }
    pub fn open_current_manager() -> Result<Self, StoreError> {
        Self::open_manager_at(&std::env::current_exe()?)
    }

    fn validate_manager_path(exe: &Path) -> Result<(PathBuf, Guard), StoreError> {
        let base = fs_guard::known_folder()?.join("Relayhush").join("Managed");
        let root = exe.parent().ok_or(StoreError::UnsafePath)?.to_owned();
        if exe.file_name().and_then(|n| n.to_str()) != Some(MANAGER)
            || Guard::new(root.parent().ok_or(StoreError::UnsafePath)?)?.id()?
                != Guard::new(&base)?.id()?
            || !root
                .file_name()
                .and_then(|n| n.to_str())
                .is_some_and(|n| hex(n, 32))
        {
            return Err(StoreError::UnsafePath);
        }
        let guard = Guard::new(&root)?;
        let marker: Marker =
            serde_json::from_slice(&read_bounded(guard.file(&root.join(MARKER))?, 8192)?)?;
        if marker.schema != 1
            || marker.identity != guard.id()?
            || root.file_name().and_then(|n| n.to_str()) != Some(&marker.id)
            || !hex(&marker.manager_digest, 64)
            || digest_file(guard.file(exe)?)? != marker.manager_digest
        {
            return Err(StoreError::UnsafePath);
        }
        Ok((root, guard))
    }

    fn open_manager_at(exe: &Path) -> Result<Self, StoreError> {
        let (root, guard) = Self::validate_manager_path(exe)?;
        let lock = open_lock(&root, false)?;
        let db = setup_db(&root, false)?;
        let s = Self {
            root,
            _guard: guard,
            _lock: lock,
            db,
        };
        s.current()?;
        Ok(s)
    }
    fn new_ref(version: &str, digest: &str) -> Result<VersionRef, StoreError> {
        let v = VersionRef {
            version: version.into(),
            digest: digest.into(),
            code_id: nonce(),
            prefs_id: nonce(),
        };
        valid_ref(&v)?;
        Ok(v)
    }
    fn stage_ref(&self, v: &VersionRef) -> Result<(), StoreError> {
        let j = self.current()?;
        if j.pending.is_some() {
            return Err(StoreError::Busy);
        }
        if version(&v.version)? <= version(&j.highest)? {
            return Err(StoreError::Downgrade);
        }
        fs_guard::create_dir(&self.root.join("versions").join(&v.code_id))?;
        fs_guard::create_dir(&self.root.join("prefs").join(&v.prefs_id))?;
        Ok(())
    }
    fn prepare(
        &mut self,
        v: VersionRef,
        manifest_digest: Option<String>,
    ) -> Result<VersionRef, StoreError> {
        let mut j = self.current()?;
        j.pending = Some(Pending {
            old: j.active.clone(),
            new: v.clone(),
            phase: Phase::Prepared,
        });
        j.validate()?;
        let tx = self.db.transaction()?;
        if let Some(digest) = manifest_digest {
            tx.execute(
                "INSERT INTO packages(code_id,manifest_digest) VALUES(?1,?2)",
                params![v.code_id, digest],
            )?;
        }
        if tx.execute(
            "UPDATE state SET body=?1 WHERE id=1",
            params![serde_json::to_string(&j)?],
        )? != 1
        {
            return Err(StoreError::InvalidState);
        }
        tx.commit()?;
        Ok(v)
    }
    pub fn active(&self) -> Result<VersionRef, StoreError> {
        Ok(self.current()?.active)
    }
    pub fn desktop_path(&self, v: &VersionRef) -> PathBuf {
        assert!(valid_ref(v).is_ok(), "invalid managed version");
        self.root.join("versions").join(&v.code_id).join(DESKTOP)
    }
    pub fn prefs_path(&self, v: &VersionRef) -> PathBuf {
        assert!(valid_ref(v).is_ok(), "invalid managed version");
        self.root.join("prefs").join(&v.prefs_id).join("app.ron")
    }
    pub fn mailbox(&self, nonce: &str) -> Result<PathBuf, StoreError> {
        if !hex(nonce, 32) {
            return Err(StoreError::UnsafePath);
        }
        let dir = self.root.join("sessions").join(nonce);
        fs_guard::create_dir(&dir)?;
        Ok(dir)
    }
    fn transition(&mut self, expected: Phase, next: Phase) -> Result<(), StoreError> {
        let mut j = self.current()?;
        let p = j.pending.as_mut().ok_or(StoreError::InvalidState)?;
        if p.phase != expected {
            return Err(StoreError::InvalidState);
        }
        p.phase = next;
        if next == Phase::CommittedUnexposed {
            j.active = p.new.clone();
        }
        if next == Phase::ActivationIntent {
            j.highest = p.new.version.clone();
        }
        self.save(&j)
    }
    pub fn quiesced(&mut self) -> Result<(), StoreError> {
        let j = self.current()?;
        let p = j.pending.ok_or(StoreError::InvalidState)?;
        if p.phase != Phase::Prepared {
            return Err(StoreError::InvalidState);
        }
        let old = self.prefs_path(&p.old);
        let new = self.prefs_path(&p.new);
        let old_dir = old.parent().ok_or(StoreError::UnsafePath)?;
        let new_dir = new.parent().ok_or(StoreError::UnsafePath)?;
        let g = Guard::new(old_dir)?;
        let _old_writer = fs_guard::generation_writer_lock(old_dir)?;
        let _new_writer = fs_guard::generation_writer_lock(new_dir)?;
        match fs::symlink_metadata(&old) {
            Ok(_) => {
                let b = read_bounded(g.file(&old)?, MAX_PREFS)?;
                let mut f = fs_guard::create_file(&new)?;
                f.write_all(&b)?;
                f.sync_all()?;
            }
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => (),
            Err(e) => return Err(e.into()),
        }
        self.transition(Phase::Prepared, Phase::Quiesced)
    }
    pub fn probing(&mut self) -> Result<(), StoreError> {
        self.transition(Phase::Quiesced, Phase::Probing)
    }
    pub fn commit_unexposed(&mut self) -> Result<(), StoreError> {
        self.transition(Phase::Probing, Phase::CommittedUnexposed)
    }
    pub fn activation_intent(&mut self) -> Result<(), StoreError> {
        self.transition(Phase::CommittedUnexposed, Phase::ActivationIntent)
    }
    pub fn finish_active(&mut self) -> Result<(), StoreError> {
        let mut j = self.current()?;
        if !j
            .pending
            .as_ref()
            .is_some_and(|p| p.phase == Phase::ActivationIntent)
        {
            return Err(StoreError::InvalidState);
        }
        j.pending = None;
        self.save(&j)
    }
    pub fn rollback_unexposed(&mut self) -> Result<(), StoreError> {
        let mut j = self.current()?;
        let p = j.pending.take().ok_or(StoreError::InvalidState)?;
        if p.phase == Phase::ActivationIntent {
            return Err(StoreError::PotentiallyExposed);
        }
        j.active = p.old;
        self.save(&j)
    }
    pub fn recover(&mut self) -> Result<VersionRef, StoreError> {
        if let Some(p) = self.current()?.pending {
            if p.phase == Phase::ActivationIntent {
                self.finish_active()?;
            } else {
                self.rollback_unexposed()?;
            }
        }
        self.active()
    }
    #[cfg(test)]
    fn fixture(root: &Path) -> Result<Self, StoreError> {
        let v = Self::new_ref("0.1.0-alpha.3", &"a".repeat(64))?;
        let s = Self::init_layout(root.to_owned(), v.clone(), "a".repeat(64), None)?;
        fs_guard::create_dir(&root.join("versions").join(&v.code_id))?;
        fs_guard::create_dir(&root.join("prefs").join(&v.prefs_id))?;
        Ok(s)
    }
    #[cfg(test)]
    fn fixture_reopen(root: &Path) -> Result<Self, StoreError> {
        let guard = Guard::new(root)?;
        let lock = open_lock(root, false)?;
        let db = setup_db(root, false)?;
        Ok(Self {
            root: root.to_owned(),
            _guard: guard,
            _lock: lock,
            db,
        })
    }
    #[cfg(test)]
    fn stage_fixture(&mut self, version: &str) -> Result<VersionRef, StoreError> {
        let v = Self::new_ref(version, &"b".repeat(64))?;
        self.stage_ref(&v)?;
        self.prepare(v, None)
    }
}
#[cfg(test)]
#[path = "store_tests.rs"]
mod tests_file;

const MANIFEST: &str = "managed-package.json";
const MAX_MANIFEST: u64 = 2 * 1024 * 1024;
const MAX_ARCHIVE: u64 = 64 * 1024 * 1024;
const MAX_TOTAL: u64 = 192 * 1024 * 1024;
const MAX_ENTRY: u64 = 128 * 1024 * 1024;
const MAX_FILES: usize = 2048;
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Manifest {
    schema: u32,
    version: String,
    flavor: String,
    manager_api: u32,
    files: Vec<ManifestFile>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ManifestFile {
    path: String,
    size: u64,
    sha256: String,
}
fn package_path(p: &str) -> Result<PathBuf, StoreError> {
    if p.is_empty() || p.len() > 240 || p.starts_with('/') || p.ends_with('/') || p.contains('\\') {
        return Err(StoreError::InvalidPackage);
    }
    let mut path = PathBuf::new();
    let parts: Vec<_> = p.split('/').collect();

    for component in &parts {
        if component.is_empty()
            || component.len() > 120
            || component.ends_with(['.', ' '])
            || matches!(*component, "." | "..")
            || component.starts_with(' ')
            || component.contains('~')
            || !component.is_ascii()
            || component.bytes().any(|b| {
                b < 32 || b == 127 || matches!(b, b':' | b'<' | b'>' | b'"' | b'|' | b'?' | b'*')
            })
        {
            return Err(StoreError::InvalidPackage);
        }
        let base = component
            .split('.')
            .next()
            .unwrap_or("")
            .trim_end()
            .to_ascii_uppercase();
        if matches!(
            base.as_str(),
            "CON" | "PRN" | "AUX" | "NUL" | "CLOCK$" | "CONIN$" | "CONOUT$"
        ) || (base.starts_with("COM") || base.starts_with("LPT"))
            && base.len() == 4
            && base.as_bytes()[3].is_ascii_digit()
        {
            return Err(StoreError::InvalidPackage);
        }
        path.push(component);
    }
    let leaf = parts.last().unwrap().to_ascii_lowercase();
    let extension = leaf.rsplit('.').next().unwrap_or("");
    if parts.len() == 1 {
        if !matches!(
            p,
            MANIFEST
                | MANAGER
                | DESKTOP
                | "relayhush-server.exe"
                | "LICENSE"
                | "README.md"
                | "WINDOWS-MANAGED-TEXT-PREVIEW.md"
                | "relayhush-desktop.reviewed-dlls.txt"
                | "relayhush-server.reviewed-dlls.txt"
                | "relayhush-manager.reviewed-dlls.txt"
        ) {
            return Err(StoreError::InvalidPackage);
        }
    } else if parts[0] != "third-party"
        || matches!(
            extension,
            "exe"
                | "dll"
                | "lib"
                | "a"
                | "so"
                | "dylib"
                | "sys"
                | "ocx"
                | "scr"
                | "com"
                | "msi"
                | "msp"
                | "bat"
                | "cmd"
                | "ps1"
                | "psm1"
                | "vbs"
                | "vbe"
                | "js"
                | "jse"
                | "wsf"
                | "wsh"
                | "lnk"
                | "url"
                | "jar"
                | "hta"
                | "py"
                | "zip"
                | "7z"
                | "rar"
                | "cpl"
                | "reg"
        )
        || leaf.contains(".so.")
    {
        return Err(StoreError::InvalidPackage);
    }
    Ok(path)
}
fn parse_manifest(bytes: &[u8], expected_version: &str) -> Result<Manifest, StoreError> {
    let manifest: Manifest =
        serde_json::from_slice(bytes).map_err(|_| StoreError::InvalidPackage)?;
    if manifest.schema != 1
        || manifest.version != expected_version
        || manifest.flavor != "managed-text-preview"
        || manifest.manager_api != 1
        || manifest.files.len() > MAX_FILES
    {
        return Err(StoreError::InvalidPackage);
    }
    let mut seen = std::collections::BTreeMap::new();
    let mut total = 0u64;
    let mut nodes = std::collections::BTreeMap::new();
    for file in &manifest.files {
        package_path(&file.path)?;
        if file.path == MANIFEST
            || !hex(&file.sha256, 64)
            || file.size > MAX_ENTRY
            || seen.insert(file.path.to_ascii_lowercase(), ()).is_some()
        {
            return Err(StoreError::InvalidPackage);
        }
        total = total
            .checked_add(file.size)
            .ok_or(StoreError::InvalidPackage)?;
        if total > MAX_TOTAL {
            return Err(StoreError::InvalidPackage);
        }
        let parts: Vec<_> = file.path.split('/').collect();
        for n in 1..=parts.len() {
            let name = parts[..n].join("/");
            let dir = n < parts.len();
            if let Some((old, old_dir)) =
                nodes.insert(name.to_ascii_lowercase(), (name.clone(), dir))
                && (old != name || old_dir != dir)
            {
                return Err(StoreError::InvalidPackage);
            }
        }
    }
    for required in [
        MANAGER,
        DESKTOP,
        "relayhush-server.exe",
        "LICENSE",
        "WINDOWS-MANAGED-TEXT-PREVIEW.md",
        "relayhush-desktop.reviewed-dlls.txt",
        "relayhush-server.reviewed-dlls.txt",
        "relayhush-manager.reviewed-dlls.txt",
        "third-party/crate-notice-index.json",
    ] {
        if !manifest.files.iter().any(|f| f.path == required) {
            return Err(StoreError::InvalidPackage);
        }
    }
    Ok(manifest)
}
fn write_extracted(
    path: &Path,
    mut entry: impl Read,
    size: u64,
    expected: &str,
) -> Result<(), StoreError> {
    let mut file = fs_guard::create_file(path)?;
    let mut hash = Sha256::new();
    let mut total = 0u64;
    let mut buf = [0u8; 65536];
    loop {
        let n = entry.read(&mut buf)?;
        if n == 0 {
            break;
        }
        total = total
            .checked_add(n as u64)
            .ok_or(StoreError::InvalidPackage)?;
        if total > size {
            return Err(StoreError::InvalidPackage);
        }
        hash.update(&buf[..n]);
        file.write_all(&buf[..n])?;
    }
    if total != size || format!("{:x}", hash.finalize()) != expected {
        return Err(StoreError::InvalidPackage);
    }
    file.sync_all()?;
    Ok(())
}
fn extract_artifact(
    artifact: &relayhush_updater::PublisherVerified,
    dir: &Path,
) -> Result<(String, String), StoreError> {
    // PublisherVerified is opaque and can only be obtained from the managed
    // flavor's verified provenance route. Rehash and parse the same held file.
    let file = artifact.file().map_err(|_| StoreError::InvalidPackage)?;
    extract_held(file, artifact.version(), artifact.digest(), dir)
}

/// Shared private extractor. The only production caller receives an opaque
/// PublisherVerified; the separate unsigned fixture caller is compiled only
/// in test builds and guarded by the isolated Windows runner contract.
fn extract_held(
    mut file: File,
    expected_version: &str,
    expected_digest: &str,
    dir: &Path,
) -> Result<(String, String), StoreError> {
    use std::io::{Seek, SeekFrom};
    version(expected_version)?;
    if !hex(expected_digest, 64) || file.metadata()?.len() > MAX_ARCHIVE {
        return Err(StoreError::InvalidPackage);
    }
    file.seek(SeekFrom::Start(0))?;
    if digest_file(file.try_clone()?)? != expected_digest {
        return Err(StoreError::InvalidPackage);
    }
    file.seek(SeekFrom::Start(0))?;
    let mut zip = zip::ZipArchive::new(file).map_err(|_| StoreError::InvalidPackage)?;
    if zip.len() > MAX_FILES || zip.has_duplicate_names() {
        return Err(StoreError::InvalidPackage);
    }
    let manifest_bytes = {
        let entry = zip
            .by_name(MANIFEST)
            .map_err(|_| StoreError::InvalidPackage)?;
        if entry.is_dir() || entry.size() > MAX_MANIFEST {
            return Err(StoreError::InvalidPackage);
        }
        read_bounded(entry, MAX_MANIFEST)?
    };
    let manifest = parse_manifest(&manifest_bytes, expected_version)?;
    let expected: std::collections::BTreeMap<_, _> = manifest
        .files
        .iter()
        .map(|f| (f.path.as_str(), f))
        .collect();
    let mut found = std::collections::BTreeSet::new();
    for i in 0..zip.len() {
        let mut entry = zip.by_index(i).map_err(|_| StoreError::InvalidPackage)?;
        let name = entry
            .name()
            .map_err(|_| StoreError::InvalidPackage)?
            .into_owned();
        if entry.is_symlink() || entry.encrypted() {
            return Err(StoreError::InvalidPackage);
        }
        if entry.is_dir() {
            if !name.starts_with("third-party/") || entry.size() != 0 {
                return Err(StoreError::InvalidPackage);
            }
            continue;
        }
        let rel = package_path(&name)?;
        if !found.insert(name.clone()) {
            return Err(StoreError::InvalidPackage);
        }
        if name == MANIFEST {
            let mut out = fs_guard::create_file(&dir.join(&rel))?;
            out.write_all(&manifest_bytes)?;
            out.sync_all()?;
            continue;
        }
        let row = expected
            .get(name.as_str())
            .ok_or(StoreError::InvalidPackage)?;
        if entry.size() != row.size {
            return Err(StoreError::InvalidPackage);
        }
        let mut parent = dir.to_owned();
        for component in rel.parent().ok_or(StoreError::InvalidPackage)?.components() {
            parent.push(component.as_os_str());
            fs_guard::existing_or_create(&parent)?;
        }
        write_extracted(&dir.join(rel), &mut entry, row.size, &row.sha256)?;
    }
    if found.len() != manifest.files.len() + 1 || !found.contains(MANIFEST) {
        return Err(StoreError::InvalidPackage);
    }
    let manager_digest = expected
        .get(MANAGER)
        .ok_or(StoreError::InvalidPackage)?
        .sha256
        .clone();
    Ok((
        manager_digest,
        format!("{:x}", Sha256::digest(&manifest_bytes)),
    ))
}
impl ManagedStore {
    pub fn initialize(artifact: &relayhush_updater::PublisherVerified) -> Result<Self, StoreError> {
        Self::initialize_with(artifact.version(), artifact.digest(), |dir| {
            extract_artifact(artifact, dir)
        })
    }

    fn initialize_with(
        expected_version: &str,
        digest: &str,
        extract: impl FnOnce(&Path) -> Result<(String, String), StoreError>,
    ) -> Result<Self, StoreError> {
        let v = Self::new_ref(expected_version, digest)?;
        let local = fs_guard::known_folder()?;
        let base = local.join("Relayhush");
        let _base = fs_guard::existing_or_create(&base)?;
        let managed = base.join("Managed");
        let _managed = fs_guard::existing_or_create(&managed)?;
        let root = managed.join(nonce());
        let _root = fs_guard::private_root(&root)?;
        fs_guard::create_dir(&root.join("versions"))?;
        let dir = root.join("versions").join(&v.code_id);
        let guard = fs_guard::create_dir(&dir)?;
        let (manager_digest, manifest_digest) = extract(&dir)?;
        let mut mgr = guard.file(&dir.join(MANAGER))?;
        let manager_size = mgr.metadata()?.len();
        write_extracted(&root.join(MANAGER), &mut mgr, manager_size, &manager_digest)?;
        fs_guard::create_dir(&root.join("prefs"))?;
        fs_guard::create_dir(&root.join("prefs").join(&v.prefs_id))?;
        Self::init_layout(root, v, manager_digest, Some(manifest_digest))
    }
    pub fn stage(
        &mut self,
        artifact: &relayhush_updater::PublisherVerified,
    ) -> Result<VersionRef, StoreError> {
        self.stage_with(artifact.version(), artifact.digest(), |dir| {
            extract_artifact(artifact, dir)
        })
    }

    fn stage_with(
        &mut self,
        expected_version: &str,
        digest: &str,
        extract: impl FnOnce(&Path) -> Result<(String, String), StoreError>,
    ) -> Result<VersionRef, StoreError> {
        let v = Self::new_ref(expected_version, digest)?;
        self.stage_ref(&v)?;
        let dir = self.root.join("versions").join(&v.code_id);
        let _guard = Guard::new(&dir)?;
        let (_, manifest_digest) = extract(&dir)?;
        self.prepare(v, Some(manifest_digest))
    }

    #[cfg(test)]
    pub(crate) fn fixture_initialize_archive(
        path: &Path,
        expected_version: &str,
        digest: &str,
    ) -> Result<Self, StoreError> {
        let file = fixture_archive(path)?;
        Self::initialize_with(expected_version, digest, |dir| {
            extract_held(file, expected_version, digest, dir)
        })
    }

    #[cfg(test)]
    pub(crate) fn fixture_reopen_root(root: &Path) -> Result<Self, StoreError> {
        fixture_environment()?;
        // Never accepts a generic DB or directory: same production root
        // parent identity, manager digest, marker and exclusive lock checks.
        Self::open_manager_at(&root.join(MANAGER))
    }

    #[cfg(test)]
    pub(crate) fn fixture_stage_archive(
        &mut self,
        path: &Path,
        expected_version: &str,
        digest: &str,
    ) -> Result<VersionRef, StoreError> {
        let file = fixture_archive(path)?;
        // This live fixture must never operate on an arbitrary test-created
        // directory. It only uses the same fresh, marker-bound layout as
        // production initialization under the OS known local folder.
        let (_, _guard) = Self::validate_manager_path(&self.root.join(MANAGER))?;
        self.stage_with(expected_version, digest, |dir| {
            extract_held(file, expected_version, digest, dir)
        })
    }
}

/// Unsigned GUI fixtures are never reachable in release builds. The explicit
/// flags are an accident-prevention guard, not a publisher trust substitute.
#[cfg(test)]
fn fixture_allowed(windows: bool, github: Option<&str>, e2e: Option<&str>) -> bool {
    windows && github == Some("true") && e2e == Some("1")
}

#[cfg(test)]
fn fixture_environment() -> Result<(), StoreError> {
    if !fixture_allowed(
        cfg!(all(windows, target_arch = "x86_64")),
        std::env::var("GITHUB_ACTIONS").ok().as_deref(),
        std::env::var("RELAYHUSH_MANAGED_E2E_ALLOWED")
            .ok()
            .as_deref(),
    ) {
        return Err(StoreError::Unsupported);
    }
    Ok(())
}

#[cfg(test)]
fn fixture_archive(path: &Path) -> Result<File, StoreError> {
    fixture_environment()?;
    if !path.is_absolute() || path.extension().and_then(|x| x.to_str()) != Some("zip") {
        return Err(StoreError::UnsafePath);
    }
    // Same Windows path and handle restrictions as managed launch: fixed
    // local NTFS, guarded ancestor chain, no reparse or hardlinks, hold the
    // exact read-only file without shared writes/deletes until extraction ends.
    fs_guard::locked_code(path)
}

/// Holds the exact validated package files and their ancestor directories.
/// The supervisor keeps this guard alive through process creation; Windows
/// denies modification/rename/delete of the held code while it exists.
pub struct ValidatedDesktop {
    path: PathBuf,
    _files: Vec<File>,
    _dirs: Vec<Guard>,
}
impl ValidatedDesktop {
    pub fn path(&self) -> &Path {
        &self.path
    }
}
impl ManagedStore {
    pub fn validated_desktop(&self, v: &VersionRef) -> Result<ValidatedDesktop, StoreError> {
        valid_ref(v)?;
        // Only a currently active or pending candidate may be launched.
        let j = self.current()?;
        if &j.active != v
            && !j
                .pending
                .as_ref()
                .is_some_and(|p| &p.old == v || &p.new == v)
        {
            return Err(StoreError::InvalidState);
        }
        let expected_manifest: String = self.db.query_row(
            "SELECT manifest_digest FROM packages WHERE code_id=?1",
            params![v.code_id],
            |r| r.get(0),
        )?;
        let dir = self.root.join("versions").join(&v.code_id);
        let prefs = self.prefs_path(v);
        let prefs_dir = prefs.parent().ok_or(StoreError::UnsafePath)?;
        let mut dirs = vec![Guard::new(&dir)?, Guard::new(prefs_dir)?];
        // An old manager crash can leave an owned child finishing teardown.
        // Never start a competing generation writer. The lock is dropped at
        // function return so the newly spawned desktop can acquire it itself.
        let _writer = fs_guard::generation_writer_lock(prefs_dir)?;
        match fs::symlink_metadata(&prefs) {
            Ok(_) => {
                drop(dirs[1].file(&prefs)?);
            }
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => (),
            Err(e) => return Err(e.into()),
        }
        let manifest_file = fs_guard::locked_code(&dir.join(MANIFEST))?;
        let bytes = read_bounded(manifest_file.try_clone()?, MAX_MANIFEST)?;
        if format!("{:x}", Sha256::digest(&bytes)) != expected_manifest {
            return Err(StoreError::InvalidPackage);
        }
        let manifest = parse_manifest(&bytes, &v.version)?;
        let mut files = vec![manifest_file];
        let expected: std::collections::BTreeSet<_> = manifest
            .files
            .iter()
            .map(|r| r.path.as_str())
            .chain([MANIFEST])
            .collect();
        let mut found = std::collections::BTreeSet::new();
        let mut queue = vec![dir.clone()];
        while let Some(node) = queue.pop() {
            dirs.push(Guard::new(&node)?);
            for item in fs::read_dir(&node)? {
                let item = item?;
                let path = item.path();
                let meta = fs::symlink_metadata(&path)?;
                let rel = path
                    .strip_prefix(&dir)
                    .map_err(|_| StoreError::UnsafePath)?;
                let rel = rel
                    .components()
                    .map(|c| c.as_os_str().to_str().ok_or(StoreError::UnsafePath))
                    .collect::<Result<Vec<_>, _>>()?
                    .join("/");
                if meta.is_dir() && !meta.file_type().is_symlink() {
                    // A directory must be a prefix of at least one listed file.
                    let prefix = format!("{rel}/");
                    if !expected.iter().any(|name| name.starts_with(&prefix)) {
                        return Err(StoreError::InvalidPackage);
                    }
                    queue.push(path);
                } else if meta.is_file()
                    && !meta.file_type().is_symlink()
                    && expected.contains(rel.as_str())
                {
                    if !found.insert(rel) {
                        return Err(StoreError::InvalidPackage);
                    }
                } else {
                    return Err(StoreError::InvalidPackage);
                }
            }
        }
        if found.len() != expected.len() {
            return Err(StoreError::InvalidPackage);
        }
        let mut paths = std::collections::BTreeSet::new();
        for row in &manifest.files {
            let path = dir.join(package_path(&row.path)?);
            let parent = path.parent().ok_or(StoreError::UnsafePath)?;
            if paths.insert(parent.to_owned()) {
                dirs.push(Guard::new(parent)?);
            }
            let file = fs_guard::locked_code(&path)?;
            if file.metadata()?.len() != row.size || digest_file(file.try_clone()?)? != row.sha256 {
                return Err(StoreError::InvalidPackage);
            }
            files.push(file);
        }
        Ok(ValidatedDesktop {
            path: self.desktop_path(v),
            _files: files,
            _dirs: dirs,
        })
    }
}
#[cfg(test)]
impl ManagedStore {
    fn fixture_package(&self, v: &VersionRef) -> Result<(), StoreError> {
        let dir = self.root.join("versions").join(&v.code_id);
        let mut files = Vec::new();
        fs_guard::create_dir(&dir.join("third-party"))?;
        for name in [
            MANAGER,
            DESKTOP,
            "relayhush-server.exe",
            "LICENSE",
            "WINDOWS-MANAGED-TEXT-PREVIEW.md",
            "relayhush-desktop.reviewed-dlls.txt",
            "relayhush-server.reviewed-dlls.txt",
            "relayhush-manager.reviewed-dlls.txt",
            "third-party/crate-notice-index.json",
        ] {
            let bytes = name.as_bytes();
            let digest = format!("{:x}", Sha256::digest(bytes));
            write_extracted(&dir.join(name), bytes, bytes.len() as u64, &digest)?;
            files.push(serde_json::json!({"path":name,"size":bytes.len(),"sha256":digest}));
        }
        let bytes = serde_json::to_vec(
            &serde_json::json!({"schema":1,"version":v.version,"flavor":"managed-text-preview","manager_api":1,"files":files}),
        )?;
        let digest = format!("{:x}", Sha256::digest(&bytes));
        write_extracted(
            &dir.join(MANIFEST),
            bytes.as_slice(),
            bytes.len() as u64,
            &digest,
        )?;
        self.db.execute(
            "INSERT INTO packages(code_id,manifest_digest) VALUES(?1,?2)",
            params![v.code_id, digest],
        )?;
        Ok(())
    }
}
