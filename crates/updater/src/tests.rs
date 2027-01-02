use super::*;
use serde_json::json;
use std::{
    io::{Cursor, Write},
    sync::atomic::AtomicBool,
};
fn asset(tag: &str, name: &str, bytes: &[u8]) -> serde_json::Value {
    json!({"name":name,"state":"uploaded","size":bytes.len(),"digest":format!("sha256:{}",digest_hex(bytes)),"browser_download_url":format!("https://github.com/paintdrip/relayhush/releases/download/{tag}/{name}")})
}
fn release(version: &str, flavor: BuildFlavor, zip_bytes: &[u8]) -> (serde_json::Value, Vec<u8>) {
    let tag = format!("v{version}");
    let name = format!("relayhush-{version}-windows-x64-{}.zip", flavor.suffix());
    let sum = format!("{}  {name}\n", digest_hex(zip_bytes)).into_bytes();
    (
        json!({"tag_name":tag,"draft":false,"prerelease":true,"html_url":format!("https://github.com/paintdrip/relayhush/releases/tag/{tag}"),"body":"alpha notes","assets":[asset(&tag,&name,zip_bytes),asset(&tag,"SHA256SUMS.txt",&sum)]}),
        sum,
    )
}
fn pe(machine: u16) -> Vec<u8> {
    let mut b = vec![0u8; 1024];
    b[..2].copy_from_slice(b"MZ");
    b[60..64].copy_from_slice(&128u32.to_le_bytes());
    b[128..132].copy_from_slice(b"PE\0\0");
    b[132..134].copy_from_slice(&machine.to_le_bytes());
    b[134..136].copy_from_slice(&1u16.to_le_bytes());
    b[148..150].copy_from_slice(&112u16.to_le_bytes());
    b[150..152].copy_from_slice(&2u16.to_le_bytes());
    b[152..154].copy_from_slice(&0x20bu16.to_le_bytes());
    b[212..216].copy_from_slice(&512u32.to_le_bytes());
    b
}
fn zip_with(entries: &[(&str, Vec<u8>)]) -> Vec<u8> {
    let mut z = zip::ZipWriter::new(Cursor::new(Vec::new()));
    for (n, b) in entries {
        z.start_file(
            *n,
            zip::write::SimpleFileOptions::default()
                .compression_method(zip::CompressionMethod::Stored),
        )
        .unwrap();
        z.write_all(b).unwrap()
    }
    z.finish().unwrap().into_inner()
}
fn valid_zip() -> Vec<u8> {
    zip_with(&[
        ("relayhush-desktop.exe", pe(0x8664)),
        ("relayhush-server.exe", pe(0x8664)),
        ("LICENSE", b"MIT".to_vec()),
        ("third-party/notice.txt", b"notices".to_vec()),
    ])
}
#[test]
fn selects_newer_alpha_matching_exact_flavor_only() {
    let z = valid_zip();
    let (old, _) = release("0.1.0-alpha.1", BuildFlavor::TextPreview, &z);
    let (new, _) = release("0.1.0-alpha.2", BuildFlavor::TextPreview, &z);
    let (voice, _) = release("0.1.0-alpha.3", BuildFlavor::NativeVoice, &z);
    let result = select_offer(
        &serde_json::to_vec(&json!([voice, new, old])).unwrap(),
        "0.1.0-alpha.1",
        BuildFlavor::TextPreview,
        Channel::Alpha,
    )
    .unwrap()
    .unwrap();
    assert_eq!(result.version(), "0.1.0-alpha.2");
}
#[test]
fn drafts_stable_equal_downgrades_wrong_arch_and_source_never_offer() {
    let z = valid_zip();
    let (mut draft, _) = release("0.1.0-alpha.3", BuildFlavor::TextPreview, &z);
    draft["draft"] = json!(true);
    let (equal, _) = release("0.1.0-alpha.2", BuildFlavor::TextPreview, &z);
    let (old, _) = release("0.1.0-alpha.1", BuildFlavor::TextPreview, &z);
    let (mut wrong, _) = release("0.1.0-alpha.4", BuildFlavor::TextPreview, &z);
    wrong["assets"][0]["name"] = json!("relayhush-0.1.0-alpha.4-linux-x64-text-preview.zip");
    let (mut stable, _) = release("0.1.1", BuildFlavor::TextPreview, &z);
    stable["prerelease"] = json!(false);
    let (mut source, _) = release("0.1.0-alpha.5", BuildFlavor::TextPreview, &z);
    source["assets"][0]["name"] = json!("relayhush-0.1.0-alpha.5-source.zip");
    assert!(
        select_offer(
            &serde_json::to_vec(&json!([draft, equal, old, wrong, stable, source])).unwrap(),
            "0.1.0-alpha.2",
            BuildFlavor::TextPreview,
            Channel::Alpha
        )
        .unwrap()
        .is_none()
    )
}
#[test]
fn malformed_asset_digest_or_wrong_url_rejected() {
    let z = valid_zip();
    let (mut r, _) = release("0.1.0-alpha.2", BuildFlavor::TextPreview, &z);
    r["assets"][0]["digest"] = json!(null);
    assert!(
        select_offer(
            &serde_json::to_vec(&json!([r])).unwrap(),
            "0.1.0-alpha.1",
            BuildFlavor::TextPreview,
            Channel::Alpha
        )
        .is_err()
    );
    let (mut r, _) = release("0.1.0-alpha.2", BuildFlavor::TextPreview, &z);
    r["assets"][0]["browser_download_url"] = json!("https://github.com/evil/path.zip");
    assert!(
        select_offer(
            &serde_json::to_vec(&json!([r])).unwrap(),
            "0.1.0-alpha.1",
            BuildFlavor::TextPreview,
            Channel::Alpha
        )
        .is_err()
    )
}
#[test]
fn redirect_policy_only_official_https_assets_and_cdn() {
    let original = url::Url::parse(
        "https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.2/a.zip",
    )
    .unwrap();
    assert!(
        allowed_redirect(
            &original,
            &original,
            "https://release-assets.githubusercontent.com/github-production-release-asset/a?sig=abc"
        )
        .is_ok()
    );
    for bad in [
        "http://release-assets.githubusercontent.com/a",
        "https://evil.example/a",
        "https://release-assets.githubusercontent.com.evil.example/a",
        "https://u:pw@release-assets.githubusercontent.com/a",
        "https://github.com/other/repo/releases/download/v1/a.zip",
        "https://release-assets.githubusercontent.com:8443/a",
    ] {
        assert!(
            allowed_redirect(&original, &original, bad).is_err(),
            "{bad}"
        )
    }
}
#[test]
fn checksum_exact_unique_filename_and_both_digests() {
    let z = valid_zip();
    let (r, sum) = release("0.1.0-alpha.2", BuildFlavor::TextPreview, &z);
    let offer = select_offer(
        &serde_json::to_vec(&json!([r])).unwrap(),
        "0.1.0-alpha.1",
        BuildFlavor::TextPreview,
        Channel::Alpha,
    )
    .unwrap()
    .unwrap();
    assert!(verify_checksums(&offer, &sum).is_ok());
    let mut dup = sum.clone();
    dup.extend_from_slice(&sum);
    assert!(verify_checksums(&offer, &dup).is_err());
    let mut tampered = sum;
    tampered[0] = b'0';
    assert!(verify_checksums(&offer, &tampered).is_err())
}
#[test]
fn accepts_exact_portable_zip_and_rejects_bad_paths_arch_and_payloads() {
    let cancel = AtomicBool::new(false);
    assert!(validate_archive(Cursor::new(valid_zip()), BuildFlavor::TextPreview, &cancel).is_ok());
    for path in [
        "../escape.txt",
        "third-party/CON.txt",
        "third-party/CLOCK$.txt",
        "third-party/foo~1.txt",
        "third-party/file.txt:ads",
        "third-party/a. ",
        "third-party/evil.dll",
        "third-party/evil.exe",
        "third-party\\evil.txt",
        "C:/escape.txt",
    ] {
        let z = zip_with(&[
            ("relayhush-desktop.exe", pe(0x8664)),
            ("relayhush-server.exe", pe(0x8664)),
            (path, b"x".to_vec()),
        ]);
        assert!(
            validate_archive(Cursor::new(z), BuildFlavor::TextPreview, &cancel).is_err(),
            "{path}"
        );
    }
    let z = zip_with(&[
        ("relayhush-desktop.exe", pe(0x014c)),
        ("relayhush-server.exe", pe(0x8664)),
    ]);
    assert!(validate_archive(Cursor::new(z), BuildFlavor::TextPreview, &cancel).is_err());
    let z = zip_with(&[
        ("relayhush-desktop.exe", pe(0x8664)),
        ("relayhush-server.exe", pe(0x8664)),
        ("third-party/Foo", b"x".to_vec()),
        ("third-party/foo", b"y".to_vec()),
    ]);
    assert!(validate_archive(Cursor::new(z), BuildFlavor::TextPreview, &cancel).is_err())
}

