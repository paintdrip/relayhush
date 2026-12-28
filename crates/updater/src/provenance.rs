//! Explicitly opted-in portable publisher verification; no apply, app launch,
//! managed flavor, automatic download, or public constructor for a proof token.
use crate::{BuildFlavor, Offer, Progress, UpdateError, VerifiedDownload};
#[cfg(all(windows, target_arch = "x86_64"))]
use std::fs::File;
use std::sync::atomic::AtomicBool;

#[cfg(any(test, all(windows, target_arch = "x86_64")))]
mod policy;
#[cfg(all(windows, target_arch = "x86_64"))]
mod windows;

// Keep the exact optional dependency available for non-Windows policy tests.
// The public opt-in refuses unsupported hosts before any network call.
#[cfg(not(all(windows, target_arch = "x86_64")))]
use snap as _;

#[cfg(all(windows, target_arch = "x86_64"))]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum ProvenanceProgress {
    DownloadingHelper { received: u64, total: u64 },
    CheckingPublisher,
}

/// Opaque evidence for these exact held bytes, not an installer or Authenticode
/// claim. The read-only handle denies writes and deletion while the token lives.
#[derive(Debug)]
pub(super) struct PublisherVerified {
    pub(super) version: String,
    pub(super) digest: String,
    pub(super) commit: String,
    #[cfg(all(windows, target_arch = "x86_64"))]
    _file: File,
}

impl PublisherVerified {
    #[cfg(all(test, windows, target_arch = "x86_64"))]
    fn file(&self) -> Result<File, UpdateError> {
        use std::io::{Seek, SeekFrom};
        let mut file = self._file.try_clone().map_err(|_| UpdateError::Io)?;
        file.seek(SeekFrom::Start(0)).map_err(|_| UpdateError::Io)?;
        Ok(file)
    }
}

/// Opt-in by calling this separate public operation, only after explicit user
/// consent to downloading and running a ~15 MB pinned official GitHub helper.
/// No default-download code calls this. It accepts official packaged clients only,
/// checks exact held ZIP/checksum bytes, and never extracts or executes that ZIP.
pub fn download_publisher_verified(
    offer: &Offer,
    cancel: &AtomicBool,
    progress: &mut dyn FnMut(Progress),
) -> Result<VerifiedDownload, UpdateError> {
    if !matches!(
        offer.flavor(),
        BuildFlavor::TextPreview | BuildFlavor::StablePortable | BuildFlavor::StableInstaller
    ) || !crate::platform_supported()
    {
        return Err(UpdateError::Unsupported);
    }
    crate::check_cancel(cancel)?;
    #[cfg(all(windows, target_arch = "x86_64"))]
    {
        let download = crate::download_verified(offer, cancel, &mut |event| {
            if event != Progress::Complete {
                progress(event);
            }
        })?;
        progress(Progress::CheckingPublisher);
        let proof = windows::verify_download(offer, &download, cancel, &mut |event| match event {
            ProvenanceProgress::DownloadingHelper { received, total } => {
                progress(Progress::DownloadingPublisherHelper { received, total })
            }
            ProvenanceProgress::CheckingPublisher => progress(Progress::CheckingPublisher),
        });
        finish_publisher(download, proof, cancel, progress)
    }
    #[cfg(not(all(windows, target_arch = "x86_64")))]
    {
        let _ = progress;
        Err(UpdateError::Unsupported)
    }
}

// Keep the integrity-only stage private until all publisher gates pass;
// failure, timeout or cancellation can never return it as authenticated.
#[cfg(any(test, all(windows, target_arch = "x86_64")))]
pub(super) fn finish_publisher(
    mut download: VerifiedDownload,
    proof: Result<PublisherVerified, UpdateError>,
    cancel: &AtomicBool,
    progress: &mut dyn FnMut(Progress),
) -> Result<VerifiedDownload, UpdateError> {
    match proof {
        Ok(token) => {
            if let Err(error) = crate::check_cancel(cancel) {
                drop(token);
                let _ = download.discard();
                return Err(error);
            }
            download.publisher = Some(token);
            progress(Progress::Complete);
            Ok(download)
        }
        Err(error) => {
            let _ = download.discard();
            Err(error)
        }
    }
}
