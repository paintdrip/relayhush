//! Official-release discovery and verified manual-only ZIP staging. This unsigned
//! alpha deliberately has no installation, execution, or signature bypass API.
mod archive;
#[cfg(feature = "portable-provenance")]
mod provenance;
#[cfg(all(windows, feature = "stable-member-package"))]
mod stable_msi;
use archive::validate_archive;
#[cfg(feature = "portable-provenance")]
pub use provenance::{download_publisher_verified, verify_staged_publisher};
use semver::Version;
use serde::Deserialize;
use sha2::{Digest, Sha256};
use std::{
    collections::HashSet,
    fmt,
    fs::{self, OpenOptions},
    io::{Read, Seek, SeekFrom, Write},
    path::{Path, PathBuf},
    sync::atomic::{AtomicBool, Ordering},
    time::Duration,
};
use url::Url;

pub const MAX_DOWNLOAD_BYTES: u64 = 64 * 1024 * 1024;
const MAX_METADATA: u64 = 2 * 1024 * 1024;
const MAX_CHECKSUM: u64 = 64 * 1024;
const MAX_REDIRECTS: usize = 4;
const RELEASES: &str = "https://api.github.com/repos/paintdrip/relayhush/releases";
const ROOT: &str = "https://github.com/paintdrip/relayhush/releases";
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BuildFlavor {
    TextPreview,
    NativeVoice,
    StablePortable,
    StableInstaller,
}
impl BuildFlavor {
    pub fn from_installation_marker(bytes: &[u8]) -> Option<Self> {
        match bytes {
            b"relayhush-windows-x64-portable-v1\n" => Some(Self::StablePortable),
            b"relayhush-windows-x64-msi-v1\n" => Some(Self::StableInstaller),
            _ => None,
        }
    }
    /// One policy for both consent UI and the actual Windows verifier. A historical
    /// text-only build cannot advertise stable-package validation it did not compile.
    #[cfg(feature = "portable-provenance")]
    pub fn publisher_verification_supported(self) -> bool {
        match self {
            Self::TextPreview => true,
            Self::StablePortable | Self::StableInstaller => cfg!(feature = "stable-member-package"),
            Self::NativeVoice => false,
        }
    }
    pub fn channel(self) -> Channel {
        if matches!(self, Self::StablePortable | Self::StableInstaller) {
            Channel::Stable
        } else {
            Channel::Alpha
        }
    }
    fn asset_name(self, version: &Version) -> String {
        if self == Self::StableInstaller {
            format!("relayhush-{version}-windows-x64-client.msi")
        } else {
            format!("relayhush-{version}-windows-x64-{}.zip", self.suffix())
        }
    }