fn fixture_offer(z: &[u8]) -> (Offer, Vec<u8>) {
    let (r, s) = release("0.1.0-alpha.2", BuildFlavor::TextPreview, z);
    (
        select_offer(
            &serde_json::to_vec(&json!([r])).unwrap(),
            "0.1.0-alpha.1",
            BuildFlavor::TextPreview,
            Channel::Alpha,
        )
        .unwrap()
        .unwrap(),
        s,
    )
}
#[test]
fn verified_download_is_unsigned_manual_only_and_discard_does_not_touch_install() {
    let root = tempfile::tempdir().unwrap();
    let installed = root.path().join("installation");
    fs::create_dir(&installed).unwrap();
    fs::write(installed.join("relayhush-desktop.exe"), b"old exe").unwrap();
    fs::write(installed.join("relayhush.sqlite"), b"old database").unwrap();
    let z = valid_zip();
    let (offer, sum) = fixture_offer(&z);
    let cancel = AtomicBool::new(false);
    let mut events = vec![];
    let result = stage_verified(
        &offer,
        &sum,
        Cursor::new(&z),
        &cancel,
        &mut |event| events.push(event),
        Some(root.path()),
    )
    .unwrap();
    assert!(!result.signature_verified());
    assert_eq!(result.version(), "0.1.0-alpha.2");
    assert_eq!(fs::read(result.archive_path()).unwrap(), z);
    assert_ne!(result.directory(), installed);
    assert_eq!(result.directory().parent(), Some(root.path()));
    assert_eq!(events.last(), Some(&Progress::Complete));
    let directory = result.directory().to_owned();
    result.discard().unwrap();
    assert!(!directory.exists());
    assert_eq!(
        fs::read(installed.join("relayhush-desktop.exe")).unwrap(),
        b"old exe"
    );
    assert_eq!(
        fs::read(installed.join("relayhush.sqlite")).unwrap(),
        b"old database"
    );
}
#[test]
fn cancellation_hash_corruption_and_bad_archive_roll_back_only_owned_stage() {
    let root = tempfile::tempdir().unwrap();
    let install = root.path().join("existing");
    fs::create_dir(&install).unwrap();
    fs::write(install.join("relayhush.sqlite"), b"keep").unwrap();
    let z = valid_zip();
    let (offer, sum) = fixture_offer(&z);
    let cancel = AtomicBool::new(false);
    let mut corrupted = z.clone();
    corrupted[10] ^= 1;
    assert!(matches!(
        stage_verified(
            &offer,
            &sum,
            Cursor::new(corrupted),
            &cancel,
            &mut |_| {},
            Some(root.path())
        ),
        Err(UpdateError::Integrity)
    ));
    let bad = b"valid signed-by-hash but not ZIP";
    let (bad_offer, bad_sum) = fixture_offer(bad);
    assert!(matches!(
        stage_verified(
            &bad_offer,
            &bad_sum,
            Cursor::new(bad),
            &cancel,
            &mut |_| {},
            Some(root.path())
        ),
        Err(UpdateError::UnsafeArchive)
    ));
    let mut progress = |event| {
        if matches!(event,Progress::Downloading{received,..} if received>0) {
            cancel.store(true, Ordering::Release)
        }
    };
    assert!(matches!(
        stage_verified(
            &offer,
            &sum,
            Cursor::new(z),
            &cancel,
            &mut progress,
            Some(root.path())
        ),
        Err(UpdateError::Cancelled)
    ));
    assert_eq!(fs::read_dir(root.path()).unwrap().count(), 1);
    assert_eq!(fs::read(install.join("relayhush.sqlite")).unwrap(), b"keep");
}
#[test]
fn partial_reader_failure_cleans_stage() {
    struct BrokenRead(bool);
    impl Read for BrokenRead {
        fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
            if self.0 {
                Err(std::io::Error::other("fixture interrupted"))
            } else {
                self.0 = true;
                buf[..2].copy_from_slice(b"PK");
                Ok(2)
            }
        }
    }
    let root = tempfile::tempdir().unwrap();
    let z = valid_zip();
    let (offer, sum) = fixture_offer(&z);
    assert!(matches!(
        stage_verified(
            &offer,
            &sum,
            BrokenRead(false),
            &AtomicBool::new(false),
            &mut |_| {},
            Some(root.path())
        ),
        Err(UpdateError::Network)
    ));
    assert_eq!(fs::read_dir(root.path()).unwrap().count(), 0);
}
#[test]
fn checksum_parser_rejects_duplicate_or_different_expected_digest_even_with_metadata_matching() {
    let z = valid_zip();
    let (mut offer, sum) = fixture_offer(&z);
    let mut duplicate = sum.clone();
    duplicate.extend_from_slice(&sum);
    offer.checksums.size = duplicate.len() as u64;
    offer.checksums.digest = digest_hex(&duplicate);
    assert!(verify_checksums(&offer, &duplicate).is_err());
    let mismatch = format!("{}  {}\n", "0".repeat(64), offer.asset_name()).into_bytes();
    offer.checksums.size = mismatch.len() as u64;
    offer.checksums.digest = digest_hex(&mismatch);
    assert!(verify_checksums(&offer, &mismatch).is_err());
}
#[test]
fn zip_crc_local_header_and_duplicate_entry_tampering_rejected() {
    let cancel = AtomicBool::new(false);
    let mut crc = valid_zip();
    let at = crc.windows(7).position(|w| w == b"notices").unwrap();
    crc[at] ^= 1;
    assert!(validate_archive(Cursor::new(crc), BuildFlavor::TextPreview, &cancel).is_err());
    let mut local = valid_zip();
    let at = local.windows(7).position(|w| w == b"LICENSE").unwrap();
    local[at..at + 7].copy_from_slice(b"../BAD!");
    assert!(validate_archive(Cursor::new(local), BuildFlavor::TextPreview, &cancel).is_err());
    let mut duplicate = zip_with(&[
        ("relayhush-desktop.exe", pe(0x8664)),
        ("relayhush-server.exe", pe(0x8664)),
        ("third-party/foo", b"x".to_vec()),
        ("third-party/bar", b"y".to_vec()),
    ]);
    let mut i = 0;
    while i + 15 <= duplicate.len() {
        if &duplicate[i..i + 15] == b"third-party/bar" {
            duplicate[i..i + 15].copy_from_slice(b"third-party/foo");
            i += 15
        } else {
            i += 1
        }
    }
    assert!(validate_archive(Cursor::new(duplicate), BuildFlavor::TextPreview, &cancel).is_err());
}
#[test]
fn decompression_ratio_bomb_and_symlink_are_rejected() {
    let mut w = zip::ZipWriter::new(Cursor::new(Vec::new()));
    let opt = zip::write::SimpleFileOptions::default()
        .compression_method(zip::CompressionMethod::Deflated);
    w.start_file("relayhush-desktop.exe", opt).unwrap();
    w.write_all(&pe(0x8664)).unwrap();
    w.start_file("relayhush-server.exe", opt).unwrap();
    w.write_all(&pe(0x8664)).unwrap();
    w.start_file("third-party/large.txt", opt).unwrap();
    w.write_all(&vec![0; 4 * 1024 * 1024]).unwrap();
    let bomb = w.finish().unwrap().into_inner();
    assert!(
        validate_archive(
            Cursor::new(bomb),
            BuildFlavor::TextPreview,
            &AtomicBool::new(false)
        )
        .is_err()
    );
    let mut w = zip::ZipWriter::new(Cursor::new(Vec::new()));
    let opt = zip::write::SimpleFileOptions::default();
    w.start_file("relayhush-desktop.exe", opt).unwrap();
    w.write_all(&pe(0x8664)).unwrap();
    w.start_file("relayhush-server.exe", opt).unwrap();
    w.write_all(&pe(0x8664)).unwrap();
    w.add_symlink("third-party/link", "../relayhush-server.exe", opt)
        .unwrap();
    let symlink = w.finish().unwrap().into_inner();
    assert!(
        validate_archive(
            Cursor::new(symlink),
            BuildFlavor::TextPreview,
            &AtomicBool::new(false)
        )
        .is_err()
    );
}
#[cfg(not(all(target_os = "windows", target_arch = "x86_64")))]
#[test]
fn unsupported_platform_does_not_contact_network() {
    assert!(matches!(
        check_for_update("0.1.0-alpha.1", BuildFlavor::TextPreview, Channel::Alpha),
        Err(UpdateError::Unsupported)
    ))
}

