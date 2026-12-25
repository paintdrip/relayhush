use crate::StoreError;
use std::{
    fs::{self, File, OpenOptions},
    path::{Path, PathBuf},
};

/// Directory handles prohibit deletion/renaming on Windows; held throughout a
/// store operation. The managed root and its parent chain remain pinned for
/// the entire manager session.
pub(crate) struct Guard {
    _files: Vec<File>,
    pub(crate) volume: u64,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub(crate) struct Identity {
    pub(crate) volume: u64,
    pub(crate) file: u128,
}

#[cfg(windows)]
fn identity(f: &File, directory: bool) -> Result<Identity, StoreError> {
    use std::os::windows::io::AsRawHandle;
    use windows_sys::Win32::Storage::FileSystem::*;
    let mut info: BY_HANDLE_FILE_INFORMATION = unsafe { std::mem::zeroed() };
    let mut id: FILE_ID_INFO = unsafe { std::mem::zeroed() };
    let handle = f.as_raw_handle();
    // Reject links/reparse points using the opened handle, not a path snapshot.
    if unsafe { GetFileInformationByHandle(handle, &mut info) } == 0
        || unsafe {
            GetFileInformationByHandleEx(
                handle,
                FileIdInfo,
                (&mut id as *mut FILE_ID_INFO).cast(),
                std::mem::size_of::<FILE_ID_INFO>() as u32,
            )
        } == 0
        || info.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT != 0
        || (info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY != 0) != directory
        || (!directory && info.nNumberOfLinks != 1)
    {
        return Err(StoreError::UnsafePath);
    }
    Ok(Identity {
        volume: id.VolumeSerialNumber,
        file: u128::from_le_bytes(id.FileId.Identifier),
    })
}
#[cfg(not(windows))]
fn identity(f: &File, directory: bool) -> Result<Identity, StoreError> {
    use std::os::unix::fs::MetadataExt;
    let m = f.metadata()?;
    if m.is_dir() != directory || (!directory && (!m.is_file() || m.nlink() != 1)) {
        return Err(StoreError::UnsafePath);
    }
    Ok(Identity {
        volume: m.dev(),
        file: m.ino() as u128,
    })
}
fn checked_open(path: &Path, directory: bool) -> Result<File, StoreError> {
    let m = fs::symlink_metadata(path)?;
    if m.file_type().is_symlink() || m.is_dir() != directory || (!directory && !m.is_file()) {
        return Err(StoreError::UnsafePath);
    }
    let mut o = OpenOptions::new();
    o.read(true);
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        use windows_sys::Win32::Storage::FileSystem::*;
        o.share_mode(FILE_SHARE_READ | FILE_SHARE_WRITE)
            .custom_flags(FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS);
    }
    let file = o.open(path)?;
    identity(&file, directory)?;
    Ok(file)
}
impl Guard {
    pub(crate) fn new(path: &Path) -> Result<Self, StoreError> {
        if !path.is_absolute()
            || path.components().any(|c| {
                matches!(
                    c,
                    std::path::Component::ParentDir | std::path::Component::CurDir
                )
            })
        {
            return Err(StoreError::UnsafePath);
        }
        #[cfg(windows)]
        verify_local_ntfs(path)?;
        let mut chain: Vec<_> = path.ancestors().collect();
        chain.reverse();
        let mut files = Vec::new();
        let mut volume = None;
        for p in chain {
            if p.as_os_str().is_empty() {
                continue;
            }
            #[cfg(windows)]
            if matches!(
                p.components().next_back(),
                Some(std::path::Component::Prefix(_))
            ) {
                continue;
            }
            let f = checked_open(p, true)?;
            let id = identity(&f, true)?;
            if cfg!(windows) && volume.is_some_and(|v| v != id.volume) {
                return Err(StoreError::UnsafePath);
            }
            volume = Some(id.volume);
            files.push(f);
        }
        Ok(Self {
            _files: files,
            volume: volume.ok_or(StoreError::UnsafePath)?,
        })
    }
    pub(crate) fn file(&self, path: &Path) -> Result<File, StoreError> {
        let file = checked_open(path, false)?;
        if identity(&file, false)?.volume != self.volume {
            return Err(StoreError::UnsafePath);
        }
        Ok(file)
    }
    pub(crate) fn id(&self) -> Result<Identity, StoreError> {
        identity(self._files.last().ok_or(StoreError::UnsafePath)?, true)
    }
}
pub(crate) fn create_file(path: &Path) -> Result<File, StoreError> {
    let guard = Guard::new(path.parent().ok_or(StoreError::UnsafePath)?)?;
    let mut o = OpenOptions::new();
    o.write(true).read(true).create_new(true);
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        use windows_sys::Win32::Storage::FileSystem::*;
        o.share_mode(FILE_SHARE_READ)
            .custom_flags(FILE_FLAG_OPEN_REPARSE_POINT);
    }
    let f = o.open(path)?;
    if identity(&f, false)?.volume != guard.volume {
        return Err(StoreError::UnsafePath);
    }
    Ok(f)
}
pub(crate) fn create_dir(path: &Path) -> Result<Guard, StoreError> {
    let _parent = Guard::new(path.parent().ok_or(StoreError::UnsafePath)?)?;
    fs::create_dir(path)?;
    Guard::new(path)
}
pub(crate) fn existing_or_create(path: &Path) -> Result<Guard, StoreError> {
    match fs::symlink_metadata(path) {
        Ok(_) => Guard::new(path),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => create_dir(path),
        Err(e) => Err(e.into()),
    }
}

