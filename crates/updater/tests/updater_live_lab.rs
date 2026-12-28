//! Opt-in hosted Windows runtime lab. Public release data only; no install or EXE launch.
use relayhush_updater::{MAX_DOWNLOAD_BYTES, Progress};
use sha2::{Digest, Sha256};
use std::io::Read;
use std::{
    fs,
    path::{Path, PathBuf},
    sync::atomic::{AtomicBool, Ordering},
};

#[test]
fn fixture_cancels_only_after_first_nonzero_partial_download() {
    let mut trace = ProgressTrace::new(100, true);
    let cancel = AtomicBool::new(false);
    trace.record(Progress::CheckingChecksums, &cancel);
    trace.record(
        Progress::Downloading {
            received: 0,
            total: 100,
        },
        &cancel,
    );
    assert!(!cancel.load(Ordering::Acquire));
    trace.record(
        Progress::Downloading {
            received: 42,
            total: 100,
        },
        &cancel,
    );
    assert!(cancel.load(Ordering::Acquire));
    assert!(trace.cancelled_midstream());
}
#[test]
fn fixture_requires_monotonic_complete_validation_progress() {
    let cancel = AtomicBool::new(false);
    let mut good = ProgressTrace::new(100, false);
    for p in [
        Progress::CheckingChecksums,
        Progress::Downloading {
            received: 0,
            total: 100,
        },
        Progress::Downloading {
            received: 50,
            total: 100,
        },
        Progress::Downloading {
            received: 100,
            total: 100,
        },
        Progress::ValidatingArchive,
        Progress::Complete,
    ] {
        good.record(p, &cancel)
    }
    assert!(good.verified_complete());
    let mut bad = ProgressTrace::new(100, false);
    for p in [
        Progress::CheckingChecksums,
        Progress::Downloading {
            received: 0,
            total: 100,
        },
        Progress::Downloading {
            received: 80,
            total: 100,
        },
        Progress::Downloading {
            received: 50,
            total: 100,
        },
        Progress::Downloading {
            received: 100,
            total: 100,
        },
        Progress::ValidatingArchive,
        Progress::Complete,
    ] {
        bad.record(p, &cancel)
    }
    assert!(!bad.verified_complete());
}
#[test]
fn fixture_owned_stage_inventory_ignores_existing_installation() {
    let root = tempfile::tempdir().expect("fixture root");
    fs::create_dir(root.path().join("old-install-guard")).expect("fixture sentinel dir");
    fs::write(
        root.path().join("old-install-guard/relayhush.sqlite"),
        b"old data",
    )
    .expect("fixture sentinel");
    assert!(
        owned_stages(root.path())
            .expect("fixture inventory")
            .is_empty()
    );
    fs::create_dir(root.path().join("relayhush-update-fixture")).expect("fixture stage");
    assert_eq!(
        owned_stages(root.path()).expect("fixture inventory").len(),
        1
    );
    assert_eq!(
        fs::read(root.path().join("old-install-guard/relayhush.sqlite")).expect("fixture data"),
        b"old data"
    );
}

