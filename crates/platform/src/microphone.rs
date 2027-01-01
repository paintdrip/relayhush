//! Enumerating capture endpoints never opens a stream. Only a user-started
//! local meter opens WASAPI. Buffers are discarded, never copied or published.
use windows::{
    Win32::{
        Devices::FunctionDiscovery::PKEY_Device_FriendlyName,
        Media::Audio::{Endpoints::IAudioMeterInformation, *},
        System::Com::{StructuredStorage::*, *},
    },
    core::{HSTRING, PWSTR, Result},
};

struct Apartment;
impl Drop for Apartment {
    fn drop(&mut self) {
        unsafe { CoUninitialize() }
    }
}

fn apartment() -> Result<Apartment> {
    unsafe {
        CoInitializeEx(None, COINIT_MULTITHREADED).ok()?;
    }
    Ok(Apartment)
}

unsafe fn take_string(s: PWSTR) -> String {
    unsafe {
        let text = s.to_string().unwrap_or_default();
        CoTaskMemFree(Some(s.0.cast()));
        text
    }
}

pub fn inputs() -> Result<Vec<(String, String)>> {
    let _com = apartment()?;
    // SAFETY: all interfaces live on this apartment and are dropped before it.
    unsafe {
        let devices: IMMDeviceEnumerator = CoCreateInstance(&MMDeviceEnumerator, None, CLSCTX_ALL)?;
        let list = devices.EnumAudioEndpoints(eCapture, DEVICE_STATE_ACTIVE)?;
        let mut out = Vec::new();
        for i in 0..list.GetCount()?.min(128) {
            let Ok(endpoint) = list.Item(i) else { continue };
            let Ok(id) = endpoint.GetId() else { continue };
            let id = take_string(id);
            let Ok(store) = endpoint.OpenPropertyStore(STGM_READ) else {
                continue;
            };
            let Ok(mut value) = store.GetValue(&PKEY_Device_FriendlyName) else {
                continue;
            };
            let name = PropVariantToStringAlloc(&value);
            let _ = PropVariantClear(&mut value);
            if let Ok(name) = name {
                let name = take_string(name);
                if !name.is_empty() && !id.is_empty() {
                    out.push((id, name));
                }
            }
        }
        Ok(out)
    }
}

/// Call on a dedicated thread. The endpoint must be a current input, not a
/// playback/loopback device. A dropped view cancels via the callback.
pub fn meter(id: Option<&str>, mut update: impl FnMut(f32) -> bool) -> Result<()> {
    let _com = apartment()?;
    unsafe {
        let devices: IMMDeviceEnumerator = CoCreateInstance(&MMDeviceEnumerator, None, CLSCTX_ALL)?;
        let device = if let Some(id) = id {
            use windows::core::Interface;
            let selected = devices.GetDevice(&HSTRING::from(id))?;
            if selected.cast::<IMMEndpoint>()?.GetDataFlow()? != eCapture {
                return Err(windows::core::Error::from(
                    windows::Win32::Foundation::E_INVALIDARG,
                ));
            }
            selected
        } else {
            devices.GetDefaultAudioEndpoint(eCapture, eCommunications)?
        };
        let meter: IAudioMeterInformation = device.Activate(CLSCTX_ALL, None)?;
        let client: IAudioClient = device.Activate(CLSCTX_ALL, None)?;
        let fmt = client.GetMixFormat()?;
        let init = client.Initialize(AUDCLNT_SHAREMODE_SHARED, 0, 1_000_000, 0, fmt, None);
        CoTaskMemFree(Some(fmt.cast()));
        init?;
        let reader: IAudioCaptureClient = client.GetService()?;
        if !update(0.) {
            return Ok(());
        }
        client.Start()?;
        let start = std::time::Instant::now();
        while start.elapsed().as_secs() < 10 {
            std::thread::sleep(std::time::Duration::from_millis(40));
            for _ in 0..32 {
                if reader.GetNextPacketSize()? == 0 {
                    break;
                }
                let (mut data, mut frames, mut flags) = (std::ptr::null_mut(), 0, 0);
                reader.GetBuffer(&mut data, &mut frames, &mut flags, None, None)?;
                reader.ReleaseBuffer(frames)?;
            }
            if !update(meter.GetPeakValue()?) {
                break;
            }
        }
        client.Stop()
    }
}
