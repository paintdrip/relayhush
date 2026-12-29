//! Offline inert byte fixtures. A stage may enter the verifier, never earn a signature here.
use super::*;

fn stable_offer(kind: BuildFlavor, bytes: &[u8]) -> (Offer, Vec<u8>) {
    let tag = "v0.2.1";
    let asset_name = kind.asset_name(&Version::parse("0.2.1").unwrap());
    let sum = format!("{}  {asset_name}\n", digest_hex(bytes)).into_bytes();
    let releases = json!([{"tag_name":tag,"draft":false,"prerelease":false,"html_url":format!("{ROOT}/tag/{tag}"),"assets":[asset(tag,&asset_name,bytes),asset(tag,"SHA256SUMS.txt",&sum)]}]);
    (
        select_offer(
            &serde_json::to_vec(&releases).unwrap(),
            "0.2.0",
            kind,
            Channel::Stable,
        )
        .unwrap()
        .unwrap(),
        sum,
    )
}
fn portable_bytes() -> Vec<u8> {
    zip_with(&[
        ("relayhush-desktop.exe", pe(0x8664)),
        ("LICENSE", b"MIT".to_vec()),
        ("WINDOWS-NATIVE-PREVIEW.md", b"fixture".to_vec()),
        ("BUILD-INFO.json", b"{}".to_vec()),
        ("sbom-desktop.cdx.json", b"{}".to_vec()),
        ("native-components.json", b"{}".to_vec()),
        ("PACKAGE-MANIFEST.json", b"{}".to_vec()),
        ("CANDIDATE-PACKAGE-MANIFEST.json", b"{}".to_vec()),
        (
            "relayhush-installation.txt",
            b"relayhush-windows-x64-portable-v1\n".to_vec(),
        ),
        ("third-party/native/NOTICE", b"notice".to_vec()),
        ("third-party/rust/fixture/LICENSE", b"notice".to_vec()),
        ("third-party/rust-toolchain/LICENSE", b"notice".to_vec()),
    ])
}
fn expect_stage(kind: BuildFlavor, data: &[u8], offer: Offer, sum: &[u8]) {
    let root = tempfile::tempdir().unwrap();
    let cancel = AtomicBool::new(false);
    let mut held = stage_verified(
        &offer,
        sum,
        Cursor::new(data),
        &cancel,
        &mut |_| {},
        Some(root.path()),
    )
    .unwrap();
    assert_eq!(held.flavor(), kind);
    assert_eq!(held.archive_path().file_name().unwrap(), offer.asset_name());
    assert!(!held.signature_verified());
    assert_eq!(
        provenance::staged_offer_agrees(&offer, &held),
        kind.publisher_verification_supported()
    );
    if kind.publisher_verification_supported() {
        let mut wrong = offer.clone();
        wrong.flavor = BuildFlavor::NativeVoice;
        assert!(!provenance::staged_offer_agrees(&wrong, &held));
        let mut wrong = offer.clone();
        wrong.version = "0.2.9".into();
        assert!(!provenance::staged_offer_agrees(&wrong, &held));
        let mut wrong = offer.clone();
        wrong.asset.digest = "0".repeat(64);
        assert!(!provenance::staged_offer_agrees(&wrong, &held));
        let mut wrong = offer.clone();
        wrong.asset.name = "other-package.zip".into();
        assert!(!provenance::staged_offer_agrees(&wrong, &held));
        let mut wrong = offer.clone();
        wrong.asset.size += 1;
        assert!(!provenance::staged_offer_agrees(&wrong, &held));
        let owned = held.archive.clone();
        held.archive = root.path().join(offer.asset_name());
        assert!(!provenance::staged_offer_agrees(&offer, &held));
        held.archive = owned;
    }
    assert!(!held.signature_verified());
    held.discard().unwrap();
}
#[test]
fn actual_inert_archive_and_matching_held_receipt_only_enter_the_publisher_gate() {
    assert!(BuildFlavor::TextPreview.publisher_verification_supported());
    assert!(!BuildFlavor::NativeVoice.publisher_verification_supported());
    for kind in [BuildFlavor::StablePortable, BuildFlavor::StableInstaller] {
        assert_eq!(
            kind.publisher_verification_supported(),
            cfg!(feature = "stable-member-package")
        );
    }
    let bytes = valid_zip();
    let (offer, sum) = fixture_offer(&bytes);
    expect_stage(BuildFlavor::TextPreview, &bytes, offer, &sum);
    let bytes = portable_bytes();
    let (offer, sum) = stable_offer(BuildFlavor::StablePortable, &bytes);
    expect_stage(BuildFlavor::StablePortable, &bytes, offer, &sum);
}
#[cfg(all(windows, feature = "stable-member-package"))]
#[test]
#[ignore = "requires the separately generated inert read-only MSI identity fixtures"]
fn held_stable_msi_enters_same_gate_without_running_a_helper_or_installer() {
    let root = PathBuf::from(std::env::var_os("RELAYHUSH_MSI_IDENTITY_FIXTURES").unwrap());
    let bytes = fs::read(root.join("good.msi")).unwrap();
    let (offer, sum) = stable_offer(BuildFlavor::StableInstaller, &bytes);
    expect_stage(BuildFlavor::StableInstaller, &bytes, offer, &sum);
    #[cfg(target_arch = "x86_64")]
    replaced_held_file(BuildFlavor::StableInstaller, &bytes);
    println!(
        "READONLY_STABLE_MSI_STAGE_AND_PUBLISHER_SCOPE_PASS no_network_helper_install_or_signature_claim"
    );
}

