use relayhush_managed_protocol::*;
use std::fs;

#[test]
fn exact_nonce_and_version_schema() {
    let n = new_nonce();
    assert!(valid_nonce(&n));
    assert_eq!(n.len(), 32);
    assert!(!valid_nonce(&"A".repeat(32)));
    assert!(!valid_nonce("../bad"));
    assert!(valid_version("0.1.0-alpha.3"));
    for invalid in ["1.0.0", "../../1", "0.1.0-alpha.01", "0.1.0-alpha.2+foo"] {
        assert!(!valid_version(invalid));
    }
    let req = Request {
        schema: SCHEMA,
        nonce: n.clone(),
        version: "0.1.0-alpha.3".into(),
    };
    assert!(req.valid_for(&n));
    assert!(!req.valid_for(&"1".repeat(32)));
    let bad = Request { schema: 9, ..req };
    assert!(!bad.valid_for(&n));
}

#[test]
fn mailbox_exclusive_writes_and_bounded_reads() {
    let dir = tempfile::tempdir().unwrap();
    let n = new_nonce();
    let path = dir.path().join("request.json");
    let req = Request {
        schema: SCHEMA,
        nonce: n.clone(),
        version: "0.1.0-alpha.3".into(),
    };
    write_once(&path, &req).unwrap();
    assert!(write_once(&path, &req).is_err());
    assert!(read_json::<Request>(&path).unwrap().valid_for(&n));
    assert!(write_once(&dir.path().join("relayhush.sqlite"), &req).is_err());
    let oversized = dir.path().join("ready.json");
    fs::write(&oversized, vec![b'x'; MAX_MAILBOX_BYTES + 1]).unwrap();
    assert!(read_json::<Ready>(&oversized).is_err());
}

#[test]
fn status_updates_and_invalid_received() {
    let dir = tempfile::tempdir().unwrap();
    let n = new_nonce();
    let path = dir.path().join("status.json");
    let mut s = Status {
        schema: SCHEMA,
        nonce: n.clone(),
        phase: Phase::Checking,
        received: 0,
        total: 0,
        error: None,
    };
    write_status(&path, &s).unwrap();
    s.phase = Phase::Downloading;
    s.received = 2;
    s.total = 3;
    write_status(&path, &s).unwrap();
    let actual = read_json::<Status>(&path).unwrap();
    assert_eq!(actual.received, 2);
    assert!(actual.valid_for(&n));
    s.received = 4;
    assert!(!s.valid_for(&n));
    assert!(write_status(&path, &s).is_err());
}

#[cfg(unix)]
#[test]
fn refuse_symlink_ancestor_or_mailbox_file() {
    use std::os::unix::fs::symlink;
    let dir = tempfile::tempdir().unwrap();
    let outside = dir.path().join("outside");
    fs::create_dir(&outside).unwrap();
    let alias = dir.path().join("alias");
    symlink(&outside, &alias).unwrap();
    let signal = Signal {
        schema: SCHEMA,
        nonce: new_nonce(),
    };
    assert!(write_once(&alias.join("ready.json"), &signal).is_err());
    let target = outside.join("ready.json");
    fs::write(&target, b"keep").unwrap();
    let link = dir.path().join("ready.json");
    symlink(&target, &link).unwrap();
    assert!(read_json::<Signal>(&link).is_err());
    assert!(write_once(&link, &signal).is_err());
    assert_eq!(fs::read(&target).unwrap(), b"keep");
}

#[cfg(any(unix, windows))]
#[test]
fn reject_hardlinked_mailbox_and_keep_unrelated_bytes() {
    let dir = tempfile::tempdir().unwrap();
    let original = dir.path().join("unrelated.json");
    let n = new_nonce();
    let s = Status {
        schema: SCHEMA,
        nonce: n,
        phase: Phase::Checking,
        received: 0,
        total: 0,
        error: None,
    };
    let bytes = serde_json::to_vec(&s).unwrap();
    fs::write(&original, &bytes).unwrap();
    let linked = dir.path().join("status.json");
    fs::hard_link(&original, &linked).unwrap();
    assert!(read_json::<Status>(&linked).is_err());
    assert!(write_status(&linked, &s).is_err());
    assert_eq!(fs::read(original).unwrap(), bytes);
}