#[cfg(windows)]
pub(crate) fn known_folder() -> Result<PathBuf, StoreError> {
    use std::os::windows::ffi::OsStringExt;
    use windows_sys::Win32::{
        System::Com::CoTaskMemFree,
        UI::Shell::{FOLDERID_LocalAppData, SHGetKnownFolderPath},
    };
    let mut ptr = std::ptr::null_mut();
    let result =
        unsafe { SHGetKnownFolderPath(&FOLDERID_LocalAppData, 0, std::ptr::null_mut(), &mut ptr) };
    if result < 0 || ptr.is_null() {
        return Err(StoreError::UnsafePath);
    }
    let path = unsafe {
        let mut n = 0;
        while *ptr.add(n) != 0 {
            n += 1;
        }
        let s = std::ffi::OsString::from_wide(std::slice::from_raw_parts(ptr, n));
        CoTaskMemFree(ptr.cast());
        PathBuf::from(s)
    };
    verify_local_ntfs(&path)?;
    Ok(path)
}
#[cfg(windows)]
fn verify_local_ntfs(path: &Path) -> Result<(), StoreError> {
    use std::os::windows::ffi::OsStrExt;
    use std::path::{Component, Prefix};
    use windows_sys::Win32::Storage::FileSystem::*;
    let mut components = path.components();
    let Some(Component::Prefix(prefix)) = components.next() else {
        return Err(StoreError::UnsafePath);
    };
    let disk = match prefix.kind() {
        Prefix::Disk(d) | Prefix::VerbatimDisk(d) => d,
        _ => return Err(StoreError::UnsafePath),
    };
    if !matches!(components.next(), Some(Component::RootDir)) {
        return Err(StoreError::UnsafePath);
    }
    let drive = [disk as u16, b':' as u16, b'\\' as u16, 0];
    let mut fs = [0u16; 16];
    if unsafe { GetDriveTypeW(drive.as_ptr()) } != 3
        || unsafe {
            GetVolumeInformationW(
                drive.as_ptr(),
                std::ptr::null_mut(),
                0,
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                fs.as_mut_ptr(),
                fs.len() as u32,
            )
        } == 0
        || !std::ffi::OsStr::new("NTFS")
            .encode_wide()
            .eq(fs.iter().copied().take_while(|x| *x != 0))
    {
        return Err(StoreError::UnsafePath);
    }
    Ok(())
}
#[cfg(not(windows))]
pub(crate) fn known_folder() -> Result<PathBuf, StoreError> {
    Err(StoreError::Unsupported)
}
/// Initial install only: protect the root with a non-inherited DACL allowing
/// the actual directory owner and LocalSystem. Children inherit this ACL.
#[cfg(windows)]
pub(crate) fn private_root(path: &Path) -> Result<Guard, StoreError> {
    use std::os::windows::ffi::OsStrExt;
    use windows_sys::Win32::{
        Foundation::LocalFree,
        Security::{
            Authorization::{
                ConvertStringSecurityDescriptorToSecurityDescriptorW, SDDL_REVISION_1,
            },
            SECURITY_ATTRIBUTES,
        },
        Storage::FileSystem::CreateDirectoryW,
    };
    let _parent = Guard::new(path.parent().ok_or(StoreError::UnsafePath)?)?;
    let sddl: Vec<u16> = "D:P(A;OICI;FA;;;OW)(A;OICI;FA;;;SY)"
        .encode_utf16()
        .chain([0])
        .collect();
    let mut sd = std::ptr::null_mut();
    if unsafe {
        ConvertStringSecurityDescriptorToSecurityDescriptorW(
            sddl.as_ptr(),
            SDDL_REVISION_1,
            &mut sd,
            std::ptr::null_mut(),
        )
    } == 0
    {
        return Err(StoreError::UnsafePath);
    }
    let attrs = SECURITY_ATTRIBUTES {
        nLength: std::mem::size_of::<SECURITY_ATTRIBUTES>() as u32,
        lpSecurityDescriptor: sd,
        bInheritHandle: 0,
    };
    let name: Vec<u16> = path.as_os_str().encode_wide().chain([0]).collect();
    let ok = unsafe { CreateDirectoryW(name.as_ptr(), &attrs) };
    unsafe { LocalFree(sd) };
    if ok == 0 {
        return Err(StoreError::Io);
    }
    Guard::new(path)
}
#[cfg(not(windows))]
pub(crate) fn private_root(_path: &Path) -> Result<Guard, StoreError> {
    Err(StoreError::Unsupported)
}
/// Code files are read-only and deny both write and delete sharing until the
/// child process has been started (or for the entire owned session).
pub(crate) fn locked_code(path: &Path) -> Result<File, StoreError> {
    let guard = Guard::new(path.parent().ok_or(StoreError::UnsafePath)?)?;
    let mut o = OpenOptions::new();
    o.read(true);
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        use windows_sys::Win32::Storage::FileSystem::*;
        o.share_mode(FILE_SHARE_READ)
            .custom_flags(FILE_FLAG_OPEN_REPARSE_POINT);
    }
    #[cfg(not(windows))]
    if fs::symlink_metadata(path)?.file_type().is_symlink() {
        return Err(StoreError::UnsafePath);
    }
    let f = o.open(path)?;
    if identity(&f, false)?.volume != guard.volume {
        return Err(StoreError::UnsafePath);
    }
    Ok(f)
}

