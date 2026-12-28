//! Windows x64 only. All untrusted response data stays in bounded private storage.
use super::{ProvenanceProgress, PublisherVerified, policy::*};
use crate::{
    Offer, UpdateError, agent, check_cancel, digest_hex, fetch, ordinary_directory_path,
    read_small, redirected_file, safe_https, validate_archive, verify_checksums,
};
use sha2::{Digest, Sha256};
use std::os::windows::{
    ffi::{OsStrExt, OsStringExt},
    fs::OpenOptionsExt,
    io::AsRawHandle,
};
use std::{
    ffi::{OsStr, OsString, c_void},
    mem::{size_of, zeroed},
    ptr::{null, null_mut},
};
use std::{
    fs::{self, File, OpenOptions},
    io::{Read, Seek, SeekFrom, Write},
    path::{Path, PathBuf},
    sync::atomic::AtomicBool,
    time::{Duration, Instant},
};
use url::Url;
use windows_sys::Win32::{
    Foundation::*,
    Storage::FileSystem::{BY_HANDLE_FILE_INFORMATION, GetFileInformationByHandle},
    System::{JobObjects::*, SystemInformation::GetSystemWindowsDirectoryW, Threading::*},
};
const HELPER_URL: &str =
    "https://github.com/cli/cli/releases/download/v2.108.0/gh_2.108.0_windows_amd64.zip";
const API: &str = "https://api.github.com/repos/paintdrip/relayhush";
const JOB_TIMEOUT: Duration = Duration::from_secs(90);
const TOTAL_TIMEOUT: Duration = Duration::from_secs(600);

