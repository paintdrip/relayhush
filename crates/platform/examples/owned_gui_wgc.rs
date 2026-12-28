//! Hosted signed-out GUI witness only. Exact HWND, no enumeration or fallback.
#[cfg(windows)]
fn main() -> Result<(), Box<dyn std::error::Error>> {
    use std::{collections::HashSet, io::Write, path::PathBuf, sync::mpsc, time::Duration};
    use windows_capture::{
        capture::{Context, GraphicsCaptureApiHandler},
        frame::Frame,
        graphics_capture_api::InternalCaptureControl,
        settings::{
            ColorFormat, CursorCaptureSettings, DirtyRegionSettings, DrawBorderSettings,
            MinimumUpdateIntervalSettings, SecondaryWindowSettings, Settings,
        },
        window::Window,
    };
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        GetForegroundWindow, GetWindowThreadProcessId, IsWindowVisible,
    };
    #[derive(Clone, Copy)]
    struct Identity {
        hwnd: usize,
        pid: u32,
        thread: u32,
    }
    impl Identity {
        fn owned(self) -> bool {
            let mut observed = 0;
            // Exact supplied HWND only; no enumeration or desktop capture.
            unsafe {
                GetWindowThreadProcessId(self.hwnd as _, &mut observed) == self.thread
                    && self.thread != 0
                    && observed == self.pid
                    && IsWindowVisible(self.hwnd as _) != 0
                    && GetForegroundWindow() == self.hwnd as _
            }
        }
    }
    type Pixels = (u32, u32, Vec<u8>);
    struct Witness {
        owner: Identity,
        tx: mpsc::SyncSender<Pixels>,
    }
    impl GraphicsCaptureApiHandler for Witness {
        type Flags = (Identity, mpsc::SyncSender<Pixels>);
        type Error = std::io::Error;
        fn new(ctx: Context<Self::Flags>) -> Result<Self, Self::Error> {
            Ok(Self {
                owner: ctx.flags.0,
                tx: ctx.flags.1,
            })
        }
        fn on_frame_arrived(
            &mut self,
            frame: &mut Frame,
            control: InternalCaptureControl,
        ) -> Result<(), Self::Error> {
            if !self.owner.owned() {
                control.stop();
                return Ok(());
            }
            let (w, h) = (frame.width(), frame.height());
            if !(500..=1920).contains(&w) || !(300..=1080).contains(&h) {
                return Err(std::io::Error::other("unexpected bounded fixture geometry"));
            }
            let mut buffer = frame.buffer().map_err(std::io::Error::other)?;
            let stride = buffer.row_pitch() as usize;
            let source = buffer.as_raw_buffer();
            let row = w as usize * 4;
            if stride < row || source.len() < stride * h as usize {
                return Err(std::io::Error::other("invalid BGRA stride"));
            }
            let mut pixels = Vec::with_capacity(row * h as usize);
            for y in 0..h as usize {
                pixels.extend_from_slice(&source[y * stride..y * stride + row]);
            }
            if self.owner.owned() {
                let _ = self.tx.try_send((w, h, pixels));
            }
            control.stop();
            Ok(())
        }
    }
    for (key, value) in [
        ("GITHUB_ACTIONS", "true"),
        ("GITHUB_REPOSITORY", "paintdrip/relayhush"),
        ("RUNNER_ENVIRONMENT", "github-hosted"),
        ("RELAYHUSH_WGC_OWN_WINDOW", "1"),
    ] {
        if std::env::var(key).as_deref() != Ok(value) {
            return Err("only explicitly approved hosted signed-out fixture".into());
        }
    }
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.len() != 3 {
        return Err("expected exact child HWND, PID and private BMP path".into());
    }
    let hwnd: usize = args[0].parse()?;
    let pid: u32 = args[1].parse()?;
    let mut actual_pid = 0;
    let thread = unsafe { GetWindowThreadProcessId(hwnd as _, &mut actual_pid) };
    let owner = Identity { hwnd, pid, thread };
    if hwnd == 0 || pid == 0 || actual_pid != pid || !owner.owned() {
        return Err("refused non-owned or nonforeground source".into());
    }
    let path = PathBuf::from(&args[2]);
    let temp = PathBuf::from(std::env::var_os("RUNNER_TEMP").ok_or("no runner temp")?);
    if !path.starts_with(&temp)
        || path.exists()
        || path.extension().and_then(|s| s.to_str()) != Some("bmp")
    {
        return Err("refused nonfresh private output".into());
    }
    let (tx, rx) = mpsc::sync_channel(1);
    let control = Witness::start_free_threaded(Settings::new(
        Window::from_raw_hwnd(hwnd as _),
        CursorCaptureSettings::WithoutCursor,
        DrawBorderSettings::Default,
        SecondaryWindowSettings::Exclude,
        MinimumUpdateIntervalSettings::Default,
        DirtyRegionSettings::Default,
        ColorFormat::Bgra8,
        (owner, tx),
    ))?;
    let result = rx.recv_timeout(Duration::from_secs(8));
    control.stop()?;
    let (w, h, pixels) = result?;
    if !owner.owned() {
        return Err("source ownership changed during WGC".into());
    }
    let colors: HashSet<_> = pixels
        .as_chunks::<4>()
        .0
        .iter()
        .step_by(25)
        .map(|p| [p[0], p[1], p[2]])
        .collect();
    if colors.len() < 24 {
        return Err("WGC did not deliver a sufficiently painted fixture".into());
    }
    let mut output = std::fs::OpenOptions::new()
        .create_new(true)
        .write(true)
        .open(path)?;
    output.write_all(b"BM")?;
    output.write_all(&(54 + pixels.len() as u32).to_le_bytes())?;
    output.write_all(&[0; 4])?;
    output.write_all(&54u32.to_le_bytes())?;
    output.write_all(&40u32.to_le_bytes())?;
    output.write_all(&(w as i32).to_le_bytes())?;
    output.write_all(&(-(h as i32)).to_le_bytes())?;
    output.write_all(&1u16.to_le_bytes())?;
    output.write_all(&32u16.to_le_bytes())?;
    output.write_all(&0u32.to_le_bytes())?;
    output.write_all(&(pixels.len() as u32).to_le_bytes())?;
    output.write_all(&[0; 16])?;
    output.write_all(&pixels)?;
    println!(
        "OWN_WGC_GPU_BGRA_PASS dimensions={w}x{h} colors={}",
        colors.len()
    );
    Ok(())
}
#[cfg(not(windows))]
fn main() {
    panic!("Windows hosted fixture only");
}
