//! Streaming validation of an unsigned portable ZIP. We never extract archive entries.
use crate::{BuildFlavor, MAX_DOWNLOAD_BYTES, UpdateError, check_cancel};
use std::{
    collections::{HashMap, HashSet},
    io::{Read, Seek, SeekFrom},
    sync::atomic::AtomicBool,
};
const MAX_ENTRIES: usize = 2048;
const MAX_ENTRY: u64 = 128 * 1024 * 1024;
const MAX_EXPANDED: u64 = 192 * 1024 * 1024;
const MAX_PREFIX: usize = 128 * 1024;
fn unsafe_archive<T>() -> Result<T, UpdateError> {
    Err(UpdateError::UnsafeArchive)
}
fn rd_u16(b: &[u8], i: usize) -> Option<u16> {
    Some(u16::from_le_bytes(b.get(i..i + 2)?.try_into().ok()?))
}
fn rd_u32(b: &[u8], i: usize) -> Option<u32> {
    Some(u32::from_le_bytes(b.get(i..i + 4)?.try_into().ok()?))
}
// Check the end-of-central-directory before letting the parser allocate metadata.
// This scope needs neither split archives nor ZIP64; require exactly one bounded archive.
fn envelope<R: Read + Seek>(r: &mut R) -> Result<usize, UpdateError> {
    let length = r
        .seek(SeekFrom::End(0))
        .map_err(|_| UpdateError::UnsafeArchive)?;
    if !(22..=MAX_DOWNLOAD_BYTES).contains(&length) {
        return unsafe_archive();
    }
    let tail_len = length.min(65_557) as usize;
    let mut tail = vec![0; tail_len];
    r.seek(SeekFrom::Start(length - tail_len as u64))
        .map_err(|_| UpdateError::UnsafeArchive)?;
    r.read_exact(&mut tail)
        .map_err(|_| UpdateError::UnsafeArchive)?;
    let offset = (0..=tail_len - 22)
        .rev()
        .find(|&i| {
            tail.get(i..i + 4) == Some(b"PK\x05\x06")
                && rd_u16(&tail, i + 20).is_some_and(|n| i + 22 + n as usize == tail_len)
        })
        .ok_or(UpdateError::UnsafeArchive)?;
    let count = rd_u16(&tail, offset + 10).ok_or(UpdateError::UnsafeArchive)? as usize;
    let central_bytes = rd_u32(&tail, offset + 12).ok_or(UpdateError::UnsafeArchive)? as u64;
    let central_start = rd_u32(&tail, offset + 16).ok_or(UpdateError::UnsafeArchive)? as u64;
    if rd_u16(&tail, offset + 4) != Some(0)
        || rd_u16(&tail, offset + 6) != Some(0)
        || rd_u16(&tail, offset + 8) != Some(count as u16)
        || count == 0
        || count > MAX_ENTRIES
        || central_start.checked_add(central_bytes)
            != Some(length - tail_len as u64 + offset as u64)
    {
        return unsafe_archive();
    }
    let central_end = length - tail_len as u64 + offset as u64;
    // Do not let a ZIP64 locator override the bounded classic entry count in
    // ZipArchive::new(), even if an attacker embeds its signature in a comment.
    if central_end >= 20 {
        r.seek(SeekFrom::Start(central_end - 20))
            .map_err(|_| UpdateError::UnsafeArchive)?;
        let mut locator = [0u8; 4];
        r.read_exact(&mut locator)
            .map_err(|_| UpdateError::UnsafeArchive)?;
        if locator == *b"PK\x06\x07" {
            return unsafe_archive();
        }
    }
    // Verify the exact number and span of raw classic central headers *before*
    // handing any metadata to the general parser. No central gaps, hidden extra
    // headers, separate ZIP64 end records or split-disk offsets are accepted.
    let mut cursor = central_start;
    for _ in 0..count {
        if cursor.checked_add(46).is_none_or(|end| end > central_end) {
            return unsafe_archive();
        }
        r.seek(SeekFrom::Start(cursor))
            .map_err(|_| UpdateError::UnsafeArchive)?;
        let mut header = [0u8; 46];
        r.read_exact(&mut header)
            .map_err(|_| UpdateError::UnsafeArchive)?;
        if header[..4] != *b"PK\x01\x02"
            || rd_u16(&header, 34) != Some(0)
            || rd_u32(&header, 42)
                .is_none_or(|header_offset| u64::from(header_offset) >= central_start)
        {
            return unsafe_archive();
        }
        let name = u64::from(rd_u16(&header, 28).ok_or(UpdateError::UnsafeArchive)?);
        let extra = u64::from(rd_u16(&header, 30).ok_or(UpdateError::UnsafeArchive)?);
        let comment = u64::from(rd_u16(&header, 32).ok_or(UpdateError::UnsafeArchive)?);
        if !(1..=240).contains(&name) {
            return unsafe_archive();
        }
        cursor = cursor
            .checked_add(46 + name + extra + comment)
            .ok_or(UpdateError::UnsafeArchive)?;
        if cursor > central_end {
            return unsafe_archive();
        }
    }
    if cursor != central_end {
        return unsafe_archive();
    }
    r.seek(SeekFrom::Start(0))
        .map_err(|_| UpdateError::UnsafeArchive)?;
    Ok(count)
}
// Local-header custom extra fields are not necessarily represented in the central
// directory. zip's header-consistency check compares identity/data fields, not every
// arbitrary extra field. Inspect the raw local header too: some independent manual
// extractors interpret legacy Unix link metadata that this reader otherwise ignores.
fn validate_local_metadata<R: Read + Seek>(
    r: &mut R,
    offset: u64,
    expected_name: &str,
) -> Result<(), UpdateError> {
    r.seek(SeekFrom::Start(offset))
        .map_err(|_| UpdateError::UnsafeArchive)?;
    let mut header = [0u8; 30];
    r.read_exact(&mut header)
        .map_err(|_| UpdateError::UnsafeArchive)?;
    if header[..4] != *b"PK\x03\x04" {
        return unsafe_archive();
    }
    let name_len = rd_u16(&header, 26).ok_or(UpdateError::UnsafeArchive)? as usize;
    let extra_len = rd_u16(&header, 28).ok_or(UpdateError::UnsafeArchive)? as usize;
    // At most one supported NTFS timestamp (32), extended timestamp (13),
    // and local ZIP64 size record (16), plus three 4-byte TLV headers.
    if name_len != expected_name.len() || extra_len > 73 {
        return unsafe_archive();
    }
    let mut name = vec![0u8; name_len];
    r.read_exact(&mut name)
        .map_err(|_| UpdateError::UnsafeArchive)?;
    if name != expected_name.as_bytes() {
        return unsafe_archive();
    }
    let mut extra = vec![0u8; extra_len];
    r.read_exact(&mut extra)
        .map_err(|_| UpdateError::UnsafeArchive)?;
    let mut cursor = 0usize;
    let mut seen = HashSet::new();
    while cursor < extra.len() {
        let id = rd_u16(&extra, cursor).ok_or(UpdateError::UnsafeArchive)?;
        let size = rd_u16(&extra, cursor + 2).ok_or(UpdateError::UnsafeArchive)? as usize;
        cursor += 4;
        let end = cursor.checked_add(size).ok_or(UpdateError::UnsafeArchive)?;
        let payload = extra.get(cursor..end).ok_or(UpdateError::UnsafeArchive)?;
        if !seen.insert(id) {
            return unsafe_archive();
        }
        let safe = match id {
            // Exactly the NTFS timestamp record: no unknown attributes/reparse info.
            0x000a => {
                size == 32
                    && rd_u32(payload, 0) == Some(0)
                    && rd_u16(payload, 4) == Some(1)
                    && rd_u16(payload, 6) == Some(24)
            }
            // Timestamp bits 0..2 only; payload contains no unparsed trailing bytes.
            0x5455 => payload.first().is_some_and(|flags| {
                flags & !7 == 0 && size == 1 + 4 * flags.count_ones() as usize
            }),
            // Local ZIP64 size fields only; zip's consistency check verifies the values.
            0x0001 => matches!(size, 8 | 16),
            _ => false,
        };
        if !safe {
            return unsafe_archive();
        }
        cursor = end;
    }
    Ok(())
}
fn components(raw: &str, dir: bool) -> Result<Vec<&str>, UpdateError> {
    if !raw.is_ascii() || raw.len() > 240 || raw.starts_with('/') || raw.contains('\\') {
        return unsafe_archive();
    }
    let name = if dir {
        raw.strip_suffix('/').ok_or(UpdateError::UnsafeArchive)?
    } else {
        raw
    };
    let v: Vec<_> = name.split('/').collect();
    for p in &v {
        if p.is_empty()
            || p.len() > 120
            || matches!(*p, "." | "..")
            || p.starts_with(' ')
            || p.contains('~') // reject Windows 8.3 alias collisions
            || p.ends_with(['.', ' '])
            || p.bytes().any(|b| {
                b < 32 || b == 127 || matches!(b, b':' | b'<' | b'>' | b'"' | b'|' | b'?' | b'*')
            })
        {
            return unsafe_archive();
        }
        let stem = p
            .split('.')
            .next()
            .unwrap_or("")
            .trim_end_matches(' ')
            .to_ascii_uppercase();
        if matches!(
            stem.as_str(),
            "CON" | "PRN" | "AUX" | "NUL" | "CONIN$" | "CONOUT$" | "CLOCK$"
        ) || stem.len() == 4
            && (stem.starts_with("COM") || stem.starts_with("LPT"))
            && stem.as_bytes()[3].is_ascii_digit()
        {
            return unsafe_archive();
        }
    }
    Ok(v)
}
fn forbidden_payload(name: &str) -> bool {
    let lower = name.to_ascii_lowercase();
    let ext = lower.rsplit('.').next().unwrap_or("");
    matches!(
        ext,
        "exe"
            | "dll"
            | "lib"
            | "a"
            | "so"
            | "dylib"
            | "sys"
            | "ocx"
            | "scr"
            | "com"
            | "msi"
            | "msp"
            | "bat"
            | "cmd"
            | "ps1"
            | "psm1"
            | "vbs"
            | "vbe"
            | "js"
            | "jse"
            | "wsf"
            | "wsh"
            | "lnk"
            | "url"
            | "jar"
            | "hta"
            | "py"
            | "zip"
            | "7z"
            | "rar"
    ) || lower.contains(".so.")
}
const STABLE_DOCS: &[&str] = &[
    "LICENSE",
    "WINDOWS-NATIVE-PREVIEW.md",
    "native-components.json",
    "sbom-desktop.cdx.json",
    "BUILD-INFO.json",
    "PACKAGE-MANIFEST.json",
    "CANDIDATE-PACKAGE-MANIFEST.json",
    "relayhush-installation.txt",
];
fn known_root(name: &str, flavor: BuildFlavor) -> bool {
    if flavor == BuildFlavor::StablePortable {
        return STABLE_DOCS.contains(&name);
    }
    matches!(
        name,
        "LICENSE"
            | "README.md"
            | "relayhush-desktop.reviewed-dlls.txt"
            | "relayhush-server.reviewed-dlls.txt"
    ) || match flavor {
        BuildFlavor::TextPreview => name == "WINDOWS-TEXT-PREVIEW.md",
        BuildFlavor::NativeVoice => name == "WINDOWS-NATIVE-VOICE.md",
        BuildFlavor::StablePortable | BuildFlavor::StableInstaller => false,
    }
}
fn pe_x64(b: &[u8], file_len: u64) -> bool {
    if b.get(..2) != Some(b"MZ") {
        return false;
    }
    let Some(off) = rd_u32(b, 60).map(|v| v as usize) else {
        return false;
    };
    if !(64..=MAX_PREFIX - 256).contains(&off)
        || b.get(off..off + 4) != Some(b"PE\0\0")
        || rd_u16(b, off + 4) != Some(0x8664)
    {
        return false;
    }
    let Some(sections) = rd_u16(b, off + 6).map(|v| v as usize) else {
        return false;
    };
    let Some(optional) = rd_u16(b, off + 20).map(|v| v as usize) else {
        return false;
    };
    let Some(chars) = rd_u16(b, off + 22) else {
        return false;
    };
    if !(1..=96).contains(&sections)
        || optional < 112
        || chars & 2 == 0
        || chars & 0x2000 != 0
        || rd_u16(b, off + 24) != Some(0x20b)
    {
        return false;
    }
    let table = off + 24 + optional;
    let header_end = table + sections * 40;
    let Some(headers) = rd_u32(b, off + 24 + 60).map(|v| v as u64) else {
        return false;
    };
    if header_end > b.len() || headers < header_end as u64 || headers > file_len {
        return false;
    }
    for i in 0..sections {
        let p = table + i * 40;
        let Some(raw_size) = rd_u32(b, p + 16).map(|n| n as u64) else {
            return false;
        };
        let Some(raw_start) = rd_u32(b, p + 20).map(|n| n as u64) else {
            return false;
        };
        if raw_size != 0
            && (raw_start < headers
                || raw_start
                    .checked_add(raw_size)
                    .is_none_or(|end| end > file_len))
        {
            return false;
        }
    }
    true
}
fn binary_magic(prefix: &[u8]) -> bool {
    prefix.starts_with(b"MZ")
        || prefix.starts_with(b"\x7fELF")
        || prefix.starts_with(b"!<arch>\n")
        || prefix.starts_with(b"PK\x03\x04")
        || matches!(
            prefix.get(..4),
            Some(
                b"\xcf\xfa\xed\xfe"
                    | b"\xfe\xed\xfa\xcf"
                    | b"\xce\xfa\xed\xfe"
                    | b"\xfe\xed\xfa\xce"
            )
        )
}
pub(super) fn validate_archive<R: Read + Seek>(
    mut reader: R,
    flavor: BuildFlavor,
    cancel: &AtomicBool,
) -> Result<(), UpdateError> {
    check_cancel(cancel)?;
    if flavor == BuildFlavor::StableInstaller {
        return unsafe_archive();
    }
    let count = envelope(&mut reader)?;
    let mut z = zip::ZipArchive::new(reader).map_err(|_| UpdateError::UnsafeArchive)?;
    if z.len() != count || z.has_duplicate_names() || z.offset() != 0 {
        return unsafe_archive();
    }
    z.validate_header_consistency()
        .map_err(|_| UpdateError::UnsafeArchive)?;
    let mut seen = HashSet::new();
    let mut nodes = HashMap::<String, (String, bool)>::new();
    let mut executables = HashSet::new();
    let mut total = 0u64;
    let mut stable_roots = HashSet::new();
    let mut stable_notice_sections = HashSet::new();
    let mut local_headers = Vec::with_capacity(z.len());
    for i in 0..z.len() {
        check_cancel(cancel)?;
        let mut entry = z.by_index(i).map_err(|_| UpdateError::UnsafeArchive)?;
        let dir = entry.is_dir();
        if !matches!(entry.system(), zip::System::Dos | zip::System::Unix)
            || entry.encrypted()
            || entry.is_symlink()
            || entry.external_attributes() & 0x448 != 0
            || !matches!(
                entry.compression(),
                zip::CompressionMethod::Stored | zip::CompressionMethod::Deflated
            )
        {
            return unsafe_archive();
        }
        if let Some(mode) = entry.unix_mode() {
            let ty = mode & 0o170000;
            if ty != 0 && ty != if dir { 0o040000 } else { 0o100000 } {
                return unsafe_archive();
            }
        }
        if entry.extra_data_fields().any(|e| {
            !matches!(
                e,
                zip::extra_fields::ExtraField::Ntfs(_)
                    | zip::extra_fields::ExtraField::ExtendedTimestamp(_)
                    | zip::extra_fields::ExtraField::Zip64ExtendedInformation(_)
            )
        }) {
            return unsafe_archive();
        }
        let raw = std::str::from_utf8(entry.name_raw())
            .map_err(|_| UpdateError::UnsafeArchive)?
            .to_owned();
        if entry
            .name()
            .map_err(|_| UpdateError::UnsafeArchive)?
            .as_ref()
            != raw
        {
            return unsafe_archive();
        }
        let parts = components(&raw, dir)?;
        local_headers.push((entry.header_start(), raw.clone()));
        let canonical = parts.join("/");
        if !seen.insert(canonical.to_ascii_lowercase()) {
            return unsafe_archive();
        }
        for n in 1..=parts.len() {
            let path = parts[..n].join("/");
            let key = path.to_ascii_lowercase();
            let is_dir = n < parts.len() || dir;
            if let Some((prior, prior_dir)) = nodes.get(&key) {
                if prior != &path || *prior_dir != is_dir {
                    return unsafe_archive();
                }
            } else {
                nodes.insert(key, (path, is_dir));
            }
        }
        let exe = !dir
            && parts.len() == 1
            && matches!(parts[0], "relayhush-desktop.exe" | "relayhush-server.exe");
        if flavor == BuildFlavor::StablePortable {
            if exe && parts[0] != "relayhush-desktop.exe" {
                return unsafe_archive();
            }
            if !dir && parts.len() == 1 {
                stable_roots.insert(parts[0].to_owned());
            }
            if parts.len() > 1 {
                if parts[0] != "third-party"
                    || !["rust", "native", "rust-toolchain"].contains(&parts[1])
                {
                    return unsafe_archive();
                }
                if !dir {
                    if parts.len() < 3 {
                        return unsafe_archive();
                    }
                    stable_notice_sections.insert(parts[1].to_owned());
                }
            }
        }
        if dir {
            if parts[0] != "third-party" || entry.size() != 0 {
                return unsafe_archive();
            }
        } else if !exe
            && (parts.len() == 1 && !known_root(parts[0], flavor)
                || parts.len() > 1 && parts[0] != "third-party"
                || forbidden_payload(parts.last().unwrap_or(&"")))
        {
            return unsafe_archive();
        }
        let size = entry.size();
        let compressed = entry.compressed_size();
        total = total.checked_add(size).ok_or(UpdateError::UnsafeArchive)?;
        if size > MAX_ENTRY
            || total > MAX_EXPANDED
            || size > 1_048_576u64.saturating_add(compressed.saturating_mul(200))
        {
            return unsafe_archive();
        }
        let mut prefix = Vec::new();
        let mut actual = 0u64;
        let mut buf = [0u8; 64 * 1024];
        let marker = flavor == BuildFlavor::StablePortable
            && !dir
            && parts.as_slice() == ["relayhush-installation.txt"];
        let capture = if exe {
            MAX_PREFIX
        } else if marker {
            64
        } else {
            16
        };
        loop {
            check_cancel(cancel)?;
            let n = entry
                .read(&mut buf)
                .map_err(|_| UpdateError::UnsafeArchive)?;
            if n == 0 {
                break;
            }
            actual = actual
                .checked_add(n as u64)
                .ok_or(UpdateError::UnsafeArchive)?;
            if actual > size {
                return unsafe_archive();
            }
            let keep = (capture - prefix.len()).min(n);
            prefix.extend_from_slice(&buf[..keep]);
        }
        if marker
            && (actual != prefix.len() as u64
                || BuildFlavor::from_installation_marker(&prefix) != Some(flavor))
        {
            return unsafe_archive();
        }
        if actual != size {
            return unsafe_archive();
        }
        if exe {
            if !pe_x64(&prefix, size) {
                return unsafe_archive();
            }
            executables.insert(canonical);
        } else if binary_magic(&prefix) {
            return unsafe_archive();
        }
    }
    if flavor == BuildFlavor::StablePortable {
        if executables.len() != 1
            || !STABLE_DOCS.iter().all(|v| stable_roots.contains(*v))
            || stable_notice_sections.len() != 3
        {
            return unsafe_archive();
        }
    } else if executables.len() != 2 {
        return unsafe_archive();
    }
    let mut r = z.into_inner();
    for (offset, name) in local_headers {
        check_cancel(cancel)?;
        validate_local_metadata(&mut r, offset, &name)?;
    }
    Ok(())
}