fn io_err<T>(r: std::io::Result<T>) -> Result<T, UpdateError> {
    r.map_err(|_| UpdateError::Io)
}
fn bounded(cancel: &AtomicBool, deadline: Instant) -> Result<(), UpdateError> {
    check_cancel(cancel)?;
    if Instant::now() >= deadline {
        return fail();
    }
    Ok(())
}
fn identity(file: &File) -> Result<(u32, u32, u32), UpdateError> {
    let mut info = BY_HANDLE_FILE_INFORMATION::default();
    // SAFETY: the File owns a live handle; info is a correctly sized writable structure.
    if unsafe { GetFileInformationByHandle(file.as_raw_handle(), &mut info) } == 0
        || info.nNumberOfLinks != 1
        || info.dwFileAttributes & 0x410 != 0
    {
        return fail();
    }
    Ok((
        info.dwVolumeSerialNumber,
        info.nFileIndexHigh,
        info.nFileIndexLow,
    ))
}
fn held_read(path: &Path) -> Result<File, UpdateError> {
    if !path.parent().is_some_and(ordinary_directory_path) {
        return fail();
    }
    let f = io_err(
        OpenOptions::new()
            .read(true)
            .share_mode(1)
            .custom_flags(0x0020_0000)
            .open(path),
    )?;
    let m = io_err(f.metadata())?;
    if !m.is_file() || redirected_file(&m) {
        return fail();
    }
    identity(&f)?;
    Ok(f)
}
fn held_hash(
    file: &mut File,
    size: u64,
    digest: &str,
    cancel: &AtomicBool,
    deadline: Instant,
    mut output: Option<&mut File>,
) -> Result<(), UpdateError> {
    if io_err(file.metadata())?.len() != size {
        return Err(UpdateError::Integrity);
    }
    io_err(file.seek(SeekFrom::Start(0)))?;
    let mut h = Sha256::new();
    let mut total = 0u64;
    let mut buf = [0u8; 65536];
    loop {
        bounded(cancel, deadline)?;
        let n = io_err(file.read(&mut buf))?;
        if n == 0 {
            break;
        }
        total += n as u64;
        if total > size {
            return Err(UpdateError::Integrity);
        }
        h.update(&buf[..n]);
        if let Some(out) = output.as_deref_mut() {
            io_err(out.write_all(&buf[..n]))?;
        }
    }
    if total != size || format!("{:x}", h.finalize()) != digest {
        return Err(UpdateError::Integrity);
    }
    io_err(file.seek(SeekFrom::Start(0)))?;
    Ok(())
}
fn write_new(path: &Path, bytes: &[u8]) -> Result<(), UpdateError> {
    let mut f = io_err(OpenOptions::new().create_new(true).write(true).open(path))?;
    io_err(f.write_all(bytes))?;
    io_err(f.sync_all())
}
fn api_get(
    a: &ureq::Agent,
    url: &Url,
    cancel: &AtomicBool,
    deadline: Instant,
    blob: bool,
) -> Result<Vec<u8>, UpdateError> {
    bounded(cancel, deadline)?;
    if !safe_https(url) {
        return fail();
    }
    if blob {
        if url.host_str() != Some("tmaproduction.blob.core.windows.net")
            || !url.path().ends_with(".json.sn")
        {
            return fail();
        }
    } else if url.host_str() != Some("api.github.com") {
        return fail();
    }
    let mut req = a
        .get(url.as_str())
        .header("User-Agent", "Relayhush-portable-provenance")
        .header("Accept-Encoding", "identity")
        .header(
            "Accept",
            if blob {
                "application/octet-stream"
            } else {
                "application/vnd.github+json"
            },
        );
    if !blob {
        req = req.header("X-GitHub-Api-Version", "2026-03-10");
    }
    let res = req.call().map_err(|_| UpdateError::Network)?;
    bounded(cancel, deadline)?;
    if res.status().as_u16() != 200 {
        return fail();
    }
    let h = res.headers();
    if h.get("content-encoding")
        .is_some_and(|v| v.to_str().ok() != Some("identity"))
    {
        return fail();
    }
    let mime = h
        .get("content-type")
        .and_then(|v| v.to_str().ok())
        .and_then(|v| v.split(';').next())
        .unwrap_or("")
        .trim();
    if blob && mime != "application/x-snappy"
        || !blob && !matches!(mime, "application/json" | "application/vnd.github+json")
    {
        return fail();
    }
    if h.get("link").is_some() {
        return fail();
    } // no extra unreviewed pages
    let data = read_small(res, BOUND as u64, cancel)?;
    bounded(cancel, deadline)?;
    Ok(data)
}
fn get_commit(
    a: &ureq::Agent,
    offer: &Offer,
    cancel: &AtomicBool,
    deadline: Instant,
) -> Result<String, UpdateError> {
    let tag = format!("v{}", offer.version());
    let url = Url::parse(&format!("{API}/git/ref/tags/{tag}"))
        .map_err(|_| UpdateError::PublisherVerification)?;
    tag_commit(
        &strict_json(&api_get(a, &url, cancel, deadline, false)?)?,
        &tag,
    )
}
fn bundles(
    a: &ureq::Agent,
    digest: &str,
    dest: &Path,
    cancel: &AtomicBool,
    deadline: Instant,
) -> Result<(), UpdateError> {
    if !crate::valid_digest(digest) {
        return fail();
    }
    let url = Url::parse(&format!(
        "{API}/attestations/sha256:{digest}?per_page=100&predicate_type=provenance"
    ))
    .map_err(|_| UpdateError::PublisherVerification)?;
    let urls = bundle_urls(&strict_json(&api_get(a, &url, cancel, deadline, false)?)?)?;
    let mut bytes = Vec::new();
    for raw in urls {
        bounded(cancel, deadline)?;
        let url = Url::parse(&raw).map_err(|_| UpdateError::PublisherVerification)?;
        let value = decode_bundle(&api_get(a, &url, cancel, deadline, true)?)?;
        let line = serde_json::to_vec(&value).map_err(|_| UpdateError::PublisherVerification)?;
        if bytes.len().saturating_add(line.len()).saturating_add(1) > OUTPUT_BOUND {
            return fail();
        }
        bytes.extend_from_slice(&line);
        bytes.push(b'\n');
    }
    write_new(dest, &bytes)
}
fn helper(
    a: &ureq::Agent,
    root: &Path,
    cancel: &AtomicBool,
    deadline: Instant,
    progress: &mut dyn FnMut(ProvenanceProgress),
) -> Result<PathBuf, UpdateError> {
    let url = Url::parse(HELPER_URL).map_err(|_| UpdateError::PublisherVerification)?;
    let mut response = fetch(a, &url, true, cancel)?;
    let mut raw = Vec::new();
    let mut rd = response
        .body_mut()
        .with_config()
        .limit(HELPER_SIZE + 1)
        .reader();
    let mut buf = [0u8; 65536];
    progress(ProvenanceProgress::DownloadingHelper {
        received: 0,
        total: HELPER_SIZE,
    });
    loop {
        bounded(cancel, deadline)?;
        let n = rd.read(&mut buf).map_err(|_| UpdateError::Network)?;
        if n == 0 {
            break;
        }
        if raw.len() as u64 + n as u64 > HELPER_SIZE {
            return fail();
        }
        raw.extend_from_slice(&buf[..n]);
        progress(ProvenanceProgress::DownloadingHelper {
            received: raw.len() as u64,
            total: HELPER_SIZE,
        });
    }
    // These immutable exact bytes were independently cryptographically verified
    // by trusted hosted runner GH before the v2.108.0 helper was executed. No circular self-verification.
    if raw.len() as u64 != HELPER_SIZE || digest_hex(&raw) != HELPER_ARCHIVE_SHA {
        return fail();
    }
    let mut zip = zip::ZipArchive::new(std::io::Cursor::new(raw))
        .map_err(|_| UpdateError::PublisherVerification)?;
    if zip.len() != 2 || zip.has_duplicate_names() || zip.offset() != 0 {
        return fail();
    }
    zip.validate_header_consistency()
        .map_err(|_| UpdateError::PublisherVerification)?;
    for (name, size, digest, out_name) in [
        ("bin/gh.exe", HELPER_EXE_SIZE, HELPER_EXE_SHA, "gh.exe"),
        (
            "LICENSE",
            HELPER_LICENSE_SIZE,
            HELPER_LICENSE_SHA,
            "LICENSE",
        ),
    ] {
        let entry = zip
            .by_name(name)
            .map_err(|_| UpdateError::PublisherVerification)?;
        if entry.is_dir()
            || entry.is_symlink()
            || entry.encrypted()
            || entry.external_attributes() & 0x400 != 0
            || entry
                .unix_mode()
                .is_some_and(|m| !matches!(m & 0o170000, 0 | 0o100000))
            || entry.size() != size
        {
            return fail();
        }
        let mut data = Vec::new();
        let mut read = entry.take(size + 1);
        loop {
            bounded(cancel, deadline)?;
            let n = read
                .read(&mut buf)
                .map_err(|_| UpdateError::PublisherVerification)?;
            if n == 0 {
                break;
            }
            data.extend_from_slice(&buf[..n]);
            if data.len() as u64 > size {
                return fail();
            }
        }
        if data.len() as u64 != size || digest_hex(&data) != digest {
            return fail();
        }
        write_new(&root.join(out_name), &data)?;
    }
    Ok(root.join("gh.exe"))
}