#[test]
fn rejects_local_only_unix_link_extra_field_absent_from_central_directory() {
    // Add a legacy Unix (0x000d) extra field containing link data to the last
    // local entry only. Central names/sizes/CRC remain unchanged and the archive
    // is otherwise structurally valid. The ZIP library's central metadata API
    // cannot reveal this field, so the updater must independently inspect it.
    let mut bytes = valid_zip();
    let local_offset = {
        let mut z = zip::ZipArchive::new(Cursor::new(&bytes)).unwrap();
        z.by_name("third-party/notice.txt").unwrap().header_start() as usize
    };
    let name_len = u16::from_le_bytes(
        bytes[local_offset + 26..local_offset + 28]
            .try_into()
            .unwrap(),
    ) as usize;
    let extra_len = u16::from_le_bytes(
        bytes[local_offset + 28..local_offset + 30]
            .try_into()
            .unwrap(),
    ) as usize;
    let mut link_data = vec![0; 12];
    link_data.extend_from_slice(b"../relayhush-server.exe");
    let mut extra = vec![0x0d, 0x00];
    extra.extend_from_slice(&(link_data.len() as u16).to_le_bytes());
    extra.extend_from_slice(&link_data);
    let added = extra.len();
    let insertion = local_offset + 30 + name_len + extra_len;
    bytes[local_offset + 28..local_offset + 30]
        .copy_from_slice(&((extra_len + added) as u16).to_le_bytes());
    bytes.splice(insertion..insertion, extra);
    let eocd = bytes.windows(4).rposition(|v| v == b"PK\x05\x06").unwrap();
    let cd_offset = u32::from_le_bytes(bytes[eocd + 16..eocd + 20].try_into().unwrap());
    bytes[eocd + 16..eocd + 20].copy_from_slice(&(cd_offset + added as u32).to_le_bytes());
    let mut archive = zip::ZipArchive::new(Cursor::new(&bytes)).unwrap();
    archive.validate_header_consistency().unwrap();
    assert_eq!(
        archive
            .by_name("third-party/notice.txt")
            .unwrap()
            .extra_data_fields()
            .count(),
        0
    );
    assert!(matches!(
        validate_archive(
            Cursor::new(bytes),
            BuildFlavor::TextPreview,
            &AtomicBool::new(false)
        ),
        Err(UpdateError::UnsafeArchive)
    ));
}