/// The test cancels deterministically on the first *actual* positive, incomplete
/// chunk, not on a timer or pre-cancelled flag. The success path requires the
/// real core's complete progress sequence as well as a verified result.
struct ProgressTrace {
    total: u64,
    cancel_on_partial: bool,
    checking: bool,
    downloading: bool,
    received: u64,
    validating: bool,
    complete: bool,
    cancellation_requested: bool,
    valid: bool,
}
impl ProgressTrace {
    fn new(total: u64, cancel_on_partial: bool) -> Self {
        Self {
            total,
            cancel_on_partial,
            checking: false,
            downloading: false,
            received: 0,
            validating: false,
            complete: false,
            cancellation_requested: false,
            valid: total > 0,
        }
    }
    fn record(&mut self, progress: Progress, cancel: &AtomicBool) {
        match progress {
            Progress::CheckingChecksums => {
                self.valid &= !self.checking && !self.downloading && !self.complete;
                self.checking = true;
            }
            Progress::Downloading { received, total } => {
                self.valid &= self.checking
                    && !self.validating
                    && !self.complete
                    && !self.cancellation_requested
                    && total == self.total
                    && received <= total
                    && received >= self.received
                    && (self.downloading || received == 0);
                self.downloading = true;
                self.received = received;
                if self.cancel_on_partial && self.valid && received > 0 && received < total {
                    self.cancellation_requested = true;
                    cancel.store(true, Ordering::Release);
                }
            }
            Progress::ValidatingArchive => {
                self.valid &= self.checking
                    && self.downloading
                    && self.received == self.total
                    && !self.validating
                    && !self.complete
                    && !self.cancellation_requested;
                self.validating = true;
            }
            #[cfg(feature = "portable-provenance")]
            Progress::DownloadingPublisherHelper { .. } | Progress::CheckingPublisher => {
                self.valid = false; // integrity-only download must never opt in
            }
            Progress::Complete => {
                self.valid &= self.validating && !self.complete && !self.cancellation_requested;
                self.complete = true;
            }
        }
    }
    fn cancelled_midstream(&self) -> bool {
        self.valid
            && self.cancellation_requested
            && self.received > 0
            && self.received < self.total
            && !self.validating
            && !self.complete
    }
    fn verified_complete(&self) -> bool {
        self.valid
            && self.checking
            && self.downloading
            && self.received == self.total
            && self.validating
            && self.complete
            && !self.cancellation_requested
    }
}
fn owned_stages(parent: &Path) -> std::io::Result<Vec<PathBuf>> {
    let mut result = Vec::new();
    for entry in fs::read_dir(parent)? {
        let entry = entry?;
        if entry
            .file_name()
            .to_string_lossy()
            .starts_with("relayhush-update-")
        {
            if !entry.file_type()?.is_dir() {
                return Err(std::io::Error::other("unexpected staging entry"));
            }
            result.push(entry.path());
        }
    }
    Ok(result)
}

/// Independent immutable release pin supplied by the maintainer only after the
/// public release metadata and separately calculated ZIP digest agree.
struct PinnedAsset {
    size: u64,
    sha256: String,
}
impl PinnedAsset {
    fn parse(size: &str, sha256: &str) -> Option<Self> {
        let count = size.parse::<u64>().ok()?;
        if count == 0
            || count > MAX_DOWNLOAD_BYTES
            || count.to_string() != size
            || sha256.len() != 64
            || !sha256
                .bytes()
                .all(|b| b.is_ascii_digit() || matches!(b, b'a'..=b'f'))
        {
            return None;
        }
        Some(Self {
            size: count,
            sha256: sha256.into(),
        })
    }
}
/// A second streaming hash of the staged artifact, independent of the core's
/// verification path. The pin is a release-test expectation, not a signature.
fn file_matches_pin(path: &Path, pin: &PinnedAsset) -> bool {
    let Ok(mut file) = fs::File::open(path) else {
        return false;
    };
    let mut sha = Sha256::new();
    let mut total = 0u64;
    let mut buf = [0u8; 64 * 1024];
    loop {
        let Ok(n) = file.read(&mut buf) else {
            return false;
        };
        if n == 0 {
            break;
        }
        total = match total.checked_add(n as u64) {
            Some(v) if v <= pin.size => v,
            _ => return false,
        };
        sha.update(&buf[..n]);
    }
    total == pin.size && format!("{:x}", sha.finalize()) == pin.sha256
}

