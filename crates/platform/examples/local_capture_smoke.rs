//! Interactive local acceptance harness. Never writes or transmits captured pixels.
use relayhush_platform::{CaptureQuality, CaptureSession, CaptureStatus, list_targets};
use std::{
    io::{self, Write},
    time::{Duration, Instant},
};
fn prompt(text: &str) -> Result<String, io::Error> {
    print!("{text}");
    io::stdout().flush()?;
    let mut s = String::new();
    io::stdin().read_line(&mut s)?;
    Ok(s.trim().to_owned())
}
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let targets = list_targets()?;
    if targets.is_empty() {
        return Err("No eligible Windows capture targets".into());
    }
    for (i, t) in targets.iter().enumerate() {
        println!("{} | {:?} | {}", i + 1, t.target, t.name.escape_debug());
    }
    let index = prompt("Choose an exact source number (blank cancels): ")?;
    if index.is_empty() {
        return Ok(());
    }
    let target = targets
        .get(
            index
                .parse::<usize>()?
                .checked_sub(1)
                .ok_or("Invalid index")?,
        )
        .ok_or("Invalid index")?;
    println!(
        "Selected {:?} {}. This will read pixels locally for 10 seconds, no files or network.",
        target.target,
        target.name.escape_debug()
    );
    if prompt("Type CAPTURE to approve, anything else cancels: ")? != "CAPTURE" {
        return Ok(());
    }
    let mut session = CaptureSession::start(target.target, true, CaptureQuality::P480_15)?;
    let start = Instant::now();
    let mut frames = 0;
    while start.elapsed() < Duration::from_secs(10) && session.status() == CaptureStatus::Running {
        if let Some(frame) = session.latest_frame() {
            frames += 1;
            println!("Frame {frames}: {}x{} BGRA8", frame.width, frame.height);
        }
        std::thread::sleep(Duration::from_millis(20));
    }
    let status = session.status();
    session.stop();
    println!("Captured {frames} frames locally; status before explicit stop: {status:?}");
    if frames == 0 {
        return Err("No capture frames observed".into());
    }
    Ok(())
}
