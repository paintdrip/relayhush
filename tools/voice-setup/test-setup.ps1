# No Pester or extra packages: actual public command entrypoint.
$ErrorActionPreference = 'Stop'
$script = Join-Path $PSScriptRoot 'voice-setup.ps1'
if (!(Test-Path -LiteralPath $script)) { throw 'RED: assisted setup entrypoint missing' }
# Exercise the exact pure selector used by Build, Verify and Run. Do not execute a
# substitute executable to test a failure mode.
. (Join-Path $PSScriptRoot 'member-flavour.ps1')
$normal = "Relayhush 0.2.0 | native voice compiled: true | OS: windows | no devices accessed
GPUI workbench compiled: true
Windows GPUI D3D11 renderer selected: true
Personal portable profile: true
Subscriber-local voice/stream gain compiled: false
Windows native DX12 renderer compiled: false
Screen policy: software VP8 <=720p30 requested; not proof of an FFmpeg-free SDK."
$legacy = "Relayhush 0.2.0 | native voice compiled: true | OS: windows | no devices accessed
GPUI workbench compiled: false
Windows GPUI D3D11 renderer selected: false
Subscriber-local voice/stream gain compiled: false
Windows native DX12 renderer compiled: true"
if ((Get-VoiceSourceFeatures $false) -cne 'relayhush-desktop/gpui-shell,relayhush-desktop/voice-vp8-only' -or
    (Get-VoiceSourceFeatures $true) -cne 'relayhush-desktop/voice,relayhush-desktop/windows-native-renderer') { throw 'Incorrect source target' }
if (!(Test-VoiceSourceSelfCheck $normal $false) -or !(Test-VoiceSourceSelfCheck $legacy $true) -or
    (Test-VoiceSourceSelfCheck $normal $true) -or (Test-VoiceSourceSelfCheck $legacy $false)) { throw 'Renderer selections are not disjoint' }
$bad = @($normal.Replace('voice compiled: true','voice compiled: false'), $normal.Replace('OS: windows','OS: linux'),
    $normal.Replace('Personal portable profile:', 'Missing:'),
    $normal.Replace('Personal portable profile: true', 'Personal portable profile: false'),
    $normal.Replace('Windows GPUI D3D11 renderer selected: true','Windows GPUI D3D11 renderer selected: false'),
    $normal.Replace('Screen policy:','Missing:'), ($normal + [Environment]::NewLine + 'GPUI workbench compiled: false'),
    ($normal + [Environment]::NewLine + 'DISPOSABLE DEVICE-PROCESSING FIXTURE ONLY; NOT RELEASABLE'))
foreach ($badReport in $bad) { if (Test-VoiceSourceSelfCheck $badReport $false) { throw 'Rejected family was accepted' } }
'PASS: exact GPUI/voice default, stale or contradictory reports refused, explicit legacy target separate'
$tmp = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
    $bad = Join-Path $tmp 'not-sdk.zip'
    [IO.File]::WriteAllText($bad,'untrusted archive')
    $output = & pwsh -NoProfile -File $script -Action Build -SdkArchive $bad 2>&1 | Out-String
    if ($LASTEXITCODE -eq 0 -or $output -notmatch 'SDK checksum mismatch') {
        throw 'Tampered SDK accepted or not rejected at digest gate'
    }
    $output = & pwsh -NoProfile -File $script -Action Build 2>&1 | Out-String
    if ($LASTEXITCODE -eq 0 -or $output -notmatch 'Choose exactly one') { throw 'Implicit download not refused' }
    $output = & pwsh -NoProfile -File $script -Action Build -DownloadSdk 2>&1 | Out-String
    if ($LASTEXITCODE -eq 0 -or $output -notmatch 'AllowNetwork') { throw 'Unapproved SDK network operation not refused' }
    $env:RELAYHUSH_LIVEKIT_UPSTREAM = 'ws://192.0.2.1:7880'
    $env:RELAYHUSH_LIVEKIT_KEY = 'synthetic'
    $env:RELAYHUSH_LIVEKIT_SECRET = 'synthetic-secret-at-least-32-bytes'
    $output = & pwsh -NoProfile -File $script -Action Run 2>&1 | Out-String
    if ($LASTEXITCODE -eq 0 -or $output -notmatch 'loopback') { throw 'Public SFU endpoint accepted' }
    'PASS: tampered SDK, missing consent, unapproved network and non-loopback SFU refused'
} finally {
    Remove-Item -LiteralPath $tmp -Recurse -Force
    Remove-Item Env:RELAYHUSH_LIVEKIT_URL,Env:RELAYHUSH_LIVEKIT_UPSTREAM,Env:RELAYHUSH_LIVEKIT_KEY,Env:RELAYHUSH_LIVEKIT_SECRET -ErrorAction SilentlyContinue
}

# GitHub shell wrapper otherwise exits with the last intentionally rejected child process.
exit 0