#[test]
fn rejects_unrecognized_zip_creator_system() {
    let mut bytes = valid_zip();
    let central_offset = {
        let mut z = zip::ZipArchive::new(Cursor::new(&bytes)).unwrap();
        z.by_name("third-party/notice.txt")
            .unwrap()
            .central_header_start() as usize
    };
    bytes[central_offset + 5] = 255; // high byte of "version made by" = unknown creator
    let mut archive = zip::ZipArchive::new(Cursor::new(&bytes)).unwrap();
    archive.validate_header_consistency().unwrap();
    assert_eq!(
        archive.by_name("third-party/notice.txt").unwrap().system(),
        zip::System::Unknown
    );
    assert!(matches!(
        validate_archive(
            Cursor::new(bytes),
            BuildFlavor::TextPreview,
            &AtomicBool::new(false)
        ),
        Err(UpdateError::UnsafeArchive)
    ));
}

#[cfg(unix)]
#[test]
fn discard_rejects_replaced_directory_link_and_preserves_existing_archive() {
    use std::os::unix::fs::symlink;
    let root = tempfile::tempdir().unwrap();
    let z = valid_zip();
    let (offer, sum) = fixture_offer(&z);
    let verified = stage_verified(
        &offer,
        &sum,
        Cursor::new(z),
        &AtomicBool::new(false),
        &mut |_| {},
        Some(root.path()),
    )
    .unwrap();
    let staged = verified.directory().to_owned();
    let old = root.path().join("old-stage");
    fs::rename(&staged, &old).unwrap();
    let existing = root.path().join("existing");
    fs::create_dir(&existing).unwrap();
    let existing_zip = existing.join(offer.asset_name());
    fs::write(&existing_zip, b"existing archive").unwrap();
    symlink(&existing, &staged).unwrap();
    assert!(matches!(verified.discard(), Err(UpdateError::Io)));
    assert_eq!(fs::read(existing_zip).unwrap(), b"existing archive");
    assert!(old.join(offer.asset_name()).is_file());
}

