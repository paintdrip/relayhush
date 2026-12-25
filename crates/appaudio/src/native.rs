use super::*;
use std::{
    mem::{ManuallyDrop, size_of},
    sync::mpsc,
    thread,
};
use windows::{
    Win32::{
        Foundation::{CloseHandle, FILETIME, HANDLE, WAIT_OBJECT_0, WAIT_TIMEOUT},
        Media::Audio::*,
        System::{
            Com::{
                BLOB, COINIT_MULTITHREADED, CoInitializeEx, CoUninitialize, StructuredStorage::*,
            },
            Diagnostics::ToolHelp::{
                CreateToolhelp32Snapshot, PROCESSENTRY32W, Process32FirstW, Process32NextW,
                TH32CS_SNAPPROCESS,
            },
            Threading::{
                CreateEventW, GetProcessTimes, OpenProcess, PROCESS_NAME_WIN32,
                PROCESS_QUERY_LIMITED_INFORMATION, PROCESS_SYNCHRONIZE, QueryFullProcessImageNameW,
                WaitForSingleObject,
            },
            Variant::VT_BLOB,
        },
    },
    core::{HRESULT, Interface, PCWSTR, PWSTR, Ref, implement},
};

impl From<windows::core::Error> for AppAudioError {
    fn from(e: windows::core::Error) -> Self {
        Self::Os(e.to_string())
    }
}
struct Handle(HANDLE);
impl Drop for Handle {
    fn drop(&mut self) {
        unsafe {
            let _ = CloseHandle(self.0);
        }
    }
}
impl Handle {
    fn process(pid: u32) -> Result<Self, AppAudioError> {
        if pid == 0 || pid == std::process::id() {
            return Err(AppAudioError::InvalidTarget);
        }
        Ok(Self(unsafe {
            OpenProcess(
                PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_SYNCHRONIZE,
                false,
                pid,
            )?
        }))
    }
    fn alive(&self) -> bool {
        unsafe { WaitForSingleObject(self.0, 0) == WAIT_TIMEOUT }
    }
    fn created(&self) -> Result<u64, AppAudioError> {
        let (mut created, mut exit, mut kernel, mut user) = (
            FILETIME::default(),
            FILETIME::default(),
            FILETIME::default(),
            FILETIME::default(),
        );
        unsafe {
            GetProcessTimes(self.0, &mut created, &mut exit, &mut kernel, &mut user)?;
        }
        Ok((u64::from(created.dwHighDateTime) << 32) | u64::from(created.dwLowDateTime))
    }
    fn name(&self) -> Result<String, AppAudioError> {
        let mut path = vec![0u16; 32768];
        let mut len = path.len() as u32;
        unsafe {
            QueryFullProcessImageNameW(
                self.0,
                PROCESS_NAME_WIN32,
                PWSTR(path.as_mut_ptr()),
                &mut len,
            )?;
        }
        let name = String::from_utf16_lossy(&path[..len as usize]);
        if name.is_empty() {
            return Err(AppAudioError::InvalidTarget);
        }
        Ok(name)
    }
}
pub(super) fn list_targets() -> Result<Vec<ProcessTarget>, AppAudioError> {
    let list = Handle(unsafe { CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)? });
    let mut entry = PROCESSENTRY32W {
        dwSize: size_of::<PROCESSENTRY32W>() as u32,
        ..Default::default()
    };
    unsafe {
        Process32FirstW(list.0, &mut entry)?;
    }
    let mut targets = Vec::new();
    loop {
        let pid = entry.th32ProcessID;
        // Name and birth time must come from the same open process, not the snapshot.
        if let Ok(p) = Handle::process(pid)
            && let (Ok(name), Ok(created)) = (p.name(), p.created())
            && p.alive()
        {
            targets.push(ProcessTarget { pid, name, created });
        }
        if unsafe { Process32NextW(list.0, &mut entry) }.is_err() {
            break;
        }
    }
    targets.sort_by(|a, b| a.name.cmp(&b.name).then(a.pid.cmp(&b.pid)));
    Ok(targets)
}
pub(super) fn start(target: &ProcessTarget) -> Result<AppAudioSession, AppAudioError> {
    let source = PcmSource::new();
    let worker = source.clone();
    let target = target.clone();
    // COM, activation, packet processing, and cleanup remain on this worker.
    thread::Builder::new()
        .name("appaudio-capture".into())
        .spawn(move || match capture(&target, &worker) {
            Ok(()) => worker.close(AppAudioStatus::Ended),
            Err(e) => worker.fail(e),
        })
        .map_err(|e| AppAudioError::Os(e.to_string()))?;
    Ok(AppAudioSession { source })
}
struct Com;
impl Com {
    fn init() -> Result<Self, AppAudioError> {
        unsafe {
            CoInitializeEx(None, COINIT_MULTITHREADED).ok()?;
        }
        Ok(Self)
    }
}
impl Drop for Com {
    fn drop(&mut self) {
        unsafe {
            CoUninitialize();
        }
    }
}

