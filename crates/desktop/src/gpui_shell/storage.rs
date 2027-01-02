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

#[test]
fn manual_first_install_keeps_personal_preferences_and_requires_explicit_new_profile() {
    use crate::participant_mix_ui::{Mix, MixScope, ParticipantMixer};
    use relayhush_desktop::{Language, Preferences};
    use std::path::Path;

    // Model two distinct Windows locations in one disposable directory;
    // never mutate the process's APPDATA or access the credential vault.
    let root = std::env::temp_dir().join(format!(
        "rh-manual-profile-{}-{}",
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_nanos()
    ));
    struct Remove(std::path::PathBuf);
    impl Drop for Remove {
        fn drop(&mut self) {
            let _ = std::fs::remove_dir_all(&self.0);
        }
    }
    std::fs::create_dir(&root).unwrap();
    let _remove = Remove(root.clone());
    let old = root.join("personal");
    std::fs::create_dir(&old).unwrap();
    std::fs::write(
        old.join("Relayhush.local.txt"),
        b"relayhush-local-portable-v1\n",
    )
    .unwrap();
    let old_file = personal_settings(&old).unwrap();
    let new_file = root.join("AppData/Roaming/Relayhush/gpui-preferences-v1.json");
    fn store(v: Values) -> Store {
        Store {
            new_personal_profile: false,
            values: v,
            last: Values::new(),
            tx: None,
            worker: None,
        }
    }
    fn prefs(path: &Path) -> Preferences {
        eframe::get_value::<Preferences>(
            &store(read(path).unwrap_or_default()),
            "relayhush-preferences-v1",
        )
        .unwrap_or_default()
        .checked()
    }

    // Public build 2 uses these unchanged v1 keys and RON values in JSON.
    // The old hotkeys did not have modifier masks.
    let mut previous = store(Values::new());
    previous.set_string(
        "relayhush-preferences-v1",
        "(language:English,dark_theme:false,hotkeys:(keys:(119,120,121,122)),push_to_talk:true)"
            .into(),
    );
    previous.set_string("relayhush-microphone-v1", "fixture-device".into());
    previous.set_string(crate::session_store::KEY, "https://previous.invalid".into());
    let local = MixScope::new("https://previous.invalid", 11).unwrap();
    let mut mix = ParticipantMixer::default();
    let choice = Mix {
        voice_gain: 35,
        ..Mix::default()
    };
    assert!(mix.set(&local, 22, choice));
    eframe::set_value(&mut previous, "relayhush-participant-mixes-v1", &mix);
    write(&old_file, &previous.values).unwrap();
    let original = std::fs::read(&old_file).unwrap();
    assert_eq!(prefs(&old_file).language, Language::English);
    assert!(!prefs(&old_file).dark_theme);
    assert!(prefs(&old_file).push_to_talk);
    let restored: ParticipantMixer = eframe::get_value(
        &store(read(&old_file).unwrap()),
        "relayhush-participant-mixes-v1",
    )
    .unwrap();
    let restored = restored.checked();
    assert_eq!(restored.get(&local, 22), choice);
    assert_eq!(
        restored.get(&MixScope::new("https://other.invalid", 11).unwrap(), 22),
        Mix::default()
    );
    assert_eq!(
        restored.get(&MixScope::new("https://previous.invalid", 12).unwrap(), 22),
        Mix::default()
    );

    // A fresh stable preferences location has no inherited device, server,
    // account association, or remote mix. Recreate only explicit UI choices.
    assert!(!new_file.exists());
    assert!(prefs(&new_file).dark_theme);
    let mut fresh = store(Values::new());
    let new_prefs = Preferences {
        language: Language::English,
        dark_theme: false,
        ..Preferences::default()
    };
    eframe::set_value(&mut fresh, "relayhush-preferences-v1", &new_prefs);
    write(&new_file, &fresh.values).unwrap();
    let actual = read(&new_file).unwrap();
    assert_eq!(actual.len(), 1);
    assert!(!actual.contains_key(crate::session_store::KEY));
    assert!(!actual.contains_key("relayhush-microphone-v1"));
    assert!(!actual.contains_key("relayhush-participant-mixes-v1"));
    assert_eq!(prefs(&new_file).language, Language::English);
    assert!(!prefs(&new_file).dark_theme);
    assert_eq!(std::fs::read(&old_file).unwrap(), original);
    assert!(personal_settings(&old).is_some());
}
