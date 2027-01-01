//! Only user-interface preferences go here. Credentials remain in the existing OS vault.
use eframe::Storage;
use std::{
    collections::BTreeMap,
    io::{Read, Write},
    path::PathBuf,
    sync::mpsc::{self, SyncSender},
    thread::JoinHandle,
};
type Values = BTreeMap<String, String>;
const MAX: u64 = 128 * 1024;
fn allowed(k: &str) -> bool {
    matches!(
        k,
        "relayhush-microphone-v1" | "relayhush-preferences-v1" | "relayhush-participant-mixes-v1"
    ) || k == crate::session_store::KEY
}
fn plain_file(meta: &std::fs::Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if meta.file_attributes() & 0x400 != 0 {
            return false; // FILE_ATTRIBUTE_REPARSE_POINT
        }
    }
    meta.is_file()
}

fn personal_settings(dir: &std::path::Path) -> Option<PathBuf> {
    let marker = dir.join("Relayhush.local.txt");
    const EXPECTED: &[u8] = b"relayhush-local-portable-v1\n";
    let meta = marker.symlink_metadata().ok()?;
    if !plain_file(&meta) || meta.len() != EXPECTED.len() as u64 {
        return None;
    }
    let mut bytes = [0; EXPECTED.len()];
    std::fs::File::open(marker)
        .ok()?
        .read_exact(&mut bytes)
        .ok()?;
    if bytes.as_slice() != EXPECTED {
        return None;
    }
    let settings = dir.join("Relayhush.settings.json");
    match settings.symlink_metadata() {
        Ok(meta) if plain_file(&meta) && meta.len() <= MAX => Some(settings),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Some(settings),
        _ => None,
    }
}

fn location() -> Option<PathBuf> {
    if super::PERSONAL_PORTABLE {
        let exe = std::env::current_exe().ok()?;
        let dir = exe.parent()?;
        if !exe
            .file_name()?
            .to_str()?
            .eq_ignore_ascii_case("relayhush-desktop.exe")
            || dir.join("Relayhush.local.txt").try_exists().unwrap_or(true)
        {
            // A damaged personal export must never load the installed client's profile.
            return personal_settings(dir);
        }
    }
    let root = if cfg!(windows) {
        std::env::var_os("APPDATA").map(PathBuf::from)
    } else {
        std::env::var_os("XDG_CONFIG_HOME")
            .map(PathBuf::from)
            .filter(|p| p.is_absolute())
            .or_else(|| std::env::var_os("HOME").map(|h| PathBuf::from(h).join(".config")))
    }?;
    root.is_absolute()
        .then(|| root.join("Relayhush").join("gpui-preferences-v1.json"))
}
fn read(path: &std::path::Path) -> Option<Values> {
    let mut buf = Vec::new();
    std::fs::File::open(path)
        .ok()?
        .take(MAX + 1)
        .read_to_end(&mut buf)
        .ok()?;
    if buf.len() as u64 > MAX {
        return None;
    }
    let mut x: Values = serde_json::from_slice(&buf).ok()?;
    x.retain(|k, _| allowed(k));
    Some(x)
}
fn write(path: &std::path::Path, v: &Values) -> std::io::Result<()> {
    let bytes = serde_json::to_vec(v)?;
    if bytes.len() as u64 > MAX {
        return Err(std::io::Error::other("preferences too large"));
    }
    let dir = path
        .parent()
        .ok_or_else(|| std::io::Error::other("no directory"))?;
    std::fs::create_dir_all(dir)?;
    let tmp = dir.join(format!("gpui-preferences-{}.tmp", std::process::id()));
    let mut f = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&tmp)?;
    let r = (|| {
        f.write_all(&bytes)?;
        f.sync_all()?;
        drop(f);
        std::fs::rename(&tmp, path)
    })();
    if r.is_err() {
        let _ = std::fs::remove_file(tmp);
    }
    r
}
pub(super) struct Store {
    pub(super) new_personal_profile: bool,
    values: Values,
    last: Values,
    tx: Option<SyncSender<Values>>,
    worker: Option<JoinHandle<()>>,
}
impl Store {
    pub(super) fn open() -> Self {
        let path = location();
        let new_personal_profile = path.as_ref().is_some_and(|p| {
            p.ends_with("Relayhush.settings.json") && matches!(p.try_exists(), Ok(false))
        });
        let values = path.as_deref().and_then(read).unwrap_or_default();
        let (tx, rx) = mpsc::sync_channel::<Values>(1);
        let worker = std::thread::spawn(move || {
            for mut v in &rx {
                while let Ok(next) = rx.try_recv() {
                    v = next
                }
                if let Some(path) = &path {
                    let _ = write(path, &v);
                }
            }
        });
        Self {
            new_personal_profile,
            last: values.clone(),
            values,
            tx: Some(tx),
            worker: Some(worker),
        }
    }
}
impl Storage for Store {
    fn get_string(&self, k: &str) -> Option<String> {
        self.values.get(k).cloned()
    }
    fn set_string(&mut self, k: &str, v: String) {
        if allowed(k) {
            self.values.insert(k.into(), v);
        }
    }
    fn flush(&mut self) {
        if self.values != self.last
            && self
                .tx
                .as_ref()
                .is_some_and(|s| s.try_send(self.values.clone()).is_ok())
        {
            self.last.clone_from(&self.values)
        }
    }
}
impl Drop for Store {
    fn drop(&mut self) {
        if let Some(tx) = self.tx.take() {
            if self.values != self.last {
                let _ = tx.send(self.values.clone());
            }
            drop(tx);
        }
        if let Some(w) = self.worker.take() {
            let _ = w.join();
        }
    }
}

#[test]
fn personal_profile_moves_with_an_exact_marker_and_excludes_secrets() {
    let dir = std::env::temp_dir().join(format!("rh-personal-{}", std::process::id()));
    std::fs::create_dir(&dir).unwrap();
    let marker = dir.join("Relayhush.local.txt");
    assert!(personal_settings(&dir).is_none());
    std::fs::write(&marker, b"relayhush-local-portable-v0\n").unwrap();
    assert!(personal_settings(&dir).is_none());
    std::fs::write(&marker, b"relayhush-local-portable-v1\n").unwrap();
    let settings = personal_settings(&dir).unwrap();
    assert_eq!(settings, dir.join("Relayhush.settings.json"));
    std::fs::write(
        &settings,
        br#"{"token":"test","relayhush-preferences-v1":"ok"}"#,
    )
    .unwrap();
    let moved = dir.join("moved");
    std::fs::create_dir(&moved).unwrap();
    std::fs::rename(marker, moved.join("Relayhush.local.txt")).unwrap();
    std::fs::rename(settings, moved.join("Relayhush.settings.json")).unwrap();
    let values = read(&personal_settings(&moved).unwrap()).unwrap();
    assert_eq!(values.len(), 1);
    assert_eq!(values["relayhush-preferences-v1"], "ok");
    std::fs::remove_dir_all(dir).unwrap();
}