#[cfg(unix)]
#[test]
fn discard_rejects_replaced_ancestor_link_even_if_leaf_is_normal_directory() {
    use std::os::unix::fs::symlink;
    let root = tempfile::tempdir().unwrap();
    let parent = root.path().join("staging-parent");
    fs::create_dir(&parent).unwrap();
    let z = valid_zip();
    let (offer, sum) = fixture_offer(&z);
    let verified = stage_verified(
        &offer,
        &sum,
        Cursor::new(z),
        &AtomicBool::new(false),
        &mut |_| {},
        Some(&parent),
    )
    .unwrap();
    let leaf = verified.directory().file_name().unwrap().to_owned();
    let old = root.path().join("old-parent");
    fs::rename(&parent, &old).unwrap();
    let other = root.path().join("other-install");
    fs::create_dir(&other).unwrap();
    let existing = other.join(leaf);
    fs::create_dir(&existing).unwrap();
    let archive = existing.join(offer.asset_name());
    fs::write(&archive, b"keep other backup").unwrap();
    symlink(&other, &parent).unwrap();
    assert!(matches!(verified.discard(), Err(UpdateError::Io)));
    assert_eq!(fs::read(archive).unwrap(), b"keep other backup");
}

#[cfg(feature = "portable-provenance")]
#[test]
fn publisher_download_rejects_nonportable_and_cancellation_before_network() {
    let z = valid_zip();
    let (mut offer, _) = fixture_offer(&z);
    // Deliberately invalid URL would be a networking/URL error if any call escaped
    // the explicit flavor/host/cancellation preflight.
    let bad = Url::parse("https://invalid.invalid/never-fetch").unwrap();
    offer.asset.url = bad.clone();
    offer.checksums.url = bad;
    offer.flavor = BuildFlavor::NativeVoice;
    assert!(matches!(
        download_publisher_verified(&offer, &AtomicBool::new(false), &mut |_| panic!(
            "unexpected progress"
        )),
        Err(UpdateError::Unsupported)
    ));
    offer.flavor = BuildFlavor::TextPreview;
    let result = download_publisher_verified(&offer, &AtomicBool::new(true), &mut |_| {
        panic!("unexpected progress")
    });
    assert!(matches!(
        result,
        Err(UpdateError::Cancelled) | Err(UpdateError::Unsupported)
    ));
}

