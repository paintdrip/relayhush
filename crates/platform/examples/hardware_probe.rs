//! Local Media Foundation hardware detection/configuration probe. No capture or transmission.
use relayhush_platform::{EncoderConfig, probe_h264_hardware};
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = std::env::args().skip(1);
    let value = |arg: Option<String>, fallback: u32| -> Result<u32, std::num::ParseIntError> {
        arg.map(|v| v.parse()).unwrap_or(Ok(fallback))
    };
    let config = EncoderConfig::new(
        value(args.next(), 1280)?,
        value(args.next(), 720)?,
        value(args.next(), 30)?,
        value(args.next(), 1_800_000)?,
    )?;
    if args.next().is_some() {
        return Err("Usage: hardware_probe [width height fps bitrate_bits_per_sec]".into());
    }
    let report = probe_h264_hardware(config)?;
    if report.candidates.is_empty() {
        println!("No registered NV12→H.264 hardware transforms found.");
    }
    for candidate in &report.candidates {
        println!(
            "{} | {:?}",
            candidate.name.escape_debug(),
            candidate.configuration
        );
    }
    println!(
        "Exact requested configuration accepted: {}",
        report.has_accepted_candidate()
    );
    println!(
        "Hardware encoding active: {} (probe never starts streaming)",
        report.hardware_encoding_active()
    );
    Ok(())
}
