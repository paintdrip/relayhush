//! A user-initiated, write-only Windows invitation copy. No clipboard polling or reads.
use std::ptr;
use windows_sys::Win32::{
    Foundation::{GlobalFree, HGLOBAL},
    System::{
        DataExchange::{CloseClipboard, EmptyClipboard, OpenClipboard, SetClipboardData},
        Memory::{GMEM_MOVEABLE, GlobalAlloc, GlobalLock, GlobalUnlock},
    },
    UI::WindowsAndMessaging::{GetForegroundWindow, GetWindowThreadProcessId},
};
use zeroize::Zeroize;

// As specified by Microsoft for CF_UNICODETEXT. No OLE initialization or clipboard reader.
const UNICODE_TEXT: u32 = 13;
struct Clipboard;
impl Drop for Clipboard {
    fn drop(&mut self) {
        // SAFETY: constructed only after opening on this synchronous foreground thread.
        unsafe {
            CloseClipboard();
        }
    }
}
struct Allocation(HGLOBAL, usize);
impl Drop for Allocation {
    fn drop(&mut self) {
        if self.0.is_null() {
            return;
        }
        // SAFETY: if Windows accepted the allocation, its handle was removed first.
        // Otherwise it remains ours. A nonnull lock spans precisely the requested allocation.
        unsafe {
            let addr = GlobalLock(self.0).cast::<u16>();
            if !addr.is_null() {
                std::slice::from_raw_parts_mut(addr, self.1).zeroize();
                GlobalUnlock(self.0);
            }
            GlobalFree(self.0);
        }
    }
}
/// Returns true only after Windows took ownership of this link's Unicode allocation.
/// Unlike the public GPUI write API, a busy clipboard is observable. No retry, sleeps,
/// external clipboard read, input injection, or background access. A retry is another click.
pub fn copy_member_invitation(link: &str) -> bool {
    if link.is_empty() || link.len() > 8192 || link.chars().any(char::is_control) {
        return false;
    }
    // SAFETY: querying the foreground window and its owner does not grant access to it.
    let window = unsafe { GetForegroundWindow() };
    let mut pid = 0u32;
    if window.is_null()
        || unsafe { GetWindowThreadProcessId(window, &mut pid) } == 0
        || pid != std::process::id()
    {
        return false;
    }
    // SAFETY: known current-process window. If anyone holds the clipboard this is a no-op.
    if unsafe { OpenClipboard(window) } == 0 {
        return false;
    }
    let _clipboard = Clipboard;
    let units = link.encode_utf16().count() + 1;
    // SAFETY: validated byte bound, positive size, movable storage required by SetClipboardData.
    let mut mem = Allocation(
        unsafe { GlobalAlloc(GMEM_MOVEABLE, units * size_of::<u16>()) },
        units,
    );
    if mem.0.is_null() {
        return false;
    }
    // SAFETY: the single lock is released before transfer; exactly units UTF-16 values including NUL.
    unsafe {
        let data = GlobalLock(mem.0).cast::<u16>();
        if data.is_null() {
            return false;
        }
        for (i, u) in link.encode_utf16().chain(std::iter::once(0)).enumerate() {
            data.add(i).write(u);
        }
        GlobalUnlock(mem.0);
        if GetForegroundWindow() != window
            || EmptyClipboard() == 0
            || SetClipboardData(UNICODE_TEXT, mem.0).is_null()
        {
            return false;
        }
    }
    mem.0 = ptr::null_mut(); // transferred to Windows; never read/free the system's copy
    true
}