#[cfg(feature = "portable-provenance")]
#[test]
fn explicit_publisher_failure_discards_integrity_stage_not_install_and_no_success() {
    let root = tempfile::tempdir().unwrap();
    let old = root.path().join("old.sqlite");
    fs::write(&old, b"original database").unwrap();
    let z = valid_zip();
    let (offer, sum) = fixture_offer(&z);
    for failure in [
        UpdateError::PublisherVerification,
        UpdateError::Cancelled,
        UpdateError::Network,
    ] {
        let cancel = AtomicBool::new(false);
        let stage = stage_verified(
            &offer,
            &sum,
            Cursor::new(&z),
            &cancel,
            &mut |_| {},
            Some(root.path()),
        )
        .unwrap();
        let directory = stage.directory().to_path_buf();
        assert!(!stage.signature_verified());
        let result = provenance::finish_publisher(stage, Err(failure), &cancel, &mut |_| {
            panic!("publisher failure cannot publish success")
        });
        assert!(matches!(result,Err(error) if error==failure));
        assert!(!directory.exists());
    }
    assert_eq!(fs::read(old).unwrap(), b"original database");
}

#[test]
fn stable_client_offers_require_the_packaged_flavor_and_a_new_numeric_release() {
    fn stable(version: &str, file: &str, pre: bool) -> serde_json::Value {
        let tag = format!("v{version}");
        let bytes = b"fixture";
        let sum = format!("{}  {file}\n", digest_hex(bytes));
        json!({"tag_name":tag,"draft":false,"prerelease":pre,"html_url":format!("{ROOT}/tag/{tag}"),"assets":[asset(&tag,file,bytes),asset(&tag,"SHA256SUMS.txt",sum.as_bytes())]})
    }
    let msi = BuildFlavor::StableInstaller;
    let zip = BuildFlavor::StablePortable;
    for (flavor, other, ext) in [(msi, zip, "msi"), (zip, msi, "zip")] {
        let name = format!("relayhush-0.2.11-windows-x64-client.{ext}");
        let r = stable("0.2.11", &name, false);
        let select = |data: &serde_json::Value, f, chan| {
            select_offer(&serde_json::to_vec(data).unwrap(), "0.2.9", f, chan).unwrap()
        };
        assert_eq!(
            select(&json!([r]), flavor, Channel::Stable)
                .unwrap()
                .asset_name(),
            name
        );
        assert!(select(&json!([r]), other, Channel::Stable).is_none());
        assert!(select(&json!([r]), flavor, Channel::Alpha).is_none());
        let mut draft = r.clone();
        draft["draft"] = json!(true);
        assert!(
            select(
                &json!([
                    draft,
                    stable("0.2.11", &name, true),
                    stable("0.2.9", &name, false),
                    stable("0.2.12-alpha.1", &name, false),
                    stable("0.2.12+meta", &name, false)
                ]),
                flavor,
                Channel::Stable
            )
            .is_none()
        );
        let mixed = stable(
            "0.2.13",
            "relayhush-0.2.13-windows-x64-text-preview.zip",
            false,
        );
        assert!(select(&json!([mixed]), flavor, Channel::Stable).is_none());
    }
    assert_eq!(
        BuildFlavor::from_installation_marker(b"relayhush-windows-x64-portable-v1\n"),
        Some(zip)
    );
    assert_eq!(
        BuildFlavor::from_installation_marker(b"relayhush-windows-x64-msi-v1\n"),
        Some(msi)
    );
    for wrong in [
        &b""[..],
        b"relayhush-windows-x64-msi-v1\n extra",
        b"msi",
        b"RELATIVE/FILE",
    ] {
        assert_eq!(BuildFlavor::from_installation_marker(wrong), None);
    }
    assert!(matches!(
        select_offer(b"[]", "0.1.0-alpha.3", msi, Channel::Stable),
        Err(UpdateError::InvalidVersion)
    ));
}

