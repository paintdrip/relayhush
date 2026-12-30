//! Read-only Windows Installer identity preflight. This module has no install,
//! execute, elevate, database-write or custom-action API.
use crate::UpdateError;
use std::{ffi::c_void, os::windows::ffi::OsStrExt, path::Path, ptr};
const UPGRADE_CODE: &str = "{AC98289C-74C5-430D-9423-E55D033B0913}";
const SUCCESS: u32 = 0;
#[link(name = "msi")]
unsafe extern "system" {
    fn MsiOpenDatabaseW(path: *const u16, persist: *const u16, database: *mut u32) -> u32;
    fn MsiCloseHandle(handle: u32) -> u32;
    fn MsiDatabaseOpenViewW(db: u32, sql: *const u16, view: *mut u32) -> u32;
    fn MsiViewExecute(view: u32, record: u32) -> u32;
    fn MsiViewFetch(view: u32, record: *mut u32) -> u32;
    fn MsiRecordGetStringW(record: u32, field: u32, value: *mut u16, size: *mut u32) -> u32;
    fn MsiGetSummaryInformationW(db: u32, path: *const u16, updates: u32, info: *mut u32) -> u32;
    fn MsiSummaryInfoGetPropertyW(
        info: u32,
        id: u32,
        data_type: *mut u32,
        integer: *mut i32,
        time: *mut c_void,
        value: *mut u16,
        size: *mut u32,
    ) -> u32;
}
struct Handle(u32);
impl Drop for Handle {
    fn drop(&mut self) {
        if self.0 != 0 {
            unsafe {
                MsiCloseHandle(self.0);
            }
        }
    }
}
fn handle(f: impl FnOnce(*mut u32) -> u32) -> Result<Handle, UpdateError> {
    let mut h = Handle(0);
    if f(&mut h.0) == SUCCESS && h.0 != 0 {
        Ok(h)
    } else {
        Err(UpdateError::UnsafeArchive)
    }
}
fn string(f: impl FnOnce(*mut u16, *mut u32) -> u32) -> Result<String, UpdateError> {
    let mut b = [0u16; 256];
    let mut n = b.len() as u32;
    if f(b.as_mut_ptr(), &mut n) != SUCCESS || n == 0 || n as usize >= b.len() {
        return Err(UpdateError::UnsafeArchive);
    }
    String::from_utf16(&b[..n as usize]).map_err(|_| UpdateError::UnsafeArchive)
}
fn property(db: &Handle, key: &'static str) -> Result<Option<String>, UpdateError> {
    // Every key is an internal literal, no user/package content enters the query.
    let sql = format!("SELECT `Value` FROM `Property` WHERE `Property`='{key}'")
        .encode_utf16()
        .chain([0])
        .collect::<Vec<_>>();
    let v = handle(|h| unsafe { MsiDatabaseOpenViewW(db.0, sql.as_ptr(), h) })?;
    if unsafe { MsiViewExecute(v.0, 0) } != SUCCESS {
        return Err(UpdateError::UnsafeArchive);
    }
    let mut row = Handle(0);
    match unsafe { MsiViewFetch(v.0, &mut row.0) } {
        SUCCESS if row.0 != 0 => (),
        259 if row.0 == 0 => return Ok(None), // ERROR_NO_MORE_ITEMS, not a read error
        _ => return Err(UpdateError::UnsafeArchive),
    }
    let result = string(|buf, n| unsafe { MsiRecordGetStringW(row.0, 1, buf, n) })?;
    let mut next = Handle(0);
    if unsafe { MsiViewFetch(v.0, &mut next.0) } != 259 {
        return Err(UpdateError::UnsafeArchive);
    }
    Ok(Some(result))
}
pub(super) fn verify(path: &Path, expected: &str) -> Result<(), UpdateError> {
    let p = path
        .as_os_str()
        .encode_wide()
        .chain([0])
        .collect::<Vec<_>>();
    if p[..p.len() - 1].contains(&0) {
        return Err(UpdateError::UnsafeArchive);
    }
    // MSIDBOPEN_READONLY = NULL, and no MsiInstallProduct/MsiDoAction.
    let db = handle(|h| unsafe { MsiOpenDatabaseW(p.as_ptr(), ptr::null(), h) })?;
    for (key, value) in [
        ("ProductName", "Relayhush"),
        ("Manufacturer", "Relayhush"),
        ("ProductVersion", expected),
    ] {
        if property(&db, key)?.as_deref() != Some(value) {
            return Err(UpdateError::UnsafeArchive);
        }
    }
    if !property(&db, "UpgradeCode")?.is_some_and(|code| code.eq_ignore_ascii_case(UPGRADE_CODE))
        || property(&db, "ALLUSERS")?.is_some()
    {
        return Err(UpdateError::UnsafeArchive);
    }
    let summary = handle(|h| unsafe { MsiGetSummaryInformationW(db.0, ptr::null(), 0, h) })?;
    let mut typ = 0;
    let template = string(|b, n| unsafe {
        MsiSummaryInfoGetPropertyW(
            summary.0,
            7,
            &mut typ,
            ptr::null_mut(),
            ptr::null_mut(),
            b,
            n,
        )
    })?;
    if typ != 30
        || !template
            .split(';')
            .next()
            .is_some_and(|p| p.eq_ignore_ascii_case("x64"))
    {
        return Err(UpdateError::UnsafeArchive);
    }
    // PID_WORDCOUNT (15), VT_I4 (3). The exact per-user member authoring
    // uses compressed, long-name, original media with the non-elevated bit.
    let mut wordcount = 0i32;
    let mut ignored = [0u16; 2];
    let mut length = ignored.len() as u32;
    let rc = unsafe {
        MsiSummaryInfoGetPropertyW(
            summary.0,
            15,
            &mut typ,
            &mut wordcount,
            ptr::null_mut(),
            ignored.as_mut_ptr(),
            &mut length,
        )
    };
    if rc != SUCCESS || typ != 3 || wordcount != 10 {
        return Err(UpdateError::UnsafeArchive);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    #[ignore = "requires generated inert native MSI databases on Windows"]
    fn actual_readonly_msi_identity_and_architecture() {
        let root = std::path::PathBuf::from(
            std::env::var_os("RELAYHUSH_MSI_IDENTITY_FIXTURES")
                .expect("private inert fixture directory"),
        );
        assert!(verify(&root.join("good.msi"), "0.2.1").is_ok());
        assert!(verify(&root.join("good.msi"), "0.2.2").is_err());
        for bad in [
            "wrong-family",
            "wrong-product",
            "wrong-company",
            "wrong-arch",
            "per-machine",
            "dual-scope",
            "needs-elevation",
            "no-wordcount",
            "not-msi",
        ] {
            assert!(
                verify(&root.join(format!("{bad}.msi")), "0.2.1").is_err(),
                "{bad}"
            );
        }
        println!(
            "READONLY_MSI_PREFLIGHT_PASS exact x64 registry-free package identity and version; no package installed"
        );
    }
}
