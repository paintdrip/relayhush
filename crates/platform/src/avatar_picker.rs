//! Windows-only native single-file picker. This module returns a selection, never
//! opens the selected file or uploads it. Use a dedicated UI-dialog thread.
use std::{
    ffi::{OsString, c_void},
    os::windows::ffi::OsStringExt,
    path::{Path, PathBuf},
};
use windows::{
    Win32::{
        Foundation::HWND,
        System::Com::{
            CLSCTX_INPROC_SERVER, COINIT_APARTMENTTHREADED, CoCreateInstance, CoInitializeEx,
            CoTaskMemFree, CoUninitialize,
        },
        UI::Shell::{
            Common::COMDLG_FILTERSPEC, FOS_DONTADDTORECENT, FOS_FILEMUSTEXIST, FOS_FORCEFILESYSTEM,
            FOS_NOCHANGEDIR, FOS_NODEREFERENCELINKS, FOS_PATHMUSTEXIST, FileOpenDialog,
            IFileOpenDialog, SIGDN_FILESYSPATH,
        },
    },
    core::{PCWSTR, w},
};
use windows_sys::Win32::UI::{
    Input::KeyboardAndMouse::GetActiveWindow,
    WindowsAndMessaging::{GetForegroundWindow, GetWindowThreadProcessId},
};

fn own_window(hwnd: *mut c_void) -> bool {
    if hwnd.is_null() {
        return false;
    }
    let mut pid = 0u32;
    // SAFETY: valid writable pid storage; invalid HWND returns zero.
    let thread = unsafe { GetWindowThreadProcessId(hwnd, &mut pid) };
    thread != 0 && pid == std::process::id()
}