    fn suffix(self) -> &'static str {
        match self {
            Self::TextPreview => "text-preview",
            Self::NativeVoice => "native-voice",
            Self::StablePortable | Self::StableInstaller => "client",
        }
    }
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Channel {
    Alpha,
    Stable,
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum UpdateError {
    Unsupported,
    InvalidVersion,
    InvalidMetadata,
    UntrustedUrl,
    Network,
    TooLarge,
    Integrity,
    PublisherVerification,
    UnsafeArchive,
    Cancelled,
    Io,
}
impl fmt::Display for UpdateError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(match self {
            Self::Unsupported => "Updates are supported only on Windows x64",
            Self::InvalidVersion => "Invalid current release version",
            Self::InvalidMetadata => "Missing or inconsistent official release metadata",
            Self::UntrustedUrl => "Release download URL or redirect was rejected",
            Self::Network => "Could not contact the official GitHub release service",
            Self::TooLarge => "Update exceeds a safe size limit",
            Self::Integrity => "Update SHA-256 or checksum file did not match",
            Self::PublisherVerification => {
                "Update GitHub publisher provenance could not be verified"
            }
            Self::UnsafeArchive => "Update archive failed safety or Windows x64 executable checks",
            Self::Cancelled => "Update cancelled",
            Self::Io => "Could not stage or remove the update file",
        })
    }
}
impl std::error::Error for UpdateError {}
#[derive(Clone, Debug)]
struct CheckedAsset {
    name: String,
    url: Url,
    size: u64,
    digest: String,
}
#[derive(Clone, Debug)]
pub struct Offer {
    version: String,
    notes: String,
    release_url: String,
    asset: CheckedAsset,
    checksums: CheckedAsset,
    flavor: BuildFlavor,
}
impl Offer {
    pub fn version(&self) -> &str {
        &self.version
    }
    pub fn notes(&self) -> &str {
        &self.notes
    }
    #[cfg(feature = "portable-provenance")]
    pub fn sha256(&self) -> &str {
        &self.asset.digest
    }
    pub fn asset_name(&self) -> &str {
        &self.asset.name
    }
    pub fn size_bytes(&self) -> u64 {
        self.asset.size
    }
    pub fn release_url(&self) -> &str {
        &self.release_url
    }
    pub fn flavor(&self) -> BuildFlavor {
        self.flavor
    }
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Progress {
    CheckingChecksums,
    Downloading {
        received: u64,
        total: u64,
    },
    ValidatingArchive,
    #[cfg(feature = "portable-provenance")]
    DownloadingPublisherHelper {
        received: u64,
        total: u64,
    },
    #[cfg(feature = "portable-provenance")]
    CheckingPublisher,
    Complete,
}
#[derive(Debug)]
pub struct VerifiedDownload {
    archive: PathBuf,
    directory: PathBuf,
    version: String,
    flavor: BuildFlavor,
    package_name: String,
    #[cfg(feature = "portable-provenance")]
    staged_digest: String,
    #[cfg(feature = "portable-provenance")]
    staged_size: u64,
    #[cfg(feature = "portable-provenance")]
    publisher: Option<provenance::PublisherVerified>,
}
impl VerifiedDownload {
    pub fn archive_path(&self) -> &Path {
        &self.archive
    }
    pub fn directory(&self) -> &Path {
        &self.directory
    }
    pub fn version(&self) -> &str {
        &self.version
    }
    /// Family of the exact offer that completed both hash passes and structural validation.
    pub fn flavor(&self) -> BuildFlavor {
        self.flavor
    }
    /// Only the generated basename of the verified official asset, never a URL or local path.
    pub fn package_name(&self) -> &str {
        &self.package_name
    }
    #[cfg(feature = "portable-provenance")]
    pub fn can_verify_publisher_for(&self, offer: &Offer) -> bool {
        !self.signature_verified() && provenance::staged_offer_agrees(offer, self)
    }
    /// True only when this explicitly verified staged file retains its
    /// independently authenticated GitHub provenance token and held file.
    /// This is not Authenticode or approval to execute/install the program.
    pub fn signature_verified(&self) -> bool {
        #[cfg(feature = "portable-provenance")]
        {
            self.publisher
                .as_ref()
                .is_some_and(|p| p.version == self.version && p.digest == self.staged_digest)
        }
        #[cfg(not(feature = "portable-provenance"))]
        {
            false
        }
    }
    pub fn publisher_commit(&self) -> Option<&str> {
        #[cfg(feature = "portable-provenance")]
        {
            self.publisher.as_ref().map(|p| p.commit.as_str())
        }
        #[cfg(not(feature = "portable-provenance"))]
        {
            None
        }
    }
    /// Keep the exact publisher-verified MSI read lock alive across client exit.
    #[cfg(all(
        windows,
        target_arch = "x86_64",
        feature = "stable-member-package",
        feature = "portable-provenance"
    ))]
    pub fn installer_lock(&self) -> Option<std::fs::File> {
        if self.flavor != BuildFlavor::StableInstaller || !self.signature_verified() {
            return None;
        }
        self.publisher.as_ref()?._file.try_clone().ok()
    }
    pub fn publisher_digest(&self) -> Option<&str> {
        #[cfg(feature = "portable-provenance")]
        {
            self.publisher.as_ref().map(|p| p.digest.as_str())
        }
        #[cfg(not(feature = "portable-provenance"))]
        {
            None
        }
    }
    /// Remove only this downloaded archive and its owned directory if empty; never recurse
    /// into a user's directory or installation. Manual download otherwise remains available.
    pub fn discard(self) -> Result<(), UpdateError> {
        #[cfg(feature = "portable-provenance")]
        drop(self.publisher); // release held no-delete handle before cleanup

        if self.archive.parent() != Some(self.directory.as_path()) {
            return Err(UpdateError::Io);
        }
        // Never follow a replaced, redirected temp directory into an existing installation.
        if !ordinary_directory_path(&self.directory) {
            return Err(UpdateError::Io);
        }
        #[cfg(windows)]
        let directory_guard = {
            use std::os::windows::fs::OpenOptionsExt;
            // OPEN_REPARSE_POINT|BACKUP_SEMANTICS opens this directory itself, without
            // following a junction. Omitting FILE_SHARE_DELETE holds it against rename/
            // replacement while the known staged archive is removed. No native package needed.
            let guard = OpenOptions::new()
                .read(true)
                .share_mode(0x1 | 0x2)
                .custom_flags(0x0020_0000 | 0x0200_0000)
                .open(&self.directory)
                .map_err(|_| UpdateError::Io)?;
            if !ordinary_directory(&guard.metadata().map_err(|_| UpdateError::Io)?) {
                return Err(UpdateError::Io);
            }
            guard
        };
        let archive_metadata = fs::symlink_metadata(&self.archive).map_err(|_| UpdateError::Io)?;
        if !archive_metadata.is_file() || redirected_file(&archive_metadata) {
            return Err(UpdateError::Io);
        }
        fs::remove_file(self.archive).map_err(|_| UpdateError::Io)?;
        #[cfg(windows)]
        drop(directory_guard);
        fs::remove_dir(self.directory).map_err(|_| UpdateError::Io)
    }
}
#[cfg(windows)]
fn redirected_file(metadata: &fs::Metadata) -> bool {
    use std::os::windows::fs::MetadataExt;
    metadata.file_type().is_symlink() || metadata.file_attributes() & 0x400 != 0
}
#[cfg(not(windows))]
fn redirected_file(metadata: &fs::Metadata) -> bool {
    metadata.file_type().is_symlink()
}
fn ordinary_directory(metadata: &fs::Metadata) -> bool {
    metadata.is_dir() && !redirected_file(metadata)
}
fn ordinary_directory_path(directory: &Path) -> bool {
    use std::path::Component;
    if !directory.is_absolute()
        || directory
            .components()
            .any(|c| matches!(c, Component::ParentDir))
    {
        return false;
    }
    #[cfg(windows)]
    {
        use std::path::Prefix;
        if !matches!(directory.components().next(),Some(Component::Prefix(p)) if matches!(p.kind(),Prefix::Disk(_)|Prefix::VerbatimDisk(_)))
        {
            return false;
        }
    }
    directory
        .ancestors()
        .all(|path| fs::symlink_metadata(path).is_ok_and(|metadata| ordinary_directory(&metadata)))
}
#[derive(Deserialize)]
struct Asset {
    name: String,
    state: String,
    size: u64,
    digest: Option<String>,
    browser_download_url: String,
}
#[derive(Deserialize)]
struct Release {
    tag_name: String,
    draft: bool,
    prerelease: bool,
    html_url: String,
    body: Option<String>,
    assets: Vec<Asset>,
}
fn digest_hex(b: &[u8]) -> String {
    format!("{:x}", Sha256::digest(b))
}
fn valid_digest(s: &str) -> bool {
    s.len() == 64
        && s.bytes()
            .all(|b| b.is_ascii_digit() || matches!(b, b'a'..=b'f'))
}
fn alpha(v: &Version) -> bool {
    v.build.is_empty()
        && v.pre.as_str().strip_prefix("alpha.").is_some_and(|s| {
            !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit()) && s.parse::<u64>().is_ok()
        })
}
fn exact_url(raw: &str, expected: &str) -> Result<Url, UpdateError> {
    if raw != expected {
        return Err(UpdateError::UntrustedUrl);
    }
    Url::parse(raw).map_err(|_| UpdateError::UntrustedUrl)
}
fn check_asset(a: &Asset, tag: &str, name: &str, limit: u64) -> Result<CheckedAsset, UpdateError> {
    if a.name != name || a.state != "uploaded" || a.size == 0 {
        return Err(UpdateError::InvalidMetadata);
    }
    if a.size > limit {
        return Err(UpdateError::TooLarge);
    }
    let digest = a
        .digest
        .as_deref()
        .and_then(|d| d.strip_prefix("sha256:"))
        .filter(|d| valid_digest(d))
        .ok_or(UpdateError::InvalidMetadata)?;
    let expected = format!("{ROOT}/download/{tag}/{name}");
    Ok(CheckedAsset {
        name: name.into(),
        url: exact_url(&a.browser_download_url, &expected)?,
        size: a.size,
        digest: digest.into(),
    })
}
fn select_offer(
    bytes: &[u8],
    current: &str,
    flavor: BuildFlavor,
    channel: Channel,
) -> Result<Option<Offer>, UpdateError> {
    if bytes.len() as u64 > MAX_METADATA {
        return Err(UpdateError::TooLarge);
    }
    let current = Version::parse(current).map_err(|_| UpdateError::InvalidVersion)?;
    if channel != flavor.channel() {
        return Ok(None);
    }
    if channel == Channel::Stable && (!current.pre.is_empty() || !current.build.is_empty()) {
        return Err(UpdateError::InvalidVersion);
    }
    let releases: Vec<Release> =
        serde_json::from_slice(bytes).map_err(|_| UpdateError::InvalidMetadata)?;
    let mut candidates = Vec::new();
    let mut tags = HashSet::new();
    for r in releases {
        if r.draft || r.prerelease != (channel == Channel::Alpha) {
            continue;
        }
        let Some(raw) = r.tag_name.strip_prefix('v') else {
            continue;
        };
        let Ok(v) = Version::parse(raw) else { continue };
        let eligible = match channel {
            Channel::Alpha => alpha(&v),
            Channel::Stable => v.pre.is_empty() && v.build.is_empty(),
        };
        if !eligible || v <= current || v.to_string() != raw {
            continue;
        }
        if !tags.insert(r.tag_name.clone()) {
            return Err(UpdateError::InvalidMetadata);
        }
        let name = flavor.asset_name(&v);
        if r.assets.iter().any(|a| a.name.eq_ignore_ascii_case(&name)) {
            candidates.push((v, r, name));
        }
    }
    let Some((v, r, name)) = candidates.into_iter().max_by(|a, b| a.0.cmp(&b.0)) else {
        return Ok(None);
    };
    let mut names = HashSet::new();
    if r.assets
        .iter()
        .any(|a| !names.insert(a.name.to_ascii_lowercase()))
    {
        return Err(UpdateError::InvalidMetadata);
    }
    let asset = r
        .assets
        .iter()
        .find(|a| a.name == name)
        .ok_or(UpdateError::InvalidMetadata)?;
    let checksums = r
        .assets
        .iter()
        .find(|a| a.name == "SHA256SUMS.txt")
        .ok_or(UpdateError::InvalidMetadata)?;
    let release_url = format!("{ROOT}/tag/{}", r.tag_name);
    exact_url(&r.html_url, &release_url)?;
    let notes = r
        .body
        .unwrap_or_default()
        .chars()
        .filter(|c| !c.is_control() || matches!(c, '\n' | '\t'))
        .take(16_384)
        .collect();
    Ok(Some(Offer {
        version: v.to_string(),
        notes,
        release_url,
        asset: check_asset(asset, &r.tag_name, &name, MAX_DOWNLOAD_BYTES)?,
        checksums: check_asset(checksums, &r.tag_name, "SHA256SUMS.txt", MAX_CHECKSUM)?,
        flavor,
    }))
}
fn safe_https(u: &Url) -> bool {
    u.scheme() == "https"
        && u.port_or_known_default() == Some(443)
        && u.username().is_empty()
        && u.password().is_none()
        && u.fragment().is_none()
}
fn allowed_redirect(original: &Url, current: &Url, location: &str) -> Result<Url, UpdateError> {
    let target = current
        .join(location)
        .map_err(|_| UpdateError::UntrustedUrl)?;
    if !safe_https(&target) {
        return Err(UpdateError::UntrustedUrl);
    }
    let cdn = matches!(
        target.host_str(),
        Some(
            "release-assets.githubusercontent.com"
                | "objects.githubusercontent.com"
                | "github-releases.githubusercontent.com"
        )
    );
    if target == *original || cdn && target.path() != "/" {
        Ok(target)
    } else {
        Err(UpdateError::UntrustedUrl)
    }
}
fn agent() -> ureq::Agent {
    ureq::Agent::new_with_config(
        ureq::config::Config::builder()
            .https_only(true)
            .max_redirects(0)
            .http_status_as_error(false)
            .proxy(None)
            .timeout_global(Some(Duration::from_secs(120)))
            .timeout_connect(Some(Duration::from_secs(8)))
            .timeout_per_read(Some(Duration::from_secs(5)))
            .build(),
    )
}
fn check_cancel(cancel: &AtomicBool) -> Result<(), UpdateError> {
    if cancel.load(Ordering::Acquire) {
        Err(UpdateError::Cancelled)
    } else {
        Ok(())
    }
}
fn fetch(
    agent: &ureq::Agent,
    original: &Url,
    is_asset: bool,
    cancel: &AtomicBool,
) -> Result<ureq::http::Response<ureq::Body>, UpdateError> {
    let mut url = original.clone();
    for hop in 0..=MAX_REDIRECTS {
        check_cancel(cancel)?;
        if !safe_https(&url) {
            return Err(UpdateError::UntrustedUrl);
        }
        let response = agent
            .get(url.as_str())
            .header("User-Agent", "Relayhush-update-check")
            .header("Accept-Encoding", "identity")
            .header(
                "Accept",
                if is_asset {
                    "application/octet-stream"
                } else {
                    "application/vnd.github+json"
                },
            )
            .call()
            .map_err(|_| UpdateError::Network)?;
        check_cancel(cancel)?;
        if matches!(response.status().as_u16(), 301 | 302 | 303 | 307 | 308) {
            if !is_asset || hop == MAX_REDIRECTS {
                return Err(UpdateError::UntrustedUrl);
            }
            let location = response
                .headers()
                .get("location")
                .and_then(|v| v.to_str().ok())
                .ok_or(UpdateError::UntrustedUrl)?;
            url = allowed_redirect(original, &url, location)?;
            continue;
        }
        if response.status().as_u16() != 200 {
            return Err(UpdateError::Network);
        }
        if response
            .headers()
            .get("content-encoding")
            .is_some_and(|h| h.to_str().ok() != Some("identity"))
        {
            return Err(UpdateError::Network);
        }
        return Ok(response);
    }
    Err(UpdateError::UntrustedUrl)
}
fn read_small(
    mut response: ureq::http::Response<ureq::Body>,
    limit: u64,
    cancel: &AtomicBool,
) -> Result<Vec<u8>, UpdateError> {
    if response
        .headers()
        .get("content-length")
        .and_then(|h| h.to_str().ok())
        .and_then(|s| s.parse::<u64>().ok())
        .is_some_and(|n| n > limit)
    {
        return Err(UpdateError::TooLarge);
    }
    let mut rd = response.body_mut().with_config().limit(limit + 1).reader();
    let mut output = Vec::new();
    let mut buf = [0u8; 16 * 1024];
    loop {
        check_cancel(cancel)?;
        let n = rd.read(&mut buf).map_err(|_| UpdateError::Network)?;
        if n == 0 {
            break;
        }
        if output.len() as u64 + n as u64 > limit {
            return Err(UpdateError::TooLarge);
        }
        output.extend_from_slice(&buf[..n]);
    }
    Ok(output)
}
fn platform_supported() -> bool {
    cfg!(all(target_os = "windows", target_arch = "x86_64"))
}
/// Queries only the official GitHub release listing; only use off the rendering thread.
pub fn check_for_update(
    current_version: &str,
    flavor: BuildFlavor,
    channel: Channel,
) -> Result<Option<Offer>, UpdateError> {
    check_for_update_cancellable(current_version, flavor, channel, &AtomicBool::new(false))
}
/// Optional cancellation for a background check. In-flight blocking I/O is bounded
/// by the configured timeout; cancellation is checked between requests and reads.
pub fn check_for_update_cancellable(
    current_version: &str,
    flavor: BuildFlavor,
    channel: Channel,
    cancel: &AtomicBool,
) -> Result<Option<Offer>, UpdateError> {
    if !platform_supported() {
        return Err(UpdateError::Unsupported);
    }
    check_cancel(cancel)?;
    let url = Url::parse(RELEASES).expect("fixed official endpoint");
    let a = agent();
    select_offer(
        &read_small(fetch(&a, &url, false, cancel)?, MAX_METADATA, cancel)?,
        current_version,
        flavor,
        channel,
    )
}
fn verify_checksums(offer: &Offer, bytes: &[u8]) -> Result<(), UpdateError> {
    if bytes.len() as u64 != offer.checksums.size || digest_hex(bytes) != offer.checksums.digest {
        return Err(UpdateError::Integrity);
    }
    let text = std::str::from_utf8(bytes).map_err(|_| UpdateError::Integrity)?;
    let mut found = false;
    let mut names = HashSet::new();
    for line in text.lines() {
        if line.len() < 67 || !line.is_ascii() {
            return Err(UpdateError::Integrity);
        }
        let hash = &line[..64];
        let sep = &line[64..66];
        let name = &line[66..];
        if !valid_digest(hash)
            || !matches!(sep, "  " | " *")
            || name.is_empty()
            || !name
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'.' | b'-' | b'_'))
            || !names.insert(name.to_ascii_lowercase())
        {
            return Err(UpdateError::Integrity);
        }
        if name == offer.asset.name {
            if hash != offer.asset.digest {
                return Err(UpdateError::Integrity);
            }
            found = true;
        }
    }
    if !found {
        return Err(UpdateError::Integrity);
    }
    Ok(())
}
/// Verified ZIP download only. It remains in a random isolated local temp directory;
/// there is no extraction into an existing installation or execution of downloaded code.
pub fn download_verified(
    offer: &Offer,
    cancel: &AtomicBool,
    progress: &mut dyn FnMut(Progress),
) -> Result<VerifiedDownload, UpdateError> {
    if !platform_supported() {
        return Err(UpdateError::Unsupported);
    }
    check_cancel(cancel)?;
    progress(Progress::CheckingChecksums);
    let a = agent();
    let sum = read_small(
        fetch(&a, &offer.checksums.url, true, cancel)?,
        MAX_CHECKSUM,
        cancel,
    )?;
    verify_checksums(offer, &sum)?;
    let mut response = fetch(&a, &offer.asset.url, true, cancel)?;
    if response
        .headers()
        .get("content-length")
        .and_then(|h| h.to_str().ok())
        .and_then(|v| v.parse::<u64>().ok())
        .is_some_and(|n| n != offer.asset.size)
    {
        return Err(UpdateError::Integrity);
    }
    let reader = response
        .body_mut()
        .with_config()
        .limit(offer.asset.size + 1)
        .reader();
    stage_verified(offer, &sum, reader, cancel, progress, None)
}
fn stage_verified(
    offer: &Offer,
    checksum_bytes: &[u8],
    mut reader: impl Read,
    cancel: &AtomicBool,
    progress: &mut dyn FnMut(Progress),
    temp_parent: Option<&Path>,
) -> Result<VerifiedDownload, UpdateError> {
    check_cancel(cancel)?;
    verify_checksums(offer, checksum_bytes)?;
    if offer.asset.size > MAX_DOWNLOAD_BYTES {
        return Err(UpdateError::TooLarge);
    }
    let mut builder = tempfile::Builder::new();
    builder.prefix("relayhush-update-");
    let temp = match temp_parent {
        Some(p) => builder.tempdir_in(p),
        None => builder.tempdir(),
    }
    .map_err(|_| UpdateError::Io)?;
    let path = temp.path().join(&offer.asset.name);
    let mut file = OpenOptions::new()
        .create_new(true)
        .read(true)
        .write(true)
        .open(&path)
        .map_err(|_| UpdateError::Io)?;
    let mut digest = Sha256::new();
    let mut total = 0u64;
    let mut buf = [0u8; 64 * 1024];
    progress(Progress::Downloading {
        received: 0,
        total: offer.asset.size,
    });
    loop {
        check_cancel(cancel)?;
        let n = reader.read(&mut buf).map_err(|_| UpdateError::Network)?;
        if n == 0 {
            break;
        }
        total = total.checked_add(n as u64).ok_or(UpdateError::TooLarge)?;
        if total > offer.asset.size || total > MAX_DOWNLOAD_BYTES {
            return Err(UpdateError::Integrity);
        }
        file.write_all(&buf[..n]).map_err(|_| UpdateError::Io)?;
        digest.update(&buf[..n]);
        progress(Progress::Downloading {
            received: total,
            total: offer.asset.size,
        });
    }
    check_cancel(cancel)?;
    if total != offer.asset.size || format!("{:x}", digest.finalize()) != offer.asset.digest {
        return Err(UpdateError::Integrity);
    }
    file.sync_all().map_err(|_| UpdateError::Io)?;
    file.seek(SeekFrom::Start(0)).map_err(|_| UpdateError::Io)?;
    progress(Progress::ValidatingArchive);
    // A real MSI is inspected read-only via the native OS API, never installed here.
    // Reopen the private staged file read-only before the OS reader accesses its path.
    drop(file);
    let mut opts = OpenOptions::new();
    opts.read(true);
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        opts.share_mode(1).custom_flags(0x0020_0000);
    }
    let mut pinned = opts.open(&path).map_err(|_| UpdateError::Io)?;
    let meta = pinned.metadata().map_err(|_| UpdateError::Io)?;
    if !meta.is_file() || redirected_file(&meta) || meta.len() != offer.size_bytes() {
        return Err(UpdateError::Integrity);
    }
    let mut rehash = Sha256::new();
    loop {
        check_cancel(cancel)?;
        let count = pinned.read(&mut buf).map_err(|_| UpdateError::Io)?;
        if count == 0 {
            break;
        }
        rehash.update(&buf[..count]);
    }
    if format!("{:x}", rehash.finalize()) != offer.asset.digest {
        return Err(UpdateError::Integrity);
    }
    pinned
        .seek(SeekFrom::Start(0))
        .map_err(|_| UpdateError::Io)?;
    validate_download(&mut pinned, &path, offer, cancel)?;
    check_cancel(cancel)?;
    let directory = temp.keep();
    progress(Progress::Complete);
    Ok(VerifiedDownload {
        archive: path,
        directory,
        version: offer.version.clone(),
        flavor: offer.flavor(),
        package_name: offer.asset.name.clone(),
        #[cfg(feature = "portable-provenance")]
        staged_digest: offer.asset.digest.clone(),
        #[cfg(feature = "portable-provenance")]
        staged_size: total,
        #[cfg(feature = "portable-provenance")]
        publisher: None,
    })
}
fn validate_download(
    file: &mut std::fs::File,
    path: &Path,
    offer: &Offer,
    cancel: &AtomicBool,
) -> Result<(), UpdateError> {
    check_cancel(cancel)?;
    if offer.flavor == BuildFlavor::StableInstaller {
        #[cfg(all(windows, feature = "stable-member-package"))]
        {
            return stable_msi::verify(path, offer.version());
        }
        #[cfg(not(all(windows, feature = "stable-member-package")))]
        {
            let _ = path;
            return Err(UpdateError::Unsupported);
        }
    }
    validate_archive(file, offer.flavor, cancel)
}

#[cfg(test)]
mod tests;
