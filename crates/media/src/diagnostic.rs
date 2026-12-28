//! Explicit device-free evidence isolation. Never called by normal desktop/VoiceSession connect.
use crate::MediaError;
use std::net::IpAddr;
use url::{Host, Url};

pub(crate) fn require_local_endpoint(endpoint: &str, scheme: &str) -> Result<(), MediaError> {
    let url = Url::parse(endpoint).map_err(|_| MediaError::InvalidCredentials)?;
    if url.scheme() != scheme
        || !matches!(url.host(),Some(Host::Ipv4(ip)) if ip==std::net::Ipv4Addr::LOCALHOST)
        || url.port().is_none_or(|p| p == 0)
        || !url.username().is_empty()
        || url.password().is_some()
        || url.query().is_some()
        || url.fragment().is_some()
        || url.path() != "/"
    {
        return Err(MediaError::InvalidCredentials);
    }
    Ok(())
}
/// Opaque proof bound to this process's actual isolated network identity. Caller also independently
/// verifies Docker/HNS or network namespaces before starting either desktop process.
#[derive(Debug)]
pub struct LocalIsolation {
    host_identity: u64,
    local_identity: u64,
    loopback_only: bool,
}
impl LocalIsolation {
    pub fn verify(
        host_identity: u64,
        local_identity: u64,
        loopback_only: bool,
    ) -> Result<Self, MediaError> {
        if !std::env::var("RELAYHUSH_ISOLATED_MEDIA_EVIDENCE").is_ok_and(|v| v == "1")
            || host_identity == 0
            || local_identity == 0
            || host_identity == local_identity
        {
            return Err(MediaError::InvalidCredentials);
        }
        let proof = Self {
            host_identity,
            local_identity,
            loopback_only,
        };
        proof.recheck()?;
        Ok(proof)
    }
    pub fn recheck(&self) -> Result<(), MediaError> {
        if current_identity()? != self.local_identity || self.local_identity == self.host_identity {
            return Err(MediaError::InvalidCredentials);
        }
        verify_local_routes(self.loopback_only)
    }
    pub(crate) fn permits_candidate(&self, address: &str) -> bool {
        let Ok(ip) = address.parse::<IpAddr>() else {
            return false;
        };
        if self.loopback_only {
            ip.is_loopback()
        } else {
            matches!(ip,IpAddr::V4(v) if v.octets()[..3]==[192,0,2] && (1..=6).contains(&v.octets()[3]))
        }
    }
    pub(crate) fn enable_loopback_if_needed(&self) -> Result<(), MediaError> {
        if !self.loopback_only {
            return Ok(());
        }
        self.recheck()?;
        #[cfg(relayhush_pinned_track_gain)]
        {
            livekit::webrtc::peer_connection_factory::native::enable_diagnostic_loopback_candidates(
            );
            Ok(())
        }
        #[cfg(not(relayhush_pinned_track_gain))]
        {
            Err(MediaError::DeviceUnavailable)
        }
    }
}
#[cfg(target_os = "windows")]
fn current_identity() -> Result<u64, MediaError> {
    #[link(name = "iphlpapi")]
    unsafe extern "system" {
        fn GetCurrentThreadCompartmentId() -> u32;
    }
    // Windows returns the current thread's compartment; no network mutation or device access.
    let id = unsafe { GetCurrentThreadCompartmentId() };
    (id != 0)
        .then_some(u64::from(id))
        .ok_or(MediaError::InvalidCredentials)
}
#[cfg(target_os = "windows")]
fn verify_local_routes(loopback_only: bool) -> Result<(), MediaError> {
    // A non-loopback Windows fixture must be implemented and independently reviewed first.
    if !loopback_only {
        return Err(MediaError::InvalidCredentials);
    }
    // Fixed read-only in-box cmdlets in the same container; no profile, user commands or external probe.
    use std::{os::windows::process::CommandExt, process::Command};
    let mut system = [0u16; 32768];
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn GetSystemDirectoryW(path: *mut u16, size: u32) -> u32;
    }
    let n = unsafe { GetSystemDirectoryW(system.as_mut_ptr(), system.len() as u32) } as usize;
    if n == 0 || n >= system.len() {
        return Err(MediaError::InvalidCredentials);
    }
    let path = std::path::PathBuf::from(String::from_utf16_lossy(&system[..n]))
        .join("WindowsPowerShell/v1.0/powershell.exe");
    // This is the same in-box route/interface proof already exercised by the hosted
    // ContainerUser --network none feasibility run; no WMI or GUI dependency.
    let script = r#"$ErrorActionPreference='Stop'; $id=[Security.Principal.WindowsIdentity]::GetCurrent(); $p=New-Object Security.Principal.WindowsPrincipal($id); if($id.Name -notmatch '(?i)(^|\\)ContainerUser$' -or $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){throw 'container user required'}; $interfaces=@([Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces()); if($interfaces.Count -lt 1){throw 'interface required'}; foreach($iface in $interfaces){$ips=$iface.GetIPProperties(); if($iface.OperationalStatus -eq 'Up' -and $iface.NetworkInterfaceType -ne 'Loopback'){throw 'nonloopback adapter'}; foreach($u in $ips.UnicastAddresses){if(-not [Net.IPAddress]::IsLoopback($u.Address)){throw 'nonloopback address'}}; foreach($g in $ips.GatewayAddresses){if($null -ne $g.Address){throw 'gateway'}}}; $r4=@(& "$env:SystemRoot\System32\route.exe" print -4); if($LASTEXITCODE -ne 0 -or -not ($r4 -match '127\.0\.0\.1') -or ($r4 -match '^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+')){throw 'IPv4 route'}; $r6=@(& "$env:SystemRoot\System32\route.exe" print -6); if($LASTEXITCODE -ne 0 -or -not ($r6 -match '::1/128') -or ($r6 -match '^\s*\d+\s+\d+\s+::/0\s')){throw 'IPv6 route'}; Write-Output 'LOCAL_DIAGNOSTIC_NO_UPLINK'"#;
    let out = Command::new(path)
        .args(["-NoProfile", "-NonInteractive", "-Command", script])
        .creation_flags(0x08000000)
        .output()
        .map_err(|_| MediaError::InvalidCredentials)?;
    if !out.status.success()
        || String::from_utf8_lossy(&out.stdout).trim() != "LOCAL_DIAGNOSTIC_NO_UPLINK"
    {
        return Err(MediaError::InvalidCredentials);
    }
    Ok(())
}

