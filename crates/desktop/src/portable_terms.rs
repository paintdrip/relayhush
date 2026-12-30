//! Consent applies to the distributed Windows portable binary only, never MIT source.
use std::{
    fs,
    io::{Read, Write},
    path::Path,
};

// Canonical exact same source bytes are carried by the isolated crates-only stage.
const TERMS: &str = include_str!("windows_binary_terms.txt");
const RECEIPT: &str = "windows-binary-terms-2026-12-30-1.txt";

fn terms() -> &'static str {
    TERMS.trim()
}

fn regular(path: &Path) -> bool {
    let Ok(meta) = fs::symlink_metadata(path) else {
        return false;
    };
    if !meta.is_file() || meta.file_type().is_symlink() {
        return false;
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if meta.file_attributes() & 0x400 != 0 {
            return false;
        }
    }
    true
}

fn has_receipt(path: &Path) -> bool {
    if !regular(path) {
        return false;
    }
    let mut raw = Vec::new();
    fs::File::open(path)
        .and_then(|f| f.take(4096).read_to_end(&mut raw))
        .is_ok()
        && raw == terms().as_bytes()
}

fn write_receipt(path: &Path) -> std::io::Result<()> {
    let dir = path
        .parent()
        .ok_or_else(|| std::io::Error::other("no receipt directory"))?;
    fs::create_dir_all(dir)?;
    // Refuse to replace a symlink/reparse point or nonordinary file.
    if fs::symlink_metadata(path).is_ok() && !regular(path) {
        return Err(std::io::Error::other("nonordinary receipt"));
    }
    let tmp = dir.join(format!("{}-{}.tmp", RECEIPT, std::process::id()));
    let mut f = fs::OpenOptions::new()
        .create_new(true)
        .write(true)
        .open(&tmp)?;
    let result = (|| {
        f.write_all(terms().as_bytes())?;
        f.sync_all()?;
        drop(f);
        fs::rename(&tmp, path)
    })();
    if result.is_err() {
        let _ = fs::remove_file(tmp);
    }
    result
}

fn accepted(portable: bool, receipt: &Path, ask: impl FnOnce() -> bool) -> bool {
    if !portable || has_receipt(receipt) {
        return true;
    }
    ask() && write_receipt(receipt).is_ok() && has_receipt(receipt)
}

#[cfg(all(windows, feature = "stable-client"))]
fn message_box(body: &str, flags: u32) -> i32 {
    // Official Win32 MessageBoxW uses UTF-16 NUL-terminated strings. No
    // external executable, network, OS policy or device access is involved.
    #[link(name = "user32")]
    unsafe extern "system" {
        fn MessageBoxW(
            owner: *mut std::ffi::c_void,
            text: *const u16,
            title: *const u16,
            kind: u32,
        ) -> i32;
    }
    let body: Vec<u16> = body.encode_utf16().chain([0]).collect();
    let caption: Vec<u16> = "Relayhush - Windows binary terms"
        .encode_utf16()
        .chain([0])
        .collect();
    // SAFETY: null owner is permitted; both immutable strings are live and
    // terminated throughout this synchronous Win32 call.
    unsafe { MessageBoxW(std::ptr::null_mut(), body.as_ptr(), caption.as_ptr(), flags) }
}

#[cfg(all(windows, feature = "stable-client"))]
pub(crate) fn allow_startup() -> bool {
    if crate::update_ui::flavor() != Some(relayhush_updater::BuildFlavor::StablePortable) {
        return true;
    }
    let Some(root) = std::env::var_os("APPDATA")
        .map(std::path::PathBuf::from)
        .filter(|p| p.is_absolute())
    else {
        return false;
    };
    let receipt = root.join("Relayhush").join(RECEIPT);
    let mut agreed = false;
    let allowed = accepted(true, &receipt, || {
        let prompt = format!(
            "{}\n\nПринять эти условия только для стороннего Windows-кода и продолжить? / Accept these binary-only terms and continue?",
            terms()
        );
        // MB_YESNO | MB_ICONINFORMATION | MB_DEFBUTTON2; only IDYES = 6.
        agreed = message_box(&prompt, 0x004 | 0x040 | 0x100) == 6;
        agreed
    });
    if agreed && !allowed {
        message_box(
            "Не удалось сохранить согласие. / Could not save your local acceptance.",
            0x030,
        );
    }
    allowed
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{cell::Cell, fs};
    #[test]
    fn only_a_marked_portable_app_requires_explicit_one_time_acceptance() {
        let root =
            std::env::temp_dir().join(format!("relayhush-terms-test-{}", std::process::id()));
        fs::create_dir(&root).expect("fresh private test directory");
        let receipt = root.join("receipt.txt");
        let calls = Cell::new(0);
        let deny = || {
            calls.set(calls.get() + 1);
            false
        };
        assert!(accepted(false, &receipt, deny));
        assert_eq!(calls.get(), 0);
        let rejected = accepted(true, &receipt, deny);
        let no_receipt = !receipt.exists();
        let approved = accepted(true, &receipt, || {
            calls.set(calls.get() + 1);
            true
        });
        let retained = receipt.is_file();
        let repeated = accepted(true, &receipt, deny);
        fs::remove_dir_all(root).unwrap();
        assert!(!rejected, "decline must prevent app startup");
        assert!(no_receipt, "decline cannot write a receipt");
        assert!(
            approved && retained && repeated,
            "affirmative acceptance must persist"
        );
        assert_eq!(
            calls.get(),
            2,
            "one decline, one affirmative; no prompt after receipt"
        );
    }
}
