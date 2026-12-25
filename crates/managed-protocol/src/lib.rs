//! Bounded private managed-desktop mailbox protocol. No user or server credentials.
//! All callers must additionally own and validate the session root. This module
//! prevents accidental traversal/links and never accepts arbitrary filenames.
use serde::{Deserialize, Serialize, de::DeserializeOwned};
use std::{
    fs::{self, File, OpenOptions},
    io::{self, Read, Write},
    path::{Component, Path},
};

pub const SCHEMA: u32 = 1;
pub const MAX_MAILBOX_BYTES: usize = 16 * 1024;
const FILES: &[&str] = &[
    "request.json",
    "cancel.json",
    "command-close.json",
    "command-activate.json",
    "ready.json",
    "status.json",
];

#[derive(Clone, Debug, Eq, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Request {
    pub schema: u32,
    pub nonce: String,
    pub version: String,
}
#[derive(Clone, Debug, Eq, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Signal {
    pub schema: u32,
    pub nonce: String,
}
#[derive(Clone, Debug, Eq, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Ready {
    pub schema: u32,
    pub nonce: String,
    pub pid: u32,
    pub version: String,
}
#[derive(Clone, Copy, Debug, Eq, PartialEq, Serialize, Deserialize)]
pub enum Phase {
    Idle,
    Checking,
    Downloading,
    Verifying,
    Preparing,
    WaitingForShutdown,
    Probing,
    Active,
    Cancelled,
    Error,
}
#[derive(Clone, Copy, Debug, Eq, PartialEq, Serialize, Deserialize)]
pub enum ErrorCode {
    Unavailable,
    InvalidVersion,
    Network,
    Integrity,
    Provenance,
    Cancelled,
    Io,
    Busy,
    Rollback,
    Unsupported,
    Unknown,
}
#[derive(Clone, Debug, Eq, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Status {
    pub schema: u32,
    pub nonce: String,
    pub phase: Phase,
    pub received: u64,
    pub total: u64,
    pub error: Option<ErrorCode>,
}

/// Cryptographically seeded process RNG; the mailbox value is never a user credential.
pub fn new_nonce() -> String {
    rand::random::<[u8; 16]>()
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect()
}
pub fn valid_nonce(n: &str) -> bool {
    n.len() == 32
        && n.bytes()
            .all(|b| b.is_ascii_digit() || matches!(b, b'a'..=b'f'))
}
pub fn valid_version(v: &str) -> bool {
    v.len() <= 64
        && semver::Version::parse(v).is_ok_and(|s| {
            s.to_string() == v
                && s.build.is_empty()
                && s.pre.as_str().strip_prefix("alpha.").is_some_and(|n| {
                    !n.is_empty()
                        && n.bytes().all(|b| b.is_ascii_digit())
                        && n.parse::<u64>().is_ok()
                })
        })
}
fn valid_for(schema: u32, nonce: &str, expected: &str) -> bool {
    schema == SCHEMA && nonce == expected && valid_nonce(expected)
}
impl Request {
    pub fn valid_for(&self, nonce: &str) -> bool {
        valid_for(self.schema, &self.nonce, nonce) && valid_version(&self.version)
    }
}
impl Signal {
    pub fn valid_for(&self, nonce: &str) -> bool {
        valid_for(self.schema, &self.nonce, nonce)
    }
}
impl Ready {
    pub fn valid_for(&self, nonce: &str) -> bool {
        valid_for(self.schema, &self.nonce, nonce) && self.pid > 0 && valid_version(&self.version)
    }
}
impl Status {
    pub fn valid_for(&self, nonce: &str) -> bool {
        valid_for(self.schema, &self.nonce, nonce)
            && self.received <= self.total
            && (self.phase == Phase::Error) == self.error.is_some()
            && (self.phase != Phase::Downloading || self.total > 0)
    }
}

