//! Managed-only publisher verification. The success token has no public constructor.
use crate::{BuildFlavor, Offer, UpdateError};
use std::{
    fs::File,
    io::{Seek, SeekFrom},
    path::Path,
    sync::atomic::AtomicBool,
};
#[cfg(any(test, all(windows, target_arch = "x86_64")))]
mod policy;
#[cfg(all(windows, target_arch = "x86_64"))]
mod windows;
// The optional dependency is compiled for non-Windows policy fixtures, but the
// public verification function there always returns Unsupported.
#[cfg(not(all(windows, target_arch = "x86_64")))]
use snap as _;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ProvenanceProgress {
    DownloadingHelper { received: u64, total: u64 },
    CheckingPublisher,
}
/// A verified exact managed ZIP, backed by an owned read-only no-write/no-delete
/// Windows handle. Integrity-only downloads cannot be converted into this token.
pub struct PublisherVerified {
    version: String,
    digest: String,
    commit: String,
    file: File,
}
impl PublisherVerified {
    pub fn version(&self) -> &str {
        &self.version
    }
    pub fn digest(&self) -> &str {
        &self.digest
    }
    pub fn commit(&self) -> &str {
        &self.commit
    }
    pub fn file(&self) -> Result<File, UpdateError> {
        let mut file = self.file.try_clone().map_err(|_| UpdateError::Io)?;
        file.seek(SeekFrom::Start(0)).map_err(|_| UpdateError::Io)?;
        Ok(file)
    }
}
/// Explicit background operation only. No installation, app extraction, launch,
/// credentials, or global helper installation. A pinned official helper is fetched
/// on demand and privately removed after verification. Caller supplies a read-only
/// Windows archive handle that denies writing and deletion; independently re-opened
/// and compared to that handle before use.
pub fn verify_managed_publisher(
    offer: &Offer,
    file: File,
    path: &Path,
    cancel: &AtomicBool,
    progress: &mut dyn FnMut(ProvenanceProgress),
) -> Result<PublisherVerified, UpdateError> {
    if offer.flavor() != BuildFlavor::ManagedTextPreview {
        return Err(UpdateError::Unsupported);
    }
    crate::check_cancel(cancel)?;
    #[cfg(all(windows, target_arch = "x86_64"))]
    {
        windows::verify(offer, file, path, cancel, progress)
    }
    #[cfg(not(all(windows, target_arch = "x86_64")))]
    {
        let _ = (file, path, progress);
        Err(UpdateError::Unsupported)
    }
}
