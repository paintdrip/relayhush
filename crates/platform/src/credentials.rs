//! Opt-in Windows Credential Manager storage for an exact validated server
//! origin. Calling code must explicitly authorize remember/forget and perform
//! blocking OS calls off the UI/render/media threads.
use sha2::{Digest, Sha256};
use url::{Host, Url};
use zeroize::Zeroize;

#[derive(Clone, Copy, PartialEq, Eq)]
pub struct CredentialOrigin([u8; 32]);

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CredentialError {
    Unsupported,
    InvalidOrigin,
    InvalidToken,
    Unavailable,
    CorruptEntry,
}
impl CredentialOrigin {
    pub fn parse(raw: &str) -> Result<Self, CredentialError> {
        let raw = raw.trim();
        if raw.len() > 2048 || raw.chars().any(|c| c.is_control() || c.is_whitespace()) {
            return Err(CredentialError::InvalidOrigin);
        }
        let url = Url::parse(raw).map_err(|_| CredentialError::InvalidOrigin)?;
        let local = match url.host() {
            Some(Host::Domain("localhost")) => true,
            Some(Host::Ipv4(v)) => v.is_loopback(),
            Some(Host::Ipv6(v)) => v.is_loopback(),
            _ => false,
        };
        if url.host().is_none()
            || !url.username().is_empty()
            || url.password().is_some()
            || url.path() != "/"
            || url.query().is_some()
            || url.fragment().is_some()
            || (url.scheme() != "https" && !(url.scheme() == "http" && local))
        {
            return Err(CredentialError::InvalidOrigin);
        }
        // URL's tuple origin canonicalizes host case/IDN and default port.
        // Derive an exact local namespace, not a wildcard or visible raw URL.
        let digest = Sha256::digest(url.origin().ascii_serialization().as_bytes());
        Ok(Self(digest.into()))
    }

    #[cfg(windows)]
    fn target(&self) -> Vec<u16> {
        use std::fmt::Write;
        let mut target = String::from("Relayhush/session/v1/");
        for byte in self.0 {
            let _ = write!(&mut target, "{byte:02x}");
        }
        target.encode_utf16().chain(std::iter::once(0)).collect()
    }
}

/// A bearer token deliberately implements neither Debug, Display nor Clone.
/// Any copy a caller makes via expose() is independently their responsibility.
pub struct RememberedToken([u8; 43]);
impl RememberedToken {
    pub fn new(token: &str) -> Result<Self, CredentialError> {
        Self::from_bytes(token.as_bytes())
    }
    fn from_bytes(bytes: &[u8]) -> Result<Self, CredentialError> {
        if bytes.len() != 43
            || !bytes
                .iter()
                .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_'))
        {
            return Err(CredentialError::InvalidToken);
        }
        let mut out = [0; 43];
        out.copy_from_slice(bytes);
        Ok(Self(out))
    }
    pub fn expose(&self) -> &str {
        std::str::from_utf8(&self.0).expect("validated ASCII token")
    }
}
impl Drop for RememberedToken {
    fn drop(&mut self) {
        self.0.zeroize();
    }
}

pub const fn supported() -> bool {
    cfg!(windows)
}

#[cfg(windows)]
pub use native::{forget, recall, remember};
#[cfg(not(windows))]
pub fn remember(_: &CredentialOrigin, _: &RememberedToken) -> Result<(), CredentialError> {
    Err(CredentialError::Unsupported)
}
#[cfg(not(windows))]
pub fn recall(_: &CredentialOrigin) -> Result<Option<RememberedToken>, CredentialError> {
    Err(CredentialError::Unsupported)
}
#[cfg(not(windows))]
pub fn forget(_: &CredentialOrigin) -> Result<(), CredentialError> {
    Err(CredentialError::Unsupported)
}