/// Called from the native UI on explicit picker-button click; never borrow an
/// unrelated foreground window. A null/foreign handle fails closed.
pub fn active_owner() -> Option<usize> {
    // SAFETY: these are read-only Win32 window queries.
    let active = unsafe { GetActiveWindow() };
    if own_window(active) {
        return Some(active as usize);
    }
    let foreground = unsafe { GetForegroundWindow() };
    own_window(foreground).then_some(foreground as usize)
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct PickerUnavailable;
struct Apartment;
impl Drop for Apartment {
    fn drop(&mut self) {
        // SAFETY: exactly balances successful CoInitializeEx on this same thread.
        unsafe { CoUninitialize() };
    }
}

/// Show the system file picker on the caller's dedicated dialog thread.
/// Cancel is Ok(None); no selected path is persisted or logged.
pub fn choose_png(owner: usize, title: &str) -> Result<Option<PathBuf>, PickerUnavailable> {
    if !own_window(owner as *mut c_void) {
        return Err(PickerUnavailable);
    }
    show_dialog(Some(HWND(owner as *mut c_void)), title, None)
}

fn show_dialog(
    owner: Option<HWND>,
    title: &str,
    initial: Option<&Path>,
) -> Result<Option<PathBuf>, PickerUnavailable> {
    // SAFETY: this dedicated thread owns the COM apartment and all interfaces.
    unsafe { CoInitializeEx(None, COINIT_APARTMENTTHREADED) }
        .ok()
        .map_err(|_| PickerUnavailable)?;
    let _apartment = Apartment;
    // SAFETY: in-process system Common Item Dialog with a live COM apartment.
    let dialog: IFileOpenDialog =
        unsafe { CoCreateInstance(&FileOpenDialog, None, CLSCTX_INPROC_SERVER) }
            .map_err(|_| PickerUnavailable)?;
    let title: Vec<u16> = title.encode_utf16().chain(std::iter::once(0)).collect();
    let filter = [COMDLG_FILTERSPEC {
        pszName: w!("PNG (*.png)"),
        pszSpec: w!("*.png"),
    }];
    // SAFETY: string buffers remain alive for the calls; the system copies
    // filter/title strings. File selection remains modal only on this thread.
    unsafe {
        let options = dialog.GetOptions().map_err(|_| PickerUnavailable)?;
        dialog
            .SetOptions(
                options
                    | FOS_FORCEFILESYSTEM
                    | FOS_FILEMUSTEXIST
                    | FOS_PATHMUSTEXIST
                    | FOS_DONTADDTORECENT
                    | FOS_NOCHANGEDIR
                    | FOS_NODEREFERENCELINKS,
            )
            .map_err(|_| PickerUnavailable)?;
        dialog
            .SetFileTypes(&filter)
            .map_err(|_| PickerUnavailable)?;
        dialog.SetFileTypeIndex(1).map_err(|_| PickerUnavailable)?;
        dialog
            .SetDefaultExtension(w!("png"))
            .map_err(|_| PickerUnavailable)?;
        dialog
            .SetTitle(PCWSTR(title.as_ptr()))
            .map_err(|_| PickerUnavailable)?;
        #[cfg(not(test))]
        if let Some(initial) = initial {
            // Only used to select the synthetic fixture in the explicit lab.
            use std::os::windows::ffi::OsStrExt;
            let name: Vec<u16> = initial
                .as_os_str()
                .encode_wide()
                .chain(std::iter::once(0))
                .collect();
            dialog
                .SetFileName(PCWSTR(name.as_ptr()))
                .map_err(|_| PickerUnavailable)?;
        }
        #[cfg(test)]
        if let Some(initial) = initial {
            // Explicit isolated fixture directory, then base filename. The
            // shell is not asked to resolve an absolute name in another folder.
            use std::os::windows::ffi::OsStrExt;
            use windows::Win32::UI::Shell::{IShellItem, SHCreateItemFromParsingName};
            let directory: Vec<u16> = initial
                .parent()
                .ok_or(PickerUnavailable)?
                .as_os_str()
                .encode_wide()
                .chain(std::iter::once(0))
                .collect();
            let folder: IShellItem = SHCreateItemFromParsingName(PCWSTR(directory.as_ptr()), None)
                .map_err(|_| PickerUnavailable)?;
            dialog.SetFolder(&folder).map_err(|_| PickerUnavailable)?;
            let name: Vec<u16> = initial
                .file_name()
                .ok_or(PickerUnavailable)?
                .encode_wide()
                .chain(std::iter::once(0))
                .collect();
            dialog
                .SetFileName(PCWSTR(name.as_ptr()))
                .map_err(|_| PickerUnavailable)?;
        }
        if let Err(error) = dialog.Show(owner) {
            // HRESULT_FROM_WIN32(ERROR_CANCELLED).
            return if error.code().0 == 0x800704c7u32 as i32 {
                Ok(None)
            } else {
                Err(PickerUnavailable)
            };
        }
        let item = dialog.GetResult().map_err(|_| PickerUnavailable)?;
        let ptr = item
            .GetDisplayName(SIGDN_FILESYSPATH)
            .map_err(|_| PickerUnavailable)?;
        if ptr.0.is_null() {
            return Err(PickerUnavailable);
        }
        // SAFETY: IShellItem::GetDisplayName returns a NUL-terminated allocated
        // UTF-16 string. Copy it before releasing the COM task allocation.
        let result = PathBuf::from(OsString::from_wide(ptr.as_wide()));
        CoTaskMemFree(Some(ptr.0.cast()));
        if !result.is_absolute()
            || !result
                .extension()
                .and_then(|v| v.to_str())
                .is_some_and(|s| s.eq_ignore_ascii_case("png"))
        {
            return Err(PickerUnavailable);
        }
        Ok(Some(result))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{
        sync::{
            Arc,
            atomic::{AtomicBool, Ordering},
        },
        thread,
        time::{Duration, Instant},
    };
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        BM_CLICK, FindWindowW, GetDlgItem, GetWindowTextW, PostMessageW, WM_CLOSE,
    };

    /// Isolated test of the actual system dialog, not the desktop renderer.
    /// No screenshots, foreign-window input, or real files.
    fn interact(title: &str, accept: bool, done: Arc<AtomicBool>) -> thread::JoinHandle<()> {
        let title: Vec<u16> = title.encode_utf16().chain(std::iter::once(0)).collect();
        thread::spawn(move || {
            let deadline = Instant::now() + Duration::from_secs(14);
            let mut observed = None;
            let mut activated = false;
            while Instant::now() < deadline {
                if done.load(Ordering::Acquire) {
                    assert!(activated, "Dialog ended before our verified action");
                    return;
                }
                if !activated {
                    let hwnd = unsafe { FindWindowW(std::ptr::null(), title.as_ptr()) };
                    if own_window(hwnd) {
                        let start = *observed.get_or_insert_with(Instant::now);
                        if start.elapsed() >= Duration::from_millis(450) {
                            if accept {
                                // Only the standard Open button in the test-owned dialog.
                                let button = unsafe { GetDlgItem(hwnd, 1) };
                                if own_window(button) {
                                    let mut label = [0u16; 64];
                                    let len = unsafe {
                                        GetWindowTextW(
                                            button,
                                            label.as_mut_ptr(),
                                            label.len() as i32,
                                        )
                                    };
                                    if len > 0
                                        && String::from_utf16_lossy(&label[..len as usize])
                                            .replace('&', "")
                                            .eq_ignore_ascii_case("Open")
                                    {
                                        assert_ne!(
                                            unsafe { PostMessageW(button, BM_CLICK, 0, 0) },
                                            0
                                        );
                                        println!("OWNED_PICKER_OPEN_CONTROL_ACTIVATED");
                                        activated = true;
                                    }
                                }
                            } else {
                                assert_ne!(unsafe { PostMessageW(hwnd, WM_CLOSE, 0, 0) }, 0);
                                println!("OWNED_PICKER_CANCELLED");
                                activated = true;
                            }
                        }
                    }
                }
                thread::sleep(Duration::from_millis(100));
            }
            eprintln!("Verified test-owned dialog action did not complete");
            std::process::exit(1); // only this explicit isolated test process
        })
    }

    #[test]
    #[ignore = "requires explicit isolated Windows dialog lab"]
    fn native_picker_lab() {
        assert_eq!(std::env::var("RELAYHUSH_PICKER_LAB").as_deref(), Ok("1"));
        assert!(!own_window(std::ptr::null_mut()));
        let before = std::env::current_dir().unwrap();
        let title = format!("Relayhush synthetic picker cancel {}", std::process::id());
        let done = Arc::new(AtomicBool::new(false));
        let observer = interact(&title, false, done.clone());
        let cancelled = show_dialog(None, &title, None);
        done.store(true, Ordering::Release);
        observer.join().unwrap();
        assert!(cancelled.unwrap().is_none());
        assert_eq!(std::env::current_dir().unwrap(), before);
        println!("NATIVE_PICKER_CANCEL_PASS");
        let folder = std::env::temp_dir().join(format!("relayhush-picker-{}", std::process::id()));
        std::fs::create_dir(&folder).unwrap();
        let fixture = folder.join("selection.png");
        // Selection tests extension and exact path, not decoding: original
        // small synthetic PNG generated by the avatar API fixture.
        const PNG: &[u8] = &[
            137, 80, 78, 71, 13, 10, 26, 10, 0, 0, 0, 13, 73, 72, 68, 82, 0, 0, 0, 1, 0, 0, 0, 1,
            8, 2, 0, 0, 0, 144, 119, 83, 222, 0, 0, 0, 12, 73, 68, 65, 84, 120, 156, 99, 248, 207,
            192, 0, 0, 3, 1, 1, 0, 201, 254, 146, 239, 0, 0, 0, 0, 73, 69, 78, 68, 174, 66, 96,
            130,
        ];
        std::fs::write(&fixture, PNG).unwrap();
        let title = format!("Relayhush synthetic picker select {}", std::process::id());
        let done = Arc::new(AtomicBool::new(false));
        let observer = interact(&title, true, done.clone());
        let selected = show_dialog(None, &title, Some(&fixture));
        done.store(true, Ordering::Release);
        observer.join().unwrap();
        let selected = selected
            .unwrap()
            .expect("dialog unexpectedly returned cancellation");
        // Shell paths may differ in case or use a long-path representation.
        // Never read a different file: require the known synthetic filename
        // and matching canonical path before checking actual fixture bytes.
        assert!(
            selected
                .file_name()
                .and_then(|v| v.to_str())
                .is_some_and(|name| name.eq_ignore_ascii_case("selection.png")),
            "dialog selected a non-fixture filename"
        );
        let actual = std::fs::canonicalize(&selected).unwrap();
        let expected = std::fs::canonicalize(&fixture).unwrap();
        assert!(
            actual
                .to_string_lossy()
                .eq_ignore_ascii_case(&expected.to_string_lossy()),
            "dialog selected a different canonical file"
        );
        assert_eq!(std::fs::read(&fixture).unwrap(), PNG);
        assert_eq!(std::env::current_dir().unwrap(), before);
        std::fs::remove_file(fixture).unwrap();
        std::fs::remove_dir(folder).unwrap();
        println!("NATIVE_PICKER_SELECT_PASS");
    }
}