fn invalid() -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, "invalid managed mailbox")
}
#[cfg(windows)]
fn redirected(m: &fs::Metadata) -> bool {
    use std::os::windows::fs::MetadataExt;
    m.file_type().is_symlink() || m.file_attributes() & 0x400 != 0
}
#[cfg(not(windows))]
fn redirected(m: &fs::Metadata) -> bool {
    m.file_type().is_symlink()
}
fn normal_dir(p: &Path) -> io::Result<()> {
    let m = fs::symlink_metadata(p)?;
    if !m.is_dir() || redirected(&m) {
        return Err(invalid());
    }
    Ok(())
}
fn mailbox_parent(path: &Path) -> io::Result<&Path> {
    if !path.is_absolute()
        || path.components().any(|c| matches!(c, Component::ParentDir))
        || !path
            .file_name()
            .and_then(|n| n.to_str())
            .is_some_and(|n| FILES.contains(&n))
    {
        return Err(invalid());
    }
    #[cfg(windows)]
    {
        use std::path::Prefix;
        if !matches!(path.components().next(),Some(Component::Prefix(p)) if matches!(p.kind(),Prefix::Disk(_)|Prefix::VerbatimDisk(_)))
        {
            return Err(invalid());
        }
    }
    let parent = path.parent().ok_or_else(invalid)?;
    for p in parent.ancestors() {
        normal_dir(p)?;
    }
    Ok(parent)
}
fn normal_file(m: &fs::Metadata) -> bool {
    m.is_file() && !redirected(m)
}
#[cfg(unix)]
fn single_link(file: &File) -> io::Result<bool> {
    use std::os::unix::fs::MetadataExt;
    Ok(file.metadata()?.nlink() == 1)
}
#[cfg(windows)]
fn single_link(file: &File) -> io::Result<bool> {
    use std::os::windows::io::AsRawHandle;
    use windows_sys::Win32::Storage::FileSystem::{
        BY_HANDLE_FILE_INFORMATION, FILE_ATTRIBUTE_DIRECTORY, FILE_ATTRIBUTE_REPARSE_POINT,
        GetFileInformationByHandle,
    };
    let mut info = BY_HANDLE_FILE_INFORMATION::default();
    if unsafe { GetFileInformationByHandle(file.as_raw_handle(), &mut info) } == 0 {
        return Err(io::Error::last_os_error());
    }
    Ok(info.nNumberOfLinks == 1
        && info.dwFileAttributes & (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DIRECTORY) == 0)
}
#[cfg(not(any(unix, windows)))]
fn single_link(_file: &File) -> io::Result<bool> {
    Ok(false)
}
fn open_read(path: &Path) -> io::Result<File> {
    if !normal_file(&fs::symlink_metadata(path)?) {
        return Err(invalid());
    }
    let mut opts = OpenOptions::new();
    opts.read(true);
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        opts.share_mode(1 | 2).custom_flags(0x0020_0000);
    }
    let f = opts.open(path)?;
    if !normal_file(&f.metadata()?) || !single_link(&f)? {
        return Err(invalid());
    }
    Ok(f)
}
pub fn read_json<T: DeserializeOwned>(path: &Path) -> io::Result<T> {
    mailbox_parent(path)?;
    let f = open_read(path)?;
    if f.metadata()?.len() > MAX_MAILBOX_BYTES as u64 {
        return Err(invalid());
    }
    let mut bytes = Vec::new();
    f.take(MAX_MAILBOX_BYTES as u64 + 1)
        .read_to_end(&mut bytes)?;
    if bytes.len() > MAX_MAILBOX_BYTES {
        return Err(invalid());
    }
    serde_json::from_slice::<T>(&bytes).map_err(|_| invalid())
}
fn encode<T: Serialize>(v: &T) -> io::Result<Vec<u8>> {
    let bytes = serde_json::to_vec(v).map_err(|_| invalid())?;
    if bytes.len() > MAX_MAILBOX_BYTES {
        return Err(invalid());
    }
    Ok(bytes)
}
fn create_bytes(path: &Path, bytes: &[u8]) -> io::Result<()> {
    let mut f = OpenOptions::new().create_new(true).write(true).open(path)?;
    f.write_all(bytes)?;
    f.sync_all()
}
/// One command per mailbox file; never overwrite a stale command or user file.
pub fn write_once<T: Serialize>(path: &Path, v: &T) -> io::Result<()> {
    mailbox_parent(path)?;
    create_bytes(path, &encode(v)?)
}
/// Non-authoritative status snapshot. An interrupted or sharing-conflicted status
/// write is retried by the manager; the durable install journal lives elsewhere.
pub fn write_status(path: &Path, s: &Status) -> io::Result<()> {
    let parent = mailbox_parent(path)?;
    if path.file_name().and_then(|n| n.to_str()) != Some("status.json") || !s.valid_for(&s.nonce) {
        return Err(invalid());
    }
    match fs::symlink_metadata(path) {
        Ok(m) if !normal_file(&m) => return Err(invalid()),
        Ok(_) => {
            drop(open_read(path)?);
        }
        Err(e) if e.kind() == io::ErrorKind::NotFound => {}
        Err(e) => return Err(e),
    }
    let tmp = parent.join(format!("status-{}.tmp", new_nonce()));
    create_bytes(&tmp, &encode(s)?)?;
    if let Err(e) = fs::rename(&tmp, path) {
        let _ = fs::remove_file(&tmp);
        return Err(e);
    }
    Ok(())
}
