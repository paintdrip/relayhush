#[cfg(test)]
mod tests {
    use crate::ManagedStore;
    #[test]
    fn preexposure_recovery_rolls_back() {
        let root = tempfile::tempdir().unwrap();
        let mut s = ManagedStore::fixture(root.path()).unwrap();
        let old = s.active().unwrap();
        let new = s.stage_fixture("0.1.0-alpha.4").unwrap();
        s.quiesced().unwrap();
        s.probing().unwrap();
        s.commit_unexposed().unwrap();
        assert_eq!(s.active().unwrap(), new);
        assert_eq!(s.recover().unwrap(), old);
    }
    #[test]
    fn possible_exposure_never_automatically_reverts() {
        let root = tempfile::tempdir().unwrap();
        let mut s = ManagedStore::fixture(root.path()).unwrap();
        let new = s.stage_fixture("0.1.0-alpha.4").unwrap();
        s.quiesced().unwrap();
        s.probing().unwrap();
        s.commit_unexposed().unwrap();
        s.activation_intent().unwrap();
        assert!(s.rollback_unexposed().is_err());
        assert_eq!(s.recover().unwrap(), new);
        assert!(s.stage_fixture("0.1.0-alpha.4").is_err());
    }
    #[test]
    fn copy_only_managed_prefs_and_leave_old_bytes() {
        let root = tempfile::tempdir().unwrap();
        let mut s = ManagedStore::fixture(root.path()).unwrap();
        let old = s.active().unwrap();
        std::fs::write(s.prefs_path(&old), b"prefs").unwrap();
        let new = s.stage_fixture("0.1.0-alpha.4").unwrap();
        assert!(!s.prefs_path(&new).exists());
        s.quiesced().unwrap();
        assert_eq!(std::fs::read(s.prefs_path(&new)).unwrap(), b"prefs");
        std::fs::write(s.prefs_path(&new), b"new").unwrap();
        s.rollback_unexposed().unwrap();
        assert_eq!(std::fs::read(s.prefs_path(&old)).unwrap(), b"prefs");
    }
}
#[cfg(test)]
mod package {
    use super::super::*;
    #[test]
    fn rejects_manifest_path_aliases_and_executables() {
        for p in [
            "../x",
            "C:/file",
            "third-party/con.txt",
            "foo//file",
            "foo/../x",
            "foo. ",
            "extra.exe",
            "Foo/relayhush-manager.exe",
            "x.ps1",
            "a/b:stream",
        ] {
            assert!(package_path(p).is_err(), "{p}");
        }
        assert!(package_path("relayhush-desktop.exe").is_ok());
        assert!(package_path("third-party/dep/LICENSE.txt").is_ok());
    }
}
#[cfg(test)]
mod recovery {
    use crate::{ManagedStore, StoreError};
    #[test]
    fn recovery_reads_durable_control_db_after_reopen() {
        let root = tempfile::tempdir().unwrap();
        let mut s = ManagedStore::fixture(root.path()).unwrap();
        let old = s.active().unwrap();
        s.stage_fixture("0.1.0-alpha.4").unwrap();
        s.quiesced().unwrap();
        s.probing().unwrap();
        s.commit_unexposed().unwrap();
        drop(s);
        let mut reopened = ManagedStore::fixture_reopen(root.path()).unwrap();
        assert_eq!(reopened.recover().unwrap(), old);
    }
    #[test]
    fn phase_order_and_session_names_fail_closed() {
        let root = tempfile::tempdir().unwrap();
        let mut s = ManagedStore::fixture(root.path()).unwrap();
        assert_eq!(s.activation_intent(), Err(StoreError::InvalidState));
        s.stage_fixture("0.1.0-alpha.4").unwrap();
        assert_eq!(s.commit_unexposed(), Err(StoreError::InvalidState));
        assert!(s.mailbox("../other").is_err());
        let nonce = "1".repeat(32);
        assert!(s.mailbox(&nonce).is_ok());
        assert!(s.mailbox(&nonce).is_err());
    }
    #[cfg(unix)]
    #[test]
    fn rejects_prefs_symlink_and_hardlink_without_touching_target() {
        let root = tempfile::tempdir().unwrap();
        let outside = tempfile::tempdir().unwrap();
        let target = outside.path().join("old.sqlite");
        std::fs::write(&target, b"keep").unwrap();
        let mut s = ManagedStore::fixture(root.path()).unwrap();
        let old = s.active().unwrap();
        let prefs = s.prefs_path(&old);
        std::os::unix::fs::symlink(&target, &prefs).unwrap();
        s.stage_fixture("0.1.0-alpha.4").unwrap();
        assert!(s.quiesced().is_err());
        s.rollback_unexposed().unwrap();
        std::fs::remove_file(&prefs).unwrap();
        std::fs::hard_link(&target, &prefs).unwrap();
        s.stage_fixture("0.1.0-alpha.4").unwrap();
        assert!(s.quiesced().is_err());
        s.rollback_unexposed().unwrap();
        assert_eq!(std::fs::read(&target).unwrap(), b"keep");
    }
}
#[cfg(test)]
mod launch {
    use super::super::*;
    #[test]
    fn rejects_tampered_desktop_or_unlisted_dll() {
        let root = tempfile::tempdir().unwrap();
        let s = ManagedStore::fixture(root.path()).unwrap();
        let v = s.active().unwrap();
        s.fixture_package(&v).unwrap();
        let held = s.validated_desktop(&v).unwrap();
        assert_eq!(held.path(), s.desktop_path(&v));
        drop(held);
        let rogue = s.desktop_path(&v).with_file_name("rogue.dll");
        std::fs::write(&rogue, b"rogue").unwrap();
        assert!(s.validated_desktop(&v).is_err());
        std::fs::remove_file(rogue).unwrap();
        std::fs::write(s.desktop_path(&v), b"tamper").unwrap();
        assert!(s.validated_desktop(&v).is_err());
    }
}
#[cfg(test)]
mod writer_lock {
    use super::super::*;
    fn desktop_lock(path: &Path) -> File {
        let mut opts = OpenOptions::new();
        opts.read(true).write(true).create(true).truncate(false);
        #[cfg(windows)]
        {
            use std::os::windows::fs::OpenOptionsExt;
            opts.share_mode(0).custom_flags(0x0020_0000);
        }
        let file = opts.open(path).unwrap();
        #[cfg(not(windows))]
        file.try_lock().unwrap();
        file
    }
    #[test]
    fn old_generation_writer_blocks_copy_until_released() {
        let root = tempfile::tempdir().unwrap();
        let mut s = ManagedStore::fixture(root.path()).unwrap();
        let old = s.active().unwrap();
        let prefs = s.prefs_path(&old);
        std::fs::write(&prefs, b"old prefs").unwrap();
        let lock = desktop_lock(&prefs.with_file_name("desktop.lock"));
        let new = s.stage_fixture("0.1.0-alpha.4").unwrap();
        assert_eq!(s.quiesced(), Err(StoreError::Busy));
        assert!(!s.prefs_path(&new).exists());
        drop(lock);
        s.quiesced().unwrap();
        assert_eq!(std::fs::read(s.prefs_path(&new)).unwrap(), b"old prefs");
    }
    #[test]
    fn restart_rejects_live_generation_and_hardlinked_lock() {
        let root = tempfile::tempdir().unwrap();
        let s = ManagedStore::fixture(root.path()).unwrap();
        let v = s.active().unwrap();
        s.fixture_package(&v).unwrap();
        let path = s.prefs_path(&v).with_file_name("desktop.lock");
        let lock = desktop_lock(&path);
        assert!(matches!(s.validated_desktop(&v), Err(StoreError::Busy)));
        drop(lock);
        let held = s.validated_desktop(&v).unwrap();
        drop(held);
        let outside = root.path().join("unrelated");
        std::fs::write(&outside, b"keep").unwrap();
        std::fs::remove_file(&path).unwrap();
        std::fs::hard_link(&outside, &path).unwrap();
        assert!(matches!(
            s.validated_desktop(&v),
            Err(StoreError::UnsafePath)
        ));
        assert_eq!(std::fs::read(outside).unwrap(), b"keep");
    }
}