mod windows_live {
    use super::*;
    use relayhush_updater::{
        BuildFlavor, Channel, UpdateError, check_for_update, download_verified,
    };
    const EXPECTED: &str = "0.1.0-alpha.2";
    const CURRENT: &str = "0.1.0-alpha.1";
    const FILENAME: &str = "relayhush-0.1.0-alpha.2-windows-x64-text-preview.zip";
    const OLD_FILES: [(&str, &[u8]); 3] = [
        (
            "relayhush-desktop.exe",
            b"dummy previous desktop; non-executable",
        ),
        (
            "relayhush-server.exe",
            b"dummy previous server; non-executable",
        ),
        (
            "relayhush.sqlite",
            b"dummy previous database; preserve exactly",
        ),
    ];
    fn runtime_supported() -> bool {
        cfg!(all(target_os = "windows", target_arch = "x86_64"))
    }
    fn old_intact(old: &Path) -> bool {
        fs::read_dir(old).is_ok_and(|entries| entries.count() == OLD_FILES.len())
            && OLD_FILES.iter().all(|(name, expected)| {
                fs::read(old.join(name)).is_ok_and(|content| content == *expected)
            })
    }
    // Ignored in every normal test suite, even on Windows. The separate branch
    // workflow explicitly opts in only AFTER the expected public release exists.
    #[test]
    #[ignore = "requires explicit isolated Windows x64 public-alpha2 runtime lab"]
    fn official_alpha2_manual_update_runtime() {
        // Compile the orchestration in local offline tests on every host; the
        // ignored live entry refuses non-Windows before reading env or networking.
        assert!(
            runtime_supported(),
            "live lab requires Windows x64 hosted runner"
        );
        assert!(
            std::env::var("RELAYHUSH_UPDATER_LAB_RUN")
                .is_ok_and(|v| v == "approved-public-release"),
            "lab opt-in missing"
        );
        assert!(
            std::env::var("RELAYHUSH_UPDATER_LAB_EXPECTED").is_ok_and(|v| v == EXPECTED),
            "unexpected lab release selection"
        );
        let pinned = PinnedAsset::parse(
            &std::env::var("RELAYHUSH_UPDATER_LAB_SIZE").expect("pinned release size missing"),
            &std::env::var("RELAYHUSH_UPDATER_LAB_SHA256").expect("pinned release digest missing"),
        )
        .expect("exact release size/digest pin required before any network access");
        assert!(
            pinned.size > 64 * 1024,
            "pinned archive too small for deterministic partial cancellation"
        );
        let configured = PathBuf::from(
            std::env::var_os("RELAYHUSH_UPDATER_LAB_TEMP").expect("isolated lab root missing"),
        );
        let temp = std::env::temp_dir();
        let root = fs::canonicalize(&configured).expect("isolated lab root unavailable");
        assert!(
            fs::canonicalize(&temp).is_ok_and(|actual| actual == root),
            "OS temp directory is not the isolated lab root"
        );
        assert!(
            fs::read_dir(&root)
                .expect("lab root inventory unavailable")
                .next()
                .is_none(),
            "lab root must initially be empty"
        );
        let old = root.join("old-install-guard");
        fs::create_dir(&old).expect("dummy install create failed");
        for (name, data) in OLD_FILES {
            fs::write(old.join(name), data).expect("dummy sentinel create failed");
        }
        assert!(old_intact(&old), "dummy old install damaged");
        println!("PASS updater.live.isolated-windows-x64");

        let offer = check_for_update(CURRENT, BuildFlavor::TextPreview, Channel::Alpha)
            .expect("official release check failed")
            .expect("exact matching public alpha2 offer missing");
        assert!(
            offer.version() == EXPECTED
                && offer.asset_name() == FILENAME
                && offer.flavor() == BuildFlavor::TextPreview
                && offer.size_bytes() == pinned.size,
            "unexpected official release or package"
        );
        assert!(old_intact(&old), "check altered dummy old install");
        println!("PASS updater.live.exact-public-alpha2-offer");
        assert!(
            check_for_update(EXPECTED, BuildFlavor::TextPreview, Channel::Alpha)
                .expect("same-version check failed")
                .is_none(),
            "equal or newer unexpected result"
        );
        assert!(
            check_for_update(CURRENT, BuildFlavor::NativeVoice, Channel::Alpha)
                .expect("voice-flavor check failed")
                .is_none(),
            "text preview offered to native voice build"
        );
        println!("PASS updater.live.no-downgrade-or-voice-mismatch");

        let cancel = AtomicBool::new(false);
        let mut trace = ProgressTrace::new(offer.size_bytes(), true);
        let baseline = owned_stages(&root).expect("initial staging inventory failed");
        assert!(baseline.is_empty(), "unexpected initial updater files");
        let result = download_verified(&offer, &cancel, &mut |event| trace.record(event, &cancel));
        match result {
            Err(UpdateError::Cancelled) => {}
            Ok(verified) => {
                let _ = verified.discard();
                panic!("cancellation unexpectedly returned a verified download")
            }
            Err(_) => panic!("cancellation did not return the cancelled result"),
        }
        assert!(
            trace.cancelled_midstream(),
            "no deterministic partial-progress cancellation observed"
        );
        assert!(
            owned_stages(&root)
                .expect("cancel staging inventory failed")
                .is_empty(),
            "cancelled stage remains"
        );
        assert!(old_intact(&old), "cancel altered dummy old install");
        println!("PASS updater.live.midstream-cancel-and-cleanup");

        let cancel = AtomicBool::new(false);
        let mut trace = ProgressTrace::new(offer.size_bytes(), false);
        let verified =
            download_verified(&offer, &cancel, &mut |event| trace.record(event, &cancel))
                .expect("official digest manifest or ZIP verification failed");
        let staged_ok = trace.verified_complete()
            && verified.version() == EXPECTED
            && !verified.signature_verified()
            && verified
                .archive_path()
                .file_name()
                .is_some_and(|n| n == FILENAME)
            && verified.archive_path().parent() == Some(verified.directory())
            && verified
                .directory()
                .parent()
                .is_some_and(|p| fs::canonicalize(p).is_ok_and(|actual| actual == root))
            && fs::metadata(verified.archive_path())
                .is_ok_and(|m| m.is_file() && m.len() == offer.size_bytes())
            && owned_stages(&root).is_ok_and(|paths| {
                paths.len() == 1
                    && fs::canonicalize(&paths[0]).is_ok_and(|actual| {
                        fs::canonicalize(verified.directory())
                            .is_ok_and(|expected| actual == expected)
                    })
            });
        if !staged_ok {
            let _ = verified.discard();
            panic!("unexpected verified staging result")
        }
        // Independently check the staged archive against the exact release pin;
        // even successful core verification cannot substitute other bytes.
        if !file_matches_pin(verified.archive_path(), &pinned) {
            let _ = verified.discard();
            panic!("staged archive differs from independently pinned release bytes/digest")
        }
        println!("PASS updater.live.official-sha256-manifest-and-zip");
        println!("PASS updater.live.independent-exact-release-rehash");
        println!("PASS updater.live.unsigned-manual-only");
        // Deliberately do not extract, open the folder, launch a downloaded EXE,
        // run --self-check on it, or copy any file into the sentinel installation.
        verified.discard().expect("verified archive discard failed");
        assert!(
            owned_stages(&root)
                .expect("final staging inventory failed")
                .is_empty(),
            "verified ZIP left after explicit discard"
        );
        assert!(
            old_intact(&old),
            "manual download/discard altered dummy old install"
        );
        println!("PASS updater.live.discard-and-old-install-preserved");
        println!("PASS updater.live.complete-no-execution-or-installation");
    }
}

