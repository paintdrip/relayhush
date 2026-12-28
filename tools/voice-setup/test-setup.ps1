# No Pester or extra packages: actual public command entrypoint.
$ErrorActionPreference = 'Stop'
$script = Join-Path $PSScriptRoot 'voice-setup.ps1'
if (!(Test-Path -LiteralPath $script)) { throw 'RED: assisted setup entrypoint missing' }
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
    $env:RELAYHUSH_LIVEKIT_URL = 'ws://192.0.2.1:7880'
    $env:RELAYHUSH_LIVEKIT_KEY = 'synthetic'
    $env:RELAYHUSH_LIVEKIT_SECRET = 'synthetic-secret-at-least-32-bytes'
    $output = & pwsh -NoProfile -File $script -Action Run 2>&1 | Out-String
    if ($LASTEXITCODE -eq 0 -or $output -notmatch 'loopback') { throw 'Public SFU endpoint accepted' }
    'PASS: tampered SDK, missing consent, unapproved network and non-loopback SFU refused'
} finally {
    Remove-Item -LiteralPath $tmp -Recurse -Force
    Remove-Item Env:RELAYHUSH_LIVEKIT_URL,Env:RELAYHUSH_LIVEKIT_KEY,Env:RELAYHUSH_LIVEKIT_SECRET -ErrorAction SilentlyContinue
}

# GitHub shell wrapper otherwise exits with the last intentionally rejected child process.
exit 0
