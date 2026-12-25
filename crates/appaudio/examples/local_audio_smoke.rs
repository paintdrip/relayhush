//! Manual process-audio lab. Does not record, transmit or play back captured PCM.
use relayhush_appaudio::{AppAudioStatus, list_targets, start};
use std::time::{Duration, Instant};
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let targets = list_targets()?;
    if args.is_empty() {
        for target in targets {
            println!("{}: {}", target.pid(), target.name());
        }
        println!("Select only one process tree (includes all of its children).");
        println!(
            "Re-run with --include-process-tree PID to authorize 10 seconds of numeric-only capture metrics."
        );
        return Ok(());
    }
    if args.len() != 2 || args[0] != "--include-process-tree" {
        return Err("Usage: local_audio_smoke [--include-process-tree PID]".into());
    }
    let pid: u32 = args[1].parse()?;
    let target = targets
        .iter()
        .find(|t| t.pid() == pid)
        .ok_or("Target unavailable")?;
    println!(
        "Authorized root: {} ({}) and its child processes",
        target.name(),
        target.pid()
    );
    let session = start(target, true)?;
    let source = session.source();
    let start_time = Instant::now();
    let (mut frames, mut nonzero, mut max) = (0u32, 0u32, 0u16);
    while start_time.elapsed() < Duration::from_secs(10) {
        while let Some(frame) = source.next() {
            frames += 1;
            if frame.samples().iter().any(|s| *s != 0) {
                nonzero += 1;
            }
            max = max.max(
                frame
                    .samples()
                    .iter()
                    .map(|s| s.unsigned_abs())
                    .max()
                    .unwrap_or(0),
            );
        }
        match source.status() {
            AppAudioStatus::Starting | AppAudioStatus::Running => {}
            s => {
                println!("Capture ended: {s:?}, {:?}", source.error());
                break;
            }
        }
        std::thread::sleep(Duration::from_millis(5));
    }
    println!(
        "State: {:?}; frames {frames}; nonzero frames {nonzero}; peak {max}; error {:?}",
        source.status(),
        source.error()
    );
    session.stop();
    assert!(source.next().is_none());
    println!("Revoked; queued PCM inaccessible. No audio saved or transmitted.");
    if source.status() == AppAudioStatus::Failed {
        return Err("Native capture failed".into());
    }
    Ok(())
}