#[test]
fn stable_portable_rejects_an_admin_server_a_wrong_install_marker_or_missing_notices() {
    let mut entries = vec![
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
    ];
    let check = |files: &[(&str, Vec<u8>)]| {
        validate_archive(
            Cursor::new(zip_with(files)),
            BuildFlavor::StablePortable,
            &AtomicBool::new(false),
        )
    };
    assert!(check(&entries).is_ok());
    entries.push(("relayhush-server.exe", pe(0x8664)));
    assert!(check(&entries).is_err());
    entries.pop();
    entries[8].1 = b"relayhush-windows-x64-msi-v1\n".to_vec();
    assert!(check(&entries).is_err());
    entries[8].1 = b"relayhush-windows-x64-portable-v1\n".to_vec();
    entries.pop();
    assert!(check(&entries).is_err());
}

#[cfg(feature = "portable-provenance")]
#[path = "publisher_scope_tests.rs"]
mod publisher_scope;

#[test]
fn legacy_personal_and_future_stable_share_index_without_crossing_channels() {
    // Metadata only: these are short synthetic labels used to generate the
    // asset metadata, not installer/archive bytes or actual release hashes.
    let old_tag = "v0.2.0.2";
    let setup = "Relayhush-0.2.0.2-Setup-x64.exe";
    let legacy = json!({
        "tag_name": old_tag, "draft": false, "prerelease": false,
        "html_url": format!("{ROOT}/tag/{old_tag}"),
        "assets": [asset(old_tag, setup, b"synthetic legacy"),
                   asset(old_tag, &format!("{setup}.sha256"), b"synthetic legacy checksum")]
    });
    let stable_tag = "v0.2.1";
    let msi = "relayhush-0.2.1-windows-x64-client.msi";
    let zip = "relayhush-0.2.1-windows-x64-client.zip";
    let stable = json!({
        "tag_name": stable_tag, "draft": false, "prerelease": false,
        "html_url": format!("{ROOT}/tag/{stable_tag}"),
        "assets": [asset(stable_tag, msi, b"synthetic MSI metadata"),
                   asset(stable_tag, zip, b"synthetic ZIP metadata"),
                   asset(stable_tag, "SHA256SUMS.txt", b"synthetic checksum metadata")]
    });
    let index = serde_json::to_vec(&json!([legacy, stable])).unwrap();
    // The historical personal marker is not an official stable installation
    // marker. Even a voice-flavor caller cannot opt into a stable channel.
    assert_eq!(
        BuildFlavor::from_installation_marker(b"relayhush-local-portable-v1\n"),
        None
    );
    let personal = BuildFlavor::NativeVoice;
    assert_eq!(personal.channel(), Channel::Alpha);
    for channel in [personal.channel(), Channel::Stable] {
        assert!(
            select_offer(&index, "0.2.0", personal, channel)
                .unwrap()
                .is_none()
        );
    }
    for (marker, kind, expected) in [
        (
            &b"relayhush-windows-x64-msi-v1\n"[..],
            BuildFlavor::StableInstaller,
            msi,
        ),
        (
            &b"relayhush-windows-x64-portable-v1\n"[..],
            BuildFlavor::StablePortable,
            zip,
        ),
    ] {
        let flavor = BuildFlavor::from_installation_marker(marker).unwrap();
        assert_eq!(flavor, kind);
        assert_eq!(flavor.channel(), Channel::Stable);
        let offer = select_offer(&index, "0.2.0", flavor, flavor.channel())
            .unwrap()
            .unwrap();
        assert_eq!(offer.version(), "0.2.1");
        assert_eq!(offer.flavor(), flavor);
        assert_eq!(offer.asset_name(), expected);
        assert_eq!(
            offer.asset.url.as_str(),
            format!("{ROOT}/download/{stable_tag}/{expected}")
        );
        let asset_label: &[u8] = if flavor == BuildFlavor::StableInstaller {
            b"synthetic MSI metadata"
        } else {
            b"synthetic ZIP metadata"
        };
        assert_eq!(offer.asset.digest, digest_hex(asset_label));
        assert_eq!(offer.checksums.name, "SHA256SUMS.txt");
        assert_eq!(
            offer.checksums.url.as_str(),
            format!("{ROOT}/download/{stable_tag}/SHA256SUMS.txt")
        );
        assert_eq!(
            offer.checksums.digest,
            digest_hex(b"synthetic checksum metadata")
        );
        assert!(
            select_offer(&index, "0.2.1", flavor, flavor.channel())
                .unwrap()
                .is_none()
        );

        // Even a plausible-looking asset name on a four-part release cannot
        // change its invalid SemVer tag into a stable release.
        let mut malformed = legacy.clone();
        let attractive = format!(
            "relayhush-0.2.0.2-windows-x64-client.{}",
            if flavor == BuildFlavor::StableInstaller {
                "msi"
            } else {
                "zip"
            }
        );
        malformed["assets"] = json!([
            asset(old_tag, &attractive, b"inert metadata"),
            asset(old_tag, "SHA256SUMS.txt", b"inert checksum")
        ]);
        let malformed_first = serde_json::to_vec(&json!([malformed, stable])).unwrap();
        assert_eq!(
            select_offer(&malformed_first, "0.2.0", flavor, flavor.channel())
                .unwrap()
                .unwrap()
                .asset_name(),
            expected
        );
        assert!(
            select_offer(&malformed_first, "0.2.1", flavor, flavor.channel())
                .unwrap()
                .is_none()
        );
    }
}