// Even cancellation or unwind closes the only job handle; the suspended process
// cannot execute before job assignment. Explicit inherited handle list excludes
// caller archive handles/credentials and unrelated process resources.
struct Handle(HANDLE);
impl Drop for Handle {
    fn drop(&mut self) {
        unsafe {
            CloseHandle(self.0);
        }
    }
}
struct Job(Handle);
impl Drop for Job {
    fn drop(&mut self) {
        unsafe {
            TerminateJobObject(self.0.0, 1);
        }
    }
}
struct Process(Handle);
impl Drop for Process {
    fn drop(&mut self) {
        unsafe {
            TerminateProcess(self.0.0, 1);
            WaitForSingleObject(self.0.0, 5000);
        }
    }
}
struct Attrs {
    ptr: LPPROC_THREAD_ATTRIBUTE_LIST,
    _storage: Vec<usize>,
}
impl Drop for Attrs {
    fn drop(&mut self) {
        unsafe {
            DeleteProcThreadAttributeList(self.ptr);
        }
    }
}
fn wide(s: &OsStr) -> Vec<u16> {
    s.encode_wide().chain([0]).collect()
}
fn quoted(s: &OsStr) -> Result<Vec<u16>, UpdateError> {
    let mut out = vec![b'"' as u16];
    let mut backslashes = 0;
    for c in s.encode_wide() {
        if c == 0 {
            return fail();
        }
        if c == b'\\' as u16 {
            backslashes += 1;
            continue;
        }
        if c == b'"' as u16 {
            out.extend(std::iter::repeat_n(b'\\' as u16, backslashes * 2 + 1));
        } else {
            out.extend(std::iter::repeat_n(b'\\' as u16, backslashes));
        }
        backslashes = 0;
        out.push(c);
    }
    out.extend(std::iter::repeat_n(b'\\' as u16, backslashes * 2));
    out.push(b'"' as u16);
    Ok(out)
}
fn env_block(root: &Path) -> Result<Vec<u16>, UpdateError> {
    let mut b = [0u16; 32768];
    let n = unsafe { GetSystemWindowsDirectoryW(b.as_mut_ptr(), b.len() as u32) } as usize;
    if n == 0 || n >= b.len() {
        return fail();
    }
    let system = PathBuf::from(OsString::from_wide(&b[..n]));
    let mut vars = vec![
        ("SystemRoot", system.as_os_str().to_owned()),
        ("WINDIR", system.as_os_str().to_owned()),
        ("PATH", system.join("System32").into_os_string()),
        ("GH_HOST", "github.com".into()),
        ("GH_PROMPT_DISABLED", "1".into()),
        ("GH_NO_UPDATE_NOTIFIER", "1".into()),
        ("GH_NO_EXTENSION_UPDATE_NOTIFIER", "1".into()),
    ];
    for (var, dir) in [
        ("GH_CONFIG_DIR", "config"),
        ("HOME", "home"),
        ("USERPROFILE", "home"),
        ("APPDATA", "appdata"),
        ("LOCALAPPDATA", "localappdata"),
        ("XDG_CACHE_HOME", "cache"),
        ("TUF_ROOT", "tuf"),
        ("TEMP", "temp"),
        ("TMP", "temp"),
    ] {
        vars.push((var, root.join(dir).into_os_string()));
    }
    vars.sort_by_key(|(k, _)| k.to_ascii_uppercase());
    let mut out = Vec::new();
    for (k, v) in vars {
        out.extend(k.encode_utf16());
        out.push(b'=' as u16);
        out.extend(wide(&v));
    }
    out.push(0);
    Ok(out)
}
fn run(
    exe: &Path,
    root: &Path,
    args: &[&OsStr],
    label: &str,
    cancel: &AtomicBool,
    deadline: Instant,
) -> Result<Vec<u8>, UpdateError> {
    bounded(cancel, deadline)?;
    let input = root.join(format!("{label}.stdin"));
    write_new(&input, &[])?;
    let stdin = io_err(File::open(&input))?;
    let output = root.join(format!("{label}.stdout"));
    let error = root.join(format!("{label}.stderr"));
    let stdout = io_err(
        OpenOptions::new()
            .create_new(true)
            .write(true)
            .open(&output),
    )?;
    let stderr = io_err(OpenOptions::new().create_new(true).write(true).open(&error))?;
    let handles = [
        stdin.as_raw_handle(),
        stdout.as_raw_handle(),
        stderr.as_raw_handle(),
    ];
    let job;
    // SAFETY: all handles are owned and remain live through process creation;
    // attribute buffer is pointer-aligned, sized by Windows and freed by Attrs.
    unsafe {
        let j = CreateJobObjectW(null(), null());
        if j.is_null() {
            return fail();
        }
        job = Job(Handle(j));
        let mut limits: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = zeroed();
        limits.BasicLimitInformation.LimitFlags =
            JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_ACTIVE_PROCESS;
        limits.BasicLimitInformation.ActiveProcessLimit = 1;
        if SetInformationJobObject(
            j,
            JobObjectExtendedLimitInformation,
            (&limits as *const JOBOBJECT_EXTENDED_LIMIT_INFORMATION).cast(),
            size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32,
        ) == 0
        {
            return fail();
        }
    }
    let mut size = 0usize;
    unsafe {
        InitializeProcThreadAttributeList(null_mut(), 1, 0, &mut size);
    }
    if size == 0 || size > 65536 {
        return fail();
    }
    let mut store = vec![0usize; size.div_ceil(size_of::<usize>())];
    let ptr = store.as_mut_ptr().cast::<c_void>();
    let mut pi = PROCESS_INFORMATION::default();
    let mut command = quoted(exe.as_os_str())?;
    for a in args {
        command.push(b' ' as u16);
        command.extend(quoted(a)?);
    }
    command.push(0);
    let image = wide(exe.as_os_str());
    let cwd = wide(root.as_os_str());
    let env = env_block(root)?;
    let process;
    unsafe {
        if InitializeProcThreadAttributeList(ptr, 1, 0, &mut size) == 0 {
            return fail();
        }
        let _attrs = Attrs {
            ptr,
            _storage: store,
        };
        for h in handles {
            if SetHandleInformation(h, HANDLE_FLAG_INHERIT, HANDLE_FLAG_INHERIT) == 0 {
                return fail();
            }
        }
        if UpdateProcThreadAttribute(
            ptr,
            0,
            PROC_THREAD_ATTRIBUTE_HANDLE_LIST as usize,
            handles.as_ptr().cast(),
            size_of::<[HANDLE; 3]>(),
            null_mut(),
            null(),
        ) == 0
        {
            return fail();
        }
        let mut si = STARTUPINFOEXW::default();
        si.StartupInfo.cb = size_of::<STARTUPINFOEXW>() as u32;
        si.StartupInfo.dwFlags = STARTF_USESTDHANDLES;
        si.StartupInfo.hStdInput = handles[0];
        si.StartupInfo.hStdOutput = handles[1];
        si.StartupInfo.hStdError = handles[2];
        si.lpAttributeList = ptr;
        let created = CreateProcessW(
            image.as_ptr(),
            command.as_mut_ptr(),
            null(),
            null(),
            1,
            CREATE_SUSPENDED
                | CREATE_NO_WINDOW
                | CREATE_UNICODE_ENVIRONMENT
                | EXTENDED_STARTUPINFO_PRESENT,
            env.as_ptr().cast(),
            cwd.as_ptr(),
            &si.StartupInfo,
            &mut pi,
        );
        for h in handles {
            SetHandleInformation(h, HANDLE_FLAG_INHERIT, 0);
        }
        if created == 0 {
            return fail();
        }
        process = Process(Handle(pi.hProcess));
        let thread = Handle(pi.hThread);
        if AssignProcessToJobObject(job.0.0, process.0.0) == 0 || ResumeThread(thread.0) == u32::MAX
        {
            return fail();
        }
    }
    let end = deadline.min(Instant::now() + JOB_TIMEOUT);
    let mut exit = 0u32;
    loop {
        bounded(cancel, end)?;
        if io_err(stdout.metadata())?.len() > OUTPUT_BOUND as u64
            || io_err(stderr.metadata())?.len() > OUTPUT_BOUND as u64
        {
            return fail();
        }
        let wait = unsafe { WaitForSingleObject(process.0.0, 100) };
        match wait {
            WAIT_TIMEOUT => {}
            WAIT_OBJECT_0 => {
                if unsafe { GetExitCodeProcess(process.0.0, &mut exit) } == 0 {
                    return fail();
                }
                break;
            }
            _ => return fail(),
        }
    }
    drop(process);
    drop(job);
    drop(stdout);
    drop(stderr);
    bounded(cancel, deadline)?;
    if exit != 0 {
        return fail();
    }
    let mut bytes = Vec::new();
    io_err(
        io_err(File::open(output))?
            .take(OUTPUT_BOUND as u64 + 1)
            .read_to_end(&mut bytes),
    )?;
    if bytes.len() > OUTPUT_BOUND {
        return fail();
    }
    Ok(bytes)
}
struct Subject<'a> {
    asset: &'a Path,
    bundle: &'a Path,
    digest: &'a str,
    name: &'a str,
    size: u64,
    label: &'a str,
}
fn run_verify(
    exe: &Path,
    root: &Path,
    trust: &Path,
    commit: &str,
    subject: Subject<'_>,
    cancel: &AtomicBool,
    deadline: Instant,
) -> Result<(), UpdateError> {
    let Subject {
        asset,
        bundle,
        digest,
        name,
        size,
        label,
    } = subject;
    // Bind the exact actual file to the expected subject BEFORE launching CLI.
    // A DSSE statement can authenticate several artifacts; a name/digest match
    // somewhere in that statement is not proof that CLI read the expected file.
    let mut input = held_read(asset)?;
    let observed_name = asset
        .file_name()
        .and_then(|n| n.to_str())
        .ok_or(UpdateError::PublisherVerification)?;
    let expected = ExpectedSubject {
        name,
        sha256: digest,
        size,
    };
    if io_err(input.metadata())?.len() != size {
        return fail();
    }
    let bound = bind_subject(&mut input, observed_name, &expected, cancel, deadline)?;
    io_err(input.seek(SeekFrom::Start(0)))?;
    let input_id = identity(&input)?;
    let flags = [
        OsStr::new("attestation"),
        OsStr::new("verify"),
        asset.as_os_str(),
        OsStr::new("--bundle"),
        bundle.as_os_str(),
        OsStr::new("--custom-trusted-root"),
        trust.as_os_str(),
        OsStr::new("--hostname"),
        OsStr::new("github.com"),
        OsStr::new("--repo"),
        OsStr::new("paintdrip/relayhush"),
        OsStr::new("--cert-identity"),
        OsStr::new(IDENTITY),
        OsStr::new("--source-ref"),
        OsStr::new(REF),
        OsStr::new("--source-digest"),
        OsStr::new(commit),
        OsStr::new("--signer-digest"),
        OsStr::new(commit),
        OsStr::new("--cert-oidc-issuer"),
        OsStr::new(ISSUER),
        OsStr::new("--predicate-type"),
        OsStr::new(PREDICATE),
        OsStr::new("--deny-self-hosted-runners"),
        OsStr::new("--format"),
        OsStr::new("json"),
    ];
    let output = run(exe, root, &flags, label, cancel, deadline)?;
    // Keep the no-write/no-delete input handle alive during CLI and revalidate
    // exact pathname identity and actual held bytes afterward.
    let again = held_read(asset)?;
    if identity(&again)? != input_id || io_err(input.metadata())?.len() != size {
        return fail();
    }
    io_err(input.seek(SeekFrom::Start(0)))?;
    bind_subject(&mut input, observed_name, &expected, cancel, deadline)?;
    policy_output(&output, &bound)
}
// Historical diagnostic-only phase markers: no raw response, credentials,
// temporary paths, or verifier stdout. Production binary is unchanged.
#[cfg(test)]
fn diagnostic_phase(offer: &Offer, label: &str) {
    if offer.flavor() == crate::BuildFlavor::TextPreview
        && offer.sha256() == "fb617e08309e994b107e3022e3a7a6e01c77e6d18cc9e44e04ab169285b94a5f"
    {
        println!("PORTABLE_PUBLISHER_DIAGNOSTIC_PHASE_{label}");
    }
}
pub(super) fn verify_download(
    offer: &Offer,
    download: &crate::VerifiedDownload,
    cancel: &AtomicBool,
    progress: &mut dyn FnMut(ProvenanceProgress),
) -> Result<PublisherVerified, UpdateError> {
    if offer.flavor() != crate::BuildFlavor::TextPreview || download.version() != offer.version() {
        return fail();
    }
    let path = download.archive_path();
    let file = held_read(path)?;
    verify(offer, file, path, cancel, progress)
}
fn verify(
    offer: &Offer,
    file: File,
    path: &Path,
    cancel: &AtomicBool,
    progress: &mut dyn FnMut(ProvenanceProgress),
) -> Result<PublisherVerified, UpdateError> {
    let deadline = Instant::now() + TOTAL_TIMEOUT;
    let mut held = held_read(path)?;
    if identity(&file)? != identity(&held)? {
        return fail();
    }
    drop(file);
    let temp = tempfile::Builder::new()
        .prefix("relayhush-publisher-")
        .tempdir()
        .map_err(|_| UpdateError::Io)?;
    let root = temp.path();
    if !ordinary_directory_path(root) {
        return fail();
    }
    let root_guard = io_err(
        OpenOptions::new()
            .read(true)
            .share_mode(1 | 2)
            .custom_flags(0x0020_0000 | 0x0200_0000)
            .open(root),
    )?;
    for d in [
        "config",
        "home",
        "appdata",
        "localappdata",
        "cache",
        "tuf",
        "temp",
    ] {
        io_err(fs::create_dir(root.join(d)))?;
    }
    let private_zip = root.join(offer.asset_name());
    let mut out = io_err(
        OpenOptions::new()
            .create_new(true)
            .write(true)
            .open(&private_zip),
    )?;
    held_hash(
        &mut held,
        offer.size_bytes(),
        offer.sha256(),
        cancel,
        deadline,
        Some(&mut out),
    )?;
    io_err(out.sync_all())?;
    drop(out);
    validate_archive(&mut held, offer.flavor(), cancel)?;
    io_err(held.seek(SeekFrom::Start(0)))?;
    let mut copy = held_read(&private_zip)?;
    held_hash(
        &mut copy,
        offer.size_bytes(),
        offer.sha256(),
        cancel,
        deadline,
        None,
    )?;
    #[cfg(test)]
    diagnostic_phase(offer, "HELD_ZIP_OK");
    let a = agent();
    let manifest = read_small(
        fetch(&a, &offer.checksums.url, true, cancel)?,
        crate::MAX_CHECKSUM,
        cancel,
    )?;
    verify_checksums(offer, &manifest)?;
    let manifest_path = root.join("SHA256SUMS.txt");
    write_new(&manifest_path, &manifest)?;
    let mut manifest_guard = held_read(&manifest_path)?;
    let commit = get_commit(&a, offer, cancel, deadline)?;
    #[cfg(test)]
    diagnostic_phase(offer, "MANIFEST_AND_TAG_OK");
    let exe = helper(&a, root, cancel, deadline, progress)?;
    let mut exe_guard = held_read(&exe)?;
    held_hash(
        &mut exe_guard,
        HELPER_EXE_SIZE,
        HELPER_EXE_SHA,
        cancel,
        deadline,
        None,
    )?;
    #[cfg(test)]
    diagnostic_phase(offer, "EXACT_HELPER_BYTES_OK");
    progress(ProvenanceProgress::CheckingPublisher);
    let version = run(
        &exe,
        root,
        &[OsStr::new("--version")],
        "version",
        cancel,
        deadline,
    )?;
    if !version.starts_with(b"gh version 2.108.0 ") {
        return fail();
    }
    #[cfg(test)]
    diagnostic_phase(offer, "HELPER_VERSION_OK");
    let trust_raw = run(
        &exe,
        root,
        &[
            OsStr::new("attestation"),
            OsStr::new("trusted-root"),
            OsStr::new("--hostname"),
            OsStr::new("github.com"),
        ],
        "root",
        cancel,
        deadline,
    )?;
    let mut count = 0;
    for line in trust_raw
        .split(|v| *v == b'\n')
        .filter(|v| !v.iter().all(u8::is_ascii_whitespace))
    {
        if !strict_json(line)?.is_object() {
            return fail();
        }
        count += 1;
    }
    if count == 0 || count > 16 {
        return fail();
    }
    let trust = root.join("root.jsonl");
    write_new(&trust, &trust_raw)?;
    let _trust_guard = held_read(&trust)?;
    #[cfg(test)]
    diagnostic_phase(offer, "FRESH_TRUST_ROOT_OK");
    let zip_bundle = root.join("zip.jsonl");
    let manifest_bundle = root.join("sum.jsonl");
    bundles(&a, offer.sha256(), &zip_bundle, cancel, deadline)?;
    bundles(
        &a,
        &offer.checksums.digest,
        &manifest_bundle,
        cancel,
        deadline,
    )?;
    let _zip_bundle_guard = held_read(&zip_bundle)?;
    let _manifest_bundle_guard = held_read(&manifest_bundle)?;
    #[cfg(test)]
    diagnostic_phase(offer, "EXACT_BUNDLES_DECODED_OK");
    run_verify(
        &exe,
        root,
        &trust,
        &commit,
        Subject {
            asset: &private_zip,
            bundle: &zip_bundle,
            digest: offer.sha256(),
            name: offer.asset_name(),
            size: offer.size_bytes(),
            label: "verify_zip",
        },
        cancel,
        deadline,
    )?;
    #[cfg(test)]
    diagnostic_phase(offer, "ZIP_SIGNATURE_OK");
    run_verify(
        &exe,
        root,
        &trust,
        &commit,
        Subject {
            asset: &manifest_path,
            bundle: &manifest_bundle,
            digest: &offer.checksums.digest,
            name: "SHA256SUMS.txt",
            size: offer.checksums.size,
            label: "verify_sum",
        },
        cancel,
        deadline,
    )?;
    #[cfg(test)]
    diagnostic_phase(offer, "CHECKSUM_SIGNATURE_OK");
    // Historical read-only diagnostic only: same actual pinned executable and
    // held real bundles must reject a wrong commit and wrong signed bytes.
    // These controls are excluded from production builds; no policy bypass.
    #[cfg(test)]
    if offer.flavor() == crate::BuildFlavor::TextPreview
        && offer.sha256() == "fb617e08309e994b107e3022e3a7a6e01c77e6d18cc9e44e04ab169285b94a5f"
    {
        let wrong_commit = "0".repeat(40);
        assert_eq!(
            run_verify(
                &exe,
                root,
                &trust,
                &wrong_commit,
                Subject {
                    asset: &private_zip,
                    bundle: &zip_bundle,
                    digest: offer.sha256(),
                    name: offer.asset_name(),
                    size: offer.size_bytes(),
                    label: "negative_wrong_commit",
                },
                cancel,
                deadline
            ),
            Err(UpdateError::PublisherVerification)
        );
        assert_eq!(
            run_verify(
                &exe,
                root,
                &trust,
                &commit,
                Subject {
                    asset: &manifest_path,
                    bundle: &zip_bundle,
                    digest: offer.sha256(),
                    name: offer.asset_name(),
                    size: offer.size_bytes(),
                    label: "negative_wrong_subject",
                },
                cancel,
                deadline
            ),
            Err(UpdateError::PublisherVerification)
        );
        assert!(
            !root.join("negative_wrong_subject.stdout").exists(),
            "mismatched input must fail before CLI launch"
        );
        run_verify(
            &exe,
            root,
            &trust,
            &commit,
            Subject {
                asset: &private_zip,
                bundle: &zip_bundle,
                digest: offer.sha256(),
                name: offer.asset_name(),
                size: offer.size_bytes(),
                label: "positive_recheck",
            },
            cancel,
            deadline,
        )?;
        println!("PORTABLE_PUBLISHER_NEGATIVE_COMMIT_SUBJECT_AND_POSITIVE_RECHECK_PASS");
    }
    held_hash(
        &mut manifest_guard,
        offer.checksums.size,
        &offer.checksums.digest,
        cancel,
        deadline,
        None,
    )?;
    held_hash(
        &mut exe_guard,
        HELPER_EXE_SIZE,
        HELPER_EXE_SHA,
        cancel,
        deadline,
        None,
    )?;
    held_hash(
        &mut copy,
        offer.size_bytes(),
        offer.sha256(),
        cancel,
        deadline,
        None,
    )?;
    let now = held_read(path)?;
    if identity(&now)? != identity(&held)? || get_commit(&a, offer, cancel, deadline)? != commit {
        return fail();
    }
    held_hash(
        &mut held,
        offer.size_bytes(),
        offer.sha256(),
        cancel,
        deadline,
        None,
    )?;
    validate_archive(&mut held, offer.flavor(), cancel)?;
    io_err(held.seek(SeekFrom::Start(0)))?;
    bounded(cancel, deadline)?;
    drop(_manifest_bundle_guard);
    drop(_zip_bundle_guard);
    drop(_trust_guard);
    drop(exe_guard);
    drop(manifest_guard);
    drop(copy);
    drop(root_guard);
    temp.close().map_err(|_| UpdateError::Io)?;
    #[cfg(test)]
    diagnostic_phase(offer, "REHASH_TAG_RECHECK_CLEANUP_OK");
    Ok(PublisherVerified {
        version: offer.version().into(),
        digest: offer.sha256().into(),
        commit,
        _file: held,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{sync::atomic::Ordering, thread};

    #[test]
    #[ignore = "spawned only by the owned-process fixture"]
    fn owned_child_fixture() {
        assert_eq!(std::env::var("GH_HOST").as_deref(), Ok("github.com"));
        for key in [
            "GH_TOKEN",
            "GITHUB_TOKEN",
            "GH_ENTERPRISE_TOKEN",
            "GITHUB_ENTERPRISE_TOKEN",
        ] {
            assert!(std::env::var_os(key).is_none());
        }
        println!("OWNED_CHILD_FIXTURE_OK");
    }

    #[test]
    #[ignore = "spawned only by the owned-process cancellation fixture"]
    fn sleeping_child_fixture() {
        thread::sleep(Duration::from_secs(30));
    }

    #[test]
    fn owned_windows_process_is_tokenless_and_cancellable() {
        let t = tempfile::tempdir().unwrap();
        let root = t.path();
        for d in [
            "config",
            "home",
            "appdata",
            "localappdata",
            "cache",
            "tuf",
            "temp",
        ] {
            fs::create_dir(root.join(d)).unwrap();
        }
        let exe = std::env::current_exe().unwrap();
        let cancel = AtomicBool::new(false);
        let output = run(
            &exe,
            root,
            &[
                OsStr::new("--ignored"),
                OsStr::new("--exact"),
                OsStr::new("provenance::windows::tests::owned_child_fixture"),
                OsStr::new("--nocapture"),
            ],
            "owned",
            &cancel,
            Instant::now() + Duration::from_secs(20),
        )
        .unwrap();
        assert!(
            output
                .windows(b"OWNED_CHILD_FIXTURE_OK".len())
                .any(|x| x == b"OWNED_CHILD_FIXTURE_OK")
        );
        thread::scope(|s| {
            s.spawn(|| {
                thread::sleep(Duration::from_millis(300));
                cancel.store(true, Ordering::Release);
            });
            let start = Instant::now();
            let result = run(
                &exe,
                root,
                &[
                    OsStr::new("--ignored"),
                    OsStr::new("--exact"),
                    OsStr::new("provenance::windows::tests::sleeping_child_fixture"),
                ],
                "sleeping",
                &cancel,
                Instant::now() + Duration::from_secs(10),
            );
            assert!(matches!(result, Err(UpdateError::Cancelled)));
            assert!(start.elapsed() < Duration::from_secs(8));
        });
    }

    #[test]
    #[ignore = "explicit hosted Windows public-alpha2 cryptographic diagnostic only; no installation"]
    fn actual_pinned_alpha2_tokenless_publisher_diagnostic() {
        for (key, value) in [
            ("GITHUB_ACTIONS", "true"),
            ("RUNNER_OS", "Windows"),
            ("RUNNER_ENVIRONMENT", "github-hosted"),
            ("RELAYHUSH_PORTABLE_PUBLISHER_LAB", "1"),
        ] {
            assert_eq!(
                std::env::var(key).as_deref(),
                Ok(value),
                "hosted fixture approval required"
            );
        }
        // Actual public optional operation on fixed historical text ZIP, with
        // existing test-only wrong commit/subject controls and positive recheck.
        let name = "relayhush-0.1.0-alpha.2-windows-x64-text-preview.zip";
        let base = "https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.2";
        let zip_sha = "fb617e08309e994b107e3022e3a7a6e01c77e6d18cc9e44e04ab169285b94a5f";
        let offer = Offer {
            version: "0.1.0-alpha.2".into(),
            notes: String::new(),
            release_url: "https://github.com/paintdrip/relayhush/releases/tag/v0.1.0-alpha.2"
                .into(),
            asset: crate::CheckedAsset {
                name: name.into(),
                url: Url::parse(&format!("{base}/{name}")).unwrap(),
                size: 8_181_221,
                digest: zip_sha.into(),
            },
            checksums: crate::CheckedAsset {
                name: "SHA256SUMS.txt".into(),
                url: Url::parse(&format!("{base}/SHA256SUMS.txt")).unwrap(),
                size: 220,
                digest: "d21655fc39051a432b9cab4fd732b6df4bb64ef9cbae16f7ce2b2867eac01318".into(),
            },
            flavor: crate::BuildFlavor::TextPreview,
        };
        let cancel = AtomicBool::new(false);
        let mut saw_helper = false;
        let download = crate::download_publisher_verified(&offer, &cancel, &mut |p| {
            if matches!(p, crate::Progress::DownloadingPublisherHelper { .. }) {
                saw_helper = true;
            }
        })
        .unwrap();
        assert!(saw_helper && download.signature_verified());
        assert_eq!(download.publisher_digest(), Some(zip_sha));
        assert_eq!(
            download.publisher_commit(),
            Some("a27f922b5b6585abfff5f4c884fd737a2b9d8c55")
        );
        assert_eq!(download.version(), "0.1.0-alpha.2");
        let archive = download.archive_path().to_path_buf();
        let directory = download.directory().to_path_buf();
        let mut verified_file = download.publisher.as_ref().unwrap().file().unwrap();
        held_hash(
            &mut verified_file,
            offer.size_bytes(),
            zip_sha,
            &cancel,
            Instant::now() + Duration::from_secs(30),
            None,
        )
        .unwrap();
        drop(verified_file);
        assert!(
            OpenOptions::new().write(true).open(&archive).is_err(),
            "held verified archive cannot be modified"
        );
        download.discard().unwrap();
        assert!(!directory.exists());
        println!("PORTABLE_PUBLISHER_PUBLIC_ALPHA2_VERIFIED_AND_DISCARDED");
    }

    #[test]
    fn held_archive_rejects_write_and_wrong_identity() {
        let temp = tempfile::tempdir().unwrap();
        let p = temp.path().join("one.zip");
        let q = temp.path().join("other.zip");
        write_new(&p, b"same").unwrap();
        write_new(&q, b"same").unwrap();
        let f = held_read(&p).unwrap();
        let g = held_read(&q).unwrap();
        assert_ne!(identity(&f).unwrap(), identity(&g).unwrap());
        assert!(OpenOptions::new().write(true).open(&p).is_err());
        assert!(fs::remove_file(&p).is_err());
        drop(f);
        assert!(fs::remove_file(&p).is_ok());
    }
}
