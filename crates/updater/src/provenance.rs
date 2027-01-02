//! Explicitly opted-in portable publisher verification; no apply, app launch,
//! managed flavor, automatic download, or public constructor for a proof token.
use crate::{Channel, Offer, Progress, UpdateError, VerifiedDownload};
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
    pub(super) _file: File,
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
    if !offer.flavor().publisher_verification_supported() || !crate::platform_supported() {
        return Err(UpdateError::Unsupported);
    }
    crate::check_cancel(cancel)?;
    let download = crate::download_verified(offer, cancel, &mut |event| {
        if event != Progress::Complete {
            progress(event);
        }
    })?;
    verify_staged_publisher(offer, download, cancel, progress)
}

/// This check admits a single previously staged file to the *real* verifier. It
/// never creates publisher evidence or substitutes for the subsequent held-file
/// rehash, read-only package validation, signed manifest, and two attestations.
pub(super) fn staged_offer_agrees(offer: &Offer, download: &VerifiedDownload) -> bool {
    let Ok(v) = semver::Version::parse(download.version()) else {
        return false;
    };
    let kind = offer.flavor();
    kind.publisher_verification_supported()
        && download.flavor() == kind
        && download.version() == offer.version()
        && v.to_string() == offer.version()
        && match kind.channel() {
            Channel::Alpha => crate::alpha(&v),
            Channel::Stable => v.pre.is_empty() && v.build.is_empty(),
        }
        && offer.asset_name() == kind.asset_name(&v)
        && download.package_name() == offer.asset_name()
        && download.archive_path().parent() == Some(download.directory())
        && download.archive_path().file_name() == Some(std::ffi::OsStr::new(offer.asset_name()))
        && download.staged_digest == offer.sha256()
        && download.staged_size == offer.size_bytes()
}

/// Separate, explicit consent to fetching and executing the pinned temporary
/// official GitHub verifier. Reuse this owned download; never request another
/// package, open an installer, or grant a weaker kind of publisher proof.
/// An unsuccessful attempt cleans up only its owned staging file.
pub fn verify_staged_publisher(
    offer: &Offer,
    download: VerifiedDownload,
    cancel: &AtomicBool,
    progress: &mut dyn FnMut(Progress),
) -> Result<VerifiedDownload, UpdateError> {
    if !staged_offer_agrees(offer, &download) {
        let _ = download.discard();
        return Err(UpdateError::PublisherVerification);
    }
    if !crate::platform_supported() {
        let _ = download.discard();
        return Err(UpdateError::Unsupported);
    }
    if let Err(e) = crate::check_cancel(cancel) {
        let _ = download.discard();
        return Err(e);
    }
    #[cfg(all(windows, target_arch = "x86_64"))]
    {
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
        let _ = download.discard();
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
            if token.version != download.version || token.digest != download.staged_digest {
                drop(token);
                let _ = download.discard();
                return Err(UpdateError::PublisherVerification);
            }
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