/// Cooperates with the managed desktop's generation writer lease. The
/// fixed-name file is never truncated or written. Windows opens the final
/// reparse point itself and validates the live file handle, then refuses
/// all sharing until the handle is dropped.
pub(crate) fn generation_writer_lock(directory: &Path) -> Result<File, StoreError> {
    let guard = Guard::new(directory)?;
    let path = directory.join("desktop.lock");
    match fs::symlink_metadata(&path) {
        Ok(meta) if meta.file_type().is_symlink() || !meta.is_file() => {
            return Err(StoreError::UnsafePath);
        }
        Ok(_) => (),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => (),
        Err(e) if cfg!(windows) && matches!(e.raw_os_error(), Some(32 | 33)) => {
            return Err(StoreError::Busy);
        }
        Err(e) => return Err(e.into()),
    }
    let mut opts = OpenOptions::new();
    opts.read(true).write(true).create(true).truncate(false);
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        use windows_sys::Win32::Storage::FileSystem::FILE_FLAG_OPEN_REPARSE_POINT;
        opts.share_mode(0)
            .custom_flags(FILE_FLAG_OPEN_REPARSE_POINT);
    }
    let file = opts.open(path).map_err(|e| {
        // ERROR_SHARING_VIOLATION or ERROR_LOCK_VIOLATION. Other open
        // failures are reported without exposing filesystem paths.
        if cfg!(windows) && matches!(e.raw_os_error(), Some(32 | 33)) {
            StoreError::Busy
        } else {
            StoreError::Io
        }
    })?;
    if identity(&file, false)?.volume != guard.volume {
        return Err(StoreError::UnsafePath);
    }
    // Non-Windows is only the deterministic fixture implementation;
    // managed installation remains Windows x64 only.
    #[cfg(not(windows))]
    file.try_lock().map_err(|_| StoreError::Busy)?;
    Ok(file)
}