// System activation is asynchronous. The agile handler contains only a bounded,
// thread-safe notification. The originating MTA retrieves the result.
#[implement(IActivateAudioInterfaceCompletionHandler)]
struct Completion {
    done: mpsc::SyncSender<()>,
}
impl IActivateAudioInterfaceCompletionHandler_Impl for Completion_Impl {
    fn ActivateCompleted(
        &self,
        _: Ref<IActivateAudioInterfaceAsyncOperation>,
    ) -> windows::core::Result<()> {
        let _ = self.done.try_send(());
        Ok(())
    }
}
fn active(source: &PcmSource, p: &Handle) -> bool {
    p.alive()
        && matches!(
            source.status(),
            AppAudioStatus::Starting | AppAudioStatus::Running
        )
}
fn capture(target: &ProcessTarget, source: &PcmSource) -> Result<(), AppAudioError> {
    let _com = Com::init()?;
    let p = Handle::process(target.pid)?;
    if p.created()? != target.created || p.name()? != target.name || !p.alive() {
        return Err(AppAudioError::InvalidTarget);
    }
    if !active(source, &p) {
        return Ok(());
    }

    let mut params = AUDIOCLIENT_ACTIVATION_PARAMS {
        ActivationType: AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK,
        Anonymous: AUDIOCLIENT_ACTIVATION_PARAMS_0 {
            ProcessLoopbackParams: AUDIOCLIENT_PROCESS_LOOPBACK_PARAMS {
                TargetProcessId: target.pid,
                ProcessLoopbackMode: PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE,
            },
        },
    };
    let prop = PROPVARIANT {
        Anonymous: PROPVARIANT_0 {
            Anonymous: ManuallyDrop::new(PROPVARIANT_0_0 {
                vt: VT_BLOB,
                wReserved1: 0,
                wReserved2: 0,
                wReserved3: 0,
                Anonymous: PROPVARIANT_0_0_0 {
                    blob: BLOB {
                        cbSize: size_of::<AUDIOCLIENT_ACTIVATION_PARAMS>() as u32,
                        pBlobData: (&mut params as *mut AUDIOCLIENT_ACTIVATION_PARAMS).cast(),
                    },
                },
            }),
        },
    };
    let (done, notification) = mpsc::sync_channel(1);
    let callback: IActivateAudioInterfaceCompletionHandler = Completion { done }.into();
    let op = unsafe {
        ActivateAudioInterfaceAsync(
            VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK,
            &IAudioClient::IID,
            Some(&prop),
            &callback,
        )?
    };
    // Never use IMMDevice endpoint/system-loopback fallback.
    let deadline = Instant::now() + Duration::from_secs(8);
    loop {
        match notification.recv_timeout(Duration::from_millis(10)) {
            Ok(()) => break,
            Err(mpsc::RecvTimeoutError::Disconnected) => {
                return Err(AppAudioError::Os("Activation callback disconnected".into()));
            }
            Err(mpsc::RecvTimeoutError::Timeout) => {}
        }
        if !active(source, &p) {
            return Ok(());
        }
        if Instant::now() >= deadline {
            return Err(AppAudioError::Os(
                "Process-loopback activation timed out".into(),
            ));
        }
    }
    if !active(source, &p) {
        return Ok(());
    }
    let event = Handle(unsafe { CreateEventW(None, false, false, PCWSTR::null())? });
    let mut hr = HRESULT(0);
    let mut iface = None;
    unsafe {
        op.GetActivateResult(&mut hr, &mut iface)?;
    }
    hr.ok()?;
    drop(op);
    let client: IAudioClient = iface
        .ok_or_else(|| AppAudioError::Os("Missing activated audio client".into()))?
        .cast()?;
    let format = WAVEFORMATEX {
        wFormatTag: WAVE_FORMAT_PCM as u16,
        nChannels: CHANNELS,
        nSamplesPerSec: SAMPLE_RATE,
        nAvgBytesPerSec: SAMPLE_RATE * u32::from(CHANNELS) * 2,
        nBlockAlign: CHANNELS * 2,
        wBitsPerSample: 16,
        cbSize: 0,
    };
    unsafe {
        // Request exact PCM; WASAPI shared-mode conversion performs any resampling.
        // Unsupported format or API is a hard failure, not a broader capture route.
        client.Initialize(
            AUDCLNT_SHAREMODE_SHARED,
            AUDCLNT_STREAMFLAGS_LOOPBACK
                | AUDCLNT_STREAMFLAGS_EVENTCALLBACK
                | AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM
                | AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY,
            0,
            0,
            &format,
            None,
        )?;
        client.SetEventHandle(event.0)?;
    }
    let max_frames = unsafe { client.GetBufferSize()? };
    if max_frames == 0 || max_frames > SAMPLE_RATE {
        return Err(AppAudioError::InvalidFrame);
    }
    let cap: IAudioCaptureClient = unsafe { client.GetService()? };
    let mut partial = Vec::with_capacity(SAMPLES_PER_FRAME);
    let mut last_packet = Instant::now();
    if !active(source, &p) {
        return Ok(());
    }
    unsafe {
        client.Start()?;
    }
    let result = (|| {
        if !source.mark_running() {
            return Ok(());
        }
        while active(source, &p) {
            let wait = unsafe { WaitForSingleObject(event.0, 10) };
            if wait == WAIT_TIMEOUT {
                continue;
            }
            if wait != WAIT_OBJECT_0 {
                return Err(AppAudioError::Os("Capture event failed".into()));
            }
            while active(source, &p) && unsafe { cap.GetNextPacketSize()? } > 0 {
                let (mut data, mut count, mut flags) = (std::ptr::null_mut(), 0u32, 0u32);
                unsafe {
                    cap.GetBuffer(&mut data, &mut count, &mut flags, None, None)?;
                }
                let packet = (|| {
                    if count > max_frames {
                        return Err(AppAudioError::InvalidFrame);
                    }
                    if last_packet.elapsed() > Duration::from_millis(100) {
                        partial.clear();
                    }
                    last_packet = Instant::now();
                    if flags
                        & (AUDCLNT_BUFFERFLAGS_DATA_DISCONTINUITY.0 as u32
                            | AUDCLNT_BUFFERFLAGS_TIMESTAMP_ERROR.0 as u32)
                        != 0
                    {
                        partial.clear();
                        if let Ok(mut q) = source.0.lock() {
                            q.frames.clear();
                        }
                        // Drop discontinuous packet instead of filling the gap with stale content.
                        return Ok(());
                    }
                    let silent = flags & AUDCLNT_BUFFERFLAGS_SILENT.0 as u32 != 0;
                    if !silent && data.is_null() && count != 0 {
                        return Err(AppAudioError::InvalidFrame);
                    }
                    let samples = count as usize * usize::from(CHANNELS);
                    for i in 0..samples {
                        let sample = if silent {
                            0
                        } else {
                            unsafe { std::ptr::read_unaligned(data.cast::<i16>().add(i)) }
                        };
                        partial.push(sample);
                        if partial.len() == SAMPLES_PER_FRAME {
                            if !active(source, &p) {
                                partial.clear();
                                break;
                            }
                            let frame = PcmFrame::new(std::mem::replace(
                                &mut partial,
                                Vec::with_capacity(SAMPLES_PER_FRAME),
                            ))?;
                            if !source.push(frame) {
                                break;
                            }
                        }
                    }
                    Ok(())
                })();
                unsafe {
                    cap.ReleaseBuffer(count)?;
                }
                packet?;
            }
        }
        Ok(())
    })();
    unsafe {
        let _ = client.Stop();
    }
    result
}