#[test]
fn explicit_incompatible_staged_request_refuses_before_helper_or_network_and_leaves_existing_install()
 {
    let root = tempfile::tempdir().unwrap();
    let previous = root.path().join("existing-install.txt");
    fs::write(&previous, b"untouched").unwrap();
    let data = valid_zip();
    let (offer, sum) = fixture_offer(&data);
    let cancel = AtomicBool::new(false);
    let held = stage_verified(
        &offer,
        &sum,
        Cursor::new(data),
        &cancel,
        &mut |_| {},
        Some(root.path()),
    )
    .unwrap();
    assert!(held.can_verify_publisher_for(&offer));
    let owned = held.directory().to_owned();
    let mut other = offer.clone();
    other.asset.digest = "0".repeat(64);
    assert!(!held.can_verify_publisher_for(&other));
    assert!(matches!(
        verify_staged_publisher(&other, held, &cancel, &mut |_| panic!(
            "incompatible: never start helper, requests or progress"
        )),
        Err(UpdateError::PublisherVerification)
    ));
    assert!(!owned.exists());
    assert_eq!(fs::read(previous).unwrap(), b"untouched");
}

#[cfg(all(windows, target_arch = "x86_64", feature = "stable-member-package"))]
fn replaced_held_file(kind: BuildFlavor, data: &[u8]) {
    let root = tempfile::tempdir().unwrap();
    let (offer, sum) = stable_offer(kind, data);
    let cancel = AtomicBool::new(false);
    let held = stage_verified(
        &offer,
        &sum,
        Cursor::new(data),
        &cancel,
        &mut |_| {},
        Some(root.path()),
    )
    .unwrap();
    let owned = held.directory().to_owned();
    assert!(held.can_verify_publisher_for(&offer));
    assert!(!held.signature_verified());
    let mut changed = data.to_vec();
    let last = changed.last_mut().unwrap();
    *last ^= 1;
    fs::write(held.archive_path(), changed).unwrap();
    let mut events = vec![];
    let result = verify_staged_publisher(&offer, held, &cancel, &mut |event| events.push(event));
    assert!(matches!(result, Err(UpdateError::Integrity)));
    assert_eq!(events, [Progress::CheckingPublisher]);
    assert!(!owned.exists());
}

#[cfg(all(windows, target_arch = "x86_64", feature = "stable-member-package"))]
#[test]
fn real_stable_zip_publisher_rechecks_actual_changed_held_bytes_before_fetching_trust_or_helper() {
    replaced_held_file(BuildFlavor::StablePortable, &portable_bytes());
}