#[cfg(test)]
mod isolated_dummy_apply {
    use super::super::*;

    #[test]
    fn commit_then_interrupted_candidate_rolls_back_without_external_db_or_legacy_changes() {
        // Test-only dummy root and two unrelated fixtures; no real user path,
        // server, executable launch, network, or publisher token constructor.
        let root = tempfile::tempdir().unwrap();
        let outside = tempfile::tempdir().unwrap();
        let old_portable = outside.path().join("portable.exe");
        fs::write(&old_portable, b"unowned portable sentinel").unwrap();
        let external_db = outside.path().join("external-server.sqlite");
        {
            let conn = Connection::open(&external_db).unwrap();
            conn.execute_batch("CREATE TABLE fixture (value TEXT NOT NULL); INSERT INTO fixture VALUES ('unowned-server');").unwrap();
        }
        let original_db = fs::read(&external_db).unwrap();
        let mut store = ManagedStore::fixture(root.path()).unwrap();
        let old = store.active().unwrap();
        store.fixture_package(&old).unwrap();
        let old_code = fs::read(store.desktop_path(&old)).unwrap();
        fs::write(store.prefs_path(&old), b"locale=ru;fixture-old").unwrap();

        let next = store.stage_fixture("0.1.0-alpha.4").unwrap();
        store.fixture_package(&next).unwrap();
        assert_eq!(store.active().unwrap(), old);
        store.quiesced().unwrap();
        assert_eq!(
            fs::read(store.prefs_path(&next)).unwrap(),
            b"locale=ru;fixture-old"
        );
        store.probing().unwrap();
        // Validate exact dummy code inventory without executing anything.
        drop(store.validated_desktop(&next).unwrap());
        store.commit_unexposed().unwrap();
        store.activation_intent().unwrap();
        store.finish_active().unwrap();
        fs::write(store.prefs_path(&next), b"locale=en;fixture-new").unwrap();
        drop(store);
        let mut store = ManagedStore::fixture_reopen(root.path()).unwrap();
        assert_eq!(store.recover().unwrap(), next);
        assert_eq!(
            fs::read(store.prefs_path(&old)).unwrap(),
            b"locale=ru;fixture-old"
        );
        assert_eq!(fs::read(store.desktop_path(&old)).unwrap(), old_code);
        assert!(store.stage_fixture("0.1.0-alpha.3").is_err());

        let failed = store.stage_fixture("0.1.0-alpha.5").unwrap();
        store.fixture_package(&failed).unwrap();
        store.quiesced().unwrap();
        store.probing().unwrap();
        drop(store.validated_desktop(&failed).unwrap());
        store.commit_unexposed().unwrap();
        assert_eq!(store.active().unwrap(), failed);
        fs::write(store.prefs_path(&failed), b"failed-probation-fixture").unwrap();
        // Simulate interruption before exposure by dropping and reopening the
        // real durable SQLite journal, which restores both previous pointers.
        drop(store);
        let mut reopened = ManagedStore::fixture_reopen(root.path()).unwrap();
        assert_eq!(reopened.recover().unwrap(), next);
        drop(reopened.validated_desktop(&next).unwrap());
        assert_eq!(
            fs::read(reopened.prefs_path(&next)).unwrap(),
            b"locale=en;fixture-new"
        );
        assert_eq!(
            fs::read(reopened.prefs_path(&old)).unwrap(),
            b"locale=ru;fixture-old"
        );
        assert_eq!(fs::read(&external_db).unwrap(), original_db);
        assert_eq!(
            fs::read(&old_portable).unwrap(),
            b"unowned portable sentinel"
        );
        println!("MANAGED_DUMMY_JOURNAL_APPLY_ROLLBACK_EXTERNAL_BYTES_UNCHANGED_PASS");
    }
}

