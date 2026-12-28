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
        thread,
        time::{Duration, Instant},
    };
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        BM_CLICK, FindWindowW, GetDlgItem, PostMessageW, WM_CLOSE,
    };

    /// Isolated test of the actual system dialog, not the desktop renderer.
    /// No screenshots, foreign-window input, or real files.
    fn interact(title: &str, accept: bool) -> thread::JoinHandle<()> {
        let title: Vec<u16> = title.encode_utf16().chain(std::iter::once(0)).collect();
        thread::spawn(move || {
            let deadline = Instant::now() + Duration::from_secs(12);
            while Instant::now() < deadline {
                // SAFETY: exact unique synthetic title only; verify process
                // ownership before interacting with the discovered window.
                let hwnd = unsafe { FindWindowW(std::ptr::null(), title.as_ptr()) };
                if own_window(hwnd) {
                    if accept {
                        // Only the standard Open button of our own dialog.
                        let button = unsafe { GetDlgItem(hwnd, 1) };
                        if own_window(button) {
                            let sent = unsafe { PostMessageW(button, BM_CLICK, 0, 0) };
                            assert_ne!(sent, 0);
                            println!("OWNED_PICKER_OPEN_CONTROL_ACTIVATED");
                            return;
                        }
                    } else {
                        let sent = unsafe { PostMessageW(hwnd, WM_CLOSE, 0, 0) };
                        assert_ne!(sent, 0);
                        println!("OWNED_PICKER_CANCELLED");
                        return;
                    }
                }
                thread::sleep(Duration::from_millis(100));
            }
            eprintln!("No test-owned Windows file dialog/control appeared");
            // This process contains only the explicitly requested lab test.
            // Avoid leaving a modal window hanging if a hosted runner has no desktop.
            std::process::exit(1);
        })
    }

    #[test]
    #[ignore = "requires explicit isolated Windows dialog lab"]
    fn native_picker_lab() {
        assert_eq!(std::env::var("RELAYHUSH_PICKER_LAB").as_deref(), Ok("1"));
        assert!(!own_window(std::ptr::null_mut()));
        let before = std::env::current_dir().unwrap();
        let title = format!("Relayhush synthetic picker cancel {}", std::process::id());
        let observer = interact(&title, false);
        assert!(show_dialog(None, &title, None).unwrap().is_none());
        observer.join().unwrap();
        assert_eq!(std::env::current_dir().unwrap(), before);
        println!("NATIVE_PICKER_CANCEL_PASS");
        let fixture =
            std::env::temp_dir().join(format!("relayhush-picker-{}.png", std::process::id()));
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
        let observer = interact(&title, true);
        let selected = show_dialog(None, &title, Some(&fixture)).unwrap();
        observer.join().unwrap();
        assert!(
            selected.as_ref().is_some_and(|p| p == &fixture),
            "fixture path not returned"
        );
        assert_eq!(std::env::current_dir().unwrap(), before);
        std::fs::remove_file(fixture).unwrap();
        println!("NATIVE_PICKER_SELECT_PASS");
    }
}