#[test]
fn fixture_pin_rejects_placeholder_and_noncanonical_or_oversized_values() {
    let good = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";
    assert!(PinnedAsset::parse("3", good).is_some());
    assert!(PinnedAsset::parse("REPLACE_AFTER_PUBLIC_RELEASE", good).is_none());
    assert!(PinnedAsset::parse("3", "REPLACE_AFTER_PUBLIC_RELEASE").is_none());
    assert!(PinnedAsset::parse("03", good).is_none());
    assert!(PinnedAsset::parse("67108865", good).is_none());
    assert!(PinnedAsset::parse("3", &good.to_ascii_uppercase()).is_none());
}
#[test]
fn fixture_independent_pin_rehash_checks_exact_bytes_and_digest() {
    let root = tempfile::tempdir().expect("pin fixture root");
    let file = root.path().join("fixture.zip");
    fs::write(&file, b"abc").expect("fixture bytes");
    let pin = PinnedAsset::parse(
        "3",
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
    )
    .expect("fixture pin");
    assert!(file_matches_pin(&file, &pin));
    fs::write(&file, b"abd").expect("same-length modified bytes");
    assert!(!file_matches_pin(&file, &pin));
    fs::write(&file, b"abcd").expect("wrong-size bytes");
    assert!(!file_matches_pin(&file, &pin));
}