#[cfg(test)]
mod preflight_tests {
    use super::*;
    use std::io::{Cursor, Write};
    fn one_file_zip() -> Vec<u8> {
        let mut writer = zip::ZipWriter::new(Cursor::new(Vec::new()));
        writer
            .start_file("LICENSE", zip::write::SimpleFileOptions::default())
            .unwrap();
        writer.write_all(b"MIT").unwrap();
        writer.finish().unwrap().into_inner()
    }
    #[test]
    fn classic_count_must_match_raw_central_header_spans_before_parser_allocation() {
        let mut z = one_file_zip();
        let end = z.windows(4).rposition(|v| v == b"PK\x05\x06").unwrap();
        z[end + 8..end + 10].copy_from_slice(&2u16.to_le_bytes());
        z[end + 10..end + 12].copy_from_slice(&2u16.to_le_bytes());
        assert_eq!(
            envelope(&mut Cursor::new(z)),
            Err(UpdateError::UnsafeArchive)
        );
    }
    #[test]
    fn classic_envelope_cannot_hide_zip64_locator_and_large_declared_count() {
        let mut z = one_file_zip();
        let end = z.windows(4).rposition(|v| v == b"PK\x05\x06").unwrap();
        let original_size = rd_u32(&z, end + 12).unwrap();
        let original_start = rd_u32(&z, end + 16).unwrap();
        // ZIP64 EOCD + locator claim far more entries than the classic EOCD.
        // Inflated classic directory-size field still ends exactly at classic EOCD,
        // so checking only classic count/end arithmetic does not reject the layout.
        let mut zip64 = b"PK\x06\x06".to_vec();
        zip64.extend_from_slice(&44u64.to_le_bytes());
        zip64.extend_from_slice(&45u16.to_le_bytes());
        zip64.extend_from_slice(&45u16.to_le_bytes());
        zip64.extend_from_slice(&0u32.to_le_bytes());
        zip64.extend_from_slice(&0u32.to_le_bytes());
        zip64.extend_from_slice(&100_000u64.to_le_bytes());
        zip64.extend_from_slice(&100_000u64.to_le_bytes());
        zip64.extend_from_slice(&u64::from(original_size).to_le_bytes());
        zip64.extend_from_slice(&u64::from(original_start).to_le_bytes());
        zip64.extend_from_slice(b"PK\x06\x07");
        zip64.extend_from_slice(&0u32.to_le_bytes());
        zip64.extend_from_slice(&(end as u64).to_le_bytes());
        zip64.extend_from_slice(&1u32.to_le_bytes());
        let added = zip64.len();
        z.splice(end..end, zip64);
        let new_end = end + added;
        z[new_end + 12..new_end + 16]
            .copy_from_slice(&(original_size + added as u32).to_le_bytes());
        assert_eq!(
            envelope(&mut Cursor::new(z)),
            Err(UpdateError::UnsafeArchive)
        );
    }
}