#[cfg(test)]
mod archive_fixture {
    use super::super::*;
    fn zip_fixture(path: &Path, version: &str) -> String {
        let f = File::create(path).unwrap();
        let mut zip = zip::ZipWriter::new(f);
        let options = zip::write::SimpleFileOptions::default();
        let mut files = Vec::new();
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
            zip.start_file(name, options).unwrap();
            zip.write_all(bytes).unwrap();
            files.push(serde_json::json!({"path":name,"size":bytes.len(),"sha256":format!("{:x}",Sha256::digest(bytes))}));
        }
        let manifest=serde_json::to_vec(&serde_json::json!({"schema":1,"version":version,"flavor":"managed-text-preview","manager_api":1,"files":files})).unwrap();
        zip.start_file(MANIFEST, options).unwrap();
        zip.write_all(&manifest).unwrap();
        zip.finish().unwrap();
        digest_file(File::open(path).unwrap()).unwrap()
    }
    #[test]
    fn exact_held_fixture_extraction_rejects_mismatched_hash_or_version() {
        let root = tempfile::tempdir().unwrap();
        let archive = root.path().join("archive.zip");
        let v = "0.1.0-alpha.3";
        let hash = zip_fixture(&archive, v);
        let dir = root.path().join("out");
        fs::create_dir(&dir).unwrap();
        assert!(extract_held(File::open(&archive).unwrap(), v, &"a".repeat(64), &dir).is_err());
        assert_eq!(fs::read_dir(&dir).unwrap().count(), 0);
        assert!(extract_held(File::open(&archive).unwrap(), "0.1.0-alpha.4", &hash, &dir).is_err());
        assert_eq!(fs::read_dir(&dir).unwrap().count(), 0);
        extract_held(File::open(&archive).unwrap(), v, &hash, &dir).unwrap();
        assert_eq!(fs::read(dir.join(DESKTOP)).unwrap(), DESKTOP.as_bytes());
        assert!(extract_held(File::open(&archive).unwrap(), v, &hash, &dir).is_err());
    }
    #[test]
    fn fixture_gate_is_specific_to_runner_and_explicit_flag() {
        assert!(fixture_allowed(true, Some("true"), Some("1")));
        assert!(!fixture_allowed(false, Some("true"), Some("1")));
        assert!(!fixture_allowed(true, None, Some("1")));
        assert!(!fixture_allowed(true, Some("true"), None));
        assert!(!fixture_allowed(true, Some("TRUE"), Some("1")));
        assert!(!fixture_allowed(true, Some("true"), Some("true")));
        // No real root creation: deliberately nonexistent archive.
        assert!(
            ManagedStore::fixture_initialize_archive(
                Path::new("not-an-absolute-fixture.zip"),
                "0.1.0-alpha.3",
                &"a".repeat(64)
            )
            .is_err()
        );
        assert!(ManagedStore::fixture_reopen_root(Path::new("not-an-absolute-root")).is_err());
        let root = tempfile::tempdir().unwrap();
        let mut s = ManagedStore::fixture(root.path()).unwrap();
        assert!(
            s.fixture_stage_archive(
                Path::new("not-an-absolute-fixture.zip"),
                "0.1.0-alpha.4",
                &"b".repeat(64)
            )
            .is_err()
        );
    }
}