#[cfg(windows)]
mod native {
    use super::*;
    use std::{ffi::c_void, ptr};
    use windows_sys::Win32::{
        Foundation::{ERROR_NOT_FOUND, GetLastError},
        Security::Credentials::{
            CRED_PERSIST_LOCAL_MACHINE, CRED_TYPE_GENERIC, CREDENTIALW, CredDeleteW, CredFree,
            CredReadW, CredWriteW,
        },
    };
    pub fn remember(
        origin: &CredentialOrigin,
        token: &RememberedToken,
    ) -> Result<(), CredentialError> {
        let mut target = origin.target();
        let mut label: Vec<u16> = "Relayhush session"
            .encode_utf16()
            .chain(std::iter::once(0))
            .collect();
        let mut blob = token.0;
        // SAFETY: CREDENTIALW is a POD structure with integer and pointer
        // fields; all irrelevant fields are zero/null. Input buffers live
        // through the synchronous CredWriteW call.
        let mut record: CREDENTIALW = unsafe { std::mem::zeroed() };
        record.Type = CRED_TYPE_GENERIC;
        record.TargetName = target.as_mut_ptr();
        record.CredentialBlob = blob.as_mut_ptr();
        record.CredentialBlobSize = blob.len() as u32;
        record.Persist = CRED_PERSIST_LOCAL_MACHINE;
        record.UserName = label.as_mut_ptr();
        let result = unsafe { CredWriteW(&record, 0) };
        blob.zeroize();
        if result == 0 {
            Err(CredentialError::Unavailable)
        } else {
            Ok(())
        }
    }
    struct Allocation(*mut CREDENTIALW);
    impl Drop for Allocation {
        fn drop(&mut self) {
            // SAFETY: this exact returned buffer is owned by CredReadW and
            // must be released once with CredFree.
            unsafe { CredFree(self.0.cast::<c_void>()) };
        }
    }
    pub fn recall(origin: &CredentialOrigin) -> Result<Option<RememberedToken>, CredentialError> {
        let target = origin.target();
        let mut raw = ptr::null_mut::<CREDENTIALW>();
        // SAFETY: NUL-terminated exact target and out pointer.
        if unsafe { CredReadW(target.as_ptr(), CRED_TYPE_GENERIC, 0, &mut raw) } == 0 {
            return if unsafe { GetLastError() } == ERROR_NOT_FOUND {
                Ok(None)
            } else {
                Err(CredentialError::Unavailable)
            };
        }
        if raw.is_null() {
            return Err(CredentialError::CorruptEntry);
        }
        let _owned = Allocation(raw);
        let record = unsafe { &*raw };
        if record.Type != CRED_TYPE_GENERIC
            || record.Persist != CRED_PERSIST_LOCAL_MACHINE
            || record.CredentialBlobSize != 43
            || record.CredentialBlob.is_null()
        {
            return Err(CredentialError::CorruptEntry);
        }
        // SAFETY: returned credential owns exactly the advertised mutable
        // blob; copy validated bytes, wipe this local OS-allocated copy,
        // and then release it. This does not mutate the stored credential.
        let blob = unsafe { std::slice::from_raw_parts_mut(record.CredentialBlob, 43) };
        let result = RememberedToken::from_bytes(blob).map_err(|_| CredentialError::CorruptEntry);
        blob.zeroize();
        result.map(Some)
    }
    pub fn forget(origin: &CredentialOrigin) -> Result<(), CredentialError> {
        let target = origin.target();
        // SAFETY: exact valid NUL-terminated Relayhush target and generic type.
        if unsafe { CredDeleteW(target.as_ptr(), CRED_TYPE_GENERIC, 0) } != 0
            || unsafe { GetLastError() } == ERROR_NOT_FOUND
        {
            Ok(())
        } else {
            Err(CredentialError::Unavailable)
        }
    }
}

#[cfg(all(test, windows))]
mod tests {
    use super::*;
    struct Cleanup(CredentialOrigin);
    impl Drop for Cleanup {
        fn drop(&mut self) {
            let _ = forget(&self.0);
        }
    }
    #[test]
    #[ignore = "explicit isolated Windows credential test only"]
    fn native_roundtrip() {
        assert_eq!(
            std::env::var("RELAYHUSH_CREDENTIAL_LAB").as_deref(),
            Ok("1")
        );
        let nonce = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let a = CredentialOrigin::parse(&format!(
            "https://relayhush-lab-{}-{nonce}.invalid",
            std::process::id()
        ))
        .unwrap();
        let b = CredentialOrigin::parse(&format!(
            "https://relayhush-lab-other-{}-{nonce}.invalid",
            std::process::id()
        ))
        .unwrap();
        // Refuse to overwrite any preexisting record, even this isolated namespace.
        assert!(recall(&a).unwrap().is_none());
        assert!(recall(&b).unwrap().is_none());
        let first = RememberedToken::new(&"A".repeat(43)).unwrap();
        let second = RememberedToken::new(&"B".repeat(43)).unwrap();
        remember(&a, &first).unwrap();
        let _cleanup = Cleanup(a);
        assert!(
            recall(&a)
                .unwrap()
                .is_some_and(|s| s.expose() == first.expose())
        );
        assert!(recall(&b).unwrap().is_none());
        remember(&a, &second).unwrap();
        assert!(
            recall(&a)
                .unwrap()
                .is_some_and(|s| s.expose() == second.expose())
        );
        forget(&a).unwrap();
        assert!(recall(&a).unwrap().is_none());
        forget(&a).unwrap();
        println!("CREDENTIAL_NATIVE_CREATE_REPLACE_ORIGIN_ISOLATE_DELETE_PASS");
    }
}