#[cfg(test)]
fn verify_windows_route_snapshot(json: &serde_json::Value) -> Result<(), MediaError> {
    let Some(addresses) = json["addresses"].as_array() else {
        return Err(MediaError::InvalidCredentials);
    };
    let Some(routes) = json["routes"].as_array() else {
        return Err(MediaError::InvalidCredentials);
    };
    let mut interfaces = std::collections::HashSet::new();
    for row in addresses {
        let Some(address) = row["IPAddress"]
            .as_str()
            .and_then(|v| v.parse::<IpAddr>().ok())
        else {
            return Err(MediaError::InvalidCredentials);
        };
        if !address.is_loopback() {
            return Err(MediaError::InvalidCredentials);
        };
        let Some(index) = row["InterfaceIndex"].as_u64() else {
            return Err(MediaError::InvalidCredentials);
        };
        interfaces.insert(index);
    }
    if interfaces.is_empty() {
        return Err(MediaError::InvalidCredentials);
    }
    for row in routes {
        let Some((prefix, bits)) = row["DestinationPrefix"]
            .as_str()
            .and_then(|v| v.split_once('/'))
        else {
            return Err(MediaError::InvalidCredentials);
        };
        let Ok(ip) = prefix.parse::<IpAddr>() else {
            return Err(MediaError::InvalidCredentials);
        };
        let Ok(bits) = bits.parse::<u8>() else {
            return Err(MediaError::InvalidCredentials);
        };
        let Some(next) = row["NextHop"]
            .as_str()
            .and_then(|v| v.parse::<IpAddr>().ok())
        else {
            return Err(MediaError::InvalidCredentials);
        };
        if bits == 0
            || !interfaces.contains(&row["InterfaceIndex"].as_u64().unwrap_or(0))
            || !(next.is_unspecified() || next.is_loopback())
            || !(ip.is_loopback()
                || ip.is_multicast()
                || matches!(ip,IpAddr::V4(v) if v==std::net::Ipv4Addr::BROADCAST))
        {
            return Err(MediaError::InvalidCredentials);
        }
    }
    Ok(())
}
#[cfg(target_os = "linux")]
fn current_identity() -> Result<u64, MediaError> {
    use std::os::unix::fs::MetadataExt;
    std::fs::metadata("/proc/self/ns/net")
        .map(|m| m.ino())
        .map_err(|_| MediaError::InvalidCredentials)
}
#[cfg(target_os = "linux")]
fn verify_local_routes(loopback_only: bool) -> Result<(), MediaError> {
    let interfaces = std::fs::read_dir("/sys/class/net")
        .map_err(|_| MediaError::InvalidCredentials)?
        .map(|e| e.map(|e| e.file_name().to_string_lossy().into_owned()))
        .collect::<Result<std::collections::HashSet<_>, _>>()
        .map_err(|_| MediaError::InvalidCredentials)?;
    let expected = if loopback_only {
        std::collections::HashSet::from(["lo".into()])
    } else {
        std::collections::HashSet::from(["lo".into(), "rhpeer0".into()])
    };
    if interfaces != expected {
        return Err(MediaError::InvalidCredentials);
    }
    let routes =
        std::fs::read_to_string("/proc/net/route").map_err(|_| MediaError::InvalidCredentials)?;
    for row in routes.lines().skip(1) {
        let f: Vec<_> = row.split_whitespace().collect();
        if f.len() < 8
            || !expected.contains(f[0])
            || f[2] != "00000000"
            || f[1] == "00000000"
            || (!loopback_only && f[0] == "rhpeer0" && f[1] != "000200C0")
        {
            return Err(MediaError::InvalidCredentials);
        }
    }
    // IPv6 is disabled by the independently validated namespace harness, or only loopback exists.
    let v6 = std::fs::read_to_string("/proc/net/if_inet6").unwrap_or_default();
    if v6
        .lines()
        .any(|line| !line.starts_with("00000000000000000000000000000001"))
    {
        return Err(MediaError::InvalidCredentials);
    }
    Ok(())
}
#[cfg(not(any(target_os = "windows", target_os = "linux")))]
fn current_identity() -> Result<u64, MediaError> {
    Err(MediaError::InvalidCredentials)
}
#[cfg(not(any(target_os = "windows", target_os = "linux")))]
fn verify_local_routes(_: bool) -> Result<(), MediaError> {
    Err(MediaError::InvalidCredentials)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn no_remote_endpoint_or_default_route() {
        assert!(require_local_endpoint("ws://127.0.0.1:7880", "ws").is_ok());
        for bad in [
            "ws://localhost:7880",
            "ws://192.0.2.1:7880",
            "wss://example.org",
            "ws://127.0.0.1:7880/?x=y",
        ] {
            assert!(require_local_endpoint(bad, "ws").is_err())
        }
        let ok = serde_json::json!({"addresses":[{"IPAddress":"127.0.0.1","InterfaceIndex":1}],"routes":[{"DestinationPrefix":"127.0.0.0/8","NextHop":"0.0.0.0","InterfaceIndex":1}]});
        assert!(verify_windows_route_snapshot(&ok).is_ok());
        let mut bad = ok;
        bad["routes"][0]["DestinationPrefix"] = "0.0.0.0/0".into();
        assert!(verify_windows_route_snapshot(&bad).is_err());
    }
}
