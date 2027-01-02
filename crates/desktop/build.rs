//! Package our original multi-size ICO in the ordinary Windows GPUI binary.
//! No toolchain discovery, new crate, executable resource or extra runtime file.
use std::{env, fs, path::PathBuf};

fn u16le(b: &[u8]) -> u16 {
    u16::from_le_bytes(b[..2].try_into().unwrap())
}
fn u32le(b: &[u8]) -> u32 {
    u32::from_le_bytes(b[..4].try_into().unwrap())
}

// Win32 RESOURCEHEADER with ordinal identifiers, neutral language, DWORD alignment.
fn record(out: &mut Vec<u8>, kind: u16, id: u16, data: &[u8]) {
    out.extend((data.len() as u32).to_le_bytes());
    out.extend(32u32.to_le_bytes());
    for x in [0xffff, kind, 0xffff, id] {
        out.extend(x.to_le_bytes());
    }
    out.extend(0u32.to_le_bytes()); // data version
    out.extend((if kind == 0 { 0u16 } else { 0x1030u16 }).to_le_bytes());
    out.extend(0u16.to_le_bytes()); // language neutral
    out.extend([0u8; 8]); // version and characteristics
    out.extend(data);
    while !out.len().is_multiple_of(4) {
        out.push(0);
    }
}

fn main() {
    println!("cargo::rerun-if-changed=assets/relayhush.ico");
    if env::var("CARGO_CFG_TARGET_OS").as_deref() != Ok("windows")
        || env::var("CARGO_FEATURE_GPUI_SHELL").is_err()
    {
        return;
    }
    let ico = include_bytes!("assets/relayhush.ico");
    assert_eq!(&ico[..4], &[0, 0, 1, 0]);
    let count = u16le(&ico[4..]);
    let mut group = ico[..6].to_vec();
    let mut out = Vec::new();
    record(&mut out, 0, 0, &[]); // null resource required by the Windows linker
    for i in 0..count {
        let start = 6 + usize::from(i) * 16;
        let entry = &ico[start..start + 16];
        let len = u32le(&entry[8..]) as usize;
        let offset = u32le(&entry[12..]) as usize;
        record(&mut out, 3, i + 1, &ico[offset..offset + len]);
        group.extend(&entry[..12]);
        group.extend((i + 1).to_le_bytes());
    }
    // gpui_platform_windows 0.3.0::load_icon selects group resource ID 1.
    record(&mut out, 14, 1, &group);
    let path = PathBuf::from(env::var_os("OUT_DIR").unwrap()).join("relayhush-icon.res");
    fs::write(&path, out).expect("write the required Windows icon");
    println!(
        "cargo::rustc-link-arg-bin=relayhush-desktop={}",
        path.display()
    );
}
