//! Hardware-only codec discovery and media-type negotiation; not a streaming encoder.
use crate::PlatformError;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct EncoderConfig {
    width: u32,
    height: u32,
    fps: u32,
    bitrate: u32,
}
impl EncoderConfig {
    /// NV12 needs even dimensions. Upper bounds enforce the existing screen profiles.
    pub fn new(width: u32, height: u32, fps: u32, bitrate: u32) -> Result<Self, PlatformError> {
        if !(2..=1920).contains(&width)
            || !(2..=1080).contains(&height)
            || !width.is_multiple_of(2)
            || !height.is_multiple_of(2)
            || !(1..=60).contains(&fps)
            || !(64_000..=8_000_000).contains(&bitrate)
        {
            return Err(PlatformError::InvalidFrame);
        }
        Ok(Self {
            width,
            height,
            fps,
            bitrate,
        })
    }
    pub fn width(self) -> u32 {
        self.width
    }
    pub fn height(self) -> u32 {
        self.height
    }
    pub fn fps(self) -> u32 {
        self.fps
    }
    pub fn bitrate(self) -> u32 {
        self.bitrate
    }
}
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum CandidateConfiguration {
    Accepted,
    Rejected(String),
}
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct HardwareCandidate {
    pub name: String,
    pub configuration: CandidateConfiguration,
}
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct HardwareProbe {
    pub candidates: Vec<HardwareCandidate>,
}
impl HardwareProbe {
    pub fn has_accepted_candidate(&self) -> bool {
        self.candidates
            .iter()
            .any(|c| c.configuration == CandidateConfiguration::Accepted)
    }
    /// A media-type probe cannot prove actual hardware encoding is active.
    pub const fn hardware_encoding_active(&self) -> bool {
        false
    }
}
/// Enumerate registered hardware-only NV12/H264 transforms and attempt the exact
/// requested progressive baseline media types. This does not start streaming,
/// acquire capture pixels, or prove that a GPU produced an encoded access unit.
/// Run on a background worker; vendor activation may block.
#[cfg(not(windows))]
pub fn probe_h264_hardware(_: EncoderConfig) -> Result<HardwareProbe, PlatformError> {
    Err(PlatformError::Unsupported)
}
#[cfg(windows)]
pub fn probe_h264_hardware(config: EncoderConfig) -> Result<HardwareProbe, PlatformError> {
    std::thread::Builder::new()
        .name("relayhush-mf-probe".into())
        .spawn(move || native::probe(config))
        .map_err(|e| PlatformError::Os(e.to_string()))?
        .join()
        .map_err(|_| PlatformError::Os("Media Foundation probe panicked".into()))?
}
#[cfg(windows)]
mod native {
    use super::*;
    use windows::{
        Win32::{
            Foundation::E_NOTIMPL,
            Media::MediaFoundation::*,
            System::Com::{COINIT_MULTITHREADED, CoInitializeEx, CoTaskMemFree, CoUninitialize},
        },
        core::{GUID, Result as WinResult},
    };
    fn error(e: windows::core::Error) -> PlatformError {
        PlatformError::Os(e.to_string())
    }
    struct Com;
    impl Com {
        fn new() -> WinResult<Self> {
            unsafe { CoInitializeEx(None, COINIT_MULTITHREADED) }.ok()?;
            Ok(Self)
        }
    }
    impl Drop for Com {
        fn drop(&mut self) {
            unsafe { CoUninitialize() }
        }
    }
    struct Mf;
    impl Mf {
        fn new() -> WinResult<Self> {
            unsafe { MFStartup(MF_VERSION, MFSTARTUP_NOSOCKET) }?;
            Ok(Self)
        }
    }
    impl Drop for Mf {
        fn drop(&mut self) {
            let _ = unsafe { MFShutdown() };
        }
    }
    // MFTEnumEx allocates an array of individually AddRef'd IMFActivate pointers.
    struct ActivationArray {
        ptr: *mut Option<IMFActivate>,
        count: usize,
    }
    impl ActivationArray {
        fn new() -> WinResult<Self> {
            let input = MFT_REGISTER_TYPE_INFO {
                guidMajorType: MFMediaType_Video,
                guidSubtype: MFVideoFormat_NV12,
            };
            let output = MFT_REGISTER_TYPE_INFO {
                guidMajorType: MFMediaType_Video,
                guidSubtype: MFVideoFormat_H264,
            };
            let mut ptr = std::ptr::null_mut();
            let mut count = 0;
            unsafe {
                MFTEnumEx(
                    MFT_CATEGORY_VIDEO_ENCODER,
                    MFT_ENUM_FLAG_HARDWARE | MFT_ENUM_FLAG_SORTANDFILTER,
                    Some(&input),
                    Some(&output),
                    &mut ptr,
                    &mut count,
                )
            }?;
            Ok(Self {
                ptr,
                count: count as usize,
            })
        }
        fn entries(&self) -> &[Option<IMFActivate>] {
            if self.ptr.is_null() || self.count == 0 {
                &[]
            } else {
                unsafe { std::slice::from_raw_parts(self.ptr, self.count) }
            }
        }
    }
    impl Drop for ActivationArray {
        fn drop(&mut self) {
            if !self.ptr.is_null() {
                unsafe {
                    for item in std::slice::from_raw_parts_mut(self.ptr, self.count) {
                        drop(item.take());
                    }
                    CoTaskMemFree(Some(self.ptr.cast()));
                }
            }
        }
    }
    struct Active<'a>(&'a IMFActivate, IMFTransform);
    impl Drop for Active<'_> {
        fn drop(&mut self) {
            let _ = unsafe { self.0.ShutdownObject() };
        }
    }
    fn type_for(config: EncoderConfig, subtype: GUID) -> WinResult<IMFMediaType> {
        let ty = unsafe { MFCreateMediaType() }?;
        unsafe {
            ty.SetGUID(&MF_MT_MAJOR_TYPE, &MFMediaType_Video)?;
            ty.SetGUID(&MF_MT_SUBTYPE, &subtype)?;
            ty.SetUINT64(
                &MF_MT_FRAME_SIZE,
                (u64::from(config.width) << 32) | u64::from(config.height),
            )?;
            ty.SetUINT64(&MF_MT_FRAME_RATE, (u64::from(config.fps) << 32) | 1)?;
            ty.SetUINT64(&MF_MT_PIXEL_ASPECT_RATIO, (1u64 << 32) | 1)?;
            ty.SetUINT32(&MF_MT_INTERLACE_MODE, MFVideoInterlace_Progressive.0 as u32)?;
            if subtype == MFVideoFormat_H264 {
                ty.SetUINT32(&MF_MT_AVG_BITRATE, config.bitrate)?;
                ty.SetUINT32(&MF_MT_MPEG2_PROFILE, eAVEncH264VProfile_Base.0 as u32)?;
            } else {
                ty.SetUINT32(&MF_MT_DEFAULT_STRIDE, config.width)?;
                ty.SetUINT32(&MF_MT_ALL_SAMPLES_INDEPENDENT, 1)?;
            }
        }
        Ok(ty)
    }
    fn configuration(activation: &IMFActivate, config: EncoderConfig) -> WinResult<()> {
        let transform = unsafe { activation.ActivateObject::<IMFTransform>() }?;
        let active = Active(activation, transform);
        let transform = &active.1;
        unsafe {
            let attributes = transform.GetAttributes()?;
            if attributes.GetUINT32(&MF_TRANSFORM_ASYNC).unwrap_or(0) != 0 {
                attributes.SetUINT32(&MF_TRANSFORM_ASYNC_UNLOCK, 1)?;
            }
            let (mut inputs, mut outputs) = (0, 0);
            transform.GetStreamCount(&mut inputs, &mut outputs)?;
            if inputs != 1 || outputs != 1 {
                return Err(windows::core::Error::new(
                    E_NOTIMPL,
                    "Expected exactly one input and output stream",
                ));
            }
            let (mut input, mut output) = ([0], [0]);
            match transform.GetStreamIDs(&mut input, &mut output) {
                Ok(()) => {}
                Err(e) if e.code() == E_NOTIMPL => {}
                Err(e) => return Err(e),
            }
            transform.SetOutputType(output[0], &type_for(config, MFVideoFormat_H264)?, 0)?;
            transform.SetInputType(input[0], &type_for(config, MFVideoFormat_NV12)?, 0)?;
        }
        Ok(())
    }
    fn name(activation: &IMFActivate) -> String {
        let result = || -> WinResult<String> {
            let len = unsafe { activation.GetStringLength(&MFT_FRIENDLY_NAME_Attribute) }?;
            if len > 4096 {
                return Ok("Unnamed hardware encoder".into());
            }
            let mut buf = vec![0u16; len as usize + 1];
            let mut actual = 0;
            unsafe {
                activation.GetString(&MFT_FRIENDLY_NAME_Attribute, &mut buf, Some(&mut actual))
            }?;
            Ok(String::from_utf16_lossy(
                &buf[..(actual as usize).min(buf.len())],
            ))
        };
        result().unwrap_or_else(|_| "Unnamed hardware encoder".into())
    }
    pub fn probe(config: EncoderConfig) -> Result<HardwareProbe, PlatformError> {
        let _com = Com::new().map_err(error)?;
        let _mf = Mf::new().map_err(error)?;
        let activations = ActivationArray::new().map_err(error)?;
        let candidates = activations
            .entries()
            .iter()
            .flatten()
            .map(|activation| HardwareCandidate {
                name: name(activation),
                configuration: match configuration(activation, config) {
                    Ok(()) => CandidateConfiguration::Accepted,
                    Err(e) => CandidateConfiguration::Rejected(e.to_string()),
                },
            })
            .collect();
        Ok(HardwareProbe { candidates })
    }
}
